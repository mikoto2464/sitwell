"""Brief landmark retention. Only genuine detections refresh the deadline."""
from types import SimpleNamespace
import math

from sitwell_desktop.posture.head import face_head, head_overlay
from sitwell_desktop.vision.observations import extract_observation, _extract_body


def point_copy(point, held=False):
    values = {name: getattr(point, name, default) for name, default in
              (("x", .5), ("y", .5), ("z", 0.), ("visibility", 1.), ("presence", 1.))}
    for name in ("visibility", "presence"):
        if values[name] is None:
            values[name] = 1.
    return SimpleNamespace(**values, held=held)


def missing_point():
    return SimpleNamespace(x=.5, y=.5, z=0., visibility=0., presence=0., held=False)


def visible(point):
    return all(math.isfinite(getattr(point, name, math.nan)) for name in ("x", "y", "visibility", "presence")) and (
        .01 <= point.x <= .99 and .01 <= point.y <= .99 and min(point.visibility, point.presence) >= .65)


class ObservationTracker:
    HOLD_SECONDS = 1.0

    def __init__(self, method="landmarks"):
        if method not in ("landmarks", "upper_contour"):
            raise ValueError("Unknown tracking method")
        self.method = method
        self.groups = {}
        self.frame_size = None
        self.previous_time = None

    def _group(self, name, points, valid, now):
        if valid:
            result = [point_copy(p) for p in points]
            self.groups[name] = (now, result)
            return result, None
        previous = self.groups.get(name)
        if previous:
            age = now-previous[0]
            if 0 <= age <= self.HOLD_SECONDS:
                return [point_copy(p, held=True) for p in previous[1]], age
            del self.groups[name]
        return [], None

    def observe(self, points, world, mask, width, height, face_points, now):
        size = (width, height)
        if self.frame_size != size or (self.previous_time is not None and now < self.previous_time):
            self.groups.clear()
        self.frame_size, self.previous_time = size, now
        raw = [point_copy(p) for p in (points or [])]
        raw += [missing_point() for _ in range(max(0, 33-len(raw)))]
        if self.method == "upper_contour":
            body, _, display = _extract_body(points, world, mask, width, height, self.method)
            shoulder_valid = bool(body and body.shoulders_visible)
            shoulder_points = display[11:13] if shoulder_valid else []
        else:
            shoulder_points = raw[11:13]
            a, b = shoulder_points
            span = math.hypot((a.x-b.x)*width, (a.y-b.y)*height)
            shoulder_valid = all(visible(p) for p in shoulder_points) and width*.10 <= span <= width*.85
        head, head_age = self._group("pose_head", raw[:11], visible(raw[0]), now)
        shoulders, shoulder_age = self._group("shoulders", shoulder_points, shoulder_valid, now)
        face, face_age = self._group("face", face_points or [], bool(face_head(face_points, width, height)), now)
        merged = list(raw)
        merged[:11] = head or [missing_point() for _ in range(11)]
        if not shoulder_valid or self.method == "upper_contour":
            merged[11:] = [missing_point() for _ in range(len(merged)-11)]
        if shoulders:
            merged[11:13] = shoulders
        # Do not combine stale 2D positions with current world-depth estimates.
        if head_age is not None or shoulder_age is not None:
            world = None
        features, reason, display = extract_observation(merged, world, None, width, height, face_points=face)
        held = {}
        if features is not None:
            if features.shoulders_visible:
                if head_age is not None:
                    held["头部姿态点"] = head_age
                if shoulder_age is not None:
                    held["肩部"] = shoulder_age
            if features.head_visible and face_age is not None:
                held["面部"] = face_age
        # Overlay the same face-model points in both live and retained frames.
        if face and display:
            overlay = head_overlay(display, face)
            display = overlay[:11] + list(display[11:])
        if held:
            reason = "、".join(f"{name}沿用 {age:.1f}s" for name, age in held.items())
        return features, reason, display, held
