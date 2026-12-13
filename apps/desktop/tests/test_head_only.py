from dataclasses import replace
from types import SimpleNamespace

import pytest

from sitwell_desktop.posture.engine import Features, PostureEngine, Settings
from sitwell_desktop.vision.demo import demo_points
from sitwell_desktop.vision.observations import extract_observation

HEAD = Features(face_x=.5, face_y=.22, face_width=.18, face_roll=0, face_pitch=.4, face_yaw=0)
FULL = replace(HEAD, head_height=.65, head_offset=0, shoulder_tilt=0, shoulder_span=.3)
BAD = replace(HEAD, face_x=.62, face_y=.33, face_width=.24)


def feed(engine, feature, start, seconds):
    for i in range(round(seconds*10)+1):
        decision = engine.update(feature, round(start+i*.1, 6))
    return decision


def test_face_only_measurements_are_valid_without_placeholder_shoulder_values():
    assert HEAD.finite() and HEAD.head_visible
    assert not HEAD.shoulders_visible
    assert HEAD.shoulder_span is None
    assert not Features().finite()


def test_independent_face_model_can_work_without_any_pose_or_shoulders():
    landmarks = [SimpleNamespace(x=.5, y=.5, visibility=None, presence=None) for _ in range(478)]
    landmarks[1].y = .35
    landmarks[33].x, landmarks[263].x = .44, .56
    landmarks[33].y = landmarks[263].y = .3
    features, reason, overlay = extract_observation([], None, None, 640, 480, face_points=landmarks)
    assert features.head_visible and not features.shoulders_visible
    assert "仅检测头部" in reason
    assert len(overlay) == 33 and all(p.visibility == 0 for p in overlay[11:])
    assert extract_observation([], None, None, 640, 480, face_points=[])[0] is None


def test_missing_independent_face_does_not_mix_pose_face_measurements_into_its_reference():
    points, _ = demo_points(0)
    features, _, _ = extract_observation(points, None, None, 640, 480, face_points=[])
    assert features.shoulders_visible and not features.head_visible
    points[11].visibility = 0
    assert extract_observation(points, None, None, 640, 480, face_points=[])[0] is None


def test_head_only_calibration_and_reference_use_without_shoulder_calibration():
    engine = PostureEngine()
    engine.begin_calibration()
    feed(engine, HEAD, 0, 4.2)
    assert engine.baseline.head_visible and not engine.baseline.shoulders_visible
    decision = feed(engine, FULL, 4.3, 1)
    assert decision.metrics["head_only"] == 1
    assert decision.metrics["head_reference_only"] == 1
    assert "仅头部" in decision.title


def test_head_only_comparison_uses_six_indicators_and_requires_two():
    engine = PostureEngine()
    engine.baseline = FULL
    for feature, count in ((HEAD, 0), (replace(HEAD, face_x=.62), 1),
                           (replace(HEAD, face_x=.62, face_y=.33), 2), (BAD, 3)):
        reasons, metrics, _ = engine.classify(feature)
        assert metrics["condition_count"] == count
        assert metrics["available_conditions"] == 6
        assert metrics["required_conditions"] == 2
        assert bool(reasons) == (count >= 2)
        assert (metrics["trigger_ratio"] > 1) == (count >= 2)
        assert "condition_shoulder_tilt" not in metrics
        assert "approach_ratio" not in metrics


def test_visible_head_counts_time_and_can_alert_while_shoulders_are_missing():
    engine = PostureEngine(Settings(hold_seconds=2))
    engine.baseline = FULL
    decision = feed(engine, BAD, 0, 4)
    assert decision.alert or engine.alert_count == 1
    assert "仅头部" in decision.title
    assert engine.valid_seconds == pytest.approx(4)
    assert engine.deviation_seconds == pytest.approx(4)


def test_coverage_changes_reset_smoothing_but_preserve_deviation_timer():
    engine = PostureEngine(Settings(hold_seconds=5))
    engine.baseline = FULL
    full_bad = replace(FULL, head_height=.2, head_offset=.4, shoulder_tilt=12)
    feed(engine, full_bad, 0, 4)
    decision = engine.update(BAD, 4.1)
    assert decision.bad_seconds == pytest.approx(4) and not decision.alert
    decision = feed(engine, BAD, 4.2, 4)
    assert engine.alert_count == 1
    retained = decision.bad_seconds
    decision = engine.update(full_bad, 8.3)
    assert decision.metrics["head_only"] == 0 and decision.bad_seconds == retained


def test_head_disappears_pauses_all_counting_instead_of_treating_it_as_normal():
    engine = PostureEngine()
    engine.baseline = FULL
    feed(engine, HEAD, 0, 2)
    before = engine.valid_seconds
    decision = feed(engine, None, 2.1, 10)
    assert decision.state == "unavailable"
    assert engine.valid_seconds == before


def test_old_reference_without_face_cannot_silently_pass_head_only_pose():
    engine = PostureEngine()
    engine.baseline = Features(.65, 0, 0, .3)
    decision = engine.update(HEAD, 0)
    assert decision.state == "unavailable"
    assert "缺少可用参考" in decision.title
    assert engine.valid_seconds == 0


def test_changing_head_during_calibration_restarts_capture():
    engine = PostureEngine()
    engine.begin_calibration()
    for i in range(80):
        engine.update(HEAD if i % 2 else BAD, i*.1)
    assert engine.baseline is None


def test_head_only_calibration_restarts_after_occlusion():
    engine = PostureEngine()
    engine.begin_calibration()
    feed(engine, HEAD, 0, .6)
    engine.update(None, .7)
    feed(engine, HEAD, .8, .6)
    assert engine.baseline is None


def test_face_mesh_points_without_per_point_scores_are_measured():
    """Face Landmarker leaves visibility/presence unset (None) or 0.0 depending on
    the MediaPipe version; the mesh must be usable either way."""
    from sitwell_desktop.posture.head import face_head
    for score in (None, 0.0):
        landmarks = [SimpleNamespace(x=.5, y=.5, visibility=score, presence=score) for _ in range(478)]
        landmarks[1].y = .35
        landmarks[33].x, landmarks[263].x = .44, .56
        landmarks[33].y = landmarks[263].y = .3
        assert set(face_head(landmarks, 640, 480)) == {"face_x", "face_y", "face_width", "face_roll", "face_pitch", "face_yaw"}
    landmarks[1].x = 1.2  # still has to be inside the frame
    assert face_head(landmarks, 640, 480) == {}
