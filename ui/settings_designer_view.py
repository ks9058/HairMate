from PySide6.QtWidgets import (
    QWidget, QHBoxLayout, QVBoxLayout, QLabel, QLineEdit,
    QPushButton, QTableWidget, QTableWidgetItem, QHeaderView,
    QFrame, QAbstractItemView, QDialog
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from ui.theme import Colors, Styles, get_icon
from ui.common_widgets import (
    CustomAlertDialog, CustomConfirmDialog, RoundedHeader, format_korean_phone
)
from core.db_manager import DBManager


class SettingsDesignerView(QWidget):
    """설정 > 디자이너/직원 관리 뷰"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.db_manager = DBManager()
        self.selected_user_id = None
        self.all_designers = []
        self.original_designer_state = None

        self.setup_ui()
        self.load_designer_list()

    def setup_ui(self):
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(40, 26, 40, 26)
        root_layout.setSpacing(20)

        # 0. 상단 페이지 헤더 (다른 설정 화면과 위치 및 글자 크기 통일)
        header_box = QVBoxLayout()
        header_box.setSpacing(6)

        lbl_page_title = QLabel("디자이너 및 직원 관리", self)
        lbl_page_title.setFont(QFont("Inter", 22, QFont.Weight.Bold))
        lbl_page_title.setStyleSheet(f"color: {Colors.TEXT_MAIN}; border: none;")

        lbl_page_sub = QLabel(
            "매장 디자이너 및 직원을 신규 등록하거나 기존 직원의 이름·연락처·직급 정보를 수정·삭제할 수 있습니다.",
            self
        )
        lbl_page_sub.setFont(QFont("Inter", 11))
        lbl_page_sub.setStyleSheet(f"color: {Colors.TEXT_SUB}; border: none;")

        header_box.addWidget(lbl_page_title)
        header_box.addWidget(lbl_page_sub)
        root_layout.addLayout(header_box)

        # 하단 좌/우 분할 메인 영역
        main_layout = QHBoxLayout()
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(20)

        # -------------------------------------------------------------
        # 1. 좌측 디자이너 목록 & 검색 패널
        # -------------------------------------------------------------
        left_outer = QFrame(self)
        left_outer.setStyleSheet(Styles.PANEL_OUTER)
        left_outer.setAttribute(Qt.WA_StyledBackground, True)

        left_layout = QVBoxLayout(left_outer)
        left_layout.setContentsMargins(8, 8, 8, 8)
        left_layout.setSpacing(8)

        # 1.1 검색바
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
        self.txt_search.setStyleSheet(f"""
            QLineEdit {{
                border: none;
                background-color: transparent;
                color: {Colors.TEXT_MAIN};
            }}
        """)
        self.txt_search.textChanged.connect(self.filter_designer_list)

        search_layout.addWidget(lbl_search_icon)
        search_layout.addWidget(self.txt_search, 1)

        left_layout.addWidget(search_box)

        # 1.2 테이블 위젯
        table_container = QFrame(left_outer)
        table_container.setStyleSheet(Styles.PANEL_INNER)
        table_container.setAttribute(Qt.WA_StyledBackground, True)

        table_layout = QVBoxLayout(table_container)
        table_layout.setContentsMargins(0, 0, 0, 0)

        self.table = QTableWidget(table_container)

        custom_header = RoundedHeader(Qt.Horizontal, self.table)
        custom_header.setFixedHeight(40)
        self.table.setHorizontalHeader(custom_header)

        self.table.setColumnCount(4)
        self.table.setHorizontalHeaderLabels(["번호", "이름", "전화번호", "직급"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setFocusPolicy(Qt.NoFocus)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.table.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)

        self.table.setStyleSheet(f"""
            QTableWidget {{
                border: none;
                background-color: {Colors.WHITE};
                border-radius: 6px;
                font-size: 13px;
                color: {Colors.TEXT_MAIN};
                outline: none;
            }}
            QTableWidget::item {{
                border-bottom: 1px solid {Colors.BORDER_LIGHT};
                border-left: none;
                border-right: none;
                padding: 8px;
                outline: none;
            }}
            QTableWidget::item:focus {{
                border-bottom: 1px solid {Colors.BORDER_LIGHT};
                outline: none;
            }}
            QTableWidget::item:selected {{
                background-color: {Colors.SELECTED_BG};
                color: {Colors.TEXT_MAIN};
                font-weight: bold;
                outline: none;
            }}

            QScrollBar:vertical {{
                border: none;
                background: #F2F2F2;
                width: 8px;
                margin: 0px;
                border-radius: 4px;
            }}
            QScrollBar::handle:vertical {{
                background: {Colors.BORDER_INPUT};
                min-height: 25px;
                border-radius: 4px;
            }}
            QScrollBar::handle:vertical:hover {{
                background: {Colors.PRIMARY};
            }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
                border: none;
                background: none;
                height: 0px;
            }}
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
                background: none;
            }}
        """)

        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.Fixed)

        self.table.itemSelectionChanged.connect(self.on_table_selection_changed)
        table_layout.addWidget(self.table)

        left_layout.addWidget(table_container, 1)
        main_layout.addWidget(left_outer, 3)

        # -------------------------------------------------------------
        # 2. 우측 입력/수정/삭제 폼 패널
        # -------------------------------------------------------------
        right_container = QWidget(self)
        right_container.setFixedWidth(380)
        right_layout = QVBoxLayout(right_container)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(16)

        right_layout.addStretch(1)

        # 메인 타이틀
        self.lbl_form_title = QLabel("신규 직원 등록", right_container)
        self.lbl_form_title.setFont(QFont("Inter", 20, QFont.Bold))
        self.lbl_form_title.setStyleSheet(f"color: {Colors.TEXT_MAIN}; background: transparent;")
        self.lbl_form_title.setAlignment(Qt.AlignCenter)
        right_layout.addWidget(self.lbl_form_title)

        # 회색 둥근 외부 박스
        right_outer = QFrame(right_container)
        right_outer.setStyleSheet(Styles.PANEL_OUTER)
        right_outer.setAttribute(Qt.WA_StyledBackground, True)

        right_outer_layout = QVBoxLayout(right_outer)
        right_outer_layout.setContentsMargins(8, 8, 8, 8)

        # 흰색 내부 폼 박스
        right_inner = QFrame(right_outer)
        right_inner.setStyleSheet(Styles.PANEL_INNER)
        right_inner.setAttribute(Qt.WA_StyledBackground, True)

        inner_layout = QVBoxLayout(right_inner)
        inner_layout.setContentsMargins(25, 30, 25, 30)
        inner_layout.setSpacing(22)

        # 2.1 이름 입력 행
        frame_name = QFrame(right_inner)
        frame_name.setStyleSheet(Styles.UNDERLINE_ROW)
        row_name = QHBoxLayout(frame_name)
        row_name.setContentsMargins(0, 0, 0, 4)
        row_name.setSpacing(10)

        lbl_name = QLabel("이름<sup style='color:red;'>*</sup> :", frame_name)
        lbl_name.setFont(QFont("Inter", 12, QFont.Bold))
        lbl_name.setStyleSheet(f"color: {Colors.TEXT_MAIN}; border: none; background: transparent;")

        self.txt_name = QLineEdit(frame_name)
        self.txt_name.setPlaceholderText("예) 홍길동")
        self.txt_name.setFont(QFont("Inter", 12))
        self.txt_name.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.txt_name.setStyleSheet(f"""
            QLineEdit {{
                border: none;
                background-color: transparent;
                color: {Colors.TEXT_MAIN};
                padding: 0px;
            }}
        """)
        self.txt_name.textChanged.connect(self.check_designer_modified)

        row_name.addWidget(lbl_name)
        row_name.addWidget(self.txt_name, 1)
        inner_layout.addWidget(frame_name)

        # 2.2 전화번호 입력 행
        frame_phone = QFrame(right_inner)
        frame_phone.setStyleSheet(Styles.UNDERLINE_ROW)
        row_phone = QHBoxLayout(frame_phone)
        row_phone.setContentsMargins(0, 0, 0, 4)
        row_phone.setSpacing(10)

        lbl_phone = QLabel("전화번호<sup style='color:red;'>*</sup> :", frame_phone)
        lbl_phone.setFont(QFont("Inter", 12, QFont.Bold))
        lbl_phone.setStyleSheet(f"color: {Colors.TEXT_MAIN}; border: none; background: transparent;")

        self.txt_phone = QLineEdit(frame_phone)
        self.txt_phone.setPlaceholderText("예) 010-1234-5678")
        self.txt_phone.setFont(QFont("Inter", 12))
        self.txt_phone.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.txt_phone.setStyleSheet(f"""
            QLineEdit {{
                border: none;
                background-color: transparent;
                color: {Colors.TEXT_MAIN};
                padding: 0px;
            }}
        """)
        self.txt_phone.textChanged.connect(self.on_phone_number_changed)

        row_phone.addWidget(lbl_phone)
        row_phone.addWidget(self.txt_phone, 1)
        inner_layout.addWidget(frame_phone)

        # 2.3 직급 입력 행
        frame_position = QFrame(right_inner)
        frame_position.setStyleSheet(Styles.UNDERLINE_ROW)
        row_position = QHBoxLayout(frame_position)
        row_position.setContentsMargins(0, 0, 0, 4)
        row_position.setSpacing(10)

        lbl_position = QLabel("직급<sup style='color:red;'>*</sup> :", frame_position)
        lbl_position.setFont(QFont("Inter", 12, QFont.Bold))
        lbl_position.setStyleSheet(f"color: {Colors.TEXT_MAIN}; border: none; background: transparent;")

        self.txt_position = QLineEdit(frame_position)
        self.txt_position.setPlaceholderText("예) 시니어 디자이너")
        self.txt_position.setFont(QFont("Inter", 12))
        self.txt_position.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.txt_position.setStyleSheet(f"""
            QLineEdit {{
                border: none;
                background-color: transparent;
                color: {Colors.TEXT_MAIN};
                padding: 0px;
            }}
        """)
        self.txt_position.textChanged.connect(self.check_designer_modified)

        row_position.addWidget(lbl_position)
        row_position.addWidget(self.txt_position, 1)
        inner_layout.addWidget(frame_position)

        right_outer_layout.addWidget(right_inner)
        right_layout.addWidget(right_outer)

        # 2.4 하단 버튼 그룹
        self.btn_submit = QPushButton("", right_container)
        self.btn_submit.setFixedHeight(48)
        self.btn_submit.setCursor(Qt.PointingHandCursor)
        self.btn_submit.setStyleSheet(Styles.primary_btn())
        btn_submit_layout = QHBoxLayout(self.btn_submit)
        btn_submit_layout.setContentsMargins(10, 0, 10, 0)
        btn_submit_layout.setAlignment(Qt.AlignCenter)

        self.lbl_btn_submit_text = QLabel("등록하기", self.btn_submit)
        self.lbl_btn_submit_text.setFont(QFont("Inter", 13, QFont.Bold))
        self.lbl_btn_submit_text.setAlignment(Qt.AlignCenter)
        self.lbl_btn_submit_text.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.lbl_btn_submit_text.setStyleSheet(f"color: {Colors.WHITE}; background: transparent; border: none;")
        btn_submit_layout.addWidget(self.lbl_btn_submit_text)

        self.btn_submit.clicked.connect(self.save_designer)

        self.btn_delete = QPushButton("직원 정보 삭제하기", right_container)
        self.btn_delete.setFixedHeight(44)
        self.btn_delete.setCursor(Qt.PointingHandCursor)
        self.btn_delete.setFont(QFont("Inter", 12, QFont.Bold))
        self.btn_delete.setStyleSheet(Styles.danger_btn(radius=8))
        self.btn_delete.setVisible(False)
        self.btn_delete.clicked.connect(self.delete_designer)

        self.btn_reset = QPushButton("← 신규 등록 모드", right_container)
        self.btn_reset.setCursor(Qt.PointingHandCursor)
        self.btn_reset.setStyleSheet(f"color: {Colors.TEXT_MUTED}; border: none; font-size: 12px; font-weight: bold;")
        self.btn_reset.setVisible(False)
        self.btn_reset.clicked.connect(self.reset_form)

        right_layout.addWidget(self.btn_submit)
        right_layout.addWidget(self.btn_delete)
        right_layout.addWidget(self.btn_reset)

        right_layout.addStretch(1)

        main_layout.addWidget(right_container, 2)
        root_layout.addLayout(main_layout, 1)

    def set_submit_button_dirty(self, is_dirty: bool):
        """수정 모드에서 변경 사항 존재 여부에 따라 버튼 텍스트에 빨간색 * 표시"""
        if self.selected_user_id is None:
            self.lbl_btn_submit_text.setText("등록하기")
        elif is_dirty:
            self.lbl_btn_submit_text.setText(
                f"직원 정보 수정하기 <span style='color:{Colors.DIRTY_STAR}; font-weight:bold;'>*</span>"
            )
        else:
            self.lbl_btn_submit_text.setText("직원 정보 수정하기")

    def check_designer_modified(self):
        """현재 입력된 직원 정보가 초기 로드된 상태와 다른지 확인"""
        if self.selected_user_id is None or not self.original_designer_state:
            self.set_submit_button_dirty(False)
            return

        current_state = {
            "name": self.txt_name.text(),
            "phone": self.txt_phone.text(),
            "position": self.txt_position.text(),
        }
        self.set_submit_button_dirty(current_state != self.original_designer_state)

    def showEvent(self, event):
        super().showEvent(event)
        self.update_table_column_widths()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.update_table_column_widths()

    def update_table_column_widths(self):
        """테이블 전체 너비를 기준 비율 1.5 : 2.5 : 3 : 3 (15%, 25%, 30%, 30%)으로 강제 지정"""
        total_width = self.table.viewport().width()
        if total_width > 0:
            w0 = int(total_width * 0.15)
            w1 = int(total_width * 0.25)
            w2 = int(total_width * 0.30)
            w3 = total_width - (w0 + w1 + w2)

            self.table.setColumnWidth(0, w0)
            self.table.setColumnWidth(1, w1)
            self.table.setColumnWidth(2, w2)
            self.table.setColumnWidth(3, w3)

    def on_phone_number_changed(self, text: str):
        """전화번호 입력 시 자동 하이픈(-) 포맷팅"""
        formatted = format_korean_phone(text)

        self.txt_phone.blockSignals(True)
        self.txt_phone.setText(formatted)
        self.txt_phone.blockSignals(False)

        self.check_designer_modified()

    def load_designer_list(self):
        """DB에서 활성 직원의 목록을 불러와 저장 및 실시간 검색 필터 적용"""
        self.all_designers = self.db_manager.get_all_designers()
        self.filter_designer_list()

    def filter_designer_list(self):
        """검색어(이름 또는 전화번호) 입력에 따른 테이블 리스트 필터링"""
        search_query = self.txt_search.text().strip().lower()
        self.table.setRowCount(0)

        row_count = 0
        for user in self.all_designers:
            name = user["name"]
            phone = user["phone"]
            position = user["position"]

            if search_query and (search_query not in name.lower() and search_query not in phone.lower()):
                continue

            self.table.insertRow(row_count)

            item_no = QTableWidgetItem(str(row_count + 1))
            item_no.setTextAlignment(Qt.AlignCenter)
            item_no.setData(Qt.UserRole, user["id"])
            self.table.setItem(row_count, 0, item_no)

            item_name = QTableWidgetItem(name)
            item_name.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(row_count, 1, item_name)

            item_phone = QTableWidgetItem(phone)
            item_phone.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(row_count, 2, item_phone)

            item_pos = QTableWidgetItem(position)
            item_pos.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(row_count, 3, item_pos)

            row_count += 1

    def on_table_selection_changed(self):
        """테이블 행 클릭 시 우측 폼을 직원 수정 모드로 전환"""
        selected_items = self.table.selectedItems()
        if not selected_items:
            return

        row = self.table.currentRow()
        user_id = self.table.item(row, 0).data(Qt.UserRole)
        name = self.table.item(row, 1).text()
        phone = self.table.item(row, 2).text()
        position = self.table.item(row, 3).text()

        self.selected_user_id = user_id
        self.txt_name.setText(name)
        self.txt_phone.setText(phone)
        self.txt_position.setText(position)

        self.original_designer_state = {
            "name": self.txt_name.text(),
            "phone": self.txt_phone.text(),
            "position": self.txt_position.text(),
        }

        self.lbl_form_title.setText("직원 정보 수정")
        self.set_submit_button_dirty(False)
        self.btn_delete.setVisible(True)
        self.btn_reset.setVisible(True)

    def reset_form(self):
        """신규 등록 모드로 전환"""
        self.selected_user_id = None
        self.original_designer_state = None
        self.table.clearSelection()
        self.txt_name.clear()
        self.txt_phone.clear()
        self.txt_position.clear()

        self.lbl_form_title.setText("신규 직원 등록")
        self.set_submit_button_dirty(False)
        self.btn_delete.setVisible(False)
        self.btn_reset.setVisible(False)

    def save_designer(self):
        """신규 등록 및 수정 처리"""
        name = self.txt_name.text().strip()
        phone = self.txt_phone.text().strip()
        position = self.txt_position.text().strip()

        if not name:
            CustomAlertDialog("입력 오류", "이름을 입력해 주세요.", self).exec()
            self.txt_name.setFocus()
            return

        if not phone:
            CustomAlertDialog("입력 오류", "전화번호를 입력해 주세요.", self).exec()
            self.txt_phone.setFocus()
            return

        if not position:
            CustomAlertDialog("입력 오류", "직급을 입력해 주세요.", self).exec()
            self.txt_position.setFocus()
            return

        if self.selected_user_id is None:
            success, err_msg = self.db_manager.add_designer(name, phone, position)
            if success:
                CustomAlertDialog("등록 완료", f"'{name}' 직원이 성공적으로 등록되었습니다.", self).exec()
                self.load_designer_list()
                self.reset_form()
            else:
                CustomAlertDialog("오류", f"직원 등록 중 오류가 발생했습니다.\n\n[상세 내용]: {err_msg}", self).exec()
        else:
            success, err_msg = self.db_manager.update_designer(self.selected_user_id, name, phone, position)
            if success:
                CustomAlertDialog("수정 완료", f"'{name}' 직원의 정보가 수정되었습니다.", self).exec()
                self.load_designer_list()
                self.reset_form()
            else:
                CustomAlertDialog("오류", f"직원 정보 수정 중 오류가 발생했습니다.\n\n[상세 내용]: {err_msg}", self).exec()

    def delete_designer(self):
        """커스텀 팝업 창을 통한 직원 논리적 삭제 처리"""
        if self.selected_user_id is None:
            return

        dialog = CustomConfirmDialog(
            "직원 삭제",
            f"해당 직원을 정말로 <span style='color:{Colors.DANGER_SOFT}; font-weight:bold;'>삭제</span> 하시겠습니까?",
            self,
            confirm_text="확인",
            cancel_text="취소",
            width=480,
            height=200,
            outline_confirm=True,
        )
        if dialog.exec() == QDialog.Accepted:
            if self.db_manager.delete_designer(self.selected_user_id):
                CustomAlertDialog("삭제 완료", f"'{self.txt_name.text().strip()}' 직원이 삭제되었습니다.", self).exec()
                self.load_designer_list()
                self.reset_form()
            else:
                CustomAlertDialog("오류", "직원 삭제 처리 중 오류가 발생했습니다.", self).exec()