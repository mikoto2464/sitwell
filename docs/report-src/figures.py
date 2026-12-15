"""Figures for the SitWell competition reports.

Diagrams are drawn with matplotlib primitives (no graphviz on the build box);
data charts read real measurements exported from the project:
  /tmp/doc-data/frames.json   per-frame decisions on the synthetic posture video
  /tmp/doc-data/pipe.json     verify_pipeline report
  /tmp/doc-data/*.xml|jsonl   test results (pytest JUnit / flutter json)
Run:  python figures.py  -> figs/*.png (300 dpi)
"""
from __future__ import annotations

import json
import math
import xml.etree.ElementTree as ET
from collections import Counter, OrderedDict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Rectangle, Circle, Polygon  # noqa: E402

OUT = Path(__file__).parent / "figs"
DATA = Path("/tmp/doc-data")
CM = 1 / 2.54

# Validated categorical slots (dataviz reference palette, light mode) + text inks.
BLUE, ORANGE, AQUA, YELLOW, VIOLET = "#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#6250d6"
INK, INK2, MUTED, GRID = "#0b0b0b", "#52514e", "#8c8b86", "#e4e3df"
TINT = {BLUE: "#e6effb", ORANGE: "#fdebe3", AQUA: "#e0f4ec", YELLOW: "#fcf1d9", VIOLET: "#ebe8fa", MUTED: "#f3f3f1"}

SERIF = ["Liberation Serif", "Noto Serif CJK SC"]
SANS = ["Liberation Sans", "Noto Sans CJK SC"]


def chart_style():
    plt.rcParams.update({
        "font.family": SERIF, "font.size": 9, "axes.titlesize": 9.5, "axes.labelsize": 9,
        "axes.edgecolor": INK2, "axes.linewidth": 0.6, "axes.labelcolor": INK, "xtick.color": INK2,
        "ytick.color": INK2, "xtick.major.width": 0.6, "ytick.major.width": 0.6, "axes.grid": True,
        "grid.color": GRID, "grid.linewidth": 0.5, "axes.axisbelow": True, "axes.spines.top": False,
        "axes.spines.right": False, "legend.frameon": False, "legend.fontsize": 8.5,
        "savefig.dpi": 300, "savefig.bbox": "tight", "savefig.pad_inches": 0.04, "axes.unicode_minus": False,
    })


def diagram(w_cm, h_cm):
    plt.rcParams.update({"font.family": SANS, "font.size": 8.5, "axes.unicode_minus": False})
    fig = plt.figure(figsize=(w_cm * CM, h_cm * CM))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, w_cm); ax.set_ylim(0, h_cm); ax.axis("off")
    return fig, ax


def save(fig, name):
    OUT.mkdir(exist_ok=True)
    fig.savefig(OUT / f"{name}.png", dpi=300, bbox_inches="tight", pad_inches=0.04, facecolor="white")
    plt.close(fig)
    print("figure", name)


# ----------------------------------------------------------------- diagram primitives
def box(ax, x, y, w, h, text, color=BLUE, fs=8.5, bold=False, fill=None, rounded=True, lw=0.9, ls="-", tc=INK):
    style = "round,pad=0,rounding_size=0.12" if rounded else "square,pad=0"
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle=style, fc=fill or TINT.get(color, "#ffffff"),
                                ec=color, lw=lw, ls=ls, zorder=2))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs, color=tc,
            fontweight="bold" if bold else "normal", zorder=3, linespacing=1.35)
    return (x, y, w, h)


def group(ax, x, y, w, h, label, color=MUTED, fs=8.5):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=0.18", fc="none",
                                ec=color, lw=0.8, ls=(0, (4, 2.5)), zorder=1))
    ax.text(x + 0.18, y + h - 0.12, label, ha="left", va="top", fontsize=fs, color=INK2, fontweight="bold", zorder=3)


def arrow(ax, p1, p2, text=None, color=INK2, ls="-", lw=0.9, both=False, fs=7.5, toff=(0, 0.16), rad=0.0, ha="center"):
    a = FancyArrowPatch(p1, p2, arrowstyle="<|-|>" if both else "-|>", mutation_scale=8, color=color, lw=lw,
                        ls=ls, shrinkA=1, shrinkB=1, connectionstyle=f"arc3,rad={rad}", zorder=4)
    ax.add_patch(a)
    if text:
        mx, my = (p1[0] + p2[0]) / 2 + toff[0], (p1[1] + p2[1]) / 2 + toff[1]
        ax.text(mx, my, text, ha=ha, va="center", fontsize=fs, color=INK2, zorder=5,
                bbox=dict(fc="white", ec="none", pad=0.6))


def mid(b, side):
    x, y, w, h = b
    return {"l": (x, y + h / 2), "r": (x + w, y + h / 2), "t": (x + w / 2, y + h), "b": (x + w / 2, y)}[side]


