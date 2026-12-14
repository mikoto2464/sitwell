"""Extra figures for the development document (dev_ prefix)."""
from matplotlib.patches import Ellipse, Polygon

from figures import AQUA, BLUE, INK, INK2, MUTED, ORANGE, TINT, VIOLET, arrow, box, diagram, group, mid, save


def actor(ax, x, y, label):
    ax.add_patch(Ellipse((x, y + 0.95), 0.42, 0.42, fc="white", ec=INK2, lw=0.9))
    ax.plot([x, x], [y + 0.74, y + 0.3], color=INK2, lw=0.9)
    ax.plot([x - 0.32, x + 0.32], [y + 0.6, y + 0.6], color=INK2, lw=0.9)
    ax.plot([x, x - 0.25], [y + 0.3, y - 0.05], color=INK2, lw=0.9)
    ax.plot([x, x + 0.25], [y + 0.3, y - 0.05], color=INK2, lw=0.9)
    ax.text(x, y - 0.3, label, ha="center", va="top", fontsize=8.2)


def uc(ax, x, y, text, color=BLUE, w=3.3, h=0.72):
    ax.add_patch(Ellipse((x, y), w, h, fc=TINT.get(color), ec=color, lw=0.9, zorder=2))
    ax.text(x, y, text, ha="center", va="center", fontsize=7.9, zorder=3)
    return (x - w / 2, y - h / 2, w, h)


def fig_usecase():
    fig, ax = diagram(16, 9.2)
    group(ax, 2.2, 0.25, 11.6, 8.75, "坐伴 SitWell 系统边界", MUTED)
    actor(ax, 1.0, 6.3, "学习者\n（电脑端）")
    actor(ax, 15.0, 6.3, "学习者\n（手机端）")
    actor(ax, 1.0, 1.6, "维护者")
    left = [("UC01 坐姿守护（校准·观察·提醒）", 8.1), ("UC02 喝水/起身提醒与确认", 7.05), ("UC03 观察记录与提醒反馈", 6.0),
            ("UC04 AI 今日回顾生成", 4.95), ("UC05 账号登录与扫码授权手机", 3.9)]
    right = [("UC06 手机提醒倒计时与通知确认", 8.1), ("UC07 走动识别静默确认", 7.05), ("UC08 学习间歇推荐与反馈", 6.0),
             ("UC09 查看电脑概况与回顾", 4.95)]
    for t, y in left:
        uc(ax, 5.3, y, t, BLUE, w=5.2)
        ax.plot([1.35, 2.9], [6.8, y], color=MUTED, lw=0.7)
    for t, y in right:
        uc(ax, 10.85, y, t, AQUA, w=5.0)
        ax.plot([14.65, 13.35], [6.8, y], color=MUTED, lw=0.7)
    uc(ax, 8.0, 2.5, "UC10 部署云服务与数据备份", ORANGE, w=4.4)
    uc(ax, 8.0, 1.2, "UC11 视频文件离线验证识别链路", VIOLET, w=4.6)
    ax.plot([1.35, 5.8], [2.1, 2.5], color=MUTED, lw=0.7)
    ax.plot([1.35, 5.7], [2.0, 1.2], color=MUTED, lw=0.7)
    arrow(ax, (7.9, 7.05), (8.35, 8.1), "«同步»", ls=(0, (3, 2)), toff=(0, 0.12))
    arrow(ax, (7.9, 3.9), (8.35, 4.95), "«授权»", ls=(0, (3, 2)), toff=(0, 0.12))
    save(fig, "dev_usecase")


