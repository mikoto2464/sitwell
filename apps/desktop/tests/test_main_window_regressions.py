"""Regressions for review findings: tick isolation, stop ordering, pause scope, tray targets, status."""
import os
import sqlite3
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QSystemTrayIcon

from sitwell_desktop.posture.engine import Decision, Features
from sitwell_desktop.ui import main_window as main_window_module
from sitwell_desktop.ui.main_window import MainWindow
from sitwell_desktop.ui.pages import Page
from sitwell_desktop.ui.tray import Notification
from sitwell_desktop.vision.demo import demo_points


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app, tmp_path, monkeypatch):
    monkeypatch.setenv("SITWELL_DATA_DIR", str(tmp_path))
    w = MainWindow()
    w.timer.stop()
    yield w
    w.session.worker = None
    w.request_exit()


@pytest.fixture
def tray(window, monkeypatch):
    shown = []
    monkeypatch.setattr(window.tray.icon, "isVisible", lambda: True)
    monkeypatch.setattr(QSystemTrayIcon, "isSystemTrayAvailable", lambda: True)
    monkeypatch.setattr(window.tray.icon, "showMessage", lambda *args: shown.append(args))
    return shown


class FakeWorker:
    def __init__(self):
        self.interrupted = 0

    def requestInterruption(self):
        self.interrupted += 1

    def deleteLater(self):
        pass


def test_failing_tick_step_does_not_block_posture_or_checkpoint_and_logs_once(window, monkeypatch, caplog):
    assert window.start(demo=True)
    window.calibration.close()
    window.session.last_checkpoint = -100
    calls = []
    monkeypatch.setattr(window.session, "consume", lambda *args, **kwargs: calls.append("posture"))
    monkeypatch.setattr(window.session, "checkpoint", lambda: calls.append("checkpoint"))

    def broken(*_):
        raise sqlite3.OperationalError("database is locked")
    window._tick_steps = (("health", broken),) + tuple(s for s in window._tick_steps if s[0] != "health")
    with caplog.at_level("ERROR"):
        window._tick()
        window._tick()
    assert calls.count("posture") == 2 and calls.count("checkpoint") == 1
    assert sum("'health'" in r.getMessage() for r in caplog.records) == 1


def test_stop_releases_camera_even_when_database_fails(window, monkeypatch):
    assert window.start(demo=True)
    window.calibration.close()
    worker = FakeWorker()
    window.session.worker = worker

    def fail(*_args, **_kwargs):
        raise sqlite3.OperationalError("disk I/O error")
    monkeypatch.setattr(window.store, "event", fail)
    monkeypatch.setattr(window.store, "checkpoint", fail)
    window.stop()
    assert worker.interrupted == 1
    assert not window.session.active and window.session.session_id is None
    assert "保存失败" in window.notice.text()
    window.session._worker_finished()  # Camera released; exit is no longer blocked.
    window.request_exit()
    assert window.closed


def test_indefinite_pause_is_cleared_when_guard_stops_and_restarts(window):
    assert window.start(demo=True)
    window.calibration.close()
    window.quiet.pause_posture()
    assert window.quiet.posture_paused()
    window.stop()
    assert not window.quiet.posture_paused()
    assert window.posture_page.snooze_button.text() == "暂停提醒"
    window.quiet.pause_posture()  # A pause left over without a session...
    assert window.start(demo=True)
    assert not window.quiet.posture_paused()  # ...never silences the next one.
    assert window.session.engine.snoozed_until == float("-inf")


def test_global_quiet_survives_guard_restart(window):
    window.quiet.toggle_quiet()
    assert window.start(demo=True)
    window.stop()
    assert window.quiet.quiet_active()


def test_each_tray_notification_keeps_its_own_target_page(window, tray):
    window.show()
    window._notify_health("water")
    assert tray and window.tray.last_notification.page == Page.HEALTH
    # An in-page posture alert (window visible) must not retarget the health balloon.
    window._posture_alert(None, Decision("alert", "", "", reasons=["头部降低"]))
    assert len(tray) == 1
    window.show_page(Page.SETTINGS)
    window.tray.icon.messageClicked.emit()
    assert window.pages.currentIndex() == Page.HEALTH


def test_hidden_window_falls_back_to_tray_notification_for_posture_alert(window, tray):
    window.session.active = True
    window.session.source = "demo"
    window.session.session_id = window.store.start("demo", "unified")
    window.session.engine.baseline = Features(.65, 0, 0, .3)
    window.show()
    assert window.background()
    points, _ = demo_points(0)
    for i in range(81):
        window.session.consume(Features(.1, .5, 15, .3), "", 100 + i * .1, points)
    assert window.session.engine.alert_count == 1
    assert len(tray) == 1 and tray[0][0] == "坐伴 · 坐姿提醒"
    notification = window.tray.last_notification
    assert notification.page == Page.POSTURE and notification.alert_id == window.feedback.latest_alert_id
    window.tray.icon.messageClicked.emit()
    assert window.isVisible() and window.pages.currentIndex() == Page.POSTURE
    window.session.active = False


def test_tray_feedback_action_selects_latest_alert_row(window):
    sid = window.store.start("demo", "unified")
    first = window.store.event(sid, "alert", "older", 1)
    latest = window.store.event(sid, "alert", "latest", 2)
    window.feedback.set_latest(latest)
    assert window.tray.feedback_action.isEnabled()
    window.tray.feedback_action.trigger()
    page = window.records_page
    assert window.pages.currentIndex() == Page.RECORDS
    assert page.source_filter() is None  # Demo alert: filter widened to show it.
    selected = page.review_table.selectedItems()
    assert selected and selected[0].data(Qt.UserRole) == latest != first


def test_date_label_follows_midnight(window):
    window.date_label.setText("2000.01.01")
    window._tick()
    assert window.date_label.text() == time.strftime("%Y.%m.%d")


def test_status_stickiness_is_explicit_not_keyword_based(window, monkeypatch):
    monkeypatch.setattr(main_window_module, "STATUS_SECONDS", .05)
    window.status("无法连接，但这是普通提示")
    QTest.qWait(120)
    assert window.notice.isHidden()
    window.status("保持显示", sticky=True)
    QTest.qWait(120)
    assert not window.notice.isHidden()


def test_notification_click_without_target_restores_window(window, tray):
    window.tray.notify(Notification("t", "x", Page.REVIEW))
    window.tray.icon.messageClicked.emit()
    assert window.pages.currentIndex() == Page.REVIEW


def test_video_source_selection_round_trips_and_locks_while_guarding(window, monkeypatch):
    from sitwell_desktop.vision.sources import SourceSpec
    page = window.posture_page
    page.select_source(SourceSpec.parse("/tmp/clip.mp4"))
    assert page.selected_source() == SourceSpec(kind="video", path="/tmp/clip.mp4")
    assert "clip.mp4" in page.source_combo.currentText() and not page.camera_spin.isEnabled()
    page.select_source(SourceSpec.parse("camera:2"))
    assert page.selected_source() == SourceSpec(kind="camera", camera_index=2)
    page.select_source(None)
    assert page.selected_source() is None
    assert window.start(demo=True)
    assert not page.video_button.isEnabled() and not page.source_combo.isEnabled()
