"""Do-not-disturb (global, 30 min) and posture-reminder pause policy.

Both only suppress alerts by raising ``engine.snoozed_until``; observation and
timers keep running. The posture pause belongs to one guard session and is
cleared when the guard starts or stops.
"""
from __future__ import annotations

import math
import time
from collections.abc import Callable

from PySide6.QtCore import QObject, Signal

from sitwell_desktop.posture.engine import PostureEngine


class QuietPolicy(QObject):
    changed = Signal()
    QUIET_SECONDS = 1800

    def __init__(self, engine: Callable[[], PostureEngine], parent: QObject | None = None):
        super().__init__(parent)
        self._engine = engine
        self.quiet_until = 0.
        self.posture_pause_until = 0.
        self._bound_engine: PostureEngine | None = None
        self._original_snooze = -math.inf
        self._state: tuple[bool, bool] | None = None

    def quiet_active(self, now: float | None = None) -> bool:
        return (time.monotonic() if now is None else now) < self.quiet_until

    def posture_paused(self, now: float | None = None) -> bool:
        return (time.monotonic() if now is None else now) < self.posture_pause_until

    def toggle_quiet(self) -> None:
        if self.quiet_active():
            self.quiet_until = 0.
        else:
            self.quiet_until = time.monotonic() + self.QUIET_SECONDS
        self.update(force=True)

    def end_quiet(self) -> None:
        self.quiet_until = 0.
        self.update(force=True)

    def pause_posture(self, minutes: float | None = None) -> None:
        """Pause posture alerts; ``None`` means until resumed or the guard ends."""
        self.posture_pause_until = math.inf if minutes is None else time.monotonic() + minutes * 60
        self.update(force=True)

    def resume_posture(self) -> None:
        self.posture_pause_until = 0.
        self.update(force=True)

    def update(self, force: bool = False) -> None:
        """Expire deadlines and apply the combined snooze to the current engine."""
        now = time.monotonic()
        if self.quiet_until and now >= self.quiet_until:
            self.quiet_until = 0.
        if self.posture_pause_until and now >= self.posture_pause_until:
            self.posture_pause_until = 0.
        engine = self._engine()
        quiet, paused = self.quiet_active(now), self.posture_paused(now)
        if quiet or paused:
            if self._bound_engine is not engine:
                self._bound_engine = engine
                self._original_snooze = engine.snoozed_until
            engine.snoozed_until = max(self._original_snooze,
                                       self.quiet_until if quiet else -math.inf,
                                       self.posture_pause_until if paused else -math.inf)
        elif self._bound_engine is engine:
            engine.snoozed_until = self._original_snooze
            self._bound_engine = None
        if force or self._state != (quiet, paused):
            self._state = (quiet, paused)
            self.changed.emit()