# ----------------------------------------------------------------- architecture diagrams
def fig_system_architecture():
    fig, ax = diagram(16, 9.2)
    group(ax, 0.2, 3.5, 7.4, 5.5, "桌面端  apps/desktop（Windows / Linux）", BLUE)
    cam = box(ax, 0.5, 7.2, 2.1, 0.9, "摄像头\n或视频文件", MUTED)
    vis = box(ax, 3.0, 7.2, 4.3, 0.9, "识别子进程\nMediaPipe Pose + Face", BLUE)
    eng = box(ax, 3.0, 5.85, 4.3, 0.9, "坐姿引擎（校准·投票·计时）", BLUE)
    ui = box(ax, 0.5, 5.85, 2.1, 0.9, "PySide6 界面\n托盘·提醒", BLUE)
    db = box(ax, 0.5, 4.0, 2.1, 1.1, "本地 SQLite\n（离线优先）", MUTED)
    sync = box(ax, 3.0, 4.0, 2.0, 1.1, "同步线程\ncloud/", BLUE)
    llm = box(ax, 5.3, 4.0, 2.0, 1.1, "本地 Qwen3\nllama.cpp", VIOLET)
    arrow(ax, mid(cam, "r"), mid(vis, "l"))
    arrow(ax, mid(vis, "b"), mid(eng, "t"), "特征（无图像）", toff=(0.95, 0))
    arrow(ax, mid(eng, "l"), mid(ui, "r"))
    arrow(ax, mid(ui, "b"), mid(db, "t"))
    arrow(ax, mid(db, "r"), mid(sync, "l"))
    arrow(ax, (6.3, 5.85), (6.3, 5.1), "统计事实", toff=(0.55, 0))

    group(ax, 8.4, 3.5, 7.4, 5.5, "手机端  apps/mobile（Flutter · Android）", AQUA)
    m1 = box(ax, 8.7, 7.2, 3.3, 0.9, "提醒倒计时 · 确认", AQUA)
    m2 = box(ax, 12.2, 7.2, 3.3, 0.9, "本地排程通知", AQUA)
    m3 = box(ax, 8.7, 5.85, 3.3, 0.9, "走动识别（计步传感器）", AQUA)
    m4 = box(ax, 12.2, 5.85, 3.3, 0.9, "学习间歇推荐", AQUA)
    m5 = box(ax, 8.7, 4.0, 6.8, 1.1, "API 客户端 · 离线队列 · 令牌安全存储", AQUA)
    arrow(ax, mid(m1, "r"), mid(m2, "l"))
    arrow(ax, mid(m3, "b"), (10.35, 5.1))

    srv = box(ax, 3.8, 0.9, 8.4, 1.6, "云服务  apps/server（FastAPI）\n账号/设备 · 提醒状态（权威）· 坐姿统计 · 回顾 · 间歇", ORANGE, bold=False)
    pg = box(ax, 13.1, 1.05, 2.6, 1.3, "PostgreSQL\n（开发可用 SQLite）", MUTED)
    arrow(ax, mid(srv, "r"), mid(pg, "l"))
    arrow(ax, (4.0, 4.0), (5.2, 2.5), "HTTPS/JSON + JWT", both=True, toff=(-1.2, 0))
    arrow(ax, (12.1, 4.0), (10.8, 2.5), "HTTPS/JSON + JWT", both=True, toff=(1.2, 0))
    ax.text(8.0, 0.35, "上传内容仅为统计值与事件文字；图像、视频、关键点坐标不离开本机", ha="center", fontsize=7.5, color=INK2)
    save(fig, "system_architecture")


def fig_desktop_layers():
    fig, ax = diagram(16, 9.0)
    layers = [
        ("表示层 ui/", BLUE, ["main_window\n顶栏·页面栈·调度", "pages/\n各功能页面", "calibration\n两步校准", "tray · feedback\n托盘·页内提醒", "cloud.py\n同步适配"]),
        ("会话与控制", BLUE, ["session.py\nPostureSession", "health.py\nHealthController", "quiet.py\n免打扰/暂停", "review/runner.py\nllama 进程"]),
        ("领域层（无 Qt）", AQUA, ["posture/\n引擎·特征·头部", "wellbeing.py\n提醒计时·建议", "settings.py\n灵敏度档位", "review/facts.py\n事实约束", "cloud/\n客户端·同步"]),
        ("基础设施", MUTED, ["vision/\n采集子进程·检测器", "storage.py\nSQLite·迁移", "paths.py\n资源/数据目录", "instance.py\n单实例"]),
    ]
    y = 6.95
    for name, color, mods in layers:
        ax.add_patch(FancyBboxPatch((0.2, y), 15.6, 1.75, boxstyle="round,pad=0,rounding_size=0.15", fc="#fafaf8", ec=GRID, lw=0.8))
        ax.text(0.45, y + 0.87, name, ha="left", va="center", fontsize=8.5, fontweight="bold", color=INK)
        n = len(mods); x0 = 2.6; w = (15.6 - 2.6 + 0.2 - 0.25 * (n - 1) - 0.25) / n
        for i, m in enumerate(mods):
            box(ax, x0 + i * (w + 0.25), y + 0.2, w, 1.35, m, color, fs=8)
        y -= 2.15
    for yy in (6.95, 4.8, 2.65):
        arrow(ax, (1.2, yy + 0.02), (1.2, yy - 0.38), color=MUTED)
    ax.text(15.8, 0.02, "依赖方向自上而下；领域层禁止导入 Qt，网络 I/O 只在同步线程", ha="right", va="bottom", fontsize=7.5, color=INK2)
    save(fig, "desktop_layers")


def fig_vision_pipeline():
    fig, ax = diagram(16, 6.2)
    group(ax, 0.15, 2.55, 9.9, 3.45, "识别子进程（spawn，独立崩溃域）", BLUE)
    b1 = box(ax, 0.45, 4.35, 2.0, 1.05, "FrameSource\n摄像头/视频", MUTED)
    b2 = box(ax, 2.8, 4.35, 2.45, 1.05, "LandmarkDetector\nPose + Face 模型", BLUE, fs=7.8)
    b3 = box(ax, 5.6, 4.35, 2.45, 1.05, "ObservationTracker\n分组沿用 ≤1 s", BLUE, fs=7.8)
    b4 = box(ax, 8.4, 4.35, 1.45, 1.05, "特征提取\n8 / 6 项", BLUE, fs=7.8)
    for a, b in ((b1, b2), (b2, b3), (b3, b4)):
        arrow(ax, mid(a, "r"), mid(b, "l"))
    ax.text(5.1, 3.0, "VIDEO 模式 · 时间戳严格递增 · 处理上限 12 Hz · 视频按原 FPS 实时播放", ha="center", fontsize=7.5, color=INK2)
    pipe = box(ax, 10.55, 4.35, 1.6, 1.05, "Pipe\n特征+显示点", MUTED)
    arrow(ax, mid(b4, "r"), mid(pipe, "l"))
    group(ax, 10.35, 0.15, 5.5, 5.85, "GUI 进程", AQUA)
    e = box(ax, 12.45, 4.35, 3.1, 1.05, "PostureEngine.update\n平滑 · 投票 · 计时", AQUA, fs=8)
    arrow(ax, mid(pipe, "r"), mid(e, "l"))
    d = box(ax, 12.45, 2.6, 3.1, 1.0, "Decision\n状态 · 原因 · bad_run", AQUA)
    arrow(ax, mid(e, "b"), mid(d, "t"))
    o1 = box(ax, 10.6, 0.45, 1.6, 1.15, "界面渲染\n建议防抖", MUTED, fs=7.8)
    o2 = box(ax, 12.3, 0.45, 1.6, 1.15, "页内提醒\n托盘通知", MUTED, fs=7.8)
    o3 = box(ax, 14.0, 0.45, 1.6, 1.15, "SQLite\n事件/会话", MUTED, fs=7.8)
    for o in (o1, o2, o3):
        arrow(ax, mid(d, "b"), mid(o, "t"))
    save(fig, "vision_pipeline")


