from pathlib import Path
import os
import sys


def resource_root() -> Path:
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))


def data_root() -> Path:
    # Portable and writable even when the application is installed elsewhere.
    root = Path(os.environ.get("SITWELL_DATA_DIR", "")) if os.environ.get("SITWELL_DATA_DIR") else (
        Path(sys.executable).parent / "data" if getattr(sys, "frozen", False)
        else Path(__file__).resolve().parent.parent / "data"
    )
    root.mkdir(parents=True, exist_ok=True)
    return root


def model_path() -> Path:
    return resource_root() / "models" / "pose_landmarker_lite.task"


def face_model_path() -> Path:
    return resource_root() / "models" / "face_landmarker.task"
