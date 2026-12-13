"""The quiet home screen. Health tools work independently of the camera."""
from datetime import datetime
import time
import math

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QPushButton, QComboBox, QSpinBox, QCheckBox)

from sitwell_desktop.wellbeing import CONFIRM_COOLDOWN_SECONDS, Reminder, AdvicePresenter, posture_advice
from sitwell_desktop.ui.motion import fade_in
from sitwell_desktop.ui.phone_panel import PhonePanel


class PostureIllustration(QWidget):
    """A schematic of the head and shoulders watched by the posture tool."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(216, 158)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        center = QPointF(108, 79)
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor("#377779"), 1))
        painter.drawEllipse(center, 77, 77)
        painter.drawEllipse(center, 65, 65)
        painter.setBrush(QColor("#2c6668"))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(center, 54, 54)

        outline = QPainterPath(QPointF(70, 113))
        outline.cubicTo(72, 96, 80, 89, 97, 86)
        outline.cubicTo(101, 83, 102, 78, 102, 74)
        outline.lineTo(114, 74)
        outline.cubicTo(114, 78, 115, 83, 119, 86)
        outline.cubicTo(136, 89, 144, 96, 146, 113)
        painter.setPen(QPen(QColor("#a5d7d0"), 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        painter.setBrush(Qt.NoBrush)
        painter.drawPath(outline)
        painter.drawEllipse(QRectF(90, 37, 36, 40))

        guides = QPainterPath()
        for x, y, inward, down in ((60, 32, 1, 1), (156, 32, -1, 1),
                                   (60, 122, 1, -1), (156, 122, -1, -1)):
            guides.moveTo(x, y + 12 * down)
            guides.lineTo(x, y)
            guides.lineTo(x + 12 * inward, y)
        painter.setPen(QPen(QColor("#80c8be"), 1.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        painter.drawPath(guides)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#c0f0de"))
        for x, y in ((101, 54), (115, 54), (108, 62), (82, 94), (134, 94)):
            painter.drawEllipse(QPointF(x, y), 2.7, 2.7)


class DashboardMixin:
    def _init_wellbeing(self, saved):
        prefs = saved.get("wellbeing", {})
        prefs = prefs if isinstance(prefs, dict) else {}
        self._wellbeing_preferences = dict(prefs)
        def number(key, default, low, high):
            try:
                return max(low, min(high, int(prefs.get(key, default))))
            except (ValueError, TypeError):
                return default
        self.water_reminder = Reminder(number("water_minutes", 30, 5, 180), bool(prefs.get("water_enabled", True)))
        self.move_reminder = Reminder(number("move_minutes", 45, 5, 180), bool(prefs.get("move_enabled", True)))
        now = time.monotonic()
        self.water_reminder.restart(now)
        self.move_reminder.restart(now)
        raw_expiry = prefs.get("confirmation_expiry", {})
        wall_now = time.time()
        self._confirmation_expiry = {}
        for kind, model in (("water", self.water_reminder), ("move", self.move_reminder)):
            expiry = raw_expiry.get(kind) if isinstance(raw_expiry, dict) else None
            if isinstance(expiry, (int, float)) and math.isfinite(expiry) and expiry > wall_now:
                remaining = min(CONFIRM_COOLDOWN_SECONDS, expiry - wall_now)
                model.confirm_after = now + remaining
                self._confirmation_expiry[kind] = wall_now + remaining
        self.today = datetime.now().date().isoformat()
        self.health_counts = {name: number(name, 0, 0, 9999) if prefs.get("day") == self.today else 0
                              for name in ("water_count", "move_count")}
        self.advice_variant = 0
        self.last_wellbeing_second = None
        self.advice_presenter = AdvicePresenter()
        self.coach_lifecycle = None
        self.desktop_summary = {}

    def _section_page(self, title):
        page = QWidget()
        page.setObjectName("canvas")
        outer = QVBoxLayout(page)
        outer.setContentsMargins(0, 0, 2, 0)
        outer.setSpacing(18)
        outer.addLayout(self._heading(title, ""))
        return page, outer

    def _home_page(self):
        from sitwell_desktop.ui.main_window import label, card
        page, outer = self._section_page("健康概览")
        grid = QGridLayout()
        grid.setSpacing(18)
        self.home_cards, self.home_summaries, self.home_links = {}, {}, {}
        modules = (
            ("posture", "AI 坐姿陪伴", self.PAGE_POSTURE),
            ("health", "健康提醒", self.PAGE_HEALTH),
            ("review", "AI 今日回顾", self.PAGE_REVIEW),
            ("records", "观察记录", self.PAGE_RECORDS),
            ("link", "双端连接", self.PAGE_LINK),
            ("settings", "通用设置", self.PAGE_SETTINGS),
        )
        for i, (key, title, destination) in enumerate(modules):
            button = QPushButton()
            button.setObjectName("menuCard")
            button.setProperty("featured", key == "posture")
            button.setAccessibleName(title)
            button.setCursor(Qt.PointingHandCursor)
            button.setMinimumHeight(220 if i < 2 else 112)
            panel = QHBoxLayout(button)
            panel.setContentsMargins(24, 20, 24, 20)
            content = QVBoxLayout()
            panel.addLayout(content, 1)
            content.setSpacing(10)
            heading = label(title, "menuHeading")
            arrow = label("›", "menuArrow")
            summary = label("", "menuSummary", True)
            heading.setAttribute(Qt.WA_TransparentForMouseEvents)
            summary.setAttribute(Qt.WA_TransparentForMouseEvents)
            arrow.setAttribute(Qt.WA_TransparentForMouseEvents)
            header = QHBoxLayout()
            header.addWidget(heading)
            header.addStretch()
            header.addWidget(arrow)
            content.addLayout(header)
            if key == "health":
                clocks = QHBoxLayout()
                clocks.setSpacing(12)
                self.home_clocks = {}
                for timer, caption in (("water", "喝水"), ("move", "起身")):
                    tile, col = card()
                    tile.setObjectName("homeClockTile")
                    tile.setProperty("kind", timer)
                    tile.setAttribute(Qt.WA_TransparentForMouseEvents)
                    col.setContentsMargins(12, 8, 12, 8)
                    col.setSpacing(1)
                    col.addWidget(label(caption, "muted"))
                    self.home_clocks[timer] = label("—", "homeClock")
                    col.addWidget(self.home_clocks[timer])
                    clocks.addWidget(tile, 1)
                content.addLayout(clocks)
            content.addWidget(summary)
            content.addStretch()
            if key == "posture":
                call = label("打开坐姿陪伴  →", "heroAction")
                call.setAttribute(Qt.WA_TransparentForMouseEvents)
                content.addWidget(call, alignment=Qt.AlignLeft)
                arrow.hide()
                panel.addWidget(PostureIllustration(), alignment=Qt.AlignVCenter)
            button.clicked.connect(lambda _=False, index=destination: self._page(index))
            if i < 2:
                grid.addWidget(button, 0, i * 2, 1, 2)
            else:
                grid.addWidget(button, 1, i - 2)
            self.home_cards[key] = self.home_links[key] = button
            self.home_summaries[key] = summary
        for column in range(4):
            grid.setColumnStretch(column, 1)
        review_summary = self.home_summaries["review"]
        self.review_panel.status_changed.connect(review_summary.setText)
        review_summary.setText(self.review_panel.home_status())
        outer.addLayout(grid)
        overview, overview_layout = card()
        overview.setObjectName("todayOverview")
        metrics = QHBoxLayout()
        metrics.addWidget(label("今日记录", "cardTitle"), 1)
        self.home_metrics = {}
        for key, caption in (("observed", "有效观察"), ("alerts", "坐姿提醒"), ("activity", "起身确认")):
            cell = QVBoxLayout()
            cell.setSpacing(3)
            value = label("—", "overviewValue")
            cell.addWidget(value)
            cell.addWidget(label(caption, "muted"))
            metrics.addLayout(cell, 1)
            self.home_metrics[key] = value
        overview_layout.addLayout(metrics)
        outer.addWidget(overview)
        outer.addStretch(1)
        return page

    def _posture_page(self):
        from sitwell_desktop.ui.main_window import label, card, reserve_text, VideoCanvas, Sparkline
        page, outer = self._section_page("坐姿陪伴")
        self.source_badge = label("摄像头未开启", "badge")
        reserve_text(self.source_badge, line_height=38)
        outer.addWidget(self.source_badge, alignment=Qt.AlignRight)
        hero, col = card()
        hero.setObjectName("coachCard")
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
        self.advice_steps = []
        self.advice_numbers = []
        for i in range(3):
            step = QHBoxLayout()
            number = label(f"0{i+1}", "stepNumber")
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
        self.start_button.clicked.connect(self._toggle)
        controls.addWidget(self.start_button)
        self.calibrate_button = QPushButton("重新校准")
        self.calibrate_button.setEnabled(False)
        self.calibrate_button.clicked.connect(lambda: self._calibrate("重新校准"))
        controls.addWidget(self.calibrate_button)
        controls.addStretch()
        col.addLayout(controls)
        tools = QHBoxLayout()
        self.advice_next = QPushButton("换个小建议")
        self.advice_next.clicked.connect(self._next_advice)
        self.advice_next.hide()
        self.snooze_button = QPushButton("暂停提醒")
        self.snooze_button.clicked.connect(self._snooze)
        self.snooze_button.setEnabled(False)
        tools.addWidget(self.snooze_button)
        tools.addStretch()
        col.addLayout(tools)
        outer.addWidget(hero)

        self.details_toggle = QPushButton("查看摄像头预览与检测详情")
        self.details_toggle.setCheckable(True)
        outer.addWidget(self.details_toggle, alignment=Qt.AlignLeft)
        self.details_panel, detail = card()
        self.details_panel.hide()
        self.details_toggle.toggled.connect(self._toggle_details)
        controls = QHBoxLayout()
        self.source_combo = QComboBox()
        self.source_combo.addItems(["真实摄像头", "演示模式（合成数据）"])
        controls.addWidget(self.source_combo)
        self.camera_spin = QSpinBox()
        self.camera_spin.setRange(0, 9)
        self.camera_spin.setPrefix("摄像头 ")
        controls.addWidget(self.camera_spin)
        self.source_combo.currentIndexChanged.connect(lambda i: self.camera_spin.setEnabled(i == 0 and not self.active))
        self.fps_label = label("等待输入", "muted")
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
        from PySide6.QtWidgets import QProgressBar
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(6)
        readings.addWidget(self.progress)
        self.progress_text = label("", "muted", True)
        reserve_text(self.progress_text, lines=2, line_height=20)
        readings.addWidget(self.progress_text)
        self.measure_labels, self.measure_names = [], []
        grid = QGridLayout()
        for i in range(8):
            name, value = label("", "muted"), label("—")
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
        detail.addWidget(self.tracking_caption)
        self.sparkline = Sparkline()
        detail.addWidget(self.sparkline)
        stats = QHBoxLayout()
        self.stat_values = []
        for title in ("有效观察", "偏离累计", "本次提醒"):
            stats.addWidget(label(title, "muted"))
            value = label("0")
            self.stat_values.append(value)
            stats.addWidget(value)
        detail.addLayout(stats)
        outer.addWidget(self.details_panel)
        preferences_button = QPushButton("坐姿设置")
        self.posture_settings_button = preferences_button
        preferences_button.setCheckable(True)
        outer.addWidget(preferences_button, alignment=Qt.AlignLeft)
        preferences = self._posture_preferences()
        preferences.hide()
        preferences_button.toggled.connect(preferences.setVisible)
        preferences_button.toggled.connect(lambda checked: QTimer.singleShot(0, self,
            lambda: self.pages.widget(self.PAGE_POSTURE).ensureWidgetVisible(preferences, 0, 16)) if checked else None)
        self.posture_preferences_panel = preferences
        outer.addWidget(preferences)
        outer.addWidget(self._feedback_panel())
        outer.addStretch(1)
        return page

    def _health_page(self):
        from sitwell_desktop.ui.main_window import label, card
        from PySide6.QtWidgets import QProgressBar
        page, outer = self._section_page("健康提醒")
        health = QHBoxLayout()
        health.setSpacing(16)
        self.reminder_widgets = {}
        for key, title, action, model in (
            ("water", "喝水", "我喝过了", self.water_reminder),
            ("move", "起身活动", "已活动", self.move_reminder),
        ):
            box, content = card()
            box.setObjectName("reminderCard")
            box.setProperty("kind", key)
            content.setContentsMargins(24, 22, 24, 20)
            content.setSpacing(12)
            row = QHBoxLayout()
            row.addWidget(label(title, "menuHeading"))
            row.addStretch()
            enabled = QCheckBox("提醒")
            enabled.setChecked(model.enabled)
            row.addWidget(enabled)
            content.addLayout(row)
            countdown = label("", "reminderClock")
            content.addWidget(countdown)
            progress = QProgressBar()
            progress.setObjectName("reminderProgress")
            progress.setProperty("kind", key)
            progress.setRange(0, 1000)
            progress.setTextVisible(False)
            progress.setFixedHeight(6)
            content.addWidget(progress)
            hint = label("", "muted")
            content.addWidget(hint)
            row = QHBoxLayout()
            done = QPushButton(action)
            done.setObjectName("primary")
            done.clicked.connect(lambda _=False, k=key: self._acknowledge_health(k))
            row.addWidget(done)
            later = QPushButton("稍后 5 分钟")
            later.clicked.connect(lambda _=False, k=key: self._snooze_health(k))
            row.addWidget(later)
            content.addLayout(row)
            row = QHBoxLayout()
            row.addWidget(label("间隔", "muted"))
            minutes = QSpinBox()
            minutes.setRange(5, 180)
            minutes.setValue(model.minutes)
            minutes.setSuffix(" 分钟")
            row.addWidget(minutes)
            row.addStretch()
            content.addLayout(row)
            self.reminder_widgets[key] = dict(enabled=enabled, minutes=minutes, countdown=countdown,
                                              progress=progress, hint=hint, later=later, done=done, action=action)
            enabled.toggled.connect(self._save_wellbeing_preferences)
            minutes.valueChanged.connect(self._save_wellbeing_preferences)
            health.addWidget(box, 1)
        box, content = card()
        row = QHBoxLayout()
        row.addWidget(label("今日确认", "cardTitle"))
        self.health_summary = label("", "dailySummary", True)
        row.addWidget(self.health_summary, 1)
        content.addLayout(row)
        outer.addLayout(health)
        outer.addWidget(box)
        outer.addStretch(1)
        return page

    def _review_page(self):
        page, outer = self._section_page("AI 今日回顾")
        outer.addWidget(self.review_panel.widget)
        outer.addStretch(1)
        return page

    def _link_page(self):
        page, outer = self._section_page("双端连接")
        self.phone_panel = PhonePanel()
        outer.addWidget(self.phone_panel.widget)
        outer.addStretch(1)
        return page

    def _toggle_details(self, checked):
        self.details_panel.setVisible(checked)
        self.details_toggle.setText("收起摄像头预览与检测详情" if checked else "查看摄像头预览与检测详情")
        target = self.details_panel if checked else self.advice_title
        QTimer.singleShot(0, self, lambda: self.pages.widget(self.PAGE_POSTURE).ensureWidgetVisible(target, 0, 16))

    def _next_advice(self):
        self.advice_variant += 1
        self._render_coach(self.last_decision, force=True)

    def _render_coach(self, decision, now=None, force=False):
        self.source_badge.setVisible(self.active)
        self.advice_next.setEnabled(not decision.reasons and decision.state in ("idle", "tracking", "snoozed", "ready"))
        self.advice_next.setToolTip("画面变化时优先显示对应建议；平稳时可切换通用小建议。")
        lifecycle = (self.active, decision.state in ("uncalibrated", "calibrating", "contrast_waiting", "learning"))
        recovered = decision.calibrated and not decision.reasons and not decision.metrics.get("positions_held") and decision.metrics.get("recovery_seconds", 0) >= .8
        force = force or lifecycle != self.coach_lifecycle or recovered
        self.coach_lifecycle = lifecycle
        candidate = posture_advice(decision, self.advice_variant, self.settings.mode)
        title, body, steps = self.advice_presenter.choose(candidate, time.monotonic() if now is None else now, force)
        if decision.reasons and not steps and title.startswith("当前变化"):
            title, body = "检测到姿态变化", ""
        self.advice_title.setText(title)
        self.advice_body.setText(body)
        for i, widget in enumerate(self.advice_steps):
            text = steps[i] if i < len(steps) else ""
            widget.setText(text)
            widget.setVisible(bool(text))
            self.advice_numbers[i].setVisible(bool(text))
        self.advice_body.setVisible(bool(body))
        if not self.active:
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
        self._render_posture_overview(status)

    def _render_posture_overview(self, status):
        from sitwell_desktop.ui.main_window import duration
        text = status
        if self.active:
            text += f"\n本次观察 {duration(self.engine.valid_seconds)}  ·  提醒 {self.engine.alert_count} 次"
        self.home_summaries["posture"].setText(text)

    def _persist_wellbeing(self):
        self.store.save_settings({"wellbeing": self._current_wellbeing_preferences()})

    def _current_wellbeing_preferences(self):
        self._wellbeing_preferences.update(
            water_minutes=self.water_reminder.minutes, water_enabled=self.water_reminder.enabled,
            move_minutes=self.move_reminder.minutes, move_enabled=self.move_reminder.enabled,
            day=self.today, confirmation_expiry=dict(self._confirmation_expiry), **self.health_counts)
        return self._wellbeing_preferences

    def _save_wellbeing_preferences(self, *_):
        now = time.monotonic()
        for key, model in (("water", self.water_reminder), ("move", self.move_reminder)):
            widgets = self.reminder_widgets[key]
            values = widgets["minutes"].value(), widgets["enabled"].isChecked()
            if values != (model.minutes, model.enabled):
                model.configure(*values, now)
        self._persist_wellbeing()
        self._render_wellbeing(now)

    def _notify_wellbeing(self, title, text):
        if self._quiet_active():
            return
        self.notification_page = self.PAGE_HEALTH
        if self.settings.sound:
            from PySide6.QtWidgets import QApplication
            QApplication.beep()
        if self.tray.isVisible():
            self.tray.showMessage(title, text, self.tray.MessageIcon.Information, 5000)

    def _acknowledge_health(self, key, source="desktop"):
        model = self.water_reminder if key == "water" else self.move_reminder
        now = time.monotonic()
        self._wellbeing_tick(now)
        if model.confirmation_remaining(now):
            return False
        was_due = model.due
        previous_expiry = self._confirmation_expiry.get(key)
        self._confirmation_expiry[key] = time.time() + CONFIRM_COOLDOWN_SECONDS
        self.health_counts[key+"_count"] += 1
        try:
            self.store.confirm_health(key, source, was_due, self._current_wellbeing_preferences())
        except Exception:
            self.health_counts[key+"_count"] -= 1
            if previous_expiry is None:
                self._confirmation_expiry.pop(key)
            else:
                self._confirmation_expiry[key] = previous_expiry
            raise
        model.confirm_after = now + CONFIRM_COOLDOWN_SECONDS
        model.restart(now)
        self.phone_panel.finish_reminder(key, source, model.confirm_after)
        self._render_wellbeing(now)
        fade_in(self.health_summary, duration=200)
        return True

    def _snooze_health(self, key):
        (self.water_reminder if key == "water" else self.move_reminder).snooze(time.monotonic())
        self._render_wellbeing(time.monotonic())

    def _wellbeing_tick(self, now=None):
        now = time.monotonic() if now is None else now
        changed = False
        today = datetime.now().date().isoformat()
        if today != self.today:
            self.today = today
            self.health_counts = dict(water_count=0, move_count=0)
            self._persist_wellbeing()
            self.review_panel.day_changed()
        if self.water_reminder.tick(now):
            changed = True
            self._notify_wellbeing("坐伴 · 喝点水", "手边有水的话，喝几口吧。")
        if self.move_reminder.tick(now):
            changed = True
            self._notify_wellbeing("坐伴 · 起身活动", "方便时换个姿势，起身走动一小会儿。")
        if changed or int(now) != self.last_wellbeing_second:
            self._render_wellbeing(now)
            self.last_wellbeing_second = int(now)

    def _render_wellbeing(self, now):
        from sitwell_desktop.ui.main_window import duration
        for key, model in (("water", self.water_reminder), ("move", self.move_reminder)):
            widgets = self.reminder_widgets[key]
            remaining = model.remaining(now)
            widgets["countdown"].setText("到时间了" if model.due else "已暂停" if not model.enabled else duration(remaining))
            widgets["countdown"].setStyleSheet("color: #9a5418;" if model.due else "")
            widgets["hint"].setText("等待确认" if model.due else "距离下次提醒" if model.enabled else "可手动记录")
            elapsed = 1 - remaining / (model.minutes * 60) if model.enabled else 0
            widgets["progress"].setValue(int(1000 * max(0, min(1, elapsed))))
            widgets["later"].setEnabled(model.enabled and model.due)
            cooldown = model.confirmation_remaining(now)
            widgets["done"].setEnabled(cooldown == 0)
            widgets["done"].setText(f"{duration(cooldown)} 后可确认" if cooldown else widgets["action"])
        self.health_summary.setText(f"喝水 {self.health_counts['water_count']} 次     ·     起身 {self.health_counts['move_count']} 次")
        self._render_home_overview(now)

    def _render_home_overview(self, now):
        from sitwell_desktop.ui.main_window import duration
        def reminder_text(model):
            return "待确认" if model.due else duration(model.remaining(now)) if model.enabled else "已关闭"

        for key, model in (("water", self.water_reminder), ("move", self.move_reminder)):
            self.home_clocks[key].setText(reminder_text(model))
        self.home_summaries["health"].setText(
            f"今日确认  喝水 {self.health_counts['water_count']} 次  ·  起身 {self.health_counts['move_count']} 次")
        summary = self.store.today_camera_summary(self.session_id if self.active and self.source == "camera" else None,
                                                 self.engine)
        self.desktop_summary = dict(date=self.today, **summary, **self.health_counts,
                                    observing=self.active and self.source == "camera")
        self.home_metrics["observed"].setText(duration(summary["valid_seconds"]))
        self.home_metrics["alerts"].setText(f"{summary['alerts']} 次")
        self.home_metrics["activity"].setText(f"{self.health_counts['move_count']} 次")
        self.home_summaries["records"].setText(
            f"今日 {summary['sessions']} 次真实观察\n偏离累计 {duration(summary['deviation_seconds'])}")
        connection = self.phone_panel.connection_text()
        self.home_summaries["link"].setText(connection)
        quiet = "免打扰中" if self._quiet_active() else "免打扰未开启"
        sound = "提醒声音已开启" if self.settings.sound else "提醒声音已关闭"
        self.home_summaries["settings"].setText(f"{sound}\n{quiet}")