def fig_engine_states():
    fig, ax = diagram(16, 8.4)
    def st(x, y, label, color=BLUE, w=2.45, h=0.95):
        return box(ax, x, y, w, h, label, color, fs=8)
    unc = st(0.3, 6.9, "uncalibrated\n未校准", MUTED)
    cal = st(3.6, 6.9, "calibrating\n参考采集 1 s")
    lrn = st(6.9, 6.9, "learning\n漏检姿态（可选）", VIOLET)
    trk = st(3.6, 4.3, "tracking\n接近参考", AQUA)
    dev = st(8.4, 4.3, "deviating\n偏离累计中", YELLOW)
    alr = st(12.9, 4.3, "alert\n已提醒", ORANGE)
    hold = st(3.6, 1.4, "holding\n沿用旧点·暂停计时", MUTED, w=2.9)
    una = st(8.4, 1.4, "unavailable\n不可判断", MUTED)
    snz = st(12.9, 1.4, "snoozed\n暂缓·照常计时", MUTED)
    arrow(ax, mid(unc, "r"), mid(cal, "l"), "开始守护")
    arrow(ax, mid(cal, "r"), mid(lrn, "l"), "参考完成")
    arrow(ax, (4.8, 6.9), (4.8, 5.25), "跳过第二步", toff=(-0.85, 0))
    arrow(ax, (8.1, 6.9), (5.6, 5.25), "对照完成", toff=(0.4, 0.1))
    arrow(ax, (6.05, 4.95), (8.4, 4.95), "≥3 项超阈值\n（仅头部 ≥2）", toff=(0, 0.42))
    arrow(ax, (8.4, 4.55), (6.05, 4.55), "连续恢复 ≥1 s\nbad_run 清零", toff=(0, -0.42))
    arrow(ax, mid(dev, "r"), mid(alr, "l"), "bad_run ≥5 s\n且冷却 ≥60 s", toff=(0, 0.42))
    arrow(ax, (14.1, 4.3), (14.1, 2.35), "暂停/免打扰", toff=(0.85, 0))
    arrow(ax, (4.8, 4.3), (4.8, 2.35), "关键点缺失\n≤1 s", toff=(-0.85, 0))
    arrow(ax, (9.6, 4.3), (9.6, 2.35), "缺失 >1 s", toff=(0.75, 0))
    ax.text(12.9, 5.55, "每段偏离只提醒一次", fontsize=7.5, color=INK2)
    ax.text(0.3, 0.45, "不可判断、沿用、断帧（>0.8 s）与切换检测范围时不计时，保留 bad_run；沿用帧不确认恢复。", fontsize=7.5, color=INK2)
    save(fig, "engine_states")


def fig_metrics_geometry():
    """Schematic of head/shoulder landmarks and the image-space measures."""
    fig, ax = diagram(16, 7.2)
    # left: head + shoulders schematic
    ax.add_patch(Polygon([[0.8, 0.6], [1.6, 2.9], [3.0, 3.45], [5.4, 3.45], [6.8, 2.9], [7.6, 0.6]], closed=True, fc="#f3f3f1", ec=MUTED, lw=0.8))
    ax.add_patch(Circle((4.2, 5.0), 1.25, fc="#f3f3f1", ec=MUTED, lw=0.8))
    A, B, N = (2.2, 3.05), (6.2, 3.05), (4.2, 4.75)
    E1, E2 = (3.7, 5.25), (4.7, 5.25)
    for (x, y), c in ((A, BLUE), (B, BLUE), (N, ORANGE), (E1, AQUA), (E2, AQUA)):
        ax.add_patch(Circle((x, y), 0.11, fc=c, ec="white", lw=0.8, zorder=5))
    ax.plot([A[0], B[0]], [A[1], B[1]], color=BLUE, lw=1.2)
    M = ((A[0] + B[0]) / 2, A[1])
    ax.plot([M[0], N[0]], [M[1], N[1]], color=ORANGE, lw=1.1, ls=(0, (3, 2)))
    ax.annotate("", xy=(7.0, N[1]), xytext=(7.0, M[1]), arrowprops=dict(arrowstyle="<->", color=INK2, lw=0.8))
    ax.text(7.15, (N[1] + M[1]) / 2, "head_height", fontsize=7.5, va="center")
    ax.annotate("", xy=(B[0], 2.55), xytext=(A[0], 2.55), arrowprops=dict(arrowstyle="<->", color=INK2, lw=0.8))
    ax.text(4.2, 2.25, "span = |AB|（像素）", ha="center", fontsize=7.5)
    ax.text(A[0] - 0.2, A[1] + 0.25, "A 肩", ha="right", fontsize=7.5); ax.text(B[0] + 0.2, B[1] + 0.25, "B 肩", fontsize=7.5)
    ax.text(N[0] + 0.2, N[1] - 0.35, "N 鼻", fontsize=7.5)
    ax.text(E1[0] - 0.15, E1[1] + 0.25, "a", fontsize=7.5); ax.text(E2[0] + 0.05, E2[1] + 0.25, "b 外眼角", fontsize=7.5)
    ax.text(4.2, 0.15, "(a) 关键点与归一化", ha="center", fontsize=8.5, fontweight="bold")
    # right: metric list
    rows = [("head_drop", "头部降低（参考−当前，只计降低）"), ("head_shift", "头相对肩中点左右偏移 |Δ|"),
            ("shoulder_tilt", "肩线倾角变化 |Δ|（度）"), ("approach_ratio", "肩宽占比 当前/参考，|比值−1|"),
            ("head_forward*", "世界坐标头前伸 Δ"), ("shoulder_sink*", "肩线绝对高度 Δ/参考肩宽"),
            ("face_growth*", "两耳距/肩宽 当前/参考−1"), ("head_vertical*", "鼻绝对高度 Δ/参考肩宽")]
    ax.text(8.9, 6.75, "头肩模式 8 项指标（≥3 项超阈值判偏离）", fontsize=8.5, fontweight="bold")
    for i, (k, v) in enumerate(rows):
        y = 6.2 - i * 0.62
        ax.add_patch(FancyBboxPatch((8.9, y - 0.22), 0.18, 0.44, boxstyle="square,pad=0", fc=BLUE if i < 4 else MUTED, ec="none"))
        ax.text(9.25, y, k, fontsize=7.4, va="center", family="Liberation Mono")
        ax.text(12.0, y, v, fontsize=7.6, va="center", color=INK)
    ax.text(8.9, 0.85, "* 可选项：缺失时不投票，也不计入“可用”。\n仅头部模式改用 6 项人脸指标（≥2 项）。", fontsize=7.5, color=INK2, va="center")
    ax.text(12.0, 0.15, "(b) 指标定义", ha="center", fontsize=8.5, fontweight="bold")
    save(fig, "metrics_geometry")


