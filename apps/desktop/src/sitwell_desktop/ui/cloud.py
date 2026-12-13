"""Qt glue for ``cloud.sync.SyncEngine``: signals in, status/reminder changes out.

The engine is ticked by the main window scheduler (step ``"sync"``); every callback
below therefore runs on the GUI thread.
"""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from sitwell_desktop.cloud.sync import SyncEngine, SyncStatus
from sitwell_desktop.storage import Store
from sitwell_desktop.ui.health import HealthController
from sitwell_protocol import DesktopStatusIn


class CloudController(QObject):
    status_changed = Signal(object)  # SyncStatus
    signed_in = Signal()             # Transition signed_out -> signed in.

    def __init__(self, store: Store, health: HealthController, desktop_status: Callable[[], DesktopStatusIn],
                 active_session: Callable[[], int | None], root: Path, parent: QObject | None = None):
        super().__init__(parent)
        self.health = health
        self.engine = SyncEngine(store, root, health=health.model, desktop_status=desktop_status,
                                 active_session=active_session, on_status=self._status, on_health=self._health)
        self._was_signed_in = self.engine.status.signed_in
        health.confirmed.connect(lambda kind, _source: self.engine.local_confirmed(kind))
        health.snoozed.connect(self.engine.local_snoozed)
        health.configured.connect(self.engine.local_configured)

    @property
    def status(self) -> SyncStatus:
        return self.engine.status

    def tick(self, now: float) -> None:
        self.engine.tick(now)

    def nudge(self, *_args) -> None:
        self.engine.nudge()

    def stop(self) -> None:
        self.engine.stop()

    def _status(self, status: SyncStatus) -> None:
        self.status_changed.emit(status)
        if status.signed_in and not self._was_signed_in:
            self.signed_in.emit()
        self._was_signed_in = status.signed_in

    def _health(self) -> None:
        self.health.persist()
        self.health.changed.emit()
