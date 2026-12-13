"""Pure posture policy: calibration, voting, timers. No UI, camera or network.

Features are relative image measurements, NOT physical cervical angles (see
``posture/features.py``). Time is supplied explicitly so observation gaps cannot
count as posture time. Pipeline overview: docs/desktop/vision.md.
"""
import math
import statistics
from dataclasses import dataclass, field

from sitwell_desktop.posture.features import (  # noqa: F401  (re-exported for the UI)
    SHOULDER_FIELDS,
    Features,
    extract_features,
    extract_shoulder_features,
)
from sitwell_desktop.posture.head import HEAD_FIELDS
from sitwell_desktop.posture.personalization import fit_contrast, noise_estimate

__all__ = ["Decision", "Features", "PostureEngine", "Settings", "extract_features", "extract_shoulder_features"]


@dataclass
class Settings:
    hold_seconds: float = 5.0
    cooldown_seconds: float = 60.0
    recovery_seconds: float = 1.0
    mode: str = "screen"
    sound: bool = False
    head_drop: float = 0.12
    head_shift: float = 0.20
    tilt_degrees: float = 6.0
    approach_ratio: float = 1.14
    head_forward: float = 0.18
    shoulder_sink: float = 0.13
    face_growth: float = 0.14
    sensitivity: str = "high"
    tracking_method: str = "landmarks"
    sensitivity_percent: int | None = None
    policy_version: int = 8

    def sensitivity_factor(self):
        if self.sensitivity_percent is not None:
            return 2.0-.019*max(1, min(100, int(self.sensitivity_percent)))
        return {"high": .55, "sensitive": 1., "standard": 1.35, "relaxed": 1.7}.get(self.sensitivity, .55)


@dataclass
class Decision:
    state: str
    title: str
    detail: str
    reasons: list[str] = field(default_factory=list)
    severity: float = 0.0
    bad_seconds: float = 0.0
    alert: bool = False
    calibrated: bool = False
    calibration_progress: float = 0.0
    metrics: dict[str, float] = field(default_factory=dict)


