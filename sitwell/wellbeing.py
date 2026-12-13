"""Local companion clocks and gentle, non-diagnostic posture suggestions."""
from dataclasses import dataclass
import math

CONFIRM_COOLDOWN_SECONDS = 300


class AdvicePresenter:
    """Stabilize only presentation; never delay detector state or alert clocks."""
    MIN_VISIBLE_SECONDS = 4.0
    NEW_ADVICE_SECONDS = 1.5
    MAX_OBSERVATION_GAP = .8

    def __init__(self):
        self.current = None
        self.visible_since = None
        self.pending = None
        self.pending_since = None
        self.previous_time = None

    def choose(self, candidate, now, force=False):
        rewind = self.previous_time is not None and now < self.previous_time
        gap = self.previous_time is not None and now-self.previous_time > self.MAX_OBSERVATION_GAP
        self.previous_time = now
        if self.current is None or force or rewind:
            self.current, self.visible_since = candidate, now
            self.pending = self.pending_since = None
        elif candidate == self.current:
            self.pending = self.pending_since = None
        else:
            if gap:
                self.pending = self.pending_since = None
            if candidate != self.pending:
                self.pending, self.pending_since = candidate, now
            if (now-self.pending_since+1e-9 >= self.NEW_ADVICE_SECONDS
                    and now-self.visible_since+1e-9 >= self.MIN_VISIBLE_SECONDS):
                self.current, self.visible_since = candidate, now
                self.pending = self.pending_since = None
        return self.current


@dataclass
class Reminder:
    minutes: int
    enabled: bool = True
    deadline: float | None = None
    due: bool = False
    confirm_after: float = 0.

    def confirmation_remaining(self, now):
        return max(0, math.ceil(self.confirm_after - now))

    def restart(self, now):
        self.due = False
        self.deadline = now + self.minutes*60 if self.enabled else None

    def configure(self, minutes, enabled, now):
        self.minutes, self.enabled = max(5, min(180, int(minutes))), bool(enabled)
        self.restart(now)

    def tick(self, now):
        if self.enabled and not self.due and self.deadline is not None and now >= self.deadline:
            self.due = True
            return True
        return False

    def snooze(self, now):
        if self.enabled:
            self.due, self.deadline = False, now+300

    def remaining(self, now):
        return max(0, math.ceil((self.deadline or now)-now))


def posture_advice(decision, variant=0, mode="screen"):
    if decision.state == "idle":
        return "尚未开启", "", ()
    if decision.state == "holding":
        return "短暂丢失，稍等画面恢复", "正在沿用上次位置，计时暂停。", ()
    if decision.state == "unavailable":
        return "当前看不清", "无法判断。", ("让面部回到镜头内，或调整背光。",)
    if decision.state in ("uncalibrated", "calibrating", "contrast_waiting", "learning"):
        return "等待校准", "", ()
    if not decision.reasons:
        return "当前变化未达到提醒条件", "", ()
    m = decision.metrics
    changed = lambda name: bool(m.get("condition_"+name))
    head_only = bool(m.get("head_only"))
    approach = m.get("approach_ratio", 1)-1
    face_distance = m.get("face_distance_change", 0)
    if not head_only and changed("approach_ratio") and abs(face_distance) > .08 and approach*face_distance > 0:
        size = "变大" if approach > 0 else "变小"
        return ("先确认座位与镜头距离", f"肩部与面部在画面中同时{size}。",
                ("回到校准时的座位距离。", "如果刚调整了座位或镜头，重新校准。"))
    cases = []
    def add(test, title, observation, steps):
        if test:
            cases.append((title, observation, steps))
    lower = changed("head_drop") or (changed("face_vertical") and m.get("face_vertical", 0) > 0) or (changed("head_vertical") and m.get("head_vertical", 0) > 0)
    add(lower, "头部位置比参考更低", "头部相对肩部降低" if changed("head_drop") else "头部在画面中下移",
        ("调整屏幕或书本高度，再自然抬回视线。", "调整后停留片刻，观察这一项是否回落。"))
    add(changed("face_vertical") and m.get("face_vertical", 0) < 0 or changed("head_vertical") and m.get("head_vertical", 0) < 0,
        "头部位置比参考更高", "头部在画面中上移", ("回到校准时的自然视线，不必继续仰头。", "确认屏幕或书本是否刚改变了高度。"))
    if changed("face_horizontal"):
        direction = "右" if m.get("face_horizontal", 0) > 0 else "左"
        opposite = "左" if direction == "右" else "右"
        add(True, f"头部向画面{direction}侧移动", f"头部水平位置向{direction}变化",
            (f"在预览中向{opposite}侧回到校准时的位置。", "确认正在看的内容是否偏在身体一侧。"))
    add(changed("head_shift") and not head_only, "头部偏离双肩中间", "头肩相对位置偏移",
        ("把正在看的内容移到身体正前方。", "让头部随身体自然回正，避免只转脖子。"))
    add(changed("face_roll_change"), "头部出现侧倾", "头部比参考更倾斜",
        ("把头自然回正，不要用力扳动颈部。", "检查是否正偏头看屏幕或书本。"))
    add(changed("shoulder_tilt") and not head_only, "两侧肩线不如参考平衡", "肩线倾斜增加",
        ("如果正用单侧手肘撑桌，先放下支撑。", "调整椅子或物品方向，让身体自然回正。"))
    add(changed("face_yaw_change"), "面部朝向发生变化", "面部左右朝向变化",
        ("把阅读内容放回正前方，再自然转回。", "如果正在看侧面的内容，连同椅子调整方向。"))
    add(changed("face_pitch_change"), "面部上下朝向发生变化", "面部上下朝向变化",
        ("确认是否正在切换屏幕与书本。",
         "如刚调整镜头或座位，重新校准。"))
    scale = m.get("face_scale_change", 0)
    add(changed("face_scale_change"), "面部投影大小发生变化", "面部在画面中"+("变大" if scale > 0 else "变小"),
        ("确认是否刚靠近或远离镜头，先回到参考距离。", "如果换了座位距离，重新校准。"))
    add(changed("head_forward") and not head_only, "头肩深度估计有变化", "模型估计的头肩相对深度变化",
        ("需要看清文字时，先放大文字，减少探身。", "如刚移动座位，先恢复距离或重新校准。"))
    sink = m.get("shoulder_sink", 0)
    add(changed("shoulder_sink") and not head_only, "肩部整体位置变了", "肩部整体"+("下移" if sink > 0 else "上移"),
        ("检查是否滑离靠背，先坐回椅面。" if sink > 0 else "先放松抬起的肩膀，检查桌面是否过高。", "如果调整了座椅高度，重新校准。"))
    add((changed("approach_ratio") or changed("face_growth")) and not head_only, "头肩投影比例变了", "头肩宽度或比例变化",
        ("确认是否转了身或移动了座位。", "先回到校准时的朝向与距离，再观察。"))
    if not cases:
        return "当前变化较小", "与本次校准参考接近。", ()
    title, observation, steps = cases[0]
    observations = [item[1] for item in cases[:2]]
    body = "观察到："+"；".join(observations)+"。"
    if not decision.reasons:
        body += "未达到提醒条件。"
    return title, body, steps
