"""Frame sources for the capture loop: a webcam or a video file.

``SourceSpec`` is the picklable description passed to the capture subprocess;
``FrameReader`` opens it with OpenCV and hands out BGR frames at real-time pace:

* camera: at most ``PROCESS_HZ`` processed frames per second (as before);
* video: the file position follows the wall clock at the file's FPS (frames are
  skipped when inference is slower than the file), processing is also capped
  at ``PROCESS_HZ``; at the end the file loops (``loop=True``) or reading stops.
"""
import math
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

PROCESS_HZ = 12.0
"""Upper bound on processed frames per second (camera and video)."""
DEFAULT_VIDEO_FPS = 30.0
CAMERA_FRAME_SIZE = (640, 480)
CAMERA_MAX_FAILURES = 12
CAMERA_RETRY_SECONDS = 0.05


class SourceError(RuntimeError):
    """A source cannot be opened or stopped delivering frames (Chinese message)."""


@dataclass(frozen=True)
class SourceSpec:
    kind: Literal["camera", "video"]
    camera_index: int = 0
    path: str | None = None
    loop: bool = True

    def __post_init__(self):
        if self.kind not in ("camera", "video"):
            raise ValueError(f"Unknown source kind: {self.kind!r}")
        if self.kind == "camera" and (not isinstance(self.camera_index, int) or self.camera_index < 0):
            raise ValueError("摄像头编号必须是非负整数")
        if self.kind == "video" and not self.path:
            raise ValueError("视频来源需要文件路径")

    @classmethod
    def parse(cls, text: str) -> "SourceSpec":
        """``"0"`` / ``"camera:1"`` -> camera; anything else -> video file path.

        An empty string means camera 0; an optional ``video:`` prefix is stripped.
        """
        value = str(text).strip()
        if not value:
            return cls("camera")
        if value.isdigit():
            return cls("camera", camera_index=int(value))
        if value.lower().startswith("camera:"):
            index = value.split(":", 1)[1].strip()
            if not index.isdigit():
                raise ValueError(f"摄像头编号无效：{index or '（空）'}")
            return cls("camera", camera_index=int(index))
        if value.lower().startswith("video:"):
            value = value.split(":", 1)[1].strip()
        return cls("video", path=os.path.expanduser(value))

    def label(self) -> str:
        if self.kind == "camera":
            return f"摄像头 {self.camera_index}"
        return f"视频 {Path(self.path).name}"


def as_source(source) -> SourceSpec:
    """Accept a SourceSpec, a camera index (int) or text understood by ``SourceSpec.parse``."""
    if isinstance(source, SourceSpec):
        return source
    if isinstance(source, bool):
        raise TypeError("Source must be a SourceSpec, camera index or text")
    if isinstance(source, int):
        return SourceSpec("camera", camera_index=source)
    if isinstance(source, (str, os.PathLike)):
        return SourceSpec.parse(os.fspath(source))
    raise TypeError("Source must be a SourceSpec, camera index or text")


