"""Image-space head measurements; no shoulder or anatomical angle inference."""
import math
from types import SimpleNamespace

from sitwell_desktop.posture.landmarks import (
    FACE_EYE_OUTER_A,
    FACE_EYE_OUTER_B,
    FACE_NOSE_TIP,
    POSE_HEAD_COUNT,
    POSE_LEFT_EAR,
    POSE_LEFT_EYE,
    POSE_NOSE,
    POSE_POINT_COUNT,
    POSE_RIGHT_EAR,
    POSE_RIGHT_EYE,
    in_frame,
    landmark_visible,
)

HEAD_FIELDS = ("face_x", "face_y", "face_width", "face_roll", "face_pitch", "face_yaw")


def measure_head(nose, eye_a, eye_b, width, height, use_scores=True):
    """Nose + two eye points -> six head-only image measurements (or {}).

    ``use_scores=False`` for Face Landmarker mesh points: their per-point
    visibility/presence are not populated (``None`` or ``0.0`` depending on the
    MediaPipe version); face presence is already gated by the model's
    ``min_face_presence_confidence``.
    """
    usable = landmark_visible if use_scores else in_frame
    if not all(usable(p) for p in (nose, eye_a, eye_b)):
        return {}
    a, b = sorted((eye_a, eye_b), key=lambda p: p.x)
    dx, dy = (b.x-a.x)*width, (b.y-a.y)*height
    distance = math.hypot(dx, dy)
    if not width*.012 <= distance <= width*.70:
        return {}
    ux, uy = dx/distance, dy/distance
    nx = (nose.x-(a.x+b.x)/2)*width
    ny = (nose.y-(a.y+b.y)/2)*height
    return dict(face_x=nose.x, face_y=nose.y*height/width, face_width=distance*2.5/width,
                face_roll=math.degrees(math.atan2(dy, dx)),
                face_pitch=(-nx*uy+ny*ux)/distance, face_yaw=(nx*ux+ny*uy)/distance)


def pose_head(points, width, height):
    return (measure_head(points[POSE_NOSE], points[POSE_LEFT_EYE], points[POSE_RIGHT_EYE], width, height)
            if points and len(points) > POSE_RIGHT_EYE else {})


def face_head(points, width, height):
    return (measure_head(points[FACE_NOSE_TIP], points[FACE_EYE_OUTER_A], points[FACE_EYE_OUTER_B], width, height,
                         use_scores=False)
            if points and len(points) > FACE_EYE_OUTER_B else {})


def head_overlay(points, face_points=None):
    result = [SimpleNamespace(x=.5, y=.5, visibility=0., presence=0.) for _ in range(POSE_POINT_COUNT)]
    for i, p in enumerate((points or [])[:POSE_HEAD_COUNT]):
        result[i] = p
    if face_points:
        # Genuine detected nose and eye corners, not invented shoulder points.
        for target, source in ((POSE_NOSE, FACE_NOSE_TIP), (POSE_LEFT_EYE, FACE_EYE_OUTER_A),
                               (POSE_RIGHT_EYE, FACE_EYE_OUTER_B)):
            p = face_points[source]
            result[target] = SimpleNamespace(x=p.x, y=p.y, visibility=1., presence=1., held=getattr(p, "held", False))
        for i in (POSE_LEFT_EAR, POSE_RIGHT_EAR):
            result[i] = SimpleNamespace(x=.5, y=.5, visibility=0., presence=0.)
    return result
