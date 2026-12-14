"""Extra figures for the technical research report (res_*) and innovation report (inn_*)."""
from __future__ import annotations

import sys
from pathlib import Path

import figures as F
from figures import AQUA, BLUE, CM, INK, INK2, MUTED, ORANGE, TINT, VIOLET, YELLOW, arrow, box, diagram, group, mid, plt, save

ROOT = Path(__file__).resolve().parents[2]


def res_held_fix():
    """bad_run under alternating live/held frames: old semantics (held = break) vs. v0.21 (held = pause)."""
    sys.path.insert(0, str(ROOT / "apps/desktop/src"))
    sys.path.insert(0, str(ROOT / "apps/desktop"))
    from tests.test_engine import LOWERED, prepared

    def run(old):
        e = prepared()
        ts, bad, alerts = [], [], []
        for i in range(200):
            t = round(i * 0.1, 3)
            held = i % 2 == 1
            d = e.update(None, t) if (held and old) else e.update(LOWERED, t, held=held)
            ts.append(t); bad.append(e.bad_run)
            if d.alert:
                alerts.append((t, e.bad_run))
        return ts, bad, alerts

    F.chart_style()
    fig, ax = plt.subplots(figsize=(15 * CM, 5.4 * CM))
    for old, color, label in ((True, MUTED, "修复前：沿用帧重置连续性"), (False, BLUE, "修复后：沿用帧仅暂停计时")):
        ts, bad, alerts = run(old)
        ax.plot(ts, bad, color=color, lw=1.4, label=label)
        for t, b in alerts[:1]:
            ax.plot([t], [b], "v", ms=7, color=ORANGE, mec="white", mew=1.2, zorder=5)
            ax.annotate("提醒", (t, b), xytext=(5, 5), textcoords="offset points", fontsize=7.8)
    ax.axhline(2, color=INK2, lw=0.8, ls=(0, (4, 2)))
    ax.text(19.9, 2.15, "提醒时长（测试配置 2 s）", ha="right", fontsize=7.6, color=INK2)
    ax.set_xlabel("时间 / s（持续偏离，实时帧与沿用帧逐帧交替）"); ax.set_ylabel("bad_run / s")
    ax.set_xlim(0, 20); ax.legend(loc="upper left")
    save(fig, "res_held_fix")


def res_problem_tree():
    fig, ax = diagram(16, 6.6)
    root = box(ax, 2.6, 5.3, 10.8, 1.0, "如何在普通摄像头与真实学习节奏下给出可信、可解释、可撤销的提醒", ORANGE, fs=8.4, bold=True)
    subs = [("观测可靠性\n遮挡·出画·抖动", BLUE), ("个体差异\n镜头位置·体态", BLUE), ("时序判定\n短暂动作·恢复", BLUE),
            ("提醒打扰\n频率·可撤销", AQUA), ("跨端一致\n重复确认·离线", AQUA)]
    xs = [0.3 + i * 3.15 for i in range(5)]
    for x, (t, c) in zip(xs, subs):
        b = box(ax, x, 3.2, 2.8, 1.1, t, c, fs=8)
        arrow(ax, (8.0, 5.3), mid(b, "t"), color=MUTED)
    leaves = ["分组沿用 ≤1 s\n范围降级", "1 s 个人参考\n中位数+MAD", "多项投票\n平滑与计时", "页内提醒\n冷却·暂停", "服务端权威\n幂等 UUID"]
    for x, t in zip(xs, leaves):
        b = box(ax, x, 1.0, 2.8, 1.1, t, MUTED, fs=8)
        arrow(ax, (x + 1.4, 3.2), mid(b, "t"), color=MUTED)
    ax.text(0.3, 2.55, "子问题", fontsize=7.6, color=INK2); ax.text(0.3, 0.35, "对应技术手段（第 3、4 章）", fontsize=7.6, color=INK2)
    save(fig, "res_problem_tree")


def inn_pain_mapping():
    fig, ax = diagram(16, 6.8)
    pains = ["P1 专注时难以察觉\n姿态缓慢变化", "P2 固定间隔提醒\n与当下状态脱节", "P3 离开桌面后\n电脑提醒失效", "P4 摄像头方案\n隐私顾虑", "P5 误报与打扰\n导致放弃使用"]
    inns = ["相对个人参考的\n多指标观察", "原因可解释的\n具体调整建议", "服务端权威提醒\n手机接力确认", "图像不出本机\n只传统计", "投票+冷却+页内提醒\n误报反馈"]
    for i, (p, n) in enumerate(zip(pains, inns)):
        y = 5.55 - i * 1.28
        a = box(ax, 0.3, y, 5.4, 1.0, p, ORANGE, fs=8)
        b = box(ax, 10.3, y, 5.4, 1.0, n, BLUE, fs=8)
        arrow(ax, mid(a, "r"), mid(b, "l"), color=INK2)
    ax.text(3.0, 6.62, "用户痛点", ha="center", fontsize=8.6, fontweight="bold")
    ax.text(13.0, 6.62, "对应设计", ha="center", fontsize=8.6, fontweight="bold")
    save(fig, "inn_pain_mapping")


def inn_privacy():
    fig, ax = diagram(16, 5.2)
    group(ax, 0.2, 0.3, 9.6, 4.6, "仅在本机（桌面端进程内）", BLUE)
    a = box(ax, 0.5, 3.0, 2.2, 1.1, "摄像头帧\n（内存，不落盘）", MUTED, fs=8)
    b = box(ax, 3.2, 3.0, 2.6, 1.1, "关键点坐标\n（不上传）", MUTED, fs=8)
    c = box(ax, 6.3, 3.0, 3.2, 1.1, "相对特征 → 判定\nDecision", BLUE, fs=8)
    d = box(ax, 6.3, 0.8, 3.2, 1.3, "统计与事件文字\n有效秒数·偏离秒数·原因", AQUA, fs=8)
    arrow(ax, mid(a, "r"), mid(b, "l")); arrow(ax, mid(b, "r"), mid(c, "l")); arrow(ax, mid(c, "b"), mid(d, "t"))
    ax.text(1.6, 1.4, "预览只在窗口中绘制；\n不保存图像或视频", fontsize=7.8, color=INK2, ha="center")
    s = box(ax, 11.2, 0.8, 4.5, 1.3, "云服务\n仅接收统计与事件", ORANGE, fs=8)
    arrow(ax, mid(d, "r"), mid(s, "l"), "HTTPS + JWT")
    ax.text(13.45, 3.4, "协议模型无图像字段\n（packages/protocol）", fontsize=7.8, color=INK2, ha="center")
    save(fig, "inn_privacy")


ALL = [res_held_fix, res_problem_tree, inn_pain_mapping, inn_privacy]

if __name__ == "__main__":
    wanted = set(sys.argv[1:])
    for f in ALL:
        if not wanted or f.__name__ in wanted:
            f()
