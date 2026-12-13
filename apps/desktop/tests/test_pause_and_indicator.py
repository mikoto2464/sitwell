import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import pytest
from PySide6.QtWidgets import QApplication

from sitwell_desktop.posture.engine import Decision, Features, PostureEngine
from sitwell_desktop.ui.main_window import MainWindow
from sitwell_desktop.ui.pages import Page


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
    w.feedback.present_inline(event)
    assert not w.feedback.panel.isHidden()
    assert not hasattr(w,"learn_button")
    assert w.pages.widget(Page.POSTURE).isAncestorOf(w.feedback.panel)
    assert w.feedback.prompt(event)
    w.feedback.panel.buttons[0].click()
    assert "谢谢" in w.feedback.panel.question.text()


def test_indicator_tracks_raw_state_and_unobservable_is_not_green(window):
    w, _ = window
    for decision, color in (
        (Decision("tracking","","",calibrated=True),"#3a9a65"),
        (Decision("deviating","","",reasons=["x"],bad_seconds=1,calibrated=True),"#d8aa27"),
        (Decision("snoozed","","",reasons=["x"],bad_seconds=5,calibrated=True),"#d34a45"),
        (Decision("holding","","",calibrated=True),"#9aa39e"),
    ):
        w.posture_page.render_decision(decision)
        assert color in w.posture_page.posture_lamp.styleSheet()


def test_pause_timed_resume_manual_override_and_indefinite(window):
    w, now = window
    w.quiet.pause_posture(2)
    assert w.session.engine.snoozed_until == 220
    assert w.posture_page.snooze_button.text() == "恢复提醒"
    now[0] = 110
    w.posture_page._snooze_clicked()  # One click resumes; original deadline must not fire later.
    assert w.quiet.posture_pause_until == 0 and w.session.engine.snoozed_until < now[0]
    w.quiet.pause_posture(3)
    now[0] = 220
    w.quiet.update()
    assert w.quiet.posture_pause_until == 290
    now[0] = 290
    w.quiet.update()
    assert w.quiet.posture_pause_until == 0 and w.posture_page.snooze_button.text() == "暂停提醒"
    w.quiet.pause_posture()
    now[0] = 99999
    w.quiet.update()
    assert w.session.engine.snoozed_until == float("inf")
    w.quiet.resume_posture()
    assert w.session.engine.snoozed_until < now[0]


def test_global_quiet_and_posture_pause_are_independent(window):
    w, _ = window
    w.quiet.pause_posture(5)
    w.quiet.toggle_quiet()
    w.quiet.resume_posture()
    assert w.quiet.quiet_active() and w.session.engine.snoozed_until == w.quiet.quiet_until
    w.quiet.toggle_quiet()
    assert w.session.engine.snoozed_until < 100
