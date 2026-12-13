"""Build a webcam-like test video with scripted posture changes (no camera needed).

A single public photo of a person (MediaPipe's sample ``portrait.jpg`` by
default, downloaded once into ``apps/desktop/tmp/fixtures/``) is placed on a
640x480 canvas and animated:

* head forward-and-down: the head region is shifted down and enlarged relative
  to the shoulders (neck band blended with ``cv2.remap``), plus a slight lean
  towards the camera (zoom): head_drop / head_vertical / face_growth change;
* sideways lean: the whole upper body is rotated around the lower centre and
  sinks a little (shoulder tilt + head offset + shoulder/head level, face roll);
* occlusion: black frames (the tracker may hold points for <= 1 s);

with small jitter and sensor noise in every frame. A sidecar ``*.json`` lists
the segments so ``verify_pipeline.py`` can report per-segment results.

This is synthetic geometry on a still photo: it checks the capture -> model ->
feature -> policy chain, NOT real-world accuracy.

Usage:
    python scripts/make_test_video.py [--image PATH] [--output tmp/test-posture.mp4] [--fps 15]
"""
import argparse
import json
import math
import sys
import urllib.request
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent  # apps/desktop
FIXTURES = ROOT / "tmp" / "fixtures"
PUBLIC_IMAGES = {
    "portrait.jpg": "https://storage.googleapis.com/mediapipe-assets/portrait.jpg",
    "pose.jpg": "https://storage.googleapis.com/mediapipe-assets/pose.jpg",
}
SIZE = (640, 480)

# (label, kind, seconds); kind: ref / ramp_down / down / ramp_up / ramp_lean / lean / ramp_back / dark
TIMELINE = (
    ("reference", "ref", 8.0),          # calibrate here
    ("lowering", "ramp_down", 2.0),
    ("head_lowered", "down", 10.0),      # expect deviation + one alert (5 s hold)
    ("raising", "ramp_up", 2.0),
    ("recovered", "ref", 5.0),           # expect recovery, no alert
    ("leaning", "ramp_lean", 2.0),
    ("side_lean", "lean", 8.0),          # expect deviation
    ("returning", "ramp_back", 2.0),
    ("upright", "ref", 3.0),
    ("occluded", "dark", 3.0),          # expect "unavailable" after <= 1 s hold
    ("final", "ref", 4.0),
)
DROP = 0.60        # head shift as a fraction of nose->shoulder distance when fully lowered
ZOOM = 0.12        # whole-body lean towards the camera when fully lowered
HEAD_GROWTH = 0.15  # extra head magnification (head pushed forward)
LEAN_DEGREES = 12.0


def public_image(name="portrait.jpg") -> Path:
    path = FIXTURES / name
    if not path.exists():
        FIXTURES.mkdir(parents=True, exist_ok=True)
        print("Downloading public MediaPipe sample image:", PUBLIC_IMAGES[name])
        with urllib.request.urlopen(PUBLIC_IMAGES[name], timeout=60) as response:
            data = response.read()
        if cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR) is None:
            raise SystemExit("Downloaded file is not an image")
        path.write_bytes(data)
    return path


def base_frame(image):
    """Fit the person into a 4:3 webcam frame with margins (shoulders ~50 % width)."""
    h, w = image.shape[:2]
    if h > w:  # portrait photo: keep the upper ~90 %, place on a wider canvas
        image = image[: int(h * .90)]
        h = image.shape[0]
    canvas_h = int(h * 1.07)
    canvas_w = max(w, int(canvas_h * 4 / 3))
    border = image[:, : max(4, w // 40)].reshape(-1, 3).mean(axis=0)
    canvas = np.empty((canvas_h, canvas_w, 3), np.uint8)
    canvas[:] = (border * .6 + 128 * .4).astype(np.uint8)  # plain wall colour
    x, y = (canvas_w - w) // 2, canvas_h - h
    canvas[y:y + h, x:x + w] = image
    return cv2.resize(canvas, SIZE, interpolation=cv2.INTER_AREA)


def landmarks(frame):
    """Nose, chin and shoulder rows of the base frame (MediaPipe IMAGE mode)."""
    import mediapipe as mp
    from mediapipe.tasks.python import BaseOptions, vision

    from sitwell_desktop.paths import face_model_path, model_path
    rgb = mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
    with vision.PoseLandmarker.create_from_options(vision.PoseLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=str(model_path())))) as pose:
        result = pose.detect(rgb)
    if not result.pose_landmarks:
        raise SystemExit("No person found in the fixture image; choose a frontal head+shoulders photo")
    p = result.pose_landmarks[0]
    with vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=str(face_model_path())))) as face_model:
        face = face_model.detect(rgb)
    w, h = SIZE
    nose_y = p[0].y * h
    shoulder_y = (p[11].y + p[12].y) / 2 * h
    chin_y = face.face_landmarks[0][152].y * h if face.face_landmarks else nose_y + .45 * (shoulder_y - nose_y)
    return {"nose_y": nose_y, "chin_y": chin_y, "shoulder_y": shoulder_y,
            "center_x": (p[11].x + p[12].x) / 2 * w}


