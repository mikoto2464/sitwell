import numpy as np
import pytest

from sitwell_desktop.posture.engine import extract_features
from sitwell_desktop.vision.camera import CaptureLoop
from sitwell_desktop.vision.demo import demo_points
from sitwell_desktop.vision.observations import extract_observation


def test_default_observation_uses_original_landmarks_without_any_contour(monkeypatch):
    import sitwell_desktop.vision.upper_shoulders as upper

    def forbidden(*args, **kwargs):
        raise AssertionError("Default path must not depend on contour extraction")

    monkeypatch.setattr(upper, "upper_shoulder_points", forbidden)
    points, _ = demo_points(0)
    expected, _ = extract_features(points, 640, 480)
    # Even a broken segmentation mask cannot disturb the original path.
    features, reason, display = extract_observation(points, None, np.full((480, 640), np.nan), 640, 480)
    assert features == expected
    assert not reason
    assert display is points


def test_missing_shoulders_switch_to_independent_head_measurements_without_invented_shoulders():
    points, _ = demo_points(0)
    points[11].visibility = .1
    features, reason, display = extract_observation(points, None, np.ones((480, 640)), 640, 480)
    assert features.head_visible
    assert not features.shoulders_visible
    assert features.shoulder_span is None
    assert reason
    assert all(p.visibility == 0 for p in display[11:])


def test_experimental_contour_requires_explicit_choice_and_valid_mask():
    points, _ = demo_points(0)
    assert extract_observation(points, None, None, 640, 480)[0] is not None
    assert extract_observation(points, None, None, 640, 480, "upper_contour")[0] is None


def test_unknown_method_cannot_silently_select_another_basis():
    with pytest.raises(ValueError):
        extract_observation([], None, None, 640, 480, "typo")


def test_capture_loop_defaults_to_landmarks_and_camera_zero():
    loop = CaptureLoop(None)
    assert loop.tracking_method == "landmarks"
    assert loop.source.kind == "camera" and loop.source.camera_index == 0
    with pytest.raises(ValueError):
        CaptureLoop(None, 0, "typo")
