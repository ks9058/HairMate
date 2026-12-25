import os
from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QFontDatabase, QPixmap, QPainter, QPen, QColor

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESOURCE_DIR = os.path.join(BASE_DIR, "resources")


def load_fonts() -> str:
    """resources/ 폴더의 KaushanScript-Regular.ttf 폰트를 DB에 등록하고 패밀리명을 반환합니다."""
    font_path = os.path.join(RESOURCE_DIR, "KaushanScript-Regular.ttf")
    if os.path.exists(font_path):
        font_id = QFontDatabase.addApplicationFont(font_path)
        if font_id != -1:
            families = QFontDatabase.applicationFontFamilies(font_id)
            if families:
                return families[0]
    return "Georgia"


def get_icon(icon_name: str) -> QIcon:
    """resources/ 폴더의 SVG 아이콘 경로를 받아 QIcon 객체를 생성합니다."""
    icon_path = os.path.join(RESOURCE_DIR, icon_name)
    if os.path.exists(icon_path):
        return QIcon(icon_path)
    print(f"[Warning] 아이콘 파일을 찾을 수 없습니다: {icon_path}")
    return QIcon()


def get_resource_arrow_path(direction: str = "down") -> str:
    """프로젝트 루트의 resources 폴더에 깔끔한 화살표 PNG를 생성하고 절대 경로 반환"""
    os.makedirs(RESOURCE_DIR, exist_ok=True)
    file_path = os.path.join(RESOURCE_DIR, f"arrow_{direction}.png")

    if not os.path.exists(file_path):
        pixmap = QPixmap(24, 24)
        pixmap.fill(Qt.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.Antialiasing)
        pen = QPen(QColor("#444444"), 2)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        painter.setPen(pen)

        if direction == "down":
            painter.drawLine(5, 9, 12, 16)
            painter.drawLine(12, 16, 19, 9)
        elif direction == "up":
            painter.drawLine(5, 15, 12, 8)
            painter.drawLine(12, 8, 19, 15)

        painter.end()
        pixmap.save(file_path, "PNG")

    return file_path.replace("\\", "/")


def get_checkmark_icon_path() -> str:
    """프로젝트 루트의 resources 폴더에 흰색 체크(✓) PNG 아이콘을 생성하고 절대 경로 반환"""
    os.makedirs(RESOURCE_DIR, exist_ok=True)
    file_path = os.path.join(RESOURCE_DIR, "check_white.png")

    if not os.path.exists(file_path):
        pixmap = QPixmap(24, 24)
        pixmap.fill(Qt.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.Antialiasing)
        pen = QPen(QColor("#FFFFFF"), 2.6)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        painter.setPen(pen)
        painter.drawLine(5, 12, 10, 17)
        painter.drawLine(10, 17, 19, 7)
        painter.end()
        pixmap.save(file_path, "PNG")

    return file_path.replace("\\", "/")


class Colors:
    # 브랜드 메인
    PRIMARY = "#0C604F"
    SUB = "#0EA985"
    PRIMARY_HOVER = "#084E3E"
    PRIMARY_PRESSED = "#063C30"
    PRIMARY_ACCENT = "#0D705C"
    PRIMARY_DARK_TEXT = "#00594C"
    SELECTED_BG = "#E8F5E9"
    SELECTED_BG_SOFT = "#ECFDF5"

    # 배경 및 서피스
    BACKGROUND = "#F2F3F5"
    PANEL_OUTER = "#DCDCDC"
    GRAY = "#D9D9D9"
    WHITE = "#FFFFFF"
    INPUT_BG = "#FAFAFA"
    SURFACE_LIGHT = "#F8F9FA"
    SLATE_BG = "#F1F5F9"
    SLATE_HOVER = "#E2E8F0"

    # 텍스트
    TEXT_MAIN = "#000000"
    TEXT_DARK = "#333333"
    TEXT_SLATE = "#0F172A"
    TEXT_MUTED = "#7A7A7A"
    TEXT_SUB = "#666666"
    TEXT_SLATE_MUTED = "#64748B"

    # 테두리
    BORDER = "#CCCCCC"
    BORDER_INPUT = "#C0C0C0"
    BORDER_MID = "#B0B0B0"
    BORDER_LIGHT = "#E0E0E0"
    BORDER_SLATE = "#CBD5E1"
    BORDER_CARD = "#D0D0D0"

    # 상태 색상
    DANGER = "#D70000"
    DANGER_HOVER = "#B30000"
    DANGER_SOFT = "#E53E3E"
    DANGER_RED = "#DC2626"
    DANGER_RED_HOVER = "#B91C1C"
    SUCCESS = "#16A085"
    INFO_BLUE = "#2B6CB0"
    DIRTY_STAR = "#FF4D4F"
    DISABLED_BG = "#888888"


