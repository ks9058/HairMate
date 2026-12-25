from datetime import datetime
from PySide6.QtWidgets import (
    QWidget, QHBoxLayout, QVBoxLayout, QLabel, QLineEdit, QTextEdit,
    QPushButton, QTableWidget, QTableWidgetItem, QHeaderView,
    QFrame, QAbstractItemView, QStackedWidget, QStyledItemDelegate,
    QComboBox, QDateEdit, QGridLayout, QScrollArea, QDialog, QSizePolicy,
    QSpinBox, QCalendarWidget
)
from PySide6.QtCore import Qt, QDate, Signal, QTimer
from PySide6.QtGui import QFont, QFontMetrics
from ui.theme import Colors, Styles, get_icon, get_resource_arrow_path
from ui.common_widgets import (
    HorizontalScrollArea,
    CustomAlertDialog as _BaseCustomAlertDialog,
    CustomConsentDialog,
    RoundedHeader,
    format_designer_label,
    enable_year_dropdown_calendar,
)
from core.db_manager import DBManager
from core.sms_service import (
    SmsSendWorker,
    DEFAULT_TEMPLATES,
    render_sms_template,
    resolve_relay_config,
    resolve_solapi_credentials,
)

def format_services_tooltip(history_item: dict) -> str:
    """결제 내역 딕셔너리에서 툴팁용 시술 상세 목록(단가·수량·소계·총 결제 금액)을 생성"""
    items = history_item.get("service_items")
    lines = []

    if items:
        for item in items:
            name = item.get("name", "-")
            qty = int(item.get("qty", 1) or 1)
            unit_price = int(item.get("unit_price", 0) or 0)
            subtotal = int(item.get("subtotal", unit_price * qty) or 0)

            if qty > 1:
                lines.append(f"• {name} : 단가 {unit_price:,}원 × {qty}개 = {subtotal:,}원")
            else:
                lines.append(f"• {name} : {unit_price:,}원")
    else:
        raw = (
            history_item.get("services_full")
            or history_item.get("services_raw")
            or history_item.get("services", "-")
        )
        if not raw or raw == "-":
            return "-"
        parts = [p.strip() for p in raw.split(",") if p.strip() and p.strip() != "..."]
        lines = [f"• {p}" for p in parts] if parts else [raw]

    total_amt = history_item.get("amount")
    if total_amt is not None and str(total_amt) != "":
        lines.append("──────────────────")
        lines.append(f"총 결제 금액 : {total_amt}원")

    return "\n".join(lines)


class CustomAlertDialog(_BaseCustomAlertDialog):
    """기존 최소 너비(480px)를 유지하는 알림/안내 팝업 래퍼"""

    def __init__(self, title: str, message: str, parent=None, min_width: int = 480):
        super().__init__(title, message, parent=parent, min_width=min_width)


class CustomerPaymentHistoryModal(QDialog):
    """[전체 보기] 또는 행 클릭 시 좌측 목록 / 우측 영수증 상세를 보여주는 마스터-디테일 팝업"""

    def __init__(self, customer_name: str, history: list, initial_row: int = 0, parent=None):
        super().__init__(parent)
        self.history = history or []
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.resize(820, 480)

        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(5, 5, 5, 5)

        container = QFrame(self)
        container.setStyleSheet(Styles.MODAL_CONTAINER_BOLD)
        c_layout = QVBoxLayout(container)
        c_layout.setContentsMargins(20, 18, 20, 20)
        c_layout.setSpacing(12)

        # 상단 타이틀 바
        top_bar = QHBoxLayout()
        lbl_title = QLabel(f"{customer_name} 님의 전체 결제 내역 ({len(self.history)}건)", container)
        lbl_title.setFont(QFont("Inter", 14, QFont.Bold))
        lbl_title.setStyleSheet(f"color: {Colors.TEXT_MAIN}; border: none; background: transparent;")

        btn_close = QPushButton("✕", container)
        btn_close.setFixedSize(28, 28)
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.setFont(QFont("Inter", 13, QFont.Bold))
        btn_close.setStyleSheet(f"""
            QPushButton {{ background: transparent; color: {Colors.TEXT_DARK}; border: none; }}
            QPushButton:hover {{ color: {Colors.DANGER_SOFT}; }}
        """)
        btn_close.clicked.connect(self.reject)

        top_bar.addWidget(lbl_title, 1)
        top_bar.addWidget(btn_close)
        c_layout.addLayout(top_bar)

        # 본문: 좌측(목록) + 우측(영수증 상세)
        body_layout = QHBoxLayout()
        body_layout.setSpacing(14)

        # --- 좌측 결제 목록 테이블 ---
        table_container = QFrame(container)
        table_container.setStyleSheet(f"""
            QFrame {{
                background-color: {Colors.WHITE};
                border: none;
                border-radius: 6px;
            }}
        """)
        table_container.setAttribute(Qt.WA_StyledBackground, True)
        t_layout = QVBoxLayout(table_container)
        t_layout.setContentsMargins(0, 0, 0, 0)
        t_layout.setSpacing(0)

        self.table = QTableWidget(table_container)
        header = RoundedHeader(Qt.Horizontal, self.table)
        header.setFixedHeight(36)
        header.setStyleSheet("QHeaderView { border: none; background: transparent; }")
        self.table.setHorizontalHeader(header)
        self.table.setColumnCount(4)
        self.table.setHorizontalHeaderLabels(["결제일", "시술명", "결제금액", "디자이너"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setShowGrid(False)
        self.table.setFocusPolicy(Qt.NoFocus)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.table.setStyleSheet(f"""
            QTableWidget {{
                background-color: {Colors.WHITE};
                border: 1px solid {Colors.BORDER};
                border-top: none;
                border-radius: 6px;
                font-size: 13px;
                color: {Colors.TEXT_MAIN};
                outline: none;
            }}
            QTableWidget::item {{
                border-bottom: 1px solid {Colors.BORDER_LIGHT};
                padding: 6px;
            }}
            QTableWidget::item:selected {{
                background-color: {Colors.SELECTED_BG};
                color: {Colors.TEXT_MAIN};
                font-weight: bold;
            }}
        """)
        self.table.verticalScrollBar().setStyleSheet(Styles.SCROLLBAR_BOTH_8PX)

        self.table.setRowCount(len(self.history))
        for row, h in enumerate(self.history):
            it_date = QTableWidgetItem(h.get("visit_date", "-"))
            it_date.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(row, 0, it_date)

            it_svc = QTableWidgetItem(h.get("services", "-"))
            it_svc.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(row, 1, it_svc)

            it_amt = QTableWidgetItem(f"{h.get('amount', '0')}원")
            it_amt.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(row, 2, it_amt)

            it_des = QTableWidgetItem(h.get("designer", "-"))
            it_des.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(row, 3, it_des)

        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Fixed)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Fixed)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Fixed)
        self.table.setColumnWidth(0, 98)
        self.table.setColumnWidth(2, 88)
        self.table.setColumnWidth(3, 76)

        self.table.itemSelectionChanged.connect(self._on_row_selected)
        t_layout.addWidget(self.table)
        body_layout.addWidget(table_container, 6)

        # --- 우측 영수증 상세 패널 ---
        self.detail_panel = QFrame(container)
        self.detail_panel.setFixedWidth(280)
        self.detail_panel.setStyleSheet(f"""
            QFrame {{
                background-color: {Colors.INPUT_BG};
                border: 1.5px solid {Colors.BORDER_MID};
                border-radius: 8px;
            }}
        """)
        self.detail_panel.setAttribute(Qt.WA_StyledBackground, True)
        d_layout = QVBoxLayout(self.detail_panel)
        d_layout.setContentsMargins(16, 16, 16, 16)
        d_layout.setSpacing(10)

        lbl_d_title = QLabel("결제 상세 (영수증)", self.detail_panel)
        lbl_d_title.setFont(QFont("Inter", 12, QFont.Bold))
        lbl_d_title.setStyleSheet(f"color: {Colors.PRIMARY}; border: none; background: transparent;")
        d_layout.addWidget(lbl_d_title)

        self.lbl_detail_meta = QLabel("내역을 선택해 주세요.", self.detail_panel)
        self.lbl_detail_meta.setFont(QFont("Inter", 10))
        self.lbl_detail_meta.setStyleSheet(f"color: {Colors.TEXT_SUB}; border: none; background: transparent;")
        d_layout.addWidget(self.lbl_detail_meta)

        divider_top = QFrame(self.detail_panel)
        divider_top.setFixedHeight(1)
        divider_top.setStyleSheet(f"background-color: {Colors.BORDER_MID}; border: none;")
        d_layout.addWidget(divider_top)

        # 시술 항목 스크롤 영역
        detail_scroll = QScrollArea(self.detail_panel)
        detail_scroll.setWidgetResizable(True)
        detail_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        detail_scroll.setStyleSheet(f"""
            QScrollArea {{
                border: none;
                background: transparent;
            }}
            {Styles.SCROLLBAR_BOTH_8PX}
        """)
        self.detail_items_widget = QWidget()
        self.detail_items_widget.setStyleSheet("background: transparent; border: none;")
        self.detail_items_layout = QVBoxLayout(self.detail_items_widget)
        self.detail_items_layout.setContentsMargins(0, 2, 2, 2)
        self.detail_items_layout.setSpacing(8)
        self.detail_items_layout.setAlignment(Qt.AlignTop)
        detail_scroll.setWidget(self.detail_items_widget)
        d_layout.addWidget(detail_scroll, 1)

        divider_bot = QFrame(self.detail_panel)
        divider_bot.setFixedHeight(1)
        divider_bot.setStyleSheet(f"background-color: {Colors.BORDER_MID}; border: none;")
        d_layout.addWidget(divider_bot)

        # 총 결제 금액 요약
        total_row = QHBoxLayout()
        lbl_t = QLabel("총 결제 금액", self.detail_panel)
        lbl_t.setFont(QFont("Inter", 11, QFont.Bold))
        lbl_t.setStyleSheet(f"color: {Colors.TEXT_MAIN}; border: none; background: transparent;")
        self.lbl_detail_total = QLabel("0원", self.detail_panel)
        self.lbl_detail_total.setFont(QFont("Inter", 14, QFont.Bold))
        self.lbl_detail_total.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.lbl_detail_total.setStyleSheet(f"color: {Colors.PRIMARY}; border: none; background: transparent;")
        total_row.addWidget(lbl_t)
        total_row.addWidget(self.lbl_detail_total, 1)
        d_layout.addLayout(total_row)

        body_layout.addWidget(self.detail_panel)
        c_layout.addLayout(body_layout, 1)
        outer_layout.addWidget(container)

        # 초기 행 자동 선택
        if self.history:
            target_row = max(0, min(initial_row, len(self.history) - 1))
            self.table.selectRow(target_row)
            self._render_detail(self.history[target_row])

    def _on_row_selected(self):
        row = self.table.currentRow()
        if 0 <= row < len(self.history):
            self._render_detail(self.history[row])

    def _render_detail(self, history_item: dict):
        v_date = history_item.get("visit_date", "-")
        designer = history_item.get("designer", "-")
        total_amt = history_item.get("amount", "0")

        self.lbl_detail_meta.setText(f"결제일: {v_date}  |  담당: {designer}")
        self.lbl_detail_total.setText(f"{total_amt}원")

        # 기존 항목 위젯 정리
        while self.detail_items_layout.count():
            child = self.detail_items_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()

        items = history_item.get("service_items") or []
        if not items:
            lbl_empty = QLabel(history_item.get("services", "-"), self.detail_items_widget)
            lbl_empty.setWordWrap(True)
            lbl_empty.setFont(QFont("Inter", 11))
            lbl_empty.setStyleSheet(f"color: {Colors.TEXT_MAIN}; border: none; background: transparent;")
            self.detail_items_layout.addWidget(lbl_empty)
            return

        for item in items:
            name = item.get("name", "-")
            qty = int(item.get("qty", 1) or 1)
            unit_price = int(item.get("unit_price", 0) or 0)
            subtotal = int(item.get("subtotal", unit_price * qty) or 0)

            card = QFrame(self.detail_items_widget)
            card.setStyleSheet(f"""
                QFrame {{
                    background-color: {Colors.WHITE};
                    border: 1px solid {Colors.BORDER_LIGHT};
                    border-radius: 6px;
                }}
            """)
            card_l = QVBoxLayout(card)
            card_l.setContentsMargins(10, 8, 10, 8)
            card_l.setSpacing(2)

            top_r = QHBoxLayout()
            lbl_name = QLabel(name, card)
            lbl_name.setFont(QFont("Inter", 10, QFont.Bold))
            lbl_name.setWordWrap(True)
            lbl_name.setStyleSheet(f"color: {Colors.TEXT_MAIN}; border: none; background: transparent;")

            lbl_sub = QLabel(f"{subtotal:,}원", card)
            lbl_sub.setFont(QFont("Inter", 10, QFont.Bold))
            lbl_sub.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            lbl_sub.setStyleSheet(f"color: {Colors.TEXT_MAIN}; border: none; background: transparent;")

            top_r.addWidget(lbl_name, 1)
            top_r.addWidget(lbl_sub)
            card_l.addLayout(top_r)

            calc_text = f"단가 {unit_price:,}원 × {qty}개" if qty > 1 else f"단가 {unit_price:,}원"
            lbl_calc = QLabel(calc_text, card)
            lbl_calc.setFont(QFont("Inter", 9))
            lbl_calc.setStyleSheet(f"color: {Colors.TEXT_SUB}; border: none; background: transparent;")
            card_l.addWidget(lbl_calc)

            self.detail_items_layout.addWidget(card)


