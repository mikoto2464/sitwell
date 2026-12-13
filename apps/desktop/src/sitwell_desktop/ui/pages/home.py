"""Overview page: entry cards with live summaries and today's totals."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from sitwell_desktop.ui.format import duration
from sitwell_desktop.ui.pages import Page
from sitwell_desktop.ui.theme import card, label, section_layout
from sitwell_desktop.ui.widgets import PostureIllustration
from sitwell_desktop.wellbeing import HealthReminders

# (key, title, destination). The first two are the large featured cards.
CARDS: tuple[tuple[str, str, Page], ...] = (
    ("posture", "AI 坐姿陪伴", Page.POSTURE),
    ("health", "健康提醒", Page.HEALTH),
    ("review", "AI 今日回顾", Page.REVIEW),
    ("records", "观察记录", Page.RECORDS),
    ("account", "账号与同步", Page.ACCOUNT),
    ("settings", "通用设置", Page.SETTINGS),
)


class HomePage(QWidget):
    navigate = Signal(int)

    def __init__(self):
        super().__init__()
        outer = section_layout(self, "健康概览")
        grid = QGridLayout()
        grid.setSpacing(18)
        self.cards: dict[str, QPushButton] = {}
        self.summaries: dict[str, QLabel] = {}
        self.clocks: dict[str, QLabel] = {}
        for i, (key, title, destination) in enumerate(CARDS):
            button = self._card(key, title, featured=i < 2)
            button.clicked.connect(lambda _=False, index=destination: self.navigate.emit(int(index)))
            if i < 2:
                grid.addWidget(button, 0, i * 2, 1, 2)
            else:
                grid.addWidget(button, 1, i - 2)
        for column in range(4):
            grid.setColumnStretch(column, 1)
        outer.addLayout(grid)
        overview, overview_layout = card("todayOverview")
        metrics = QHBoxLayout()
        metrics.addWidget(label("今日记录", "cardTitle"), 1)
        self.metrics: dict[str, QLabel] = {}
        for key, caption in (("observed", "有效观察"), ("alerts", "坐姿提醒"), ("activity", "起身确认")):
            cell = QVBoxLayout()
            cell.setSpacing(3)
            value = label("—", "overviewValue")
            cell.addWidget(value)
            cell.addWidget(label(caption, "muted"))
            metrics.addLayout(cell, 1)
            self.metrics[key] = value
        overview_layout.addLayout(metrics)
        outer.addWidget(overview)
        outer.addStretch(1)
        self.summaries["account"].setText("未登录 · 数据仅保存在本机")

    def _card(self, key: str, title: str, featured: bool) -> QPushButton:
        button = QPushButton()
        button.setObjectName("menuCard")
        button.setProperty("featured", key == "posture")
        button.setAccessibleName(title)
        button.setCursor(Qt.PointingHandCursor)
        button.setMinimumHeight(220 if featured else 112)
        panel = QHBoxLayout(button)
        panel.setContentsMargins(24, 20, 24, 20)
        content = QVBoxLayout()
        content.setSpacing(10)
        panel.addLayout(content, 1)
        heading, arrow, summary = label(title, "menuHeading"), label("›", "menuArrow"), label("", "menuSummary", True)
        for widget in (heading, arrow, summary):
            widget.setAttribute(Qt.WA_TransparentForMouseEvents)
        header = QHBoxLayout()
        header.addWidget(heading)
        header.addStretch()
        header.addWidget(arrow)
        content.addLayout(header)
        if key == "health":
            clocks = QHBoxLayout()
            clocks.setSpacing(12)
            for kind, caption in (("water", "喝水"), ("move", "起身")):
                tile, col = card("homeClockTile")
                tile.setProperty("kind", kind)
                tile.setAttribute(Qt.WA_TransparentForMouseEvents)
                col.setContentsMargins(12, 8, 12, 8)
                col.setSpacing(1)
                col.addWidget(label(caption, "muted"))
                self.clocks[kind] = label("—", "homeClock")
                col.addWidget(self.clocks[kind])
                clocks.addWidget(tile, 1)
            content.addLayout(clocks)
        content.addWidget(summary)
        content.addStretch()
        if key == "posture":
            call = label("打开坐姿陪伴  →", "heroAction")
            call.setAttribute(Qt.WA_TransparentForMouseEvents)
            content.addWidget(call, alignment=Qt.AlignLeft)
            arrow.hide()
            panel.addWidget(PostureIllustration(), alignment=Qt.AlignVCenter)
        self.cards[key] = button
        self.summaries[key] = summary
        return button

    def set_summary(self, key: str, text: str) -> None:
        self.summaries[key].setText(text)

    def render(self, health: HealthReminders, now: float, summary: dict[str, int], sound: bool, quiet: bool) -> None:
        for kind, reminder in health.reminders.items():
            self.clocks[kind].setText("待确认" if reminder.due else duration(reminder.remaining(now))
                                      if reminder.enabled else "已关闭")
        water, move = health.count("water"), health.count("move")
        self.summaries["health"].setText(f"今日确认  喝水 {water} 次  ·  起身 {move} 次")
        self.metrics["observed"].setText(duration(summary["valid_seconds"]))
        self.metrics["alerts"].setText(f"{summary['alerts']} 次")
        self.metrics["activity"].setText(f"{move} 次")
        self.summaries["records"].setText(
            f"今日 {summary['sessions']} 次真实观察\n偏离累计 {duration(summary['deviation_seconds'])}")
        self.summaries["settings"].setText(("提醒声音已开启" if sound else "提醒声音已关闭") + "\n"
                                           + ("免打扰中" if quiet else "免打扰未开启"))
