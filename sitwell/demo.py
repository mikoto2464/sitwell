"""Explicitly synthetic frames, kept separate from camera sessions."""
import math
from types import SimpleNamespace


def demo_points(elapsed: float):
    phase = elapsed % 50
    drop = 0.0
    # Enough time for manual calibration, then a long deviation and an occlusion.
    if 14 <= phase < 36:
        drop = min(1.0, (phase - 14) / 2) * 0.13
    if 39 <= phase < 43:
        return [], "演示：模拟遮挡"
    sway = 0.002 * math.sin(elapsed * 0.7)
    slump = drop / .13
    points = [SimpleNamespace(x=0.5, y=0.5, visibility=0.0, presence=0.0) for _ in range(33)]
    coords = {
        0: (0.50 + sway, 0.27 + drop), 2: (0.48 + sway, 0.25 + drop),
        5: (0.52 + sway, 0.25 + drop), 7: (0.45, 0.28 + drop), 8: (0.55, 0.28 + drop),
        11: (0.65 - .015 * slump, 0.53 + .035 * slump),
        12: (0.35 + .015 * slump, 0.53 + .035 * slump), 13: (0.74, 0.72), 14: (0.26, 0.72),
        15: (0.67, 0.82), 16: (0.33, 0.82), 23: (0.60, 0.98), 24: (0.40, 0.98),
    }
    for index, (x, y) in coords.items():
        points[index] = SimpleNamespace(x=x, y=y, visibility=0.99, presence=0.99)
    label = "模拟持续低头" if drop else "模拟参考姿态"
    return points, "演示：" + label
