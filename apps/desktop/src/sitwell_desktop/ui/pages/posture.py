"""Posture companion page: coaching card, guard controls, live details and settings."""
from __future__ import annotations

import time
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMenu,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from sitwell_desktop.posture.engine import Decision, Settings
from sitwell_desktop.settings import COOLDOWN_RANGE, HOLD_RANGE, SENSITIVITY_LEVELS, sensitivity_index, set_sensitivity
from sitwell_desktop.ui.format import METRIC_ROWS, duration, metric_rows
from sitwell_desktop.ui.session import Observation, PostureSession
from sitwell_desktop.ui.theme import (
    INK,
    LAMP_ALERT,
    LAMP_DEVIATING,
    LAMP_IDLE,
    LAMP_OK,
    TEAL,
    WARN_TEXT,
    card,
    label,
    repolish,
    reserve_text,
    section_layout,
)
from sitwell_desktop.ui.widgets import Sparkline, VideoCanvas
from sitwell_desktop.vision.sources import SourceSpec
from sitwell_desktop.wellbeing import AdvicePresenter, posture_advice

SOURCE_CAMERA, SOURCE_DEMO, SOURCE_VIDEO = range(3)
LIFECYCLE_STATES = ("uncalibrated", "calibrating", "contrast_waiting", "learning")


