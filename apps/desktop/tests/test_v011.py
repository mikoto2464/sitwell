import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import pytest
from PySide6.QtWidgets import QApplication, QDialog
from sitwell_desktop.ui.main_window import MainWindow
from sitwell_desktop.posture.engine import Features, Decision, PostureEngine


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app, tmp_path, monkeypatch):
    monkeypatch.setenv("SITWELL_DATA_DIR", str(tmp_path))
    now = [100.]
    monkeypatch.setattr("sitwell_desktop.ui.companion.time.monotonic", lambda: now[0])
    w = MainWindow()
    w.timer.stop()
    yield w, now
    w._request_exit()


def test_both_captures_complete_in_one_second_with_contiguous_samples():
    engine = PostureEngine()
    ref = Features(.65,0,0,.3)
    engine.begin_calibration()
    for i in range(10):
        engine.update(ref, i*.1)
    assert engine.baseline is None
    engine.update(ref, 1)
    assert engine.baseline == ref
    engine.begin_problem_capture()
    problem = Features(.2,.4,12,.3)
    for i in range(10):
        engine.update(problem, 2+i*.1)
    assert engine.learning_problem
    engine.update(problem, 3)
    assert not engine.learning_problem and engine.contrast_template is not None


def test_inline_alert_below_settings_no_dialog_or_standalone_button(window):
    w, _ = window
    sid = w.store.start("demo", "unified")
    event = w.store.event(sid,"alert","demo",1)
    w._present_inline_alert(event)
    assert w.feedback_dialog is None and not w.feedback_box.isHidden()
    assert not hasattr(w,"learn_button")
    assert w.pages.widget(w.PAGE_POSTURE).isAncestorOf(w.feedback_box)
    assert w._prompt_feedback(event)
    w.feedback_buttons[0].click()
    assert "谢谢" in w.feedback_question.text()
    assert w.feedback_dialog is None


def test_indicator_tracks_raw_state_and_unobservable_is_not_green(window):
    w, _ = window
    for decision, color in (
        (Decision("tracking","","",calibrated=True),"#3a9a65"),
        (Decision("deviating","","",reasons=["x"],bad_seconds=1,calibrated=True),"#d8aa27"),
        (Decision("snoozed","","",reasons=["x"],bad_seconds=5,calibrated=True),"#d34a45"),
        (Decision("holding","","",calibrated=True),"#9aa39e"),
    ):
        w._render_decision(decision)
        assert color in w.posture_lamp.styleSheet()


def test_pause_timed_resume_manual_override_and_indefinite(window):
    w, now = window
    w._pause_posture_reminders(2)
    assert w.engine.snoozed_until == 220
    assert w.snooze_button.text() == "恢复提醒"
    now[0] = 110
    w._snooze()  # One click resumes; original deadline must not fire later.
    assert w.posture_pause_until == 0 and w.engine.snoozed_until < now[0]
    w._pause_posture_reminders(3)
    now[0] = 220
    w._update_quiet()
    assert w.posture_pause_until == 290
    now[0] = 290
    w._update_quiet()
    assert w.posture_pause_until == 0 and w.snooze_button.text() == "暂停提醒"
    w._pause_posture_reminders()
    now[0] = 99999
    w._update_quiet()
    assert w.engine.snoozed_until == float("inf")
    w._resume_posture_reminders()
    assert w.engine.snoozed_until < now[0]


def test_global_quiet_and_posture_pause_are_independent(window):
    w, _ = window
    w._pause_posture_reminders(5)
    w._toggle_quiet()
    w._resume_posture_reminders()
    assert w._quiet_active() and w.engine.snoozed_until == w.quiet_until
    w._toggle_quiet()
    assert w.engine.snoozed_until < 100
