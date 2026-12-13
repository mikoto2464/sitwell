"""Small, local contrastive posture template. No image retention or ML claims.

An explicitly captured unwanted pose is compared with the reference using
noise-normalized feature directions. Indistinguishable samples are rejected.
"""
from dataclasses import dataclass
import math
import statistics


NOISE_FLOORS = {
    "head_height": 0.015, "head_offset": 0.015, "shoulder_tilt": 0.7,
    "shoulder_span": 0.006, "head_depth": 0.035,
    "shoulder_level": 0.006, "face_scale": 0.012,
    "head_level": 0.006,
    "face_x": .003, "face_y": .003, "face_width": .003,
    "face_roll": 1., "face_pitch": .015, "face_yaw": .02,
}


def noise_estimate(samples):
    result = {}
    for name, floor in NOISE_FLOORS.items():
        values = [getattr(x, name, None) for x in samples]
        values = [v for v in values if v is not None and math.isfinite(v)]
        if values:
            center = statistics.median(values)
            result[name] = max(floor, 1.4826 * statistics.median(abs(v - center) for v in values))
    return result


@dataclass
class ContrastTemplate:
    reference: dict
    difference: dict
    noise: dict
    separation: float

    def match(self, features):
        usable = [name for name in self.difference if getattr(features, name, None) is not None]
        full_energy = sum((self.difference[n] / self.noise[n]) ** 2 for n in self.difference)
        available_energy = sum((self.difference[n] / self.noise[n]) ** 2 for n in usable)
        if not usable or available_energy < full_energy * 0.7:
            return None  # Missing informative landmarks must never mean normal.
        x = [(getattr(features, n) - self.reference[n]) / self.noise[n] for n in usable]
        direction = [self.difference[n] / self.noise[n] for n in usable]
        dot = sum(a * b for a, b in zip(x, direction))
        projection = dot / available_energy
        norm = math.sqrt(sum(v * v for v in x) * available_energy)
        alignment = dot / norm if norm > 1e-9 else 0.0
        # Reject unrelated, nearly orthogonal movements rather than labeling
        # every large movement as the captured problem posture.
        return max(0.0, min(2.0, projection)) if alignment >= 0.45 else 0.0


def fit_contrast(reference, noise, samples):
    if not samples:
        return None, "没有可用样本，请重新采集"
    measured_noise = noise_estimate(samples)
    ref, delta, scales = {}, {}, {}
    for name, floor in NOISE_FLOORS.items():
        baseline = getattr(reference, name, None)
        values = [getattr(x, name, None) for x in samples]
        values = [v for v in values if v is not None and math.isfinite(v)]
        if baseline is None or len(values) < len(samples) * 0.75:
            continue
        scale = max(floor, noise.get(name, floor), measured_noise.get(name, floor))
        difference = statistics.median(values) - baseline
        if abs(difference) / scale >= 2.0:
            ref[name], delta[name], scales[name] = baseline, difference, scale
    separation = math.sqrt(sum((delta[n] / scales[n]) ** 2 for n in delta))
    if not delta or separation < 4.0:
        return None, "两种姿态的可见差异太小，当前镜头无法可靠区分。请稍调整镜头角度后重新校准，或跳过使用基础检测。"
    return ContrastTemplate(ref, delta, scales, separation), "已记录这次漏检姿态的个人特征"
