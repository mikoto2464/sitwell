import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import pytest
from PySide6.QtWidgets import QApplication, QSystemTrayIcon

from sitwell_desktop.posture.engine import Features
from sitwell_desktop.storage import Store
from sitwell_desktop.ui.main_window import MainWindow
from sitwell_desktop.vision.demo import demo_points


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def companion(app, tmp_path, monkeypatch):
    monkeypatch.setenv("SITWELL_DATA_DIR", str(tmp_path))
    now = [100.]
    monkeypatch.setattr("sitwell_desktop.ui.main_window.time.monotonic", lambda: now[0])
    window = MainWindow()
    window.timer.stop()
    notices = []
    monkeypatch.setattr(window.tray.icon, "isVisible", lambda: True)
    monkeypatch.setattr(QSystemTrayIcon, "isSystemTrayAvailable", lambda: True)
    monkeypatch.setattr(window.tray.icon, "showMessage", lambda *args: notices.append(args))
    yield window, now, notices
    window.force_exit = True
    window.close()


def test_feedback_is_upserted_filtered_and_cleared_with_history(tmp_path):
    path = tmp_path/"old.sqlite3"
    store = Store(path)
    real = store.start("camera", "screen")
    event = store.event(real, "alert", "head lowered", 10)
    demo = store.start("demo", "screen")
    demo_event = store.event(demo, "alert", "synthetic", 5)
    store.review_alert(event, "useful")
    store.review_alert(event, "false_alarm")
    store.review_alert(demo_event, "useful")
    assert len(store.alert_reviews("camera")) == 1
    assert store.alert_reviews("camera")[0]["verdict"] == "false_alarm"
    store.close()
    store = Store(path)
    assert len(store.alert_reviews()) == 2
    with pytest.raises(ValueError):
        store.review_alert(event, "typo")
    with pytest.raises(ValueError):
        store.review_alert(99999, "useful")
    store.clear_history()
    assert not store.alert_reviews()
    assert store.db.execute("SELECT COUNT(*) FROM alert_feedback").fetchone()[0] == 0
    store.close()


def test_background_keeps_health_reminders_and_restore_does_not_start_camera(companion):
    window, now, _ = companion
    window.show()
    assert window.background()
    assert not window.isVisible()
    now[0] = 1900
    window._tick()
    assert window.health.model.reminders["water"].due
    window.restore_window()
    assert window.isVisible() and not window.session.active and window.session.worker is None


def test_background_refuses_unfinished_calibration(companion):
    window, _, _ = companion
    window.start(demo=True)
    assert not window.background()
    assert window.calibration.dialog is not None
    window.calibration.dialog.reject()


def test_quiet_suppresses_notifications_without_replaying_health_backlog(companion):
    window, now, notices = companion
    window.quiet.toggle_quiet()
    window.health.model.reminders["water"].deadline = 110
    now[0] = 110
    window._tick()
    assert window.health.model.reminders["water"].due and not notices
    assert window.tray.quiet_action.isChecked()
    window.quiet.toggle_quiet()
    window._tick()
    assert not notices and not window.tray.quiet_action.isChecked()
    window._notify_health("water")
    assert len(notices) == 1


def test_quiet_expiry_restores_prior_snooze_without_resetting_health(companion):
    window, now, _ = companion
    window.session.engine.snoozed_until = 500
    window.quiet.toggle_quiet()
    assert window.session.engine.snoozed_until == 1900
    now[0] = 1900
    window.quiet.update()
    assert not window.quiet.quiet_active() and window.session.engine.snoozed_until == 500
    assert window.health.model.reminders["water"].deadline == 1900


def test_quiet_prevents_posture_alert_and_resume_allows_one(companion):
    window, now, notices = companion
    window.show()  # Visible window: the inline panel is enough, no tray balloon.
    window.session.active = True
    window.session.source = "demo"
    window.session.session_id = window.store.start("demo", "screen")
    window.session.engine.baseline = Features(.65, 0, 0, .3)
    window.quiet.toggle_quiet()
    points, _ = demo_points(0)
    bad = Features(.1, .5, 15, .3)
    for i in range(81):
        now[0] = 100+i*.1
        window.session.consume(bad, "", now[0], points)
    assert window.session.engine.alert_count == 0 and not window.store.alert_reviews()
    window.quiet.toggle_quiet()
    now[0] += .1
    window.session.consume(bad, "", now[0], points)
    assert window.session.engine.alert_count == 1 and len(window.store.alert_reviews()) == 1
    event = window.feedback.latest_alert_id
    window.feedback.save(event, "false_alarm")
    assert window.store.alert_reviews()[0]["verdict"] == "false_alarm"
    assert len(notices) == 0


def test_close_background_cancel_exit_paths_and_tray_pause(companion, monkeypatch):
    window, _, _ = companion
    monkeypatch.setattr(QApplication, "platformName", lambda: "windows")
    monkeypatch.setattr(window, "_close_choice", lambda: "background")
    window.show()
    window.timer.start(100)
    window.close()
    assert not window.closed and window.timer.isActive() and not window.isVisible()
    window.restore_window()
    monkeypatch.setattr(window, "_close_choice", lambda: "cancel")
    window.close()
    assert not window.closed and window.isVisible()
    window.session.active = True
    window.tray.guard_action.trigger()
    assert not window.session.active and window.timer.isActive()
    window.request_exit()
    assert window.closed and not window.timer.isActive()
