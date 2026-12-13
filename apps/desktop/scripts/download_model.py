"""Fetch a fixed upstream model; the application never downloads at runtime."""
from pathlib import Path
import hashlib
import json
import urllib.request
import zipfile

URL = "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task"
EXPECTED_SHA256 = "59929e1d1ee95287735ddd833b19cf4ac46d29bc7afddbbf6753c459690d574a"
ROOT = Path(__file__).resolve().parent.parent
TARGET = ROOT / "assets" / "models" / "pose_landmarker_lite.task"
FACE_URL = "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task"
FACE_SHA256 = "64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff"


def main():
    download(URL, EXPECTED_SHA256, TARGET)
    download(FACE_URL, FACE_SHA256, ROOT / "assets" / "models" / "face_landmarker.task")


def download(URL, EXPECTED_SHA256, TARGET):
    TARGET.parent.mkdir(exist_ok=True)
    if TARGET.exists() and hashlib.sha256(TARGET.read_bytes()).hexdigest() == EXPECTED_SHA256:
        print("Model already present:", TARGET)
        return
    print("Downloading official MediaPipe model:", TARGET.name)
    temporary = TARGET.with_suffix(".download")
    try:
        with urllib.request.urlopen(URL, timeout=60) as response, temporary.open("wb") as stream:
            while block := response.read(1024 * 256):
                stream.write(block)
        if temporary.stat().st_size < 1_000_000 or not zipfile.is_zipfile(temporary):
            raise RuntimeError("Downloaded file does not look like a MediaPipe task bundle.")
        if hashlib.sha256(temporary.read_bytes()).hexdigest() != EXPECTED_SHA256:
            raise RuntimeError("Model checksum differs from the tested version; refusing to replace the model.")
        temporary.replace(TARGET)
        metadata = {"url": URL, "bytes": TARGET.stat().st_size, "sha256": hashlib.sha256(TARGET.read_bytes()).hexdigest()}
        TARGET.with_suffix(".json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
        print("Model ready:", TARGET)
        print("SHA256:", metadata["sha256"])
    finally:
        temporary.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
