"""Tray lifecycle, temporary quiet mode, and local alert feedback."""
import time
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QHBoxLayout, QPushButton, QTableWidgetItem, QDialog, QVBoxLayout, QLabel
from sitwell_desktop.ui.motion import fade_in


class CompanionMixin:
    def _init_companion(self):
        self.force_exit = False
        self.closed = False
        self.quiet_until = 0.
        self.posture_pause_until = 0.
        self.quiet_engine = None
        self.quiet_original_snooze = float("-inf")
        self.latest_alert_id = None
        self.notification_page = self.PAGE_HOME
        last = self.store.load_settings().get("feedback_prompt_last_epoch", 0)
        try:
            remaining = max(0., min(180., 180.-(time.time()-float(last)))) if last else 0.
        except (ValueError, TypeError):
            remaining = 0.
        self.feedback_next_at = time.monotonic()+remaining
        self.feedback_dialog = None
        self.feedback_pending = False
        self.feedback_schedule_serial = 0
        self.last_access_check = float("-inf")

    def _setup_tray(self):
        menu = QMenu(self)
        menu.addAction("返回坐伴", self._restore_window)
        self.guard_action = menu.addAction("开始坐姿守护…", self._tray_guard)
        self.quiet_action = menu.addAction("免打扰 30 分钟")
        self.quiet_action.setCheckable(True)
        self.quiet_action.triggered.connect(self._toggle_quiet)
        self.review_action = menu.addAction("反馈最近一次坐姿提醒", self._open_latest_feedback)
        menu.addSeparator()
        menu.addAction("退出坐伴", self._request_exit)
        self.tray.setContextMenu(menu)
        self.tray_menu = menu
        self.tray.activated.connect(lambda reason: self._restore_window() if reason in (
            self.tray.ActivationReason.Trigger, self.tray.ActivationReason.DoubleClick) else None)
        self.tray.messageClicked.connect(self._open_notification)
        self._sync_companion()

    def _restore_window(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _activate_existing_window(self):
        if self.closed or self.force_exit:
            return False
        self._restore_window()
        modal = QApplication.activeModalWidget()
        if modal is not None:
            modal.raise_()
            modal.activateWindow()
        return True

    def _check_background_access(self):
        from PySide6.QtWidgets import QSystemTrayIcon
        now = time.monotonic()
        if now-self.last_access_check < 1:
            return
        self.last_access_check = now
        if not self.closed and not self.force_exit and not self.isVisible() and (
                not self.tray.isVisible() or not QSystemTrayIcon.isSystemTrayAvailable()):
            self._restore_window()
            self._status("后台入口不可用，已恢复窗口。")

    def _open_notification(self):
        self._restore_window()
        self._page(self.notification_page)

    def _tray_guard(self):
        if self.active:
            self.stop()
        else:
            self._restore_window()
            self.start(demo=self.source_combo.currentIndex() == 1)
        self._sync_companion()

    def _request_exit(self):
        self.force_exit = True
        self.close()

    def _background(self):
        from PySide6.QtWidgets import QSystemTrayIcon
        if not self.tray.isVisible() or not QSystemTrayIcon.isSystemTrayAvailable():
            self._status("系统托盘不可用，请最小化窗口继续运行。")
            return False
        if self.calibration_dialog is not None:
            self._status("请先完成或取消校准，再转入后台。")
            return False
        self._persist_wellbeing()
        if self.feedback_dialog is not None:
            self.feedback_dialog.reject()
        self.hide()
        return True

    def _close_choice(self):
        dialog = QMessageBox(self)
        dialog.setWindowTitle("关闭坐伴窗口")
        dialog.setText("你希望坐伴继续在后台运行吗？")
        dialog.setInformativeText("后台运行会继续坐姿守护和健康提醒。退出会释放摄像头并停止提醒。")
        background = dialog.addButton("后台运行", QMessageBox.AcceptRole)
        exit_button = dialog.addButton("退出坐伴", QMessageBox.DestructiveRole)
        dialog.addButton("取消", QMessageBox.RejectRole)
        dialog.setDefaultButton(background)
        dialog.exec()
        return "background" if dialog.clickedButton() == background else "exit" if dialog.clickedButton() == exit_button else "cancel"

    def _quiet_active(self):
        return time.monotonic() < self.quiet_until

    def _update_quiet(self):
        now = time.monotonic()
        if self.quiet_until and now >= self.quiet_until:
            self.quiet_until = 0.
        if self.posture_pause_until and now >= self.posture_pause_until:
            self.posture_pause_until = 0.
        if self._quiet_active() or now < self.posture_pause_until:
            if self.quiet_engine is not self.engine:
                self.quiet_engine = self.engine
                self.quiet_original_snooze = self.engine.snoozed_until
            self.engine.snoozed_until = max(self.quiet_original_snooze,
                self.quiet_until if self._quiet_active() else float("-inf"),
                self.posture_pause_until if now < self.posture_pause_until else float("-inf"))
        elif self.quiet_engine is self.engine:
            self.engine.snoozed_until = self.quiet_original_snooze
            self.quiet_engine = None
        self._sync_companion()

    def _end_quiet(self):
        self.quiet_until = 0.
        self._update_quiet()

    def _pause_posture_reminders(self, minutes=None):
        self.posture_pause_until = float("inf") if minutes is None else time.monotonic()+minutes*60
        self._update_quiet()

    def _resume_posture_reminders(self):
        self.posture_pause_until = 0.
        self._update_quiet()

    def _toggle_quiet(self, *_):
        if self._quiet_active():
            self._end_quiet()
        else:
            self.quiet_until = time.monotonic()+1800
            self._update_quiet()
            self._sync_companion()

    def _sync_companion(self):
        quiet = self._quiet_active()
        self.snooze_button.setText("恢复提醒" if time.monotonic() < self.posture_pause_until else "暂停提醒")
        self.quiet_button.setText("恢复提醒（免打扰中）" if quiet else "免打扰 30 分钟")
        if hasattr(self, "quiet_action"):
            self.quiet_action.setChecked(quiet)
            self.guard_action.setText("暂停坐姿守护（释放相机）" if self.active else "开始坐姿守护…")
            self.review_action.setEnabled(self.latest_alert_id is not None)

    def _feedback_panel(self):
        from sitwell_desktop.ui.main_window import card, label, reserve_text
        box, col = card()
        box.setFixedHeight(260)
        policy = box.sizePolicy()
        policy.setRetainSizeWhenHidden(True)
        box.setSizePolicy(policy)
        self.feedback_heading = label("坐姿提醒", "cardTitle", True)
        self.feedback_status = label("", "muted", True)
        self.feedback_question = label("这次提醒有用吗？", wrap=True)
        reserve_text(self.feedback_heading, line_height=24)
        reserve_text(self.feedback_status, lines=3, line_height=20)
        reserve_text(self.feedback_question)
        col.addWidget(self.feedback_heading)
        col.addWidget(self.feedback_status)
        col.addWidget(self.feedback_question)
        self.feedback_buttons = []
        row = QHBoxLayout()
        for text, verdict in (("有用", "useful"), ("误报", "false_alarm")):
            button = QPushButton(text)
            policy = button.sizePolicy()
            policy.setRetainSizeWhenHidden(True)
            button.setSizePolicy(policy)
            button.clicked.connect(lambda _=False, value=verdict: self._answer_inline_feedback(value))
            row.addWidget(button)
            self.feedback_buttons.append(button)
        close = QPushButton("收起")
        close.clicked.connect(self._dismiss_feedback)
        row.addWidget(close)
        row.addStretch()
        col.addLayout(row)
        self.feedback_event = None
        self.feedback_serial = 0
        self.feedback_box = box
        box.hide()
        return box

    def _dismiss_feedback(self):
        self.feedback_schedule_serial += 1
        self.feedback_pending = False
        self.feedback_serial += 1
        self.feedback_event = None
        self.feedback_box.hide()

    def _show_alert_feedback(self, event_id):
        self.latest_alert_id = event_id
        if event_id is None:
            self._dismiss_feedback()
        if hasattr(self, "review_action"):
            self._sync_companion()

    def _present_inline_alert(self, event_id, ask=False):
        from sitwell_desktop.ui.main_window import local_date
        row = next((r for r in self.store.alert_reviews() if r["id"] == event_id), None)
        if row is None:
            return False
        if self.feedback_event is not None and not ask:
            return False
        self.feedback_serial += 1
        self.feedback_event = event_id if ask else None
        source = "演示" if row["source"] == "demo" else "坐姿"
        self.feedback_heading.setText(f"{source}提醒 · {local_date(row['created_at'])}")
        self.feedback_status.setText(row["detail"])
        self.feedback_question.setText("这次提醒有用吗？")
        self.feedback_question.setVisible(ask)
        for button in self.feedback_buttons:
            button.setVisible(ask)
        entering = self.feedback_box.isHidden()
        self.feedback_box.show()
        if entering:
            fade_in(self.feedback_box, duration=220, start_opacity=.48)
        return True

    def _open_latest_feedback(self):
        self._restore_window()
        self._page(self.PAGE_RECORDS)

    def _save_alert_feedback(self, event_id, verdict, notify=True):
        if event_id is None:
            return
        try:
            self.store.review_alert(event_id, verdict)
        except ValueError:
            self._status("这条提醒已不存在。")
            return
        self._refresh_feedback_records()
        if notify:
            self._status("谢谢反馈，这会帮助我们改进提醒。")

    def _answer_inline_feedback(self, verdict):
        if self.feedback_event is None:
            return
        self._save_alert_feedback(self.feedback_event, verdict, notify=False)
        self.feedback_event = None
        self.feedback_question.setText("谢谢反馈，这会帮助我们改进提醒。")
        for button in self.feedback_buttons:
            button.hide()
        serial = self.feedback_serial
        QTimer.singleShot(4000, self, lambda: self._dismiss_feedback() if serial == self.feedback_serial else None)

    def _schedule_feedback(self, event_id):
        if event_id is None or self.feedback_pending or time.monotonic() < self.feedback_next_at:
            return
        self.feedback_pending = True
        self.feedback_schedule_serial += 1
        serial = self.feedback_schedule_serial
        def present():
            if serial != self.feedback_schedule_serial:
                return
            self.feedback_pending = False
            if not self.closed:
                self._prompt_feedback(event_id)
        QTimer.singleShot(1500, self, present)

    def _prompt_feedback(self, event_id):
        if time.monotonic() < self.feedback_next_at or self._quiet_active():
            return False
        if not self._present_inline_alert(event_id, ask=True):
            return False
        self.feedback_next_at = time.monotonic()+180
        self.store.save_settings({"feedback_prompt_last_epoch": time.time()})
        return True

    def _feedback_records(self):
        from sitwell_desktop.ui.main_window import card, label
        box, col = card()
        row = QHBoxLayout()
        row.addWidget(label("坐姿提醒反馈 · 最近 100 条", "cardTitle"))
        row.addStretch()
        for text, verdict in (("选中：有用", "useful"), ("选中：误报", "false_alarm")):
            button = QPushButton(text)
            button.clicked.connect(lambda _=False, value=verdict: self._review_selected(value))
            row.addWidget(button)
        col.addLayout(row)
        self.review_table = self._table(["时间", "来源", "触发原因", "反馈"])
        col.addWidget(self.review_table)
        return box

    def _review_selected(self, verdict):
        selected = self.review_table.selectedItems()
        if selected:
            self._save_alert_feedback(selected[0].data(Qt.UserRole), verdict)

    def _refresh_feedback_records(self):
        from sitwell_desktop.ui.main_window import local_date
        rows = self.store.alert_reviews(self._filter())
        self.review_table.setRowCount(0)
        for i, row in enumerate(rows):
            self.review_table.insertRow(i)
            for j, value in enumerate((local_date(row["created_at"]), "演示" if row["source"] == "demo" else "真实摄像头", row["detail"],
                {"useful": "有用", "false_alarm": "误报"}.get(row["verdict"], "待反馈"))):
                item = QTableWidgetItem(value)
                item.setData(Qt.UserRole, row["id"])
                self.review_table.setItem(i, j, item)
