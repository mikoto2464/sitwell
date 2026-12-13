"""Regression coverage for infinite pause failures and live page movement."""
import os
import sys
from dataclasses import replace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import pytest
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from sitwell_desktop.app import make_error_reporter
from sitwell_desktop.posture.engine import Decision, Features
from sitwell_desktop.ui.main_window import MainWindow
from sitwell_desktop.ui.pages import Page


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app, tmp_path, monkeypatch):
    monkeypatch.setenv("SITWELL_DATA_DIR", str(tmp_path))
    w = MainWindow()
    w.timer.stop()
    yield w
    w.request_exit()


def test_indefinite_pause_processes_continuous_bad_frames_and_resumes(window):
    w = window
    reference = Features(.65, 0, 0, .3)
    w.session.engine.baseline = reference
    w.session.engine._smooth = lambda features, dt: features
    bad = replace(reference, head_height=.2, head_offset=.4, shoulder_tilt=12)
    w.quiet.pause_posture()
    for tick in range(200):
        decision = w.session.engine.update(bad, tick*.1)
        w.posture_page.render_decision(decision)
        assert decision.state == "snoozed" and not decision.alert
        assert "已暂停提醒" in decision.detail and "inf" not in decision.detail
    assert w.session.engine.alert_count == 0 and w.session.engine.valid_seconds > 19
    w.quiet.resume_posture()
    assert w.session.engine.update(bad, 20).alert


@pytest.mark.parametrize("size", [(1120, 740), (1380, 900)])
@pytest.mark.parametrize("details", [False, True])
def test_live_advice_and_inline_feedback_preserve_scroll_and_geometry(window, app, size, details):
    w = window
    w.resize(*size)
    w.show()
    w.show_page(Page.POSTURE)
    w.posture_page.details_toggle.setChecked(details)
    w.session.active = True
    QTest.qWait(25)
    scroll = w.pages.widget(Page.POSTURE)
    bar = scroll.verticalScrollBar()
    bar.setValue(min(123, bar.maximum()))

    def layout():
        QTest.qWait(25)
        return (bar.value(), bar.maximum(), scroll.widget().height(),
                w.posture_page.settings_button.y(), w.feedback.panel.geometry().getRect())

    before = layout()
    decisions = [
        Decision("tracking", "接近参考", "变化未达阈值", calibrated=True),
        Decision("alert", "调整姿态", "头部降低 / 头肩偏移 / 肩线变化", reasons=["偏离"],
                 bad_seconds=6, calibrated=True, metrics={"condition_head_drop": 1}),
        Decision("holding", "短暂沿用", "正在等待画面恢复", calibrated=True,
                 metrics={"positions_held": 1}),
        Decision("unavailable", "看不清", "面部不可见；判断暂停", calibrated=True),
        Decision("tracking", "仅头部参考", "肩部不可见，仅判断头部", calibrated=True,
                 metrics={"head_only": 1, "head_reference_only": 1,
                          **dict.fromkeys(("face_horizontal", "face_vertical", "face_scale_change",
                                           "face_roll_change", "face_pitch_change", "face_yaw_change"), 0)}),
        Decision("tracking", "恢复正常", "已恢复", calibrated=True, metrics={"recovery_seconds": 1}),
    ]
    for decision in decisions:
        w.posture_page.render_decision(decision)
        w.posture_page.render_coach(decision, force=True)
        assert layout() == before
    sid = w.store.start("demo", "unified")
    event = w.store.event(sid, "alert", "头部降低 / 头肩偏移 / 肩线变化", 6)
    w.feedback.present_inline(event)
    assert layout() == before
    w.feedback.next_prompt_at = 0
    assert w.feedback.prompt(event)
    assert layout() == before
    w.feedback.panel.buttons[0].click()
    assert layout() == before
    w.feedback.dismiss()
    assert layout() == before


def test_repeated_camera_exception_has_one_nonmodal_notice_and_no_log_storm(app, tmp_path, monkeypatch):
    logged = []
    monkeypatch.setattr("sitwell_desktop.app.logging.error", lambda *args, **kwargs: logged.append(args))
    reporter = make_error_reporter(tmp_path / "sitwell.log")
    try:
        raise OverflowError("cannot convert float infinity to integer")
    except OverflowError:
        error = sys.exc_info()
    for _ in range(50):
        reporter(*error)
    app.processEvents()
    boxes = [widget for widget in app.topLevelWidgets() if isinstance(widget, QMessageBox) and widget.isVisible()]
    assert len(boxes) == 1 and not boxes[0].isModal()
    assert len(logged) == 1
    boxes[0].accept()
    app.processEvents()
    reporter(*error)
    assert len(logged) == 1
    assert not any(isinstance(widget, QMessageBox) and widget.isVisible() for widget in app.topLevelWidgets())
