from dataclasses import asdict
from datetime import datetime
import math
from pathlib import Path
import time

from PySide6.QtCore import Qt, QTimer, QRectF, QPointF, Signal
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen, QPixmap, QIcon
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QFileDialog, QFrame, QGridLayout,
    QHBoxLayout, QHeaderView, QLabel, QMainWindow, QMessageBox, QProgressBar,
    QPushButton, QScrollArea, QSizePolicy, QSpinBox,
    QSystemTrayIcon, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from sitwell_desktop.vision.demo import demo_points
from sitwell_desktop.posture.engine import Decision, PostureEngine, Settings, extract_features
from sitwell_desktop.posture.head import head_overlay
from sitwell_desktop.ui.motion import PageStack
from sitwell_desktop.paths import data_root, model_path, face_model_path, help_file as help_file_path
from sitwell_desktop.storage import Store
from sitwell_desktop.ui.review_panel import ReviewPanel
from sitwell_desktop.vision.camera import CameraProcess
from sitwell_desktop import __version__
from sitwell_desktop.ui.dashboard import DashboardMixin
from sitwell_desktop.ui.companion import CompanionMixin

INK = "#243e32"
TEAL = "#37694f"
LIVE_POINT_COLOR = "#8de2c4"
HELD_POINT_COLOR = "#f1b46f"


def marker_color(point):
    return HELD_POINT_COLOR if getattr(point, "held", False) else LIVE_POINT_COLOR

STYLE = """
QMainWindow, QWidget#canvas { background: #edf2f5; color: #14283e; }
QWidget { font-family: 'Microsoft YaHei UI', 'Microsoft YaHei', 'Segoe UI'; font-size: 13px; color: #14283e; }
QPushButton#menuCard { background: #ffffff; border: 1px solid #dae4ec; border-radius: 18px; padding: 0; }
QPushButton#menuCard:hover { background: #f7fbfc; border-color: #85b4bc; }
QPushButton#menuCard:focus { border: 2px solid #0f7069; }
QPushButton#menuCard:pressed { background: #e3f0f2; }
QPushButton#menuCard[featured="true"] {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #14283e, stop:1 #145454);
    border-color: #18394b;
}
QPushButton#menuCard[featured="true"]:hover, QPushButton#menuCard[featured="true"]:focus { border: 2px solid #79beba; }
QPushButton#menuCard[featured="true"] QLabel#menuHeading { color: #ffffff; font-size: 31px; }
QPushButton#menuCard[featured="true"] QLabel#menuSummary, QPushButton#menuCard[featured="true"] QLabel#menuArrow { color: #c3e4e1; }
QLabel#heroAction { background: #bce9df; color: #123a3a; border-radius: 8px; padding: 9px 13px; font-weight: 700; }
QLabel#menuHeading { font-size: 20px; font-weight: 700; }
QLabel#menuSummary { font-size: 13px; color: #4f6678; }
QLabel#menuArrow { font-size: 22px; color: #0f7069; }
QFrame#homeClockTile { background: #e5f4f0; border-radius: 10px; }
QFrame#homeClockTile[kind="water"] { background: #e9f1fa; }
QLabel#homeClock { font-size: 22px; font-weight: 700; }
QFrame#todayOverview { background: #f8fbfc; border: 1px solid #dae4ec; border-radius: 14px; }
QLabel#overviewValue { font-size: 22px; font-weight: 700; color: #14283e; }
QLabel#brand { font-size: 27px; font-weight: 700; color: #14283e; }
QLabel#sideTag { color: #45644d; background: #d9e4d3; border-radius: 6px; padding: 6px 10px; }
QLabel#eyebrow { font-size: 11px; font-weight: 600; letter-spacing: 2px; color: #6e8592; }
QLabel#pageTitle { font-size: 30px; font-weight: 700; }
QLabel#muted, QLabel#cardSub { color: #51687a; font-size: 12px; }
QLabel#cardTitle { font-weight: 600; font-size: 15px; }
QLabel#metricValue { font-size: 30px; font-weight: 650; }
QLabel#metricLabel { color: #71838e; font-size: 12px; }
QFrame#card { background: #ffffff; border: 1px solid #dae4ec; border-radius: 16px; }
QLabel#badge { padding: 7px 12px; border: 1px solid #d6e5df; background: #eaf4ee; color: #326955; border-radius: 7px; font-size: 12px; }
QLabel#demoBadge { padding: 7px 12px; border: 1px solid #f0d7a6; background: #fff5e1; color: #90610a; border-radius: 7px; font-size: 12px; }
QLabel#statusTitle { font-size: 21px; font-weight: 700; }
QLabel#notice { padding: 10px 14px; border: 1px solid #e1e6dc; background: #eef1e9; color: #526951; border-radius: 7px; }
QLineEdit { background: white; border: 1px solid #dce3d8; border-radius: 7px; padding: 9px; }
QFrame#coachCard { background: #f7fcfb; border: 1px solid #cde5e1; border-radius: 16px; }
QLabel#adviceTitle { font-size: 25px; font-weight: 700; color: #14283e; }
QLabel#stepNumber { color: #71866d; font-size: 12px; font-weight: 600; }
QFrame#reminderCard { background: #ffffff; border: 1px solid #dae4ec; border-top: 4px solid #0f7069; border-radius: 16px; }
QFrame#reminderCard[kind="water"] { border-top: 4px solid #3977ab; }
QLabel#reminderClock { font-size: 38px; font-weight: 700; }
QLabel#dailySummary { font-size: 15px; color: #4f6678; }
QPushButton { border: 1px solid #dce3e7; border-radius: 7px; background: #ffffff; padding: 9px 15px; font-weight: 500; }
QPushButton:hover { background: #f1f6f5; border-color: #a9c9c0; }
QPushButton:disabled { color: #9caab2; background: #f0f3f4; border-color: #e4e8eb; }
QPushButton#primary { background: #0f7069; color: white; border: 1px solid #0f7069; }
QPushButton#primary:hover { background: #0b5954; }
QPushButton#primary:disabled { background: #91bcb3; border-color: #91bcb3; }
QPushButton#danger { color: #b25545; }
QComboBox, QSpinBox { background: white; border: 1px solid #dce3e7; border-radius: 6px; padding: 7px 10px; min-height: 20px; }
QComboBox::drop-down { border: none; width: 22px; }
QComboBox QAbstractItemView { background: white; selection-background-color: #e2f1ec; color: #243e32; }
QProgressBar { border: none; border-radius: 3px; background: #e9eff1; height: 6px; text-align: center; }
QProgressBar::chunk { background: #37694f; border-radius: 3px; }
QProgressBar#reminderProgress::chunk { background: #0f7069; }
QProgressBar#reminderProgress[kind="water"]::chunk { background: #3977ab; }
QTableWidget { background: white; alternate-background-color: #f8fafb; border: none; gridline-color: #edf1f3; selection-background-color: #e3f1ed; selection-color: #243e32; }
QHeaderView::section { background: #f4f7f8; color: #71838e; border: none; border-bottom: 1px solid #e2e8eb; padding: 11px 8px; font-weight: 500; }
QScrollArea { border: none; background: transparent; }
QScrollBar:vertical { background: #edf2f5; width: 8px; margin: 0; }
QScrollBar::handle:vertical { background: #c8d3d9; border-radius: 4px; min-height: 30px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QCheckBox { spacing: 8px; }
QToolTip { color: #243e32; background: #ffffff; border: 1px solid #d5e0e5; padding: 6px; }
"""