class ServiceMenuButton(QPushButton):
    """고정 비율 그리드에서 길이가 긴 시술명을 말줄임(…) 처리하는 메뉴 버튼"""

    def __init__(self, service: dict, is_prepaid: bool = False, parent=None):
        super().__init__(parent)
        self.service = service
        self.is_prepaid = is_prepaid
        self.full_name = service.get("name", "")
        self.price = service.get("price", 0)

        self.setFixedHeight(60)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.setMinimumWidth(0)
        self.setCursor(Qt.PointingHandCursor)

        self.setStyleSheet(f"""
            QPushButton {{
                background-color: {Colors.PRIMARY};
                border: none;
                border-radius: 10px;
                padding: 4px 8px;
            }}
            QPushButton:hover {{
                background-color: {Colors.PRIMARY_HOVER};
            }}
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(2)
        layout.setAlignment(Qt.AlignCenter)

        self.lbl_name = QLabel(self)
        self.lbl_name.setAlignment(Qt.AlignCenter)
        self.lbl_name.setFont(QFont("Inter", 10, QFont.Bold))
        self.lbl_name.setStyleSheet(f"color: {Colors.WHITE}; background: transparent; border: none;")
        self.lbl_name.setAttribute(Qt.WA_TransparentForMouseEvents, True)

        if is_prepaid:
            charge_amt = service.get("prepaid_charge_amount", self.price)
            sub_text = f"{self.price:,}원 (적립 {charge_amt:,})"
        else:
            dur = service.get("duration_minutes", 30)
            sub_text = f"{self.price:,}원 ({dur}분)"

        self.lbl_sub = QLabel(sub_text, self)
        self.lbl_sub.setAlignment(Qt.AlignCenter)
        self.lbl_sub.setFont(QFont("Inter", 9, QFont.Bold))
        self.lbl_sub.setStyleSheet("color: #E2F5EE; background: transparent; border: none;")
        self.lbl_sub.setAttribute(Qt.WA_TransparentForMouseEvents, True)

        layout.addWidget(self.lbl_name)
        layout.addWidget(self.lbl_sub)

        self._update_elided_name()

    def _update_elided_name(self):
        avail_w = max(40, self.width() - 16) if self.width() > 20 else 110
        fm = QFontMetrics(self.lbl_name.font())
        elided = fm.elidedText(self.full_name, Qt.ElideRight, avail_w)
        self.lbl_name.setText(elided)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_elided_name()


class PaymentMethodModal(QDialog):
    """[결제하기] 클릭 시 카드/현금 결제 수단을 선택하는 모달 팝업"""

    def __init__(self, amount: int, parent=None):
        super().__init__(parent)
        self.selected_method = None
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setFixedSize(460, 320)

        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(5, 5, 5, 5)

        container = QFrame(self)
        container.setStyleSheet(Styles.MODAL_CONTAINER_BOLD)
        c_layout = QVBoxLayout(container)
        c_layout.setContentsMargins(24, 16, 24, 28)
        c_layout.setSpacing(12)

        top_bar = QHBoxLayout()
        top_bar.addStretch(1)
        btn_close = QPushButton("✕", container)
        btn_close.setFixedSize(30, 30)
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.setFont(QFont("Inter", 14, QFont.Bold))
        btn_close.setStyleSheet(f"""
            QPushButton {{
                background: transparent;
                color: {Colors.TEXT_DARK};
                border: none;
            }}
            QPushButton:hover {{
                color: {Colors.DANGER_SOFT};
            }}
        """)
        btn_close.clicked.connect(self.reject)
        top_bar.addWidget(btn_close)
        c_layout.addLayout(top_bar)

        lbl_amount = QLabel(
            f"결제 금액: <font color='{Colors.DANGER_SOFT}'>{amount:,}원</font>",
            container
        )
        lbl_amount.setFont(QFont("Inter", 16, QFont.Bold))
        lbl_amount.setAlignment(Qt.AlignCenter)
        lbl_amount.setStyleSheet(f"border: none; background: transparent; color: {Colors.TEXT_MAIN};")
        c_layout.addWidget(lbl_amount)

        lbl_guide = QLabel("결제수단을 선택해주세요", container)
        lbl_guide.setFont(QFont("Inter", 15, QFont.Bold))
        lbl_guide.setAlignment(Qt.AlignCenter)
        lbl_guide.setStyleSheet(f"border: none; background: transparent; color: {Colors.TEXT_MAIN};")
        c_layout.addWidget(lbl_guide)

        c_layout.addSpacing(8)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(20)
        btn_row.setAlignment(Qt.AlignCenter)

        btn_style = Styles.primary_btn(radius=10)

        btn_cash = QPushButton("현금", container)
        btn_cash.setFixedSize(145, 130)
        btn_cash.setCursor(Qt.PointingHandCursor)
        btn_cash.setFont(QFont("Inter", 20, QFont.Bold))
        btn_cash.setStyleSheet(btn_style)
        btn_cash.clicked.connect(lambda: self.choose("현금"))

        btn_card = QPushButton("카드", container)
        btn_card.setFixedSize(145, 130)
        btn_card.setCursor(Qt.PointingHandCursor)
        btn_card.setFont(QFont("Inter", 20, QFont.Bold))
        btn_card.setStyleSheet(btn_style)
        btn_card.clicked.connect(lambda: self.choose("카드"))

        btn_row.addWidget(btn_cash)
        btn_row.addWidget(btn_card)
        c_layout.addLayout(btn_row)

        outer_layout.addWidget(container)

    def choose(self, method: str):
        self.selected_method = method
        self.accept()


class ZeroAmountConfirmModal(QDialog):
    """선결제·포인트 전액 차감으로 카드/현금 결제 금액이 0원일 때 노출되는 최종 확인 모달"""

    def __init__(self, total_amount: int, use_prepaid: int, use_point: int, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setFixedSize(480, 260)

        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(5, 5, 5, 5)

        container = QFrame(self)
        container.setStyleSheet(Styles.MODAL_CONTAINER_BOLD)
        c_layout = QVBoxLayout(container)
        c_layout.setContentsMargins(28, 26, 28, 24)
        c_layout.setSpacing(16)

        details = []
        if use_prepaid > 0:
            details.append(f"선결제 {use_prepaid:,}원")
        if use_point > 0:
            details.append(f"포인트 {use_point:,}P")
        detail_str = " + ".join(details) if details else "전액 차감"

        msg = (
            f"<div style='line-height: 155%; text-align: center;'>"
            f"총 결제 금액 <b>{total_amount:,}원</b> ({detail_str})<br>"
            f"추가 카드/현금 결제 금액이 <font color='{Colors.PRIMARY_ACCENT}'><b>0원</b></font>입니다.<br>"
            f"결제를 완료하시겠습니까?"
            f"</div>"
        )
        lbl_msg = QLabel(msg, container)
        lbl_msg.setFont(QFont("Inter", 13, QFont.Bold))
        lbl_msg.setAlignment(Qt.AlignCenter)
        lbl_msg.setStyleSheet(f"border: none; background: transparent; color: {Colors.TEXT_MAIN};")
        c_layout.addWidget(lbl_msg)

        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(14)
        btn_layout.setAlignment(Qt.AlignCenter)

        btn_ok = QPushButton("결제 완료", container)
        btn_ok.setFixedSize(130, 42)
        btn_ok.setCursor(Qt.PointingHandCursor)
        btn_ok.setFont(QFont("Inter", 12, QFont.Bold))
        btn_ok.setStyleSheet(Styles.primary_btn(radius=8))
        btn_ok.clicked.connect(self.accept)

        btn_cancel = QPushButton("취소", container)
        btn_cancel.setFixedSize(130, 42)
        btn_cancel.setCursor(Qt.PointingHandCursor)
        btn_cancel.setFont(QFont("Inter", 12, QFont.Bold))
        btn_cancel.setStyleSheet(Styles.neutral_btn(radius=8))
        btn_cancel.clicked.connect(self.reject)

        btn_layout.addWidget(btn_ok)
        btn_layout.addWidget(btn_cancel)
        c_layout.addLayout(btn_layout)

        outer_layout.addWidget(container)


class ConfirmCancelDialog(QDialog):
    """뒤로가기 클릭 시 노출되는 결제 취소 확인 팝업"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setFixedSize(540, 220)

        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(5, 5, 5, 5)

        container = QFrame(self)
        container.setStyleSheet(Styles.MODAL_CONTAINER)
        c_layout = QVBoxLayout(container)
        c_layout.setContentsMargins(30, 35, 30, 25)
        c_layout.setSpacing(25)

        lbl_msg = QLabel(
            f"현재 등록중인 결제건을 <font color='{Colors.DANGER_SOFT}'>취소</font> 하시겠습니까?",
            container
        )
        lbl_msg.setFont(QFont("Inter", 16, QFont.Bold))
        lbl_msg.setAlignment(Qt.AlignCenter)
        lbl_msg.setStyleSheet(f"border: none; background: transparent; color: {Colors.TEXT_MAIN};")

        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(16)
        btn_layout.setAlignment(Qt.AlignCenter)

        btn_confirm = QPushButton("확인", container)
        btn_confirm.setFixedSize(130, 42)
        btn_confirm.setCursor(Qt.PointingHandCursor)
        btn_confirm.setFont(QFont("Inter", 12, QFont.Bold))
        btn_confirm.setStyleSheet(Styles.outline_primary_btn(radius=8))
        btn_confirm.clicked.connect(self.accept)

        btn_cancel = QPushButton("취소", container)
        btn_cancel.setFixedSize(130, 42)
        btn_cancel.setCursor(Qt.PointingHandCursor)
        btn_cancel.setFont(QFont("Inter", 12, QFont.Bold))
        btn_cancel.setStyleSheet(Styles.primary_btn(radius=8))
        btn_cancel.clicked.connect(self.reject)

        btn_layout.addWidget(btn_confirm)
        btn_layout.addWidget(btn_cancel)

        c_layout.addWidget(lbl_msg)
        c_layout.addLayout(btn_layout)

        outer_layout.addWidget(container)


class QuantityControlWidget(QWidget):
    """장바구니 표의 증감 컬럼 내 + / - 버튼"""

    def __init__(self, service_id: int, on_increase, on_decrease, parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(3)
        layout.setAlignment(Qt.AlignCenter)

        btn_plus = QPushButton("+", self)
        btn_plus.setFixedSize(22, 22)
        btn_plus.setCursor(Qt.PointingHandCursor)
        btn_plus.setFont(QFont("Inter", 10, QFont.Bold))
        btn_plus.setStyleSheet(f"""
            QPushButton {{
                background-color: {Colors.BORDER_LIGHT};
                color: {Colors.TEXT_MAIN};
                border: none;
                border-radius: 4px;
            }}
            QPushButton:hover {{
                background-color: {Colors.PRIMARY};
                color: {Colors.WHITE};
            }}
        """)
        btn_plus.clicked.connect(lambda: on_increase(service_id))

        btn_minus = QPushButton("-", self)
        btn_minus.setFixedSize(22, 22)
        btn_minus.setCursor(Qt.PointingHandCursor)
        btn_minus.setFont(QFont("Inter", 10, QFont.Bold))
        btn_minus.setStyleSheet(f"""
            QPushButton {{
                background-color: {Colors.BORDER_LIGHT};
                color: {Colors.TEXT_MAIN};
                border: none;
                border-radius: 4px;
            }}
            QPushButton:hover {{
                background-color: {Colors.DANGER};
                color: {Colors.WHITE};
            }}
        """)
        btn_minus.clicked.connect(lambda: on_decrease(service_id))

        layout.addWidget(btn_plus)
        layout.addWidget(btn_minus)


class CartCellEditDelegate(QStyledItemDelegate):
    """단가/수량 클릭 시 기존 값을 그대로 표시하고 전체 선택해 바로 수정할 수 있는 에디터"""

    def createEditor(self, parent, option, index):
        editor = QLineEdit(parent)
        editor.setAlignment(Qt.AlignCenter)
        editor.setStyleSheet(f"""
            QLineEdit {{
                background-color: {Colors.WHITE};
                color: {Colors.TEXT_MAIN};
                border: 2px solid {Colors.PRIMARY};
                border-radius: 4px;
                padding: 2px;
                font-size: 13px;
                font-weight: bold;
            }}
        """)
        return editor

    def setEditorData(self, editor, index):
        value = str(index.model().data(index, Qt.EditRole) or "")
        editor.setText(value.replace(",", "").strip())
        QTimer.singleShot(0, editor.selectAll)

    def setModelData(self, editor, model, index):
        model.setData(index, editor.text().strip(), Qt.EditRole)


class SalesRegistrationView(QWidget):
    """매출 등록 메인 뷰 (선결제 잔액 · 일반 포인트 독립 차감 및 [결제하기] 수단 선택 모달 지원)"""

    page_changed = Signal(bool)

    KEY_GENERAL_RATE = "point_rate_general"

    def __init__(self, parent=None):
        super().__init__(parent)
        self.db_manager = DBManager()
        self.selected_customer = None
        self.pending_reservation_id = None
        self.cart_items = []
        self.categories_data = []
        self.services_map = {}
        self.active_category_name = None

        self.total_amount = 0
        self.remaining_amount = 0
        self.payments_history = []
        self._sms_workers = []
        self._current_customer_history = []

        self.setup_ui()
        self.load_customer_list()
        self.load_menu_data()
        self.load_designers()

    def get_general_point_rate(self) -> float:
        """DB 설정 테이블에서 일반 시술 공통 포인트 적립률 비율 조회 (기본값: 10%)"""
        gen_str = self.db_manager.get_setting(self.KEY_GENERAL_RATE, default="10")
        try:
            return float(gen_str) / 100.0
        except ValueError:
            return 0.10

    def setup_ui(self):
        main_layout = QHBoxLayout(self)
        main_layout.setContentsMargins(25, 15, 25, 25)
        main_layout.setSpacing(0)

        self.main_stack = QStackedWidget(self)

        # ---------------------------------------------------------
        # Page 0: 고객 선택 화면
        # ---------------------------------------------------------
        page_select_cust = QWidget()
        select_layout = QHBoxLayout(page_select_cust)
        select_layout.setContentsMargins(0, 0, 0, 0)
        select_layout.setSpacing(20)

        left_outer = QFrame(page_select_cust)
        left_outer.setStyleSheet(Styles.PANEL_OUTER)
        left_outer.setAttribute(Qt.WA_StyledBackground, True)

        left_layout = QVBoxLayout(left_outer)
        left_layout.setContentsMargins(8, 8, 8, 8)
        left_layout.setSpacing(8)

        search_box = QFrame(left_outer)
        search_box.setFixedHeight(42)
        search_box.setStyleSheet(Styles.PANEL_INNER)
        search_box.setAttribute(Qt.WA_StyledBackground, True)

        search_layout = QHBoxLayout(search_box)
        search_layout.setContentsMargins(12, 0, 12, 0)
        search_layout.setSpacing(10)

        lbl_search_icon = QLabel(search_box)
        lbl_search_icon.setPixmap(get_icon("search.svg").pixmap(18, 18))
        lbl_search_icon.setStyleSheet("background: transparent;")

        self.txt_search = QLineEdit(search_box)
        self.txt_search.setPlaceholderText("이름 또는 전화번호")
        self.txt_search.setFont(QFont("Inter", 12))
        self.txt_search.setStyleSheet(f"border: none; background: transparent; color: {Colors.TEXT_MAIN};")
        self.txt_search.textChanged.connect(self.filter_customer_list)

        search_layout.addWidget(lbl_search_icon)
        search_layout.addWidget(self.txt_search, 1)
        left_layout.addWidget(search_box)

        table_container = QFrame(left_outer)
        table_container.setStyleSheet(Styles.PANEL_INNER)
        table_container.setAttribute(Qt.WA_StyledBackground, True)

        table_layout = QVBoxLayout(table_container)
        table_layout.setContentsMargins(0, 0, 0, 0)

        self.cust_table = QTableWidget(table_container)

        custom_cust_header = RoundedHeader(Qt.Horizontal, self.cust_table)
        custom_cust_header.setFixedHeight(40)
        self.cust_table.setHorizontalHeader(custom_cust_header)

        self.cust_table.setColumnCount(4)
        self.cust_table.setHorizontalHeaderLabels(["번호", "이름", "전화번호", "최근 방문일자"])
        self.cust_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.cust_table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.cust_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.cust_table.verticalHeader().setVisible(False)
        self.cust_table.setShowGrid(False)
        self.cust_table.setFocusPolicy(Qt.NoFocus)
        self.cust_table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.cust_table.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)

        self.cust_table.setStyleSheet(Styles.table_basic(radius=6, item_padding="8px"))
        self.cust_table.verticalScrollBar().setStyleSheet(Styles.SCROLLBAR_BOTH_8PX)
        self.cust_table.horizontalHeader().setSectionResizeMode(QHeaderView.Fixed)
        self.cust_table.itemSelectionChanged.connect(self.on_customer_selected)

        table_layout.addWidget(self.cust_table)
        left_layout.addWidget(table_container, 1)
        select_layout.addWidget(left_outer, 2)

        page_empty = QWidget()
        page_empty_layout = QVBoxLayout(page_empty)
        lbl_empty = QLabel("매출 등록할 고객을 선택해 주세요", page_empty)
        lbl_empty.setFont(QFont("Inter", 20, QFont.Bold))
        lbl_empty.setStyleSheet(f"color: {Colors.TEXT_MAIN}; background: transparent;")
        lbl_empty.setAlignment(Qt.AlignCenter)
        page_empty_layout.addWidget(lbl_empty)

        select_layout.addWidget(page_empty, 3)
        self.main_stack.addWidget(page_select_cust)

        # ---------------------------------------------------------
        # Page 1: 매출 등록 대시보드
        # ---------------------------------------------------------
        page_sales = QWidget()
        sales_layout = QHBoxLayout(page_sales)
        sales_layout.setContentsMargins(0, 0, 0, 0)
        sales_layout.setSpacing(20)

        left_sales_panel = QWidget(page_sales)
        left_sales_panel.setMinimumWidth(0)
        left_s_layout = QVBoxLayout(left_sales_panel)
        left_s_layout.setContentsMargins(0, 0, 0, 0)
        left_s_layout.setSpacing(0)

        # 좌측 통합 회색 패널
        left_sales_outer = QFrame(left_sales_panel)
        left_sales_outer.setStyleSheet(Styles.PANEL_OUTER)
        left_sales_outer.setAttribute(Qt.WA_StyledBackground, True)
        left_outer_layout = QVBoxLayout(left_sales_outer)
        left_outer_layout.setContentsMargins(8, 8, 8, 8)
        left_outer_layout.setSpacing(8)

        # 1. 상단 옵션 바 (담당 디자이너 / 결제일 / 시술 시간)
        ctrl_frame = QFrame(left_sales_outer)
        ctrl_frame.setFixedHeight(64)
        ctrl_frame.setStyleSheet(Styles.PANEL_INNER)
        ctrl_frame.setAttribute(Qt.WA_StyledBackground, True)
        ctrl_layout = QHBoxLayout(ctrl_frame)
        ctrl_layout.setContentsMargins(10, 6, 10, 6)
        ctrl_layout.setSpacing(6)

        arrow_down_path = get_resource_arrow_path("down")
        arrow_up_path = get_resource_arrow_path("up")

        unified_input_border = f"""
            border: 1.5px solid {Colors.BORDER_INPUT};
            border-radius: 4px;
            background-color: {Colors.INPUT_BG};
            color: {Colors.TEXT_MAIN};
        """

        widget_designer = QWidget(ctrl_frame)
        widget_designer.setStyleSheet("background: transparent; border: none;")
        widget_designer.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        widget_designer.setMinimumWidth(0)

        v_designer = QVBoxLayout(widget_designer)
        v_designer.setContentsMargins(0, 0, 0, 0)
        v_designer.setSpacing(2)

        lbl_d = QLabel("담당 디자이너", widget_designer)
        lbl_d.setFont(QFont("Inter", 9, QFont.Bold))
        lbl_d.setStyleSheet(f"color: {Colors.TEXT_SUB}; border: none; background: transparent;")

        self.cb_designer = QComboBox(widget_designer)
        self.cb_designer.setFixedHeight(30)
        self.cb_designer.setFont(QFont("Inter", 10))
        self.cb_designer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.cb_designer.setMinimumWidth(0)
        self.cb_designer.view().setMinimumWidth(180)
        self.cb_designer.setStyleSheet(
            Styles.combo_box(radius=4, font_size="", pad_left=8, pad_right=24)
        )
        v_designer.addWidget(lbl_d)
        v_designer.addWidget(self.cb_designer)

        widget_date = QWidget(ctrl_frame)
        widget_date.setStyleSheet("background: transparent; border: none;")
        widget_date.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        widget_date.setMinimumWidth(0)

        v_date = QVBoxLayout(widget_date)
        v_date.setContentsMargins(0, 0, 0, 0)
        v_date.setSpacing(2)

        lbl_dt = QLabel("결제일", widget_date)
        lbl_dt.setFont(QFont("Inter", 9, QFont.Bold))
        lbl_dt.setStyleSheet(f"color: {Colors.TEXT_SUB}; border: none; background: transparent;")

        self.date_visit = QDateEdit(widget_date)
        self.date_visit.setDate(QDate.currentDate())
        self.date_visit.setDisplayFormat("yyyy-MM-dd")
        self.date_visit.setFixedHeight(30)
        self.date_visit.setFont(QFont("Inter", 10))
        self.date_visit.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.date_visit.setMinimumWidth(0)
        self.date_visit.setCalendarPopup(True)

        cal = self.date_visit.calendarWidget()
        if cal:
            cal.setNavigationBarVisible(True)
            cal.setVerticalHeaderFormat(QCalendarWidget.NoVerticalHeader)
            enable_year_dropdown_calendar(cal)

        self.date_visit.setStyleSheet(f"""
            QDateEdit {{
                {unified_input_border}
                padding-left: 6px;
                padding-right: 22px;
            }}
            QDateEdit:focus {{
                border: 1.5px solid {Colors.PRIMARY};
                background-color: {Colors.WHITE};
            }}
            QDateEdit::drop-down {{
                subcontrol-origin: border;
                subcontrol-position: top right;
                width: 22px;
                border: none;
                background: transparent;
            }}
            QDateEdit::down-arrow {{
                image: url("{arrow_down_path}");
                width: 10px;
                height: 10px;
            }}
            {Styles.calendar_widget()}
        """)
        v_date.addWidget(lbl_dt)
        v_date.addWidget(self.date_visit)

        widget_dur = QWidget(ctrl_frame)
        widget_dur.setStyleSheet("background: transparent; border: none;")
        widget_dur.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        widget_dur.setMinimumWidth(0)

        v_dur = QVBoxLayout(widget_dur)
        v_dur.setContentsMargins(0, 0, 0, 0)
        v_dur.setSpacing(2)

        lbl_dur = QLabel("시술 시간", widget_dur)
        lbl_dur.setFont(QFont("Inter", 9, QFont.Bold))
        lbl_dur.setStyleSheet(f"color: {Colors.TEXT_SUB}; border: none; background: transparent;")

        h_dur_box = QHBoxLayout()
        h_dur_box.setContentsMargins(0, 0, 0, 0)
        h_dur_box.setSpacing(4)

        self.spn_duration = QSpinBox(widget_dur)
        self.spn_duration.setRange(0, 1440)
        self.spn_duration.setSingleStep(10)
        self.spn_duration.setValue(30)
        self.spn_duration.setAlignment(Qt.AlignCenter)
        self.spn_duration.setFixedHeight(30)
        self.spn_duration.setFont(QFont("Inter", 10))
        self.spn_duration.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.spn_duration.setMinimumWidth(0)
        self.spn_duration.setStyleSheet(f"""
            QSpinBox {{
                {unified_input_border}
                padding-left: 4px;
                padding-right: 18px;
            }}
            QSpinBox:focus {{
                border: 1.5px solid {Colors.PRIMARY};
                background-color: {Colors.WHITE};
            }}
            QSpinBox::up-button {{
                subcontrol-origin: border;
                subcontrol-position: top right;
                width: 18px;
                height: 14px;
                border: none;
                background: transparent;
            }}
            QSpinBox::up-arrow {{
                image: url("{arrow_up_path}");
                width: 10px;
                height: 10px;
            }}
            QSpinBox::down-button {{
                subcontrol-origin: border;
                subcontrol-position: bottom right;
                width: 18px;
                height: 14px;
                border: none;
                background: transparent;
            }}
            QSpinBox::down-arrow {{
                image: url("{arrow_down_path}");
                width: 10px;
                height: 10px;
            }}
        """)

        lbl_min_unit = QLabel("분", widget_dur)
        lbl_min_unit.setFont(QFont("Inter", 10, QFont.Bold))
        lbl_min_unit.setStyleSheet(f"color: {Colors.TEXT_DARK}; border: none; background: transparent;")

        h_dur_box.addWidget(self.spn_duration, 1)
        h_dur_box.addWidget(lbl_min_unit)

        v_dur.addWidget(lbl_dur)
        v_dur.addLayout(h_dur_box)

        ctrl_layout.addWidget(widget_designer, 42)
        ctrl_layout.addWidget(widget_date, 36)
        ctrl_layout.addWidget(widget_dur, 22)
        left_outer_layout.addWidget(ctrl_frame)

        # 2. 고객 정보 박스 (이름 / 전화번호 / 메모 / 최근 결제 내역)
        c_inner = QFrame(left_sales_outer)
        c_inner.setStyleSheet(Styles.PANEL_INNER)
        c_inner.setAttribute(Qt.WA_StyledBackground, True)
        ci_layout = QVBoxLayout(c_inner)
        ci_layout.setContentsMargins(14, 10, 14, 10)
        ci_layout.setSpacing(6)

        row_qss = f"""
            QFrame {{
                border: none;
                border-bottom: 1.5px solid {Colors.TEXT_MUTED};
                border-radius: 0px;
                background-color: transparent;
            }}
            QLabel {{
                border: none;
                background: transparent;
                font-weight: bold;
            }}
        """

        f_name = QFrame(c_inner)
        f_name.setFixedHeight(26)
        f_name.setStyleSheet(row_qss)
        r_name = QHBoxLayout(f_name)
        r_name.setContentsMargins(0, 0, 0, 0)
        lbl_name = QLabel("이 름 :", f_name)
        lbl_name.setFont(QFont("Inter", 10, QFont.Bold))
        lbl_name.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.lbl_info_name = QLabel("-", f_name)
        self.lbl_info_name.setFont(QFont("Inter", 10, QFont.Bold))
        self.lbl_info_name.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        r_name.addWidget(lbl_name)
        r_name.addWidget(self.lbl_info_name, 1)
        ci_layout.addWidget(f_name)

        f_phone = QFrame(c_inner)
        f_phone.setFixedHeight(26)
        f_phone.setStyleSheet(row_qss)
        r_phone = QHBoxLayout(f_phone)
        r_phone.setContentsMargins(0, 0, 0, 0)
        lbl_phone = QLabel("전화번호 :", f_phone)
        lbl_phone.setFont(QFont("Inter", 10, QFont.Bold))
        lbl_phone.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.lbl_info_phone = QLabel("-", f_phone)
        self.lbl_info_phone.setFont(QFont("Inter", 10, QFont.Bold))
        self.lbl_info_phone.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        r_phone.addWidget(lbl_phone)
        r_phone.addWidget(self.lbl_info_phone, 1)
        ci_layout.addWidget(f_phone)

        lbl_m_title = QLabel("메모 :", c_inner)
        lbl_m_title.setFont(QFont("Inter", 10, QFont.Bold))
        lbl_m_title.setStyleSheet(f"border: none; background: transparent; color: {Colors.TEXT_MAIN}; font-weight: bold;")
        ci_layout.addWidget(lbl_m_title)

        self.txt_info_memo = QTextEdit(c_inner)
        self.txt_info_memo.setPlaceholderText("특이사항 및 메모 입력")
        self.txt_info_memo.setFont(QFont("Inter", 10, QFont.Bold))
        self.txt_info_memo.setMinimumHeight(48)
        self.txt_info_memo.setMaximumHeight(90)
        self.txt_info_memo.setStyleSheet(f"""
            QTextEdit {{
                background-color: {Colors.INPUT_BG};
                border: 1.5px solid {Colors.TEXT_MUTED};
                border-radius: 6px;
                padding: 6px;
                color: {Colors.TEXT_DARK};
                font-weight: bold;
            }}
            QTextEdit:focus {{
                border: 1.5px solid {Colors.PRIMARY_ACCENT};
                background-color: {Colors.WHITE};
            }}
        """)
        self.txt_info_memo.verticalScrollBar().setStyleSheet(Styles.SCROLLBAR_BOTH_8PX)
        ci_layout.addWidget(self.txt_info_memo, 1)

        # 최근 결제 내역 헤더 + [전체 보기] 버튼
        h_hist_bar = QHBoxLayout()
        h_hist_bar.setContentsMargins(0, 2, 0, 0)
        lbl_hist_title = QLabel("최근 결제 내역 :", c_inner)
        lbl_hist_title.setFont(QFont("Inter", 10, QFont.Bold))
        lbl_hist_title.setStyleSheet(f"border: none; background: transparent; color: {Colors.TEXT_MAIN}; font-weight: bold;")

        self.btn_all_history = QPushButton("전체 보기", c_inner)
        self.btn_all_history.setFixedHeight(22)
        self.btn_all_history.setCursor(Qt.PointingHandCursor)
        self.btn_all_history.setFont(QFont("Inter", 8, QFont.Bold))
        self.btn_all_history.setStyleSheet(f"""
            QPushButton {{
                background-color: {Colors.PRIMARY};
                color: {Colors.WHITE};
                border: none;
                border-radius: 4px;
                padding: 0px 8px;
            }}
            QPushButton:hover {{
                background-color: {Colors.PRIMARY_HOVER};
            }}
        """)
        self.btn_all_history.clicked.connect(lambda: self.open_all_history_modal(initial_row=0))

        h_hist_bar.addWidget(lbl_hist_title)
        h_hist_bar.addStretch(1)
        h_hist_bar.addWidget(self.btn_all_history)
        ci_layout.addLayout(h_hist_bar)

        # 최근 결제 내역 요약 테이블 컨테이너
        recent_hist_container = QFrame(c_inner)
        recent_hist_container.setStyleSheet(f"""
            QFrame {{
                border: 1.5px solid {Colors.BORDER_MID};
                border-radius: 6px;
                background-color: {Colors.INPUT_BG};
                padding: 0px;
            }}
        """)
        recent_hist_container.setAttribute(Qt.WA_StyledBackground, True)
        rh_layout = QVBoxLayout(recent_hist_container)
        rh_layout.setContentsMargins(0, 0, 0, 0)
        rh_layout.setSpacing(0)

        # 최근 결제 내역 요약 테이블 (최대 5건)
        self.recent_history_table = QTableWidget(recent_hist_container)

        recent_header = RoundedHeader(Qt.Horizontal, self.recent_history_table)
        recent_header.setFixedHeight(26)
        recent_header.setStyleSheet(f"""
            QHeaderView {{
                background-color: {Colors.PRIMARY};
                border: none;
                border-top-left-radius: 5px;
                border-top-right-radius: 5px;
                margin: 0px;
                padding: 0px;
            }}
            QHeaderView::section {{
                background-color: {Colors.PRIMARY};
                color: {Colors.WHITE};
                border: none;
                font-weight: bold;
            }}
        """)
        self.recent_history_table.setHorizontalHeader(recent_header)

        self.recent_history_table.setColumnCount(3)
        self.recent_history_table.setHorizontalHeaderLabels(["날짜", "시술명", "금액"])
        self.recent_history_table.verticalHeader().setVisible(False)
        self.recent_history_table.verticalHeader().setDefaultSectionSize(26)
        self.recent_history_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.recent_history_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.recent_history_table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.recent_history_table.setShowGrid(False)
        self.recent_history_table.setFocusPolicy(Qt.NoFocus)
        self.recent_history_table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.recent_history_table.setMinimumHeight(90)
        self.recent_history_table.setStyleSheet(f"""
            QTableWidget {{
                background-color: transparent;
                border: none;
                border-radius: 6px;
                margin: 0px;
                padding: 0px;
                font-size: 11px;
                color: {Colors.TEXT_MAIN};
                outline: none;
            }}
            QTableWidget::item {{
                border-bottom: 1px solid {Colors.BORDER_LIGHT};
                padding: 2px 4px;
            }}
            QTableWidget::item:selected {{
                background-color: {Colors.SELECTED_BG};
                color: {Colors.TEXT_MAIN};
                font-weight: bold;
            }}
            QToolTip {{
                background-color: {Colors.WHITE};
                color: {Colors.TEXT_MAIN};
                border: 1px solid {Colors.PRIMARY};
                padding: 6px;
                font-size: 12px;
            }}
        """)
        self.recent_history_table.verticalScrollBar().setStyleSheet(Styles.SCROLLBAR_BOTH_8PX)
        self.recent_history_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Fixed)
        self.recent_history_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.recent_history_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Fixed)
        self.recent_history_table.setColumnWidth(0, 82)  # 2026-12-19 전체 표시
        self.recent_history_table.setColumnWidth(2, 72)  # 금액
        self.recent_history_table.cellClicked.connect(
            lambda row, _col: self.open_all_history_modal(initial_row=row)
        )

        rh_layout.addWidget(self.recent_history_table)
        ci_layout.addWidget(recent_hist_container, 1)

        left_outer_layout.addWidget(c_inner, 1)

        # 3. 통합 결제 정보 카드
        pay_card = QFrame(left_sales_outer)
        pay_card.setStyleSheet(f"background-color: {Colors.WHITE}; border: 2px solid {Colors.PRIMARY}; border-radius: 6px;")
        pay_card.setAttribute(Qt.WA_StyledBackground, True)
        pay_card_layout = QVBoxLayout(pay_card)
        pay_card_layout.setContentsMargins(14, 12, 14, 12)
        pay_card_layout.setSpacing(7)

        r_total = QHBoxLayout()
        lbl_t_title = QLabel("총 결제 금액 :", pay_card)
        lbl_t_title.setFont(QFont("Inter", 12, QFont.Bold))
        lbl_t_title.setStyleSheet(f"border: none; background: transparent; color: {Colors.TEXT_MAIN};")
        self.lbl_total_amount = QLabel("0 원", pay_card)
        self.lbl_total_amount.setFont(QFont("Inter", 14, QFont.Bold))
        self.lbl_total_amount.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.lbl_total_amount.setStyleSheet(f"border: none; background: transparent; color: {Colors.TEXT_MAIN};")
        r_total.addWidget(lbl_t_title)
        r_total.addWidget(self.lbl_total_amount, 1)
        pay_card_layout.addLayout(r_total)

        deduct_input_style = f"""
            QLineEdit {{
                border: 1.5px solid {Colors.BORDER_MID};
                border-radius: 5px;
                padding: 2px 6px;
                background-color: {Colors.INPUT_BG};
                color: {Colors.TEXT_MAIN};
            }}
            QLineEdit:focus {{
                border: 1.5px solid {Colors.PRIMARY};
                background-color: {Colors.WHITE};
            }}
        """
        use_all_btn_style = f"""
            QPushButton {{
                background-color: {Colors.PRIMARY};
                color: {Colors.WHITE};
                border: none;
                border-radius: 5px;
                padding: 0px 8px;
            }}
            QPushButton:hover {{
                background-color: {Colors.PRIMARY_HOVER};
            }}
        """

        r_prepaid = QHBoxLayout()
        r_prepaid.setSpacing(5)
        lbl_pr_title = QLabel("선결제 잔액 사용 :", pay_card)
        lbl_pr_title.setFont(QFont("Inter", 10, QFont.Bold))
        lbl_pr_title.setStyleSheet(f"border: none; background: transparent; color: {Colors.TEXT_MAIN};")

        self.lbl_avail_prepaid = QLabel("0원 중", pay_card)
        self.lbl_avail_prepaid.setFont(QFont("Inter", 9, QFont.Bold))
        self.lbl_avail_prepaid.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.lbl_avail_prepaid.setStyleSheet("border: none; background: transparent; color: #444444;")

        self.txt_use_prepaid = QLineEdit("0", pay_card)
        self.txt_use_prepaid.setFixedSize(78, 26)
        self.txt_use_prepaid.setFont(QFont("Inter", 10, QFont.Bold))
        self.txt_use_prepaid.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.txt_use_prepaid.setStyleSheet(deduct_input_style)
        self.txt_use_prepaid.textChanged.connect(self.on_use_prepaid_changed)

        self.btn_use_all_prepaid = QPushButton("전액 사용", pay_card)
        self.btn_use_all_prepaid.setFixedHeight(26)
        self.btn_use_all_prepaid.setCursor(Qt.PointingHandCursor)
        self.btn_use_all_prepaid.setFont(QFont("Inter", 9, QFont.Bold))
        self.btn_use_all_prepaid.setStyleSheet(use_all_btn_style)
        self.btn_use_all_prepaid.clicked.connect(self.apply_all_prepaid)

        r_prepaid.addWidget(lbl_pr_title)
        r_prepaid.addWidget(self.lbl_avail_prepaid, 1)
        r_prepaid.addWidget(self.txt_use_prepaid)
        r_prepaid.addWidget(self.btn_use_all_prepaid)
        pay_card_layout.addLayout(r_prepaid)

        r_point = QHBoxLayout()
        r_point.setSpacing(5)
        lbl_pt_title = QLabel("포인트 사용 :", pay_card)
        lbl_pt_title.setFont(QFont("Inter", 10, QFont.Bold))
        lbl_pt_title.setStyleSheet(f"border: none; background: transparent; color: {Colors.TEXT_MAIN};")

        self.lbl_avail_point = QLabel("0P 중", pay_card)
        self.lbl_avail_point.setFont(QFont("Inter", 9, QFont.Bold))
        self.lbl_avail_point.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.lbl_avail_point.setStyleSheet("border: none; background: transparent; color: #444444;")

        self.txt_use_point = QLineEdit("0", pay_card)
        self.txt_use_point.setFixedSize(78, 26)
        self.txt_use_point.setFont(QFont("Inter", 10, QFont.Bold))
        self.txt_use_point.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.txt_use_point.setStyleSheet(deduct_input_style)
        self.txt_use_point.textChanged.connect(self.on_use_point_changed)

        self.btn_use_all_point = QPushButton("전액 사용", pay_card)
        self.btn_use_all_point.setFixedHeight(26)
        self.btn_use_all_point.setCursor(Qt.PointingHandCursor)
        self.btn_use_all_point.setFont(QFont("Inter", 9, QFont.Bold))
        self.btn_use_all_point.setStyleSheet(use_all_btn_style)
        self.btn_use_all_point.clicked.connect(self.apply_all_point)

        r_point.addWidget(lbl_pt_title)
        r_point.addWidget(self.lbl_avail_point, 1)
        r_point.addWidget(self.txt_use_point)
        r_point.addWidget(self.btn_use_all_point)
        pay_card_layout.addLayout(r_point)

        r_deduct = QHBoxLayout()
        lbl_dd_title = QLabel("할인/차감 :", pay_card)
        lbl_dd_title.setFont(QFont("Inter", 9, QFont.Bold))
        lbl_dd_title.setStyleSheet(f"border: none; background: transparent; color: {Colors.TEXT_SUB};")

        self.lbl_deduct_amount = QLabel("0원", pay_card)
        self.lbl_deduct_amount.setFont(QFont("Inter", 9, QFont.Bold))
        self.lbl_deduct_amount.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.lbl_deduct_amount.setStyleSheet(f"border: none; background: transparent; color: {Colors.TEXT_SUB};")

        r_deduct.addWidget(lbl_dd_title)
        r_deduct.addWidget(self.lbl_deduct_amount, 1)
        pay_card_layout.addLayout(r_deduct)

        divider = QFrame(pay_card)
        divider.setFixedHeight(1)
        divider.setStyleSheet(f"background-color: {Colors.PANEL_OUTER}; border: none;")
        pay_card_layout.addWidget(divider)

        r_recv = QHBoxLayout()
        r_recv.setSpacing(5)
        lbl_rc_title = QLabel("받을 금액(카드/현금) :", pay_card)
        lbl_rc_title.setFont(QFont("Inter", 11, QFont.Bold))
        lbl_rc_title.setStyleSheet(f"border: none; background: transparent; color: {Colors.TEXT_MAIN};")

        self.txt_received_amount = QLineEdit("0", pay_card)
        self.txt_received_amount.setFont(QFont("Inter", 12, QFont.Bold))
        self.txt_received_amount.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.txt_received_amount.setStyleSheet(f"""
            QLineEdit {{
                border: 1.5px solid {Colors.BORDER_INPUT};
                border-radius: 6px;
                padding: 3px 8px;
                background-color: {Colors.INPUT_BG};
                color: {Colors.TEXT_MAIN};
            }}
            QLineEdit:focus {{
                border: 2px solid {Colors.PRIMARY_ACCENT};
                background-color: {Colors.WHITE};
            }}
        """)
        self.txt_received_amount.textChanged.connect(self.on_received_amount_changed)

        lbl_won_unit = QLabel("원", pay_card)
        lbl_won_unit.setFont(QFont("Inter", 11, QFont.Bold))
        lbl_won_unit.setStyleSheet(f"border: none; background: transparent; color: {Colors.TEXT_MAIN};")

        r_recv.addWidget(lbl_rc_title)
        r_recv.addWidget(self.txt_received_amount, 1)
        r_recv.addWidget(lbl_won_unit)
        pay_card_layout.addLayout(r_recv)

        r_status = QHBoxLayout()
        self.lbl_status_title = QLabel("남은금액 :", pay_card)
        self.lbl_status_title.setFont(QFont("Inter", 12, QFont.Bold))
        self.lbl_status_title.setStyleSheet(f"border: none; background: transparent; color: {Colors.DANGER_SOFT};")

        self.lbl_status_val = QLabel("0 원", pay_card)
        self.lbl_status_val.setFont(QFont("Inter", 13, QFont.Bold))
        self.lbl_status_val.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.lbl_status_val.setStyleSheet(f"border: none; background: transparent; color: {Colors.DANGER_SOFT};")

        r_status.addWidget(self.lbl_status_title)
        r_status.addWidget(self.lbl_status_val, 1)
        pay_card_layout.addLayout(r_status)

        r_earn_point = QHBoxLayout()
        self.lbl_earn_title = QLabel("적립 예정 포인트 :", pay_card)
        self.lbl_earn_title.setFont(QFont("Inter", 9, QFont.Bold))
        self.lbl_earn_title.setStyleSheet(f"border: none; background: transparent; color: {Colors.INFO_BLUE};")

        self.lbl_earn_point_val = QLabel("0 P", pay_card)
        self.lbl_earn_point_val.setFont(QFont("Inter", 9, QFont.Bold))
        self.lbl_earn_point_val.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.lbl_earn_point_val.setStyleSheet(f"border: none; background: transparent; color: {Colors.INFO_BLUE};")

        r_earn_point.addWidget(self.lbl_earn_title)
        r_earn_point.addWidget(self.lbl_earn_point_val, 1)
        pay_card_layout.addLayout(r_earn_point)

        self.history_scroll = HorizontalScrollArea(pay_card)
        self.history_scroll.setFixedHeight(26)
        self.history_scroll.setMinimumWidth(0)
        self.history_scroll.setWidgetResizable(True)
        self.history_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.history_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.history_scroll.setStyleSheet(Styles.SLIM_H_SCROLLBAR)
        self.history_scroll.setVisible(False)

        self.lbl_history_summary = QLabel("")
        self.lbl_history_summary.setFont(QFont("Inter", 9, QFont.Bold))
        self.lbl_history_summary.setStyleSheet(
            f"color: {Colors.PRIMARY_ACCENT}; border: none; background: transparent; padding-bottom: 2px;"
        )
        self.lbl_history_summary.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.history_scroll.setWidget(self.lbl_history_summary)

        pay_card_layout.addWidget(self.history_scroll)

        left_outer_layout.addWidget(pay_card)

        # 4. 단일 [결제하기] 버튼
        self.btn_pay_submit = QPushButton("결제하기", left_sales_outer)
        self.btn_pay_submit.setFixedHeight(44)
        self.btn_pay_submit.setCursor(Qt.PointingHandCursor)
        self.btn_pay_submit.setFont(QFont("Inter", 13, QFont.Bold))
        self.btn_pay_submit.setStyleSheet(Styles.primary_btn(radius=6))
        self.btn_pay_submit.clicked.connect(self.on_click_pay_submit)
        left_outer_layout.addWidget(self.btn_pay_submit)

        left_s_layout.addWidget(left_sales_outer, 1)

        # ---------------------------------------------------------
        # 우측 패널 (상단: 카테고리 및 시술 메뉴 / 하단: 장바구니 테이블)
        # ---------------------------------------------------------
        right_sales_panel = QWidget(page_sales)
        right_sales_panel.setMinimumWidth(0)
        right_s_layout = QVBoxLayout(right_sales_panel)
        right_s_layout.setContentsMargins(0, 0, 0, 0)
        right_s_layout.setSpacing(10)

        menu_outer = QFrame(right_sales_panel)
        menu_outer.setStyleSheet(Styles.PANEL_OUTER)
        menu_outer.setAttribute(Qt.WA_StyledBackground, True)
        menu_o_layout = QVBoxLayout(menu_outer)
        menu_o_layout.setContentsMargins(8, 8, 8, 8)
        menu_o_layout.setSpacing(8)

        category_scroll = HorizontalScrollArea(menu_outer)
        category_scroll.setFixedHeight(66)
        category_scroll.setWidgetResizable(True)
        category_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        category_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        category_scroll.setStyleSheet(Styles.SLIM_H_SCROLLBAR)

        category_widget = QWidget()
        category_widget.setStyleSheet("background: transparent;")
        self.category_bar_layout = QHBoxLayout(category_widget)
        self.category_bar_layout.setContentsMargins(0, 0, 0, 0)
        self.category_bar_layout.setSpacing(8)
        self.category_bar_layout.setAlignment(Qt.AlignLeft)
        category_scroll.setWidget(category_widget)

        menu_o_layout.addWidget(category_scroll)

        menu_inner = QFrame(menu_outer)
        menu_inner.setStyleSheet(Styles.PANEL_INNER)
        menu_inner.setAttribute(Qt.WA_StyledBackground, True)
        menu_i_layout = QVBoxLayout(menu_inner)
        menu_i_layout.setContentsMargins(6, 6, 6, 6)

        self.service_scroll_area = QScrollArea(menu_inner)
        self.service_scroll_area.setWidgetResizable(True)
        self.service_scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.service_scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.service_scroll_area.setStyleSheet(f"""
            QScrollArea {{
                border: none;
                background: transparent;
            }}
            {Styles.SCROLLBAR_BOTH_8PX}
        """)
        self.service_scroll_area.verticalScrollBar().setStyleSheet(Styles.SCROLLBAR_BOTH_8PX)

        self.service_grid_widget = QWidget()
        self.service_grid_widget.setStyleSheet("background: transparent;")

        self.service_grid_layout = QGridLayout(self.service_grid_widget)
        self.service_grid_layout.setContentsMargins(4, 4, 4, 4)
        self.service_grid_layout.setSpacing(8)
        self.service_grid_layout.setAlignment(Qt.AlignTop)

        for c in range(4):
            self.service_grid_layout.setColumnStretch(c, 1)

        self.service_scroll_area.setWidget(self.service_grid_widget)
        menu_i_layout.addWidget(self.service_scroll_area)

        menu_o_layout.addWidget(menu_inner, 1)
        right_s_layout.addWidget(menu_outer, 1)

        cart_outer = QFrame(right_sales_panel)
        cart_outer.setStyleSheet(Styles.PANEL_OUTER)
        cart_outer.setAttribute(Qt.WA_StyledBackground, True)
        cart_o_layout = QVBoxLayout(cart_outer)
        cart_o_layout.setContentsMargins(8, 8, 8, 8)

        cart_inner = QFrame(cart_outer)
        cart_inner.setStyleSheet(Styles.PANEL_INNER)
        cart_inner.setAttribute(Qt.WA_StyledBackground, True)
        cart_i_layout = QVBoxLayout(cart_inner)
        cart_i_layout.setContentsMargins(0, 0, 0, 8)
        cart_i_layout.setSpacing(6)

        self.cart_table = QTableWidget(cart_inner)

        custom_header = RoundedHeader(Qt.Horizontal, self.cart_table, highlight_star=True)
        custom_header.setFixedHeight(38)
        self.cart_table.setHorizontalHeader(custom_header)

        self.cart_table.setColumnCount(5)
        self.cart_table.setHorizontalHeaderLabels(["메뉴명", "단가*", "수량*", "금액", "증감"])
        self.cart_table.verticalHeader().setVisible(False)
        self.cart_table.setDefaultDropAction(Qt.IgnoreAction)
        self.cart_table.verticalHeader().setDefaultSectionSize(40)
        self.cart_table.setShowGrid(False)
        self.cart_table.setFocusPolicy(Qt.NoFocus)
        self.cart_table.setSelectionMode(QAbstractItemView.NoSelection)
        self.cart_table.setEditTriggers(QAbstractItemView.CurrentChanged | QAbstractItemView.SelectedClicked)
        self.cart_table.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.cart_table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        self.cart_table.setStyleSheet(f"""
            QTableWidget {{
                border: none;
                background-color: {Colors.WHITE};
                border-radius: 6px;
                font-size: 13px;
                color: {Colors.TEXT_MAIN};
            }}
            QTableWidget::item {{
                border-bottom: 1px solid {Colors.BORDER_LIGHT};
                padding: 4px;
            }}
        """)
        self.cart_table.verticalScrollBar().setStyleSheet(Styles.SCROLLBAR_BOTH_8PX)
        self.cart_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.cart_table.setItemDelegateForColumn(1, CartCellEditDelegate(self.cart_table))
        self.cart_table.setItemDelegateForColumn(2, CartCellEditDelegate(self.cart_table))
        self.cart_table.cellClicked.connect(self.on_cart_cell_clicked)
        self.cart_table.itemChanged.connect(self.on_cart_cell_changed)
        cart_i_layout.addWidget(self.cart_table, 1)

        lbl_cart_tip = QLabel("* 단가와 수량은 클릭 후 키보드로 수정할 수 있습니다 *", cart_inner)
        lbl_cart_tip.setFont(QFont("Inter", 11, QFont.Bold))
        lbl_cart_tip.setStyleSheet(f"color: {Colors.DANGER_SOFT}; background: transparent;")
        lbl_cart_tip.setAlignment(Qt.AlignCenter)
        cart_i_layout.addWidget(lbl_cart_tip)

        cart_o_layout.addWidget(cart_inner)
        right_s_layout.addWidget(cart_outer, 1)

        sales_layout.addWidget(left_sales_panel, 36)
        sales_layout.addWidget(right_sales_panel, 64)

        self.main_stack.addWidget(page_sales)

        main_layout.addWidget(self.main_stack)
        self.main_stack.setCurrentIndex(0)

    # -------------------------------------------------------------
    # 숫자 파싱 헬퍼
    # -------------------------------------------------------------
    @staticmethod
    def _parse_int(text: str) -> int:
        digits = "".join(filter(str.isdigit, text or ""))
        return int(digits) if digits else 0

    def _get_non_prepaid_cart_total(self) -> int:
        """선결제 충전 상품을 제외한 일반 시술 합계 금액"""
        return sum(
            item["price"] * item["qty"]
            for item in self.cart_items
            if item.get("category_name") != "선결제"
        )

    def _get_prepaid_charge_cart_total(self) -> int:
        """'선결제' 카테고리 상품의 실제 적립(충전) 예정 금액 합계"""
        return sum(
            item.get("prepaid_charge_amount", item["price"]) * item["qty"]
            for item in self.cart_items
            if item.get("category_name") == "선결제"
        )

    # -------------------------------------------------------------
    # 고객 목록 / 메뉴 / 디자이너 / 최근 결제 내역 로딩
    # -------------------------------------------------------------
    def confirm_and_clear_selection(self):
        """뒤로가기 클릭 시 취소 확인 팝업 노출"""
        dialog = ConfirmCancelDialog(self)
        if dialog.exec() == QDialog.Accepted:
            self.clear_customer_selection()

    def load_customer_list(self):
        self.all_customers = self.db_manager.get_all_customers()
        self.filter_customer_list()

    def filter_customer_list(self):
        query = self.txt_search.text().strip().lower()
        self.cust_table.setRowCount(0)

        row_count = 0
        for cust in self.all_customers:
            name = cust["name"]
            phone = cust["phone"]
            if query and (query not in name.lower() and query not in phone.lower()):
                continue

            self.cust_table.insertRow(row_count)

            item_no = QTableWidgetItem(str(cust["id"]))
            item_no.setTextAlignment(Qt.AlignCenter)
            item_no.setData(Qt.UserRole, cust["id"])
            self.cust_table.setItem(row_count, 0, item_no)

            item_name = QTableWidgetItem(name)
            item_name.setTextAlignment(Qt.AlignCenter)
            self.cust_table.setItem(row_count, 1, item_name)

            item_phone = QTableWidgetItem(phone)
            item_phone.setTextAlignment(Qt.AlignCenter)
            self.cust_table.setItem(row_count, 2, item_phone)

            item_visit = QTableWidgetItem(cust["recent_visit"] or "-")
            item_visit.setTextAlignment(Qt.AlignCenter)
            self.cust_table.setItem(row_count, 3, item_visit)

            row_count += 1

    def update_table_column_widths(self):
        total_width = self.cust_table.viewport().width()
        if total_width > 0:
            w0 = int(total_width * 0.15)
            w1 = int(total_width * 0.25)
            w2 = int(total_width * 0.30)
            w3 = total_width - (w0 + w1 + w2)
            self.cust_table.setColumnWidth(0, w0)
            self.cust_table.setColumnWidth(1, w1)
            self.cust_table.setColumnWidth(2, w2)
            self.cust_table.setColumnWidth(3, w3)

    def showEvent(self, event):
        super().showEvent(event)
        self.update_table_column_widths()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.update_table_column_widths()

    def load_designers(self):
        self.cb_designer.clear()
        designers = self.db_manager.get_all_designers()
        for d in designers:
            self.cb_designer.addItem(format_designer_label(d['name'], d['position']), d['id'])

    def load_menu_data(self):
        self.categories_data, self.services_map = self.db_manager.fetch_active_categories_and_services()
        self.render_category_buttons()

    def render_category_buttons(self):
        while self.category_bar_layout.count():
            item = self.category_bar_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        if not self.categories_data:
            return

        fm = QFontMetrics(QFont("Inter", 11, QFont.Bold))
        for cat in self.categories_data:
            cat_name = cat["name"]
            elided_cat = fm.elidedText(cat_name, Qt.ElideRight, 80)
            btn = QPushButton(elided_cat, self)
            btn.setProperty("full_cat_name", cat_name)
            btn.setFixedSize(95, 50)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setFont(QFont("Inter", 11, QFont.Bold))
            btn.clicked.connect(lambda _, name=cat_name: self.select_category(name))
            self.category_bar_layout.addWidget(btn)

        if self.categories_data:
            self.select_category(self.categories_data[0]["name"])

    def select_category(self, category_name: str):
        self.active_category_name = category_name
        for i in range(self.category_bar_layout.count()):
            btn = self.category_bar_layout.itemAt(i).widget()
            if isinstance(btn, QPushButton):
                full_name = btn.property("full_cat_name") or btn.text()
                if full_name == category_name:
                    btn.setStyleSheet(
                        f"background-color: {Colors.PRIMARY}; color: {Colors.WHITE}; border: none; border-radius: 10px;"
                    )
                else:
                    btn.setStyleSheet(
                        f"background-color: {Colors.DISABLED_BG}; color: {Colors.WHITE}; border: none; border-radius: 10px;"
                    )
        self.render_service_grid(category_name)

    def render_service_grid(self, category_name: str):
        while self.service_grid_layout.count():
            item = self.service_grid_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        services = self.services_map.get(category_name, [])
        col_count = 4
        is_prepaid = (category_name == "선결제")

        for idx, svc in enumerate(services):
            row = idx // col_count
            col = idx % col_count

            btn = ServiceMenuButton(svc, is_prepaid=is_prepaid, parent=self.service_grid_widget)
            btn.clicked.connect(lambda _, item=svc, cat=category_name: self.add_to_cart(item, cat))
            self.service_grid_layout.addWidget(btn, row, col)

    def load_customer_recent_history(self, customer_id: int):
        """선택된 고객의 최근 결제 내역(최대 5건)을 좌측 요약 테이블에 로드"""
        self._current_customer_history = self.db_manager.get_customer_visit_history(customer_id)
        recent = self._current_customer_history[:5]

        self.recent_history_table.setRowCount(0)
        if not recent:
            self.recent_history_table.setRowCount(1)
            it_empty = QTableWidgetItem("결제 내역 없음")
            it_empty.setTextAlignment(Qt.AlignCenter)
            self.recent_history_table.setSpan(0, 0, 1, 3)
            self.recent_history_table.setItem(0, 0, it_empty)
            return

        self.recent_history_table.clearSpans()
        self.recent_history_table.setRowCount(len(recent))
        for row, h in enumerate(recent):
            full_date = h.get("visit_date", "-")
            it_date = QTableWidgetItem(full_date)
            it_date.setToolTip(full_date)
            it_date.setTextAlignment(Qt.AlignCenter)
            self.recent_history_table.setItem(row, 0, it_date)

            svc_text = h.get("services", "-")
            svc_tooltip = format_services_tooltip(h)
            it_svc = QTableWidgetItem(svc_text)
            it_svc.setToolTip(svc_tooltip)
            it_svc.setTextAlignment(Qt.AlignCenter)
            self.recent_history_table.setItem(row, 1, it_svc)

            it_amt = QTableWidgetItem(f"{h.get('amount', '0')}원")
            it_amt.setToolTip(svc_tooltip)
            it_amt.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.recent_history_table.setItem(row, 2, it_amt)

    def open_all_history_modal(self, initial_row: int = 0):
        """[전체 보기] 또는 요약 행 클릭 시 고객의 전체 결제 내역 마스터-디테일 팝업 노출"""
        if not self.selected_customer:
            return
        history = getattr(self, "_current_customer_history", None)
        if history is None:
            history = self.db_manager.get_customer_visit_history(self.selected_customer["id"])
        if not history:
            return
        CustomerPaymentHistoryModal(
            self.selected_customer.get("name", ""),
            history,
            initial_row=initial_row,
            parent=self,
        ).exec()

    def on_customer_selected(self):
        selected_items = self.cust_table.selectedItems()
        if not selected_items:
            return

        row = self.cust_table.currentRow()
        cust_id = self.cust_table.item(row, 0).data(Qt.UserRole)
        target_cust = next((c for c in self.all_customers if int(c["id"]) == int(cust_id)), None)

        if target_cust:
            self.pending_reservation_id = None
            self.selected_customer = dict(target_cust)
            self.lbl_info_name.setText(self.selected_customer["name"])
            self.lbl_info_phone.setText(self.selected_customer["phone"])
            self.txt_info_memo.setPlainText(self.selected_customer.get("memo", "") or "")
            self.load_customer_recent_history(self.selected_customer["id"])

            avail_prepaid = self.selected_customer.get("prepaid_balance", 0)
            avail_point = self.selected_customer.get("point", 0)
            self.lbl_avail_prepaid.setText(f"{avail_prepaid:,}원 중")
            self.lbl_avail_point.setText(f"{avail_point:,}P 중")

            self._set_deduction_inputs(0, 0)
            self.payments_history.clear()
            self.lbl_history_summary.setText("")
            self.history_scroll.setVisible(False)
            self.update_cart_table()

            self.main_stack.setCurrentIndex(1)
            self.page_changed.emit(True)

    def clear_customer_selection(self):
        if getattr(self, "pending_reservation_id", None):
            self.db_manager.update_reservation_status(self.pending_reservation_id, "예약완료")
            self.pending_reservation_id = None

        self.selected_customer = None
        self._current_customer_history = []
        self.recent_history_table.setRowCount(0)
        self.cust_table.clearSelection()
        self.cart_items.clear()
        self.payments_history.clear()
        self._set_deduction_inputs(0, 0)
        self.lbl_history_summary.setText("")
        self.history_scroll.setVisible(False)
        self.update_cart_table()
        self.main_stack.setCurrentIndex(0)

        self.page_changed.emit(False)

    # -------------------------------------------------------------
    # 선결제 잔액 · 포인트 독립 입력 및 금액 계산 로직
    # -------------------------------------------------------------
    def _set_deduction_inputs(self, use_prepaid: int, use_point: int):
        self.txt_use_prepaid.blockSignals(True)
        self.txt_use_prepaid.setText(f"{max(0, use_prepaid):,}")
        self.txt_use_prepaid.blockSignals(False)

        self.txt_use_point.blockSignals(True)
        self.txt_use_point.setText(f"{max(0, use_point):,}")
        self.txt_use_point.blockSignals(False)

    def apply_all_prepaid(self):
        """[선결제 잔액 사용] 전액 사용 버튼 클릭"""
        if not self.selected_customer:
            return
        avail_prepaid = self.selected_customer.get("prepaid_balance", 0)
        already_cash_card = sum(p["amount"] for p in self.payments_history)
        use_point = self._parse_int(self.txt_use_point.text())

        non_prepaid_total = self._get_non_prepaid_cart_total()
        max_for_prepaid = max(0, non_prepaid_total - use_point - already_cash_card)
        target_val = min(avail_prepaid, max_for_prepaid)

        self.txt_use_prepaid.setText(f"{target_val:,}")

    def apply_all_point(self):
        """[포인트 사용] 전액 사용 버튼 클릭"""
        if not self.selected_customer:
            return
        avail_point = self.selected_customer.get("point", 0)
        already_cash_card = sum(p["amount"] for p in self.payments_history)
        use_prepaid = self._parse_int(self.txt_use_prepaid.text())

        non_prepaid_total = self._get_non_prepaid_cart_total()
        max_for_point = max(0, non_prepaid_total - use_prepaid - already_cash_card)
        target_val = min(avail_point, max_for_point)

        self.txt_use_point.setText(f"{target_val:,}")

    def on_use_prepaid_changed(self, text: str):
        avail_prepaid = self.selected_customer.get("prepaid_balance", 0) if self.selected_customer else 0
        already_cash_card = sum(p["amount"] for p in self.payments_history)
        use_point = self._parse_int(self.txt_use_point.text())

        non_prepaid_total = self._get_non_prepaid_cart_total()
        max_allowed = min(avail_prepaid, max(0, non_prepaid_total - use_point - already_cash_card))

        raw_val = self._parse_int(text)
        clamped_val = min(raw_val, max_allowed)

        self.txt_use_prepaid.blockSignals(True)
        self.txt_use_prepaid.setText(f"{clamped_val:,}")
        self.txt_use_prepaid.blockSignals(False)

        self.sync_balances_and_status(reset_received=True)

    def on_use_point_changed(self, text: str):
        avail_point = self.selected_customer.get("point", 0) if self.selected_customer else 0
        already_cash_card = sum(p["amount"] for p in self.payments_history)
        use_prepaid = self._parse_int(self.txt_use_prepaid.text())

        non_prepaid_total = self._get_non_prepaid_cart_total()
        max_allowed = min(avail_point, max(0, non_prepaid_total - use_prepaid - already_cash_card))

        raw_val = self._parse_int(text)
        clamped_val = min(raw_val, max_allowed)

        self.txt_use_point.blockSignals(True)
        self.txt_use_point.setText(f"{clamped_val:,}")
        self.txt_use_point.blockSignals(False)

        self.sync_balances_and_status(reset_received=True)

    def on_received_amount_changed(self, text: str):
        val = self._parse_int(text)
        self.txt_received_amount.blockSignals(True)
        self.txt_received_amount.setText(f"{val:,}")
        self.txt_received_amount.blockSignals(False)

        self.recalculate_payment_status()

    def calculate_expected_rewards(self) -> tuple[int, int]:
        """장바구니 기준 (일반 적립 예정 포인트, 충전 예정 선결제 금액) 계산"""
        if self.total_amount <= 0 or not self.cart_items:
            return 0, 0

        gen_rate = self.get_general_point_rate()
        use_point = self._parse_int(self.txt_use_point.text())

        charged_prepaid = self._get_prepaid_charge_cart_total()

        general_item_total = self._get_non_prepaid_cart_total()
        eligible_general_amt = max(0, general_item_total - use_point)
        earned_point = int(round(eligible_general_amt * gen_rate)) if eligible_general_amt > 0 else 0

        return earned_point, charged_prepaid

    def sync_balances_and_status(self, reset_received: bool = True):
        """총 결제 금액, 선결제/포인트 차감액, 남은 금액, 적립/충전 예정 표시 동기화"""
        avail_prepaid = self.selected_customer.get("prepaid_balance", 0) if self.selected_customer else 0
        avail_point = self.selected_customer.get("point", 0) if self.selected_customer else 0
        already_cash_card = sum(p["amount"] for p in self.payments_history)
        non_prepaid_total = self._get_non_prepaid_cart_total()

        use_prepaid = min(self._parse_int(self.txt_use_prepaid.text()), avail_prepaid, max(0, non_prepaid_total - already_cash_card))
        use_point = min(self._parse_int(self.txt_use_point.text()), avail_point, max(0, non_prepaid_total - already_cash_card - use_prepaid))
        self._set_deduction_inputs(use_prepaid, use_point)

        total_deducted = use_prepaid + use_point
        self.lbl_deduct_amount.setText(f"-{total_deducted:,}원" if total_deducted > 0 else "0원")

        self.remaining_amount = max(0, self.total_amount - total_deducted - already_cash_card)

        if reset_received:
            self.txt_received_amount.blockSignals(True)
            self.txt_received_amount.setText(f"{self.remaining_amount:,}")
            self.txt_received_amount.blockSignals(False)

        self.recalculate_payment_status()

    def recalculate_payment_status(self):
        received_val = self._parse_int(self.txt_received_amount.text())
        diff = received_val - self.remaining_amount

        if diff > 0:
            self.lbl_status_title.setText("거스름돈 :")
            self.lbl_status_title.setStyleSheet(f"border: none; background: transparent; color: {Colors.PRIMARY_ACCENT};")
            self.lbl_status_val.setText(f"{diff:,} 원")
            self.lbl_status_val.setStyleSheet(f"border: none; background: transparent; color: {Colors.PRIMARY_ACCENT};")
        else:
            rem = abs(diff)
            self.lbl_status_title.setText("남은금액 :")
            self.lbl_status_title.setStyleSheet(f"border: none; background: transparent; color: {Colors.DANGER_SOFT};")
            self.lbl_status_val.setText(f"{rem:,} 원")
            self.lbl_status_val.setStyleSheet(f"border: none; background: transparent; color: {Colors.DANGER_SOFT};")

        earned_point, charged_prepaid = self.calculate_expected_rewards()
        gen_rate = self.get_general_point_rate()
        rate_display = f"{gen_rate * 100:.1f}".rstrip("0").rstrip(".")

        if charged_prepaid > 0 and earned_point > 0:
            self.lbl_earn_title.setText("충전 / 적립 예정 :")
            self.lbl_earn_point_val.setText(f"선결제 +{charged_prepaid:,}원 / 포인트 +{earned_point:,}P")
        elif charged_prepaid > 0:
            self.lbl_earn_title.setText("충전 예정 선결제 :")
            self.lbl_earn_point_val.setText(f"+{charged_prepaid:,} 원 (지정 적립액)")
        else:
            self.lbl_earn_title.setText("적립 예정 포인트 :")
            self.lbl_earn_point_val.setText(f"{earned_point:,} P (일반 {rate_display}%)")

    # -------------------------------------------------------------
    # 장바구니 조작
    # -------------------------------------------------------------
    def _recalculate_total_duration(self):
        """장바구니 일반 시술의 시술 시간(분) 자동 합산 반영"""
        if not self.cart_items:
            self.spn_duration.setValue(30)
            return

        total_dur = sum(
            item.get("duration_minutes", 30) * item["qty"]
            for item in self.cart_items
            if item.get("category_name") != "선결제"
        )
        self.spn_duration.setValue(total_dur if total_dur > 0 else 0)

    def add_to_cart(self, service: dict, category_name: str = "", update_duration: bool = True):
        service_id = service["id"]
        cat_name = category_name or self.active_category_name or ""

        existing = next((item for item in self.cart_items if item["id"] == service_id), None)

        if existing:
            existing["qty"] += 1
        else:
            self.cart_items.append({
                "id": service_id,
                "name": service["name"],
                "price": service["price"],
                "duration_minutes": service.get("duration_minutes", 30),
                "prepaid_charge_amount": service.get("prepaid_charge_amount", service["price"]),
                "category_name": cat_name,
                "qty": 1
            })
        self.update_cart_table(update_duration=update_duration)

    def increase_qty(self, service_id: int):
        for item in self.cart_items:
            if item["id"] == service_id:
                item["qty"] += 1
                break
        self.update_cart_table(update_duration=True)

    def decrease_qty(self, service_id: int):
        for idx, item in enumerate(self.cart_items):
            if item["id"] == service_id:
                item["qty"] -= 1
                if item["qty"] <= 0:
                    self.cart_items.pop(idx)
                break
        self.update_cart_table(update_duration=True)

    def on_cart_cell_clicked(self, row: int, col: int):
        """단가(1열), 수량(2열)만 한 번 클릭해도 바로 수정 모드로 진입"""
        if col in (1, 2):
            item = self.cart_table.item(row, col)
            if item is not None:
                self.cart_table.editItem(item)

    def on_cart_cell_changed(self, item: QTableWidgetItem):
        row = item.row()
        col = item.column()

        if row < 0 or row >= len(self.cart_items):
            return

        val_str = item.text().replace(",", "").strip()
        if not val_str.isdigit():
            self.update_cart_table(update_duration=False)
            return

        val = int(val_str)
        if col == 1:
            self.cart_items[row]["price"] = val
            self.update_cart_table(update_duration=False)
        elif col == 2:
            if val <= 0:
                self.cart_items.pop(row)
            else:
                self.cart_items[row]["qty"] = val
            self.update_cart_table(update_duration=True)

    def update_cart_table(self, update_duration: bool = False):
        self.cart_table.blockSignals(True)
        self.cart_table.setRowCount(0)

        self.total_amount = sum(item["price"] * item["qty"] for item in self.cart_items)

        for row, item in enumerate(self.cart_items):
            line_total = item["price"] * item["qty"]
            self.cart_table.insertRow(row)

            it_name = QTableWidgetItem(item["name"])
            it_name.setToolTip(item["name"])
            it_name.setFlags(Qt.ItemIsEnabled)  # 선택·편집 불가
            it_name.setTextAlignment(Qt.AlignCenter)
            self.cart_table.setItem(row, 0, it_name)

            it_price = QTableWidgetItem(f"{item['price']:,}")
            it_price.setTextAlignment(Qt.AlignCenter)
            self.cart_table.setItem(row, 1, it_price)

            it_qty = QTableWidgetItem(str(item["qty"]))
            it_qty.setTextAlignment(Qt.AlignCenter)
            self.cart_table.setItem(row, 2, it_qty)

            it_total = QTableWidgetItem(f"{line_total:,}")
            it_total.setFlags(Qt.ItemIsEnabled)  # 선택·편집 불가
            it_total.setTextAlignment(Qt.AlignCenter)
            self.cart_table.setItem(row, 3, it_total)

            ctrl_widget = QuantityControlWidget(item["id"], self.increase_qty, self.decrease_qty)
            self.cart_table.setCellWidget(row, 4, ctrl_widget)

        self.cart_table.blockSignals(False)

        if update_duration:
            self._recalculate_total_duration()

        self.lbl_total_amount.setText(f"{self.total_amount:,} 원")
        self.sync_balances_and_status(reset_received=True)

    # -------------------------------------------------------------
    # [결제하기] 단일 진입점 및 모달 결제 처리
    # -------------------------------------------------------------
    def on_click_pay_submit(self):
        if not self.btn_pay_submit.isEnabled():
            return
        self.btn_pay_submit.setEnabled(False)
        try:
            if not self.cart_items:
                CustomAlertDialog("결제 오류", "장바구니에 담긴 시술이 없습니다.", self).exec()
                return

            if self.selected_customer and self.selected_customer.get("is_consent", 0) == 0:
                c_name = self.selected_customer.get("name", "")
                c_phone = self.selected_customer.get("phone", "")

                consent_dialog = CustomConsentDialog(c_name, c_phone, self)
                if consent_dialog.exec() == QDialog.Accepted:
                    is_mkt = 1 if consent_dialog.chk_marketing.isChecked() else 0
                    cust_id = self.selected_customer["id"]

                    self.db_manager.update_customer_consent(cust_id, is_consent=1, is_marketing_consent=is_mkt)
                    self.selected_customer["is_consent"] = 1
                    self.selected_customer["is_marketing_consent"] = is_mkt
                else:
                    CustomAlertDialog("결제 중단", "개인정보 수집 및 이용 동의가 완료되지 않아 결제가 취소되었습니다.", self).exec()
                    return

            self.sync_balances_and_status(reset_received=False)

            use_prepaid = self._parse_int(self.txt_use_prepaid.text())
            use_point = self._parse_int(self.txt_use_point.text())

            # Case 1: 선결제·포인트 전액 차감으로 카드/현금 받을 금액이 0원인 경우
            if self.remaining_amount <= 0:
                confirm_modal = ZeroAmountConfirmModal(self.total_amount, use_prepaid, use_point, self)
                if confirm_modal.exec() == QDialog.Accepted:
                    self._finalize_sale_to_db(change_amt=0)
                return

            # Case 2: 카드/현금으로 결제할 잔액이 남아있는 경우
            received_val = self._parse_int(self.txt_received_amount.text())
            if received_val <= 0:
                CustomAlertDialog("결제 오류", "받을 금액(카드/현금)을 입력해 주세요.", self).exec()
                return

            pay_amt = min(received_val, self.remaining_amount)
            change_amt = max(0, received_val - self.remaining_amount)

            method_modal = PaymentMethodModal(pay_amt, self)
            if method_modal.exec() != QDialog.Accepted or not method_modal.selected_method:
                return

            chosen_method = method_modal.selected_method
            self.payments_history.append({"method": chosen_method, "amount": pay_amt})
            self.remaining_amount -= pay_amt

            history_str = " | ".join([f"{p['method']} {p['amount']:,}원" for p in self.payments_history])
            self.lbl_history_summary.setText(f"결제 내역: {history_str}")
            self.history_scroll.setVisible(True)
            QTimer.singleShot(
                0,
                lambda: self.history_scroll.horizontalScrollBar().setValue(
                    self.history_scroll.horizontalScrollBar().maximum()
                ),
            )

            if self.remaining_amount <= 0:
                self._finalize_sale_to_db(change_amt=change_amt)
            else:
                CustomAlertDialog(
                    "부분 결제 완료",
                    f"[{chosen_method}] {pay_amt:,}원 결제 승인되었습니다.\n남은 결제 금액: {self.remaining_amount:,}원",
                    self
                ).exec()
                self.sync_balances_and_status(reset_received=True)
        finally:
            self.btn_pay_submit.setEnabled(True)

    def _finalize_sale_to_db(self, change_amt: int = 0):
        """최종 결제 수단 합산 후 DB 저장, 예약 방문완료 확정, 선결제 안내 문자 자동 발송"""
        use_prepaid = self._parse_int(self.txt_use_prepaid.text())
        use_point = self._parse_int(self.txt_use_point.text())
        earned_point, charged_prepaid = self.calculate_expected_rewards()

        final_payments = list(self.payments_history)
        if use_prepaid > 0:
            final_payments.append({"method": "선결제", "amount": use_prepaid})
        if use_point > 0:
            final_payments.append({"method": "포인트", "amount": use_point})

        cust_id = self.selected_customer["id"]
        cust_name = self.selected_customer.get("name", "")
        cust_phone = self.selected_customer.get("phone", "")
        new_memo = self.txt_info_memo.toPlainText().strip()
        designer_id = self.cb_designer.currentData()
        duration_minutes = self.spn_duration.value()
        selected_date = self.date_visit.date().toString("yyyy-MM-dd")
        current_time_str = datetime.now().strftime("%H:%M:%S")
        visited_at_str = f"{selected_date} {current_time_str}"

        save_success = self.db_manager.record_sale(
            customer_id=cust_id,
            user_id=designer_id,
            duration_minutes=duration_minutes,
            total_amount=self.total_amount,
            used_point=use_point,
            earned_point=earned_point,
            visited_at_str=visited_at_str,
            memo=new_memo,
            cart_items=self.cart_items,
            payments_history=final_payments,
            used_prepaid=use_prepaid,
            charged_prepaid=charged_prepaid
        )

        if not save_success:
            CustomAlertDialog("저장 오류", "DB 매출 저장 중 오류가 발생했습니다.", self).exec()
            return

        if getattr(self, "pending_reservation_id", None):
            self.db_manager.update_reservation_status(self.pending_reservation_id, "방문완료")
            self.pending_reservation_id = None

        prev_prepaid = self.selected_customer.get("prepaid_balance", 0)
        prev_point = self.selected_customer.get("point", 0)
        final_prepaid = max(0, prev_prepaid - use_prepaid + charged_prepaid)
        final_point = max(0, prev_point - use_point + earned_point)

        sms_queued = self._trigger_prepaid_sms(
            customer_name=cust_name,
            customer_phone=cust_phone,
            visited_at_str=visited_at_str,
            cart_items=list(self.cart_items),
            use_prepaid=use_prepaid,
            charged_prepaid=charged_prepaid,
            final_prepaid=final_prepaid,
        )

        msg = f"결제가 성공적으로 완료되었습니다!\n\n• 총 결제 금액: {self.total_amount:,}원"
        if use_prepaid > 0:
            msg += f"\n• 선결제 차감: -{use_prepaid:,}원"
        if charged_prepaid > 0:
            msg += f"\n• 선결제 충전: +{charged_prepaid:,}원"
        if use_point > 0:
            msg += f"\n• 포인트 사용: -{use_point:,} P"
        if earned_point > 0:
            msg += f"\n• 일반 포인트 적립: +{earned_point:,} P"

        msg += f"\n\n• 최종 선결제 잔액: {final_prepaid:,}원"
        msg += f"\n• 최종 보유 포인트: {final_point:,} P"

        if change_amt > 0:
            msg += f"\n\n※ 거스름돈: {change_amt:,}원"
        if sms_queued:
            msg += "\n\n※ 고객 휴대폰으로 선결제 안내 문자가 자동 발송됩니다."

        CustomAlertDialog("결제 완료", msg, self).exec()

        self.load_customer_list()
        self.clear_customer_selection()

    def _trigger_prepaid_sms(
        self,
        customer_name: str,
        customer_phone: str,
        visited_at_str: str,
        cart_items: list,
        use_prepaid: int,
        charged_prepaid: int,
        final_prepaid: int,
    ) -> bool:
        """선결제 사용/충전 발생 시 설정에 따라 백그라운드로 안내 문자 발송"""
        if use_prepaid <= 0 and charged_prepaid <= 0:
            return False

        if self.db_manager.get_setting("sms_enabled", default="1") != "1":
            return False

        relay_url, relay_api_key = resolve_relay_config(self.db_manager)
        api_key, api_secret = resolve_solapi_credentials(self.db_manager)
        sender_phone = self.db_manager.get_setting("sms_sender_phone", default="").strip()
        shop_name = self.db_manager.get_setting("shop_name", default="").strip() or "헤어살롱"

        has_relay = bool(relay_url and relay_api_key)
        has_direct = bool(api_key and api_secret)
        if (not has_relay and not has_direct) or not sender_phone or not customer_phone:
            return False

        non_prepaid_items = [i for i in cart_items if i.get("category_name") != "선결제"]
        target_items = non_prepaid_items if non_prepaid_items else cart_items
        service_names = [
            f"{i['name']}({i['qty']}개)" if i.get("qty", 1) > 1 else i["name"]
            for i in target_items
        ]
        service_str = ", ".join(service_names) if service_names else "시술"

        context = {
            "매장명": shop_name,
            "고객명": customer_name,
            "방문일시": visited_at_str[:16],
            "시술명": service_str,
            "사용금액": f"{use_prepaid:,}",
            "충전금액": f"{charged_prepaid:,}",
            "잔여금액": f"{final_prepaid:,}",
        }

        messages_to_send = []
        if use_prepaid > 0:
            tpl_use = (
                self.db_manager.get_setting("sms_tpl_use", "")
                or self.db_manager.get_setting("sms_template_use", "")
                or DEFAULT_TEMPLATES["use"]
            )
            messages_to_send.append(("선결제 사용", render_sms_template(tpl_use, context)))

        if charged_prepaid > 0:
            tpl_charge = (
                self.db_manager.get_setting("sms_tpl_charge", "")
                or self.db_manager.get_setting("sms_template_charge", "")
                or DEFAULT_TEMPLATES["charge"]
            )
            messages_to_send.append(("선결제 충전", render_sms_template(tpl_charge, context)))

        for label, text in messages_to_send:
            worker = SmsSendWorker(
                api_key=api_key,
                api_secret=api_secret,
                sender_phone=sender_phone,
                to_phone=customer_phone,
                text=text,
                relay_url=relay_url,
                relay_api_key=relay_api_key,
                parent=self,
            )
            worker.finished_signal.connect(
                lambda ok, err_msg, sms_type=label, w=worker: self._on_auto_sms_finished(ok, err_msg, sms_type, w)
            )
            self._sms_workers.append(worker)
            worker.start()

        return len(messages_to_send) > 0

    def _on_auto_sms_finished(self, ok: bool, msg: str, sms_type: str, worker: SmsSendWorker):
        """백그라운드 자동 문자 발송 완료 콜백 (실패 시에만 경고 팝업 노출)"""
        if worker in self._sms_workers:
            self._sms_workers.remove(worker)
        worker.deleteLater()

        if not ok:
            CustomAlertDialog(
                "안내 문자 발송 실패",
                f"매출 결제는 정상 저장되었으나\n[{sms_type}] 안내 문자 발송에 실패했습니다.\n\n사유: {msg}",
                self,
            ).exec()

    def load_from_reservation(self, payload: dict):
        """예약 관리 화면에서 [결제 등록] 클릭 시 고객 자동 선택 및 시술 장바구니 세팅"""
        self.load_customer_list()
        self.load_menu_data()
        self.load_designers()

        res_id = payload.get("reservation_id")
        cust_id = payload.get("customer_id")
        target_cust = None

        if cust_id:
            target_cust = next((c for c in self.all_customers if int(c["id"]) == int(cust_id)), None)

        if target_cust is None:
            guest_name = (payload.get("customer_name") or "").strip()
            guest_phone = (payload.get("customer_phone") or "").strip()

            if not guest_phone:
                QTimer.singleShot(50, lambda: CustomAlertDialog(
                    "연락처 필요",
                    "미등록 고객의 전화번호가 없어 정식 고객 등록을 진행할 수 없습니다.\n예약 상세에서 연락처를 먼저 입력해 주세요.",
                    self,
                ).exec())
                return

            existing = next((c for c in self.all_customers if c["phone"] == guest_phone), None)
            if existing:
                if res_id:
                    self.db_manager.link_reservation_to_customer(res_id, existing["id"])
                target_cust = existing
            else:
                def _prompt_consent_and_proceed():
                    consent_dialog = CustomConsentDialog(guest_name, guest_phone, self)
                    if consent_dialog.exec() != QDialog.Accepted:
                        CustomAlertDialog(
                            "결제 중단",
                            "개인정보 수집 및 이용 동의가 완료되지 않아 결제 등록을 취소합니다.",
                            self,
                        ).exec()
                        return

                    is_mkt = 1 if consent_dialog.chk_marketing.isChecked() else 0
                    ok, err_msg = self.db_manager.add_customer(
                        name=guest_name,
                        phone=guest_phone,
                        memo=payload.get("memo", ""),
                        is_consent=1,
                        is_marketing_consent=is_mkt,
                    )
                    if not ok:
                        CustomAlertDialog("고객 등록 오류", err_msg, self).exec()
                        return

                    self.load_customer_list()
                    new_cust = next((c for c in self.all_customers if c["phone"] == guest_phone), None)
                    if new_cust:
                        if res_id:
                            self.db_manager.link_reservation_to_customer(res_id, new_cust["id"])
                        self._apply_reservation_to_dashboard(payload, new_cust)

                QTimer.singleShot(50, _prompt_consent_and_proceed)
                return

        self._apply_reservation_to_dashboard(payload, target_cust)

    def _apply_reservation_to_dashboard(self, payload: dict, target_cust: dict):
        """확정된 고객 정보와 예약 시술 항목을 결제 대시보드(Page 1)에 즉시 반영"""
        self.pending_reservation_id = payload.get("reservation_id")

        self.selected_customer = dict(target_cust)
        self.lbl_info_name.setText(self.selected_customer["name"])
        self.lbl_info_phone.setText(self.selected_customer["phone"])

        combined_memo = payload.get("memo") or self.selected_customer.get("memo", "") or ""
        self.txt_info_memo.setPlainText(combined_memo)
        self.load_customer_recent_history(self.selected_customer["id"])

        avail_prepaid = self.selected_customer.get("prepaid_balance", 0)
        avail_point = self.selected_customer.get("point", 0)
        self.lbl_avail_prepaid.setText(f"{avail_prepaid:,}원 중")
        self.lbl_avail_point.setText(f"{avail_point:,}P 중")

        user_id = payload.get("user_id")
        if user_id:
            d_idx = self.cb_designer.findData(user_id)
            if d_idx >= 0:
                self.cb_designer.setCurrentIndex(d_idx)

        self.cart_items.clear()
        self.payments_history.clear()
        self._set_deduction_inputs(0, 0)
        self.lbl_history_summary.setText("")
        self.history_scroll.setVisible(False)

        service_lookup = {}
        for cat_name, svc_list in self.services_map.items():
            for s in svc_list:
                service_lookup[s["id"]] = (s, cat_name)

        for sid in payload.get("service_ids", []):
            if sid in service_lookup:
                svc_obj, cat_name = service_lookup[sid]
                self.add_to_cart(svc_obj, cat_name, update_duration=False)

        if not payload.get("service_ids"):
            self.update_cart_table(update_duration=False)

        dur = int(payload.get("duration_minutes") or 30)
        self.spn_duration.setValue(dur)

        self.main_stack.setCurrentIndex(1)
        self.page_changed.emit(True)