class Styles:
    PRIMARY_BUTTON = f"""
        QPushButton {{
            background-color: {Colors.PRIMARY};
            color: {Colors.WHITE};
            border: none;
            border-radius: 6px;
            font-size: 15px;
            font-weight: bold;
            font-family: 'Inter', 'Malgun Gothic', sans-serif;
        }}
        QPushButton:hover {{
            background-color: {Colors.PRIMARY_HOVER};
        }}
        QPushButton:pressed {{
            background-color: {Colors.PRIMARY_PRESSED};
        }}
    """

    # 메인 사이드바 버튼 (오른쪽 라운드 10px, 높이 46px)
    SIDEBAR_BUTTON = f"""
        QPushButton {{
            color: {Colors.WHITE};
            background-color: transparent;
            border: none;
            text-align: left;
            padding-left: 18px;
            font-size: 13px;
            font-weight: bold;
            font-family: 'Inter', 'Malgun Gothic', sans-serif;
            height: 46px;
            border-top-right-radius: 10px;
            border-bottom-right-radius: 10px;
            border-top-left-radius: 0px;
            border-bottom-left-radius: 0px;
            margin-right: 12px;
        }}
        QPushButton:hover, QPushButton:checked {{
            color: {Colors.TEXT_MAIN};
            background-color: {Colors.WHITE};
        }}
    """

    # 서브 사이드바 버튼 (소형 우측 라운드 8px, 높이 34px)
    SIDEBAR_SUB_BUTTON = f"""
        QPushButton {{
            color: {Colors.BORDER_LIGHT};
            background-color: transparent;
            border: none;
            text-align: left;
            padding-left: 36px;
            font-size: 11px;
            font-weight: normal;
            font-family: 'Inter', 'Malgun Gothic', sans-serif;
            height: 34px;
            border-top-right-radius: 8px;
            border-bottom-right-radius: 8px;
            border-top-left-radius: 0px;
            border-bottom-left-radius: 0px;
            margin-right: 18px;
        }}
        QPushButton:hover, QPushButton:checked {{
            color: {Colors.TEXT_MAIN};
            background-color: {Colors.WHITE};
            font-weight: bold;
        }}
    """

    # 공통 외곽/내부 패널
    PANEL_OUTER = f"background-color: {Colors.PANEL_OUTER}; border-radius: 10px;"
    PANEL_INNER = f"background-color: {Colors.WHITE}; border-radius: 6px;"

    # 모달 컨테이너 (기본 1px / 강조 1.5px)
    MODAL_CONTAINER = f"""
        QFrame {{
            background-color: {Colors.WHITE};
            border-radius: 12px;
            border: 1px solid {Colors.BORDER_INPUT};
        }}
    """
    MODAL_CONTAINER_BOLD = f"""
        QFrame {{
            background-color: {Colors.WHITE};
            border-radius: 12px;
            border: 1.5px solid {Colors.BORDER_MID};
        }}
    """

    # 밑줄형 입력 행 (고객/직원 등록·상세)
    UNDERLINE_ROW = f"""
        QFrame {{
            border: none;
            border-bottom: 1.5px solid {Colors.TEXT_MUTED};
            border-radius: 0px;
            background-color: transparent;
        }}
        QLabel, QLineEdit {{
            border: none;
            background: transparent;
            color: {Colors.TEXT_MAIN};
        }}
    """

    # 스크롤바 1: 세로 10px 기본형 (예약관리, 고객관리, 결제취소, 백업, 동의서, 문자관리)
    SCROLLBAR_VERTICAL = """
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

    # 스크롤바 2: 세로·가로 8px + 브랜드 호버형 (결제등록, 시술카테고리)
    SCROLLBAR_BOTH_8PX = f"""
        QScrollBar:vertical {{
            border: none;
            background: #EAEAEA;
            width: 8px;
            margin: 2px 0px 2px 0px;
            border-radius: 4px;
        }}
        QScrollBar::handle:vertical {{
            background: #B0B0B0;
            min-height: 25px;
            border-radius: 4px;
        }}
        QScrollBar::handle:vertical:hover {{
            background: {Colors.PRIMARY};
        }}
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
            background: none;
            height: 0px;
        }}
        QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
            background: none;
        }}
        QScrollBar:horizontal {{
            border: none;
            background: #EAEAEA;
            height: 8px;
            margin: 0px 2px 0px 2px;
            border-radius: 4px;
        }}
        QScrollBar::handle:horizontal {{
            background: #B0B0B0;
            min-width: 25px;
            border-radius: 4px;
        }}
        QScrollBar::handle:horizontal:hover {{
            background: {Colors.PRIMARY};
        }}
        QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
            background: none;
            width: 0px;
        }}
        QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
            background: none;
        }}
    """

    # 스크롤바 3: 슬림 가로 6px (결제등록 카테고리/내역 바, 시술카테고리 가로 스크롤)
    SLIM_H_SCROLLBAR = f"""
        QScrollArea {{
            border: none;
            background: transparent;
        }}
        QScrollBar:horizontal {{
            border: none;
            background: #EAEAEA;
            height: 6px;
            margin: 0px;
            border-radius: 3px;
        }}
        QScrollBar::handle:horizontal {{
            background: #B0B0B0;
            min-width: 24px;
            border-radius: 3px;
        }}
        QScrollBar::handle:horizontal:hover {{
            background: {Colors.PRIMARY};
        }}
        QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
            background: none;
            width: 0px;
        }}
        QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
            background: none;
        }}
    """

    @staticmethod
    def primary_btn(radius: int = 8) -> str:
        return f"""
            QPushButton {{
                background-color: {Colors.PRIMARY};
                color: {Colors.WHITE};
                border: none;
                border-radius: {radius}px;
            }}
            QPushButton:hover {{
                background-color: {Colors.PRIMARY_HOVER};
            }}
        """

    @staticmethod
    def outline_primary_btn(radius: int = 8, hover_bg: str = Colors.SELECTED_BG) -> str:
        return f"""
            QPushButton {{
                background-color: {Colors.WHITE};
                color: {Colors.PRIMARY};
                border: 2px solid {Colors.PRIMARY};
                border-radius: {radius}px;
            }}
            QPushButton:hover {{
                background-color: {hover_bg};
            }}
        """

    @staticmethod
    def danger_btn(radius: int = 6) -> str:
        return f"""
            QPushButton {{
                background-color: {Colors.DANGER};
                color: {Colors.WHITE};
                border: none;
                border-radius: {radius}px;
            }}
            QPushButton:hover {{
                background-color: {Colors.DANGER_HOVER};
            }}
        """

    @staticmethod
    def neutral_btn(radius: int = 8) -> str:
        return f"""
            QPushButton {{
                background-color: {Colors.BORDER_LIGHT};
                color: {Colors.TEXT_DARK};
                border: none;
                border-radius: {radius}px;
            }}
            QPushButton:hover {{
                background-color: {Colors.BORDER_INPUT};
            }}
        """

    @staticmethod
    def progress_bar(radius: int = 4) -> str:
        return f"""
            QProgressBar {{
                border: none;
                background-color: {Colors.BORDER_LIGHT};
                border-radius: {radius}px;
            }}
            QProgressBar::chunk {{
                background-color: {Colors.PRIMARY};
                border-radius: {radius}px;
            }}
        """

    @staticmethod
    def table_basic(radius: int = 6, item_padding: str = "8px", border_css: str = "none") -> str:
        return f"""
            QTableWidget {{
                border: {border_css};
                background-color: {Colors.WHITE};
                border-radius: {radius}px;
                font-size: 13px;
                color: {Colors.TEXT_MAIN};
                outline: none;
            }}
            QTableWidget::item {{
                border-bottom: 1px solid {Colors.BORDER_LIGHT};
                padding: {item_padding};
            }}
            QTableWidget::item:selected {{
                background-color: {Colors.SELECTED_BG};
                color: {Colors.TEXT_MAIN};
                font-weight: bold;
            }}
        """

    @staticmethod
    def checkbox(text_color: str = Colors.TEXT_MAIN, size: int = 18, radius: int = 4, bold: bool = True) -> str:
        check_icon_path = get_checkmark_icon_path()
        weight = "font-weight: bold;" if bold else ""
        return f"""
            QCheckBox {{ color: {text_color}; border: none; background: transparent; {weight} }}
            QCheckBox::indicator {{
                width: {size}px;
                height: {size}px;
                border-radius: {radius}px;
                border: 1.5px solid #A0A0A0;
                background-color: {Colors.WHITE};
            }}
            QCheckBox::indicator:checked {{
                background-color: {Colors.PRIMARY};
                border-color: {Colors.PRIMARY};
                image: url("{check_icon_path}");
            }}
        """

    @staticmethod
    def calendar_widget() -> str:
        return f"""
            QCalendarWidget {{
                background-color: {Colors.WHITE};
                border: none;
                border-radius: 6px;
            }}
            QCalendarWidget QWidget#qt_calendar_navigationbar {{
                background-color: {Colors.PRIMARY};
                min-height: 44px;
                border-top-left-radius: 8px;
                border-top-right-radius: 8px;
                border-bottom-left-radius: 0px;
                border-bottom-right-radius: 0px;
            }}
            QCalendarWidget QToolButton {{
                color: {Colors.WHITE};
                font-size: 13px;
                font-weight: bold;
                background-color: transparent;
                border: none;
                margin: 2px;
                padding: 4px 8px;
                min-width: 32px;
                min-height: 28px;
            }}
            QCalendarWidget QToolButton#qt_calendar_monthbutton,
            QCalendarWidget QToolButton#qt_calendar_yearbutton {{
                min-width: 76px;
                padding-left: 8px;
                padding-right: 18px;
            }}
            QCalendarWidget QToolButton:hover {{
                background-color: {Colors.PRIMARY_HOVER};
                border-radius: 4px;
            }}
            QCalendarWidget QMenu {{
                background-color: {Colors.WHITE};
                color: {Colors.TEXT_MAIN};
                font-size: 12px;
                border: 1px solid {Colors.BORDER_MID};
            }}
            QCalendarWidget QMenu::item {{
                padding: 6px 20px;
                color: {Colors.TEXT_MAIN};
            }}
            QCalendarWidget QMenu::item:selected {{
                background-color: #555555;
                color: {Colors.WHITE};
                font-weight: bold;
            }}
            QCalendarWidget QSpinBox {{
                color: {Colors.WHITE};
                background-color: {Colors.PRIMARY_HOVER};
                border: 1px solid rgba(255, 255, 255, 0.35);
                border-radius: 4px;
                font-weight: bold;
                font-size: 13px;
                min-width: 76px;
                min-height: 28px;
                padding: 2px 6px;
                selection-background-color: {Colors.PRIMARY_PRESSED};
                selection-color: {Colors.WHITE};
            }}
            QCalendarWidget QAbstractItemView:enabled {{
                color: {Colors.TEXT_MAIN};
                background-color: {Colors.WHITE};
                selection-background-color: #4B5563;
                selection-color: {Colors.WHITE};
                font-size: 12px;
                font-weight: bold;
                outline: none;
            }}
            QCalendarWidget QAbstractItemView::item:selected {{
                background-color: #4B5563;
                color: {Colors.WHITE};
                border-radius: 4px;
            }}
            QCalendarWidget QAbstractItemView::item:hover {{
                background-color: #E5E7EB;
                color: #111827;
            }}
            QCalendarWidget QWidget#qt_calendar_calendarview {{
                background-color: {Colors.WHITE};
                border-top-left-radius: 0px;
                border-top-right-radius: 0px;
                border-bottom-left-radius: 6px;
                border-bottom-right-radius: 6px;
            }}
        """

    @staticmethod
    def combo_box(radius: int = 6, font_size: str = "12px", pad_left: int = 10, pad_right: int = 26) -> str:
        arrow_down = get_resource_arrow_path("down")
        font_rule = f"font-size: {font_size};" if font_size else ""
        return f"""
            QComboBox {{
                border: 1.5px solid {Colors.BORDER_INPUT};
                border-radius: {radius}px;
                background-color: {Colors.INPUT_BG};
                color: {Colors.TEXT_MAIN};
                padding-left: {pad_left}px;
                padding-right: {pad_right}px;
                {font_rule}
            }}
            QComboBox:focus {{
                border: 1.5px solid {Colors.PRIMARY};
                background-color: {Colors.WHITE};
            }}
            QComboBox::drop-down {{
                subcontrol-origin: border;
                subcontrol-position: top right;
                width: 24px;
                border: none;
                background: transparent;
            }}
            QComboBox::down-arrow {{
                image: url("{arrow_down}");
                width: 11px;
                height: 11px;
            }}
            QComboBox QAbstractItemView {{
                background-color: {Colors.WHITE};
                color: {Colors.TEXT_MAIN};
                border: 1px solid {Colors.BORDER_MID};
                selection-background-color: {Colors.SELECTED_BG};
                selection-color: {Colors.TEXT_MAIN};
            }}
        """

    @staticmethod
    def date_edit(radius: int = 6, font_size: str = "12px", pad_left: int = 8, pad_right: int = 24) -> str:
        arrow_down = get_resource_arrow_path("down")
        font_rule = f"font-size: {font_size};" if font_size else ""
        return f"""
            QDateEdit {{
                border: 1.5px solid {Colors.BORDER_INPUT};
                border-radius: {radius}px;
                background-color: {Colors.INPUT_BG};
                color: {Colors.TEXT_MAIN};
                padding-left: {pad_left}px;
                padding-right: {pad_right}px;
                {font_rule}
            }}
            QDateEdit:focus {{
                border: 1.5px solid {Colors.PRIMARY};
                background-color: {Colors.WHITE};
            }}
            QDateEdit::drop-down {{
                subcontrol-origin: border;
                subcontrol-position: top right;
                width: 24px;
                border: none;
                background: transparent;
            }}
            QDateEdit::down-arrow {{
                image: url("{arrow_down}");
                width: 10px;
                height: 10px;
            }}
            {Styles.calendar_widget()}
        """

    @staticmethod
    def spin_box(widget_type: str = "QSpinBox", height: int = 32, radius: int = 6, font_size: str = "") -> str:
        arrow_up = get_resource_arrow_path("up")
        arrow_down = get_resource_arrow_path("down")
        btn_h = max(14, height // 2)
        font_rule = f"font-size: {font_size};" if font_size else ""
        return f"""
            {widget_type} {{
                border: 1.5px solid {Colors.BORDER_INPUT};
                border-radius: {radius}px;
                background-color: {Colors.INPUT_BG};
                color: {Colors.TEXT_MAIN};
                padding-left: 8px;
                padding-right: 22px;
                {font_rule}
            }}
            {widget_type}:focus {{
                border: 1.5px solid {Colors.PRIMARY};
                background-color: {Colors.WHITE};
            }}
            {widget_type}::up-button {{
                subcontrol-origin: border;
                subcontrol-position: top right;
                width: 20px;
                height: {btn_h}px;
                border: none;
                background: transparent;
            }}
            {widget_type}::up-arrow {{
                image: url("{arrow_up}");
                width: 10px;
                height: 10px;
            }}
            {widget_type}::down-button {{
                subcontrol-origin: border;
                subcontrol-position: bottom right;
                width: 20px;
                height: {btn_h}px;
                border: none;
                background: transparent;
            }}
            {widget_type}::down-arrow {{
                image: url("{arrow_down}");
                width: 10px;
                height: 10px;
            }}
        """