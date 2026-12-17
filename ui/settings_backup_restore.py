import os
import re
import shutil
from datetime import datetime
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFrame, QStackedWidget, QProgressBar, QDialog,
    QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView
)
from PySide6.QtCore import Qt, QThread, Signal, QSize
from PySide6.QtGui import QFont, QColor, QPainterPath, QTextDocument
from ui.theme import Colors, get_icon
from core.db_manager import DBManager
from core.backup_manager import BackupManager
from core.encryption_service import EncryptionService
from core.google_drive_service import GoogleDriveService


SCROLLBAR_STYLE = """
    QScrollBar:vertical {
        border: none;
        background: #EAEAEA;
        width: 10px;
        margin: 0px;
        border-radius: 5px;
    }
    QScrollBar::handle:vertical {
        background: #B0B0B0;
        min-height: 25px;
        border-radius: 5px;
    }
    QScrollBar::handle:vertical:hover {
        background: #888888;
    }
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
        background: none;
        height: 0px;
    }
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
        background: none;
    }
"""


class CustomAlertDialog(QDialog):
    """커스텀 단일 알림 팝업 모달"""
    def __init__(self, title: str, message: str, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setFixedSize(400, 200)

        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(5, 5, 5, 5)

        container = QFrame(self)
        container.setStyleSheet("""
            QFrame {
                background-color: #FFFFFF;
                border-radius: 12px;
                border: 1px solid #C0C0C0;
            }
        """)
        c_layout = QVBoxLayout(container)
        c_layout.setContentsMargins(25, 25, 25, 20)
        c_layout.setSpacing(16)

        lbl_msg = QLabel(message, container)
        lbl_msg.setFont(QFont("Inter", 12, QFont.Bold))
        lbl_msg.setAlignment(Qt.AlignCenter)
        lbl_msg.setWordWrap(True)
        lbl_msg.setStyleSheet("border: none; background: transparent; color: #000000; font-weight: bold;")
        c_layout.addWidget(lbl_msg)

        btn_confirm = QPushButton("확인", container)
        btn_confirm.setFixedHeight(40)
        btn_confirm.setCursor(Qt.PointingHandCursor)
        btn_confirm.setFont(QFont("Inter", 12, QFont.Bold))
        btn_confirm.setStyleSheet(f"""
            QPushButton {{
                background-color: {Colors.PRIMARY};
                color: #FFFFFF;
                border: none;
                border-radius: 8px;
            }}
            QPushButton:hover {{
                background-color: {Colors.PRIMARY_HOVER};
            }}
        """)
        btn_confirm.clicked.connect(self.accept)
        c_layout.addWidget(btn_confirm)

        outer_layout.addWidget(container)


class CustomConfirmDialog(QDialog):
    """커스텀 확인/취소 선택 팝업 모달"""
    def __init__(self, title: str, message: str, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setFixedSize(410, 230)

        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(5, 5, 5, 5)

        container = QFrame(self)
        container.setStyleSheet("""
            QFrame {
                background-color: #FFFFFF;
                border-radius: 12px;
                border: 1px solid #C0C0C0;
            }
        """)
        c_layout = QVBoxLayout(container)
        c_layout.setContentsMargins(25, 25, 25, 20)
        c_layout.setSpacing(16)

        lbl_msg = QLabel(message, container)
        lbl_msg.setFont(QFont("Inter", 12, QFont.Bold))
        lbl_msg.setAlignment(Qt.AlignCenter)
        lbl_msg.setWordWrap(True)
        lbl_msg.setStyleSheet("border: none; background: transparent; color: #000000; font-weight: bold;")
        c_layout.addWidget(lbl_msg)

        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(12)

        btn_confirm = QPushButton("확인", container)
        btn_confirm.setFixedHeight(40)
        btn_confirm.setCursor(Qt.PointingHandCursor)
        btn_confirm.setFont(QFont("Inter", 12, QFont.Bold))
        btn_confirm.setStyleSheet(f"""
            QPushButton {{
                background-color: #FFFFFF;
                color: {Colors.PRIMARY};
                border: 2px solid {Colors.PRIMARY};
                border-radius: 8px;
            }}
            QPushButton:hover {{
                background-color: #E8F5E9;
            }}
        """)
        btn_confirm.clicked.connect(self.accept)

        btn_cancel = QPushButton("취소", container)
        btn_cancel.setFixedHeight(40)
        btn_cancel.setCursor(Qt.PointingHandCursor)
        btn_cancel.setFont(QFont("Inter", 12, QFont.Bold))
        btn_cancel.setStyleSheet(f"""
            QPushButton {{
                background-color: {Colors.PRIMARY};
                color: #FFFFFF;
                border: none;
                border-radius: 8px;
            }}
            QPushButton:hover {{
                background-color: {Colors.PRIMARY_HOVER};
            }}
        """)
        btn_cancel.clicked.connect(self.reject)

        btn_layout.addWidget(btn_confirm, 1)
        btn_layout.addWidget(btn_cancel, 1)
        c_layout.addLayout(btn_layout)

        outer_layout.addWidget(container)


class ProgressPopupDialog(QDialog):
    """백업/삭제 작업 시 표시하는 진행 안내 모달"""
    def __init__(self, title_text: str, desc_text: str, parent=None):
        super().__init__(parent)
        self._can_close = False
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setModal(True)
        self.setFixedSize(410, 200)

        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(5, 5, 5, 5)

        container = QFrame(self)
        container.setStyleSheet("""
            QFrame {
                background-color: #FFFFFF;
                border-radius: 12px;
                border: 1px solid #C0C0C0;
            }
        """)
        c_layout = QVBoxLayout(container)
        c_layout.setContentsMargins(25, 25, 25, 25)
        c_layout.setSpacing(15)

        lbl_title = QLabel(title_text, container)
        lbl_title.setFont(QFont("Inter", 15, QFont.Bold))
        lbl_title.setAlignment(Qt.AlignCenter)
        lbl_title.setStyleSheet("border: none; background: transparent; color: #000000;")
        c_layout.addWidget(lbl_title)

        lbl_desc = QLabel(desc_text, container)
        lbl_desc.setFont(QFont("Inter", 11, QFont.Bold))
        lbl_desc.setAlignment(Qt.AlignCenter)
        lbl_desc.setWordWrap(True)
        lbl_desc.setStyleSheet("border: none; background: transparent; color: #E53E3E;")
        c_layout.addWidget(lbl_desc)

        progress = QProgressBar(container)
        progress.setFixedSize(290, 8)
        progress.setRange(0, 0)
        progress.setTextVisible(False)
        progress.setStyleSheet(f"""
            QProgressBar {{
                border: none;
                background-color: #E0E0E0;
                border-radius: 4px;
            }}
            QProgressBar::chunk {{
                background-color: {Colors.PRIMARY};
                border-radius: 4px;
            }}
        """)
        c_layout.addWidget(progress, 0, Qt.AlignCenter)

        outer_layout.addWidget(container)

    def finish_close(self):
        self._can_close = True
        self.accept()

    def closeEvent(self, event):
        if not self._can_close:
            event.ignore()
        else:
            super().closeEvent(event)


class RoundedHeader(QHeaderView):
    """상단 양쪽 모서리 라운드 적용 및 세로 구분선 제거 커스텀 헤더 뷰"""
    def __init__(self, orientation, parent=None):
        super().__init__(orientation, parent)
        self.setDefaultAlignment(Qt.AlignCenter)

    def paintSection(self, painter, rect, logicalIndex):
        painter.save()

        r = 8.0
        x, y, w, h = float(rect.x()), float(rect.y()), float(rect.width()), float(rect.height())
        count = self.count()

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
            path.addRect(rect)

        painter.fillPath(path, QColor(Colors.PRIMARY))

        text = self.model().headerData(logicalIndex, self.orientation(), Qt.DisplayRole)
        if text:
            doc = QTextDocument()
            doc.setHtml(
                f"<div style='color: #FFFFFF; font-weight: bold; font-size: 13px; text-align: center;'>{text}</div>"
            )
            doc.setTextWidth(rect.width())

            y_offset = (rect.height() - doc.size().height()) / 2
            painter.translate(rect.x(), rect.y() + y_offset)
            doc.drawContents(painter)

        painter.restore()


class GoogleAuthWorker(QThread):
    """구글 계정 비동기 인증 스레드"""
    finished_signal = Signal(bool, str)

    def run(self):
        try:
            drive_service = GoogleDriveService()
            if drive_service.authenticate():
                self.finished_signal.emit(True, "인증 성공")
            else:
                self.finished_signal.emit(False, "구글 인증에 실패했습니다.")
        except Exception as e:
            self.finished_signal.emit(False, str(e))


class DriveLoadWorker(QThread):
    """구글 드라이브 폴더 항목 비동기 조회 스레드"""
    loaded_signal = Signal(list, list)  # (items, updated_breadcrumb_stack)
    failed_signal = Signal(str)

    def __init__(self, breadcrumb_stack: list = None, parent=None):
        super().__init__(parent)
        self.breadcrumb_stack = list(breadcrumb_stack or [])

    def run(self):
        try:
            drive_service = GoogleDriveService()
            if not drive_service.is_authenticated():
                self.loaded_signal.emit([], self.breadcrumb_stack)
                return

            if not self.breadcrumb_stack:
                root_id = drive_service.get_root_backup_folder_id()
                drive_service.get_or_create_folder("자동백업", parent_id=root_id)
                drive_service.get_or_create_folder("수동백업", parent_id=root_id)
                self.breadcrumb_stack = [{"id": root_id, "name": "HairMate"}]

            current_folder_id = self.breadcrumb_stack[-1]["id"]
            items = drive_service.list_folder_items(current_folder_id)
            self.loaded_signal.emit(items, self.breadcrumb_stack)
        except Exception as e:
            self.failed_signal.emit(str(e))


class BackupWorker(QThread):
    """수동 백업 처리 비동기 스레드"""
    finished_signal = Signal(str, str, str)  # (file_name, file_size_str, date_str)
    failed_signal = Signal(str)

    def run(self):
        try:
            db_path = os.getenv("DB_PATH", "hairmate.db")
            backup_mgr = BackupManager(db_path=db_path)

            if not os.path.exists(backup_mgr.db_path):
                self.failed_signal.emit("SQLite DB 파일(hairmate.db)을 찾을 수 없습니다.")
                return

            success, msg, info = backup_mgr.run_manual_backup(
                upload_to_drive=True,
                require_drive=True
            )

            if not success:
                self.failed_signal.emit(msg)
                return

            self.finished_signal.emit(
                info["filename"],
                info["file_size_str"],
                info["date_display"]
            )
        except Exception as e:
            self.failed_signal.emit(str(e))


class RestoreWorker(QThread):
    """구글 드라이브 백업 파일 다운로드 및 DB 복호화 교체 비동기 스레드"""
    finished_signal = Signal(str)
    failed_signal = Signal(str)

    def __init__(self, file_id: str, file_name: str, parent=None):
        super().__init__(parent)
        self.file_id = file_id
        self.file_name = file_name

    def run(self):
        temp_enc_path = f"temp_{self.file_name}"
        temp_dec_path = "temp_restored_hairmate.db"
        backup_mgr = BackupManager(db_path=os.getenv("DB_PATH", "hairmate.db"))
        db_path = backup_mgr.db_path
        backup_db_path = f"{db_path}.bak"

        try:
            drive_service = GoogleDriveService()
            enc_service = EncryptionService()

            if not drive_service.download_backup(self.file_id, temp_enc_path):
                self.failed_signal.emit("구글 드라이브에서 백업 파일 다운로드에 실패했습니다.")
                return

            if not enc_service.decrypt_db(temp_enc_path, temp_dec_path):
                self.failed_signal.emit("백업 파일 복호화에 실패했습니다. 암호화 키를 확인하세요.")
                return

            if os.path.exists(db_path):
                shutil.copy2(db_path, backup_db_path)

            shutil.move(temp_dec_path, db_path)

            if os.path.exists(backup_db_path):
                os.remove(backup_db_path)

            self.finished_signal.emit(self.file_name)

        except Exception as e:
            if os.path.exists(backup_db_path):
                try:
                    shutil.move(backup_db_path, db_path)
                except Exception:
                    pass
            self.failed_signal.emit(str(e))

        finally:
            for p in [temp_enc_path, temp_dec_path]:
                if os.path.exists(p):
                    try:
                        os.remove(p)
                    except Exception:
                        pass


class DeleteBackupWorker(QThread):
    """구글 드라이브 백업 파일 삭제 비동기 스레드"""
    finished_signal = Signal(str)
    failed_signal = Signal(str)

    def __init__(self, file_id: str, file_name: str, parent=None):
        super().__init__(parent)
        self.file_id = file_id
        self.file_name = file_name

    def run(self):
        try:
            drive_service = GoogleDriveService()
            if drive_service.delete_backup(self.file_id):
                self.finished_signal.emit(self.file_name)
            else:
                self.failed_signal.emit("구글 드라이브에서 백업 파일을 삭제하지 못했습니다.")
        except Exception as e:
            self.failed_signal.emit(str(e))


class SettingsBackupRestoreView(QWidget):
    """설정 > 데이터 백업 및 복원 + 구글 계정 인증 통합 화면 (디렉토리 계층 탐색 지원)"""
    auth_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.db_manager = DBManager()
        self.drive_service = GoogleDriveService()
        self.auth_worker = None
        self.load_worker = None
        self.backup_worker = None
        self.restore_worker = None
        self.delete_worker = None
        self.progress_popup = None

        self.current_items = []
        self.breadcrumb_stack = []

        self.setup_ui()
        self.refresh_all()

    def setup_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        self.stack = QStackedWidget(self)
        self.stack.setStyleSheet(f"background-color: {Colors.BACKGROUND};")

        # State 0: 메인 백업 및 복원 화면
        page_main = QWidget()
        l_main = QVBoxLayout(page_main)
        l_main.setContentsMargins(40, 26, 40, 26)
        l_main.setSpacing(14)

        # 1. 상단 타이틀 및 즉시 백업 버튼
        header_row = QHBoxLayout()
        header_box = QVBoxLayout()
        header_box.setSpacing(5)

        lbl_title = QLabel("데이터 백업 및 복원", page_main)
        lbl_title.setFont(QFont("Inter", 22, QFont.Weight.Bold))
        lbl_title.setStyleSheet("color: #000000;")

        lbl_sub = QLabel(
            "구글 드라이브 폴더(자동백업 / 수동백업 / 년 / 월)별로 백업 파일을 조회·복원·삭제하거나 현재 데이터를 즉시 백업할 수 있습니다.",
            page_main
        )
        lbl_sub.setFont(QFont("Inter", 11))
        lbl_sub.setStyleSheet("color: #666666;")

        header_box.addWidget(lbl_title)
        header_box.addWidget(lbl_sub)
        header_row.addLayout(header_box)
        header_row.addStretch()

        right_header_box = QVBoxLayout()
        right_header_box.setSpacing(6)
        right_header_box.setAlignment(Qt.AlignRight | Qt.AlignBottom)

        self.lbl_last_backup = QLabel("최근 백업일 : -", page_main)
        self.lbl_last_backup.setFont(QFont("Inter", 10, QFont.Weight.Bold))
        self.lbl_last_backup.setAlignment(Qt.AlignRight)
        self.lbl_last_backup.setStyleSheet("color: #555555;")

        self.btn_quick_backup = QPushButton("+ 현재 데이터 백업", page_main)
        self.btn_quick_backup.setFixedSize(165, 40)
        self.btn_quick_backup.setFont(QFont("Inter", 11, QFont.Weight.Bold))
        self.btn_quick_backup.setCursor(Qt.PointingHandCursor)
        self.btn_quick_backup.setStyleSheet(f"""
            QPushButton {{
                background-color: #FFFFFF;
                color: {Colors.PRIMARY};
                border: 2px solid {Colors.PRIMARY};
                border-radius: 6px;
            }}
            QPushButton:hover {{
                background-color: #E8F5E9;
            }}
        """)
        self.btn_quick_backup.clicked.connect(self.start_backup)

        right_header_box.addWidget(self.lbl_last_backup)
        right_header_box.addWidget(self.btn_quick_backup)
        header_row.addLayout(right_header_box)
        l_main.addLayout(header_row)

        # 2. 구글 계정 연동 상태 통합 배너
        self.auth_banner = QFrame(page_main)
        self.auth_banner.setObjectName("GoogleAuthBanner")
        self.auth_banner.setFixedHeight(54)
        self.auth_banner_layout = QHBoxLayout(self.auth_banner)
        self.auth_banner_layout.setContentsMargins(18, 0, 7, 0)
        self.auth_banner_layout.setSpacing(12)
        l_main.addWidget(self.auth_banner)

        # 3. 디렉토리 경로(Breadcrumb) 네비게이션 바
        nav_bar = QFrame(page_main)
        nav_bar.setObjectName("DirNavBar")
        nav_bar.setFixedHeight(46)
        nav_bar.setStyleSheet("""
            QFrame#DirNavBar {
                background-color: #FFFFFF;
                border: 1px solid #D0D0D0;
                border-radius: 8px;
            }
        """)
        nav_layout = QHBoxLayout(nav_bar)
        nav_layout.setContentsMargins(14, 0, 14, 0)
        nav_layout.setSpacing(6)

        self.btn_up_dir = QPushButton("↑ 상위 폴더", nav_bar)
        self.btn_up_dir.setFixedSize(92, 32)
        self.btn_up_dir.setFont(QFont("Inter", 10, QFont.Weight.Bold))
        self.btn_up_dir.setCursor(Qt.PointingHandCursor)
        self.btn_up_dir.setStyleSheet("""
            QPushButton {
                background-color: #F3F4F6;
                color: #374151;
                border: 1px solid #D1D5DB;
                border-radius: 5px;
            }
            QPushButton:hover:enabled {
                background-color: #E5E7EB;
            }
            QPushButton:disabled {
                color: #9CA3AF;
                background-color: #F9FAFB;
            }
        """)
        self.btn_up_dir.clicked.connect(self.navigate_up)
        nav_layout.addWidget(self.btn_up_dir)

        self.breadcrumb_widget = QWidget(nav_bar)
        self.breadcrumb_widget.setStyleSheet("background: transparent; border: none;")
        self.breadcrumb_layout = QHBoxLayout(self.breadcrumb_widget)
        self.breadcrumb_layout.setContentsMargins(4, 0, 4, 0)
        self.breadcrumb_layout.setSpacing(4)
        nav_layout.addWidget(self.breadcrumb_widget)

        nav_layout.addStretch()
        l_main.addWidget(nav_bar)

        # 4. 폴더 및 백업 파일 테이블
        table_container = QFrame(page_main)
        table_container.setStyleSheet("background-color: #FFFFFF; border-radius: 10px;")
        table_container.setAttribute(Qt.WA_StyledBackground, True)

        t_layout = QVBoxLayout(table_container)
        t_layout.setContentsMargins(0, 0, 0, 0)

        self.table = QTableWidget(table_container)

        custom_header = RoundedHeader(Qt.Horizontal, self.table)
        custom_header.setFixedHeight(42)
        self.table.setHorizontalHeader(custom_header)

        self.table.setColumnCount(4)
        self.table.setHorizontalHeaderLabels(["번호", "폴더 / 백업 파일명", "구분 / 크기", "생성 일시"])

        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Fixed)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Fixed)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Fixed)

        self.table.setColumnWidth(0, 70)
        self.table.setColumnWidth(2, 130)
        self.table.setColumnWidth(3, 180)

        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setFocusPolicy(Qt.NoFocus)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.table.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.table.verticalHeader().setDefaultSectionSize(42)

        self.table.setStyleSheet(f"""
            QTableWidget {{
                background-color: #FFFFFF;
                border: 1px solid #D0D0D0;
                border-radius: 10px;
                outline: none;
            }}
            QTableWidget::item {{
                color: #333333;
                font-size: 13px;
                border-bottom: 1px solid #F0F0F0;
                border-right: none;
                border-left: none;
                padding: 4px;
            }}
            QTableWidget::item:selected {{
                background-color: #E8F5E9;
                color: {Colors.PRIMARY};
                font-weight: bold;
            }}
        """)
        self.table.verticalScrollBar().setStyleSheet(SCROLLBAR_STYLE)
        self.table.cellDoubleClicked.connect(self.on_table_double_clicked)

        t_layout.addWidget(self.table)
        l_main.addWidget(table_container, 1)

        # 5. 하단 액션 버튼 바
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(12)

        self.btn_refresh = QPushButton("목록 새로고침", page_main)
        self.btn_refresh.setFixedSize(135, 46)
        self.btn_refresh.setFont(QFont("Inter", 11, QFont.Weight.Bold))
        self.btn_refresh.setCursor(Qt.PointingHandCursor)
        self.btn_refresh.setStyleSheet("""
            QPushButton {
                background-color: #F5F5F5;
                color: #333333;
                border: 1px solid #CCCCCC;
                border-radius: 6px;
            }
            QPushButton:hover {
                background-color: #EAEAEA;
            }
        """)
        self.btn_refresh.clicked.connect(self.refresh_all)

        self.btn_delete_backup = QPushButton("선택한 백업 삭제", page_main)
        self.btn_delete_backup.setFixedSize(155, 46)
        self.btn_delete_backup.setFont(QFont("Inter", 11, QFont.Weight.Bold))
        self.btn_delete_backup.setCursor(Qt.PointingHandCursor)
        self.btn_delete_backup.setStyleSheet("""
            QPushButton {
                background-color: #FFFFFF;
                color: #E53E3E;
                border: 1.5px solid #E53E3E;
                border-radius: 6px;
            }
            QPushButton:hover {
                background-color: #FFF5F5;
            }
        """)
        self.btn_delete_backup.clicked.connect(self.delete_selected_backup)

        self.btn_start_restore = QPushButton("선택한 백업으로 복원하기", page_main)
        self.btn_start_restore.setFixedSize(210, 46)
        self.btn_start_restore.setFont(QFont("Inter", 11, QFont.Weight.Bold))
        self.btn_start_restore.setCursor(Qt.PointingHandCursor)
        self.btn_start_restore.setStyleSheet(f"""
            QPushButton {{
                background-color: {Colors.PRIMARY};
                color: #FFFFFF;
                border: none;
                border-radius: 6px;
            }}
            QPushButton:hover {{
                background-color: {Colors.PRIMARY_HOVER};
            }}
        """)
        self.btn_start_restore.clicked.connect(self.start_restore)

        btn_layout.addWidget(self.btn_refresh)
        btn_layout.addStretch()
        btn_layout.addWidget(self.btn_delete_backup)
        btn_layout.addWidget(self.btn_start_restore)
        l_main.addLayout(btn_layout)

        self.stack.addWidget(page_main)

        # State 1: 복원 진행 중 화면
        page_progress = QWidget()
        l_prog = QVBoxLayout(page_progress)
        l_prog.setAlignment(Qt.AlignCenter)
        l_prog.setSpacing(25)

        lbl_title2 = QLabel("데이터 복원하기", page_progress)
        lbl_title2.setFont(QFont("Inter", 24, QFont.Weight.Bold))
        lbl_title2.setAlignment(Qt.AlignCenter)
        lbl_title2.setStyleSheet("color: #000000;")

        lbl_warning = QLabel("복원 중입니다. 이 창을 벗어나거나 프로그램을 종료하지 마세요", page_progress)
        lbl_warning.setFont(QFont("Inter", 12, QFont.Weight.Bold))
        lbl_warning.setAlignment(Qt.AlignCenter)
        lbl_warning.setStyleSheet("color: #E53E3E;")

        self.restore_progress_bar = QProgressBar(page_progress)
        self.restore_progress_bar.setFixedSize(280, 8)
        self.restore_progress_bar.setRange(0, 0)
        self.restore_progress_bar.setTextVisible(False)
        self.restore_progress_bar.setStyleSheet(f"""
            QProgressBar {{
                border: none;
                background-color: #E0E0E0;
                border-radius: 4px;
            }}
            QProgressBar::chunk {{
                background-color: {Colors.PRIMARY};
                border-radius: 4px;
            }}
        """)

        l_prog.addWidget(lbl_title2)
        l_prog.addWidget(lbl_warning)
        l_prog.addSpacing(10)
        l_prog.addWidget(self.restore_progress_bar, 0, Qt.AlignCenter)
        self.stack.addWidget(page_progress)

        # State 2: 복원 완료 화면
        page_complete = QWidget()
        l_comp = QVBoxLayout(page_complete)
        l_comp.setAlignment(Qt.AlignCenter)
        l_comp.setSpacing(18)

        lbl_title3 = QLabel("데이터 복원하기", page_complete)
        lbl_title3.setFont(QFont("Inter", 24, QFont.Weight.Bold))
        lbl_title3.setAlignment(Qt.AlignCenter)

        lbl_success = QLabel("복원이 완벽하게 완료되었습니다!", page_complete)
        lbl_success.setFont(QFont("Inter", 14, QFont.Weight.Bold))
        lbl_success.setAlignment(Qt.AlignCenter)
        lbl_success.setStyleSheet(f"color: {Colors.PRIMARY};")

        self.lbl_restore_result_info = QLabel("복원된 백업 파일: -", page_complete)
        self.lbl_restore_result_info.setFont(QFont("Inter", 12))
        self.lbl_restore_result_info.setAlignment(Qt.AlignCenter)
        self.lbl_restore_result_info.setStyleSheet("color: #333333;")

        self.btn_restore_done = QPushButton("확인", page_complete)
        self.btn_restore_done.setFixedSize(360, 52)
        self.btn_restore_done.setFont(QFont("Inter", 13, QFont.Weight.Bold))
        self.btn_restore_done.setCursor(Qt.PointingHandCursor)
        self.btn_restore_done.setStyleSheet(f"""
            QPushButton {{
                background-color: {Colors.PRIMARY};
                color: #FFFFFF;
                border: none;
                border-radius: 8px;
            }}
            QPushButton:hover {{
                background-color: {Colors.PRIMARY_HOVER};
            }}
        """)
        self.btn_restore_done.clicked.connect(self.finish_restore)

        l_comp.addWidget(lbl_title3)
        l_comp.addWidget(lbl_success)
        l_comp.addSpacing(5)
        l_comp.addWidget(self.lbl_restore_result_info)
        l_comp.addSpacing(15)
        l_comp.addWidget(self.btn_restore_done, 0, Qt.AlignCenter)
        self.stack.addWidget(page_complete)

        main_layout.addWidget(self.stack)
        self.stack.setCurrentIndex(0)

    # =========================================================================
    # 구글 계정 연동 상태 배너 렌더링
    # =========================================================================
    def render_auth_banner(self):
        while self.auth_banner_layout.count():
            item = self.auth_banner_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        self.drive_service = GoogleDriveService()
        is_auth = self.drive_service.is_authenticated()

        if is_auth:
            acc_info = self.drive_service.get_account_info()
            last_date = self.drive_service.get_last_auth_date()
            email = acc_info.get("email", "-")

            self.auth_banner.setStyleSheet("""
                QFrame#GoogleAuthBanner {
                    background-color: #E8F5E9;
                    border: 1px solid #A7F3D0;
                    border-radius: 8px;
                }
            """)

            lbl_badge = QLabel("● 구글 드라이브 연동 중", self.auth_banner)
            lbl_badge.setFont(QFont("Inter", 11, QFont.Weight.Bold))
            lbl_badge.setStyleSheet(f"color: {Colors.PRIMARY}; border: none; background: transparent;")

            lbl_sep = QLabel("|", self.auth_banner)
            lbl_sep.setStyleSheet("color: #9CA3AF; border: none; background: transparent;")

            lbl_info = QLabel(f"연동 계정 : {email}   (최근 인증 : {last_date})", self.auth_banner)
            lbl_info.setFont(QFont("Inter", 10.5))
            lbl_info.setStyleSheet("color: #1F2937; border: none; background: transparent;")

            btn_disconnect = QPushButton("구글 계정 연동 해제", self.auth_banner)
            btn_disconnect.setFixedSize(150, 34)
            btn_disconnect.setFont(QFont("Inter", 10, QFont.Weight.Bold))
            btn_disconnect.setCursor(Qt.PointingHandCursor)
            btn_disconnect.setStyleSheet("""
                QPushButton {
                    background-color: #FFF0F0;
                    color: #E53E3E;
                    border: 1px solid #FEB2B2;
                    border-radius: 6px;
                }
                QPushButton:hover {
                    background-color: #FED7D7;
                }
            """)
            btn_disconnect.clicked.connect(self.on_disconnect_click)

            self.auth_banner_layout.addWidget(lbl_badge)
            self.auth_banner_layout.addWidget(lbl_sep)
            self.auth_banner_layout.addWidget(lbl_info)
            self.auth_banner_layout.addStretch()
            self.auth_banner_layout.addWidget(btn_disconnect)
        else:
            self.auth_banner.setStyleSheet("""
                QFrame#GoogleAuthBanner {
                    background-color: #FFF5F5;
                    border: 1px solid #FEB2B2;
                    border-radius: 8px;
                }
            """)

            lbl_warn = QLabel("● 구글 계정이 연결되지 않았습니다. 클라우드 백업/복원을 사용하려면 인증해 주세요.", self.auth_banner)
            lbl_warn.setFont(QFont("Inter", 10.5, QFont.Weight.Bold))
            lbl_warn.setStyleSheet("color: #C53030; border: none; background: transparent;")

            btn_connect = QPushButton("  구글 계정 인증하기", self.auth_banner)
            btn_connect.setFixedSize(150, 34)
            btn_connect.setFont(QFont("Inter", 10, QFont.Weight.Bold))
            btn_connect.setCursor(Qt.PointingHandCursor)
            btn_connect.setIcon(get_icon("google.svg"))
            btn_connect.setIconSize(QSize(16, 16))
            btn_connect.setStyleSheet(f"""
                QPushButton {{
                    background-color: {Colors.PRIMARY};
                    color: #FFFFFF;
                    border: none;
                    border-radius: 6px;
                }}
                QPushButton:hover {{
                    background-color: {Colors.PRIMARY_HOVER};
                }}
            """)
            btn_connect.clicked.connect(self.on_auth_click)

            self.auth_banner_layout.addWidget(lbl_warn)
            self.auth_banner_layout.addStretch()
            self.auth_banner_layout.addWidget(btn_connect)

    def on_auth_click(self):
        if self.auth_worker and self.auth_worker.isRunning():
            return

        # 중복 클릭 방지 및 진행 상태 표시
        for i in range(self.auth_banner_layout.count()):
            w = self.auth_banner_layout.itemAt(i).widget()
            if isinstance(w, QPushButton):
                w.setEnabled(False)
                w.setText("인증 진행 중...")

        self.auth_worker = GoogleAuthWorker(self)
        self.auth_worker.finished_signal.connect(self.on_auth_finished)
        self.auth_worker.start()

    def on_auth_finished(self, success: bool, msg: str):
        # 메인 UI 스레드에서 안전하게 앱 창 포커스 복귀
        win = self.window()
        if win:
            win.showNormal()
            win.raise_()
            win.activateWindow()

        if success:
            self.breadcrumb_stack = []
            self.refresh_all()
            self.auth_requested.emit()
            CustomAlertDialog("인증 성공", "구글 계정 연동이 완료되었습니다.", self).exec()
        else:
            self.render_auth_banner()
            CustomAlertDialog("인증 실패", f"구글 계정 연동 실패:\n\n{msg}", self).exec()
    def on_disconnect_click(self):
        dialog = CustomConfirmDialog(
            "계정 연동 해제",
            "구글 계정 연동을 해제하시겠습니까?<br>해제 시 클라우드 백업 및 복원 기능을 이용할 수 없습니다.",
            self
        )
        if dialog.exec() == QDialog.Accepted:
            if self.drive_service.disconnect():
                self.breadcrumb_stack = []
                self.current_items = []
                self.table.setRowCount(0)
                self.render_auth_banner()
                self.render_breadcrumbs()
                CustomAlertDialog("해제 완료", "구글 계정 연동이 성공적으로 해제되었습니다.", self).exec()

    # =========================================================================
    # 디렉토리 경로(Breadcrumb) 및 탐색 로직
    # =========================================================================
    def render_breadcrumbs(self):
        while self.breadcrumb_layout.count():
            item = self.breadcrumb_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        self.btn_up_dir.setEnabled(len(self.breadcrumb_stack) > 1)

        if not self.breadcrumb_stack:
            lbl_root = QLabel("📁 HairMate", self.breadcrumb_widget)
            lbl_root.setFont(QFont("Inter", 11, QFont.Weight.Bold))
            lbl_root.setStyleSheet("color: #374151; border: none; background: transparent;")
            self.breadcrumb_layout.addWidget(lbl_root)
            return

        for idx, crumb in enumerate(self.breadcrumb_stack):
            if idx > 0:
                sep = QLabel("›", self.breadcrumb_widget)
                sep.setFont(QFont("Inter", 12, QFont.Weight.Bold))
                sep.setStyleSheet("color: #9CA3AF; border: none; background: transparent;")
                self.breadcrumb_layout.addWidget(sep)

            is_last = (idx == len(self.breadcrumb_stack) - 1)
            prefix = "📁 " if idx == 0 else ""
            btn = QPushButton(f"{prefix}{crumb['name']}", self.breadcrumb_widget)
            btn.setCursor(Qt.PointingHandCursor if not is_last else Qt.ArrowCursor)
            btn.setFont(QFont("Inter", 11, QFont.Weight.Bold if is_last else QFont.Weight.Normal))
            btn.setStyleSheet(f"""
                QPushButton {{
                    background: transparent;
                    color: {Colors.PRIMARY if is_last else '#374151'};
                    border: none;
                    padding: 2px 6px;
                    border-radius: 4px;
                }}
                QPushButton:hover {{
                    background-color: {'transparent' if is_last else '#F3F4F6'};
                }}
            """)
            if not is_last:
                btn.clicked.connect(lambda checked=False, target_idx=idx: self.navigate_to_crumb(target_idx))
            self.breadcrumb_layout.addWidget(btn)

    def navigate_to_crumb(self, idx: int):
        self.breadcrumb_stack = self.breadcrumb_stack[:idx + 1]
        self.load_current_view_items()

    def navigate_up(self):
        if len(self.breadcrumb_stack) <= 1:
            return
        self.breadcrumb_stack.pop()
        self.load_current_view_items()

    def on_table_double_clicked(self, row: int, col: int):
        if row < 0 or row >= len(self.current_items):
            return
        item = self.current_items[row]
        if item.get("is_folder"):
            self.breadcrumb_stack.append({"id": item["id"], "name": item["name"]})
            self.load_current_view_items()

    # =========================================================================
    # 데이터 조회 및 테이블 렌더링
    # =========================================================================
    def refresh_all(self):
        """화면 진입 및 새로고침 시 계정 상태, 최근 백업일, 현재 디렉토리 목록 갱신"""
        self.render_auth_banner()
        self.load_last_backup_date()
        self.load_current_view_items()

    def load_last_backup_date(self):
        """DB 기록 + 로컬 백업 폴더 중 가장 최근 백업일 표시"""
        candidates = []

        db_date = self.db_manager.get_setting("last_backup_date", default="")
        if db_date:
            candidates.append(db_date.strip()[:10])

        for sub_dir in (os.path.join("백업", "자동백업"), os.path.join("백업", "수동백업")):
            if os.path.isdir(sub_dir):
                for fname in os.listdir(sub_dir):
                    match = re.search(r"(\d{8})", fname)
                    if match:
                        raw = match.group(1)
                        candidates.append(f"{raw[:4]}-{raw[4:6]}-{raw[6:8]}")

        if candidates:
            self.lbl_last_backup.setText(f"최근 백업일 : {max(candidates)}")
        else:
            self.lbl_last_backup.setText("최근 백업일 : 내역 없음")

    def load_current_view_items(self):
        self.render_breadcrumbs()
        self.table.setRowCount(0)
        self.current_items = []

        if not self.drive_service.is_authenticated():
            return

        if self.load_worker and self.load_worker.isRunning():
            return

        self.btn_refresh.setEnabled(False)
        self.btn_refresh.setText("불러오는 중...")

        self.load_worker = DriveLoadWorker(
            breadcrumb_stack=self.breadcrumb_stack,
            parent=self
        )
        self.load_worker.loaded_signal.connect(self._on_items_loaded)
        self.load_worker.failed_signal.connect(self._on_items_load_failed)
        self.load_worker.start()

    def _on_items_loaded(self, items: list, updated_stack: list):
        self.btn_refresh.setEnabled(True)
        self.btn_refresh.setText("목록 새로고침")

        if updated_stack:
            self.breadcrumb_stack = updated_stack
            self.render_breadcrumbs()

        self.current_items = items
        self.render_table_items()

    def _on_items_load_failed(self, err_msg: str):
        self.btn_refresh.setEnabled(True)
        self.btn_refresh.setText("목록 새로고침")
        CustomAlertDialog("조회 오류", f"구글 드라이브 목록을 불러오지 못했습니다:\n\n{err_msg}", self).exec()

    def render_table_items(self):
        self.table.setRowCount(0)
        if not self.current_items:
            return

        file_total = sum(1 for x in self.current_items if not x.get("is_folder"))
        file_counter = file_total

        self.table.setRowCount(len(self.current_items))

        for row, item in enumerate(self.current_items):
            is_folder = bool(item.get("is_folder"))
            name = item.get("name", "")

            if is_folder:
                num_str = "폴더"
                display_name = f"📁  {name}"
                size_str = "폴더 (더블클릭)"
            else:
                num_str = str(file_counter)
                file_counter -= 1
                display_name = f"📄  {name}"
                size_bytes = int(item.get("size", 0)) if item.get("size") else 0
                size_mb = round(size_bytes / (1024 * 1024), 1)
                size_str = f"{size_mb} MB" if size_mb >= 0.1 else f"{round(size_bytes / 1024, 1)} KB"

            created_raw = item.get("createdTime", "")
            created_str = "-"
            if created_raw:
                try:
                    dt = datetime.fromisoformat(created_raw.replace("Z", "+00:00"))
                    created_str = dt.strftime("%Y-%m-%d %H:%M")
                except Exception:
                    created_str = created_raw

            item_num = QTableWidgetItem(num_str)
            item_num.setTextAlignment(Qt.AlignCenter)

            item_name = QTableWidgetItem(display_name)
            item_name.setTextAlignment(Qt.AlignCenter)
            if is_folder:
                font_bold = QFont("Inter", 10, QFont.Weight.Bold)
                item_name.setFont(font_bold)
                item_name.setForeground(QColor(Colors.PRIMARY))

            item_size = QTableWidgetItem(size_str)
            item_size.setTextAlignment(Qt.AlignCenter)
            if is_folder:
                item_size.setForeground(QColor("#6B7280"))

            item_created = QTableWidgetItem(created_str)
            item_created.setTextAlignment(Qt.AlignCenter)

            self.table.setItem(row, 0, item_num)
            self.table.setItem(row, 1, item_name)
            self.table.setItem(row, 2, item_size)
            self.table.setItem(row, 3, item_created)

    # =========================================================================
    # 수동 백업 실행
    # =========================================================================
    def start_backup(self):
        if not self.drive_service.is_authenticated():
            CustomAlertDialog("구글 연동 필요", "먼저 상단의 [구글 계정 인증하기] 버튼으로 계정을 연동해 주세요.", self).exec()
            return

        dialog = CustomConfirmDialog(
            "데이터 백업 확인",
            "현재 데이터를 로컬 및 구글 드라이브에 백업하시겠습니까?",
            self
        )
        if dialog.exec() != QDialog.Accepted:
            return

        self.progress_popup = ProgressPopupDialog(
            "데이터 백업 중...",
            "암호화된 백업 파일을 생성하여 구글 드라이브에 업로드하고 있습니다.",
            self
        )
        self.progress_popup.show()

        self.backup_worker = BackupWorker(self)
        self.backup_worker.finished_signal.connect(self.on_backup_success)
        self.backup_worker.failed_signal.connect(self.on_backup_failed)
        self.backup_worker.start()

    def on_backup_success(self, file_name: str, file_size_str: str, date_str: str):
        if self.progress_popup:
            self.progress_popup.finish_close()
            self.progress_popup = None

        self.db_manager.set_setting("last_backup_date", date_str)
        self.refresh_all()

        CustomAlertDialog(
            "백업 완료",
            f"백업이 완료되었습니다.\n\n파일명: {file_name}\n크기: {file_size_str}",
            self
        ).exec()

    def on_backup_failed(self, error_msg: str):
        if self.progress_popup:
            self.progress_popup.finish_close()
            self.progress_popup = None

        CustomAlertDialog("백업 실패", f"데이터 백업 중 오류가 발생했습니다:\n\n{error_msg}", self).exec()

    # =========================================================================
    # 선택한 백업 파일 삭제 / 복원
    # =========================================================================
    def _get_selected_backup_file(self) -> dict | None:
        selected_rows = self.table.selectionModel().selectedRows()
        if not selected_rows:
            CustomAlertDialog("백업 미선택", "백업 파일을 목록에서 선택해 주세요.", self).exec()
            return None

        row = selected_rows[0].row()
        item = self.current_items[row]
        if item.get("is_folder"):
            CustomAlertDialog("폴더 선택됨", "폴더는 복원하거나 삭제할 수 없습니다.\n폴더를 더블클릭하여 내부 백업 파일을 선택해 주세요.", self).exec()
            return None
        return item

    def delete_selected_backup(self):
        file_info = self._get_selected_backup_file()
        if not file_info:
            return

        file_id = file_info['id']
        file_name = file_info['name']

        msg_html = (
            f"선택한 백업 <b>[{file_name}]</b> 파일을 삭제하시겠습니까?<br><br>"
            f"<font color='#E53E3E'><b>⚠️ 주의:</b> 삭제된 클라우드 백업 파일은 되돌릴 수 없습니다.</font>"
        )

        dialog = CustomConfirmDialog("백업 파일 삭제 확인", msg_html, self)
        if dialog.exec() != QDialog.Accepted:
            return

        self.progress_popup = ProgressPopupDialog(
            "백업 파일 삭제 중...",
            "구글 드라이브에서 선택한 백업 파일을 삭제하고 있습니다.",
            self
        )
        self.progress_popup.show()

        self.delete_worker = DeleteBackupWorker(file_id, file_name, self)
        self.delete_worker.finished_signal.connect(self.on_delete_success)
        self.delete_worker.failed_signal.connect(self.on_delete_failed)
        self.delete_worker.start()

    def on_delete_success(self, file_name: str):
        if self.progress_popup:
            self.progress_popup.finish_close()
            self.progress_popup = None

        self.load_current_view_items()
        CustomAlertDialog("삭제 완료", f"백업 파일이 삭제되었습니다.\n({file_name})", self).exec()

    def on_delete_failed(self, error_msg: str):
        if self.progress_popup:
            self.progress_popup.finish_close()
            self.progress_popup = None

        CustomAlertDialog("삭제 실패", f"백업 파일 삭제 중 오류가 발생했습니다:\n\n{error_msg}", self).exec()

    def start_restore(self):
        file_info = self._get_selected_backup_file()
        if not file_info:
            return

        file_id = file_info['id']
        file_name = file_info['name']

        msg_html = (
            f"선택한 백업 <b>[{file_name}]</b> 파일로 데이터베이스를 복원하시겠습니까?<br><br>"
            f"<font color='#E53E3E'><b>⚠️ 주의:</b> 복원 진행 시 현재 작성된 최신 데이터는 덮어씌워집니다.</font>"
        )

        dialog = CustomConfirmDialog("데이터 복원 확인", msg_html, self)
        if dialog.exec() != QDialog.Accepted:
            return

        self.stack.setCurrentIndex(1)

        self.restore_worker = RestoreWorker(file_id, file_name, self)
        self.restore_worker.finished_signal.connect(self.on_restore_success)
        self.restore_worker.failed_signal.connect(self.on_restore_failed)
        self.restore_worker.start()

    def on_restore_success(self, file_name: str):
        self.lbl_restore_result_info.setText(f"복원된 백업 파일명: {file_name}")
        self.stack.setCurrentIndex(2)

    def on_restore_failed(self, error_msg: str):
        self.stack.setCurrentIndex(0)
        CustomAlertDialog("복원 실패", f"데이터 복원 중 오류가 발생했습니다:\n\n{error_msg}", self).exec()

    def finish_restore(self):
        self.stack.setCurrentIndex(0)
        self.refresh_all()