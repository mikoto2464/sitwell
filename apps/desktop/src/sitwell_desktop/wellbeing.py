"""Local companion clocks and gentle, non-diagnostic posture suggestions.

Everything here is Qt-free. When signed in, ``HealthReminders.mirror`` applies the
server's authoritative reminder state (see ``sitwell_desktop.cloud.sync``).
"""
from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from sitwell_protocol import CONFIRM_COOLDOWN_SECONDS

#: A server deadline this close to the deadline a reminder already fired for is the
#: same due period (clock skew / round trip), so it must not re-arm the notification.
MIRROR_TOLERANCE_SECONDS = 45.
REMINDER_KINDS: tuple[str, ...] = ("water", "move")
DEFAULT_MINUTES = {"water": 30, "move": 45}
MINUTES_RANGE = (5, 180)
REMINDER_NOTICES = {
    "water": ("坐伴 · 喝点水", "手边有水的话，喝几口吧。"),
    "move": ("坐伴 · 起身活动", "方便时换个姿势，起身走动一小会儿。"),
}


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
    fired_deadline: float | None = None  # Deadline of the period that last became due.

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
            self.fired_deadline = self.deadline
            return True
        return False

    def snooze(self, now):
        if self.enabled:
            self.due, self.deadline = False, now+300

    def remaining(self, now):
        return max(0, math.ceil((self.deadline or now)-now))

    def mirror(self, minutes, enabled, deadline, confirm_after, now) -> bool:
        """Adopt server state (deadline/confirm_after already on this monotonic clock).

        A due reminder stays due (without firing again) unless the server moved its
        deadline into the future for a different period, e.g. a phone confirmation
        or snooze. Returns True when anything visible changed.
        """
        before = (self.minutes, self.enabled, self.due, self.deadline, self.confirm_after)
        self.minutes, self.enabled = max(5, min(180, int(minutes))), bool(enabled)
        if not self.enabled or deadline is None:
            self.deadline, self.due = None, False
        elif self.due:
            same_period = (self.fired_deadline is not None
                           and abs(deadline - self.fired_deadline) <= MIRROR_TOLERANCE_SECONDS)
            if deadline > now and not same_period:
                self.deadline, self.due = deadline, False
        elif not (self.fired_deadline is not None and deadline <= now
                  and abs(deadline - self.fired_deadline) <= MIRROR_TOLERANCE_SECONDS):
            # (Otherwise: already handled locally, e.g. snoozed while the server lags; keep ours.)
            self.deadline = deadline
        self.confirm_after = max(now, confirm_after) if confirm_after > now else 0.
        after = (self.minutes, self.enabled, self.due, self.deadline, self.confirm_after)
        return any(a != b if not isinstance(a, float) or not isinstance(b, float) else abs(a - b) > 1
                   for a, b in zip(before, after))


def _bounded(value: Any, default: int, low: int, high: int) -> int:
    try:
        return max(low, min(high, int(value)))
    except (TypeError, ValueError):
        return default


