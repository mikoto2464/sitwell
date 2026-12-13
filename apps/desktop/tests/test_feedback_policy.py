import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import pytest
from PySide6.QtWidgets import QApplication

from sitwell_desktop.posture.engine import Decision, Features, PostureEngine, Settings
from sitwell_desktop.ui.main_window import MainWindow


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app, tmp_path, monkeypatch):
    monkeypatch.setenv("SITWELL_DATA_DIR", str(tmp_path))
    now = [100.]
    monkeypatch.setattr("sitwell_desktop.ui.main_window.time.monotonic", lambda: now[0])
    w = MainWindow()
    w.timer.stop()
    yield w, now
    w.request_exit()


def alert(w):
    sid = w.store.start("demo", "unified")
    return w.store.event(sid, "alert", "synthetic", 1)


def test_sensitivity_continuous_monotonic_and_mode_independent():
    factors = [Settings(sensitivity_percent=n).sensitivity_factor() for n in range(1,101)]
    assert all(a>b for a,b in zip(factors, factors[1:]))
    ref, feature = Features(.65,0,0,.3), Features(.55,.1,3,.3)
    engine = PostureEngine(Settings(sensitivity_percent=100))
    engine.baseline = ref
    sensitive = engine.classify(feature)[1]["condition_count"]
    engine.settings.sensitivity_percent = 1
    assert engine.classify(feature)[1]["condition_count"] < sensitive


def test_ui_has_only_four_levels_and_old_number_migrates_to_nearest(window):
    w, _ = window
    assert w.posture_page.sensitivity_combo.count() == 4
    assert not hasattr(w, "sensitivity_spin")
    w.store.save_settings({"sensitivity_percent": 45, "mode": "reading"})
    other = MainWindow()
    other.timer.stop()
    try:
        assert other.settings.mode == "unified"
        assert other.posture_page.sensitivity_combo.currentText() == "灵敏"
        assert other.settings.sensitivity_percent == 53
    finally:
        other.request_exit()


def test_feedback_only_after_alert_and_180_second_limit_even_if_dismissed(window):
    w, now = window
    assert w.feedback.panel.isHidden()
    first, second = alert(w), alert(w)
    assert w.feedback.prompt(first)
    assert not w.feedback.prompt(second)
    w.feedback.dismiss()
    now[0] = 279.99
    assert not w.feedback.prompt(second)
    now[0] = 280
    assert w.feedback.prompt(second)


def test_feedback_answer_is_bound_to_original_alert_and_shows_thanks(window):
    w, _ = window
    first, second = alert(w), alert(w)
    w.feedback.set_latest(second)
    assert w.feedback.prompt(first)
    w.feedback.panel.buttons[0].click()
    assert "谢谢" in w.feedback.panel.question.text() and "改进" in w.feedback.panel.question.text()
    rows = {r["id"]:r["verdict"] for r in w.store.alert_reviews()}
    assert rows[first] == "useful" and rows[second] is None
    assert not w.feedback.panel.isHidden()


def test_popup_rate_limit_survives_reopening(window):
    w, _ = window
    assert w.feedback.prompt(alert(w))
    w.feedback.dismiss()
    other = MainWindow()
    other.timer.stop()
    try:
        assert not other.feedback.prompt(alert(other))
    finally:
        other.request_exit()


def test_background_dismisses_popup_without_keeping_an_invisible_dialog(window, monkeypatch):
    from PySide6.QtWidgets import QSystemTrayIcon
    monkeypatch.setattr(QSystemTrayIcon, "isSystemTrayAvailable", lambda: True)
    w, now = window
    monkeypatch.setattr(w.tray.icon, "isVisible", lambda: True)
    assert w.feedback.prompt(alert(w))
    assert w.background()
    now[0] += 180
    assert w.feedback.prompt(alert(w))


def test_recovered_state_clears_old_advice_before_minimum_dwell(window):
    w, now = window
    w.session.active = True
    bad = Decision("deviating", "", "", reasons=["change"], calibrated=True, metrics={"condition_head_drop":1})
    w.posture_page.render_coach(bad)
    assert "更低" in w.posture_page.advice_title.text()
    now[0] += .9
    normal = Decision("tracking", "", "", calibrated=True, metrics={"recovery_seconds": .8, "condition_count":0})
    w.posture_page.render_coach(normal)
    assert "未达到" in w.posture_page.advice_title.text()
    assert all(step.isHidden() for step in w.posture_page.advice_steps)
    w.session.active = False
