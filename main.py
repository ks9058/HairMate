import sys
import os
import ctypes
import traceback
from pathlib import Path
from PySide6.QtWidgets import QApplication, QMessageBox
from PySide6.QtGui import QIcon
from PySide6.QtCore import Qt

try:
    from dotenv import load_dotenv
except ImportError:
    load_dotenv = None


def _load_env_file():
    """실행 시 .env 파일을 찾아 환경변수로 로드 (소스 실행 및 PyInstaller 모두 지원)"""
    if load_dotenv is None:
        return
    base_dir = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
    env_path = base_dir / ".env"
    if env_path.is_file():
        load_dotenv(dotenv_path=env_path, override=False)


_load_env_file()

from ui.login_view import LoginView
from ui.main_window import MainWindow
from core.db_manager import DBManager

# 1. Windows 작업표시줄에서 파이썬 기본 아이콘 대신 전용 아이콘으로 분리 등록
try:
    myappid = "hairmate.salon.management.system.1.0"
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(myappid)
except Exception:
    pass


def global_excepthook(exctype, value, tb):
    """전역 예외 처리기: 미처리 예외 발생 시 앱 강제 종료 방지 및 안내창 표시"""
    traceback.print_exception(exctype, value, tb)
    if QApplication.instance() is not None:
        QMessageBox.critical(
            None,
            "예기치 않은 오류",
            f"작업 처리 중 오류가 발생했습니다.\n\n사유: {value}",
        )


class AppController:
    """화면 전환 흐름 컨트롤러"""
    def __init__(self, app_icon: QIcon = None):
        self.app_icon = app_icon
        self.login_view = LoginView()
        self.main_window = None

        if self.app_icon and not self.app_icon.isNull():
            self.login_view.setWindowIcon(self.app_icon)

        self.login_view.login_requested.connect(self.show_main_window)

    def start(self):
        self.login_view.show()

    def show_main_window(self):
        self.login_view.close()
        self.main_window = MainWindow()
        if self.app_icon and not self.app_icon.isNull():
            self.main_window.setWindowIcon(self.app_icon)
        self.main_window.showMaximized()


def main():
    sys.excepthook = global_excepthook
    os.environ["QT_AUTO_SCREEN_SCALE_FACTOR"] = "1"

    db_mgr = DBManager()
    db_mgr.init_db()

    app = QApplication(sys.argv)

    # Windows 다크 모드 영향 방지를 위한 앱 전역 라이트 모드 고정
    try:
        app.styleHints().setColorScheme(Qt.ColorScheme.Light)
    except AttributeError:
        pass

    # 2. resources 폴더의 HM.ico 파일 로드 및 앱 전역 아이콘 지정
    if getattr(sys, "frozen", False):
        project_root = sys._MEIPASS
    else:
        project_root = os.path.dirname(os.path.abspath(__file__))

    icon_path = os.path.join(project_root, "resources", "HM.ico")
    if not os.path.exists(icon_path):
        icon_path = os.path.join(project_root, "resources", "HM.svg")

    app_icon = QIcon(icon_path)
    if not app_icon.isNull():
        app.setWindowIcon(app_icon)

    # 기본 폰트를 Inter로 설정 (시스템 미설치 시 맑은 고딕 대체)
    font = app.font()
    font.setFamily("Inter")
    app.setFont(font)

    controller = AppController(app_icon=app_icon)
    controller.start()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()