class HealthReminders:
    """Water/move reminders, today's confirmation counts and confirmation cooldowns.

    ``now`` is a monotonic clock; ``wall_now`` is epoch seconds (persisted cooldowns).
    Unknown keys in the stored preference dict are preserved on save.
    """

    def __init__(self, prefs: dict[str, Any] | None, now: float, wall_now: float, today: str):
        prefs = dict(prefs) if isinstance(prefs, dict) else {}
        self._preferences = prefs
        self.reminders = {
            kind: Reminder(_bounded(prefs.get(f"{kind}_minutes", DEFAULT_MINUTES[kind]), DEFAULT_MINUTES[kind], *MINUTES_RANGE),
                           bool(prefs.get(f"{kind}_enabled", True)))
            for kind in REMINDER_KINDS}
        for reminder in self.reminders.values():
            reminder.restart(now)
        raw_expiry = prefs.get("confirmation_expiry", {})
        self.confirmation_expiry: dict[str, float] = {}
        for kind, reminder in self.reminders.items():
            expiry = raw_expiry.get(kind) if isinstance(raw_expiry, dict) else None
            if isinstance(expiry, (int, float)) and math.isfinite(expiry) and expiry > wall_now:
                remaining = min(CONFIRM_COOLDOWN_SECONDS, expiry - wall_now)
                reminder.confirm_after = now + remaining
                self.confirmation_expiry[kind] = wall_now + remaining
        self.today = today
        self.counts = {f"{kind}_count": _bounded(prefs.get(f"{kind}_count", 0), 0, 0, 9999) if prefs.get("day") == today else 0
                       for kind in REMINDER_KINDS}

    def reminder(self, kind: str) -> Reminder:
        return self.reminders[kind]

    def count(self, kind: str) -> int:
        return self.counts[f"{kind}_count"]

    def preferences(self) -> dict[str, Any]:
        for kind, reminder in self.reminders.items():
            self._preferences[f"{kind}_minutes"] = reminder.minutes
            self._preferences[f"{kind}_enabled"] = reminder.enabled
        self._preferences.update(day=self.today, confirmation_expiry=dict(self.confirmation_expiry), **self.counts)
        return self._preferences

    def roll_day(self, today: str) -> bool:
        """Reset daily counts when the local date changes."""
        if today == self.today:
            return False
        self.today = today
        self.counts = {f"{kind}_count": 0 for kind in REMINDER_KINDS}
        return True

    def tick(self, now: float) -> list[str]:
        """Return reminders that became due at ``now`` (each fires once)."""
        return [kind for kind, reminder in self.reminders.items() if reminder.tick(now)]

    def configure(self, kind: str, minutes: int, enabled: bool, now: float) -> bool:
        reminder = self.reminders[kind]
        if (int(minutes), bool(enabled)) == (reminder.minutes, reminder.enabled):
            return False
        reminder.configure(minutes, enabled, now)
        return True

    def snooze(self, kind: str, now: float) -> None:
        self.reminders[kind].snooze(now)

    def mirror(self, kind: str, minutes: int, enabled: bool, deadline: float | None, confirm_after: float,
               now: float, wall_now: float) -> bool:
        """Apply the server's reminder state for ``kind`` (see ``Reminder.mirror``)."""
        changed = self.reminders[kind].mirror(minutes, enabled, deadline, confirm_after, now)
        remaining = self.reminders[kind].confirmation_remaining(now)
        if remaining:
            self.confirmation_expiry[kind] = wall_now + remaining
        else:
            self.confirmation_expiry.pop(kind, None)
        return changed

    def set_counts(self, counts: dict[str, int]) -> bool:
        """Replace today's counts (e.g. from the server's all-device summary)."""
        new = {f"{kind}_count": max(0, int(counts.get(kind, 0))) for kind in REMINDER_KINDS}
        if new == self.counts:
            return False
        self.counts = new
        return True

    def confirm(self, kind: str, now: float, wall_now: float,
                persist: Callable[[bool, dict[str, Any]], None]) -> bool:
        """Record a confirmation; ``persist(was_due, preferences)`` must store it.

        Returns False during the confirmation cooldown. If ``persist`` raises,
        counts and cooldowns are rolled back and the exception propagates.
        """
        reminder = self.reminders[kind]
        if reminder.confirmation_remaining(now):
            return False
        was_due = reminder.due
        previous_expiry = self.confirmation_expiry.get(kind)
        self.confirmation_expiry[kind] = wall_now + CONFIRM_COOLDOWN_SECONDS
        self.counts[f"{kind}_count"] += 1
        try:
            persist(was_due, self.preferences())
        except Exception:
            self.counts[f"{kind}_count"] -= 1
            if previous_expiry is None:
                self.confirmation_expiry.pop(kind)
            else:
                self.confirmation_expiry[kind] = previous_expiry
            raise
        reminder.confirm_after = now + CONFIRM_COOLDOWN_SECONDS
        reminder.restart(now)
        return True


def posture_advice(decision):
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
    def changed(name):
        return bool(m.get("condition_"+name))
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
