from dataclasses import replace
from types import SimpleNamespace

import pytest

from sitwell_desktop.posture.engine import PostureEngine, Settings
from sitwell_desktop.vision.demo import demo_points
from sitwell_desktop.vision.tracking import ObservationTracker


def face_points():
    face = [SimpleNamespace(x=.5, y=.3, visibility=1., presence=1.) for _ in range(478)]
    face[33].x, face[263].x = .44, .56
    face[33].y = face[263].y = .27
    return face


def observe(tracker, now, points=None, face=None, width=640):
    return tracker.observe(points or [], None, None, width, 480, face or [], now)


def full(tracker, now):
    points, _ = demo_points(0)
    return observe(tracker, now, points, face_points())


def test_missing_shoulders_reuse_exact_positions_and_current_head_until_deadline():
    tracker = ObservationTracker()
    first, _, display, held = full(tracker, 0)
    x, y = display[11].x, display[11].y
    points, _ = demo_points(0)
    points[11].visibility = 0
    points[0].y += .05
    feature, _, display, held = observe(tracker, .5, points, face_points())
    assert feature.shoulders_visible and feature.head_height != first.head_height
    assert held == {"肩部": .5}
    assert (display[11].x, display[11].y) == (x, y)
    assert display[11].held and not display[0].held
    assert observe(tracker, 1, points, face_points())[0].shoulder_span is not None
    feature, _, display, held = observe(tracker, 1.0001, points, face_points())
    assert not feature.shoulders_visible and feature.head_visible
    assert not held and all(p.visibility == 0 for p in display[11:])


def test_head_and_shoulders_both_hold_then_expire_without_refreshing_deadline():
    tracker = ObservationTracker()
    _, _, original, _ = full(tracker, 10)
    for now in (10.1, 10.5, 11):
        feature, _, display, held = observe(tracker, now)
        assert feature.shoulders_visible and feature.head_visible
        # The held face mesh does not vote in head+shoulder mode, so it is not reported.
        assert set(held) == {"头部姿态点", "肩部"}
        assert display[0].held and display[11].held
        assert (display[0].x, display[0].y) == (original[0].x, original[0].y)
    feature, _, display, held = observe(tracker, 11.001)
    assert feature is None and not held
    assert all(p.visibility == 0 for p in display)


def test_groups_have_independent_last_fresh_timestamps():
    tracker = ObservationTracker()
    full(tracker, 0)
    points, _ = demo_points(0)
    points[11].visibility = 0
    observe(tracker, .7, points, face_points())
    feature, _, _, held = observe(tracker, 1.1, points, face_points())
    assert feature.head_visible and not feature.shoulders_visible
    assert not held
    feature, _, display, held = observe(tracker, 1.5)
    assert feature.head_visible and not feature.shoulders_visible
    assert held == {"面部": pytest.approx(.4)}
    assert display[0].held
    assert observe(tracker, 2.101)[0] is None


def test_new_detection_restores_green_points_and_refreshes_deadline():
    tracker = ObservationTracker()
    full(tracker, 0)
    observe(tracker, .8)
    _, _, display, held = full(tracker, .9)
    assert not held and not display[0].held and not display[11].held
    assert observe(tracker, 1.5)[0].shoulders_visible
    assert observe(tracker, 1.901)[0] is None


def test_nothing_is_invented_before_a_real_detection():
    tracker = ObservationTracker()
    assert observe(tracker, 0)[0] is None
    assert observe(tracker, .5)[0] is None


@pytest.mark.parametrize("timestamp,width", [(1.1, 640), (.2, 800), (-.1, 640)])
def test_gap_resize_and_clock_rewind_expire_or_discard_old_positions(timestamp, width):
    tracker = ObservationTracker()
    full(tracker, 0)
    assert observe(tracker, timestamp, width=width)[0] is None


def test_new_tracker_does_not_reuse_previous_session():
    full(ObservationTracker(), 0)
    assert observe(ObservationTracker(), .1)[0] is None