class PostureEngine:
    MIN_DEVIATION_CONDITIONS = 3
    MIN_HEAD_CONDITIONS = 2
    CALIBRATION_SECONDS = 1.0
    MIN_CALIBRATION_SAMPLES = 8
    MAX_FRAME_GAP = 0.8

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or Settings()
        self.baseline: Features | None = None
        self.calibrating = False
        self.samples: list[tuple[float, Features]] = []
        self.previous_time: float | None = None
        self.previous_valid = False
        self.previous_bad = False
        self.bad_run = 0.0
        self.good_run = 0.0
        self.episode_alerted = False
        self.last_alert = -math.inf
        self.snoozed_until = -math.inf
        self.valid_seconds = 0.0
        self.deviation_seconds = 0.0
        self.alert_count = 0
        self._smoothed: Features | None = None
        self.reference_noise = {}
        self.contrast_template = None
        self.learning_problem = False
        self.problem_samples = []
        self.calibration_gate = False
        self.last_coverage = None

    # --- Reset helpers -------------------------------------------------------
    def _restart_observation(self):
        """Forget continuity (and the current deviation episode); next frame has dt=0."""
        self._break_observation()
        self.previous_time = None

    def _clear_reference(self, calibrating: bool):
        self.baseline = None
        self.calibrating = calibrating
        self.samples.clear()
        self.reference_noise.clear()
        self.contrast_template = None
        self.calibration_gate = False
        self.learning_problem = False
        self.problem_samples.clear()
        self._restart_observation()

    def begin_calibration(self):
        self._clear_reference(calibrating=True)

    def reset_reference(self):
        self._clear_reference(calibrating=False)

    def reset_continuity(self):
        self._restart_observation()

    def _break_observation(self, reset_episode=True):
        """Drop smoothing and recovery/validity continuity; optionally the episode too."""
        self.last_coverage = None
        if reset_episode:
            self.bad_run = 0.0
            self.episode_alerted = False
        self.good_run = 0.0
        self.previous_bad = False
        self.previous_valid = False
        self._smoothed = None

    def pause_for_contrast(self):
        self.calibration_gate = True
        self.learning_problem = False
        self.problem_samples.clear()
        self._restart_observation()

    def begin_problem_capture(self):
        if self.baseline is None:
            raise ValueError("Reference calibration must finish first")
        self.pause_for_contrast()
        self.contrast_template = None
        self.learning_problem = True

    def finish_calibration(self):
        self.calibration_gate = False
        self.learning_problem = False
        self.problem_samples.clear()
        self._restart_observation()

    def classify(self, features: Features) -> tuple[list[str], dict[str, float], float]:
        base = self.baseline
        assert base is not None
        if not features.shoulders_visible or not base.shoulders_visible:
            return self.classify_head(features)
        sensitivity = self.settings.sensitivity_factor()
        drop_limit = self.settings.head_drop * sensitivity
        metrics = {
            "head_drop": base.head_height - features.head_height,
            "head_shift": abs(features.head_offset - base.head_offset),
            "shoulder_tilt": abs(features.shoulder_tilt - base.shoulder_tilt),
            "approach_ratio": features.shoulder_span / base.shoulder_span,
        }
        if features.head_depth is not None and base.head_depth is not None:
            metrics["head_forward"] = features.head_depth - base.head_depth
        if features.shoulder_level is not None and base.shoulder_level is not None:
            metrics["shoulder_sink"] = (features.shoulder_level - base.shoulder_level) / base.shoulder_span
        if features.face_scale is not None and base.face_scale is not None and base.face_scale > 0.03:
            metrics["face_growth"] = features.face_scale / base.face_scale - 1
        if features.head_level is not None and base.head_level is not None:
            metrics["head_vertical"] = (features.head_level - base.head_level) / base.shoulder_span
        def limit(value, feature, divisor=1.0):
            # Respect actual reference jitter when increasing sensitivity.
            return max(value, self.reference_noise.get(feature, 0) * 3 / divisor)
        limits = [
            limit(drop_limit, "head_height"),
            limit(self.settings.head_shift * sensitivity, "head_offset"),
            limit(self.settings.tilt_degrees * sensitivity, "shoulder_tilt"),
            limit((self.settings.approach_ratio - 1) * sensitivity, "shoulder_span", base.shoulder_span),
            limit(self.settings.head_forward * sensitivity, "head_depth"),
            limit(self.settings.shoulder_sink * sensitivity, "shoulder_level", base.shoulder_span),
            limit(self.settings.face_growth * sensitivity, "face_scale", base.face_scale or 1.0),
            limit(0.08 * sensitivity, "head_level", base.shoulder_span),
        ]
        ratios = [
            max(0, metrics["head_drop"]) / limits[0],
            metrics["head_shift"] / limits[1],
            metrics["shoulder_tilt"] / limits[2],
            abs(metrics["approach_ratio"] - 1) / limits[3],
            abs(metrics.get("head_forward", 0)) / limits[4],
            abs(metrics.get("shoulder_sink", 0)) / limits[5],
            abs(metrics.get("face_growth", 0)) / limits[6],
            abs(metrics.get("head_vertical", 0)) / limits[7],
        ]
        labels = ["头部位置降低", "头肩相对位置偏移", "肩线倾斜变化",
                  "画面中肩宽增大" if metrics["approach_ratio"] >= 1 else "肩部投影变窄",
                  "头部前移变化（估计）" if metrics.get("head_forward", 0) >= 0 else "头肩深度变化（估计）",
                  "肩部整体下沉" if metrics.get("shoulder_sink", 0) >= 0 else "肩部整体上移",
                  "头肩比例增大" if metrics.get("face_growth", 0) >= 0 else "头肩比例减小",
                  "头部整体下移" if metrics.get("head_vertical", 0) >= 0 else "头部整体上移"]
        if self.contrast_template is not None:
            match = self.contrast_template.match(features)
            metrics["contrast_available"] = float(match is not None)
            if match is not None:
                metrics["contrast_match"] = match
        if features.head_visible and base.head_visible:
            metrics["face_distance_change"] = features.face_width/base.face_width-1
        metrics["head_only"] = 0.
        names = ("head_drop", "head_shift", "shoulder_tilt", "approach_ratio",
                 "head_forward", "shoulder_sink", "face_growth", "head_vertical")
        return self._votes(metrics, names, labels, ratios)

    def _votes(self, metrics, names, labels, ratios, required=None):
        required = self.MIN_DEVIATION_CONDITIONS if required is None else required
        exceeded = [label for name, label, ratio in zip(names, labels, ratios) if name in metrics and ratio > 1.0]
        for name, ratio in zip(names, ratios):
            if name in metrics:
                metrics["condition_" + name] = float(ratio > 1.0)
        metrics["condition_count"] = len(exceeded)
        metrics["available_conditions"] = sum(name in metrics for name in names)
        metrics["required_conditions"] = required
        reasons = exceeded if len(exceeded) >= required else []
        # Missing measurements and the personal template add no votes.
        metrics["trigger_ratio"] = sorted(ratios, reverse=True)[required - 1]
        return reasons, metrics, min(3.0, metrics["trigger_ratio"])

    def classify_head(self, features):
        base = self.baseline
        assert base.head_visible and features.head_visible
        factor = self.settings.sensitivity_factor()
        metrics = {
            "head_only": 1., "head_reference_only": float(not base.shoulders_visible),
            "face_horizontal": (features.face_x-base.face_x)/base.face_width,
            "face_vertical": (features.face_y-base.face_y)/base.face_width,
            "face_scale_change": features.face_width/base.face_width-1,
            "face_roll_change": features.face_roll-base.face_roll,
            "face_pitch_change": features.face_pitch-base.face_pitch,
            "face_yaw_change": features.face_yaw-base.face_yaw,
        }
        names = ("face_horizontal", "face_vertical", "face_scale_change", "face_roll_change", "face_pitch_change", "face_yaw_change")
        configurations = ((.40, "face_x", base.face_width),
                          (.35, "face_y", base.face_width),
                          (.20, "face_width", base.face_width), (12., "face_roll", 1.),
                          (.15, "face_pitch", 1.), (.22, "face_yaw", 1.))
        limits = [max(value*factor, self.reference_noise.get(name, 0)*3/divisor) for value, name, divisor in configurations]
        ratios = [abs(metrics[n])/limit for n, limit in zip(names, limits)]
        labels = ("头部左右位置变化", "头部上下位置变化", "面部投影大小变化", "头部侧倾变化", "面部上下朝向变化（图像）", "面部左右朝向变化（图像）")
        return self._votes(metrics, names, labels, ratios, self.MIN_HEAD_CONDITIONS)

    CALIBRATION_STABILITY = (
        # (field, max population std-dev over the last 20 samples, relative to mean?)
        ("head_height", .1, False), ("head_offset", .1, False), ("shoulder_tilt", 4, False),
        ("shoulder_span", .08, True), ("face_x", .025, False), ("face_y", .025, False),
        ("face_width", .08, True), ("face_roll", 4, False), ("face_pitch", .10, False), ("face_yaw", .12, False),
    )
    CALIBRATION_PRESENCE = 0.75
    PROBLEM_SECONDS = 1.0

    def _capture_problem(self, features: Features, now: float) -> Decision:
        self.problem_samples.append((now, features))
        elapsed = now - self.problem_samples[0][0]
        progress = min(1.0, elapsed / self.PROBLEM_SECONDS)
        if elapsed+1e-9 >= self.PROBLEM_SECONDS and len(self.problem_samples) >= self.MIN_CALIBRATION_SAMPLES:
            model, message = fit_contrast(self.baseline, self.reference_noise, [f for _, f in self.problem_samples])
            self.contrast_template = model
            self.learning_problem = False
            self.problem_samples.clear()
            self._break_observation()
            return Decision("contrast_ready" if model else "contrast_rejected",
                            "个人对照已记录" if model else "当前镜头区分度不足", message,
                            calibration_progress=1.0)
        return Decision("learning", "正在学习漏检姿态", "自然保持刚才漏检的姿态约 1 秒；无需刻意夸张", calibration_progress=progress)

    def _capture_reference(self, features: Features, now: float) -> Decision:
        self.samples.append((now, features))
        # Calibration must represent one stable, continuously visible pose.
        tail = [x[1] for x in self.samples[-20:]]

        def moving(name, threshold, relative):
            values = [getattr(x, name) for x in tail if getattr(x, name) is not None]
            return len(values) >= 6 and statistics.pstdev(values) > threshold*(statistics.mean(values) if relative else 1)

        if len(tail) >= 6 and any(moving(*rule) for rule in self.CALIBRATION_STABILITY):
            self.samples = [(now, features)]
            return Decision("calibrating", "请保持参考姿态", "检测到移动，重新收集稳定的头肩位置")
        elapsed = now - self.samples[0][0]
        progress = min(1.0, elapsed / self.CALIBRATION_SECONDS)
        if elapsed+1e-9 < self.CALIBRATION_SECONDS or len(self.samples) < self.MIN_CALIBRATION_SAMPLES:
            return Decision("calibrating", "正在记录参考姿态", "保持面部可见，稳定约 1 秒；肩部可见时一并记录", calibration_progress=progress)
        values = {}
        for name in Features.__dataclass_fields__:
            observed = [getattr(f, name) for _, f in self.samples if getattr(f, name) is not None]
            enough = len(observed) >= len(self.samples) * self.CALIBRATION_PRESENCE
            values[name] = statistics.median(observed) if enough else None
        # A group is used only if every required field was present often enough.
        for group in (SHOULDER_FIELDS, HEAD_FIELDS):
            if any(values[n] is None for n in group):
                for n in group:
                    values[n] = None
        baseline = Features(**values)
        if not baseline.finite():
            # Neither head+shoulders nor the face was continuously visible: there
            # is no usable reference, so keep collecting instead of "completing".
            self.samples = [(now, features)]
            return Decision("calibrating", "请保持参考姿态", "面部或头肩时有时无，重新收集连续可见的参考姿态")
        self.baseline = baseline
        self.reference_noise = noise_estimate([f for _, f in self.samples])
        self.calibrating = False
        self.samples.clear()
        self._break_observation()
        return Decision("ready", "校准完成", "已记录个人参考姿态；现在可以自然学习", calibrated=True, calibration_progress=1.0)

    def _smooth(self, features: Features, dt: float) -> Features:
        previous = self._smoothed
        if previous is None or dt <= 0:
            self._smoothed = features
        else:
            alpha = 1 - math.exp(-dt / 0.18)
            values = {}
            for name in Features.__dataclass_fields__:
                old, new = getattr(previous, name), getattr(features, name)
                values[name] = new if old is None or new is None else old + alpha * (new - old)
            self._smoothed = Features(**values)
        return self._smoothed

    def update(self, features: Features | None, now: float, unavailable: str = "暂未检测到完整头肩", held: bool = False) -> Decision:
        """Advance the policy by one observation at monotonic time ``now`` (seconds).

        ``held`` marks features computed from retained (not live) landmarks. Held
        frames pause timing: they add no valid/deviation/recovery time, never confirm
        a recovery and keep ``bad_run``; the next live frame only counts the interval
        since the held frame (the span covering the held frame is not counted).
        """
        raw_dt = 0.0 if self.previous_time is None else now - self.previous_time
        contiguous = 0 <= raw_dt <= self.MAX_FRAME_GAP
        dt = raw_dt if contiguous else 0.0
        self.previous_time = now
        if not contiguous:
            self._break_observation(reset_episode=False)
            if self.calibrating:
                self.samples.clear()
            self.problem_samples.clear()

        if held and (self.calibrating or self.learning_problem or self.baseline is None or self.calibration_gate):
            features = None  # Reference capture must never consume old positions.
            unavailable = "短暂沿用旧位置；校准等待实时检测，当前采集重新开始"
        if features is None or not features.finite():
            self._break_observation(reset_episode=False)
            self.samples.clear()
            self.problem_samples.clear()
            return Decision("unavailable", "暂无法判断", unavailable, bad_seconds=self.bad_run, calibrated=self.baseline is not None and not self.calibration_gate)

        if self.learning_problem:
            return self._capture_problem(features, now)
        if self.calibrating:
            return self._capture_reference(features, now)

        if self.baseline is None:
            self._break_observation()
            return Decision("uncalibrated", "等待完成个人校准", "请在校准框中调整坐姿并开始采集；校准前不检测、不计时")

        if self.calibration_gate:
            self._break_observation()
            return Decision("contrast_waiting", "等待完成对照校准", "按弹框提示采集漏检姿态，或跳过后开始检测")

        coverage = "full" if features.shoulders_visible and self.baseline.shoulders_visible else "head"
        if coverage == "head" and not (features.head_visible and self.baseline.head_visible):
            self._break_observation(reset_episode=False)
            return Decision("unavailable", "仅头部：缺少可用参考", "请重新校准并保持面部可见；当前不判断、不计时", bad_seconds=self.bad_run)
        if held:
            # Pause, do not reset: previous_valid/previous_bad/good_run/bad_run and
            # smoothing stay as they were; previous_time already moved to ``now``
            # so the time up to this frame is dropped.
            reasons, metrics, severity = self.classify(features)
            metrics["positions_held"] = 1.
            metrics["recovery_seconds"] = self.good_run
            metrics["recovery_required"] = self.settings.recovery_seconds
            title = "仅头部：短暂沿用位置" if coverage == "head" else "短暂沿用上次位置"
            return Decision("holding", title, "橙色为沿用位置（最多 1 秒）；判断计时暂停，偏离时间保留", reasons,
                            severity, self.bad_run, calibrated=True, metrics=metrics)
        if self.last_coverage != coverage:
            self._break_observation(reset_episode=False)
            dt = 0.
        self.last_coverage = coverage
        reasons, metrics, severity = self.classify(self._smooth(features, dt))
        is_bad = bool(reasons)
        if self.previous_valid:
            self.valid_seconds += dt
            if self.previous_bad and is_bad:
                self.deviation_seconds += dt
        if is_bad:
            if self.previous_valid and self.previous_bad:
                self.bad_run += dt
            self.good_run = 0.0
        else:
            self.good_run = self.good_run + dt if self.previous_valid and not self.previous_bad else 0.0
            if self.good_run + 1e-9 >= self.settings.recovery_seconds:
                self.bad_run = 0.0
                self.episode_alerted = False
        metrics["recovery_seconds"] = self.good_run
        metrics["recovery_required"] = self.settings.recovery_seconds
        self.previous_valid, self.previous_bad = True, is_bad
        snoozed = now < self.snoozed_until
        alert = (
            is_bad and self.bad_run >= self.settings.hold_seconds and not snoozed
            and not self.episode_alerted and now - self.last_alert >= self.settings.cooldown_seconds
        )
        if alert:
            self.alert_count += 1
            self.last_alert = now
            self.episode_alerted = True
        if snoozed:
            state, title = "snoozed", "提醒已暂缓"
            detail = ("已暂停提醒，点击恢复提醒后继续；观察与记录继续" if math.isinf(self.snoozed_until) else
                      f"还剩 {max(1, math.ceil((self.snoozed_until - now) / 60))} 分钟；观察与记录继续")
        elif is_bad:
            state, title = ("alert", "调整姿态，休息一下吧") if self.episode_alerted else ("deviating", "检测到头肩偏离")
            detail = " / ".join(reasons)
        else:
            count, available = int(metrics["condition_count"]), int(metrics["available_conditions"])
            state, title = "tracking", "接近校准参考" if count == 0 else "变化未达到判定条件"
            required = int(metrics["required_conditions"])
            detail = f"{count} / {available} 项超阈值，至少 {required} 项同时超阈值才判为偏离"
            if metrics.get("contrast_available") == 0 and not metrics.get("head_only"):
                state, title, detail = "partial", "个人对照暂不可判断", "对照所需特征暂不可用；基础检测仍在运行，请让头肩完整入镜"
        if metrics.get("head_only"):
            if state == "tracking":
                title = "仅头部：接近头部参考" if not metrics["condition_count"] else "仅头部：变化未达2项"
            else:
                title = "仅头部：" + title
            detail = ("尚无头肩参考，继续仅检测头部。" if metrics.get("head_reference_only") else "肩部不可见，仅检测头部。") + detail + "；肩背未判断"
        return Decision(state, title, detail, reasons, severity, self.bad_run, alert, True, metrics=metrics)
