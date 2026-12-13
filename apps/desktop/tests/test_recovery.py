"""Exact timer boundaries; smoothing is covered separately by engine tests."""
from dataclasses import replace

import pytest

from sitwell_desktop.posture.engine import Features, PostureEngine, Settings


REF = Features(.65, 0, 0, .30)
BAD = replace(REF, head_height=.2, head_offset=.4, shoulder_tilt=12)


def engine():
    policy = PostureEngine(Settings(hold_seconds=5, cooldown_seconds=0))
    policy.baseline = REF
    policy._smooth = lambda feature, dt: feature
    return policy


def feed(policy, feature, start, stop):
    for tick in range(round(start*10), round(stop*10)+1):
        decision = policy.update(feature, tick/10)
    return decision


def test_recovery_point_nine_seconds_retains_time_exactly_one_resets():
    policy = engine()
    feed(policy, BAD, 0, 3)
    decision = feed(policy, REF, 3.1, 4.0)
    assert decision.bad_seconds == pytest.approx(3)
    assert decision.metrics["recovery_seconds"] == pytest.approx(.9)
    assert policy.deviation_seconds == pytest.approx(3)
    decision = policy.update(REF, 4.1)
    assert decision.bad_seconds == 0
    assert policy.deviation_seconds == pytest.approx(3)  # Session totals remain.


def test_short_recovery_pauses_and_next_deviation_resumes_until_alert():
    policy = engine()
    feed(policy, BAD, 0, 3)
    decision = feed(policy, REF, 3.1, 4.0)
    assert decision.bad_seconds == pytest.approx(3)
    decision = feed(policy, BAD, 4.1, 6.2)
    assert decision.bad_seconds == pytest.approx(5.1)
    assert policy.alert_count == 1
    assert policy.deviation_seconds == pytest.approx(5.1)


def test_separate_recoveries_cannot_add_up_to_one_second():
    policy = engine()
    feed(policy, BAD, 0, 2)
    feed(policy, REF, 2.1, 2.9)
    feed(policy, BAD, 3.0, 4.0)
    decision = feed(policy, REF, 4.1, 4.9)
    assert decision.bad_seconds == pytest.approx(3)
    assert decision.metrics["recovery_seconds"] == pytest.approx(.8)


def test_occlusion_preserves_deviation_but_breaks_recovery_confirmation():
    policy = engine()
    feed(policy, BAD, 0, 3)
    feed(policy, REF, 3.1, 3.9)
    observed = policy.valid_seconds
    decision = feed(policy, None, 4.0, 20)
    assert decision.bad_seconds == pytest.approx(3)
    assert policy.valid_seconds == observed
    decision = feed(policy, REF, 20.1, 21.0)
    assert decision.bad_seconds == pytest.approx(3)
    decision = policy.update(REF, 21.1)
    assert decision.bad_seconds == 0


def test_short_recovery_or_occlusion_does_not_rearm_alert():
    policy = engine()
    feed(policy, BAD, 0, 6)
    feed(policy, REF, 6.1, 6.9)
    feed(policy, None, 7.0, 15)
    feed(policy, BAD, 15.1, 21)
    assert policy.alert_count == 1
    feed(policy, REF, 21.1, 22.1)
    assert not policy.episode_alerted
    feed(policy, BAD, 22.2, 28.2)
    assert policy.alert_count == 2


def test_explicit_new_calibration_starts_a_new_timer():
    policy = engine()
    feed(policy, BAD, 0, 3)
    policy.begin_calibration()
    assert policy.bad_run == 0
    assert policy.deviation_seconds == pytest.approx(3)
