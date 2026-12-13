from dataclasses import replace

import pytest

from sitwell_desktop.posture.engine import Features, PostureEngine, Settings


REF = Features(.65, 0, 0, .30, .4, .4, .35, .205)


@pytest.mark.parametrize("changes,count", [
    ({}, 0), ({"head_height": .3}, 1),
    ({"head_height": .3, "head_offset": .4}, 2),
    ({"head_height": .3, "head_offset": .4, "shoulder_tilt": 12}, 3),
    ({"head_height": .3, "head_offset": .4, "shoulder_tilt": 12, "shoulder_span": .4}, 4),
])
def test_exact_minimum_and_count_display(changes, count):
    engine = PostureEngine()
    engine.baseline = REF
    reasons, metrics, _ = engine.classify(replace(REF, **changes))
    assert metrics["condition_count"] == count
    assert metrics["required_conditions"] == 3
    assert bool(reasons) == (count >= 3)
    assert (metrics["trigger_ratio"] > 1) == (count >= 3)


def test_extremely_large_single_change_cannot_alert_even_after_a_minute():
    engine = PostureEngine()
    engine.baseline = REF
    for i in range(601):
        decision = engine.update(replace(REF, head_offset=5), i * .1)
    assert decision.state == "tracking"
    assert decision.metrics["condition_count"] == 1
    assert engine.alert_count == engine.deviation_seconds == 0


def test_full_mode_two_conditions_pause_then_reset_after_one_second():
    engine = PostureEngine(Settings(hold_seconds=2))
    engine.baseline = REF
    three = replace(REF, head_height=.3, head_offset=.4, shoulder_tilt=12)
    two = replace(REF, head_height=.3, head_offset=.4)
    for i in range(40):
        engine.update(three, i * .1)
    for i in range(7):
        decision = engine.update(two, 4 + i * .1)
    assert decision.metrics["condition_count"] == 2
    assert not decision.reasons
    retained = decision.bad_seconds
    assert retained > 0
    for i in range(31):
        decision = engine.update(two, 7 + i * .1)
    assert decision.bad_seconds == 0
    assert engine.alert_count == 1


def test_missing_optional_measurements_add_no_votes():
    engine = PostureEngine()
    engine.baseline = REF
    feature = Features(.3, .4, 0, .3)
    reasons, metrics, _ = engine.classify(feature)
    assert metrics["available_conditions"] == 4
    assert metrics["condition_count"] == 2
    assert not reasons
