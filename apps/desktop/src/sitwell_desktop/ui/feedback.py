"""Inline posture-alert panel and the local "was this useful?" feedback prompt.

The question appears at most once every three minutes (persisted across
restarts); a dismissed prompt is never re-shown later.
"""
from __future__ import annotations

import time

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QPushButton

from sitwell_desktop.storage import Store
from sitwell_desktop.ui.format import local_date
from sitwell_desktop.ui.motion import fade_in
from sitwell_desktop.ui.quiet import QuietPolicy
from sitwell_desktop.ui.theme import card_layout, label, reserve_text, retain_size

THANKS = "谢谢反馈，这会帮助我们改进提醒。"


class FeedbackPanel(QFrame):
    """Fixed-height card shown below the posture settings; never moves the page."""

    answered = Signal(str)
    dismissed = Signal()

    def __init__(self):
        super().__init__()
        self.setObjectName("card")
        col = card_layout(self)
        self.setFixedHeight(260)
        retain_size(self)
        self.heading = label("坐姿提醒", "cardTitle", True)
        self.status = label("", "muted", True)
        self.question = label("这次提醒有用吗？", wrap=True)
        reserve_text(self.heading, line_height=24)
        reserve_text(self.status, lines=3, line_height=20)
        reserve_text(self.question)
        col.addWidget(self.heading)
        col.addWidget(self.status)
        col.addWidget(self.question)
        self.buttons: list[QPushButton] = []
        row = QHBoxLayout()
        for text, verdict in (("有用", "useful"), ("误报", "false_alarm")):
            button = QPushButton(text)
            retain_size(button)
            button.clicked.connect(lambda _=False, value=verdict: self.answered.emit(value))
            row.addWidget(button)
            self.buttons.append(button)
        close = QPushButton("收起")
        close.clicked.connect(self.dismissed.emit)
        row.addWidget(close)
        row.addStretch()
        col.addLayout(row)
        self.hide()

    def present(self, heading: str, detail: str, ask: bool) -> None:
        self.heading.setText(heading)
        self.status.setText(detail)
        self.question.setText("这次提醒有用吗？")
        self.question.setVisible(ask)
        for button in self.buttons:
            button.setVisible(ask)
        entering = self.isHidden()
        self.show()
        if entering:
            fade_in(self, duration=220, start_opacity=.48)

    def thank(self) -> None:
        self.question.setText(THANKS)
        for button in self.buttons:
            button.hide()


class FeedbackController(QObject):
    status = Signal(str, bool)
    saved = Signal(int)
    latest_changed = Signal()
    PROMPT_INTERVAL_SECONDS = 180.
    PROMPT_DELAY_MS = 1500
    THANKS_MS = 4000

    def __init__(self, store: Store, quiet: QuietPolicy, panel: FeedbackPanel, parent: QObject | None = None):
        super().__init__(parent)
        self.store = store
        self.quiet = quiet
        self.panel = panel
        self.latest_alert_id: int | None = None
        self.asking_event: int | None = None  # Alert the visible question is bound to.
        self._panel_serial = 0
        self._schedule_serial = 0
        self._pending = False
        self.stopped = False
        last = store.load_settings().get("feedback_prompt_last_epoch", 0)
        try:
            remaining = max(0., min(self.PROMPT_INTERVAL_SECONDS, self.PROMPT_INTERVAL_SECONDS - (time.time() - float(last)))) if last else 0.
        except (TypeError, ValueError):
            remaining = 0.
        self.next_prompt_at = time.monotonic() + remaining
        panel.answered.connect(self.answer)
        panel.dismissed.connect(self.dismiss)
        previous = store.alert_reviews("camera")
        if previous:
            self.latest_alert_id = previous[0]["id"]

    def on_alert(self, event_id: int | None) -> None:
        """A new posture alert was recorded: show it inline and maybe ask for feedback."""
        self.set_latest(event_id)
        self.present_inline(event_id)
        self.schedule(event_id)

    def set_latest(self, event_id: int | None) -> None:
        self.latest_alert_id = event_id
        if event_id is None:
            self.dismiss()
        self.latest_changed.emit()

    def present_inline(self, event_id: int | None, ask: bool = False) -> bool:
        row = next((r for r in self.store.alert_reviews() if r["id"] == event_id), None)
        if row is None or (self.asking_event is not None and not ask):
            return False
        self._panel_serial += 1
        self.asking_event = event_id if ask else None
        source = {"demo": "演示", "video": "视频"}.get(row["source"], "坐姿")
        self.panel.present(f"{source}提醒 · {local_date(row['created_at'])}", row["detail"], ask)
        return True

    def schedule(self, event_id: int | None) -> None:
        if event_id is None or self._pending or time.monotonic() < self.next_prompt_at:
            return
        self._pending = True
        self._schedule_serial += 1
        serial = self._schedule_serial

        def present():
            if serial != self._schedule_serial:
                return
            self._pending = False
            if not self.stopped:
                self.prompt(event_id)
        QTimer.singleShot(self.PROMPT_DELAY_MS, self, present)

    def prompt(self, event_id: int) -> bool:
        if time.monotonic() < self.next_prompt_at or self.quiet.quiet_active():
            return False
        if not self.present_inline(event_id, ask=True):
            return False
        self.next_prompt_at = time.monotonic() + self.PROMPT_INTERVAL_SECONDS
        self.store.save_settings({"feedback_prompt_last_epoch": time.time()})
        return True

    def dismiss(self) -> None:
        self._schedule_serial += 1
        self._pending = False
        self._panel_serial += 1
        self.asking_event = None
        self.panel.hide()

    def answer(self, verdict: str) -> None:
        if self.asking_event is None:
            return
        self.save(self.asking_event, verdict, notify=False)
        self.asking_event = None
        self.panel.thank()
        serial = self._panel_serial
        QTimer.singleShot(self.THANKS_MS, self, lambda: self.dismiss() if serial == self._panel_serial else None)

    def save(self, event_id: int | None, verdict: str, notify: bool = True) -> None:
        if event_id is None:
            return
        try:
            self.store.review_alert(event_id, verdict)
        except ValueError:
            self.status.emit("这条提醒已不存在。", False)
            return
        self.saved.emit(event_id)
        if notify:
            self.status.emit(THANKS, False)

    def stop(self) -> None:
        self.stopped = True
        self.dismiss()
