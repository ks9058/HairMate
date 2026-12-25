import re
from PySide6.QtWidgets import (
    QDialog, QFrame, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QCheckBox, QHeaderView, QScrollArea,
    QCalendarWidget, QMenu, QToolButton
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QColor, QPainter, QPainterPath, QTextDocument
from ui.theme import Colors, Styles


# =============================================================================
# 1. 공통 포맷팅 및 위젯 유틸 함수
# =============================================================================
def format_korean_phone(raw_text: str) -> str:
    """숫자만 추출하여 한국 전화번호 형식(010-1234-5678 / 02-123-4567 등)으로 자동 하이픈 포맷팅"""
    digits = re.sub(r"\D", "", raw_text or "")[:11]
    if not digits:
        return ""
    if digits.startswith("02"):
        if len(digits) <= 2:
            return digits
        elif len(digits) <= 5:
            return f"{digits[:2]}-{digits[2:]}"
        elif len(digits) <= 9:
            return f"{digits[:2]}-{digits[2:-4]}-{digits[-4:]}"
        else:
            return f"{digits[:2]}-{digits[2:6]}-{digits[6:10]}"
    else:
        if len(digits) <= 3:
            return digits
        elif len(digits) <= 7:
            return f"{digits[:3]}-{digits[3:]}"
        else:
            return f"{digits[:3]}-{digits[3:-4]}-{digits[-4:]}"


def format_designer_label(name: str, position: str = "") -> str:
    """디자이너 표기 통일: '이름 (직급)'"""
    name_str = (name or "").strip()
    pos_str = (position or "").strip()
    return f"{name_str} ({pos_str})" if pos_str else name_str


def enable_year_dropdown_calendar(calendar: QCalendarWidget, start_year: int = 2020, end_year: int = 2035):
    """QCalendarWidget의 연도 버튼을 위/아래 스핀박스 대신 아래로 펼쳐지는 메뉴로 전환"""
    if calendar is None:
        return
    year_btn = calendar.findChild(QToolButton, "qt_calendar_yearbutton")
    if year_btn is None:
        return

    year_btn.setPopupMode(QToolButton.InstantPopup)
    menu = QMenu(year_btn)
    menu.setStyleSheet(f"""
        QMenu {{
            background-color: {Colors.WHITE};
            color: {Colors.TEXT_MAIN};
            border: 1px solid {Colors.BORDER_MID};
            font-size: 12px;
        }}
        QMenu::item {{
            padding: 6px 22px;
        }}
        QMenu::item:selected {{
            background-color: {Colors.SELECTED_BG};
            color: {Colors.TEXT_MAIN};
            font-weight: bold;
        }}
    """)

    for y in range(start_year, end_year + 1):
        act = menu.addAction(f"{y}년")
        act.triggered.connect(lambda checked=False, yr=y, cal=calendar: cal.setCurrentPage(yr, cal.monthShown()))

    year_btn.setMenu(menu)


# =============================================================================
# 2. 공통 커스텀 위젯
# =============================================================================
class RoundedHeader(QHeaderView):
    """
    상단 양쪽 모서리 라운드 커스텀 테이블 헤더 뷰
    - highlight_star=True: 헤더 텍스트의 '*'를 노란색(#FFD700)으로 강조 (기존 YellowStarHeader 호환)
    - fix_seam=True: 이웃 컬럼 사이 1px 틈새 방지 (기존 RoundedTableHeader 호환)
    """

    def __init__(self, orientation, parent=None, highlight_star: bool = False, fix_seam: bool = False):
        super().__init__(orientation, parent)
        self.highlight_star = highlight_star
        self.fix_seam = fix_seam
        self.setDefaultAlignment(Qt.AlignCenter)

    def paintSection(self, painter, rect, logicalIndex):
        painter.save()

        r = 8.0
        count = self.count()
        x = float(rect.x())
        y = float(rect.y())
        w = float(rect.width()) + (1.0 if (self.fix_seam and logicalIndex < count - 1) else 0.0)
        h = float(rect.height())

        if self.fix_seam:
            if logicalIndex == 0 or logicalIndex == count - 1 or count == 1:
                painter.setRenderHint(QPainter.Antialiasing, True)
            else:
                painter.setRenderHint(QPainter.Antialiasing, False)

        path = QPainterPath()
        if count == 1:
            path.moveTo(x + r, y)
            path.lineTo(x + w - r, y)
            path.quadTo(x + w, y, x + w, y + r)
            path.lineTo(x + w, y + h)
            path.lineTo(x, y + h)
            path.lineTo(x, y + r)
            path.quadTo(x, y, x + r, y)
        elif logicalIndex == 0:
            path.moveTo(x + r, y)
            path.lineTo(x + w, y)
            path.lineTo(x + w, y + h)
            path.lineTo(x, y + h)
            path.lineTo(x, y + r)
            path.quadTo(x, y, x + r, y)
        elif logicalIndex == count - 1:
            path.moveTo(x, y)
            path.lineTo(x + w - r, y)
            path.quadTo(x + w, y, x + w, y + r)
            path.lineTo(x + w, y + h)
            path.lineTo(x, y + h)
            path.closeSubpath()
        else:
            path.addRect(x, y, w, h)

        painter.fillPath(path, QColor(Colors.PRIMARY))

        text = self.model().headerData(logicalIndex, self.orientation(), Qt.DisplayRole)
        if text:
            display_text = str(text)
            if self.highlight_star:
                display_text = display_text.replace("*", " <font color='#FFD700'>*</font>")
            doc = QTextDocument()
            doc.setHtml(
                f"<div style='color: #FFFFFF; font-weight: bold; font-size: 13px; text-align: center;'>{display_text}</div>"
            )
            doc.setTextWidth(rect.width())
            y_offset = (rect.height() - doc.size().height()) / 2
            painter.translate(rect.x(), rect.y() + y_offset)
            doc.drawContents(painter)

        painter.restore()


class HorizontalScrollArea(QScrollArea):
    """마우스 휠 조작 시 가로로 스크롤되는 커스텀 QScrollArea"""

    def __init__(self, parent=None, apply_default_style: bool = False):
        super().__init__(parent)
        if apply_default_style:
            self.setWidgetResizable(True)
            self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            self.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
            self.setStyleSheet(Styles.SLIM_H_SCROLLBAR)

    def wheelEvent(self, event):
        delta = event.angleDelta().y()
        if delta != 0:
            self.horizontalScrollBar().setValue(
                self.horizontalScrollBar().value() - delta
            )
            event.accept()
        else:
            super().wheelEvent(event)


# =============================================================================
# 3. 공통 커스텀 다이얼로그
# =============================================================================
class CustomAlertDialog(QDialog):
    """HairMate 테마가 적용된 공통 알림/경고 팝업 (기존 UI 완전 유지)"""

    def __init__(self, title: str, message: str, parent=None, min_width: int = 460):
        super().__init__(parent)
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setMinimumWidth(min_width)

        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(5, 5, 5, 5)

        container = QFrame(self)
        container.setStyleSheet(Styles.MODAL_CONTAINER)
        c_layout = QVBoxLayout(container)
        c_layout.setContentsMargins(35, 30, 35, 25)
        c_layout.setSpacing(22)

        formatted_msg = message.replace("\n", "<br>")
        lbl_msg = QLabel(
            f"<div style='line-height: 150%; text-align: center;'>{formatted_msg}</div>",
            container,
        )
        lbl_msg.setFont(QFont("Inter", 13, QFont.Bold))
        lbl_msg.setAlignment(Qt.AlignCenter)
        lbl_msg.setStyleSheet(f"border: none; background: transparent; color: {Colors.TEXT_MAIN};")

        btn_layout = QHBoxLayout()
        btn_layout.setAlignment(Qt.AlignCenter)

        btn_confirm = QPushButton("확인", container)
        btn_confirm.setFixedSize(130, 42)
        btn_confirm.setCursor(Qt.PointingHandCursor)
        btn_confirm.setFont(QFont("Inter", 12, QFont.Bold))
        btn_confirm.setStyleSheet(Styles.primary_btn(radius=8))
        btn_confirm.clicked.connect(self.accept)

        btn_layout.addWidget(btn_confirm)
        c_layout.addWidget(lbl_msg)
        c_layout.addLayout(btn_layout)
        outer_layout.addWidget(container)


class CustomConfirmDialog(QDialog):
    """
    공통 확인/취소 모달 팝업
    - 기존 화면별 확인 팝업(고객 삭제, 직원 삭제, 결제 취소, 백업 확인 등)의 크기·버튼 색상을 그대로 유지
    """

    def __init__(
        self,
        title: str,
        message: str,
        parent=None,
        confirm_text: str = "확인",
        cancel_text: str = "취소",
        width: int = 480,
        height: int = 200,
        outline_confirm: bool = True,
        danger: bool = False,
        show_title: bool = False,
    ):
        super().__init__(parent)
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setFixedSize(width, height)

        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(5, 5, 5, 5)

        container = QFrame(self)
        container.setStyleSheet(Styles.MODAL_CONTAINER)
        c_layout = QVBoxLayout(container)
        c_layout.setContentsMargins(30, 26, 30, 24)
        c_layout.setSpacing(20)

        if show_title and title:
            lbl_title = QLabel(title, container)
            lbl_title.setFont(QFont("Inter", 14, QFont.Weight.Bold))
            lbl_title.setAlignment(Qt.AlignCenter)
            lbl_title.setStyleSheet(f"border: none; background: transparent; color: {Colors.TEXT_SLATE};")
            c_layout.addWidget(lbl_title)

        lbl_msg = QLabel(message, container)
        lbl_msg.setFont(QFont("Inter", 13 if not show_title else 11, QFont.Bold if not show_title else QFont.Normal))
        lbl_msg.setAlignment(Qt.AlignCenter)
        lbl_msg.setWordWrap(True)
        lbl_msg.setStyleSheet(f"border: none; background: transparent; color: {Colors.TEXT_MAIN};")
        c_layout.addWidget(lbl_msg, 1)

        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(14)
        btn_layout.setAlignment(Qt.AlignCenter)

        btn_confirm = QPushButton(confirm_text, container)
        btn_confirm.setFixedSize(130, 42)
        btn_confirm.setCursor(Qt.PointingHandCursor)
        btn_confirm.setFont(QFont("Inter", 12, QFont.Bold))
        if danger:
            btn_confirm.setStyleSheet(f"""
                QPushButton {{
                    background-color: {Colors.DANGER_RED};
                    color: {Colors.WHITE};
                    border: none;
                    border-radius: 8px;
                }}
                QPushButton:hover {{
                    background-color: {Colors.DANGER_RED_HOVER};
                }}
            """)
        elif outline_confirm:
            btn_confirm.setStyleSheet(Styles.outline_primary_btn(radius=8))
        else:
            btn_confirm.setStyleSheet(Styles.primary_btn(radius=8))
        btn_confirm.clicked.connect(self.accept)

        btn_cancel = QPushButton(cancel_text, container)
        btn_cancel.setFixedSize(130, 42)
        btn_cancel.setCursor(Qt.PointingHandCursor)
        btn_cancel.setFont(QFont("Inter", 12, QFont.Bold))
        if outline_confirm and not danger:
            btn_cancel.setStyleSheet(Styles.primary_btn(radius=8))
        else:
            btn_cancel.setStyleSheet(Styles.neutral_btn(radius=8))
        btn_cancel.clicked.connect(self.reject)

        btn_layout.addWidget(btn_confirm)
        btn_layout.addWidget(btn_cancel)
        c_layout.addLayout(btn_layout)
        outer_layout.addWidget(container)


class CustomConsentDialog(QDialog):
    """개인정보 수집 및 선택 마케팅 동의 확인 모달 (고객관리 · 결제등록 공용)"""

    def __init__(self, name: str, phone: str, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setFixedSize(500, 480)

        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(5, 5, 5, 5)

        container = QFrame(self)
        container.setStyleSheet(Styles.MODAL_CONTAINER)
        c_layout = QVBoxLayout(container)
        c_layout.setContentsMargins(28, 24, 28, 22)
        c_layout.setSpacing(14)

        lbl_title = QLabel("개인정보 수집 및 마케팅 동의", container)
        lbl_title.setFont(QFont("Inter", 15, QFont.Bold))
        lbl_title.setAlignment(Qt.AlignCenter)
        lbl_title.setStyleSheet(
            f"border: none; background: transparent; color: {Colors.TEXT_MAIN}; font-weight: bold;"
        )
        c_layout.addWidget(lbl_title)

        info_box = QFrame(container)
        info_box.setStyleSheet(
            f"background-color: {Colors.SURFACE_LIGHT}; border-radius: 8px; border: 1px solid {Colors.BORDER_LIGHT};"
        )
        i_layout = QVBoxLayout(info_box)
        i_layout.setContentsMargins(16, 12, 16, 12)
        i_layout.setSpacing(6)

        terms_html = f"""
        <div style='line-height: 145%; font-size: 11.5px; color: #222222;'>
            <b>• 대상 고객 :</b> {name} ({phone})<br>
            <b>[필수] 수집·이용 목적 :</b> 고객 관리, 시술 이력 조회, 포인트 적립/차감<br>
            <b>[필수] 수집 항목 :</b> 성명, 전화번호, 시술 및 결제 내역<br>
            <b>[필수] 보유 및 이용 기간 :</b> 회원 탈퇴 또는 고객 정보 삭제 시까지<br>
            <b>[선택] 마케팅 활용 :</b> 할인 쿠폰, 이벤트 홍보, 신규 시술 광고 SMS 발송
        </div>
        """
        lbl_terms = QLabel(terms_html, info_box)
        lbl_terms.setWordWrap(True)
        lbl_terms.setStyleSheet("border: none; background: transparent;")
        i_layout.addWidget(lbl_terms)
        c_layout.addWidget(info_box)

        self.chk_consent = QCheckBox(" [필수] 개인정보 수집 및 이용에 동의합니다.", container)
        self.chk_consent.setFont(QFont("Inter", 11, QFont.Bold))
        self.chk_consent.setCursor(Qt.PointingHandCursor)
        self.chk_consent.setStyleSheet(Styles.checkbox(text_color=Colors.TEXT_MAIN, size=18, radius=4))
        c_layout.addWidget(self.chk_consent)

        self.chk_marketing = QCheckBox(" [선택] 마케팅 활용 및 광고성 정보 수신에 동의합니다.", container)
        self.chk_marketing.setFont(QFont("Inter", 11, QFont.Bold))
        self.chk_marketing.setCursor(Qt.PointingHandCursor)
        self.chk_marketing.setStyleSheet(Styles.checkbox(text_color=Colors.PRIMARY_DARK_TEXT, size=18, radius=4))
        c_layout.addWidget(self.chk_marketing)

        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(12)

        btn_confirm = QPushButton("동의 완료", container)
        btn_confirm.setFixedHeight(42)
        btn_confirm.setCursor(Qt.PointingHandCursor)
        btn_confirm.setFont(QFont("Inter", 12, QFont.Bold))
        btn_confirm.setStyleSheet(Styles.primary_btn(radius=8))
        btn_confirm.clicked.connect(self.on_confirm)

        btn_cancel = QPushButton("취소", container)
        btn_cancel.setFixedHeight(42)
        btn_cancel.setCursor(Qt.PointingHandCursor)
        btn_cancel.setFont(QFont("Inter", 12, QFont.Bold))
        btn_cancel.setStyleSheet(Styles.neutral_btn(radius=8))
        btn_cancel.clicked.connect(self.reject)

        btn_layout.addWidget(btn_confirm, 1)
        btn_layout.addWidget(btn_cancel, 1)
        c_layout.addLayout(btn_layout)

        outer_layout.addWidget(container)

    def on_confirm(self):
        if not self.chk_consent.isChecked():
            CustomAlertDialog("동의 필요", "[필수] 개인정보 수집 및 이용 동의 항목에 체크해 주세요.", self).exec()
            return
        self.accept()