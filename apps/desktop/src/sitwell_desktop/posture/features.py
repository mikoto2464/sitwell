"""Image-space posture measurements from model landmarks.

Features are relative image measurements, NOT physical cervical angles. Missing
landmarks give ``None`` fields; nothing is extrapolated. See docs/desktop/vision.md.
"""
import math
from dataclasses import asdict, dataclass, replace

from sitwell_desktop.posture.head import HEAD_FIELDS, pose_head
from sitwell_desktop.posture.landmarks import (
    LANDMARK_CONFIDENCE,
    POSE_LEFT_EAR,
    POSE_LEFT_SHOULDER,
    POSE_NOSE,
    POSE_RIGHT_EAR,
    POSE_RIGHT_SHOULDER,
    SHOULDER_SPAN_MAX,
    SHOULDER_SPAN_MIN,
    confident,
    finite_xy,
    in_frame,
    scores_finite,
)

SHOULDER_FIELDS = ("head_height", "head_offset", "shoulder_tilt", "shoulder_span")
"""Required head+shoulder fields; the four optional ones below may stay None."""
OPTIONAL_SHOULDER_FIELDS = ("head_depth", "shoulder_level", "face_scale", "head_level")


@dataclass(frozen=True)
class Features:
    # Head + shoulders (Pose Landmarker), normalized by shoulder span.
    head_height: float | None = None
    head_offset: float | None = None
    shoulder_tilt: float | None = None
    shoulder_span: float | None = None
    head_depth: float | None = None
    shoulder_level: float | None = None
    face_scale: float | None = None
    head_level: float | None = None
    # Head only (Face Landmarker in the camera path), see posture/head.py.
    face_x: float | None = None
    face_y: float | None = None
    face_width: float | None = None
    face_roll: float | None = None
    face_pitch: float | None = None
    face_yaw: float | None = None

    @property
    def shoulders_visible(self):
        return all(getattr(self, n) is not None for n in SHOULDER_FIELDS) and self.shoulder_span > .03

    @property
    def head_visible(self):
        return all(getattr(self, n) is not None for n in HEAD_FIELDS) and self.face_width >= .03

    def finite(self) -> bool:
        return all(math.isfinite(v) for v in asdict(self).values() if v is not None) and (self.shoulders_visible or self.head_visible)


def extract_shoulder_features(points, width: int, height: int, confidence: float = LANDMARK_CONFIDENCE,
                              world_points=None) -> tuple[Features | None, str]:
    """Only measure a visible nose and two shoulders; never infer missing data."""
    if not points or len(points) <= POSE_RIGHT_SHOULDER:
        return None, "未找到可用的人体关键点"
    selected = [points[i] for i in (POSE_NOSE, POSE_LEFT_SHOULDER, POSE_RIGHT_SHOULDER)]
    for p in selected:
        if not (finite_xy(p) and scores_finite(p)):
            return None, "关键点数据无效"
        if not in_frame(p):
            return None, "请让头部和双肩完整进入画面"
        if not confident(p, confidence):
            return None, "头部或肩部被遮挡，暂停判断"
    nose = selected[0]
    a, b = sorted(selected[1:], key=lambda p: p.x)
    dx, dy = (b.x - a.x) * width, (b.y - a.y) * height
    span = math.hypot(dx, dy)
    if span < width * SHOULDER_SPAN_MIN or span > width * SHOULDER_SPAN_MAX:
        return None, "请调整距离，让双肩清楚可见"
    if (a.y + b.y) / 2 <= nose.y:
        return None, "请调整镜头，让头部位于肩部上方"
    features = Features(
        head_height=((a.y + b.y) / 2 - nose.y) * height / span,
        head_offset=(nose.x - (a.x + b.x) / 2) * width / span,
        shoulder_tilt=math.degrees(math.atan2(dy, dx)),
        shoulder_span=span / width,
        head_depth=_head_depth(world_points),
        shoulder_level=(a.y + b.y) / 2 * height / width,
        face_scale=_ear_scale(points, width, height, span, confidence),
        head_level=nose.y * height / width,
    )
    return (features, "") if features.finite() else (None, "关键点数据无效")


def _head_depth(world_points):
    """Nose depth in front of the shoulder midpoint / 3D shoulder width (estimate)."""
    if not world_points or len(world_points) <= POSE_RIGHT_SHOULDER:
        return None
    n, l, r = (world_points[i] for i in (POSE_NOSE, POSE_LEFT_SHOULDER, POSE_RIGHT_SHOULDER))
    coords = [getattr(p, axis, math.nan) for p in (n, l, r) for axis in ("x", "y", "z")]
    if not all(v is not None and math.isfinite(v) for v in coords):
        return None
    world_span = math.sqrt(sum((getattr(l, axis) - getattr(r, axis)) ** 2 for axis in ("x", "y", "z")))
    return ((l.z + r.z) / 2 - n.z) / world_span if world_span > 0.05 else None


def _ear_scale(points, width, height, span, confidence):
    """Ear-to-ear distance / shoulder span; None unless both ears are visible."""
    if len(points) <= POSE_RIGHT_EAR:
        return None
    ears = [points[i] for i in (POSE_LEFT_EAR, POSE_RIGHT_EAR)]
    # Ears may sit at the border; only finiteness and confidence are required.
    if not all(finite_xy(p) and getattr(p, "visibility", None) is not None and confident(p, confidence) for p in ears):
        return None
    face_span = math.hypot((ears[0].x - ears[1].x) * width, (ears[0].y - ears[1].y) * height)
    return face_span / span if face_span > width * 0.02 else None


def extract_features(points, width, height, confidence=LANDMARK_CONFIDENCE, world_points=None):
    """Pose landmarks -> Features (shoulder group + pose-based head group)."""
    body, reason = extract_shoulder_features(points, width, height, confidence, world_points)
    head = pose_head(points, width, height)
    features = replace(body or Features(), **head)
    if features.finite():
        return features, "" if features.shoulders_visible else "肩部不可见，仅检测头部"
    return None, reason

