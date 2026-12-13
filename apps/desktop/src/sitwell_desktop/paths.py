"""Filesystem locations for bundled resources and user data.

Source checkout: resources live under ``apps/desktop/`` (``assets/``, ``packaging/``)
and user data under ``apps/desktop/data/``.
PyInstaller build: resources are unpacked to ``sys._MEIPASS``; user data sits in
``data/`` next to the executable.  ``SITWELL_DATA_DIR`` overrides the data root.
"""
from pathlib import Path
import os
import sys

_FROZEN = getattr(sys, "frozen", False)
_SOURCE_ROOT = Path(__file__).resolve().parents[2]  # apps/desktop


def resource_root() -> Path:
    return Path(getattr(sys, "_MEIPASS", _SOURCE_ROOT))


def assets_root() -> Path:
    return resource_root() / "assets"


def data_root() -> Path:
    override = os.environ.get("SITWELL_DATA_DIR")
    if override:
        root = Path(override)
    elif _FROZEN:
        root = Path(sys.executable).parent / "data"
    else:
        root = _SOURCE_ROOT / "data"
    root.mkdir(parents=True, exist_ok=True)
    return root


def model_path() -> Path:
    return assets_root() / "models" / "pose_landmarker_lite.task"


def face_model_path() -> Path:
    return assets_root() / "models" / "face_landmarker.task"


def review_model_root() -> Path:
    return assets_root() / "review-model"


def help_file() -> Path:
    name = "先看这里.txt"
    return resource_root() / name if _FROZEN else _SOURCE_ROOT / "packaging" / name