def label(text, name=None, wrap=False):
    result = QLabel(text)
    if name:
        result.setObjectName(name)
    result.setWordWrap(wrap)
    return result


def card():
    frame = QFrame()
    frame.setObjectName("card")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(20, 18, 20, 18)
    layout.setSpacing(12)
    return frame, layout


def reserve_text(widget, lines=1, line_height=22):
    """Keep live text and temporarily hidden rows from moving the scroll page."""
    widget.setFixedHeight(lines * line_height)
    widget.setAlignment(Qt.AlignLeft | (Qt.AlignVCenter if lines == 1 else Qt.AlignTop))
    policy = widget.sizePolicy()
    policy.setRetainSizeWhenHidden(True)
    widget.setSizePolicy(policy)


def duration(seconds):
    seconds = max(0, int(seconds))
    return f"{seconds // 60:02d}:{seconds % 60:02d}"


def tracking_hint(method):
    return ("保持面部可见；肩部不入镜时仅检测头部，肩部可见时一并校准。" if method == "landmarks"
            else "实验定位：面部和脖子两侧的上肩边缘需入镜；轮廓可能不稳定。")


def local_date(value):
    if value == "interrupted":
        return "异常中断"
    try:
        return datetime.fromisoformat(value).astimezone().strftime("%m-%d %H:%M:%S")
    except (ValueError, TypeError):
        return "进行中"


