import math
from dataclasses import replace
from types import SimpleNamespace

from sitwell_desktop.posture.engine import Features, PostureEngine, Settings, extract_features

REFERENCE = Features(0.65, 0.0, 0.0, 0.30)
LOWERED = Features(0.25, 0.35, 9.0, 0.30)


def prepared(**kwargs):
    kwargs.setdefault("sensitivity", "sensitive")
    engine = PostureEngine(Settings(hold_seconds=2, cooldown_seconds=5, **kwargs))
    engine.baseline = REFERENCE
    return engine


def feed(engine, feature, start, stop, step=0.1):
    result = None
    for i in range(round((stop - start) / step) + 1):
        result = engine.update(feature, round(start + i * step, 6))
    return result


def test_no_decisions_before_personal_calibration():
    engine = PostureEngine()
    assert feed(engine, LOWERED, 0, 30).state == "uncalibrated"
    assert engine.valid_seconds == 0
    assert engine.alert_count == 0


def test_calibration_requires_stable_contiguous_visible_frames():
    engine = PostureEngine()
    engine.begin_calibration()
    assert feed(engine, REFERENCE, 0, .6).calibration_progress < 1
    engine.update(None, .7)
    assert not feed(engine, REFERENCE, .8, 1.7).calibrated
    assert feed(engine, REFERENCE, 1.8, 1.8).calibrated
    assert engine.baseline == REFERENCE


def test_moving_during_calibration_restarts_collection():
    engine = PostureEngine()
    engine.begin_calibration()
    for i in range(60):
        feature = REFERENCE if i % 2 else LOWERED
        decision = engine.update(feature, i * 0.1)
    assert not decision.calibrated


def test_calibration_rejects_changing_camera_distance():
    engine = PostureEngine()
    engine.begin_calibration()
    for i in range(60):
        engine.update(replace(REFERENCE, shoulder_span=0.30 if i % 2 else 0.50), i * 0.1)
    assert engine.baseline is None


def test_brief_motion_never_alerts():
    engine = prepared()
    feed(engine, REFERENCE, 0, 1)
    feed(engine, LOWERED, 1.1, 2.0)
    feed(engine, REFERENCE, 2.1, 5)
    assert engine.alert_count == 0


def test_one_alert_per_episode_even_after_cooldown():
    engine = prepared()
    feed(engine, LOWERED, 0, 20)
    assert engine.alert_count == 1
    feed(engine, REFERENCE, 20.1, 26)
    feed(engine, LOWERED, 26.1, 30)
    assert engine.alert_count == 2


def test_unobservable_frames_pause_timer_and_do_not_count():
    engine = prepared()
    feed(engine, LOWERED, 0, 1.5)
    observed = engine.valid_seconds
    feed(engine, None, 1.6, 20)
    assert engine.valid_seconds == observed
    feed(engine, LOWERED, 20.1, 21)
    assert engine.alert_count == 1
    feed(engine, LOWERED, 21.1, 23)
    assert engine.alert_count == 1


def test_large_frame_gap_is_never_counted_as_observed_time():
    engine = prepared()
    feed(engine, LOWERED, 0, 1)
    before = engine.valid_seconds
    decision = engine.update(LOWERED, 50)
    assert engine.valid_seconds == before
    assert decision.bad_seconds == before
    assert not decision.alert


def test_snooze_suppresses_alert_but_records_observation():
    engine = prepared()
    engine.snoozed_until = 10  # The UI pauses reminders by setting this deadline.
    assert feed(engine, LOWERED, 0, 9).state == "snoozed"
    assert engine.alert_count == 0
    assert engine.deviation_seconds > 8
    feed(engine, LOWERED, 9.1, 11)
    assert engine.alert_count == 1


def test_legacy_mode_no_longer_changes_unified_detection():
    feature = replace(REFERENCE, head_height=0.50)
    engine = prepared()
    assert engine.classify(feature)[1]["condition_head_drop"] == 1
    engine.settings.mode = "reading"
    assert engine.classify(feature)[1]["condition_head_drop"] == 1
    assert engine.classify(replace(feature, head_offset=0.5))[1]["condition_head_shift"] == 1


def test_false_recovery_does_not_rearm_episode():
    engine = prepared()
    feed(engine, LOWERED, 0, 8)
    feed(engine, REFERENCE, 8.1, 8.5)
    feed(engine, LOWERED, 8.6, 20)
    assert engine.alert_count == 1


def test_second_episode_respects_global_cooldown():
    engine = prepared()
    engine.settings.cooldown_seconds = 60
    feed(engine, LOWERED, 0, 4)
    feed(engine, REFERENCE, 4.1, 10)
    feed(engine, LOWERED, 10.1, 20)
    assert engine.alert_count == 1


def test_recalibration_does_not_reset_session_totals():
    engine = prepared()
    feed(engine, LOWERED, 0, 4)
    before = engine.valid_seconds
    engine.begin_calibration()
    assert engine.baseline is None
    feed(engine, REFERENCE, 4.1, 5.1)
    assert engine.valid_seconds == before
    assert engine.alert_count == 1


def test_invalid_finite_input_is_not_observed():
    engine = prepared()
    assert engine.update(replace(REFERENCE, head_height=math.nan), 0).state == "unavailable"
    assert engine.valid_seconds == 0


