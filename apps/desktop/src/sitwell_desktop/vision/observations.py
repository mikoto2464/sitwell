"""Keep calibrated measurement bases separate; never auto-switch per frame."""
from dataclasses import replace
from sitwell_desktop.posture.engine import extract_features, Features
from sitwell_desktop.posture.head import HEAD_FIELDS, face_head, head_overlay


def extract_observation(points, world, mask, width, height, method="landmarks", face_points=None):
    features, reason, display = _extract_body(points, world, mask, width, height, method)
    if face_points is not None:
        # Real camera always uses the same independent face model for its head
        # reference, even while shoulders are visible. Never mix model bases.
        head = dict.fromkeys(HEAD_FIELDS)
        head.update(face_head(face_points, width, height))
        features = replace(features or Features(), **head)
    if features is None or not features.finite():
        return None, reason or "面部关键点不可用，暂停判断", display
    if not features.shoulders_visible:
        return features, "肩部不可见，仅检测头部", head_overlay(points, face_points)
    return features, reason, display


def _extract_body(points, world, mask, width, height, method):
    if method == "landmarks":
        # v0.3 measurement path: no silhouette, face-width search bands or
        # generated shoulder contour points can alter the default observation.
        features, reason = extract_features(points, width, height, world_points=world)
        return features, reason, points
    if method != "upper_contour":
        raise ValueError("Unknown tracking method")
    from sitwell_desktop.vision.upper_shoulders import upper_shoulder_points, overlay_points
    anchors, reason = upper_shoulder_points(points, mask, width, height)
    if anchors is None:
        return None, reason, points
    if not all(getattr(points[i], "visibility", 0) >= .65 and getattr(points[i], "presence", 1) >= .65
               and .01 <= points[i].x <= .99 and .01 <= points[i].y <= .99 for i in (11, 12)):
        world = None
    display_points = overlay_points(points, anchors)
    features, reason = extract_features(display_points, width, height, world_points=world)
    return features, reason, display_points