def seq_diagram(name, w, h, actors, steps, notes=()):
    """actors: [(label,color)], steps: [(from_idx,to_idx,text,dashed)] or ('note', idx_or_span, text)."""
    fig, ax = diagram(w, h)
    n = len(actors)
    xs = [1.6 + i * (w - 3.2) / (n - 1) for i in range(n)]
    for x, (label, color) in zip(xs, actors):
        box(ax, x - 1.25, h - 1.0, 2.5, 0.75, label, color, fs=8.5, bold=True)
        ax.plot([x, x], [0.3, h - 1.0], color=MUTED, lw=0.7, ls=(0, (3, 2)), zorder=1)
    y = h - 1.55
    for st in steps:
        if st[0] == "note":
            _, idx, text = st
            half = max(1.6, 0.115 * sum(2 if ord(ch) > 127 else 1 for ch in text) / 2 + 0.25)
            cx = xs[idx]
            x0, x1 = max(0.05, cx - half), min(w - 0.05, cx + half)
            if x1 - x0 < 2 * half:
                x0, x1 = (x1 - 2 * half, x1) if cx > w / 2 else (x0, x0 + 2 * half)
            ax.add_patch(FancyBboxPatch((x0, y - 0.26), x1 - x0, 0.52, boxstyle="round,pad=0,rounding_size=0.08", fc="#fcf6e3", ec=YELLOW, lw=0.6, zorder=3))
            ax.text((x0 + x1) / 2, y, text, ha="center", va="center", fontsize=7.6, zorder=4)
            y -= 0.78
            continue
        a, b, text, dashed = st
        if a == b:
            ax.annotate("", xy=(xs[a] + 0.05, y - 0.32), xytext=(xs[a] + 0.05, y),
                        arrowprops=dict(arrowstyle="-|>", connectionstyle="arc3,rad=-1.6", color=INK2, lw=0.8))
            ax.text(xs[a] + 0.55, y - 0.16, text, fontsize=7.6, va="center")
            y -= 0.78
            continue
        arrow(ax, (xs[a], y), (xs[b], y), None, ls=(0, (3, 2)) if dashed else "-")
        ax.text((xs[a] + xs[b]) / 2, y + 0.17, text, ha="center", va="center", fontsize=7.6, color=INK, bbox=dict(fc="white", ec="none", pad=0.4))
        y -= 0.66
    save(fig, name)


def fig_sync_sequence():
    seq_diagram("sync_sequence", 16, 9.6,
                [("桌面端", BLUE), ("云服务", ORANGE), ("手机端", AQUA)],
                [(1, 2, "GET /state → next_due_at, server_time", True),
                 ("note", 2, "按 next_due_at 本地排程通知"),
                 ("note", 2, "提醒到点：用户在通知中点“我喝过了”"),
                 (2, 2, "生成 UUID，写入离线队列", False),
                 (2, 1, "POST /reminders/water/confirm {id, occurred_at}", False),
                 ("note", 1, "幂等 · 冷却检查 · anchor_at 前移"),
                 (1, 2, "accepted + 新 ReminderState", True),
                 (0, 1, "GET /state（同步线程，约 10 s）", False),
                 (1, 0, "reminders 已更新", True),
                 ("note", 0, "按 server_time 校正偏差，重置倒计时，不重复通知"),
                 (0, 1, "PUT /devices/me/status（心跳）", False)])


def fig_qr_login():
    seq_diagram("qr_login", 16, 7.4,
                [("桌面端（已登录）", BLUE), ("云服务", ORANGE), ("手机端", AQUA)],
                [(0, 1, "POST /auth/link-codes", False),
                 (1, 0, "code（10 分钟，一次性）+ link_uri", True),
                 ("note", 0, "显示二维码 sitwell://link?server=…&code=…"),
                 ("note", 2, "扫码解析服务器地址与登录码"),
                 (2, 1, "POST /auth/link {code, device}", False),
                 ("note", 1, "校验哈希·过期·未使用；建立设备"),
                 (1, 2, "TokenPair（access 30 min / refresh 60 d）", True)])