def test_feature_extraction_respects_aspect_ratio_and_visibility():
    points = [SimpleNamespace(x=0.5, y=0.5, visibility=1.0, presence=1.0) for _ in range(33)]
    points[0].y = 0.3
    points[11].x = 0.35
    points[12].x = 0.65
    feature, reason = extract_features(points, 640, 480)
    assert not reason
    assert abs(feature.head_height - 0.5) < 0.001
    points[11].visibility = 0.1
    assert extract_features(points, 640, 480)[0] is None


def test_sparse_calibration_does_not_succeed_after_long_gap():
    engine = PostureEngine()
    engine.begin_calibration()
    engine.update(REFERENCE, 0)
    assert not engine.update(REFERENCE, 30).calibrated


def test_smaller_head_drop_is_now_detected():
    engine = prepared()
    reasons, metrics, _ = engine.classify(replace(REFERENCE, head_height=0.50))
    assert metrics["condition_head_drop"] == 1
    assert not reasons  # One observed change is no longer a posture deviation.


def test_slumped_shoulders_are_detected_even_with_unchanged_head_height():
    engine = prepared()
    engine.baseline = replace(REFERENCE, shoulder_level=0.40)
    reasons, metrics, _ = engine.classify(replace(engine.baseline, shoulder_level=0.45))
    assert not reasons
    assert metrics["condition_shoulder_sink"] == 1
    assert metrics["head_drop"] == 0


def test_forward_head_estimate_detects_change_without_2d_head_drop():
    engine = prepared()
    engine.baseline = replace(REFERENCE, head_depth=0.35)
    assert engine.classify(replace(engine.baseline, head_depth=0.60))[1]["condition_head_forward"] == 1


def test_head_relative_to_shoulders_growth_is_detected():
    engine = prepared()
    engine.baseline = replace(REFERENCE, face_scale=0.35)
    assert engine.classify(replace(engine.baseline, face_scale=0.42))[1]["condition_face_growth"] == 1


def test_two_subthreshold_cues_cannot_bypass_three_condition_rule():
    engine = prepared()
    engine.baseline = replace(REFERENCE, shoulder_level=0.40)
    # Head drop = 75% threshold; shoulder sink = 77% threshold.
    reasons = engine.classify(replace(engine.baseline, head_height=0.56, shoulder_level=0.43))[0]
    assert not reasons


def test_sensitivity_switch_changes_entry_threshold():
    engine = prepared()
    slight = replace(REFERENCE, head_height=0.50)
    assert engine.classify(slight)[1]["condition_count"] == 1
    engine.settings.sensitivity = "standard"
    assert engine.classify(slight)[1]["condition_count"] == 0


def test_optional_depth_absence_never_invents_a_depth_measurement():
    engine = prepared()
    engine.baseline = replace(REFERENCE, head_depth=0.4)
    reasons, metrics, _ = engine.classify(REFERENCE)
    assert "head_forward" not in metrics
    assert not reasons


def test_world_depth_extraction_uses_relative_shoulder_width():
    points = [SimpleNamespace(x=0.5, y=0.5, visibility=1.0, presence=1.0) for _ in range(33)]
    points[0].y = 0.3
    points[11].x, points[12].x = 0.35, 0.65
    world = [SimpleNamespace(x=0.0, y=0.0, z=0.0) for _ in range(33)]
    world[11].x, world[12].x = -0.2, 0.2
    world[0].z = -0.16
    features, _ = extract_features(points, 640, 480, world_points=world)
    assert abs(features.head_depth - 0.4) < 0.0001
    world[0].z = math.nan
    features, _ = extract_features(points, 640, 480, world_points=world)
    assert features.head_depth is None


def test_optional_estimate_requires_enough_calibration_samples():
    engine = PostureEngine()
    engine.begin_calibration()
    for i in range(42):
        feature = replace(REFERENCE, head_depth=0.4 if i % 2 else None)
        engine.update(feature, i * 0.1)
    assert engine.baseline is not None
    assert engine.baseline.head_depth is None


def test_calibration_without_a_continuously_visible_group_keeps_collecting():
    """Regression: shoulders and face each present in <75 % of samples used to
    'complete' calibration with an empty reference."""
    head = Features(face_x=.5, face_y=.22, face_width=.18, face_roll=0, face_pitch=.4, face_yaw=0)
    engine = PostureEngine()
    engine.begin_calibration()
    decisions = [engine.update(REFERENCE if i % 2 else head, round(i * .1, 6)) for i in range(40)]
    assert engine.baseline is None and engine.calibrating
    assert all(d.state == "calibrating" and not d.calibrated for d in decisions)
    # Once one group is continuously visible the same session completes.
    states = [engine.update(REFERENCE, round(i * .1, 6)).state for i in range(40, 60)]
    assert "ready" in states and engine.baseline == REFERENCE


def test_reset_helpers_clear_reference_and_continuity():
    engine = prepared()
    feed(engine, LOWERED, 0, 3)
    engine.reset_continuity()
    assert engine.bad_run == 0 and engine.previous_time is None and engine.baseline == REFERENCE
    engine.reset_reference()
    assert engine.baseline is None and not engine.calibrating
    engine.begin_calibration()
    assert engine.calibrating and engine.contrast_template is None and not engine.calibration_gate
