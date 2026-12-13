"""Actual dual-model VIDEO worker, public face-only fixture then blank frames."""
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("MPLCONFIGDIR", str(ROOT / "tmp" / "mpl"))
os.environ.setdefault("MPLBACKEND", "Agg")

import cv2
import numpy as np
from mediapipe.tasks.python import BaseOptions, vision
from PySide6.QtCore import QCoreApplication, QTimer
from sitwell_desktop import __version__
from sitwell_desktop.vision.diagnostics import head_fixture_image
from sitwell_desktop.paths import model_path, face_model_path
from sitwell_desktop.vision.camera import CameraWorker


def main():
    with vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=str(face_model_path())))) as model:
        image = head_fixture_image(model, sys.argv[1])
    cv2.imwrite(str(ROOT / "tmp" / "head-only-public-fixture.png"), image)
    path = ROOT / "tmp" / "head-only-fixture.avi"
    video = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 12, (640, 480))
    assert video.isOpened()
    for frame in [image]*12 + [np.zeros_like(image)]*36:
        video.write(frame)
    video.release()
    app = QCoreApplication([])
    worker = CameraWorker(model_path(), source_file=str(path))
    frames, errors = [], []
    worker.frame_ready.connect(frames.append)
    worker.failed.connect(errors.append)
    worker.finished.connect(app.quit)
    QTimer.singleShot(30000, lambda: (errors.append("timeout"), worker.requestInterruption(), app.quit()))
    worker.start()
    app.exec()
    worker.requestInterruption()
    worker.wait(5000)
    head = sum(bool(p["features"] and p["features"].head_visible and not p["features"].shoulders_visible) for p in frames[:12])
    blank = sum(p["features"] is None for p in frames[-12:])
    retained = sum(bool(p.get("held")) for p in frames[12:])
    report = dict(scope="public face crop and blank video; not webcam/user accuracy", frames=len(frames),
                  head_only_frames=head, blank_unavailable=blank, briefly_retained_frames=retained, errors=errors,
                  passed=not errors and len(frames)==48 and head>=8 and blank==12 and retained>=4)
    output = ROOT / "output" / f"verification-v{__version__}"
    output.mkdir(parents=True, exist_ok=True)
    (output / "head-pipeline.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report))
    assert report["passed"]


if __name__ == "__main__":
    main()
