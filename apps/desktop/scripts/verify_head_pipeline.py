"""Actual dual-model VIDEO capture loop: public face-only fixture then blank frames.

Usage: python scripts/verify_head_pipeline.py tmp/fixtures/portrait.jpg
(make_test_video.py downloads that public MediaPipe sample on first use.)
"""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
os.environ.setdefault("MPLCONFIGDIR", str(ROOT / "tmp" / "mpl"))
os.environ.setdefault("MPLBACKEND", "Agg")

import cv2
import numpy as np
from mediapipe.tasks.python import BaseOptions, vision

from sitwell_desktop import __version__
from sitwell_desktop.paths import face_model_path, model_path
from sitwell_desktop.vision.camera import CaptureLoop
from sitwell_desktop.vision.diagnostics import head_fixture_image
from sitwell_desktop.vision.sources import SourceSpec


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
    frames, errors = [], []

    def emit(kind, value):
        if kind == "frame":
            frames.append(value)
        elif kind == "failed":
            errors.append(value)

    # Same loop as the app's capture subprocess, run in-process; the reader
    # paces the 12 fps file in real time (~4 s).
    CaptureLoop(model_path(), SourceSpec("video", path=str(path), loop=False), emit=emit).run()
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
