"""Regression tests for the mandatory calibration gate; never opens a webcam."""
import os
import time
from dataclasses import replace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from sitwell_desktop.posture.engine import extract_features
from sitwell_desktop.ui.main_window import MainWindow
from sitwell_desktop.vision.demo import demo_points


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app, monkeypatch, tmp_path):
    monkeypatch.setenv("SITWELL_DATA_DIR", str(tmp_path))
    w = MainWindow()
    w.timer.stop()
    yield w
    w.close()


def observation(window, now):
    points, _ = demo_points(0)
    features, _ = extract_features(points, 640, 480)
    window.session.consume(features, "", now, points)


def stalled_camera(connection, stopping, *_):
    with connection:
        connection.send(("status", "摄像头驱动测试"))
        time.sleep(30)


def test_cancel_stalled_camera_releases_it_and_allows_restart_and_exit(window, monkeypatch):
    monkeypatch.setattr("sitwell_desktop.vision.camera._capture_in_process", stalled_camera)
    for exit_during_cleanup in (False, True):
        window.start()
        deadline = time.monotonic() + 5
        while window.notice.text() != "摄像头驱动测试" and time.monotonic() < deadline:
            QTest.qWait(25)
        assert window.notice.text() == "摄像头驱动测试"
        observation(window, 0)
        window.calibration.start_capture()
        assert window.calibration.dialog.collecting
        window.calibration.dialog.reject()
        assert window.calibration.dialog is None and window.session.session_id is None
        if exit_during_cleanup:
            window.request_exit()
        deadline = time.monotonic() + 4
        while (window.session.worker is not None or (exit_during_cleanup and not window.closed)) and time.monotonic() < deadline:
            QTest.qWait(25)
        assert window.session.worker is None
        assert window.posture_page.start_button.isEnabled()
    assert window.closed


def complete(window, start=0):
    observation(window, start)
    window.calibration.start_capture()
    for i in range(43):
        observation(window, start + 0.1 + i * 0.1)
    window.calibration.finish()


def test_start_automatically_opens_dialog_and_blocks_detection(window):
    window.start(demo=True)
    assert window.calibration.dialog is not None
    assert window.calibration.dialog.isVisible()
    assert not window.calibration.dialog.capture_button.isEnabled()
    for i in range(30):
        observation(window, i * 0.1)
    assert window.session.engine.baseline is None
    assert window.session.engine.valid_seconds == 0
    assert window.session.engine.alert_count == 0
    assert window.calibration.dialog.capture_button.isEnabled()
    assert window.posture_page.calibrate_button.text() == "重新校准"


def test_finishing_dialog_starts_detection_and_only_then_counts_time(window):
    window.start(demo=True)
    complete(window)
    assert window.calibration.dialog is None
    assert window.session.engine.baseline is not None
    observation(window, 4.4)
    observation(window, 4.5)
    assert window.session.engine.valid_seconds > 0
    assert window.posture_page.snooze_button.isEnabled()


def test_recalibration_uses_same_dialog_and_invalidates_old_reference(window):
    window.start(demo=True)
    complete(window)
    before = window.session.engine.valid_seconds
    window.calibration.open()
    dialog = window.calibration.dialog
    assert dialog is not None
    assert window.session.engine.baseline is None
    window.calibration.open()
    assert window.calibration.dialog is dialog
    observation(window, 5.0)
    assert window.session.engine.valid_seconds == before
    assert not window.posture_page.snooze_button.isEnabled()


def test_custom_sensitivity_keeps_reference_and_has_no_mode_selector(window):
    window.start(demo=True)
    complete(window)
    baseline = window.session.engine.baseline
    assert not hasattr(window, "mode_combo")
    window.posture_page.sensitivity_combo.setCurrentIndex(1)
    assert window.session.engine.baseline is baseline and window.calibration.dialog is None
    assert window.settings.mode == "unified"
    assert window.store.load_settings()["sensitivity_percent"] == 34


