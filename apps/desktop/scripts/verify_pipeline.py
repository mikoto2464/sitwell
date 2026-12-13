"""Exercise the actual worker/model against a public fixture, never a webcam.

Usage: python tools/verify_pipeline.py tmp/pose.jpg
The image is Google's public MediaPipe test image, not a participant study.
"""
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("MPLCONFIGDIR", str(ROOT / "tmp" / "mpl"))
os.environ.setdefault("MPLBACKEND", "Agg")

import cv2
import numpy as np
from PySide6.QtCore import QCoreApplication, QTimer
from sitwell_desktop.paths import model_path
from sitwell_desktop.vision.camera import CameraWorker


def main():
    image = cv2.imread(sys.argv[1])
    if image is None:
        raise SystemExit("Public test image not found")
    # Zoom the fixture so head and shoulders meet the documented framing rule.
    h, w = image.shape[:2]
    image = image[int(h * .20):int(h * .90), int(w * .24):int(w * .75)]
    image = cv2.resize(image, (640, 480))
    path = ROOT / "tmp" / "pipeline-fixture.avi"
    output = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 12, (640, 480))
    if not output.isOpened():
        raise RuntimeError("Unable to create the synthetic test fixture")
    for _ in range(12):
        output.write(image)
    for _ in range(36):
        output.write(np.zeros_like(image))
    output.release()
    app = QCoreApplication([])
    worker = CameraWorker(model_path(), source_file=str(path))
    frames, errors = [], []
    worker.frame_ready.connect(frames.append)
    worker.failed.connect(errors.append)
    worker.finished.connect(app.quit)
    QTimer.singleShot(30000, lambda: (errors.append("Timeout"), worker.requestInterruption(), app.quit()))
    tick = time.perf_counter()
    worker.start()
    app.exec()
    worker.requestInterruption()
    worker.wait(5000)
    valid = sum(x["features"] is not None for x in frames[:12])
    unavailable = sum(x["features"] is None for x in frames[-12:])
    retained = sum(bool(x.get("held")) for x in frames[12:])
    with_depth = sum(x["features"] is not None and x["features"].head_depth is not None for x in frames[:12])
    report = {
        "fixture": "Google public test image cropped for framing, followed by black frames; not webcam/user data",
        "frames": len(frames), "visible_fixture_features": valid,
        "black_frames_unavailable": unavailable, "errors": errors,
        "brief_missing_frames_retained": retained,
        "visible_frames_with_depth_estimate": with_depth,
        "tracking_methods": sorted(set(x["tracking_method"] for x in frames)),
        "wall_seconds": round(time.perf_counter() - tick, 3),
        "passed": not errors and len(frames) == 48 and valid >= 8 and unavailable == 12 and retained >= 4 and with_depth >= 8
                  and all(x["tracking_method"] == "landmarks" for x in frames),
    }
    (ROOT / "tmp" / "pipeline-check.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if not report["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