class FrameReader:
    """Open a ``SourceSpec`` and return BGR frames paced in real time.

    ``clock``/``sleep``/``capture_factory`` are injectable so the pacing and
    looping logic can be tested without a camera or real waiting.
    """

    def __init__(self, spec: SourceSpec, *, clock=time.monotonic, sleep=time.sleep,
                 capture_factory=None, should_stop=lambda: False):
        self.spec = spec
        self.clock = clock
        self.sleep = sleep
        self.should_stop = should_stop
        self._capture_factory = capture_factory
        self._cap = None
        self.fps = None
        self._last_return = None
        self._origin = None      # clock time of frame 0 in the current pass
        self._consumed = 0       # frames read/skipped in the current pass
        self._frames_in_pass = 0  # frames actually returned in the current pass
        self.loops = 0

    # --- opening -----------------------------------------------------------
    def opening_message(self) -> str:
        return "正在打开摄像头…" if self.spec.kind == "camera" else f"正在打开视频：{Path(self.spec.path).name}…"

    def open(self):
        import cv2
        factory = self._capture_factory or cv2.VideoCapture
        if self.spec.kind == "camera":
            backend = cv2.CAP_DSHOW if os.name == "nt" else cv2.CAP_ANY
            self._cap = factory(self.spec.camera_index, backend)
            if not self._cap.isOpened():
                raise SourceError("无法打开摄像头。请关闭占用摄像头的软件，检查 Windows 摄像头权限，或更换摄像头编号。")
            self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, CAMERA_FRAME_SIZE[0])
            self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, CAMERA_FRAME_SIZE[1])
            return
        path = Path(self.spec.path)
        if not path.is_file():
            raise SourceError(f"找不到视频文件：{path}")
        self._cap = factory(str(path), cv2.CAP_ANY)
        if not self._cap.isOpened():
            raise SourceError(f"无法打开视频文件：{path.name}。文件可能已损坏，或格式不受支持（建议使用 MP4/H.264 或 AVI/MJPG）。")
        fps = self._cap.get(cv2.CAP_PROP_FPS)
        self.fps = float(fps) if fps and math.isfinite(fps) and 0 < fps <= 240 else DEFAULT_VIDEO_FPS

    def close(self):
        if self._cap is not None:
            self._cap.release()
            self._cap = None

    # --- reading -----------------------------------------------------------
    def read(self):
        """Next frame (BGR ndarray), or ``None`` once a non-looping video ends."""
        if self._cap is None:
            raise RuntimeError("FrameReader.open() must be called first")
        if self.spec.kind == "camera":
            return self._read_camera()
        return self._read_video()

    def _wait_until(self, deadline):
        while not self.should_stop():
            remaining = deadline - self.clock()
            if remaining <= 0:
                return
            self.sleep(min(remaining, 0.05))

    def _read_camera(self):
        if self._last_return is not None:
            self._wait_until(self._last_return + 1 / PROCESS_HZ)
        failures = 0
        while not self.should_stop():
            ok, image = self._cap.read()
            if ok and image is not None:
                self._last_return = self.clock()
                return image
            failures += 1
            if failures >= CAMERA_MAX_FAILURES:
                raise SourceError("摄像头画面中断。请检查连接，再重新开始。")
            self.sleep(CAMERA_RETRY_SECONDS)
        return None

    def _read_video(self):
        if self._last_return is not None:
            self._wait_until(self._last_return + max(1 / self.fps, 1 / PROCESS_HZ))
        for _ in range(2):  # current pass, then at most one rewind
            if self._origin is None:
                self._origin = self.clock()
            # Frame k is due at origin + k/fps; never show a frame early.
            if self._consumed / self.fps > self.clock() - self._origin:
                self._wait_until(self._origin + self._consumed / self.fps)
            due = math.floor((self.clock() - self._origin) * self.fps + 1e-9)
            ok = True
            while ok and self._consumed < due:
                ok = self._cap.grab()  # real-time: drop frames we are too slow for
                self._consumed += ok
            if ok:
                ok, image = self._cap.read()
                if ok and image is not None:
                    self._consumed += 1
                    self._frames_in_pass += 1
                    self._last_return = self.clock()
                    return image
            # End of file.
            if self._frames_in_pass == 0:
                name = Path(self.spec.path).name
                raise SourceError(f"视频文件没有可读取的画面：{name}" if self.loops == 0 else f"视频无法从头重新播放：{name}")
            if not self.spec.loop or self.should_stop():
                return None
            self._rewind()
        return None  # unreachable: the second pass either returns a frame or raises

    def _rewind(self):
        import cv2
        self.loops += 1
        if not self._cap.set(cv2.CAP_PROP_POS_FRAMES, 0):
            self.close()
            self.open()
        self._origin = None
        self._consumed = 0
        self._frames_in_pass = 0