def fig_er_server():
    fig, ax = diagram(16, 10.4)
    def ent(x, y, name, fields, color=ORANGE, w=3.7):
        h = 0.42 + 0.33 * len(fields)
        ax.add_patch(FancyBboxPatch((x, y - h), w, h, boxstyle="square,pad=0", fc="white", ec=color, lw=0.9, zorder=2))
        ax.add_patch(Rectangle((x, y - 0.42), w, 0.42, fc=TINT.get(color), ec=color, lw=0.9, zorder=2))
        ax.text(x + w / 2, y - 0.21, name, ha="center", va="center", fontsize=8.3, fontweight="bold", zorder=3)
        for i, f in enumerate(fields):
            ax.text(x + 0.1, y - 0.6 - i * 0.33, f, fontsize=6.6, va="center", family=["Liberation Mono", "Noto Sans CJK SC"], zorder=3)
        return (x, y - h, w, h)
    u = ent(0.2, 10.2, "users", ["PK id", "email (唯一)", "password_hash", "display_name", "timezone"])
    d = ent(4.25, 10.2, "devices", ["PK id", "FK user_id", "name/kind/platform", "last_seen_at", "revoked_at"])
    rt = ent(8.25, 10.2, "refresh_tokens", ["PK id", "FK device_id", "token_hash", "expires_at / used_at"], MUTED)
    lc = ent(12.25, 10.2, "link_codes", ["PK id", "FK user_id", "code_hash", "expires_at / used_at"], MUTED)
    r = ent(0.2, 7.05, "reminders", ["PK (user_id, kind)", "enabled/interval", "anchor_at", "snoozed_until", "cooldown_until"], BLUE)
    c = ent(4.25, 7.05, "confirmations", ["PK id (客户端 UUID)", "FK user_id, device_id", "kind / source", "occurred_at / was_due"], BLUE)
    ds = ent(8.25, 7.05, "desktop_status", ["PK device_id", "guarding/calibrated", "posture_state", "quiet_until", "reported_at"], BLUE)
    nt = ent(12.25, 7.05, "notifications", ["PK id", "FK user_id", "kind / test", "1:N deliveries"], MUTED)
    ps = ent(0.2, 3.95, "posture_sessions", ["PK id (客户端 UUID)", "FK user_id, device_id", "status/source/mode", "valid/deviation", "alerts"], AQUA)
    pe = ent(4.25, 3.95, "posture_events", ["PK id (客户端 UUID)", "FK session_id", "kind / detail / elapsed", "verdict"], AQUA)
    dr = ent(8.25, 3.95, "daily_reviews", ["PK (user_id, day)", "encouragement", "suggestion", "facts (JSON)"], AQUA)
    br = ent(12.25, 3.95, "breaks", ["PK id (客户端 UUID)", "FK user_id, device_id", "activity_id / minutes", "feedback"], AQUA)
    def link(p1, p2, card="1:N"):
        ax.plot([p1[0], p2[0]], [p1[1], p2[1]], color=INK2, lw=0.7, zorder=1)
        ax.text((p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2 + 0.13, card, fontsize=6.8, color=INK2, ha="center", bbox=dict(fc="white", ec="none", pad=0.3))
    link(mid(u, "r"), mid(d, "l")); link(mid(d, "r"), mid(rt, "l")); link((2.0, u[1]), (2.0, 7.05))
    link((6.1, d[1]), (6.1, 7.05)); link((7.95, d[1] + 0.25), (9.6, 7.05), "1:1")
    link((2.0, r[1]), (2.0, 3.95)); link(mid(ps, "r"), mid(pe, "l"))
    ax.text(8.0, 0.25, "所有时间以 UTC 存储；客户端生成的 UUID 保证离线补传幂等；每张业务表均按 user_id 隔离。", ha="center", fontsize=7.5, color=INK2)
    save(fig, "er_server")


def fig_local_schema():
    fig, ax = diagram(16, 3.6)
    def ent(x, y, name, fields, color=BLUE, w=3.08):
        h = 0.42 + 0.31 * len(fields)
        ax.add_patch(FancyBboxPatch((x, y - h), w, h, boxstyle="square,pad=0", fc="white", ec=color, lw=0.9))
        ax.add_patch(Rectangle((x, y - 0.42), w, 0.42, fc=TINT.get(color), ec=color, lw=0.9))
        ax.text(x + w / 2, y - 0.21, name, ha="center", va="center", fontsize=8.2, fontweight="bold")
        for i, f in enumerate(fields):
            ax.text(x + 0.08, y - 0.58 - i * 0.31, f, fontsize=6.4, va="center", family=["Liberation Mono", "Noto Sans CJK SC"])
        return (x, y - h, w, h)
    ent(0.05, 3.45, "sessions", ["id / uuid", "started_at", "ended_at", "source/mode", "valid/deviation/alerts", "rev / synced_rev"])
    ent(3.25, 3.45, "events", ["id / uuid", "session_id", "kind / detail", "elapsed_seconds", "synced"])
    ent(6.45, 3.45, "alert_feedback", ["alert_event_id", "verdict", "rev / synced_rev"])
    ent(9.65, 3.45, "health_confirmations", ["id / uuid", "kind / source", "was_due", "pending / result"], AQUA)
    ent(12.85, 3.45, "settings", ["key", "value (JSON)"], MUTED)
    ax.text(8.0, 0.05, "PRAGMA user_version = 2；rev 每次本地修改 +1，服务端确认后 synced_rev = 上传时 rev，避免上传途中的修改被误标已同步。", ha="center", fontsize=7.5, color=INK2)
    save(fig, "local_schema")


def fig_deployment():
    fig, ax = diagram(16, 7.0)
    group(ax, 0.2, 0.3, 10.2, 6.4, "局域网（当前本地部署）", MUTED)
    group(ax, 0.5, 0.6, 5.6, 5.6, "服务器主机：docker compose", ORANGE)
    api = box(ax, 0.9, 3.4, 4.8, 1.4, "server 容器\nuvicorn + FastAPI\n启动先执行 alembic 迁移", ORANGE)
    pg = box(ax, 0.9, 1.0, 4.8, 1.4, "postgres:17 容器\n健康检查 · 命名卷持久化", MUTED)
    arrow(ax, mid(api, "b"), mid(pg, "t"), "psycopg")
    ax.text(3.3, 5.3, "0.0.0.0:8000", ha="center", fontsize=8, family="Liberation Mono")
    pc = box(ax, 6.7, 3.9, 3.4, 1.4, "Windows PC\nSitWell.exe", BLUE)
    ph = box(ax, 6.7, 1.0, 3.4, 1.4, "Android 手机\nFlutter APK", AQUA)
    arrow(ax, mid(pc, "l"), (5.7, 4.6), "HTTP", both=True)
    arrow(ax, mid(ph, "l"), (5.7, 3.8), "HTTP", both=True, rad=-0.1)
    group(ax, 10.8, 0.3, 5.0, 6.4, "公网部署（规划）", BLUE)
    box(ax, 11.2, 4.5, 4.2, 1.2, "HTTPS 反向代理\n（证书 · 限流）", BLUE)
    box(ax, 11.2, 2.7, 4.2, 1.2, "server ×N（无状态）", ORANGE)
    box(ax, 11.2, 0.9, 4.2, 1.2, "托管 PostgreSQL\n定期 pg_dump", MUTED)
    arrow(ax, (13.3, 4.5), (13.3, 3.9)); arrow(ax, (13.3, 2.7), (13.3, 2.1))
    save(fig, "deployment")


def fig_offline_sync():
    fig, ax = diagram(16, 6.0)
    g = box(ax, 0.3, 3.6, 3.2, 1.5, "GUI 线程 tick()\n读 SQLite 组装批次", BLUE)
    q1 = box(ax, 4.3, 3.6, 2.4, 1.5, "请求队列\n（epoch 标记）", MUTED)
    w = box(ax, 7.5, 3.6, 3.2, 1.5, "单一后台线程\n仅 HTTP，不碰 SQLite", BLUE)
    s = box(ax, 11.6, 3.6, 4.1, 1.5, "云服务\n/sync/posture · /confirm\n/state · /devices/me/status", ORANGE, fs=8)
    q2 = box(ax, 4.3, 0.6, 2.4, 1.5, "结果队列", MUTED)
    a = box(ax, 0.3, 0.6, 3.2, 1.5, "下一次 tick 应用结果\n标记已同步 / 镜像提醒", BLUE)
    arrow(ax, mid(g, "r"), mid(q1, "l")); arrow(ax, mid(q1, "r"), mid(w, "l")); arrow(ax, mid(w, "r"), mid(s, "l"), "HTTP", both=True)
    arrow(ax, (9.1, 3.6), (6.7, 1.35), "成功 / 离线 / 4xx", toff=(0.6, 0.2)); arrow(ax, mid(q2, "l"), mid(a, "r")); arrow(ax, mid(a, "t"), mid(g, "b"), "循环")
    ax.text(11.6, 1.6, "离线：指数退避，数据留在本地\n4xx：记录日志后跳过该批\n登录/退出：epoch 变化，丢弃迟到结果", fontsize=7.6, color=INK2, va="center")
    save(fig, "offline_sync")


def fig_reminder_timeline():
    chart_style()
    fig, ax = plt.subplots(figsize=(15 * CM, 4.6 * CM))
    ax.set_xlim(-2, 80); ax.set_ylim(0, 3.2); ax.set_yticks([]); ax.grid(False)
    ax.spines["left"].set_visible(False)
    ax.set_xlabel("时间 / min")
    events = [(0, "anchor_at", INK2, 1.85, "center"), (30, "到期通知", ORANGE, 2.55, "right"), (33, "稍后 5 min", MUTED, 1.85, "center"),
              (38, "手机确认 · anchor 前移", AQUA, 2.55, "left"), (68, "next_due_at", ORANGE, 1.85, "center")]
    ax.add_patch(Rectangle((0, 1.0), 30, 0.55, fc=TINT[BLUE], ec=BLUE, lw=0.7))
    ax.text(15, 1.27, "interval = 30 min", ha="center", va="center", fontsize=8)
    ax.add_patch(Rectangle((33, 1.0), 5, 0.55, fc=TINT[YELLOW], ec=YELLOW, lw=0.7))
    ax.add_patch(Rectangle((38, 1.0), 30, 0.55, fc=TINT[BLUE], ec=BLUE, lw=0.7))
    ax.text(53, 1.27, "新一轮 interval", ha="center", va="center", fontsize=8)
    ax.add_patch(Rectangle((38, 0.25), 5, 0.45, fc=TINT[ORANGE], ec=ORANGE, lw=0.7, hatch="////"))
    ax.text(45.5, 0.47, "冷却 300 s：期间确认返回 cooldown", va="center", fontsize=7.8)
    for x, label, c, ty, ha in events:
        ax.plot([x, x], [0.9, ty - 0.08], color=c, lw=1.1)
        ax.text(x, ty, label, ha=ha, va="bottom", fontsize=7.6, color=INK)
    save(fig, "reminder_timeline")


# ----------------------------------------------------------------- data charts
SEGMENTS = [("reference", 0, 8, "参考"), ("lowering", 8, 10, ""), ("head_lowered", 10, 20, "低头前探"), ("raising", 20, 22, ""),
            ("recovered", 22, 27, "恢复"), ("leaning", 27, 29, ""), ("side_lean", 29, 37, "侧倾"), ("returning", 37, 39, ""),
            ("upright", 39, 42, "端正"), ("occluded", 42, 45, "遮挡"), ("final", 45, 49, "端正")]


def _shade(ax):
    for key, a, b, label in SEGMENTS:
        if key in ("head_lowered", "side_lean"):
            ax.axvspan(a, b, color=TINT[ORANGE], lw=0, zorder=0)
        elif key == "occluded":
            ax.axvspan(a, b, color="#ececea", lw=0, zorder=0)


def fig_pipeline_timeseries():
    chart_style()
    data = json.loads((DATA / "frames.json").read_text())
    fr = data["frames"]
    t = [f["t"] for f in fr]
    fig, axes = plt.subplots(3, 1, figsize=(15.5 * CM, 10.5 * CM), sharex=True, gridspec_kw=dict(hspace=0.18, height_ratios=[1.1, 1, 1.1]))
    a0, a1, a2 = axes
    for ax in axes:
        _shade(ax)
    hh = [f["head_height"] if f["head_height"] is not None else float("nan") for f in fr]
    a0.plot(t, hh, color=BLUE, lw=1.3)
    a0.set_ylabel("head_height")
    for key, a, b, label in SEGMENTS:
        if label:
            a0.text((a + b) / 2, 1.02, label, transform=a0.get_xaxis_transform(), ha="center", va="bottom", fontsize=7.8, color=INK2)
    cond = [f["cond"] if f["cond"] is not None else float("nan") for f in fr]
    a1.step(t, cond, where="post", color=ORANGE, lw=1.2)
    a1.axhline(3, color=INK2, lw=0.8, ls=(0, (4, 2)))
    a1.text(49.3, 3, "判定线 3 项", va="center", fontsize=7.6, color=INK2)
    a1.set_ylabel("超阈值项数"); a1.set_ylim(-0.3, 5.3); a1.set_yticks(range(0, 6))
    bad = [f["bad"] for f in fr]
    a2.plot(t, bad, color=AQUA, lw=1.3)
    a2.axhline(5, color=INK2, lw=0.8, ls=(0, (4, 2)))
    a2.text(49.3, 5, "提醒时长 5 s", va="center", fontsize=7.6, color=INK2)
    alerts = [f for f in fr if f["alert"]]
    for f in alerts:
        a2.plot([f["t"]], [f["bad"]], marker="v", ms=7, color=ORANGE, mec="white", mew=1.2, zorder=5)
        a2.annotate("提醒", (f["t"], f["bad"]), xytext=(4, 6), textcoords="offset points", fontsize=7.8)
    held = [f["t"] for f in fr if f["held"]]
    if held:
        a2.plot(held, [0.4] * len(held), "|", color=INK2, ms=5, mew=0.8)
        a2.text(held[0] - 0.4, 1.4, "沿用帧", fontsize=7.4, color=INK2, ha="right")
    a2.set_ylabel("bad_run / s"); a2.set_xlabel("视频时间 / s"); a2.set_xlim(0, 49)
    cal = data.get("calibrated_at")
    if cal:
        a0.axvline(cal, color=INK2, lw=0.7, ls=":"); a0.text(cal + 0.3, 0.06, f"校准完成 {cal:.2f} s", transform=a0.get_xaxis_transform(), fontsize=7.4, color=INK2)
    for ax in axes:
        ax.margins(x=0)
    save(fig, "pipeline_timeseries")


def fig_segment_detection():
    chart_style()
    rep = json.loads((DATA / "pipe.json").read_text())
    segs = [s for s in rep["segments"] if s["summary"]["frames"]]
    names = {k: lbl for k, *_ , lbl in [(k, a, b, l) for k, a, b, l in SEGMENTS]}
    zh = {"reference": "参考", "lowering": "低头过渡", "head_lowered": "低头前探", "raising": "抬头过渡", "recovered": "恢复",
          "leaning": "侧倾过渡", "side_lean": "侧倾", "returning": "回正过渡", "upright": "端正", "occluded": "遮挡", "final": "末段端正"}
    labels = [zh.get(s["label"], s["label"]) for s in segs]
    det = [s["summary"]["detected"] * 100 for s in segs]
    fig, ax = plt.subplots(figsize=(15 * CM, 5.6 * CM))
    xs = range(len(segs))
    bars = ax.bar(xs, det, width=0.62, color=[MUTED if s["kind"] == "dark" else BLUE for s in segs], edgecolor="white", lw=1.0)
    for x, v in zip(xs, det):
        ax.text(x, v + 1.5, f"{v:.0f}", ha="center", fontsize=7.6, color=INK2)
    ax.axhline(90, color=INK2, lw=0.8, ls=(0, (4, 2))); ax.text(9, 82, "验收线 90%", ha="center", fontsize=7.6, color=INK2)
    ax.set_xticks(list(xs)); ax.set_xticklabels(labels, rotation=35, ha="right", fontsize=7.6)
    ax.set_ylabel("关键点检出率 / %"); ax.set_ylim(0, 112); ax.grid(axis="x", visible=False)
    save(fig, "segment_detection")


def fig_latency():
    chart_style()
    data = json.loads((DATA / "frames.json").read_text())
    lat = [f["latency"] for f in data["frames"] if f["latency"] is not None]
    lat.sort()
    med = lat[len(lat) // 2]; p95 = lat[int(len(lat) * 0.95)]
    fig, ax = plt.subplots(figsize=(15 * CM, 5.0 * CM))
    ax.hist(lat, bins=40, color=BLUE, edgecolor="white", lw=0.6)
    top = ax.get_ylim()[1]
    for v, lbl, y, ha in ((med, f"中位数 {med:.1f} ms ", top * 0.93, "right"), (p95, f" P95 {p95:.1f} ms", top * 0.78, "left")):
        ax.axvline(v, color=ORANGE if "P95" in lbl else INK2, lw=0.9, ls=(0, (4, 2)))
        ax.text(v, y, lbl, fontsize=7.8, color=INK, ha=ha)
    ax.set_xlabel("单帧推理与特征提取耗时 / ms"); ax.set_ylabel("帧数"); ax.grid(axis="x", visible=False)
    save(fig, "latency_hist")
    return med, p95, len(lat)


def _junit_counts(path, mapper):
    root = ET.parse(path).getroot()
    c = Counter()
    for tc in root.iter("testcase"):
        c[mapper(tc.get("classname", ""))] += 1
    return c


DESKTOP_GROUPS = OrderedDict([
    ("姿态引擎与投票", ("test_engine", "test_condition_votes", "test_recovery", "test_personalization", "test_head_only")),
    ("识别与视频源", ("test_observations", "test_tracking", "test_upper_shoulders", "test_sources")),
    ("云同步与账号", ("test_cloud_sync", "test_account_page")),
    ("提醒与建议", ("test_wellbeing", "test_advice_presenter", "test_context_advice")),
    ("界面流程与回归", ("test_ui_workflow", "test_main_window_regressions", "test_dashboard", "test_companion", "test_feedback_policy",
                    "test_pause_and_indicator", "test_layout_stability", "test_shutdown_and_instance")),
    ("存储与设置", ("test_storage", "test_settings_and_schema")),
    ("AI 回顾与模型下载", ("test_review_download",)),
])


def test_counts():
    def dmap(cls):
        mod = cls.split(".")[-1] if cls else ""
        for g, mods in DESKTOP_GROUPS.items():
            if mod in mods:
                return g
        return "其他"
    desk = _junit_counts(DATA / "desktop.xml", dmap)
    srv = _junit_counts(DATA / "server.xml", lambda c: c.split(".")[-1])
    mob = Counter()
    names = {}
    for line in (DATA / "mobile.jsonl").read_text().splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get("type") == "testStart":
            names[e["test"]["id"]] = e["test"].get("url") or ""
        if e.get("type") == "testDone" and not e.get("hidden") and not e.get("skipped"):
            mob[Path(names.get(e["testID"], "")).stem or "其他"] += 1
    return desk, srv, mob


def fig_test_counts():
    chart_style()
    desk, srv, mob = test_counts()
    zh_srv = {"test_auth": "账号与令牌", "test_reminders": "提醒状态机", "test_posture": "坐姿同步", "test_status": "心跳与通知",
              "test_misc": "回顾/间歇/限流", "test_migrations": "数据库迁移"}
    zh_mob = {"client_test": "API 客户端", "models_test": "模型序列化", "offline_queue_test": "离线队列", "countdown_test": "倒计时校正",
              "break_suggestions_test": "间歇推荐", "step_activity_test": "走动识别"}
    panels = [("桌面端（%d 项）" % sum(desk.values()), [(k, desk[k]) for k in DESKTOP_GROUPS if desk[k]], BLUE),
              ("云服务（%d 项）" % sum(srv.values()), sorted(((zh_srv.get(k, k), v) for k, v in srv.items()), key=lambda x: -x[1]), ORANGE),
              ("手机端（%d 项）" % sum(mob.values()), sorted(((zh_mob.get(k, k), v) for k, v in mob.items()), key=lambda x: -x[1]), AQUA)]
    fig, axes = plt.subplots(1, 3, figsize=(16 * CM, 5.8 * CM), gridspec_kw=dict(wspace=0.75))
    for ax, (title, items, color) in zip(axes, panels):
        labels = [k for k, _ in items][::-1]; vals = [v for _, v in items][::-1]
        ax.barh(range(len(vals)), vals, color=color, height=0.62, edgecolor="white", lw=0.8)
        for i, v in enumerate(vals):
            ax.text(v + max(vals) * 0.03, i, str(v), va="center", fontsize=7.4, color=INK2)
        ax.set_yticks(range(len(vals))); ax.set_yticklabels(labels, fontsize=7.6)
        ax.set_title(title, fontsize=8.6, loc="left"); ax.set_xlim(0, max(vals) * 1.25); ax.grid(axis="y", visible=False)
        ax.tick_params(axis="x", labelsize=7.4)
    save(fig, "test_counts")
    return desk, srv, mob


def fig_timeline():
    chart_style()
    items = [("v0.2 校准弹框与灵敏度", "2026-11-04", "2026-11-04", BLUE), ("v0.3–0.5 正面镜头特征、多项投票、仅头部", "2026-11-04", "2026-11-06", BLUE),
             ("v0.7–0.12 页面拆分、页内提醒、退出流程", "2026-11-05", "2026-11-10", BLUE), ("v0.17–0.19 双端提醒、学习间歇", "2026-11-11", "2026-11-14", AQUA),
             ("v0.20 本地 Qwen 回顾与打包", "2026-11-14", "2026-12-08", VIOLET), ("v0.21 工程重构：workspace、云服务、Flutter", "2026-12-13", "2026-12-14", ORANGE),
             ("真机/Windows 打包复测与答辩准备", "2026-12-15", "2026-12-19", MUTED)]
    from datetime import date
    def d(s):
        return date.fromisoformat(s).toordinal()
    base = d("2026-11-01")
    fig, ax = plt.subplots(figsize=(15.5 * CM, 6.2 * CM))
    for i, (label, a, b, c) in enumerate(items):
        y = len(items) - 1 - i
        ax.barh(y, d(b) - d(a) + 1, left=d(a) - base, height=0.55, color=c if c != MUTED else "#d6d5d0", edgecolor="white", lw=0.8,
                hatch="////" if c == MUTED else None)
        ax.text(d(a) - base - 0.5, y, label, ha="right", va="center", fontsize=7.6)
    ticks = ["2026-11-01", "2026-11-08", "2026-11-15", "2026-11-22", "2026-11-29", "2026-12-06", "2026-12-13", "2026-12-20"]
    ax.set_xticks([d(t) - base for t in ticks]); ax.set_xticklabels([t[5:] for t in ticks], fontsize=7.4)
    ax.set_yticks([]); ax.set_xlim(-24, d("2026-12-21") - base); ax.grid(axis="y", visible=False)
    ax.spines["left"].set_visible(False)
    ax.axvline(d("2026-12-15") - base, color=ORANGE, lw=0.8, ls=(0, (4, 2)))
    ax.text(d("2026-12-15") - base + 0.3, len(items) - 0.4, "初审截止 12-15", fontsize=7.4, color=INK2)
    ax.set_xlabel("日期（2026 年）")
    save(fig, "dev_timeline")


def fig_sensitivity():
    chart_style()
    pct = list(range(1, 101))
    factor = [2.0 - 0.019 * p for p in pct]
    fig, ax = plt.subplots(figsize=(15 * CM, 5.0 * CM))
    ax.plot(pct, factor, color=BLUE, lw=1.4)
    for name, f in (("宽松 1.70", 1.7), ("标准 1.35", 1.35), ("灵敏 1.00", 1.0), ("高灵敏 0.55（默认）", 0.55)):
        p = (2.0 - f) / 0.019
        ax.plot([p], [f], "o", ms=6, color=ORANGE, mec="white", mew=1.2, zorder=5)
        ax.annotate(name, (p, f), xytext=(6, 5), textcoords="offset points", fontsize=7.6)
    ax.set_xlabel("灵敏度百分比"); ax.set_ylabel("阈值系数"); ax.set_xlim(0, 100); ax.set_ylim(0, 2.05)
    save(fig, "sensitivity")


def fig_test_strategy():
    fig, ax = diagram(16, 6.4)
    levels = [("实机验证（待补）\n真实摄像头 · Windows 打包 · 手机通知/计步", MUTED, 6.0, True),
              ("系统测试\n合成视频端到端（真实模型）· 推理延迟 · 跨端联调", ORANGE, 9.0, False),
              ("功能 / 集成测试\nGUI 离屏流程 · 进程内真实服务端同步 · Flutter 对真实服务", AQUA, 12.0, False),
              ("单元测试\n引擎投票与计时 · 特征 · 存储迁移 · 提醒状态机 · 推荐排序", BLUE, 15.0, False)]
    y = 4.85
    for text, color, w, dashed in levels:
        x = (16 - w) / 2
        box(ax, x, y, w, 1.25, text, color, fs=8, ls=(0, (4, 2)) if dashed else "-")
        y -= 1.5
    save(fig, "test_strategy")


def fig_innovation_matrix():
    """Capability comparison as a dot matrix (no scores for untested products)."""
    chart_style()
    caps = ["定时喝水/起身提醒", "摄像头相对姿态观察", "遮挡与检测范围降级", "跨设备确认与冷却", "离开桌面后手机接力", "本地生成回顾（数字由程序给出）", "图像不出本机"]
    prods = ["通用定时\n提醒工具", "单一姿态\n检测工具", "系统健康\n应用", "坐伴\nSitWell"]
    m = [[1, 0, 0, 0, 0, 0, 1], [0, 1, 0.5, 0, 0, 0, 0.5], [0.5, 0, 0, 0.5, 1, 0, 0.5], [1, 1, 1, 1, 1, 1, 1]]
    fig, ax = plt.subplots(figsize=(15 * CM, 7.2 * CM))
    for j, col in enumerate(m):
        for i, v in enumerate(col):
            y = len(caps) - 1 - i
            if v == 1:
                ax.plot(j, y, "o", ms=9, color=ORANGE if j == 3 else BLUE, mec="white", mew=1.2)
            elif v == 0.5:
                ax.plot(j, y, "o", ms=9, mfc="white", mec=BLUE, mew=1.4)
            else:
                ax.plot(j, y, "_", ms=9, color=MUTED, mew=1.3)
    ax.set_yticks(range(len(caps))); ax.set_yticklabels(caps[::-1], fontsize=8)
    ax.set_xticks(range(len(prods))); ax.set_xticklabels(prods, fontsize=8)
    ax.xaxis.tick_top()
    ax.set_xlim(-0.5, len(prods) - 0.5); ax.set_ylim(-0.6, len(caps) - 0.4)
    for sp in ax.spines.values():
        sp.set_visible(False)
    ax.tick_params(length=0)
    fig.text(0.98, 0.0, "● 具备   ○ 部分具备 / 视具体产品而定   — 通常不具备（依公开功能归纳，非实测评分）", ha="right", fontsize=7.4, color=INK2)
    save(fig, "capability_matrix")


ALL = [fig_system_architecture, fig_desktop_layers, fig_vision_pipeline, fig_engine_states, fig_metrics_geometry,
       fig_sync_sequence, fig_qr_login, fig_er_server, fig_local_schema, fig_deployment, fig_offline_sync,
       fig_reminder_timeline, fig_pipeline_timeseries, fig_segment_detection, fig_latency, fig_test_counts,
       fig_timeline, fig_sensitivity, fig_test_strategy, fig_innovation_matrix]

if __name__ == "__main__":
    import sys
    wanted = set(sys.argv[1:])
    for f in ALL:
        if not wanted or f.__name__ in wanted or f.__name__.replace("fig_", "") in wanted:
            f()
