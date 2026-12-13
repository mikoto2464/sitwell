"""Synthetic measurements verify policy boundaries, not camera accuracy."""
from dataclasses import replace

import pytest

from sitwell_desktop.posture.engine import Features, PostureEngine, Settings
from sitwell_desktop.posture.personalization import fit_contrast, noise_estimate


REF = Features(.65, 0, 0, .30, .4, .4, .35, .205)
PROBLEM = replace(REF, shoulder_span=.27, shoulder_level=.43, head_level=.235)


def capture(engine, feature, start=0):
    for i in range(33):
        decision = engine.update(feature, start + i * .1)
    return decision


def test_contrast_recognizes_problem_and_intermediate_pose_but_not_reference():
    template, _ = fit_contrast(REF, noise_estimate([REF] * 40), [PROBLEM] * 32)
    assert template is not None
    assert template.match(REF) == 0
    assert template.match(PROBLEM) == pytest.approx(1)
    midway = replace(REF, shoulder_span=.285, shoulder_level=.415, head_level=.220)
    assert template.match(midway) == pytest.approx(.5)
    opposite = replace(REF, shoulder_span=.33, shoulder_level=.37, head_level=.175)
    assert template.match(opposite) == 0


def test_identical_or_jitter_only_samples_are_rejected():
    assert fit_contrast(REF, {}, [REF] * 32)[0] is None
    jitter = [replace(REF, head_height=.65 + (-1) ** i * .004) for i in range(32)]
    assert fit_contrast(REF, {}, jitter)[0] is None


def test_noisy_problem_capture_does_not_become_a_confident_template():
    moving = [replace(REF, shoulder_level=.34 if i % 2 else .46) for i in range(32)]
    assert fit_contrast(REF, {}, moving)[0] is None


def test_missing_informative_axis_is_not_a_normal_match():
    depth_problem = replace(REF, head_depth=.65)
    template, _ = fit_contrast(REF, {}, [depth_problem] * 32)
    assert template is not None
    assert template.match(replace(REF, head_depth=None)) is None
    engine = PostureEngine()
    engine.baseline, engine.contrast_template = REF, template
    decision = engine.update(replace(REF, head_depth=None), 0)
    assert decision.state == "partial"
    assert "接近校准参考" not in decision.title


def test_waiting_and_capturing_contrast_do_not_count_or_alert():
    engine = PostureEngine()
    engine.baseline = REF
    engine.pause_for_contrast()
    assert capture(engine, PROBLEM).state == "contrast_waiting"
    engine.begin_problem_capture()
    decisions = [engine.update(PROBLEM, 4 + i * .1) for i in range(32)]
    assert any(d.state == "contrast_ready" for d in decisions)
    assert engine.contrast_template is not None
    assert engine.valid_seconds == engine.deviation_seconds == engine.alert_count == 0
    assert engine.calibration_gate
    engine.finish_calibration()
    assert capture(engine, PROBLEM, 8).state == "deviating"


def test_rejected_contrast_stays_paused_until_retry_or_skip():
    engine = PostureEngine()
    engine.baseline = REF
    engine.begin_problem_capture()
    decisions = [engine.update(REF, i * .1) for i in range(32)]
    assert any(d.state == "contrast_rejected" for d in decisions)
    assert engine.calibration_gate
    assert engine.contrast_template is None
    assert engine.valid_seconds == 0
    engine.finish_calibration()
    assert engine.update(REF, 4).state == "tracking"


def test_occlusion_restarts_problem_collection():
    engine = PostureEngine()
    engine.baseline = REF
    engine.begin_problem_capture()
    for i in range(7):
        engine.update(PROBLEM, i * .1)
    engine.update(None, .7)
    for i in range(7):
        engine.update(PROBLEM, .8 + i * .1)
    assert engine.learning_problem
    assert engine.contrast_template is None


def test_new_reference_clears_previous_contrast_and_noise():
    engine = PostureEngine()
    engine.baseline = REF
    engine.contrast_template, _ = fit_contrast(REF, {}, [PROBLEM] * 32)
    engine.reference_noise = {"head_height": .1}
    engine.begin_calibration()
    assert engine.baseline is engine.contrast_template is None
    assert engine.reference_noise == {}


@pytest.mark.parametrize("feature,condition", [
    (replace(REF, shoulder_span=.26), "approach_ratio"),
    (replace(REF, shoulder_level=.35), "shoulder_sink"),
    (replace(REF, head_level=.235), "head_vertical"),
])
def test_front_camera_changes_are_observed_in_both_directions(feature, condition):
    engine = PostureEngine()
    engine.baseline = REF
    assert engine.classify(feature)[1]["condition_" + condition] == 1


def test_high_sensitivity_detects_smaller_drop_and_reports_threshold_ratio():
    engine = PostureEngine()
    engine.baseline = REF
    small = replace(REF, head_height=.57)
    reasons, metrics, _ = engine.classify(small)
    assert not reasons and metrics["condition_head_drop"] == 1
    assert metrics["trigger_ratio"] == 0  # Third-largest ratio decides deviation.
    engine.settings.sensitivity = "sensitive"
    assert not engine.classify(small)[0]


def test_reference_noise_prevents_jitter_from_triggering_high_sensitivity():
    engine = PostureEngine()
    engine.baseline = REF
    engine.reference_noise = {"head_height": .04}
    assert not engine.classify(replace(REF, head_height=.57))[0]


def test_contrast_is_diagnostic_and_cannot_bypass_three_condition_rule():
    # Three changes are individually below the sensitive policy's thresholds.
    small = replace(REF, head_height=.595, head_offset=.05, shoulder_tilt=2.5)
    engine = PostureEngine(Settings(sensitivity="sensitive"))
    engine.baseline = REF
    assert not engine.classify(small)[0]
    engine.contrast_template, _ = fit_contrast(REF, {}, [small] * 32)
    assert engine.contrast_template is not None
    reasons, metrics, _ = engine.classify(small)
    assert metrics["contrast_match"] == pytest.approx(1)
    assert not reasons