class PosturePage(QWidget):
    toggle_requested = Signal()
    calibrate_requested = Signal()
    pause_requested = Signal(object)   # minutes (int) or None for "until resumed"
    resume_requested = Signal()
    preferences_changed = Signal()
    tracking_method_changed = Signal(str)
    overview_changed = Signal(str)     # One-line status for the home card.

    def __init__(self, session: PostureSession, settings: Settings, feedback_panel: QWidget):
        super().__init__()
        self.session = session
        self.settings = settings
        self.video_path: str | None = None
        self.advice_presenter = AdvicePresenter()
        self.coach_lifecycle: tuple[bool, bool] | None = None
        self.last_trace = 0.
        self._paused = False
        outer = section_layout(self, "坐姿陪伴")
        self.source_badge = label("摄像头未开启", "badge")
        reserve_text(self.source_badge, line_height=38)
        outer.addWidget(self.source_badge, alignment=Qt.AlignRight)
        outer.addWidget(self._coach_card())
        self.details_toggle = QPushButton("查看摄像头预览与检测详情")
        self.details_toggle.setCheckable(True)
        outer.addWidget(self.details_toggle, alignment=Qt.AlignLeft)
        self.details_panel = self._details_panel()
        self.details_panel.hide()
        self.details_toggle.toggled.connect(self._toggle_details)
        outer.addWidget(self.details_panel)
        self.settings_button = QPushButton("坐姿设置")
        self.settings_button.setCheckable(True)
        outer.addWidget(self.settings_button, alignment=Qt.AlignLeft)
        self.preferences_panel = self._preferences_panel()
        self.preferences_panel.hide()
        self.settings_button.toggled.connect(self.preferences_panel.setVisible)
        self.settings_button.toggled.connect(
            lambda checked: QTimer.singleShot(0, self, lambda: self._ensure_visible(self.preferences_panel)) if checked else None)
        outer.addWidget(self.preferences_panel)
        outer.addWidget(feedback_panel)
        outer.addStretch(1)

    # -- construction ------------------------------------------------------------------
    def _coach_card(self) -> QWidget:
        hero, col = card("coachCard")
        row = QHBoxLayout()
        row.addWidget(label("POSTURE COMPANION  /  坐姿陪伴", "eyebrow"))
        row.addStretch()
        self.coach_status = label("按自己的节奏来", "badge")
        row.addWidget(self.coach_status)
        col.addLayout(row)
        self.advice_title = label("先找到舒服的支撑", "adviceTitle", True)
        reserve_text(self.advice_title, line_height=38)
        headline = QHBoxLayout()
        self.posture_lamp = label("")
        self.posture_lamp.setFixedSize(14, 14)
        headline.addWidget(self.posture_lamp)
        headline.addWidget(self.advice_title, 1)
        col.addLayout(headline)
        self.advice_body = label("不必一直绷直身体，先让座椅和桌面帮你分担。", "muted", True)
        reserve_text(self.advice_body, lines=2, line_height=20)
        col.addWidget(self.advice_body)
        self.advice_steps: list[QLabel] = []
        self.advice_numbers: list[QLabel] = []
        for i in range(3):
            step = QHBoxLayout()
            number = label(f"0{i + 1}", "stepNumber")
            number.setFixedWidth(30)
            step.addWidget(number)
            text = label("", wrap=True)
            reserve_text(text)
            reserve_text(number)
            step.addWidget(text, 1)
            self.advice_steps.append(text)
            self.advice_numbers.append(number)
            col.addLayout(step)
        col.addStretch()
        self.coach_scope = label("", "muted", True)
        reserve_text(self.coach_scope, line_height=20)
        col.addWidget(self.coach_scope)
        controls = QHBoxLayout()
        self.start_button = QPushButton("开始坐姿守护")
        self.start_button.setObjectName("primary")
        self.start_button.clicked.connect(self.toggle_requested.emit)
        controls.addWidget(self.start_button)
        self.calibrate_button = QPushButton("重新校准")
        self.calibrate_button.setEnabled(False)
        self.calibrate_button.clicked.connect(self.calibrate_requested.emit)
        controls.addWidget(self.calibrate_button)
        controls.addStretch()
        col.addLayout(controls)
        tools = QHBoxLayout()
        self.snooze_button = QPushButton("暂停提醒")
        self.snooze_button.clicked.connect(self._snooze_clicked)
        self.snooze_button.setEnabled(False)
        tools.addWidget(self.snooze_button)
        tools.addStretch()
        col.addLayout(tools)
        return hero

    def _details_panel(self) -> QWidget:
        panel, detail = card()
        controls = QHBoxLayout()
        self.source_combo = QComboBox()
        self.source_combo.addItems(["真实摄像头", "演示模式（合成数据）"])
        controls.addWidget(self.source_combo)
        self.camera_spin = QSpinBox()
        self.camera_spin.setRange(0, 9)
        self.camera_spin.setPrefix("摄像头 ")
        controls.addWidget(self.camera_spin)
        self.video_button = QPushButton("视频文件…")
        self.video_button.setToolTip("用本地视频文件代替摄像头，记录标为“视频文件”，不计入真实摄像头统计。")
        self.video_button.clicked.connect(self._choose_video)
        controls.addWidget(self.video_button)
        self.source_combo.currentIndexChanged.connect(lambda *_: self._sync_source_controls())
        self.fps_label = label("等待输入", "muted")
        reserve_text(self.fps_label, line_height=20)
        controls.addWidget(self.fps_label)
        controls.addStretch()
        detail.addLayout(controls)
        row = QHBoxLayout()
        self.video = VideoCanvas()
        self.video.setMinimumSize(320, 205)
        row.addWidget(self.video, 5)
        readings = QVBoxLayout()
        self.state_title = label("", "cardTitle", True)
        self.state_detail = label("", "muted", True)
        reserve_text(self.state_title, lines=2, line_height=24)
        reserve_text(self.state_detail, lines=5, line_height=20)
        readings.addWidget(self.state_title)
        readings.addWidget(self.state_detail)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(6)
        readings.addWidget(self.progress)
        self.progress_text = label("", "muted", True)
        reserve_text(self.progress_text, lines=2, line_height=20)
        readings.addWidget(self.progress_text)
        self.measure_names: list[QLabel] = []
        self.measure_labels: list[QLabel] = []
        grid = QGridLayout()
        for i in range(METRIC_ROWS):
            # Fixed heights: CJK fallback fonts must not change the panel height.
            name, value = label("", "muted"), label("—")
            reserve_text(name, line_height=20)
            reserve_text(value, line_height=20)
            value.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            grid.addWidget(name, i, 0)
            grid.addWidget(value, i, 1, alignment=Qt.AlignRight)
            self.measure_names.append(name)
            self.measure_labels.append(value)
        readings.addLayout(grid)
        self.threshold_text = label("", "muted", True)
        self.contrast_text = label("", "muted", True)
        reserve_text(self.threshold_text, lines=2, line_height=20)
        reserve_text(self.contrast_text, lines=2, line_height=20)
        readings.addWidget(self.threshold_text)
        readings.addWidget(self.contrast_text)
        row.addLayout(readings, 5)
        detail.addLayout(row)
        self.tracking_caption = label("", "muted")
        reserve_text(self.tracking_caption, line_height=20)
        detail.addWidget(self.tracking_caption)
        self.sparkline = Sparkline()
        detail.addWidget(self.sparkline)
        stats = QHBoxLayout()
        self.stat_values: list[QLabel] = []
        for title in ("有效观察", "偏离累计", "本次提醒"):
            stats.addWidget(label(title, "muted"))
            value = label("0")
            reserve_text(value, line_height=20)
            self.stat_values.append(value)
            stats.addWidget(value)
        detail.addLayout(stats)
        return panel

    def _preferences_panel(self) -> QWidget:
        box, col = card()
        col.addWidget(label("坐姿设置", "cardTitle"))
        self.hold_spin, self.cooldown_spin = QSpinBox(), QSpinBox()
        for title, spin, (minimum, maximum), value in (
            ("偏离累计多久后提醒", self.hold_spin, HOLD_RANGE, self.settings.hold_seconds),
            ("两次提醒的最小间隔", self.cooldown_spin, COOLDOWN_RANGE, self.settings.cooldown_seconds),
        ):
            row = QHBoxLayout()
            row.addWidget(label(title))
            row.addStretch()
            spin.setRange(minimum, maximum)
            spin.setValue(int(value))
            spin.setSuffix(" 秒")
            spin.setFixedWidth(130)
            spin.valueChanged.connect(lambda *_: self.preferences_changed.emit())
            row.addWidget(spin)
            col.addLayout(row)
        row = QHBoxLayout()
        row.addWidget(label("偏离检测灵敏度"))
        row.addStretch()
        self.sensitivity_combo = QComboBox()
        self.sensitivity_combo.addItems([level.label for level in SENSITIVITY_LEVELS])
        self.sensitivity_combo.setCurrentIndex(sensitivity_index(self.settings))
        self.sensitivity_combo.currentIndexChanged.connect(lambda *_: self.preferences_changed.emit())
        row.addWidget(self.sensitivity_combo)
        col.addLayout(row)
        row = QHBoxLayout()
        row.addWidget(label("肩部定位方式"))
        row.addStretch()
        self.tracking_combo = QComboBox()
        self.tracking_combo.addItems(["v0.3 关键点（默认）", "上肩轮廓（实验）"])
        self.tracking_combo.setCurrentIndex(self._tracking_index())
        self.tracking_combo.currentIndexChanged.connect(
            lambda index: self.tracking_method_changed.emit("landmarks" if index == 0 else "upper_contour"))
        row.addWidget(self.tracking_combo)
        col.addLayout(row)
        return box

    # -- input selection -------------------------------------------------------------
    def selected_source(self) -> SourceSpec | None:
        """The chosen input; ``None`` means synthetic demo data."""
        index = self.source_combo.currentIndex()
        if index == SOURCE_DEMO:
            return None
        if index == SOURCE_VIDEO and self.video_path:
            return SourceSpec(kind="video", path=self.video_path)
        return SourceSpec(kind="camera", camera_index=self.camera_spin.value())

    def select_source(self, source: SourceSpec | None) -> None:
        if source is None:
            self.source_combo.setCurrentIndex(SOURCE_DEMO)
        elif source.kind == "video":
            self._set_video(str(source.path))
        else:
            self.camera_spin.setValue(source.camera_index)
            self.source_combo.setCurrentIndex(SOURCE_CAMERA)

    def _set_video(self, path: str) -> None:
        self.video_path = path
        text = f"视频文件：{Path(path).name}"
        if self.source_combo.count() <= SOURCE_VIDEO:
            self.source_combo.addItem(text)
        else:
            self.source_combo.setItemText(SOURCE_VIDEO, text)
        self.source_combo.setCurrentIndex(SOURCE_VIDEO)

    def _choose_video(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "选择视频文件", self.video_path or "",
                                              "视频 (*.mp4 *.avi *.mov *.mkv *.webm);;所有文件 (*)")
        if path:
            self._set_video(path)

    def _sync_source_controls(self) -> None:
        free = not self.session.busy
        index = self.source_combo.currentIndex()
        self.source_combo.setEnabled(free)
        self.camera_spin.setEnabled(free and index == SOURCE_CAMERA)
        self.video_button.setEnabled(free)

    def sync_controls(self, calibrated: bool, paused: bool) -> None:
        session = self.session
        self.start_button.setText("结束守护" if session.active else "开始坐姿守护")
        # While a stopped session is still releasing the camera, nothing can start.
        self.start_button.setEnabled(session.active or session.worker is None)
        self.calibrate_button.setEnabled(session.active)
        self.snooze_button.setEnabled(session.active and calibrated)
        self._paused = paused
        self.snooze_button.setText("恢复提醒" if paused else "暂停提醒")
        self.tracking_combo.setEnabled(not session.busy)
        self._sync_source_controls()

    def _snooze_clicked(self) -> None:
        if self._paused:
            self.resume_requested.emit()
            return
        menu = QMenu(self)
        direct = menu.addAction("直接暂停")
        timed = menu.addAction("定时恢复…")
        selected = menu.exec(self.snooze_button.mapToGlobal(self.snooze_button.rect().bottomLeft()))
        if selected == direct:
            self.pause_requested.emit(None)
        elif selected == timed:
            minutes, ok = QInputDialog.getInt(self, "暂停提醒", "多少分钟后自动开启", 5, 1, 180)
            if ok:
                self.pause_requested.emit(minutes)

    # -- settings ----------------------------------------------------------------------
    def read_preferences(self, settings: Settings) -> None:
        settings.hold_seconds = self.hold_spin.value()
        settings.cooldown_seconds = self.cooldown_spin.value()
        set_sensitivity(settings, self.sensitivity_combo.currentIndex())

    def _tracking_index(self) -> int:
        return 0 if self.settings.tracking_method == "landmarks" else 1

    def revert_tracking_choice(self) -> None:
        self.tracking_combo.blockSignals(True)
        self.tracking_combo.setCurrentIndex(self._tracking_index())
        self.tracking_combo.blockSignals(False)

    def show_tracking_switched(self) -> None:
        self.tracking_caption.setText("●  v0.3 关键点定位" if self._tracking_index() == 0 else "●  实验：上肩轮廓定位")
        self.video.clear("定位方式已切换，重新开启守护后校准")

    # -- session lifecycle -------------------------------------------------------------
    def _set_badge(self, text: str, demo: bool = False) -> None:
        self.source_badge.setText(text)
        name = "demoBadge" if demo else "badge"
        if self.source_badge.objectName() != name:
            self.source_badge.setObjectName(name)
            repolish(self.source_badge)

    def show_demo_selected(self) -> None:
        self._set_badge("演示已选 · 点击开始", demo=True)

    def on_started(self) -> None:
        self.sparkline.reset()
        self.last_trace = 0.
        source = self.session.source
        self._set_badge({"demo": "演示数据 · 非真实检测", "video": "视频文件 · 启动中"}.get(source, "摄像头 · 启动中"),
                        demo=source == "demo")

    def on_stopped(self) -> None:
        self._set_badge("本次已结束")
        self.video.clear("观察已结束 · 摄像头已请求关闭")
        self.fps_label.setText("已停止")
        self.render_decision(Decision("idle", "这一段，辛苦了", "记录已保留；再次开启时请重新校准"))

    def on_camera_failed(self) -> None:
        self.video.clear("摄像头不可用 · 可切换到演示模式")

    def show_observation(self, observation: Observation) -> None:
        decision = observation.decision
        if observation.stalled:
            self.video.clear(observation.caption)
            self.render_decision(decision)
            return
        self.video.set_frame(observation.image, observation.points, observation.caption, observation.demo,
                             self.session.reference_line)
        self.render_decision(decision)
        if observation.now - self.last_trace >= 1.0:
            self.sparkline.append(decision.severity if decision.calibrated and observation.valid else None)
            self.last_trace = observation.now
        if observation.demo:
            self.fps_label.setText("合成数据 / 10 FPS")
            return
        if observation.latency_ms is not None:
            self.fps_label.setText(f"处理 {observation.latency_ms:.0f} ms / 帧")
        prefix = "视频文件" if observation.source == "video" else "摄像头"
        if observation.held:
            badge = ("视频文件" if observation.source == "video" else "真实摄像头") + " · 暂时沿用位置（橙色）"
        elif decision.metrics.get("head_only"):
            badge = f"{prefix} · 只观察头部"
        elif self.settings.tracking_method == "landmarks":
            badge = f"{prefix} · 正在陪伴"
        else:
            badge = "实验定位 · 正在陪伴"
        self._set_badge(badge)

    # -- rendering ---------------------------------------------------------------------
    def render_decision(self, d: Decision) -> None:
        settings, engine = self.settings, self.session.engine
        unavailable = not d.calibrated or d.state in ("unavailable", "holding")
        lamp = (LAMP_IDLE if unavailable else LAMP_ALERT if d.reasons and d.bad_seconds >= settings.hold_seconds
                else LAMP_DEVIATING if d.reasons else LAMP_OK)
        self.posture_lamp.setStyleSheet(f"background: {lamp}; border-radius: 7px;")
        self.posture_lamp.setToolTip("暂无判断" if unavailable else "达到提醒时长" if lamp == LAMP_ALERT
                                     else "姿态偏离" if d.reasons else "当前可见部位未达偏离条件")
        self.state_title.setText(d.title)
        head_only = bool(d.metrics.get("head_only"))
        color = ("#7b8790" if d.state == "unavailable" else WARN_TEXT if d.state in ("alert", "deviating", "holding")
                 else "#416ba0" if head_only else TEAL if d.calibrated else INK)
        self.state_title.setStyleSheet(f"color: {color};")
        self.state_detail.setText(d.detail)
        self._render_progress(d)
        for (key, title, value), name_label, value_label in zip(metric_rows(d.metrics), self.measure_names,
                                                                self.measure_labels, strict=True):
            name_label.setText(title)
            value_label.setText(value)
            value_label.setStyleSheet(f"color: {WARN_TEXT}; font-weight: 600;" if key and d.metrics.get("condition_" + key) else "")
        count = d.metrics.get("condition_count")
        required = int(d.metrics.get("required_conditions", 3))
        self.threshold_text.setText(
            f"超阈值 {int(count)} / {int(d.metrics['available_conditions'])} 项（需 ≥{required} 项）" if count is not None
            else "超阈值：—（头肩 ≥3 / 仅头部 ≥2 项）")
        self.tracking_caption.setText("● 仅头部检测 · 肩背未判断" if head_only else (
            "● 头肩关键点定位" if settings.tracking_method == "landmarks" else "● 实验：上肩轮廓定位"))
        match = d.metrics.get("contrast_match")
        self.contrast_text.setText(f"与错误坐姿相似度：{match:.0%}" if match is not None else (
            "错误坐姿对照：暂不可用" if d.metrics.get("contrast_available") == 0 else
            "错误坐姿对照：已记录" if engine.contrast_template is not None else "错误坐姿对照：未采集"))
        self.stat_values[0].setText(duration(engine.valid_seconds))
        self.stat_values[1].setText(duration(engine.deviation_seconds))
        self.stat_values[2].setText(str(engine.alert_count))
        self.render_coach(d)

    def _render_progress(self, d: Decision) -> None:
        settings = self.settings
        if d.state in ("calibrating", "learning"):
            percent = round(d.calibration_progress * 100)
            self.progress.setValue(percent)
            self.progress_text.setText(f"{'对照' if d.state == 'learning' else '参考'}采集 {percent}% · 请保持稳定")
        elif d.calibrated:
            self.progress.setValue(min(100, round(d.bad_seconds / settings.hold_seconds * 100)))
            recovery = d.metrics.get("recovery_seconds", 0)
            if d.state == "holding":
                text = f"沿用位置，计时暂停 · 偏离保留 {d.bad_seconds:.1f} 秒"
            elif not d.reasons and d.bad_seconds > 0 and d.state != "unavailable":
                text = f"偏离保留 {d.bad_seconds:.1f} 秒 · 恢复 {recovery:.1f} / {settings.recovery_seconds:g} 秒"
            elif d.state == "unavailable":
                text = f"判断暂停 · 偏离保留 {d.bad_seconds:.1f} 秒"
            else:
                text = f"偏离计时 {d.bad_seconds:.1f} / {settings.hold_seconds:.0f} 秒"
            self.progress_text.setText(text)
        else:
            self.progress.setValue(0)
            self.progress_text.setText("等待完成个人对照，或跳过后开始" if self.session.engine.calibration_gate
                                       else "个人参考尚未建立")

    def render_coach(self, decision: Decision, now: float | None = None, force: bool = False) -> None:
        active = self.session.active
        self.source_badge.setVisible(active)
        lifecycle = (active, decision.state in LIFECYCLE_STATES)
        recovered = (decision.calibrated and not decision.reasons and not decision.metrics.get("positions_held")
                     and decision.metrics.get("recovery_seconds", 0) >= .8)
        force = force or lifecycle != self.coach_lifecycle or recovered
        self.coach_lifecycle = lifecycle
        title, body, steps = self.advice_presenter.choose(posture_advice(decision),
                                                          time.monotonic() if now is None else now, force)
        if decision.reasons and not steps and title.startswith("当前变化"):
            title, body = "检测到姿态变化", ""
        self.advice_title.setText(title)
        self.advice_body.setText(body)
        self.advice_body.setVisible(bool(body))
        for i, widget in enumerate(self.advice_steps):
            text = steps[i] if i < len(steps) else ""
            widget.setText(text)
            widget.setVisible(bool(text))
            self.advice_numbers[i].setVisible(bool(text))
        if not active:
            status, scope = "摄像头未开启", ""
        elif lifecycle[1]:
            status, scope = "等待个人校准", "按校准框完成采集，之后开始陪伴。"
        elif decision.state == "unavailable":
            status, scope = "暂时看不清", "当前无法判断，计时暂停；画面恢复后继续。"
        elif decision.metrics.get("head_only"):
            status, scope = "只观察头部", "肩背未判断；当前建议仅参考头部变化。"
        else:
            status, scope = "坐姿陪伴中", ""
        self.coach_status.setText(status)
        self.coach_scope.setText(scope)
        self.coach_scope.setVisible(bool(scope))
        overview = status
        if active:
            engine = self.session.engine
            overview += f"\n本次观察 {duration(engine.valid_seconds)}  ·  提醒 {engine.alert_count} 次"
        self.overview_changed.emit(overview)

    # -- layout helpers ----------------------------------------------------------------
    def _toggle_details(self, checked: bool) -> None:
        self.details_panel.setVisible(checked)
        self.details_toggle.setText("收起摄像头预览与检测详情" if checked else "查看摄像头预览与检测详情")
        target = self.details_panel if checked else self.advice_title
        QTimer.singleShot(0, self, lambda: self._ensure_visible(target))

    def _ensure_visible(self, widget: QWidget) -> None:
        parent = self.parentWidget()
        while parent is not None and not isinstance(parent, QScrollArea):
            parent = parent.parentWidget()
        if parent is not None:
            parent.ensureWidgetVisible(widget, 0, 16)
