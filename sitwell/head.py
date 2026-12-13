"""Image-space head measurements; no shoulder or anatomical angle inference."""
import math
from types import SimpleNamespace

HEAD_FIELDS = ("face_x", "face_y", "face_width", "face_roll", "face_pitch", "face_yaw")


def measure_head(nose, eye_a, eye_b, width, height):
    for p in (nose, eye_a, eye_b):
        if not all(math.isfinite(getattr(p, k, math.nan)) for k in ("x", "y")):
            return {}
        if not (.01 <= p.x <= .99 and .01 <= p.y <= .99):
            return {}
        for k in ("visibility", "presence"):
            value = getattr(p, k, None)
            if value is not None and (not math.isfinite(value) or value < .65):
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
    return measure_head(points[0], points[2], points[5], width, height) if points and len(points)>5 else {}


def face_head(points, width, height):
    return measure_head(points[1], points[33], points[263], width, height) if points and len(points)>263 else {}


def head_overlay(points, face_points=None):
    result = [SimpleNamespace(x=.5, y=.5, visibility=0., presence=0.) for _ in range(33)]
    for i, p in enumerate((points or [])[:11]):
        result[i] = p
    if face_points:
        # Genuine detected nose and eye corners, not invented shoulder points.
        for target, source in ((0, 1), (2, 33), (5, 263)):
            p = face_points[source]
            result[target] = SimpleNamespace(x=p.x, y=p.y, visibility=1., presence=1., held=getattr(p, "held", False))
        for i in (7, 8):
            result[i] = SimpleNamespace(x=.5, y=.5, visibility=0., presence=0.)
    return result
