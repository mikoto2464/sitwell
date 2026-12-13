"""Shared landmark indices, visibility thresholds and in-frame checks.

Every module that decides whether a model landmark is usable goes through these
helpers, so the posture engine, the tracker, the head measurements and the
experimental contour path agree on what "visible" means.

Coordinates are MediaPipe normalized image coordinates (0..1 in x and y).
``visibility`` / ``presence`` that a model does not report (missing attribute or
``None``, as for Face Landmarker points) count as "not reported" and do not reject
the point; a reported value must be finite and at least the confidence.
"""
import math

# --- MediaPipe Pose Landmarker (33 points) ---------------------------------
POSE_NOSE = 0
POSE_LEFT_EYE = 2       # subject's left eye (image right before mirroring)
POSE_RIGHT_EYE = 5
POSE_LEFT_EAR = 7
POSE_RIGHT_EAR = 8
POSE_LEFT_SHOULDER = 11
POSE_RIGHT_SHOULDER = 12
POSE_HEAD_COUNT = 11    # indices 0..10 are face/head points
POSE_POINT_COUNT = 33

# --- MediaPipe Face Landmarker (478-point mesh) -----------------------------
FACE_NOSE_TIP = 1
FACE_EYE_OUTER_A = 33   # outer eye corners
FACE_EYE_OUTER_B = 263

# --- Thresholds --------------------------------------------------------------
LANDMARK_CONFIDENCE = 0.65
"""Minimum visibility and presence for any landmark used in a measurement."""

CONTOUR_SEARCH_CONFIDENCE = 0.55
"""Upper-contour method only: ears/eyes used to size the mask search bands."""

FRAME_MARGIN = 0.01
"""Points within 1 % of the image border count as leaving the frame."""

SHOULDER_SPAN_MIN = 0.10
SHOULDER_SPAN_MAX = 0.85
"""Shoulder distance as a fraction of image width (too far / too close)."""


def finite_xy(point) -> bool:
    return all(math.isfinite(_number(getattr(point, name, None))) for name in ("x", "y"))


def in_frame(point, margin: float = FRAME_MARGIN) -> bool:
    return finite_xy(point) and margin <= point.x <= 1 - margin and margin <= point.y <= 1 - margin


def confident(point, confidence: float = LANDMARK_CONFIDENCE) -> bool:
    """Reported visibility/presence must be finite and >= confidence."""
    for name in ("visibility", "presence"):
        value = getattr(point, name, None)
        if value is None:
            continue
        value = _number(value)
        if not math.isfinite(value) or value < confidence:
            return False
    return True


def scores_finite(point) -> bool:
    return all(getattr(point, name, None) is None or math.isfinite(_number(getattr(point, name)))
               for name in ("visibility", "presence"))


def landmark_visible(point, confidence: float = LANDMARK_CONFIDENCE) -> bool:
    """Finite, inside the frame margin and confidently detected."""
    return in_frame(point) and confident(point, confidence)


def shoulder_span_ok(a, b, width: int, height: int) -> bool:
    span = math.hypot((a.x - b.x) * width, (a.y - b.y) * height)
    return width * SHOULDER_SPAN_MIN <= span <= width * SHOULDER_SPAN_MAX


def _number(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return math.nan
