import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QPoint
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget
from sitwell_desktop.ui.main_window import MainWindow
from dataclasses import replace
from sitwell_desktop.posture.engine import Decision, Features


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def home(app, tmp_path, monkeypatch):
    monkeypatch.setenv("SITWELL_DATA_DIR", str(tmp_path))
    clock = [100.]
    monkeypatch.setattr("sitwell_desktop.ui.dashboard.time.monotonic", lambda: clock[0])
    window = MainWindow()
    window.timer.stop()
    notices = []
    monkeypatch.setattr(window, "_notify_wellbeing", lambda *args: notices.append(args))
    yield window, clock, notices
    window.close()


def test_quiet_home_has_no_camera_calibration_or_posture_session(home):
    window, _, _ = home
    assert not window.active and window.worker is None
    assert window.calibration_dialog is None and window.session_id is None
    assert not window.details_toggle.isChecked()
    assert window.details_panel.isHidden()
    assert not window.store.sessions()
    assert not hasattr(window, "focus_timer")
    assert "尚未开启" in window.advice_title.text()
    assert window.pages.widget(window.PAGE_POSTURE).isAncestorOf(window.hold_spin)
    assert window.pages.widget(window.PAGE_HOME).isAncestorOf(window.home_links["health"])
    assert not window.pages.widget(window.PAGE_SETTINGS).isAncestorOf(window.hold_spin)
    assert window.notice.isHidden()


def test_health_reminders_work_without_camera_and_do_not_repeat(home):
    window, clock, notices = home
    clock[0] = 1900
    window._tick()
    assert window.water_reminder.due
    assert "到时间" in window.reminder_widgets["water"]["countdown"].text()
    assert len(notices) == 1 and not window.active
    window._tick()
    assert len(notices) == 1
    window._snooze_health("water")
    assert not window.water_reminder.due and window.water_reminder.deadline == 2200
    assert window.health_counts["water_count"] == 0
    clock[0] = 2200
    window._tick()
    assert len(notices) == 2
    window._acknowledge_health("water")
    assert window.health_counts["water_count"] == 1
    assert window.water_reminder.deadline == 4000
    assert not window.store.sessions()


def test_disabling_reminders_cancels_due_state_and_retains_other_schedule(home):
    window, clock, notices = home
    original_move = window.move_reminder.deadline
    window.reminder_widgets["water"]["enabled"].setChecked(False)
    assert not window.water_reminder.enabled
    assert window.move_reminder.deadline == original_move
    clock[0] = 2000
    window._tick()
    assert not notices
    window.reminder_widgets["water"]["enabled"].setChecked(True)
    assert window.water_reminder.deadline == 3800


def test_health_counts_and_legacy_preferences_survive_reopen(home):
    window, _, _ = home
    window._wellbeing_preferences.update(task="读完第二章", task_done=True, show_focus=True)
    window._acknowledge_health("move")
    window._save_settings()  # Posture preferences must not erase companion state.
    other = MainWindow()
    other.timer.stop()
    try:
        assert other.store.load_settings()["wellbeing"]["task"] == "读完第二章"
        assert other.health_counts["move_count"] == 1
        assert not other.reminder_widgets["move"]["done"].isEnabled()
        assert not other._acknowledge_health("move")
        assert set(other.home_cards) == {"posture", "health", "review", "records", "link", "settings"}
        assert other.calibration_dialog is None and not other.active
    finally:
        other.close()


def test_new_day_resets_daily_counts_and_home_shows_head_only_scope(home):
    window, _, _ = home
    window.health_counts["water_count"] = 3
    window.today = "2000-01-01"
    window._wellbeing_tick()
    assert window.health_counts["water_count"] == 0
    window.active = True
    try:
        window._render_coach(Decision("tracking", "", "", calibrated=True, metrics={"head_only": 1}))
        assert "只观察头部" in window.coach_status.text()
        assert "肩背未判断" in window.coach_scope.text()
    finally:
        window.active = False


def test_separate_pages_do_not_start_camera_and_clocks_continue_across_navigation(home):
    window, clock, _ = home
    assert window.pages.count() == 7
    for index in range(window.pages.count()):
        window._page(index)
        assert not window.active and window.worker is None and window.calibration_dialog is None
    window._page(window.PAGE_HEALTH)
    clock[0] = 1900
    window._tick()
    assert window.water_reminder.due
    window._page(window.PAGE_HOME)
    assert window.home_clocks["water"].text() == "待确认"


