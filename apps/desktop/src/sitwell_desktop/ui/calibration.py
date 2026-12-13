"""Personal calibration: the two-step dialog and the controller that drives it."""
from __future__ import annotations

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import QDialog, QHBoxLayout, QProgressBar, QPushButton, QVBoxLayout, QWidget

from sitwell_desktop.posture.engine import Decision
from sitwell_desktop.ui.session import Observation, PostureSession
from sitwell_desktop.ui.theme import label
from sitwell_desktop.ui.widgets import VideoCanvas


class CalibrationDialog(QDialog):
    """Live, non-blocking modal wizard; the owner keeps receiving camera frames."""

    capture_requested = Signal()
    skip_requested = Signal()

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setWindowTitle("坐伴 · 个人校准")
        self.setWindowModality(Qt.WindowModal)
        self.setMinimumWidth(580)
        self.resize(640, 525)
        self.collecting = False
        self.completed = False
        self.stage = "reference"
        self.failure_message = ""
        self.setObjectName("canvas")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)
        self.heading = label("第一步 · 坐直", "statusTitle")
        layout.addWidget(self.heading)
        self.instructions = label("自然坐直，保持 1 秒。", "notice", True)
        layout.addWidget(self.instructions)
        self.preview = VideoCanvas()
        self.preview.setMinimumSize(450, 265)
        layout.addWidget(self.preview, 1)
        self.message = label("请让脸进入画面。", wrap=True)
        layout.addWidget(self.message)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(7)
        layout.addWidget(self.progress)
        buttons = QHBoxLayout()
        cancel = QPushButton("取消并结束")
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        buttons.addStretch()
        self.skip_button = QPushButton("跳过")
        self.skip_button.clicked.connect(self.skip_requested.emit)
        self.skip_button.hide()
        buttons.addWidget(self.skip_button)
        self.capture_button = QPushButton("等待面部入镜")
        self.capture_button.setObjectName("primary")
        self.capture_button.setEnabled(False)
        self.capture_button.clicked.connect(self.capture_requested.emit)
        buttons.addWidget(self.capture_button)
        layout.addLayout(buttons)

    def reset_reference(self) -> None:
        self.collecting = False
        self.completed = False
        self.progress.setValue(0)
        self.stage = "reference"
        self.failure_message = ""
        self.heading.setText("第一步 · 坐直")
        self.skip_button.hide()
        self.instructions.setText("自然坐直，保持 1 秒。")

    def offer_problem(self, error: str = "") -> None:
        self.stage = "problem"
        self.collecting = False
        self.failure_message = error
        self.heading.setText("第二步 · 错误坐姿（可跳过）")
        self.instructions.setText("做出平时含胸或驼背的姿势，保持 1 秒。")
        self.progress.setValue(0)
        self.message.setText("两种坐姿差异太小，请重试或跳过。" if error else "")
        self.skip_button.show()
        self.skip_button.setEnabled(True)

    def begin_collecting(self) -> None:
        self.collecting = True
        self.failure_message = ""
        self.skip_button.setEnabled(False)
        self.capture_button.setEnabled(False)
        self.message.setText("请保持不动。")

    def observe(self, observation: Observation) -> None:
        decision, valid = observation.decision, observation.valid
        if observation.stalled:
            self.preview.clear("")
        else:
            self.preview.set_frame(observation.image, observation.points, "演示数据" if observation.demo else "",
                                   observation.demo)
        if self.collecting:
            self.capture_button.setEnabled(False)
            self.capture_button.setText("采集中…")
            self.progress.setValue(round(decision.calibration_progress * 100))
            self.message.setText("请保持不动。" if valid else "请让脸回到画面。")
        else:
            self.capture_button.setEnabled(valid)
            action = "采集错误坐姿" if self.stage == "problem" else "采集坐直姿势"
            self.capture_button.setText(action if valid else "等待面部入镜")
            self.message.setText("两种坐姿差异太小，请重试或跳过。" if self.failure_message
                                 else "" if valid else "请让脸进入画面。")


class CalibrationController(QObject):
    """Opens the dialog, starts captures and ends calibration (or the guard on cancel)."""

    changed = Signal()      # Dialog opened/closed or detection (de)activated.
    completed = Signal()    # Calibration finished; detection and timing are live.
    decision = Signal(object)  # Lifecycle decision to render immediately.

    def __init__(self, session: PostureSession, parent: QWidget):
        super().__init__(parent)
        self.session = session
        self.parent_widget = parent
        self.dialog: CalibrationDialog | None = None
        session.calibration_step.connect(self._step)
        session.observed.connect(self._observed)
        session.stopped.connect(self._session_stopped)

    def open(self, context: str = "重新校准") -> None:
        session = self.session
        if not session.active:
            return
        session.reset_reference()
        if self.dialog is None:
            dialog = CalibrationDialog(self.parent_widget)
            dialog.capture_requested.connect(self.start_capture)
            dialog.skip_requested.connect(self.finish)
            dialog.finished.connect(lambda result, d=dialog: self._closed(d, result))
            self.dialog = dialog
            session.guided_calibration = True
            dialog.open()
        else:
            self.dialog.reset_reference()
        session.record("calibration_open", str(context))
        self.changed.emit()
        self.decision.emit(Decision("uncalibrated", "等待完成个人校准", "校准框中采集完成后才开始检测和计时"))

    def start_capture(self) -> None:
        dialog = self.dialog
        if dialog is None or dialog.collecting:
            return
        if self.session.begin_capture(dialog.stage):
            dialog.begin_collecting()

    def finish(self, *_) -> None:
        dialog, session = self.dialog, self.session
        if not session.active or dialog is None or session.engine.baseline is None or dialog.collecting:
            return
        session.engine.finish_calibration()
        dialog.completed = True
        dialog.accept()
        has_contrast = session.engine.contrast_template is not None
        rule = (f"头肩需 3 项、仅头部需 2 项超阈值；连续 {session.settings.recovery_seconds:g} 秒未偏离才清零偏离计时。")
        session.record("calibration_done", rule + ("已记录个人姿态对照" if has_contrast else "未记录姿态对照"))
        self.completed.emit()

    def close(self) -> None:
        if self.dialog is not None:
            self.dialog.accept()

    def _step(self, step: str, detail: str) -> None:
        dialog = self.dialog
        if dialog is None:
            return
        if step == "problem":
            dialog.offer_problem()
        elif step == "contrast_ready":
            dialog.collecting = False
            self.finish()
        elif step == "contrast_rejected":
            dialog.offer_problem(detail)

    def _observed(self, observation: Observation) -> None:
        if self.dialog is not None:
            self.dialog.observe(observation)

    def _session_stopped(self) -> None:
        self.close()

    def _closed(self, dialog: CalibrationDialog, result: int) -> None:
        dialog.deleteLater()
        if self.dialog is not dialog:
            return
        self.dialog = None
        self.session.guided_calibration = False
        if result == QDialog.Rejected and self.session.active:
            self.session.record("calibration_cancel", "取消校准，结束守护")
            self.session.engine.reset_reference()
            self.session.stop()
        self.changed.emit()
