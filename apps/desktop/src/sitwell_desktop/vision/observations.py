"""Keep calibrated measurement bases separate; never auto-switch per frame."""
from dataclasses import replace

from sitwell_desktop.posture.features import Features, extract_features
from sitwell_desktop.posture.head import HEAD_FIELDS, face_head, head_overlay
from sitwell_desktop.posture.landmarks import POSE_LEFT_SHOULDER, POSE_RIGHT_SHOULDER, landmark_visible

TRACKING_METHODS = ("landmarks", "upper_contour")


def extract_observation(points, world, mask, width, height, method="landmarks", face_points=None):
    """Body measurements (``method``) + head measurements -> (features, reason, display points).

    When ``face_points`` is given (always in the camera path) the six head fields
    come from the Face Landmarker only, even while shoulders are visible.
    """
    features, reason, display = extract_body(points, world, mask, width, height, method)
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


def extract_body(points, world, mask, width, height, method="landmarks"):
    """Pose-based measurements for one tracking method -> (features, reason, display points)."""
    if method == "landmarks":
        # v0.3 measurement path: no silhouette, face-width search bands or
        # generated shoulder contour points can alter the default observation.
        features, reason = extract_features(points, width, height, world_points=world)
        return features, reason, points
    if method != "upper_contour":
        raise ValueError("Unknown tracking method")
    from sitwell_desktop.vision.upper_shoulders import overlay_points, upper_shoulder_points
    anchors, reason = upper_shoulder_points(points, mask, width, height)
    if anchors is None:
        return None, reason, points
    # World depth is only meaningful when the real shoulder joints are visible.
    if not all(landmark_visible(points[i]) for i in (POSE_LEFT_SHOULDER, POSE_RIGHT_SHOULDER)):
        world = None
    display_points = overlay_points(points, anchors)
    features, reason = extract_features(display_points, width, height, world_points=world)
    return features, reason, display_points