def test_cancel_calibration_stops_session_and_never_reuses_reference(window):
    window.start(demo=True)
    complete(window)
    window.calibration.open()
    window.calibration.dialog.reject()
    assert not window.session.active
    assert window.session.engine.baseline is None
    assert window.session.session_id is None
    assert window.calibration.dialog is None
    assert window.store.sessions()[0]["ended_at"]


def test_every_new_session_opens_calibration(window):
    window.start(demo=True)
    complete(window)
    window.stop()
    window.start(demo=True)
    assert window.calibration.dialog is not None
    assert window.session.engine.baseline is None
    assert window.session.engine.valid_seconds == 0


def reference_only(window):
    observation(window, 0)
    window.calibration.start_capture()
    for i in range(43):
        observation(window, .1 + i * .1)


def test_reference_completion_offers_contrast_and_keeps_detection_paused(window):
    window.start(demo=True)
    reference_only(window)
    assert window.calibration.dialog.stage == "problem"
    assert window.calibration.dialog.skip_button.isVisible()
    assert window.session.engine.calibration_gate
    for i in range(30):
        observation(window, 4.4 + i * .1)
    assert window.session.engine.valid_seconds == 0
    assert not window.posture_page.snooze_button.isEnabled()
    window.calibration.dialog.skip_button.click()
    assert window.calibration.dialog is None
    assert not window.session.engine.calibration_gate
    assert not hasattr(window, "learn_button")


def test_contrast_failure_allows_retry_and_success_starts_detection(window):
    window.start(demo=True)
    reference_only(window)
    window.calibration.start_capture()
    for i in range(33):
        observation(window, 4.4 + i * .1)
    dialog = window.calibration.dialog
    assert dialog is not None
    assert "差异太小" in dialog.message.text()
    assert dialog.skip_button.isEnabled()
    assert window.session.engine.valid_seconds == 0
    points, _ = demo_points(0)
    problem = replace(window.session.engine.baseline, head_height=.45, shoulder_span=.26)
    window.session.last_features = problem
    window.calibration.start_capture()
    for i in range(33):
        window.session.consume(problem, "", 8 + i * .1, points)
    assert window.calibration.dialog is None
    assert window.session.engine.contrast_template is not None
    assert not window.session.engine.calibration_gate
    assert not hasattr(window, "learn_button")


def test_older_sensitive_setting_migrates_but_custom_delay_is_preserved(window):
    window.store.save_settings({"policy_version": 2, "sensitivity": "sensitive", "hold_seconds": 9})
    other = MainWindow()
    other.timer.stop()
    try:
        assert other.settings.sensitivity == "high"
        assert other.settings.hold_seconds == 9
    finally:
        other.close()


def test_screen_shows_condition_counts_and_highlights_only_exceeded_rows(window):
    window.start(demo=True)
    complete(window)
    points, _ = demo_points(0)
    window.session.engine.reset_continuity()
    one = replace(window.session.engine.baseline, head_offset=1)
    window.session.consume(one, "", 5, points)
    assert "1 /" in window.posture_page.threshold_text.text()
    assert "≥3" in window.posture_page.threshold_text.text()
    assert window.session.last_decision.state == "tracking"
    assert "ba7135" in window.posture_page.measure_labels[1].styleSheet()
    window.session.engine.reset_continuity()
    three = replace(one, head_height=.1, shoulder_tilt=15)
    window.session.consume(three, "", 6, points)
    assert window.session.last_decision.state == "deviating"
    assert "3 /" in window.posture_page.threshold_text.text()


def test_old_v04_settings_migrate_to_v03_localization_with_three_condition_rule(window):
    window.store.save_settings({"policy_version": 4, "hold_seconds": 8})
    other = MainWindow()
    other.timer.stop()
    try:
        assert other.settings.tracking_method == "landmarks"
        assert other.posture_page.tracking_combo.currentIndex() == 0
        assert other.settings.hold_seconds == 8
        assert other.session.engine.MIN_DEVIATION_CONDITIONS == 3
    finally:
        other.close()


