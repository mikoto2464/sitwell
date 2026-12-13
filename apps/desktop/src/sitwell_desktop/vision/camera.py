"""Camera/model work stays off the Qt GUI thread."""
import os
from multiprocessing import get_context
import time
from PySide6.QtCore import QObject, QThread, QTimer, Signal
from sitwell_desktop.vision.tracking import ObservationTracker


class CameraWorker(QThread):
    frame_ready = Signal(object)
    status = Signal(str)
    failed = Signal(str)

    def __init__(self, model, camera_index: int = 0, source_file: str | None = None, tracking_method="landmarks"):
        super().__init__()
        self.model = model
        self.camera_index = camera_index
        self.source_file = source_file
        if tracking_method not in ("landmarks", "upper_contour"):
            raise ValueError("Unknown tracking method")
        self.tracking_method = tracking_method

    def run(self):
        cap = None
        landmarker = None
        face_landmarker = None
        tracker = ObservationTracker(self.tracking_method)
        try:
            from sitwell_desktop.paths import data_root, face_model_path
            os.environ.setdefault("MPLCONFIGDIR", str(data_root() / "matplotlib"))
            os.environ.setdefault("MPLBACKEND", "Agg")
            import cv2
            import mediapipe as mp
            from mediapipe.tasks import python
            from mediapipe.tasks.python import vision

            if not self.model.exists():
                raise RuntimeError("缺少姿态模型，请运行「安装依赖.bat」下载模型。")
            self.status.emit("正在加载本地姿态模型…")
            options = vision.PoseLandmarkerOptions(
                base_options=python.BaseOptions(model_asset_path=str(self.model)),
                running_mode=vision.RunningMode.VIDEO,
                num_poses=1,
                min_pose_detection_confidence=0.6,
                min_pose_presence_confidence=0.6,
                min_tracking_confidence=0.6,
                output_segmentation_masks=self.tracking_method == "upper_contour",
            )
            landmarker = vision.PoseLandmarker.create_from_options(options)
            if self.isInterruptionRequested():
                return
            face_landmarker = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(
                base_options=python.BaseOptions(model_asset_path=str(face_model_path())),
                running_mode=vision.RunningMode.VIDEO, num_faces=1,
                min_face_detection_confidence=.6, min_face_presence_confidence=.6,
                min_tracking_confidence=.6))
            if self.isInterruptionRequested():
                return
            self.status.emit("正在打开摄像头…")
            cap = cv2.VideoCapture(self.source_file if self.source_file else self.camera_index,
                                   cv2.CAP_ANY if self.source_file or os.name != "nt" else cv2.CAP_DSHOW)
            if not cap.isOpened():
                raise RuntimeError("无法打开摄像头。请关闭占用摄像头的软件，检查 Windows 摄像头权限，或更换摄像头编号。")
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
            failures = 0
            last_ms = -1
            while not self.isInterruptionRequested():
                tick = time.perf_counter()
                ok, image = cap.read()
                if not ok:
                    failures += 1
                    if self.source_file:
                        return
                    if failures >= 12:
                        raise RuntimeError("摄像头画面中断。请检查连接，再重新开始。")
                    self.msleep(50)
                    continue
                failures = 0
                image = cv2.flip(image, 1)
                h, w = image.shape[:2]
                if w > 960:
                    image = cv2.resize(image, (640, round(h * 640 / w)))
                rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
                stamp = max(last_ms + 1, int(time.monotonic() * 1000))
                last_ms = stamp
                mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
                result = landmarker.detect_for_video(mp_image, stamp)
                face_result = face_landmarker.detect_for_video(mp_image, stamp)
                points = result.pose_landmarks[0] if result.pose_landmarks else []
                world = result.pose_world_landmarks[0] if result.pose_world_landmarks else None
                mask = result.segmentation_masks[0].numpy_view() if result.segmentation_masks else None
                face_points = face_result.face_landmarks[0] if face_result.face_landmarks else []
                features, reason, points, held = tracker.observe(points, world, mask, rgb.shape[1], rgb.shape[0], face_points, time.monotonic())
                elapsed = time.perf_counter() - tick
                self.frame_ready.emit({
                    "image": rgb, "points": points, "features": features, "reason": reason,
                    "latency_ms": elapsed * 1000, "timestamp": time.monotonic(),
                    "tracking_method": self.tracking_method,
                    "held": held,
                })
                self.msleep(max(1, int((1 / 12 - elapsed) * 1000)))
        except Exception as exc:
            if not self.isInterruptionRequested():
                self.failed.emit(str(exc))
        finally:
            if cap is not None:
                cap.release()
            if landmarker is not None:
                landmarker.close()
            if face_landmarker is not None:
                face_landmarker.close()


def _capture_in_process(connection, stopping, model, camera_index, tracking_method):
    class Worker(CameraWorker):
        def isInterruptionRequested(self):
            return stopping.is_set()

    with connection:
        worker = Worker(model, camera_index, tracking_method=tracking_method)
        worker.frame_ready.connect(lambda frame: connection.send(("frame", frame)))
        worker.status.connect(lambda message: connection.send(("status", message)))
        worker.failed.connect(lambda message: connection.send(("failed", message)))
        worker.run()


class CameraProcess(QObject):
    """Isolate native camera calls so a stuck driver can be stopped safely."""

    frame_ready = Signal(object)
    status = Signal(str)
    failed = Signal(str)
    finished = Signal()
    STOP_GRACE_SECONDS = 1.2

    def __init__(self, model, camera_index, tracking_method, parent=None):
        super().__init__(parent)
        context = get_context("spawn")
        self._receive, self._send = context.Pipe(duplex=False)
        self._stopping = context.Event()
        self._deadline = None
        self._process = context.Process(target=_capture_in_process, daemon=True, args=(
            self._send, self._stopping, model, camera_index, tracking_method))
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

    def _poll(self):
        try:
            for _ in range(4):
                if self._receive.closed or not self._receive.poll():
                    break
                kind, value = self._receive.recv()
                if not self._stopping.is_set():
                    {"frame": self.frame_ready, "status": self.status, "failed": self.failed}[kind].emit(value)
        except (EOFError, OSError):
            self._receive.close()

        if self._process.is_alive():
            if self._deadline is not None and time.monotonic() >= self._deadline:
                self._process.terminate()
            return
        self._poller.stop()
        self._receive.close()
        self._process.join()
        exit_code = self._process.exitcode
        self._process.close()
        if exit_code and not self._stopping.is_set():
            self.failed.emit("摄像头进程意外退出，请重新开启守护。")
        self.finished.emit()