class VideoCanvas(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumSize(440, 300)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.image = None
        self.points = []
        self.is_demo = False
        self.tracking = False
        self.caption = "摄像头尚未开启"
        self.state = "idle"
        self.reference_y = None

    def set_frame(self, image, points, state, caption, demo=False, reference_y=None):
        self.image = image
        self.points = points
        self.state = state
        self.caption = caption
        self.is_demo = demo
        self.tracking = True
        self.reference_y = reference_y
        self.update()

    def clear(self, caption="摄像头尚未开启"):
        self.image, self.points = None, []
        self.tracking = False
        self.is_demo = False
        self.caption = caption
        self.reference_y = None
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        area = QRectF(self.rect())
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#182e3c"))
        p.drawRoundedRect(area, 10, 10)
        if self.image is not None:
            fitted = self.image.size().scaled(self.size(), Qt.KeepAspectRatio)
            r = QRectF((self.width() - fitted.width()) / 2, (self.height() - fitted.height()) / 2, fitted.width(), fitted.height())
            p.drawImage(r, self.image)
        else:
            r = area.adjusted(25, 18, -25, -18)
            p.setPen(QPen(QColor("#254352"), 1))
            for x in range(0, self.width(), 36):
                p.drawLine(x, 0, x, self.height())
            for y in range(0, self.height(), 36):
                p.drawLine(0, y, self.width(), y)

        if self.reference_y is not None and self.tracking:
            p.setPen(QPen(QColor("#c6ddf0"), 1, Qt.DashLine))
            yy = r.y() + self.reference_y * r.height()
            p.drawLine(QPointF(r.x() + r.width() * 0.18, yy), QPointF(r.x() + r.width() * 0.82, yy))

        if self.points:
            connections = [(11, 12), (11, 13), (13, 15), (12, 14), (14, 16), (11, 23), (12, 24), (23, 24), (0, 7), (0, 8), (0, 2), (0, 5), (2, 5)]
            if self.is_demo and min(self.points[11].visibility, self.points[12].visibility) > .6:
                p.setPen(QPen(QColor("#355361"), 48, Qt.SolidLine, Qt.RoundCap))
                a, b = self.points[11], self.points[12]
                midx = (a.x + b.x) / 2
                p.drawLine(QPointF(r.x() + midx * r.width(), r.y() + 0.50 * r.height()), QPointF(r.x() + midx * r.width(), r.y() + 0.95 * r.height()))
                nose = self.points[0]
                p.setBrush(QColor("#355361"))
                p.setPen(Qt.NoPen)
                p.drawEllipse(QPointF(r.x() + nose.x * r.width(), r.y() + (nose.y + 0.01) * r.height()), r.width() * 0.065, r.height() * 0.095)
            for a, b in connections:
                if min(self.points[a].visibility, self.points[b].visibility) < 0.6:
                    continue
                x, y = self.points[a], self.points[b]
                retained = getattr(x, "held", False) or getattr(y, "held", False)
                p.setPen(QPen(QColor(HELD_POINT_COLOR if retained else LIVE_POINT_COLOR), 2.4,
                              Qt.DashLine if retained else Qt.SolidLine, Qt.RoundCap))
                p.drawLine(QPointF(r.x() + x.x * r.width(), r.y() + x.y * r.height()), QPointF(r.x() + y.x * r.width(), r.y() + y.y * r.height()))
            p.setPen(QPen(QColor("#173841"), 2))
            for i in (0, 2, 5, 7, 8, 11, 12, 13, 14, 15, 16):
                v = self.points[i]
                if v.visibility > 0.6:
                    p.setBrush(QColor(marker_color(v)))
                    p.drawEllipse(QPointF(r.x() + v.x * r.width(), r.y() + v.y * r.height()), 4.0, 4.0)
        elif not self.tracking:
            p.setPen(QPen(QColor("#708d9d"), 2))
            center = QPointF(self.width() / 2, self.height() / 2 - 20)
            p.drawRoundedRect(QRectF(center.x() - 34, center.y() - 25, 68, 50), 9, 9)
            p.drawEllipse(center, 12, 12)
            p.setPen(QColor("#b4c6cf"))
            p.setFont(QFont("Microsoft YaHei UI", 11))
            p.drawText(QRectF(0, center.y() + 40, self.width(), 35), Qt.AlignCenter, "你的画面只留在这台电脑")

        p.setPen(Qt.NoPen)
        p.setBrush(QColor(12, 27, 37, 200))
        p.drawRoundedRect(QRectF(14, 14, 210, 29), 6, 6)
        p.setPen(QColor("#ffe0a3" if self.is_demo else "#bde8d7"))
        p.setFont(QFont("Microsoft YaHei UI", 9))
        tag = "演示数据 · 非摄像头检测" if self.is_demo else "LOCAL ONLY  /  本机处理"
        p.drawText(QRectF(24, 14, 205, 29), Qt.AlignVCenter, tag)
        p.setBrush(QColor(12, 27, 37, 200))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(QRectF(14, self.height() - 44, self.width() - 28, 30), 5, 5)
        p.setPen(QColor("#d4e3e9"))
        p.drawText(QRectF(25, self.height() - 44, self.width() - 50, 30), Qt.AlignVCenter, self.caption)


class Sparkline(QWidget):
    def __init__(self):
        super().__init__()
        self.values = []
        self.setMinimumHeight(55)
        self.setMaximumHeight(70)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height() - 5
        p.setPen(QPen(QColor("#d9e3e7"), 1, Qt.DashLine))
        p.drawLine(0, int(h * 0.55), w, int(h * 0.55))
        if not self.values:
            p.setPen(QColor("#91a1ac"))
            p.drawText(self.rect(), Qt.AlignCenter, "开启后显示相对变化趋势")
            return
        points = [QPointF(i * w / 89, h - min(2.0, v) / 2 * (h - 6)) for i, v in enumerate(self.values[-90:]) if v is not None]
        # Draw segments separately so missing observations cannot look like recovery.
        previous = None
        for i, v in enumerate(self.values[-90:]):
            if v is None:
                previous = None
                continue
            q = QPointF(i * w / 89, h - min(2.0, v) / 2 * (h - 6))
            p.setPen(QPen(QColor("#37694f" if v <= 1 else "#d99449"), 2))
            if previous is not None:
                p.drawLine(previous, q)
            previous = q


class CalibrationDialog(QDialog):
    """Live, non-blocking modal wizard; the owner keeps receiving camera frames."""
    def __init__(self, owner):
        super().__init__(owner)
        self.setWindowTitle("坐伴 · 个人校准")
        self.setWindowModality(Qt.WindowModal)
        self.setMinimumWidth(580)
        self.resize(640, 525)
        self.collecting = False
        self.completed = False
        self.stage = "reference"
        self.failure_message = ""
        self.setObjectName("canvas")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)
        self.heading = label("第一步 · 坐直", "statusTitle")
        layout.addWidget(self.heading)
        self.instructions = label("自然坐直，保持 1 秒。", "notice", True)
        layout.addWidget(self.instructions)
        self.preview = VideoCanvas()
        self.preview.setMinimumSize(450, 265)
        layout.addWidget(self.preview, 1)
        self.message = label("请让脸进入画面。", wrap=True)
        layout.addWidget(self.message)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(7)
        layout.addWidget(self.progress)
        buttons = QHBoxLayout()
        cancel = QPushButton("取消并结束")
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        buttons.addStretch()
        self.skip_button = QPushButton("跳过")
        self.skip_button.clicked.connect(owner._finish_calibration)
        self.skip_button.hide()
        buttons.addWidget(self.skip_button)
        self.capture_button = QPushButton("等待面部入镜")
        self.capture_button.setObjectName("primary")
        self.capture_button.setEnabled(False)
        self.capture_button.clicked.connect(owner._start_calibration_capture)
        buttons.addWidget(self.capture_button)
        layout.addLayout(buttons)

    def reset_reference(self):
        self.stage = "reference"
        self.failure_message = ""
        self.heading.setText("第一步 · 坐直")
        self.skip_button.hide()
        self.instructions.setText("自然坐直，保持 1 秒。")

    def offer_problem(self, error=""):
        self.stage = "problem"
        self.collecting = False
        self.failure_message = error
        self.heading.setText("第二步 · 错误坐姿（可跳过）")
        self.instructions.setText("做出平时含胸或驼背的姿势，保持 1 秒。")
        self.progress.setValue(0)
        self.message.setText("两种坐姿差异太小，请重试或跳过。" if error else "")
        self.skip_button.show()
        self.skip_button.setEnabled(True)

    def observe(self, image, points, decision, valid, demo):
        self.preview.set_frame(image, points, decision.state, "演示数据" if demo else "", demo)
        if self.collecting:
            self.capture_button.setEnabled(False)
            self.capture_button.setText("采集中…")
            self.progress.setValue(round(decision.calibration_progress * 100))
            self.message.setText("请保持不动。" if valid else "请让脸回到画面。")
        else:
            self.capture_button.setEnabled(valid)
            action = "采集错误坐姿" if self.stage == "problem" else "采集坐直姿势"
            self.capture_button.setText(action if valid else "等待面部入镜")
            self.message.setText("两种坐姿差异太小，请重试或跳过。" if self.failure_message
                                 else "" if valid else "请让脸进入画面。")


