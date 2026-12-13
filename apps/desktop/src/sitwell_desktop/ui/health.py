"""Qt side of the water/move reminders: ticking, persistence and confirmations.

State lives in the Qt-free ``wellbeing.HealthReminders``; this controller only
adds clocks, storage and change signals. ``ui.cloud.CloudController`` listens to
``confirmed`` / ``snoozed`` / ``configured`` and mirrors server state back.
"""
from __future__ import annotations

import time
from datetime import datetime
from typing import Any

from PySide6.QtCore import QObject, Signal

from sitwell_desktop.storage import Store
from sitwell_desktop.wellbeing import HealthReminders


class HealthController(QObject):
    changed = Signal()       # Clock second, due state, settings or counts changed.
    due = Signal(str)        # A reminder became due (fires once per due period).
    day_changed = Signal()   # Local date rolled over; counts were reset.
    confirmed = Signal(str, str)  # kind, source
    snoozed = Signal(str)         # kind
    configured = Signal(str, int, bool)  # kind, minutes, enabled

    def __init__(self, store: Store, prefs: dict[str, Any] | None, parent: QObject | None = None):
        super().__init__(parent)
        self.store = store
        self.model = HealthReminders(prefs, time.monotonic(), time.time(), datetime.now().date().isoformat())
        self._last_second: int | None = None

    @property
    def today(self) -> str:
        return self.model.today

    def persist(self) -> None:
        self.store.save_settings({"wellbeing": self.model.preferences()})

    def tick(self, now: float | None = None) -> None:
        now = time.monotonic() if now is None else now
        if self.model.roll_day(datetime.now().date().isoformat()):
            self.persist()
            self.day_changed.emit()
        newly_due = self.model.tick(now)
        for kind in newly_due:
            self.due.emit(kind)
        if newly_due or int(now) != self._last_second:
            self._last_second = int(now)
            self.changed.emit()

    def acknowledge(self, kind: str, source: str = "desktop") -> bool:
        """Confirm a drink/move; False while the 5-minute confirmation cooldown runs."""
        now = time.monotonic()
        self.tick(now)
        done = self.model.confirm(kind, now, time.time(),
                                  lambda was_due, prefs: self.store.confirm_health(kind, source, was_due, prefs))
        if done:
            self.confirmed.emit(kind, source)
            self.changed.emit()
        return done

    def snooze(self, kind: str) -> None:
        self.model.snooze(kind, time.monotonic())
        self.snoozed.emit(kind)
        self.changed.emit()

    def configure(self, kind: str, minutes: int, enabled: bool) -> None:
        if self.model.configure(kind, minutes, enabled, time.monotonic()):
            self.persist()
            reminder = self.model.reminder(kind)
            self.configured.emit(kind, reminder.minutes, reminder.enabled)
            self.changed.emit()
