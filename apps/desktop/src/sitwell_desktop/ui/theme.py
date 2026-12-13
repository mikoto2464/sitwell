"""Shared look: stylesheet, palette and small widget factories."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHeaderView, QLabel, QTableWidget, QVBoxLayout, QWidget

INK = "#243e32"
TEAL = "#37694f"
LIVE_POINT_COLOR = "#8de2c4"
HELD_POINT_COLOR = "#f1b46f"
WARN_TEXT = "#ba7135"
LAMP_IDLE, LAMP_OK, LAMP_DEVIATING, LAMP_ALERT = "#9aa39e", "#3a9a65", "#d8aa27", "#d34a45"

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


def label(text: str = "", name: str | None = None, wrap: bool = False) -> QLabel:
    result = QLabel(text)
    if name:
        result.setObjectName(name)
    result.setWordWrap(wrap)
    return result


def card_layout(frame: QFrame) -> QVBoxLayout:
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(20, 18, 20, 18)
    layout.setSpacing(12)
    return layout


def card(name: str = "card") -> tuple[QFrame, QVBoxLayout]:
    frame = QFrame()
    frame.setObjectName(name)
    return frame, card_layout(frame)


def reserve_text(widget: QLabel, lines: int = 1, line_height: int = 22) -> None:
    """Fix a label's height so live text, hidden rows and fallback fonts never move the page."""
    widget.setFixedHeight(lines * line_height)
    widget.setAlignment(Qt.AlignLeft | (Qt.AlignVCenter if lines == 1 else Qt.AlignTop))
    retain_size(widget)


def retain_size(widget: QWidget) -> None:
    policy = widget.sizePolicy()
    policy.setRetainSizeWhenHidden(True)
    widget.setSizePolicy(policy)


def repolish(widget: QWidget) -> None:
    """Re-apply the stylesheet after changing objectName or a dynamic property."""
    widget.style().unpolish(widget)
    widget.style().polish(widget)


def table(columns: list[str]) -> QTableWidget:
    result = QTableWidget(0, len(columns))
    result.setHorizontalHeaderLabels(columns)
    result.setAlternatingRowColors(True)
    result.setShowGrid(False)
    result.verticalHeader().setVisible(False)
    result.verticalHeader().setDefaultSectionSize(40)
    result.setSelectionBehavior(QTableWidget.SelectRows)
    result.setSelectionMode(QTableWidget.SingleSelection)
    result.setEditTriggers(QTableWidget.NoEditTriggers)
    result.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
    return result


def heading(title: str, subtitle: str = "") -> QVBoxLayout:
    layout = QVBoxLayout()
    layout.setSpacing(4)
    layout.addWidget(label(title, "pageTitle"))
    if subtitle:
        sub = label(subtitle, "muted", True)
        sub.setMinimumWidth(480)
        layout.addWidget(sub)
    return layout


def section_layout(page: QWidget, title: str) -> QVBoxLayout:
    """Standard page layout: canvas background, title heading, 18 px rhythm."""
    page.setObjectName("canvas")
    outer = QVBoxLayout(page)
    outer.setContentsMargins(0, 0, 2, 0)
    outer.setSpacing(18)
    outer.addLayout(heading(title))
    return outer