def test_localization_choice_is_locked_for_entire_calibrated_session(window):
    window.start(demo=True)
    complete(window)
    baseline = window.session.engine.baseline
    assert not window.posture_page.tracking_combo.isEnabled()
    window.posture_page.tracking_combo.setCurrentIndex(1)
    assert window.settings.tracking_method == "landmarks"
    assert window.posture_page.tracking_combo.currentIndex() == 0
    assert window.session.engine.baseline is baseline
    window.stop()
    assert window.posture_page.tracking_combo.isEnabled()
    window.posture_page.tracking_combo.setCurrentIndex(1)
    assert window.settings.tracking_method == "upper_contour"
    assert window.session.engine.baseline is None
    assert window.store.load_settings()["tracking_method"] == "upper_contour"
    window.start(demo=True)
    assert window.calibration.dialog is not None
    assert window.calibration.dialog.instructions.text() == "自然坐直，保持 1 秒。"
    assert "上肩轮廓" in window.posture_page.tracking_caption.text()


def test_head_only_status_and_values_are_explicit_and_shoulders_are_not_reported_normal(window):
    window.start(demo=True)
    complete(window)
    points, _ = demo_points(0)
    points[11].visibility = points[12].visibility = 0
    features, _ = extract_features(points, 640, 480)
    window.session.consume(features, "", 5, points)
    assert window.session.last_decision.metrics["head_only"] == 1
    assert "仅头部" in window.posture_page.state_title.text()
    assert "肩背未判断" in window.posture_page.tracking_caption.text()
    assert window.posture_page.measure_labels[6].text() == "未参与判断"
    assert window.posture_page.measure_labels[7].text() == "未检测"
    assert window.posture_page.measure_names[0].text() == "头部左右位置"
    assert "6 项" in window.posture_page.threshold_text.text()
    assert "≥2" in window.posture_page.threshold_text.text()
    window.session.engine.reset_continuity()
    two = replace(features, face_x=features.face_x+.12, face_y=features.face_y+.11)
    window.session.consume(two, "", 5.05, points)
    assert window.session.last_decision.state == "deviating"
    assert window.session.last_decision.metrics["condition_count"] == 2
    observation(window, 5.1)
    assert window.session.last_decision.metrics["head_only"] == 0
    assert "仅头部" not in window.posture_page.state_title.text()
    assert window.posture_page.measure_names[0].text() == "头部相对高度"


def test_startup_calibration_can_finish_using_only_the_head(window):
    window.start(demo=True)
    points, _ = demo_points(0)
    points[11].visibility = points[12].visibility = 0
    features, _ = extract_features(points, 640, 480)
    window.session.consume(features, "", 0, points)
    assert window.calibration.dialog.capture_button.isEnabled()
    window.calibration.start_capture()
    for i in range(43):
        window.session.consume(features, "", .1+i*.1, points)
    window.calibration.finish()
    assert window.calibration.dialog is None
    assert window.session.engine.baseline.head_visible
    assert not window.session.engine.baseline.shoulders_visible
    window.session.consume(features, "", 4.5, points)
    assert "仅头部" in window.posture_page.state_title.text()


def test_retained_points_keep_coordinates_and_show_paused_status(window):
    window.start(demo=True)
    complete(window)
    points, _ = demo_points(0)
    feature, _ = extract_features(points, 640, 480)
    coordinate = (points[11].x, points[11].y)
    points[11].held = points[12].held = True
    window.session.consume(feature, "", 5, points, held={"肩部": .5})
    assert window.session.last_decision.state == "holding"
    assert "沿用" in window.posture_page.state_title.text()
    assert "计时暂停" in window.posture_page.progress_text.text()
    assert "橙色" in window.posture_page.video.caption
    assert window.posture_page.video.points[11].held
    assert (window.posture_page.video.points[11].x, window.posture_page.video.points[11].y) == coordinate
    assert window.session.engine.alert_count == 0
    observation(window, 5.1)
    assert window.session.last_decision.state == "tracking"
    assert not getattr(window.posture_page.video.points[11], "held", False)
