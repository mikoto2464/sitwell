"""Brief landmark retention. Only genuine detections refresh the deadline.

Three groups are tracked independently: pose head points (0-10), the two
shoulders (11-12, or contour anchors) and the Face Landmarker mesh. A group that
drops out reuses its last *live* coordinates for at most ``HOLD_SECONDS``; held
points carry ``held=True`` and the frame reports which groups were held.
"""
from types import SimpleNamespace

from sitwell_desktop.posture.head import face_head, head_overlay
from sitwell_desktop.posture.landmarks import (
    POSE_HEAD_COUNT,
    POSE_LEFT_SHOULDER,
    POSE_NOSE,
    POSE_POINT_COUNT,
    POSE_RIGHT_SHOULDER,
    landmark_visible,
    shoulder_span_ok,
)
from sitwell_desktop.vision.observations import extract_body, extract_observation


def point_copy(point, held=False):
    values = {name: getattr(point, name, default) for name, default in
              (("x", .5), ("y", .5), ("z", 0.), ("visibility", 1.), ("presence", 1.))}
    for name in ("visibility", "presence"):
        if values[name] is None:
            values[name] = 1.
    return SimpleNamespace(**values, held=held)


def missing_point():
    return SimpleNamespace(x=.5, y=.5, z=0., visibility=0., presence=0., held=False)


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
        raw += [missing_point() for _ in range(max(0, POSE_POINT_COUNT-len(raw)))]
        shoulder_slice = slice(POSE_LEFT_SHOULDER, POSE_RIGHT_SHOULDER+1)
        if self.method == "upper_contour":
            body, _, display = extract_body(points, world, mask, width, height, self.method)
            shoulder_valid = bool(body and body.shoulders_visible)
            shoulder_points = display[shoulder_slice] if shoulder_valid else []
        else:
            shoulder_points = raw[shoulder_slice]
            shoulder_valid = (all(landmark_visible(p) for p in shoulder_points)
                              and shoulder_span_ok(*shoulder_points, width, height))
        head, head_age = self._group("pose_head", raw[:POSE_HEAD_COUNT], landmark_visible(raw[POSE_NOSE]), now)
        shoulders, shoulder_age = self._group("shoulders", shoulder_points, shoulder_valid, now)
        face, face_age = self._group("face", face_points or [], bool(face_head(face_points, width, height)), now)
        merged = list(raw)
        merged[:POSE_HEAD_COUNT] = head or [missing_point() for _ in range(POSE_HEAD_COUNT)]
        if not shoulder_valid or self.method == "upper_contour":
            merged[POSE_LEFT_SHOULDER:] = [missing_point() for _ in range(len(merged)-POSE_LEFT_SHOULDER)]
        if shoulders:
            merged[shoulder_slice] = shoulders
        # Do not combine stale 2D positions with current world-depth estimates.
        if head_age is not None or shoulder_age is not None:
            world = None
        features, reason, display = extract_observation(merged, world, None, width, height, face_points=face)
        held = {}
        if features is not None:
            if features.shoulders_visible:
                # Head+shoulder mode votes on pose head + shoulders only; a held
                # face mesh does not matter there and must not pause judging.
                if head_age is not None:
                    held["头部姿态点"] = head_age
                if shoulder_age is not None:
                    held["肩部"] = shoulder_age
            elif features.head_visible and face_age is not None:
                held["面部"] = face_age
        # Overlay the same face-model points in both live and retained frames.
        if face and display:
            overlay = head_overlay(display, face)
            display = overlay[:POSE_HEAD_COUNT] + list(display[POSE_HEAD_COUNT:])
        if held:
            reason = "、".join(f"{name}沿用 {age:.1f}s" for name, age in held.items())
        return features, reason, display, held
