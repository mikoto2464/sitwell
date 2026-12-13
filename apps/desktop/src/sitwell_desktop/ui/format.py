"""Text formatting shared by pages: durations, dates, event names and metric rows."""
from __future__ import annotations

from datetime import datetime
from typing import Any

EVENT_NAMES = {
    "start": "开始", "stop": "结束", "alert": "提醒", "calibrated": "校准完成",
    "calibration_start": "开始校准", "calibration_open": "打开校准", "calibration_cancel": "取消校准",
    "contrast_start": "开始采集对照", "contrast_calibrated": "个人对照完成",
    "contrast_rejected": "对照区分度不足", "calibration_done": "开始检测",
    "mode": "模式切换", "snooze": "暂缓提醒",
}
SOURCE_NAMES = {"camera": "真实摄像头", "demo": "演示 / 合成", "video": "视频文件"}
LEGACY_MODE_NAMES = {"screen": "旧：屏幕", "reading": "旧：阅读"}
VERDICT_NAMES = {"useful": "有用", "false_alarm": "误报"}

# (metric key, title, format) — one table each for the two detection scopes.
SHOULDER_METRICS: tuple[tuple[str, str, str], ...] = (
    ("head_drop", "头部相对高度", "{:+.2f}"),
    ("head_shift", "头肩偏移", "{:.2f}"),
    ("shoulder_tilt", "肩线倾斜", "{:.1f}°"),
    ("approach_ratio", "肩部投影宽度", "{:.2f}×"),
    ("shoulder_sink", "肩部上下位置", "{:+.2f}"),
    ("head_forward", "头部前移估计", "{:+.2f}"),
    ("face_growth", "头肩比例", "{:+.0%}"),
    ("head_vertical", "头部整体位置", "{:+.2f}"),
)
HEAD_METRICS: tuple[tuple[str, str, str], ...] = (
    ("face_horizontal", "头部左右位置", "{:+.2f}"),
    ("face_vertical", "头部上下位置", "{:+.2f}"),
    ("face_scale_change", "面部投影大小", "{:+.0%}"),
    ("face_roll_change", "头部侧倾", "{:+.1f}°"),
    ("face_pitch_change", "上下朝向（图像）", "{:+.2f}"),
    ("face_yaw_change", "左右朝向（图像）", "{:+.2f}"),
)
METRIC_ROWS = len(SHOULDER_METRICS)


def duration(seconds: float) -> str:
    seconds = max(0, int(seconds))
    return f"{seconds // 60:02d}:{seconds % 60:02d}"


def local_date(value: str | None) -> str:
    if value == "interrupted":
        return "异常中断"
    try:
        return datetime.fromisoformat(value).astimezone().strftime("%m-%d %H:%M:%S")
    except (ValueError, TypeError):
        return "进行中"


def tracking_hint(method: str) -> str:
    return ("保持面部可见；肩部不入镜时仅检测头部，肩部可见时一并校准。" if method == "landmarks"
            else "实验定位：面部和脖子两侧的上肩边缘需入镜；轮廓可能不稳定。")


def source_name(source: str) -> str:
    return SOURCE_NAMES.get(source, source)


def metric_rows(metrics: dict[str, Any]) -> list[tuple[str, str, str]]:
    """Rows of (metric key, title, display value) for the detail panel."""
    def value(key: str, fmt: str, available: bool = True) -> str:
        return fmt.format(metrics[key]) if available and key in metrics else "—"

    if metrics.get("head_only"):
        return [(key, title, value(key, fmt)) for key, title, fmt in HEAD_METRICS] + [
            ("", "肩部指标", "未参与判断"), ("", "肩背状态", "未检测")]
    measured = "head_drop" in metrics
    return [(key, title, value(key, fmt, measured)) for key, title, fmt in SHOULDER_METRICS]
