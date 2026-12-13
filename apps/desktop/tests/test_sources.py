"""Frame sources and the capture loop without a camera or the real models."""
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from sitwell_desktop.vision.camera import CameraProcess, CaptureLoop, MonotonicMs
from sitwell_desktop.vision.sources import FrameReader, SourceError, SourceSpec, as_source


class FakeClock:
    def __init__(self):
        self.now = 100.0
        self.sleeps = []

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds


def write_video(path, frames, fps):
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), fps, (64, 48))
    assert writer.isOpened()
    for i in range(frames):
        writer.write(np.full((48, 64, 3), i * 20, dtype=np.uint8))
    writer.release()
    return path


def index_of(image):
    return round(float(image.mean()) / 20)


def reader(path, clock, loop=True):
    r = FrameReader(SourceSpec("video", path=str(path), loop=loop), clock=clock, sleep=clock.sleep)
    r.open()
    return r


@pytest.mark.parametrize("text,expected", [
    ("0", SourceSpec("camera", 0)), ("3", SourceSpec("camera", camera_index=3)),
    ("camera:1", SourceSpec("camera", camera_index=1)), (" CAMERA:2 ", SourceSpec("camera", camera_index=2)),
    ("", SourceSpec("camera")), ("clip.mp4", SourceSpec("video", path="clip.mp4")),
    ("video:a b.avi", SourceSpec("video", path="a b.avi")),
    (r"C:\videos\sit.mp4", SourceSpec("video", path=r"C:\videos\sit.mp4")),
])
def test_parse(text, expected):
    assert SourceSpec.parse(text) == expected


def test_labels_validation_and_coercion():
    assert SourceSpec("camera", 0).label() == "摄像头 0"
    assert SourceSpec.parse("/tmp/x/sit.mp4").label() == "视频 sit.mp4"
    assert SourceSpec.parse("x.mp4").loop
    assert as_source(2) == SourceSpec("camera", camera_index=2)
    assert as_source("camera:1").camera_index == 1
    spec = SourceSpec("video", path="a.mp4", loop=False)
    assert as_source(spec) is spec
    for bad in (lambda: SourceSpec("video"), lambda: SourceSpec("usb"), lambda: SourceSpec.parse("camera:x"),
                lambda: SourceSpec("camera", camera_index=-1)):
        with pytest.raises(ValueError):
            bad()
    with pytest.raises(TypeError):
        as_source(True)


def test_monotonic_stamps_are_strictly_increasing():
    stamps = MonotonicMs()
    assert [stamps(t) for t in (1.0, 1.0, 1.0004, 0.5, 2.0)] == [1000, 1001, 1002, 1003, 2000]


def test_video_plays_every_frame_at_file_rate_and_loops(tmp_path):
    clock = FakeClock()
    r = reader(write_video(tmp_path / "v.avi", 10, 10), clock)
    start = clock()
    times, indices = [], []
    for _ in range(25):
        indices.append(index_of(r.read()))
        times.append(clock() - start)
    r.close()
    assert indices == list(range(10)) * 2 + list(range(5))
    assert r.loops == 2
    # 10 fps file, 12 Hz processing cap -> paced at 0.1 s per frame.
    assert np.diff(times) == pytest.approx([.1] * 24)


def test_video_skips_frames_when_processing_is_slower_than_real_time(tmp_path):
    clock = FakeClock()
    r = reader(write_video(tmp_path / "v.avi", 12, 30), clock, loop=False)
    seen = []
    while (image := r.read()) is not None:
        seen.append(index_of(image))
        clock.now += .2  # 200 ms inference per frame
    assert seen == [0, 6]  # due at 0 s and 0.2 s; at 0.4 s the 12-frame clip is over
    r.close()


def test_non_looping_video_ends(tmp_path):
    clock = FakeClock()
    r = reader(write_video(tmp_path / "v.avi", 3, 12), clock, loop=False)
    assert [index_of(r.read()) for _ in range(3)] == [0, 1, 2]
    assert r.read() is None


def test_unreadable_video_files_give_chinese_errors(tmp_path):
    with pytest.raises(SourceError, match="找不到视频文件"):
        reader(tmp_path / "missing.mp4", FakeClock())
    broken = tmp_path / "broken.mp4"
    broken.write_bytes(b"not a video" * 100)
    with pytest.raises(SourceError, match="视频"):
        r = reader(broken, FakeClock())
        r.read()


class FakeDetector:
    def __init__(self):
        self.stamps = []
        self.closed = False

    def detect(self, rgb, stamp):
        self.stamps.append(stamp)
        return SimpleNamespace(points=[], world=None, mask=None, face_points=[])

    def close(self):
        self.closed = True


def test_capture_loop_keeps_mediapipe_timestamps_increasing_across_loops(tmp_path):
    clock = FakeClock()
    detector = FakeDetector()
    events = []
    path = write_video(tmp_path / "v.avi", 4, 12)
    loop = CaptureLoop(None, SourceSpec("video", path=str(path)), emit=lambda k, v: events.append((k, v)),
                       should_stop=lambda: sum(k == "frame" for k, _ in events) >= 14,
                       detector_factory=lambda model, method: detector, clock=clock, sleep=clock.sleep)
    loop.run()
    frames = [v for k, v in events if k == "frame"]
    assert len(frames) == 14 and detector.closed
    assert all(b > a for a, b in zip(detector.stamps, detector.stamps[1:]))
    assert set(frames[0]) == {"image", "points", "features", "reason", "latency_ms", "timestamp",
                              "tracking_method", "held"}
    assert frames[0]["image"].shape == (48, 64, 3) and frames[0]["features"] is None
    assert [v for k, v in events if k == "status"] == ["正在加载本地姿态模型…", "正在打开视频：v.avi…"]
    assert not [v for k, v in events if k == "failed"]


def test_capture_loop_reports_missing_video_and_end_of_file(tmp_path):
    events = []
    CaptureLoop(None, str(tmp_path / "nope.mp4"), emit=lambda k, v: events.append((k, v)),
                detector_factory=lambda *_: FakeDetector()).run()
    assert events[-1][0] == "failed" and "找不到视频文件" in events[-1][1]
    events.clear()
    clock = FakeClock()
    path = write_video(tmp_path / "v.avi", 2, 12)
    CaptureLoop(None, SourceSpec("video", path=str(path), loop=False), emit=lambda k, v: events.append((k, v)),
                detector_factory=lambda *_: FakeDetector(), clock=clock, sleep=clock.sleep).run()
    assert [k for k, _ in events].count("frame") == 2
    assert events[-1] == ("status", "视频 v.avi 已播放完毕")


def test_camera_process_accepts_index_spec_or_text():
    assert CameraProcess(None, 2, "landmarks").source == SourceSpec("camera", camera_index=2)
    spec = SourceSpec("video", path="a.mp4", loop=False)
    assert CameraProcess(None, spec, "landmarks").source is spec
    assert CameraProcess(None, "camera:1", "landmarks").source.camera_index == 1
    with pytest.raises(ValueError):
        CameraProcess(None, 0, "typo")