def lower_head(frame, marks, amount):
    """Head forward-and-down relative to the shoulders.

    Everything above the chin moves down by ``amount * DROP`` of the
    nose->shoulder distance and is magnified by ``1 + amount * HEAD_GROWTH``
    around the chin (head closer to the camera); the neck band blends back to
    the unchanged shoulders.
    """
    if amount <= 0:
        return frame
    w, h = SIZE
    shift = amount * DROP * (marks["shoulder_y"] - marks["nose_y"])
    growth = amount * HEAD_GROWTH
    top, bottom = marks["chin_y"] - 10, marks["shoulder_y"] + 5
    ys = np.arange(h, dtype=np.float32)
    xs = np.arange(w, dtype=np.float32)
    weight = np.interp(ys, [top, bottom], [1, 0]).astype(np.float32)[:, None]  # 1 = head, 0 = body
    scale = 1 + growth * weight
    cx, anchor = marks["center_x"], marks["chin_y"]
    map_x = (cx + (xs[None, :] - cx) / scale).astype(np.float32)
    map_y = (anchor + (ys[:, None] - shift * weight - anchor) / scale).astype(np.float32)
    map_y = np.broadcast_to(map_y, (h, w)).copy()
    return cv2.remap(frame, map_x, map_y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


def affine(frame, angle=0.0, zoom=1.0, dx=0.0, dy=0.0, center=None):
    w, h = SIZE
    matrix = cv2.getRotationMatrix2D(center or (w / 2, h), angle, zoom)
    matrix[:, 2] += (dx, dy)
    return cv2.warpAffine(frame, matrix, SIZE, flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


def smooth(t):
    return t * t * (3 - 2 * t)


def pose_at(kind, progress):
    """(lowered 0..1, lean 0..1) for a segment kind and progress 0..1."""
    return {
        "ref": (0, 0), "down": (1, 0), "lean": (0, 1), "dark": (0, 0),
        "ramp_down": (smooth(progress), 0), "ramp_up": (1 - smooth(progress), 0),
        "ramp_lean": (0, smooth(progress)), "ramp_back": (0, 1 - smooth(progress)),
    }[kind]


def render(base, marks, kind, progress, t, rng):
    if kind == "dark":
        return np.zeros_like(base)
    lowered, lean = pose_at(kind, progress)
    frame = lower_head(base, marks, lowered)
    zoom = 1 + ZOOM * lowered
    # Breathing-like sway (sub-pixel to ~1.5 px) so frames are never identical.
    dx = 1.2 * math.sin(t * 1.3) + 30 * lean
    dy = 0.8 * math.sin(t * 0.9) + 10 * lowered + 20 * lean  # leaning sideways also sinks
    frame = affine(frame, angle=-LEAN_DEGREES * lean, zoom=zoom, dx=dx, dy=dy,
                   center=(marks["center_x"], SIZE[1]))
    noise = rng.normal(0, 2.0, frame.shape)
    return np.clip(frame.astype(np.float32) + noise, 0, 255).astype(np.uint8)


def open_writer(path, fps):
    candidates = [(path, "mp4v")] if path.suffix.lower() == ".mp4" else []
    candidates.append((path.with_suffix(".avi"), "MJPG"))
    for target, codec in candidates:
        writer = cv2.VideoWriter(str(target), cv2.VideoWriter_fourcc(*codec), fps, SIZE)
        if writer.isOpened():
            return writer, target, codec
    raise SystemExit("OpenCV cannot write MP4 (mp4v) or AVI (MJPG) here")


def build(image_path, output, fps):
    image = cv2.imread(str(image_path))
    if image is None:
        raise SystemExit(f"Cannot read image: {image_path}")
    base = base_frame(image)
    marks = landmarks(base)
    output.parent.mkdir(parents=True, exist_ok=True)
    writer, output, codec = open_writer(output, fps)
    rng = np.random.default_rng(7)
    segments, start, frame_index = [], 0.0, 0
    for label, kind, seconds in TIMELINE:
        count = round(seconds * fps)
        for i in range(count):
            writer.write(render(base, marks, kind, i / max(1, count - 1), frame_index / fps, rng))
            frame_index += 1
        segments.append({"label": label, "kind": kind, "start": round(start, 3), "end": round(start + count / fps, 3)})
        start += count / fps
    writer.release()
    cv2.imwrite(str(output.with_suffix(".reference.png")), base)
    meta = {"video": output.name, "fps": fps, "frames": frame_index, "seconds": round(start, 3), "codec": codec,
            "size": SIZE, "image": Path(image_path).name, "landmarks_px": {k: round(v, 1) for k, v in marks.items()},
            "head_drop_fraction": DROP, "zoom": ZOOM, "head_growth": HEAD_GROWTH, "lean_degrees": LEAN_DEGREES, "segments": segments,
            "note": "Synthetic warps of one public photo; not a measure of real-world accuracy."}
    output.with_suffix(".json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return output, meta


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--image", help="person photo (default: MediaPipe public portrait.jpg)")
    parser.add_argument("--output", default=str(ROOT / "tmp" / "test-posture.mp4"))
    parser.add_argument("--fps", type=float, default=15.0)
    args = parser.parse_args(argv)
    image = Path(args.image) if args.image else public_image()
    output, meta = build(image, Path(args.output), args.fps)
    print(f"Wrote {output} ({meta['frames']} frames, {meta['seconds']} s, {meta['codec']}) + {output.with_suffix('.json').name}")
    return output


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