def fig_flow():
    fig, ax = diagram(16, 10.2)
    def dia(x, y, w, h, text):
        ax.add_patch(Polygon([[x, y + h / 2], [x + w / 2, y + h], [x + w, y + h / 2], [x + w / 2, y]], closed=True,
                             fc=TINT[ORANGE], ec=ORANGE, lw=0.9, zorder=2))
        ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=7.8, zorder=3)
        return (x, y, w, h)
    s = box(ax, 5.6, 9.2, 3.2, 0.7, "启动：首页（不开摄像头）", MUTED)
    a = box(ax, 5.6, 8.0, 3.2, 0.75, "点击“开始坐姿守护”", BLUE)
    b = box(ax, 5.6, 6.8, 3.2, 0.75, "打开识别子进程\n摄像头或视频", BLUE)
    c = dia(5.35, 5.25, 3.7, 1.2, "连续 1 s 稳定\n有效实时帧？")
    d = box(ax, 5.6, 4.0, 3.2, 0.75, "建立个人参考\n（可选第二步对照）", BLUE)
    e = box(ax, 5.6, 2.8, 3.2, 0.75, "逐帧：平滑·投票·计时", AQUA)
    f = dia(5.35, 1.25, 3.7, 1.2, "bad_run ≥ 5 s 且\n不在冷却/暂缓？")
    g = box(ax, 10.3, 1.48, 3.6, 0.75, "页内提醒面板\n（窗口隐藏时托盘通知）", ORANGE)
    h = box(ax, 10.3, 2.8, 3.6, 0.75, "记录 alert 事件\n反馈每 3 min 至多一次", MUTED)
    i = box(ax, 0.6, 2.8, 3.6, 0.75, "结束守护：释放摄像头\n再写库并补传", MUTED)
    j = box(ax, 0.6, 5.48, 3.6, 0.75, "重新采集\n（取消则结束守护）", MUTED)
    for p, q in ((s, a), (a, b), (b, c), (d, e), (e, f)):
        arrow(ax, mid(p, "b"), mid(q, "t"))
    arrow(ax, mid(c, "b"), mid(d, "t"), "是", toff=(0.3, 0))
    arrow(ax, mid(c, "l"), mid(j, "r"), "否", toff=(0, 0.16))
    arrow(ax, mid(j, "t"), (2.4, 7.18), None)
    arrow(ax, (2.4, 7.18), mid(b, "l"), None)
    arrow(ax, mid(f, "r"), mid(g, "l"), "是", toff=(0, 0.16))
    arrow(ax, mid(g, "t"), mid(h, "b"))
    arrow(ax, mid(h, "l"), mid(e, "r"))
    ax.plot([5.35, 4.75, 4.75], [1.85, 1.85, 3.17], color=INK2, lw=0.9)
    arrow(ax, (4.75, 3.17), mid(e, "l"))
    ax.text(4.55, 1.62, "否：继续观察", fontsize=7.5, color=INK2, ha="right")
    ax.text(2.4, 2.45, "（任意时刻用户可结束守护）", fontsize=7.3, color=INK2, ha="center")
    save(fig, "dev_flow")


def fig_mobile_arch():
    fig, ax = diagram(16, 6.6)
    group(ax, 0.2, 0.2, 15.6, 6.2, "apps/mobile/lib", AQUA)
    ui = [("auth/\n扫码·登录", 0.5), ("home/\n首页卡片", 2.75), ("reminders/\n倒计时·确认", 5.0), ("breaks/\n学习间歇", 7.25),
          ("motion/\n活动记录", 9.5), ("desktop/\n电脑概况·回顾", 11.75), ("settings/\n权限", 14.0)]
    for t, x in ui:
        box(ax, x, 4.75, 1.85 if x < 14 else 1.55, 1.0, t, AQUA, fs=7.8)
    st = box(ax, 1.5, 2.85, 13.0, 1.25, "AppState（provider + ChangeNotifier）\n轮询 /state · 时钟偏差校正 · 通知排程 · 走动识别 · 离线补传", BLUE, fs=8)
    a1 = box(ax, 0.5, 0.65, 3.4, 1.4, "api/client.dart\nBearer · 401 单飞刷新", BLUE, fs=7.8)
    a2 = box(ax, 4.2, 0.65, 3.4, 1.4, "api/offline_queue.dart\n发件箱 · UUID 幂等重放", BLUE, fs=7.8)
    a3 = box(ax, 7.9, 0.65, 3.4, 1.4, "services/notifications\n本地排程 · 后台 isolate", MUTED, fs=7.8)
    a4 = box(ax, 11.6, 0.65, 3.9, 1.4, "services/motion_service\nMainActivity.kt 计步通道", MUTED, fs=7.8)
    arrow(ax, (8.0, 4.75), (8.0, 4.1), both=True)
    for b in (a1, a2, a3, a4):
        arrow(ax, (b[0] + b[2] / 2, 2.85), mid(b, "t"), both=True)
    save(fig, "dev_mobile_arch")


if __name__ == "__main__":
    fig_usecase(); fig_flow(); fig_mobile_arch()