def test_page_transition_keeps_quick_navigation_and_finishes_at_origin(home, app):
    window, _, _ = home
    window.show()
    app.processEvents()
    pages = window.pages
    origin = pages.contentsRect().topLeft()

    window.home_links["health"].click()
    health = pages.currentWidget()
    assert health.pos() == origin + QPoint(14, 0)
    window.home_button.click()
    overview = pages.currentWidget()
    assert overview.pos() == origin + QPoint(-14, 0)
    assert health.pos() == origin and not health.graphicsEffect().isEnabled()

    window.home_links["link"].click()
    assert pages.currentIndex() == window.PAGE_LINK
    assert overview.pos() == origin and not overview.graphicsEffect().isEnabled()
    QTest.qWait(240)
    assert pages.currentWidget().pos() == origin
    assert not pages.currentWidget().graphicsEffect().isEnabled()

    window.home_button.click()
    window.resize(window.width() + 50, window.height())
    app.processEvents()
    assert overview.geometry() == pages.contentsRect()
    assert not overview.graphicsEffect().isEnabled()


def test_menu_cards_are_full_entry_points_and_back_returns_home(home):
    window, _, _ = home
    assert window.home_button.isHidden()
    assert window.findChild(QWidget, "sidebar") is None
    assert window.home_metrics["observed"].text() == "00:00"
    assert window.pages.widget(window.PAGE_LINK).isAncestorOf(window.phone_panel.widget)
    assert not window.pages.widget(window.PAGE_HEALTH).isAncestorOf(window.phone_panel.widget)
    for key, page in (("posture", window.PAGE_POSTURE), ("health", window.PAGE_HEALTH),
                      ("records", window.PAGE_RECORDS), ("link", window.PAGE_LINK),
                      ("settings", window.PAGE_SETTINGS), ("review", window.PAGE_REVIEW)):
        assert window.home_summaries[key].text()
        window.home_links[key].click()
        assert window.pages.currentIndex() == page and not window.home_button.isHidden()
        window.home_button.click()
        assert window.pages.currentIndex() == window.PAGE_HOME and window.home_button.isHidden()
    assert window.worker is None


def test_review_status_appears_on_home(home):
    window, _, _ = home
    summary = window.home_summaries["review"]
    assert summary.text() == ("今日尚未生成" if window.review_panel.available else "当前版本未含回顾模型")
    window.home_links["review"].click()
    assert window.pages.currentWidget().isAncestorOf(window.review_panel.button)
    window.review_panel.result = {"date": window.today, "generated_at": "08:30", "text": "喝水已确认 1 次。"}
    window.review_panel.day_changed()
    window.home_button.click()
    assert summary.text() == "今日 08:30 已生成"
    window.review_panel.clear()
    assert summary.text() == ("今日尚未生成" if window.review_panel.available else "当前版本未含回顾模型")


def test_head_only_scope_updates_immediately_even_while_advice_is_retained(home):
    window, clock, _ = home
    window.active = True
    try:
        full = Decision("tracking", "", "", calibrated=True)
        window._render_coach(full)
        title = window.advice_title.text()
        clock[0] += .1
        window._render_coach(Decision("holding", "", "", calibrated=True, metrics={"head_only": 1}))
        assert window.advice_title.text() == title
        assert "肩背未判断" in window.coach_scope.text()
        assert "只观察头部" in window.coach_status.text()
    finally:
        window.active = False


def test_presentation_hold_does_not_delay_detector_alert_and_manual_advice_is_immediate(home):
    window, clock, _ = home
    window.active = True
    try:
        reference = Features(.65, 0, 0, .3)
        window.engine.baseline = reference
        window.settings.hold_seconds = 2
        window._render_decision(window.engine.update(reference, 100))
        original = window.advice_title.text()
        bad = replace(reference, head_height=.1, head_offset=.5, shoulder_tilt=15)
        for tick in range(1, 24):
            clock[0] = 100+tick/10
            window._render_decision(window.engine.update(bad, clock[0]))
        assert window.engine.alert_count == 1
        assert "检测到姿态变化" in window.advice_title.text()
        for tick in range(24, 42):
            clock[0] = 100+tick/10
            window._render_decision(window.engine.update(bad, clock[0]))
        assert window.advice_title.text() != original
    finally:
        window.active = False
    window._render_coach(Decision("idle", "", ""))
    original = window.advice_title.text()
    window.last_decision = Decision("idle", "", "")
    assert window.advice_next.isHidden()
