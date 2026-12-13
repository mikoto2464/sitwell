"""One posture-guard session: engine, camera/video/demo input, persistence.

``PostureSession`` never touches widgets. It turns input frames into
``Observation`` objects and signals; pages and dialogs render them.
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QImage

from sitwell_desktop.paths import face_model_path, model_path
from sitwell_desktop.posture.engine import Decision, Features, PostureEngine, Settings, extract_features
from sitwell_desktop.posture.head import head_overlay
from sitwell_desktop.storage import Store
from sitwell_desktop.ui.quiet import QuietPolicy
from sitwell_desktop.vision.camera import CameraProcess
from sitwell_desktop.vision.demo import demo_points
from sitwell_desktop.vision.sources import SourceSpec

log = logging.getLogger(__name__)


@dataclass
class Observation:
    """One processed input frame (or a stall tick) ready for rendering."""

    decision: Decision
    image: QImage | None = None
    points: list = field(default_factory=list)
    caption: str = ""
    held: dict[str, float] | None = None
    valid: bool = False  # Live (not held) features were measured.
    source: str = "camera"
    now: float = 0.
    latency_ms: float | None = None
    stalled: bool = False

    @property
    def demo(self) -> bool:
        return self.source == "demo"


class PostureSession(QObject):
    observed = Signal(object)           # Observation
    alert = Signal(object, object)      # alert event id (int | None), Decision
    calibration_step = Signal(str, str)  # "problem" | "contrast_ready" | "contrast_rejected", detail
    started = Signal()
    stopped = Signal()
    released = Signal()                 # Camera/video worker has exited.
    status = Signal(str, bool)          # text, sticky
    camera_failed = Signal(str)
    STALL_SECONDS = 1.5
    CHECKPOINT_SECONDS = 5.

    def __init__(self, store: Store, settings: Settings, quiet: QuietPolicy | None = None,
                 parent: QObject | None = None):
        super().__init__(parent)
        self.store = store
        self.settings = settings
        self.engine = PostureEngine(settings)
        self.quiet = quiet
        self.worker: CameraProcess | None = None
        self.active = False
        self.source = "camera"
        self.session_id: int | None = None
        self.session_start = 0.
        self.demo_start = 0.
        self.last_packet = 0.
        self.last_checkpoint = 0.
        self.last_features: Features | None = None
        self.last_decision = Decision("idle", "准备开始坐姿观察", "开启摄像头后，先完成个人校准")
        self.reference_line: float | None = None
        # Set by the calibration controller while its dialog is open.
        self.guided_calibration = False
        self.releasing = False

    # -- lifecycle -----------------------------------------------------------------
    @property
    def busy(self) -> bool:
        """Active, or still releasing the camera from a previous session."""
        return self.active or self.worker is not None

    def start(self, source: SourceSpec | None) -> bool:
        """Start a session; ``None`` means synthetic demo data."""
        if self.busy:
            return False
        demo = source is None
        if not demo and (not model_path().exists() or not face_model_path().exists()):
            self.status.emit("未找到本地模型。请先运行「安装依赖.bat」；也可以选择演示模式检查界面。", True)
            return False
        kind = "demo" if demo else source.kind
        try:
            session_id = self.store.start(kind, self.settings.mode)
        except Exception:
            log.exception("Unable to record a new session")
            self.status.emit("无法写入本地记录，守护未开启。详情见 sitwell.log。", True)
            return False
        if self.quiet is not None:
            self.quiet.resume_posture()
        self.source = kind
        self.engine = PostureEngine(self.settings)
        now = time.monotonic()
        self.session_start = self.demo_start = self.last_checkpoint = self.last_packet = now
        self.reference_line = None
        self.last_features = None
        self.session_id = session_id
        self.active = True
        self.record("start", {"demo": "演示会话（合成数据）", "video": f"视频文件会话：{source and source.label()}"}.get(kind, "真实摄像头会话"))
        if demo:
            self.status.emit("演示模式已开启：请先在弹出的框中完成校准；合成数据不会作为真实检测效果。", False)
        else:
            self.status.emit("正在启动本地模型与摄像头；请在校准框中完成姿态采集。", False)
            worker = CameraProcess(model_path(), source, self.settings.tracking_method, self)
            worker.frame_ready.connect(self._camera_frame)
            worker.status.connect(lambda text: self.status.emit(text, False))
            worker.failed.connect(self._camera_error)
            worker.finished.connect(self._worker_finished)
            self.worker = worker
            try:
                worker.start()
            except OSError:
                worker.deleteLater()
                self.worker = None
                self.started.emit()
                self._camera_error("无法启动摄像头进程，请重试。")
                return False
        self.started.emit()
        return True

    def stop(self) -> None:
        """End the session: release the camera first, then persist (errors are logged)."""
        if not self.active:
            return
        self.active = False
        if self.quiet is not None:
            self.quiet.resume_posture()
        if self.worker is not None:
            self.worker.requestInterruption()
        try:
            self.record("stop", "结束观察并释放摄像头")
            if self.session_id is not None:
                self.store.checkpoint(self.session_id, self.engine, finish=True)
            saved = True
        except Exception:
            log.exception("Unable to persist the finished session")
            saved = False
        finally:
            self.session_id = None
        self.releasing = saved and self.worker is not None
        if not saved:
            self.status.emit("本次记录保存失败（摄像头已释放）。详情见 sitwell.log。", True)
        elif self.releasing:
            self.status.emit("正在释放摄像头…", False)
        else:
            self.status.emit("本次观察已结束，记录已保存在本机。", False)
        self.stopped.emit()

    def _worker_finished(self) -> None:
        worker, self.worker = self.worker, None
        if self.active:
            self.stop()
        if worker is not None:
            worker.deleteLater()
        if self.releasing:
            self.releasing = False
            self.status.emit("已释放摄像头，可以重新开启。", False)
        self.released.emit()

    def _camera_error(self, message: str) -> None:
        self.stop()
        self.status.emit("摄像头未就绪：" + message, True)
        self.camera_failed.emit(message)

    # -- persistence ---------------------------------------------------------------
    def record(self, kind: str, detail: str) -> int | None:
        if self.session_id is None:
            return None
        return self.store.event(self.session_id, kind, detail, time.monotonic() - self.session_start)

    def checkpoint(self) -> None:
        if self.session_id is not None:
            self.store.checkpoint(self.session_id, self.engine)

    def today_summary(self) -> dict[str, int]:
        """Today's real-camera totals, including the live (unsaved) part of this session."""
        live = self.session_id if self.active and self.source == "camera" else None
        return self.store.today_camera_summary(live, self.engine)

    # -- calibration -------------------------------------------------------------------
    def reset_reference(self) -> None:
        self.engine.reset_reference()
        self.reference_line = None
        if self.source == "demo":
            self.demo_start = time.monotonic()

    def begin_capture(self, stage: str) -> bool:
        if not self.active or self.last_features is None:
            return False
        if stage == "problem":
            self.engine.begin_problem_capture()
            self.record("contrast_start", "采集错误坐姿")
        else:
            self.engine.begin_calibration()
            self.record("calibration_start", "采集「统一坐姿」参考姿态")
            if self.source == "demo":
                self.demo_start = time.monotonic()
        return True

    # -- input -------------------------------------------------------------------------
    def _camera_frame(self, packet: dict[str, Any]) -> None:
        if not self.active or self.source == "demo":
            return
        self.last_packet = time.monotonic()
        image = packet["image"]
        qimage = QImage(image.data, image.shape[1], image.shape[0], image.strides[0], QImage.Format_RGB888).copy()
        self.consume(packet["features"], packet["reason"], packet["timestamp"], packet["points"], qimage,
                     packet.get("held"), packet.get("latency_ms"))

    def consume(self, features: Features | None, reason: str, now: float, points: list,
                image: QImage | None = None, held: dict[str, float] | None = None,
                latency_ms: float | None = None) -> Decision:
        """Feed one observation to the engine and publish the result."""
        self.last_features = features
        if self.quiet is not None:
            self.quiet.update()
        decision = self.engine.update(features, now, reason, held=bool(held))
        if decision.state == "ready":
            if points:
                self.reference_line = points[0].y
            self.record("calibrated", "个人参考校准完成")
            if self.guided_calibration:
                self.engine.pause_for_contrast()
                decision = Decision("contrast_waiting", "坐直姿势已记录", "采集错误坐姿，或跳过")
                self.calibration_step.emit("problem", "")
        elif decision.state == "contrast_ready":
            self.record("contrast_calibrated", decision.detail)
            if self.guided_calibration:
                self.calibration_step.emit("contrast_ready", decision.detail)
        elif decision.state == "contrast_rejected":
            self.record("contrast_rejected", decision.detail)
            if self.guided_calibration:
                self.calibration_step.emit("contrast_rejected", decision.detail)
        if decision.alert:
            self.alert.emit(self.record("alert", " / ".join(decision.reasons)), decision)
        demo = self.source == "demo"
        caption = reason if features is None else (
            "演示：合成关键点，不代表真实检测效果" if demo else "已镜像 · 单人画面 · 原始视频不落盘")
        if decision.metrics.get("head_only"):
            caption = "仅检测头部 · 肩背未判断" + (" · 演示数据" if demo else "")
            points = head_overlay(points)
        if held:
            names = "、".join(f"{name} {age:.1f}s" for name, age in held.items())
            caption = f"橙色：沿用 {names} · 最多 1 秒 · 计时暂停"
        self.last_decision = decision
        self.observed.emit(Observation(decision, image, points, caption, held, features is not None and not held,
                                       self.source, now, latency_ms))
        return decision

    def tick_input(self, now: float) -> None:
        """Advance demo data, or pause judgement when camera frames stop arriving."""
        if not self.active:
            return
        if self.source == "demo":
            points, caption = demo_points(now - self.demo_start)
            features, reason = extract_features(points, 640, 480)
            self.consume(features, reason or caption, now, points)
        elif now - self.last_packet > self.STALL_SECONDS:
            self.last_features = None
            decision = self.engine.update(None, now, "等待新的摄像头画面；此段时间不累计")
            self.last_decision = decision
            self.observed.emit(Observation(decision, caption="等待新画面 · 暂停判断", source=self.source,
                                           now=now, stalled=True))

    def tick_checkpoint(self, now: float) -> None:
        """Persist running totals every few seconds (retries wait for the next interval)."""
        if not self.active or now - self.last_checkpoint < self.CHECKPOINT_SECONDS:
            return
        self.last_checkpoint = now
        self.checkpoint()
