"""Main window: top bar, page stack, status line, the 100 ms scheduler and shutdown.

Subsystems (posture session, health reminders, quiet policy, feedback, tray,
review) are separate objects; this class wires their signals together.
"""
from __future__ import annotations

import logging
import math
import time
from collections.abc import Callable
from dataclasses import asdict
from datetime import UTC, datetime, timedelta

from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from sitwell_desktop import __version__
from sitwell_desktop.paths import data_root
from sitwell_desktop.posture.engine import Decision
from sitwell_desktop.review.runner import DailyReview
from sitwell_desktop.settings import load_settings
from sitwell_desktop.storage import Store
from sitwell_desktop.ui.calibration import CalibrationController
from sitwell_desktop.ui.cloud import CloudController
from sitwell_desktop.ui.feedback import FeedbackController, FeedbackPanel
from sitwell_desktop.ui.format import tracking_hint
from sitwell_desktop.ui.health import HealthController
from sitwell_desktop.ui.motion import PageStack
from sitwell_desktop.ui.pages import Page
from sitwell_desktop.ui.pages.account import AccountPage
from sitwell_desktop.ui.pages.health import HealthPage
from sitwell_desktop.ui.pages.home import HomePage
from sitwell_desktop.ui.pages.posture import SOURCE_CAMERA, SOURCE_DEMO, PosturePage
from sitwell_desktop.ui.pages.records import RecordsPage
from sitwell_desktop.ui.pages.settings import SettingsPage
from sitwell_desktop.ui.quiet import QuietPolicy
from sitwell_desktop.ui.review_panel import ReviewPanel
from sitwell_desktop.ui.session import PostureSession
from sitwell_desktop.ui.theme import STYLE, label
from sitwell_desktop.ui.tray import Notification, TrayController, app_icon
from sitwell_desktop.wellbeing import REMINDER_NOTICES
from sitwell_protocol import DesktopStatusIn

log = logging.getLogger(__name__)
STATUS_SECONDS = 6


def _scrolling(widget: QWidget) -> QScrollArea:
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setWidget(widget)
    return scroll


