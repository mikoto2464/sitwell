"""Water and move reminder cards with countdowns, confirmation and intervals."""
from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QSignalBlocker
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QProgressBar, QPushButton, QSpinBox, QWidget

from sitwell_desktop.ui.format import duration
from sitwell_desktop.ui.health import HealthController
from sitwell_desktop.ui.motion import fade_in
from sitwell_desktop.ui.theme import card, label, section_layout
from sitwell_desktop.wellbeing import MINUTES_RANGE


@dataclass
class ReminderCard:
    enabled: QCheckBox
    minutes: QSpinBox
    countdown: QLabel
    progress: QProgressBar
    hint: QLabel
    later: QPushButton
    done: QPushButton
    action: str


class HealthPage(QWidget):
    def __init__(self, health: HealthController):
        super().__init__()
        self.health = health
        outer = section_layout(self, "健康提醒")
        row_of_cards = QHBoxLayout()
        row_of_cards.setSpacing(16)
        self.cards: dict[str, ReminderCard] = {}
        for kind, title, action in (("water", "喝水", "我喝过了"), ("move", "起身活动", "已活动")):
            reminder = health.model.reminder(kind)
            box, content = card("reminderCard")
            box.setProperty("kind", kind)
            content.setContentsMargins(24, 22, 24, 20)
            content.setSpacing(12)
            row = QHBoxLayout()
            row.addWidget(label(title, "menuHeading"))
            row.addStretch()
            enabled = QCheckBox("提醒")
            enabled.setChecked(reminder.enabled)
            row.addWidget(enabled)
            content.addLayout(row)
            countdown = label("", "reminderClock")
            content.addWidget(countdown)
            progress = QProgressBar()
            progress.setObjectName("reminderProgress")
            progress.setProperty("kind", kind)
            progress.setRange(0, 1000)
            progress.setTextVisible(False)
            progress.setFixedHeight(6)
            content.addWidget(progress)
            hint = label("", "muted")
            content.addWidget(hint)
            row = QHBoxLayout()
            done = QPushButton(action)
            done.setObjectName("primary")
            done.clicked.connect(lambda _=False, k=kind: self._acknowledge(k))
            row.addWidget(done)
            later = QPushButton("稍后 5 分钟")
            later.clicked.connect(lambda _=False, k=kind: health.snooze(k))
            row.addWidget(later)
            content.addLayout(row)
            row = QHBoxLayout()
            row.addWidget(label("间隔", "muted"))
            minutes = QSpinBox()
            minutes.setRange(*MINUTES_RANGE)
            minutes.setValue(reminder.minutes)
            minutes.setSuffix(" 分钟")
            row.addWidget(minutes)
            row.addStretch()
            content.addLayout(row)
            self.cards[kind] = ReminderCard(enabled, minutes, countdown, progress, hint, later, done, action)
            enabled.toggled.connect(lambda _=False, k=kind: self._configure(k))
            minutes.valueChanged.connect(lambda _=0, k=kind: self._configure(k))
            row_of_cards.addWidget(box, 1)
        box, content = card()
        row = QHBoxLayout()
        row.addWidget(label("今日确认", "cardTitle"))
        self.summary = label("", "dailySummary", True)
        row.addWidget(self.summary, 1)
        content.addLayout(row)
        outer.addLayout(row_of_cards)
        outer.addWidget(box)
        outer.addStretch(1)
        health.confirmed.connect(lambda *_: fade_in(self.summary, duration=200))

    def _configure(self, kind: str) -> None:
        widgets = self.cards[kind]
        self.health.configure(kind, widgets.minutes.value(), widgets.enabled.isChecked())

    def _acknowledge(self, kind: str) -> None:
        self.health.acknowledge(kind)

    def render(self, now: float) -> None:
        model = self.health.model
        for kind, reminder in model.reminders.items():
            widgets = self.cards[kind]
            # Settings can change remotely (cloud mirror); never echo that back as a local edit.
            if widgets.minutes.value() != reminder.minutes and not widgets.minutes.hasFocus():
                with QSignalBlocker(widgets.minutes):
                    widgets.minutes.setValue(reminder.minutes)
            if widgets.enabled.isChecked() != reminder.enabled:
                with QSignalBlocker(widgets.enabled):
                    widgets.enabled.setChecked(reminder.enabled)
            remaining = reminder.remaining(now)
            widgets.countdown.setText("到时间了" if reminder.due else "已暂停" if not reminder.enabled else duration(remaining))
            widgets.countdown.setStyleSheet("color: #9a5418;" if reminder.due else "")
            widgets.hint.setText("等待确认" if reminder.due else "距离下次提醒" if reminder.enabled else "可手动记录")
            elapsed = 1 - remaining / (reminder.minutes * 60) if reminder.enabled else 0
            widgets.progress.setValue(int(1000 * max(0, min(1, elapsed))))
            widgets.later.setEnabled(reminder.enabled and reminder.due)
            cooldown = reminder.confirmation_remaining(now)
            widgets.done.setEnabled(cooldown == 0)
            widgets.done.setText(f"{duration(cooldown)} 后可确认" if cooldown else widgets.action)
        self.summary.setText(f"喝水 {model.count('water')} 次     ·     起身 {model.count('move')} 次")
