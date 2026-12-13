"""Locate visible upper-shoulder contours in the model's person mask.

These are image silhouette anchors near the neck, not shifted joint estimates.
No missing or off-image body parts are extrapolated.
"""
import math
from types import SimpleNamespace

import cv2
import numpy as np

from sitwell_desktop.posture.landmarks import (
    CONTOUR_SEARCH_CONFIDENCE,
    POSE_HEAD_COUNT,
    POSE_LEFT_EAR,
    POSE_LEFT_EYE,
    POSE_LEFT_SHOULDER,
    POSE_NOSE,
    POSE_RIGHT_EAR,
    POSE_RIGHT_EYE,
    POSE_RIGHT_SHOULDER,
    landmark_visible,
)

MASK_FOREGROUND = .65
"""Segmentation probability counted as person foreground."""


def upper_shoulder_points(points, mask, width, height):
    if not points or len(points) <= POSE_RIGHT_SHOULDER or mask is None:
        return None, "未获得可用人体轮廓，请让面部和脖子两侧上肩入镜"
    nose = points[POSE_NOSE]

    def visible(p):
        return landmark_visible(p, CONTOUR_SEARCH_CONFIDENCE)

    if not landmark_visible(nose):
        return None, "面部不可见，暂停上肩检测"
    # Use visible face width only to choose search bands; anchors still come
    # from actual foreground/background transitions in the mask.
    ear_a, ear_b = points[POSE_LEFT_EAR], points[POSE_RIGHT_EAR]
    eye_a, eye_b = points[POSE_LEFT_EYE], points[POSE_RIGHT_EYE]
    if visible(ear_a) and visible(ear_b):
        face_width = math.hypot((ear_a.x - ear_b.x) * width, (ear_a.y - ear_b.y) * height)
        face_center = (ear_a.x + ear_b.x) / 2 * width
    elif visible(eye_a) and visible(eye_b):
        face_width = math.hypot((eye_a.x - eye_b.x) * width, (eye_a.y - eye_b.y) * height) * 2.5
        face_center = (eye_a.x + eye_b.x) / 2 * width
    else:
        return None, "面部定位不完整，请面向镜头"
    facial_x = [p.x * width for p in points[:POSE_HEAD_COUNT] if visible(p)]
    face_width = max(face_width, max(facial_x) - min(facial_x))
    if not width * .035 <= face_width <= width * .38:
        return None, "请调整距离，让面部与上肩清晰可见"
    probability = np.asarray(mask).squeeze()
    if probability.ndim != 2 or not np.isfinite(probability).all():
        return None, "人体轮廓无效，暂停判断"
    if probability.shape != (height, width):
        probability = cv2.resize(probability, (width, height), interpolation=cv2.INTER_LINEAR)
    foreground = (probability >= MASK_FOREGROUND).astype(np.uint8)
    foreground = cv2.morphologyEx(foreground, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    count, labels = cv2.connectedComponents(foreground, connectivity=8)
    cx, ny = round(nose.x * width), round(nose.y * height)
    if count <= 1:
        return None, "未检测到连续人体轮廓"
    anchor = labels[max(0, ny - 3):min(height, ny + 4), max(0, cx - 3):min(width, cx + 4)]
    choices = anchor[anchor > 0]
    if not choices.size:
        return None, "面部与人体轮廓不一致，暂停判断"
    component = np.bincount(choices).argmax()
    body = labels == component
    cx = round(face_center)
    top = max(2, round(ny + .25 * face_width))
    bottom = min(height - 2, round(ny + 3.5 * face_width))
    run = max(4, round(.25 * face_width))
    clearance = max(3, round(.12 * face_width))
    anchors = []
    for side in (-1, 1):
        lo, hi = sorted((round(cx + side * .80 * face_width), round(cx + side * 1.35 * face_width)))
        if lo < 2 or hi >= width - 2 or bottom - top < run + clearance:
            return None, "上肩边缘超出画面，请稍退后或向下调整镜头"
        candidates = []
        for x in range(lo, hi + 1):
            rows = np.flatnonzero(body[top:bottom, x])
            if not rows.size:
                continue
            y = top + int(rows[0])
            if y < top + clearance or y + run >= height - 1:
                continue
            if body[y:y + run, x].mean() < .85 or body[y - clearance:y, x].mean() > .15:
                continue
            candidates.append((x, y))
        if len(candidates) < max(4, (hi - lo + 1) * .45):
            return None, "上肩轮廓不清楚，请让脖子两侧露出一小段肩部上沿"
        values = np.asarray(candidates)
        if np.std(values[:, 1]) > .4 * face_width:
            return None, "上肩轮廓不稳定，暂停判断"
        # Select an observed contour pixel nearest the median, not a point
        # fabricated above the shoulder joint or beyond the image border.
        median = np.median(values, axis=0)
        x, y = min(candidates, key=lambda p: (p[0] - median[0]) ** 2 + (p[1] - median[1]) ** 2)
        anchors.append(SimpleNamespace(x=x / width, y=y / height, visibility=1.0, presence=1.0))
    return anchors, ""


def overlay_points(points, anchors):
    """Draw only the head and observed shoulder contour, not fake arm bones."""
    result = [SimpleNamespace(x=p.x, y=p.y,
                              visibility=getattr(p, "visibility", 0) if i < POSE_HEAD_COUNT else 0,
                              presence=getattr(p, "presence", 1)) for i, p in enumerate(points)]
    result[POSE_LEFT_SHOULDER], result[POSE_RIGHT_SHOULDER] = anchors
    return result
