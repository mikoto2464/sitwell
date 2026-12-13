"""Capture + inference in a separate process, results back over a Pipe.

``CaptureLoop`` is a plain (non-Qt) loop: read a frame from a ``FrameReader``,
run ``LandmarkDetector``, pass landmarks through ``ObservationTracker`` and emit
one payload per frame. ``CameraProcess`` runs it in a spawned subprocess so a
stuck camera driver can be terminated, and re-emits results as Qt signals.

Frame payload (dict), unchanged for the UI::

    image          RGB ndarray (mirrored, width <= 960)
    points         33 display landmarks (held ones have ``held=True``)
    features       posture.features.Features or None
    reason         str (why unavailable / what is held / head-only note)
    latency_ms     processing time of this frame
    timestamp      time.monotonic() seconds after processing
    tracking_method "landmarks" | "upper_contour"
    held           {group name: seconds held} (empty when everything is live)
"""
import time
from multiprocessing import get_context

from PySide6.QtCore import QObject, QTimer, Signal

from sitwell_desktop.vision.observations import TRACKING_METHODS
from sitwell_desktop.vision.sources import FrameReader, SourceSpec, as_source
from sitwell_desktop.vision.tracking import ObservationTracker

MAX_IMAGE_WIDTH = 960
RESIZED_WIDTH = 640


class MonotonicMs:
    """Strictly increasing millisecond stamps for MediaPipe VIDEO mode."""

    def __init__(self):
        self.last = None

    def __call__(self, seconds: float) -> int:
        stamp = int(seconds * 1000)
        if self.last is not None and stamp <= self.last:
            stamp = self.last + 1
        self.last = stamp
        return stamp


def _default_detector(model, tracking_method):
    from sitwell_desktop.vision.detector import LandmarkDetector
    return LandmarkDetector(model, tracking_method=tracking_method)


class CaptureLoop:
    """Read -> detect -> track -> emit, until ``should_stop()`` or the source ends.

    ``emit(kind, value)`` receives ``("status", str)``, ``("frame", dict)`` and
    ``("failed", str)``. Detector, reader factory and clock are injectable for tests.
    """

    def __init__(self, model, source: "SourceSpec | int" = 0, tracking_method="landmarks", *,
                 emit=None, should_stop=None, detector_factory=None, reader_factory=None,
                 clock=time.monotonic, sleep=time.sleep):
        if tracking_method not in TRACKING_METHODS:
            raise ValueError("Unknown tracking method")
        self.model = model
        self.source = as_source(source)
        self.tracking_method = tracking_method
        self.emit = emit or (lambda kind, value: None)
        self.should_stop = should_stop or (lambda: False)
        self.detector_factory = detector_factory or _default_detector
        self.reader_factory = reader_factory or (lambda spec: FrameReader(
            spec, clock=clock, sleep=sleep, should_stop=self.should_stop))
        self.clock = clock

    def run(self):
        import cv2
        reader = detector = None
        tracker = ObservationTracker(self.tracking_method)
        stamps = MonotonicMs()
        try:
            self.emit("status", "正在加载本地姿态模型…")
            detector = self.detector_factory(self.model, self.tracking_method)
            if self.should_stop():
                return
            reader = self.reader_factory(self.source)
            self.emit("status", reader.opening_message())
            reader.open()
            while not self.should_stop():
                image = reader.read()
                if image is None:
                    if not self.should_stop():
                        self.emit("status", f"{self.source.label()} 已播放完毕")
                    return
                tick = time.perf_counter()
                image = cv2.flip(image, 1)  # mirror, like a selfie preview
                h, w = image.shape[:2]
                if w > MAX_IMAGE_WIDTH:
                    image = cv2.resize(image, (RESIZED_WIDTH, round(h * RESIZED_WIDTH / w)))
                rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
                found = detector.detect(rgb, stamps(self.clock()))
                features, reason, points, held = tracker.observe(
                    found.points, found.world, found.mask, rgb.shape[1], rgb.shape[0], found.face_points, self.clock())
                self.emit("frame", {
                    "image": rgb, "points": points, "features": features, "reason": reason,
                    "latency_ms": (time.perf_counter() - tick) * 1000, "timestamp": self.clock(),
                    "tracking_method": self.tracking_method,
                    "held": held,
                })
        except Exception as exc:
            if not self.should_stop():
                self.emit("failed", str(exc))
        finally:
            if reader is not None:
                reader.close()
            if detector is not None:
                detector.close()


def _capture_in_process(connection, stopping, model, source, tracking_method):
    broken = []

    def send(kind, value):
        if broken:
            return
        try:
            connection.send((kind, value))
        except (BrokenPipeError, EOFError, OSError):
            broken.append(True)  # GUI side went away: stop quietly.

    with connection:
        CaptureLoop(model, source, tracking_method, emit=send,
                    should_stop=lambda: bool(broken) or stopping.is_set()).run()


class CameraProcess(QObject):
    """Isolate native camera/video calls so a stuck driver can be stopped safely.

    ``source`` is a ``SourceSpec`` or a camera index (int); text such as
    ``"camera:1"`` or a video path is also accepted (``SourceSpec.parse``).
    """

    frame_ready = Signal(object)
    status = Signal(str)
    failed = Signal(str)
    finished = Signal()
    STOP_GRACE_SECONDS = 1.2

    def __init__(self, model, source: "SourceSpec | int", tracking_method="landmarks", parent=None):
        super().__init__(parent)
        if tracking_method not in TRACKING_METHODS:
            raise ValueError("Unknown tracking method")
        self.source = as_source(source)
        self.tracking_method = tracking_method
        context = get_context("spawn")
        self._receive, self._send = context.Pipe(duplex=False)
        self._stopping = context.Event()
        self._deadline = None
        self._process = context.Process(target=_capture_in_process, daemon=True, args=(
            self._send, self._stopping, model, self.source, tracking_method))
        self._poller = QTimer(self)
        self._poller.setInterval(24)
        self._poller.timeout.connect(self._poll)

    def start(self):
        try:
            self._process.start()
        except OSError:
            self._receive.close()
            self._process.close()
            raise
        finally:
            self._send.close()
        self._poller.start()

    def requestInterruption(self):
        if self._deadline is None:
            self._stopping.set()
            self._deadline = time.monotonic() + self.STOP_GRACE_SECONDS

    def _drain(self, limit=None):
        try:
            count = 0
            while (limit is None or count < limit) and not self._receive.closed and self._receive.poll():
                kind, value = self._receive.recv()
                count += 1
                if not self._stopping.is_set():
                    {"frame": self.frame_ready, "status": self.status, "failed": self.failed}[kind].emit(value)
        except (EOFError, OSError):
            self._receive.close()

    def _poll(self):
        self._drain(limit=4)
        if self._process.is_alive():
            if self._deadline is not None and time.monotonic() >= self._deadline:
                self._process.terminate()
            return
        self._poller.stop()
        self._drain()  # e.g. the last frames of a non-looping video
        self._receive.close()
        self._process.join()
        exit_code = self._process.exitcode
        self._process.close()
        if exit_code and not self._stopping.is_set():
            what = "摄像头" if self.source.kind == "camera" else "视频"
            self.failed.emit(f"{what}进程意外退出，请重新开启守护。")
        self.finished.emit()