class MainWindow(QMainWindow):
    shutdown_ready = Signal()
    TICK_MS = 100

    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"坐伴 SitWell {__version__} · AI 健康陪伴")
        self.resize(1380, 900)
        self.setMinimumSize(1120, 740)
        self.setStyleSheet(STYLE)
        icon = app_icon()
        self.setWindowIcon(icon)
        self.force_exit = False
        self.closed = False
        self._status_serial = 0
        self._last_access_check = -math.inf
        self._tick_errors: dict[str, str] = {}

        self.store = Store(data_root() / "sitwell.sqlite3")
        saved = self.store.load_settings()
        self.settings = load_settings(saved)
        self.store.save_settings(asdict(self.settings))
        self.quiet = QuietPolicy(lambda: self.session.engine, self)
        self.session = PostureSession(self.store, self.settings, self.quiet, self)
        self.health = HealthController(self.store, saved.get("wellbeing"), self)
        self.review = DailyReview(self.store, saved.get("daily_review"), lambda: self.health.today, self)
        self.feedback = FeedbackController(self.store, self.quiet, FeedbackPanel(), self)
        self.calibration = CalibrationController(self.session, self)
        self.cloud = CloudController(self.store, self.health, self._desktop_status, self._cloud_session_id,
                                     data_root(), self)
        self._build()
        self.tray = TrayController(icon, self)
        self._connect()

        self._tick_steps: tuple[tuple[str, Callable[[float], None]], ...] = (
            ("background", self._check_background_access),
            ("date", lambda _now: self._refresh_date()),
            ("quiet", lambda _now: self.quiet.update()),
            ("health", self.health.tick),
            ("posture", self.session.tick_input),
            ("checkpoint", self.session.tick_checkpoint),
            ("sync", self.cloud.tick),  # Non-blocking: network I/O runs on the sync worker thread.
        )
        self._render_health()
        self.review.changed.emit()
        self.home_page.set_summary("account", self.cloud.status.summary())
        self.posture_page.render_decision(self.session.last_decision)
        self._sync_guard_controls()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(self.TICK_MS)
        app = QApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(self.shutdown_now)

    # -- construction ------------------------------------------------------------------
    def _build(self) -> None:
        root = QWidget()
        root.setObjectName("canvas")
        main = QVBoxLayout(root)
        main.setContentsMargins(28, 25, 28, 18)
        main.setSpacing(17)
        top = QHBoxLayout()
        top.addWidget(label("坐伴", "brand"))
        top.addWidget(label(f"v{__version__}", "muted"))
        self.home_button = QPushButton("返回主菜单")
        self.home_button.clicked.connect(lambda: self.show_page(Page.HOME))
        self.home_button.hide()
        top.addWidget(self.home_button)
        top.addStretch()
        self.quiet_button = QPushButton("免打扰 30 分钟")
        self.quiet_button.clicked.connect(self.quiet.toggle_quiet)
        top.addWidget(self.quiet_button)
        self.date_label = label("", "muted")
        self._refresh_date()
        top.addWidget(self.date_label)
        top.addSpacing(15)
        main.addLayout(top)

        self.home_page = HomePage()
        self.posture_page = PosturePage(self.session, self.settings, self.feedback.panel)
        self.health_page = HealthPage(self.health)
        self.records_page = RecordsPage(self.session)
        self.settings_page = SettingsPage(self.settings.sound)
        self.account_page = AccountPage(self.cloud)
        self.review_panel = ReviewPanel(self.review)
        widgets = {Page.HOME: self.home_page, Page.POSTURE: self.posture_page, Page.HEALTH: self.health_page,
                   Page.RECORDS: self.records_page, Page.SETTINGS: self.settings_page,
                   Page.ACCOUNT: self.account_page, Page.REVIEW: self.review_panel}
        self.pages = PageStack()
        for page in sorted(widgets):  # PageStack index == Page value.
            widget = widgets[page]
            self.pages.addWidget(widget if page == Page.RECORDS else _scrolling(widget))
        main.addWidget(self.pages, 1)
        self.notice = label("", "notice", True)
        self.notice.hide()
        main.addWidget(self.notice)
        self.setCentralWidget(root)

    def _connect(self) -> None:
        session, posture, calibration = self.session, self.posture_page, self.calibration
        self.quiet.changed.connect(self._sync_guard_controls)
        self.quiet.changed.connect(self._render_home)
        session.started.connect(posture.on_started)
        session.stopped.connect(posture.on_stopped)
        for signal in (session.started, session.stopped, session.released):
            signal.connect(self._sync_guard_controls)
        session.released.connect(self._camera_released)
        session.status.connect(self.status)
        session.camera_failed.connect(lambda _message: posture.on_camera_failed())
        session.observed.connect(posture.show_observation)
        session.alert.connect(self._posture_alert)
        calibration.changed.connect(self._sync_guard_controls)
        calibration.decision.connect(posture.render_decision)
        calibration.completed.connect(lambda: self.status("坐姿陪伴已开始。可以参考首页建议，调整到更舒服的位置。"))
        posture.toggle_requested.connect(self.toggle_guard)
        posture.calibrate_requested.connect(lambda: calibration.open("重新校准"))
        posture.pause_requested.connect(self.quiet.pause_posture)
        posture.resume_requested.connect(self.quiet.resume_posture)
        posture.preferences_changed.connect(self._save_settings)
        posture.tracking_method_changed.connect(self._change_tracking_method)
        posture.overview_changed.connect(lambda text: self.home_page.set_summary("posture", text))
        self.settings_page.sound_changed.connect(self._save_settings)
        self.home_page.navigate.connect(self.show_page)
        self.health.changed.connect(self._render_health)
        self.health.due.connect(self._notify_health)
        self.health.day_changed.connect(self.review.day_changed)
        self.review.changed.connect(lambda: self.home_page.set_summary("review", self.review.home_status()))
        self.review.changed.connect(self._upload_review)
        self.cloud.signed_in.connect(self._upload_review)
        self.cloud.status_changed.connect(lambda status: self.home_page.set_summary("account", status.summary()))
        session.stopped.connect(self.cloud.nudge)
        self.feedback.saved.connect(self.cloud.nudge)
        self.review_panel.generate_requested.connect(self.generate_review)
        self.feedback.status.connect(self.status)
        self.feedback.saved.connect(lambda _event: self.records_page.refresh_feedback())
        self.feedback.latest_changed.connect(self._sync_guard_controls)
        self.records_page.status.connect(self.status)
        self.records_page.review_requested.connect(self.feedback.save)
        self.records_page.history_cleared.connect(self._history_cleared)
        tray = self.tray
        tray.restore_requested.connect(self.restore_window)
        tray.guard_requested.connect(self._tray_guard)
        tray.quiet_requested.connect(self.quiet.toggle_quiet)
        tray.feedback_requested.connect(self.open_latest_feedback)
        tray.exit_requested.connect(self.request_exit)
        tray.notification_clicked.connect(self._open_notification)

    # -- status, navigation, rendering ------------------------------------------------
    def status(self, text: str, sticky: bool = False) -> None:
        """Show a status line; non-sticky messages disappear after a few seconds."""
        self.notice.setText(text)
        self.notice.setVisible(bool(text))
        self._status_serial += 1
        serial = self._status_serial
        if text and not sticky:
            QTimer.singleShot(STATUS_SECONDS * 1000, self,
                              lambda: self.notice.hide() if serial == self._status_serial else None)

    def show_page(self, index: int) -> None:
        changed = self.pages.currentIndex() != index
        if changed:
            self.pages.finish_transition()
        self.pages.setCurrentIndex(index)
        self.home_button.setVisible(index != Page.HOME)
        if index == Page.HOME:
            self._render_home()
        elif index == Page.RECORDS:
            self.records_page.refresh()
        if changed:
            self.pages.enter(backwards=index == Page.HOME)

    def _refresh_date(self) -> None:
        text = datetime.now().strftime("%Y.%m.%d")
        if self.date_label.text() != text:
            self.date_label.setText(text)

    def _render_health(self) -> None:
        now = time.monotonic()
        self.health_page.render(now)
        self._render_home(now)

    def _render_home(self, now: float | None = None) -> None:
        now = time.monotonic() if now is None else now
        self.home_page.render(self.health.model, now, self.session.today_summary(), self.settings.sound,
                              self.quiet.quiet_active())

    def _sync_guard_controls(self) -> None:
        """Single place that derives every guard-related control state."""
        engine = self.session.engine
        calibrated = (self.calibration.dialog is None and engine.baseline is not None and not engine.calibration_gate)
        self.posture_page.sync_controls(calibrated, self.quiet.posture_paused())
        quiet = self.quiet.quiet_active()
        self.quiet_button.setText("恢复提醒（免打扰中）" if quiet else "免打扰 30 分钟")
        self.tray.sync(self.session.active, quiet, self.feedback.latest_alert_id is not None)

    # -- guard -------------------------------------------------------------------------
    def toggle_guard(self) -> None:
        if self.session.active:
            self.stop()
        else:
            self.start(demo=self.posture_page.source_combo.currentIndex() == SOURCE_DEMO)

    def start(self, demo: bool = False) -> bool:
        """Start guarding with demo data or the selected camera/video, then calibrate."""
        self.show_page(Page.POSTURE)
        if self.session.busy:
            return False
        combo = self.posture_page.source_combo
        if demo:
            combo.setCurrentIndex(SOURCE_DEMO)
        elif combo.currentIndex() == SOURCE_DEMO:
            combo.setCurrentIndex(SOURCE_CAMERA)
        if not self.session.start(self.posture_page.selected_source()):
            return False
        if self.session.active:
            self.calibration.open("每次开启守护，先完成个人校准")
        return self.session.active

    def stop(self) -> None:
        self.session.stop()

    def _camera_released(self) -> None:
        if self.force_exit and not self.closed:
            QTimer.singleShot(0, self.close)

    def _change_tracking_method(self, method: str) -> None:
        if self.session.busy:
            self.posture_page.revert_tracking_choice()
            return
        self.settings.tracking_method = method
        self.store.save_settings(asdict(self.settings))
        self.session.reset_reference()
        self.session.last_features = None
        self.posture_page.show_tracking_switched()
        self.status(tracking_hint(method))

    def _save_settings(self, *_) -> None:
        self.posture_page.read_preferences(self.settings)
        self.settings.sound = self.settings_page.sound_check.isChecked()
        self.store.save_settings(asdict(self.settings))
        self._render_home()

    # -- alerts and notifications ------------------------------------------------------
    def in_background(self) -> bool:
        return not self.isVisible() or self.isMinimized()

    def _posture_alert(self, alert_id: int | None, decision: Decision) -> None:
        self.feedback.on_alert(alert_id)
        if self.settings.sound:
            QApplication.beep()
        if self.in_background():
            # The inline panel is invisible in background mode; fall back to the tray.
            reasons = " / ".join(decision.reasons) or "坐姿偏离已达到提醒时长"
            self.tray.notify(Notification("坐伴 · 坐姿提醒", reasons, Page.POSTURE, alert_id))

    def _notify_health(self, kind: str) -> None:
        if self.quiet.quiet_active():
            return
        if self.settings.sound:
            QApplication.beep()
        title, text = REMINDER_NOTICES[kind]
        self.tray.notify(Notification(title, text, Page.HEALTH))

    def _open_notification(self, notification: Notification) -> None:
        self.restore_window()
        self.show_page(notification.page)

    def open_latest_feedback(self) -> None:
        self.restore_window()
        self.show_page(Page.RECORDS)
        self.records_page.select_alert(self.feedback.latest_alert_id)

    def generate_review(self) -> None:
        self.health.tick()
        self.review.generate(self.session.today_summary(), dict(self.health.model.counts))

    def _history_cleared(self) -> None:
        self.review.clear()
        self.feedback.set_latest(None)
        self.cloud.engine.history_cleared()

    # -- cloud ---------------------------------------------------------------------------
    def _upload_review(self) -> None:
        if not self.review.generating:
            self.cloud.engine.review_ready(self.review.snapshot())

    def _cloud_session_id(self) -> int | None:
        return self.session.session_id if self.session.active else None

    def _desktop_status(self) -> DesktopStatusIn:
        """Heartbeat body: guard state only (no images, landmarks or metrics)."""
        session, engine = self.session, self.session.engine
        calibrated = session.active and engine.baseline is not None and not engine.calibration_gate
        quiet_until = None
        if self.quiet.quiet_active():
            quiet_until = datetime.now(UTC) + timedelta(seconds=max(0., self.quiet.quiet_until - time.monotonic()))
        active = self.store.session_uuid(session.session_id) if session.active and session.source != "video" else None
        return DesktopStatusIn(guarding=session.active, calibrated=bool(calibrated),
                               posture_state=str(session.last_decision.state)[:32] if session.active else "idle",
                               active_session_id=active, quiet_until=quiet_until)

    # -- scheduler ---------------------------------------------------------------------
    def _tick(self) -> None:
        """Drive every periodic subsystem; one failing step never blocks the others."""
        now = time.monotonic()
        for name, step in self._tick_steps:
            try:
                step(now)
            except Exception as exc:
                signature = f"{type(exc).__name__}: {exc}"
                if self._tick_errors.get(name) != signature:  # Log each new failure once.
                    self._tick_errors[name] = signature
                    log.exception("Periodic task %r failed", name)
            else:
                self._tick_errors.pop(name, None)

    def _check_background_access(self, now: float) -> None:
        if now - self._last_access_check < 1:
            return
        self._last_access_check = now
        if not self.closed and not self.force_exit and not self.isVisible() and not self.tray.available():
            self.restore_window()
            self.status("后台入口不可用，已恢复窗口。", sticky=True)

    # -- window lifecycle --------------------------------------------------------------
    def restore_window(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def activate_existing_window(self) -> bool:
        """Called when a second launch asks this instance to show itself."""
        if self.closed or self.force_exit:
            return False
        self.restore_window()
        modal = QApplication.activeModalWidget()
        if modal is not None:
            modal.raise_()
            modal.activateWindow()
        return True

    def _tray_guard(self) -> None:
        if self.session.active:
            self.stop()
        else:
            self.restore_window()
            self.toggle_guard()

    def background(self) -> bool:
        if not self.tray.available():
            self.status("系统托盘不可用，请最小化窗口继续运行。", sticky=True)
            return False
        if self.calibration.dialog is not None:
            self.status("请先完成或取消校准，再转入后台。")
            return False
        self.health.persist()
        self.hide()
        return True

    def _close_choice(self) -> str:
        dialog = QMessageBox(self)
        dialog.setWindowTitle("关闭坐伴窗口")
        dialog.setText("你希望坐伴继续在后台运行吗？")
        dialog.setInformativeText("后台运行会继续坐姿守护和健康提醒。退出会释放摄像头并停止提醒。")
        background = dialog.addButton("后台运行", QMessageBox.AcceptRole)
        exit_button = dialog.addButton("退出坐伴", QMessageBox.DestructiveRole)
        dialog.addButton("取消", QMessageBox.RejectRole)
        dialog.setDefaultButton(background)
        dialog.exec()
        clicked = dialog.clickedButton()
        return "background" if clicked == background else "exit" if clicked == exit_button else "cancel"

    def request_exit(self) -> None:
        self.force_exit = True
        self.close()

    def closeEvent(self, event) -> None:
        if self.closed:
            event.accept()
            return
        if not self.force_exit and QApplication.platformName() != "offscreen" and self.tray.icon.isVisible():
            choice = self._close_choice()
            if choice != "exit":
                if choice == "background":
                    self.background()
                event.ignore()
                return
        self.force_exit = True
        if self._shutdown(wait_for_camera=True):
            event.accept()
        else:
            event.ignore()

    def shutdown_now(self) -> None:
        """Best-effort synchronous shutdown when Qt quits without closing the window."""
        if not self.closed:
            self.force_exit = True
            self._shutdown(wait_for_camera=False)

    def _shutdown(self, wait_for_camera: bool) -> bool:
        """Stop everything in a safe order. Returns False while the camera is still releasing."""
        def attempt(name: str, action: Callable[[], object]) -> None:
            try:
                action()
            except Exception:
                log.exception("Shutdown step %r failed", name)

        attempt("save reminders", self.health.persist)
        attempt("stop guard", self.session.stop)  # Releases the camera before persisting.
        if self.session.worker is not None:
            self.session.worker.requestInterruption()
            if wait_for_camera:
                return False  # Resumed from _camera_released().
        self.timer.stop()
        attempt("cloud", self.cloud.stop)
        attempt("feedback", self.feedback.stop)
        attempt("calibration", self.calibration.close)
        attempt("review", lambda: self.review.stop(wait=True))
        attempt("tray", self.tray.hide)
        attempt("store", self.store.close)
        self.closed = True
        self.shutdown_ready.emit()
        return True