def test_retained_features_pause_all_timers_and_cannot_alert_or_confirm_recovery():
    tracker = ObservationTracker()
    reference, _, _, _ = full(tracker, 0)
    policy = PostureEngine(Settings(hold_seconds=2))
    policy.baseline = reference
    bad = replace(reference, head_height=.1, head_offset=.5, shoulder_tilt=15)
    for i in range(16):
        policy.update(bad, i*.1)
    before = (policy.bad_run, policy.valid_seconds, policy.deviation_seconds)
    decision = policy.update(bad, 1.6, held=True)
    assert decision.state == "holding" and not decision.alert
    assert (policy.bad_run, policy.valid_seconds, policy.deviation_seconds) == before
    policy.update(reference, 1.7, held=True)
    assert policy.good_run == 0
    assert policy.bad_run == before[0]
    # Only the 0.1 s since the last held frame counts, not the 0.3 s since the
    # last live frame (the span covering the held frames).
    assert policy.update(bad, 1.8).bad_seconds == pytest.approx(before[0] + .1)


@pytest.mark.parametrize("stage", ["reference", "contrast"])
def test_retained_positions_are_never_used_for_calibration(stage):
    reference, _, _, _ = full(ObservationTracker(), 0)
    policy = PostureEngine()
    if stage == "reference":
        policy.begin_calibration()
    else:
        policy.baseline = reference
        policy.begin_problem_capture()
    for i in range(80):
        decision = policy.update(reference, i*.1, held=True)
    assert decision.state == "unavailable"
    assert not policy.samples and not policy.problem_samples
    if stage == "reference":
        assert policy.baseline is None
    else:
        assert policy.contrast_template is None


def test_dropped_face_alone_does_not_pause_head_and_shoulder_judging():
    tracker = ObservationTracker()
    full(tracker, 0)
    points, _ = demo_points(0)
    feature, reason, display, held = observe(tracker, .1, points, [])
    assert feature.shoulders_visible
    assert held == {}  # Face fields do not vote in head+shoulder mode.
    assert "面部" not in reason


def test_dropped_face_is_still_held_in_head_only_mode():
    tracker = ObservationTracker()
    points, _ = demo_points(0)
    points[11].visibility = 0
    observe(tracker, 0, points, face_points())
    feature, _, _, held = observe(tracker, .2, points, [])
    assert feature.head_visible and not feature.shoulders_visible
    assert held == {"面部": pytest.approx(.2)}


def test_alternating_live_and_held_frames_keep_accumulating_and_alert():
    """Regression: held frames used to clear continuity, freezing every timer."""
    tracker = ObservationTracker()
    reference, _, _, _ = full(tracker, 0)
    policy = PostureEngine(Settings(hold_seconds=5, cooldown_seconds=0))
    policy.baseline = reference
    bad = replace(reference, head_height=.1, head_offset=.5, shoulder_tilt=15)
    alerts = 0
    for i in range(201):  # 20 s of continuous deviation, every other frame held
        alerts += policy.update(bad, round(i*.1, 6), held=bool(i % 2)).alert
    # Held frames add nothing; each live frame adds the 0.1 s since the held one.
    assert policy.bad_run == pytest.approx(10, abs=.15)
    assert policy.valid_seconds == pytest.approx(10, abs=.15)
    assert alerts == 1


def test_held_frames_pause_recovery_without_resetting_it():
    tracker = ObservationTracker()
    reference, _, _, _ = full(tracker, 0)
    policy = PostureEngine(Settings(hold_seconds=5, cooldown_seconds=0))
    policy.baseline = reference
    policy._smooth = lambda feature, dt: feature
    bad = replace(reference, head_height=.1, head_offset=.5, shoulder_tilt=15)
    for i in range(31):
        policy.update(bad, round(i*.1, 6))
    for i in range(31, 37):
        policy.update(reference, round(i*.1, 6))
    assert policy.good_run == pytest.approx(.5)
    decision = policy.update(reference, 3.7, held=True)
    assert decision.state == "holding" and decision.bad_seconds == pytest.approx(3)
    assert policy.good_run == pytest.approx(.5)  # paused, not reset and not advanced
    for i in range(38, 42):
        decision = policy.update(reference, round(i*.1, 6))
    assert policy.good_run == pytest.approx(.9) and decision.bad_seconds == pytest.approx(3)
    assert policy.update(reference, 4.2).bad_seconds == 0
