"""Load, migrate and adjust posture ``Settings`` from stored preferences (Qt-free)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sitwell_desktop.posture.engine import Settings


@dataclass(frozen=True)
class SensitivityLevel:
    percent: int
    name: str
    label: str


# The four user-facing tiers. Index order matches the settings combo box.
SENSITIVITY_LEVELS: tuple[SensitivityLevel, ...] = (
    SensitivityLevel(16, "relaxed", "宽松"),
    SensitivityLevel(34, "standard", "标准"),
    SensitivityLevel(53, "sensitive", "灵敏"),
    SensitivityLevel(76, "high", "高灵敏"),
)
TRACKING_METHODS: tuple[str, ...] = ("landmarks", "upper_contour")
HOLD_RANGE = (2, 90)
COOLDOWN_RANGE = (15, 600)
_STORED_KEYS = ("hold_seconds", "cooldown_seconds", "sound", "mode", "sensitivity", "tracking_method")


def _number(value: Any, default: float, low: float, high: float) -> float:
    try:
        return min(high, max(low, float(value)))
    except (TypeError, ValueError):
        return default


def sensitivity_index(settings: Settings) -> int:
    """Index of the tier nearest to ``settings.sensitivity_percent``."""
    percent = settings.sensitivity_percent if settings.sensitivity_percent is not None else SENSITIVITY_LEVELS[-1].percent
    return min(range(len(SENSITIVITY_LEVELS)), key=lambda i: abs(SENSITIVITY_LEVELS[i].percent - percent))


def set_sensitivity(settings: Settings, index: int) -> None:
    level = SENSITIVITY_LEVELS[index]
    settings.sensitivity_percent = level.percent
    settings.sensitivity = level.name


def load_settings(saved: dict[str, Any]) -> Settings:
    """Build ``Settings`` from a stored preference dict, migrating old policies."""
    settings = Settings()
    for key in _STORED_KEYS:
        if key in saved:
            setattr(settings, key, saved[key])
    policy = saved.get("policy_version", 1)
    if policy < 2 and settings.hold_seconds == 15:
        settings.hold_seconds = 5.0
    settings.hold_seconds = _number(settings.hold_seconds, 5.0, *HOLD_RANGE)
    settings.cooldown_seconds = _number(settings.cooldown_seconds, 60.0, *COOLDOWN_RANGE)
    settings.sound = bool(settings.sound)
    if policy < 3 and settings.sensitivity == "sensitive":
        settings.sensitivity = "high"
    names = {level.name: level for level in SENSITIVITY_LEVELS}
    if settings.sensitivity not in names:
        settings.sensitivity = "high"
    if settings.tracking_method not in TRACKING_METHODS:
        settings.tracking_method = "landmarks"
    # Screen and reading modes were merged; old sessions keep their stored label.
    settings.mode = "unified"
    try:
        percent = max(1, min(100, int(saved.get("sensitivity_percent", names[settings.sensitivity].percent))))
    except (TypeError, ValueError):
        percent = SENSITIVITY_LEVELS[-1].percent
    settings.sensitivity_percent = percent
    set_sensitivity(settings, sensitivity_index(settings))
    return settings
