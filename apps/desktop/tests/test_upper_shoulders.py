from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from sitwell_desktop.posture.engine import extract_features
from sitwell_desktop.vision.upper_shoulders import overlay_points, upper_shoulder_points


def fixture(height=400):
    width = 640
    mask = np.zeros((400, width), dtype=np.float32)
    cv2.ellipse(mask, (320, 120), (48, 65), 0, 0, 360, 1, -1)
    body = np.array([(295, 160), (345, 160), (345, 215), (470, 300), (500, 399),
                     (140, 399), (170, 300), (295, 215)], dtype=np.int32)
    cv2.fillPoly(mask, [body], 1)
    points = [SimpleNamespace(x=.5, y=120/height, visibility=0, presence=1) for _ in range(33)]
    for i, x in ((0, .5), (7, .43), (8, .57), (2, .47), (5, .53)):
        points[i] = SimpleNamespace(x=x, y=120/height, visibility=1, presence=1)
    # Original shoulder joints are off-image / uncertain, while upper shoulder
    # contours near the neck remain visible in the cropped fixture.
    points[11] = SimpleNamespace(x=.22, y=1.10, visibility=.1, presence=.1)
    points[12] = SimpleNamespace(x=.78, y=1.10, visibility=.1, presence=.1)
    return points, mask[:height], width, height


@pytest.mark.parametrize("height", [310, 400])
def test_visible_upper_contours_work_without_shoulder_joint_landmarks(height):
    points, mask, width, height = fixture(height)
    assert not extract_features(points, width, height)[0].shoulders_visible
    anchors, reason = upper_shoulder_points(points, mask, width, height)
    assert anchors is not None, reason
    for anchor in anchors:
        x, y = round(anchor.x * width), round(anchor.y * height)
        assert mask[y, x] == 1
        assert mask[y - 1, x] == 0
    overlay = overlay_points(points, anchors)
    assert extract_features(overlay, width, height)[0] is not None
    assert overlay[13].visibility == 0  # No artificial arm skeleton.


@pytest.mark.parametrize("kind", ["blank", "uncertain", "all_foreground", "only_head", "nan"])
def test_missing_or_unreliable_contours_are_never_invented(kind):
    points, mask, width, height = fixture()
    if kind == "blank":
        mask[:] = 0
    elif kind == "uncertain":
        mask *= .5
    elif kind == "all_foreground":
        mask[:] = 1
    elif kind == "only_head":
        mask[185:] = 0
    else:
        mask[1, 1] = np.nan
    assert upper_shoulder_points(points, mask, width, height)[0] is None


def test_upper_contours_still_have_to_be_inside_the_image():
    points, mask, width, height = fixture(240)
    assert upper_shoulder_points(points, mask, width, height)[0] is None


def test_eyes_can_supply_search_scale_when_ears_are_not_visible():
    points, mask, width, height = fixture()
    points[7].visibility = points[8].visibility = 0
    assert upper_shoulder_points(points, mask, width, height)[0] is not None


def test_no_face_cannot_become_valid_shoulder_observation():
    points, mask, width, height = fixture()
    points[0].visibility = 0
    assert upper_shoulder_points(points, mask, width, height)[0] is None