class MainWindow(CompanionMixin, DashboardMixin, QMainWindow):
    shutdown_ready = Signal()
    PAGE_HOME, PAGE_POSTURE, PAGE_HEALTH, PAGE_RECORDS, PAGE_SETTINGS, PAGE_LINK, PAGE_REVIEW = range(7)
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"坐伴 SitWell {__version__} · AI 健康陪伴")
        self.resize(1380, 900)
        self.setMinimumSize(1120, 740)
        self.setStyleSheet(STYLE)
        self.store = Store(data_root() / "sitwell.sqlite3")
        self.settings = Settings()
        saved = self.store.load_settings()
        for key in ("hold_seconds", "cooldown_seconds", "sound", "mode", "sensitivity", "tracking_method"):
            if key in saved:
                setattr(self.settings, key, saved[key])
        if saved.get("policy_version", 1) < 2 and self.settings.hold_seconds == 15:
            self.settings.hold_seconds = 5.0
        self.settings.hold_seconds = min(90.0, max(2.0, float(self.settings.hold_seconds)))
        self.settings.cooldown_seconds = min(600.0, max(15.0, float(self.settings.cooldown_seconds)))
        if self.settings.mode not in ("screen", "reading"):
            self.settings.mode = "screen"
        if saved.get("policy_version", 1) < 3 and self.settings.sensitivity == "sensitive":
            self.settings.sensitivity = "high"
        if self.settings.sensitivity not in ("high", "sensitive", "standard", "relaxed"):
            self.settings.sensitivity = "high"
        if self.settings.tracking_method not in ("landmarks", "upper_contour"):
            self.settings.tracking_method = "landmarks"
        self.settings.mode = "unified"
        try:
            self.settings.sensitivity_percent = max(1, min(100, int(saved.get("sensitivity_percent", {"high": 76, "sensitive": 53, "standard": 34, "relaxed": 16}[self.settings.sensitivity]))))
        except (ValueError, TypeError):
            self.settings.sensitivity_percent = 76
        levels = (16, 34, 53, 76)
        self.settings.sensitivity_percent = min(levels, key=lambda value: abs(value-self.settings.sensitivity_percent))
        self.settings.sensitivity = ("relaxed", "standard", "sensitive", "high")[levels.index(self.settings.sensitivity_percent)]
        self.store.save_settings(asdict(self.settings))
        self.engine = PostureEngine(self.settings)
        self.worker = None
        self.active = False
        self.source = "camera"
        self.session_id = None
        self.session_start = 0.0
        self.last_packet = 0.0
        self.last_checkpoint = 0.0
        self.last_trace = 0.0
        self.last_decision = Decision("idle", "准备开始坐姿观察", "开启摄像头后，先完成个人校准")
        self.demo_start = 0.0
        self.reference_line = None
        self.calibration_dialog = None
        self.last_features = None
        self.last_mode_notice = ""
        self._init_companion()
        self._init_wellbeing(saved)
        self.review_panel = ReviewPanel(self, saved.get("daily_review"))
        self._build()
        self._render_wellbeing(time.monotonic())
        self.tray = QSystemTrayIcon(self)
        icon = QPixmap(40, 40)
        icon.fill(QColor(TEAL))
        painter = QPainter(icon)
        painter.setPen(QColor("white"))
        painter.setFont(QFont("Segoe UI", 23, QFont.Bold))
        painter.drawText(icon.rect(), Qt.AlignCenter, "S")
        painter.end()
        self.setWindowIcon(QIcon(icon))
        self.tray.setIcon(QIcon(icon))
        self.tray.setToolTip("坐伴 SitWell")
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray.show()
        self._setup_tray()
        previous_alerts = self.store.alert_reviews("camera")
        if previous_alerts:
            self._show_alert_feedback(previous_alerts[0]["id"])
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(100)
        self._render_decision(self.last_decision)

    def _build(self):
        root = QWidget()
        root.setObjectName("canvas")
        main = QVBoxLayout(root)
        main.setContentsMargins(28, 25, 28, 18)
        main.setSpacing(17)
        top = QHBoxLayout()
        top.addWidget(label("坐伴", "brand"))
        top.addWidget(label(f"v{__version__}", "muted"))
        self.home_button = QPushButton("返回主菜单")
        self.home_button.clicked.connect(lambda: self._page(self.PAGE_HOME))
        self.home_button.hide()
        top.addWidget(self.home_button)
        top.addStretch()
        self.quiet_button = QPushButton("免打扰 30 分钟")
        self.quiet_button.clicked.connect(self._toggle_quiet)
        top.addWidget(self.quiet_button)
        self.date_label = label(datetime.now().strftime("%Y.%m.%d"), "muted")
        top.addWidget(self.date_label)
        top.addSpacing(15)

        main.addLayout(top)
        self.pages = PageStack()
        for builder in (self._home_page, self._posture_page, self._health_page):
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setWidget(builder())
            self.pages.addWidget(scroll)
        self.pages.addWidget(self._records_page())
        self.pages.addWidget(self._settings_page())
        for builder in (self._link_page, self._review_page):
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setWidget(builder())
            self.pages.addWidget(scroll)
        main.addWidget(self.pages, 1)
        self.notice = label("", "notice", True)
        self.notice.hide()
        self.status_serial = 0
        main.addWidget(self.notice)
        self.setCentralWidget(root)

    def _status(self, text):
        self.notice.setText(text)
        self.notice.setVisible(bool(text))
        self.status_serial += 1
        serial = self.status_serial
        if text and not any(word in text for word in ("错误", "失败", "不可用", "无法", "未找到")):
            QTimer.singleShot(6000, self, lambda: self.notice.hide() if serial == self.status_serial else None)

    def _heading(self, title, subtitle):
        layout = QVBoxLayout()
        layout.setSpacing(4)
        layout.addWidget(label(title, "pageTitle"))
        if subtitle:
            sub = label(subtitle, "muted", True)
            sub.setMinimumWidth(480)
            layout.addWidget(sub)
        return layout

    def _records_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)
        layout.addLayout(self._heading("观察记录", ""))
        toolbar = QHBoxLayout()
        self.filter_combo = QComboBox()
        self.filter_combo.addItems(["仅真实摄像头", "仅演示数据", "全部记录"])
        self.filter_combo.currentIndexChanged.connect(self._refresh_records)
        toolbar.addWidget(self.filter_combo)
        refresh = QPushButton("刷新")
        refresh.clicked.connect(self._refresh_records)
        toolbar.addWidget(refresh)
        toolbar.addStretch()
        export = QPushButton("导出 CSV")
        export.clicked.connect(self._export)
        toolbar.addWidget(export)
        clear = QPushButton("清空历史")
        clear.clicked.connect(self._clear_history)
        toolbar.addWidget(clear)
        layout.addLayout(toolbar)
        frame, col = card()
        col.addWidget(label("观察会话 · 最近 100 条", "cardTitle"))
        self.session_table = self._table(["开始时间", "数据来源", "起始模式", "有效观察", "偏离累计", "提醒", "状态"])
        self.session_table.itemSelectionChanged.connect(self._selected_session)
        col.addWidget(self.session_table)
        layout.addWidget(frame, 3)
        frame, col = card()
        self.event_heading = label("选择一条会话查看事件", "cardTitle")
        col.addWidget(self.event_heading)
        self.events_table = self._table(["发生时间", "类型", "事件说明", "会话内时间"])
        self.events_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        col.addWidget(self.events_table)
        layout.addWidget(frame, 2)
        layout.addWidget(self._feedback_records(), 2)
        return page

    @staticmethod
    def _table(columns):
        table = QTableWidget(0, len(columns))
        table.setHorizontalHeaderLabels(columns)
        table.setAlternatingRowColors(True)
        table.setShowGrid(False)
        table.verticalHeader().setVisible(False)
        table.verticalHeader().setDefaultSectionSize(40)
        table.setSelectionBehavior(QTableWidget.SelectRows)
        table.setSelectionMode(QTableWidget.SingleSelection)
        table.setEditTriggers(QTableWidget.NoEditTriggers)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        return table

    def _posture_preferences(self):
        box, col = card()
        col.addWidget(label("坐姿设置", "cardTitle"))
        for title, attr, minimum, maximum, value in (
            ("偏离累计多久后提醒", "hold_spin", 2, 90, self.settings.hold_seconds),
            ("两次提醒的最小间隔", "cooldown_spin", 15, 600, self.settings.cooldown_seconds),
        ):
            row = QHBoxLayout()
            row.addWidget(label(title))
            row.addStretch()
            spin = QSpinBox()
            spin.setRange(minimum, maximum)
            spin.setValue(int(value))
            spin.setSuffix(" 秒")
            spin.setFixedWidth(130)
            setattr(self, attr, spin)
            spin.valueChanged.connect(self._save_settings)
            row.addWidget(spin)
            col.addLayout(row)
        sensitivity_row = QHBoxLayout()
        sensitivity_row.addWidget(label("偏离检测灵敏度"))
        sensitivity_row.addStretch()
        self.sensitivity_combo = QComboBox()
        self.sensitivity_combo.addItems(["宽松", "标准", "灵敏", "高灵敏"])
        self.sensitivity_combo.setCurrentIndex((16, 34, 53, 76).index(self.settings.sensitivity_percent))
        self.sensitivity_combo.currentIndexChanged.connect(self._save_settings)
        sensitivity_row.addWidget(self.sensitivity_combo)
        col.addLayout(sensitivity_row)
        tracking_row = QHBoxLayout()
        tracking_row.addWidget(label("肩部定位方式"))
        tracking_row.addStretch()
        self.tracking_combo = QComboBox()
        self.tracking_combo.addItems(["v0.3 关键点（默认）", "上肩轮廓（实验）"])
        self.tracking_combo.setCurrentIndex(0 if self.settings.tracking_method == "landmarks" else 1)
        self.tracking_combo.currentIndexChanged.connect(self._change_tracking_method)
        tracking_row.addWidget(self.tracking_combo)
        col.addLayout(tracking_row)
        return box

    def _settings_page(self):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addLayout(self._heading("通用", ""))
        self.sound_check = QCheckBox("提醒声音")
        self.sound_check.setChecked(self.settings.sound)
        self.sound_check.toggled.connect(self._save_settings)
        layout.addWidget(self.sound_check)
        help_button = QPushButton("使用说明")
        help_button.clicked.connect(self._show_help)
        layout.addWidget(help_button, alignment=Qt.AlignLeft)
        layout.addWidget(label(f"坐伴 v{__version__}", "muted"))
        layout.addStretch()
        scroll.setWidget(page)
        return scroll

    def _show_help(self):
        from PySide6.QtWidgets import QTextBrowser
        import sys
        help_file = help_file_path()
        if not help_file.is_file() and getattr(sys, "frozen", False):
            help_file = Path(sys.executable).parent / help_file.name
        dialog = QDialog(self)
        dialog.setWindowTitle("使用说明")
        dialog.resize(720, 560)
        col = QVBoxLayout(dialog)
        view = QTextBrowser()
        try:
            view.setPlainText(help_file.read_text(encoding="utf-8-sig"))
        except OSError:
            view.setPlainText("使用说明文件未找到。")
        col.addWidget(view)
        dialog.exec()

    def _page(self, index):
        changed = self.pages.currentIndex() != index
        if changed:
            self.pages.finish_transition()
        self.pages.setCurrentIndex(index)
        self.home_button.setVisible(index != self.PAGE_HOME)
        if index == self.PAGE_HOME:
            self._render_home_overview(time.monotonic())
        if index == self.PAGE_RECORDS:
            self._refresh_records()
        if index == self.PAGE_LINK and self.phone_panel.server is None:
            self.phone_panel.refresh_addresses()
        if changed:
            self.pages.enter(backwards=index == self.PAGE_HOME)

    def _save_settings(self, *_):
        if not hasattr(self, "sound_check"):
            return
        self.settings.hold_seconds = self.hold_spin.value()
        self.settings.cooldown_seconds = self.cooldown_spin.value()
        self.settings.sound = self.sound_check.isChecked()
        self.settings.sensitivity_percent = (16, 34, 53, 76)[self.sensitivity_combo.currentIndex()]
        self.settings.sensitivity = ("relaxed", "standard", "sensitive", "high")[self.sensitivity_combo.currentIndex()]
        self.store.save_settings(asdict(self.settings))
        self._render_home_overview(time.monotonic())

    def _change_tracking_method(self, index):
        if self.active or self.worker is not None:
            self.tracking_combo.blockSignals(True)
            self.tracking_combo.setCurrentIndex(0 if self.settings.tracking_method == "landmarks" else 1)
            self.tracking_combo.blockSignals(False)
            return
        self.settings.tracking_method = "landmarks" if index == 0 else "upper_contour"
        self.store.save_settings(asdict(self.settings))
        self.engine.reset_reference()
        self.last_features = None
        self.reference_line = None
        self.tracking_caption.setText("●  v0.3 关键点定位" if index == 0 else "●  实验：上肩轮廓定位")
        self.video.clear("定位方式已切换，重新开启守护后校准")
        self._status(tracking_hint(self.settings.tracking_method))

    def _toggle(self):
        if self.active:
            self.stop()
        else:
            self.start(demo=self.source_combo.currentIndex() == 1)

    def start(self, demo=False):
        self._page(self.PAGE_POSTURE)
        if self.active or self.worker is not None:
            return
        self.source_combo.setCurrentIndex(1 if demo else 0)
        if not demo and (not model_path().exists() or not face_model_path().exists()):
            self._status("未找到本地模型。请先运行「安装依赖.bat」；也可以选择演示模式检查界面。")
            return
        self.source = "demo" if demo else "camera"
        self.engine = PostureEngine(self.settings)
        self.session_start = time.monotonic()
        self.demo_start = self.session_start
        self.last_checkpoint = self.session_start
        self.last_trace = 0.0
        self.last_packet = self.session_start
        self.reference_line = None
        self.last_features = None
        self.sparkline.values.clear()
        self.session_id = self.store.start(self.source, self.settings.mode)
        self.active = True
        self.source_combo.setEnabled(False)
        self.camera_spin.setEnabled(False)
        self.tracking_combo.setEnabled(False)
        self.start_button.setText("结束守护")
        self.calibrate_button.setEnabled(True)
        self.snooze_button.setEnabled(False)
        self.source_badge.setText("演示数据 · 非真实检测" if demo else "摄像头 · 启动中")
        self.source_badge.setObjectName("demoBadge" if demo else "badge")
        self.source_badge.style().unpolish(self.source_badge)
        self.source_badge.style().polish(self.source_badge)
        self._event("start", "演示会话（合成数据）" if demo else "真实摄像头会话")
        if demo:
            self._status("演示模式已开启：请先在弹出的框中完成校准；合成数据不会作为真实检测效果。")
        else:
            self._status("正在启动本地模型与摄像头；请在校准框中完成姿态采集。")
            self.worker = CameraProcess(model_path(), self.camera_spin.value(), self.settings.tracking_method, self)
            self.worker.frame_ready.connect(self._camera_frame)
            self.worker.status.connect(self._status)
            self.worker.failed.connect(self._camera_error)
            self.worker.finished.connect(self._worker_finished)
            try:
                self.worker.start()
            except OSError:
                self.worker.deleteLater()
                self.worker = None
                self._camera_error("无法启动摄像头进程，请重试。")
                return
        self._calibrate("每次开启守护，先完成个人校准")
        self._sync_companion()

    def stop(self):
        if not self.active:
            return
        self._event("stop", "结束观察并释放摄像头")
        self._finish_session()
        self.active = False
        self._sync_companion()
        if self.calibration_dialog is not None:
            self.calibration_dialog.accept()
        if self.worker is not None:
            self.worker.requestInterruption()
            self.start_button.setEnabled(False)
            self._status("正在释放摄像头…")
        else:
            self._status("本次观察已结束，记录已保存在本机。")
        self.start_button.setText("开始坐姿守护")
        self.source_combo.setEnabled(self.worker is None)
        self.camera_spin.setEnabled(self.worker is None and self.source_combo.currentIndex() == 0)
        self.tracking_combo.setEnabled(self.worker is None)
        self.calibrate_button.setEnabled(False)
        self.snooze_button.setEnabled(False)
        self.source_badge.setText("本次已结束")
        self.video.clear("观察已结束 · 摄像头已请求关闭")
        self.fps_label.setText("已停止")
        self._render_decision(Decision("idle", "这一段，辛苦了", "记录已保留；再次开启时请重新校准"))

    def _worker_finished(self):
        worker = self.worker
        self.worker = None
        if self.active:
            self.stop()
        self.start_button.setEnabled(True)
        self.source_combo.setEnabled(True)
        self.camera_spin.setEnabled(self.source_combo.currentIndex() == 0)
        self.tracking_combo.setEnabled(True)
        if worker:
            worker.deleteLater()
        if self.force_exit:
            QTimer.singleShot(0, self.close)
        elif self.notice.text() == "正在释放摄像头…":
            self._status("已释放摄像头，可以重新开启。")

    def _camera_error(self, message):
        self.stop()
        self._status("摄像头未就绪：" + message)
        self.video.clear("摄像头不可用 · 可切换到演示模式")

    def _finish_session(self):
        if self.session_id is not None:
            self.store.checkpoint(self.session_id, self.engine, finish=True)
            self.session_id = None

    def _event(self, kind, detail):
        if self.session_id is not None:
            return self.store.event(self.session_id, kind, detail, time.monotonic() - self.session_start)

    def _calibrate(self, context="重新校准"):
        if not self.active:
            return
        self.engine.reset_reference()
        self.reference_line = None
        self.snooze_button.setEnabled(False)
        if self.source == "demo":
            self.demo_start = time.monotonic()
        if self.calibration_dialog is None:
            dialog = CalibrationDialog(self)
            self.calibration_dialog = dialog
            dialog.finished.connect(lambda result, d=dialog: self._calibration_closed(d, result))
            dialog.open()
        else:
            dialog = self.calibration_dialog
            dialog.collecting = False
            dialog.completed = False
            dialog.reset_reference()
            dialog.progress.setValue(0)
        self._event("calibration_open", str(context))
        self._render_decision(Decision("uncalibrated", "等待完成个人校准", "校准框中采集完成后才开始检测和计时"))

    def _start_calibration_capture(self):
        dialog = self.calibration_dialog
        if not self.active or dialog is None or self.last_features is None:
            return
        if dialog.collecting:
            return
        if dialog.stage == "problem":
            self.engine.begin_problem_capture()
            self._event("contrast_start", "采集错误坐姿")
        else:
            self.engine.begin_calibration()
            self._event("calibration_start", "采集「" + "统一坐姿" + "」参考姿态")
        dialog.collecting = True
        dialog.failure_message = ""
        dialog.skip_button.setEnabled(False)
        dialog.capture_button.setEnabled(False)
        dialog.message.setText("请保持不动。")
        if self.source == "demo" and dialog.stage == "reference":
            self.demo_start = time.monotonic()

    def _learn_problem(self):
        if not self.active or self.engine.baseline is None or self.calibration_dialog is not None:
            return
        self.engine.pause_for_contrast()
        self.snooze_button.setEnabled(False)
        dialog = CalibrationDialog(self)
        self.calibration_dialog = dialog
        dialog.offer_problem()
        dialog.finished.connect(lambda result, d=dialog: self._calibration_closed(d, result))
        dialog.open()

    def _finish_calibration(self, *_):
        dialog = self.calibration_dialog
        if not self.active or dialog is None or self.engine.baseline is None or dialog.collecting:
            return
        self.engine.finish_calibration()
        self.snooze_button.setEnabled(True)
        dialog.completed = True
        dialog.accept()
        has_contrast = self.engine.contrast_template is not None
        rule = f"头肩需 3 项、仅头部需 2 项超阈值；连续 {self.settings.recovery_seconds:g} 秒未偏离才清零偏离计时。"
        self._event("calibration_done", rule + ("已记录个人姿态对照" if has_contrast else "未记录姿态对照"))
        self._status("坐姿陪伴已开始。可以参考首页建议，调整到更舒服的位置。")

    def _calibration_closed(self, dialog, result):
        dialog.deleteLater()
        if self.calibration_dialog is not dialog:
            return
        self.calibration_dialog = None
        if result == QDialog.Rejected and self.active:
            self._event("calibration_cancel", "取消校准，结束守护")
            self.engine.reset_reference()
            self.stop()

    def _snooze(self):
        if time.monotonic() < self.posture_pause_until:
            self._resume_posture_reminders()
            return
        from PySide6.QtWidgets import QMenu, QInputDialog
        menu = QMenu(self)
        direct = menu.addAction("直接暂停")
        timed = menu.addAction("定时恢复…")
        selected = menu.exec(self.snooze_button.mapToGlobal(self.snooze_button.rect().bottomLeft()))
        if selected == direct:
            self._pause_posture_reminders()
        elif selected == timed:
            minutes, ok = QInputDialog.getInt(self, "暂停提醒", "多少分钟后自动开启", 5, 1, 180)
            if ok:
                self._pause_posture_reminders(minutes)

    def _camera_frame(self, packet):
        if not self.active or self.source != "camera":
            return
        self.last_packet = time.monotonic()
        image = packet["image"]
        qimage = QImage(image.data, image.shape[1], image.shape[0], image.strides[0], QImage.Format_RGB888).copy()
        self._consume(packet["features"], packet["reason"], packet["timestamp"], packet["points"], qimage, packet.get("held"))
        self.fps_label.setText(f"处理 {packet['latency_ms']:.0f} ms / 帧")
        self.source_badge.setText("摄像头 · 只观察头部" if self.last_decision.metrics.get("head_only") else (
            "摄像头 · 正在陪伴" if self.settings.tracking_method == "landmarks" else "实验定位 · 正在陪伴"))
        if packet.get("held"):
            self.source_badge.setText("真实摄像头 · 暂时沿用位置（橙色）")

    def _consume(self, features, reason, now, points, image=None, held=None):
        self.last_features = features
        self._update_quiet()
        decision = self.engine.update(features, now, reason, held=bool(held))
        if decision.state == "ready":
            if points:
                self.reference_line = points[0].y
            self._event("calibrated", "个人参考校准完成")
            if self.calibration_dialog is not None:
                self.engine.pause_for_contrast()
                self.calibration_dialog.offer_problem()
                decision = Decision("contrast_waiting", "坐直姿势已记录", "采集错误坐姿，或跳过")
        elif decision.state == "contrast_ready":
            self._event("contrast_calibrated", decision.detail)
            if self.calibration_dialog is not None:
                self.calibration_dialog.collecting = False
                self._finish_calibration()
        elif decision.state == "contrast_rejected":
            self._event("contrast_rejected", decision.detail)
            if self.calibration_dialog is not None:
                self.calibration_dialog.offer_problem(decision.detail)
                self.calibration_dialog.skip_button.setEnabled(True)
        if decision.alert:
            alert_id = self._event("alert", " / ".join(decision.reasons))
            self._show_alert_feedback(alert_id)
            self._present_inline_alert(alert_id)
            self._schedule_feedback(alert_id)
            self.notification_page = self.PAGE_POSTURE

            if self.settings.sound:
                QApplication.beep()

        caption = reason if features is None else (
            "演示：合成关键点，不代表真实检测效果" if self.source == "demo" else "已镜像 · 单人画面 · 原始视频不落盘"
        )
        if decision.metrics.get("head_only"):
            caption = "仅检测头部 · 肩背未判断" + (" · 演示数据" if self.source == "demo" else "")
            points = head_overlay(points)
        if held:
            names = "、".join(f"{name} {age:.1f}s" for name, age in held.items())
            caption = f"橙色：沿用 {names} · 最多 1 秒 · 计时暂停"
        self.video.set_frame(image, points, decision.state, caption, self.source == "demo", self.reference_line)
        if self.calibration_dialog is not None:
            self.calibration_dialog.observe(image, points, decision, features is not None and not held, self.source == "demo")
        self._render_decision(decision)
        if now - self.last_trace >= 1.0:
            self.sparkline.values.append(decision.severity if decision.calibrated and features is not None and not held else None)
            self.sparkline.values = self.sparkline.values[-90:]
            self.sparkline.update()
            self.last_trace = now

    def _render_decision(self, d):
        self.last_decision = d
        unavailable = not d.calibrated or d.state in ("unavailable", "holding")
        color = "#9aa39e" if unavailable else "#d34a45" if d.reasons and d.bad_seconds >= self.settings.hold_seconds else "#d8aa27" if d.reasons else "#3a9a65"
        self.posture_lamp.setStyleSheet(f"background: {color}; border-radius: 7px;")
        self.posture_lamp.setToolTip("暂无判断" if unavailable else "达到提醒时长" if color == "#d34a45" else "姿态偏离" if d.reasons else "当前可见部位未达偏离条件")
        self.state_title.setText(d.title)
        head_only = bool(d.metrics.get("head_only"))
        color = "#7b8790" if d.state == "unavailable" else "#ba7135" if d.state in ("alert", "deviating", "holding") else "#416ba0" if head_only else TEAL if d.calibrated else INK
        self.state_title.setStyleSheet(f"color: {color};")
        self.state_detail.setText(d.detail)
        if d.state in ("calibrating", "learning"):
            self.progress.setValue(round(d.calibration_progress * 100))
            self.progress_text.setText(f"{'对照' if d.state == 'learning' else '参考'}采集 {round(d.calibration_progress * 100)}% · 请保持稳定")
        elif d.calibrated:
            progress = min(100, round(d.bad_seconds / self.settings.hold_seconds * 100))
            self.progress.setValue(progress)
            recovery = d.metrics.get("recovery_seconds", 0)
            if d.state == "holding":
                self.progress_text.setText(f"沿用位置，计时暂停 · 偏离保留 {d.bad_seconds:.1f} 秒")
            elif not d.reasons and d.bad_seconds > 0 and d.state != "unavailable":
                self.progress_text.setText(f"偏离保留 {d.bad_seconds:.1f} 秒 · 恢复 {recovery:.1f} / {self.settings.recovery_seconds:g} 秒")
            elif d.state == "unavailable":
                self.progress_text.setText(f"判断暂停 · 偏离保留 {d.bad_seconds:.1f} 秒")
            else:
                self.progress_text.setText(f"偏离计时 {d.bad_seconds:.1f} / {self.settings.hold_seconds:.0f} 秒")
        elif self.engine.calibration_gate:
            self.progress.setValue(0)
            self.progress_text.setText("等待完成个人对照，或跳过后开始")
        else:
            self.progress.setValue(0)
            self.progress_text.setText("个人参考尚未建立")
        if head_only:
            titles = ("头部左右位置", "头部上下位置", "面部投影大小", "头部侧倾", "上下朝向（图像）", "左右朝向（图像）", "肩部指标", "肩背状态")
            names = ("face_horizontal", "face_vertical", "face_scale_change", "face_roll_change", "face_pitch_change", "face_yaw_change", "", "")
            values = [f"{d.metrics[n]:+.0%}" if n == "face_scale_change" else f"{d.metrics[n]:+.1f}°" if n == "face_roll_change" else f"{d.metrics[n]:+.2f}" for n in names[:6]] + ["未参与判断", "未检测"]
        elif "head_drop" in d.metrics:
            titles = ("头部相对高度", "头肩偏移", "肩线倾斜", "肩部投影宽度", "肩部上下位置", "头部前移估计", "头肩比例", "头部整体位置")
            names = ("head_drop", "head_shift", "shoulder_tilt", "approach_ratio", "shoulder_sink", "head_forward", "face_growth", "head_vertical")
            values = [f"{d.metrics['head_drop']:+.2f}", f"{d.metrics['head_shift']:.2f}",
                      f"{d.metrics['shoulder_tilt']:.1f}°", f"{d.metrics['approach_ratio']:.2f}×",
                      f"{d.metrics['shoulder_sink']:+.2f}" if "shoulder_sink" in d.metrics else "—",
                      f"{d.metrics['head_forward']:+.2f}" if "head_forward" in d.metrics else "—",
                      f"{d.metrics['face_growth']:+.0%}" if "face_growth" in d.metrics else "—",
                      f"{d.metrics['head_vertical']:+.2f}" if "head_vertical" in d.metrics else "—"]
        else:
            titles = ("头部相对高度", "头肩偏移", "肩线倾斜", "肩部投影宽度", "肩部上下位置", "头部前移估计", "头肩比例", "头部整体位置")
            names = ("head_drop", "head_shift", "shoulder_tilt", "approach_ratio", "shoulder_sink", "head_forward", "face_growth", "head_vertical")
            values = ["—"] * len(self.measure_labels)
        for widget, title in zip(self.measure_names, titles):
            widget.setText(title)
        for widget, text, name in zip(self.measure_labels, values, names):
            widget.setText(text)
            widget.setStyleSheet("color: #ba7135; font-weight: 600;" if d.metrics.get("condition_" + name) else "")
        count = d.metrics.get("condition_count")
        required = int(d.metrics.get("required_conditions", 3))
        self.threshold_text.setText(f"超阈值 {int(count)} / {int(d.metrics['available_conditions'])} 项（需 ≥{required} 项）" if count is not None else "超阈值：—（头肩 ≥3 / 仅头部 ≥2 项）")
        self.tracking_caption.setText("● 仅头部检测 · 肩背未判断" if head_only else (
            "● 头肩关键点定位" if self.settings.tracking_method == "landmarks" else "● 实验：上肩轮廓定位"))
        match = d.metrics.get("contrast_match")
        self.contrast_text.setText(f"与错误坐姿相似度：{match:.0%}" if match is not None else (
            "错误坐姿对照：暂不可用" if d.metrics.get("contrast_available") == 0 else
            "错误坐姿对照：已记录" if self.engine.contrast_template is not None else "错误坐姿对照：未采集"))
        self.stat_values[0].setText(duration(self.engine.valid_seconds))
        self.stat_values[1].setText(duration(self.engine.deviation_seconds))
        self.stat_values[2].setText(str(self.engine.alert_count))
        self._render_coach(d)

    def _tick(self):
        self._check_background_access()
        self._update_quiet()
        self._wellbeing_tick()
        if self.phone_panel.server:
            self.phone_panel.sync(self.water_reminder, self.move_reminder, self._quiet_active(),
                                  lambda key: self._acknowledge_health(key, source="phone"),
                                  {**self.desktop_summary, "daily_review": self.review_panel.snapshot()})
        if not self.active:
            return
        now = time.monotonic()
        if self.source == "demo":
            points, caption = demo_points(now - self.demo_start)
            features, reason = extract_features(points, 640, 480)
            self._consume(features, reason or caption, now, points)
            self.fps_label.setText("合成数据 / 10 FPS")
        elif now - self.last_packet > 1.5:
            self.last_features = None
            decision = self.engine.update(None, now, "等待新的摄像头画面；此段时间不累计")
            self._render_decision(decision)
            if self.calibration_dialog is not None:
                self.calibration_dialog.observe(None, [], decision, False, False)
            self.video.clear("等待新画面 · 暂停判断")
        if now - self.last_checkpoint >= 5:
            if self.session_id is not None:
                self.store.checkpoint(self.session_id, self.engine)
            self.last_checkpoint = now

    def _filter(self):
        return {0: "camera", 1: "demo", 2: None}[self.filter_combo.currentIndex()]

    def _refresh_records(self, *_):
        self._refresh_feedback_records()
        if self.session_id is not None:
            self.store.checkpoint(self.session_id, self.engine)
        rows = self.store.sessions(self._filter())
        self.session_table.setRowCount(0)
        for i, row in enumerate(rows):
            self.session_table.insertRow(i)
            values = [local_date(row["started_at"]), "真实摄像头" if row["source"] == "camera" else "演示 / 合成",
                      {"screen": "旧：屏幕", "reading": "旧：阅读"}.get(row["mode"], "统一坐姿"), duration(row["valid_seconds"]),
                      duration(row["deviation_seconds"]), str(row["alerts"]),
                      "异常中断" if row["ended_at"] == "interrupted" else "已结束" if row["ended_at"] else "进行中"]
            for j, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setData(Qt.UserRole, row["id"])
                self.session_table.setItem(i, j, item)
        if rows:
            self.session_table.selectRow(0)
        else:
            self.events_table.setRowCount(0)
            self.event_heading.setText("还没有此类记录；开启一次观察后会显示在这里")

    def _selected_session(self):
        items = self.session_table.selectedItems()
        if not items:
            return
        sid = items[0].data(Qt.UserRole)
        rows = self.store.events(sid)
        self.event_heading.setText(f"会话 #{sid} · 最近 100 条事件")
        self.events_table.setRowCount(0)
        names = {"start": "开始", "stop": "结束", "alert": "提醒", "calibrated": "校准完成",
                 "calibration_start": "开始校准", "calibration_open": "打开校准", "calibration_cancel": "取消校准",
                 "contrast_start": "开始采集对照", "contrast_calibrated": "个人对照完成",
                 "contrast_rejected": "对照区分度不足", "calibration_done": "开始检测",
                 "mode": "模式切换", "snooze": "暂缓提醒"}
        for i, row in enumerate(rows):
            self.events_table.insertRow(i)
            for j, value in enumerate((local_date(row["created_at"]), names.get(row["kind"], row["kind"]), row["detail"], duration(row["elapsed_seconds"]))):
                self.events_table.setItem(i, j, QTableWidgetItem(value))

    def _export(self):
        if self.session_id is not None:
            self.store.checkpoint(self.session_id, self.engine)
        path, _ = QFileDialog.getSaveFileName(self, "导出观察记录", str(data_root() / "观察记录.csv"), "CSV (*.csv)")
        if path:
            try:
                count = self.store.export(Path(path), self._filter())
                self._status(f"已导出 {count} 条会话记录：{path}。source 列保留 camera / demo 来源标识。")
            except OSError as exc:
                self._status(f"导出失败：{exc}")

    def _clear_history(self):
        if self.active or self.worker is not None:
            self._status("请先结束守护，再清空历史记录。")
            return
        answer = QMessageBox.question(self, "清空历史记录", "将删除会话、行为时间和 AI 回顾。今日确认次数、偏好设置保留。是否继续？", QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if answer == QMessageBox.Yes:
            self.store.clear_history()
            self.review_panel.clear()
            self._show_alert_feedback(None)
            self._refresh_records()
            self._status("历史记录已清空。")

    def closeEvent(self, event):
        if self.closed:
            event.accept()
            return
        if not self.force_exit and QApplication.platformName() != "offscreen" and self.tray.isVisible():
            choice = self._close_choice()
            if choice != "exit":
                if choice == "background":
                    self._background()
                event.ignore()
                return
        self.force_exit = True
        if self.feedback_dialog is not None:
            self.feedback_dialog.reject()
        self._persist_wellbeing()
        self.stop()
        if self.worker is not None:
            self.worker.requestInterruption()
            event.ignore()
            return
        self.timer.stop()
        self.review_panel.stop(wait=True)
        self.phone_panel.close()
        self.tray.hide()
        self.store.close()
        self.closed = True
        event.accept()
        self.shutdown_ready.emit()
