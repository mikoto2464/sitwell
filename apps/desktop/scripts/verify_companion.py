"""Tray/feedback UI with simulated tray availability, no delivered notifications."""
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
from sitwell_desktop import __version__

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["SITWELL_DATA_DIR"] = str(ROOT/"tmp"/f"v{__version__}-companion-ui")
from PySide6.QtCore import QByteArray, QTimer
from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from sitwell_desktop.ui.main_window import MainWindow
from sitwell_desktop.ui.pages import Page

(ROOT / "output").mkdir(parents=True, exist_ok=True)  # screenshots


def main():
    app = QApplication([])
    if not QFontDatabase.families():
        for name in ("msyh.ttc", "msyhbd.ttc", "segoeui.ttf"):
            path = Path(os.environ.get("WINDIR", "C:/Windows"))/"Fonts"/name
            if path.exists():
                QFontDatabase.addApplicationFontFromData(QByteArray(path.read_bytes()))
    app.setFont(QFont("Microsoft YaHei UI", 10))
    window = MainWindow()
    window.timer.stop()
    window.tray.icon.isVisible = lambda: True
    from PySide6.QtWidgets import QSystemTrayIcon
    QSystemTrayIcon.isSystemTrayAvailable = lambda: True
    window.tray.icon.showMessage = lambda *args: None
    window.show()
    def save(widget, name):
        QTest.qWait(100)
        assert widget.grab().save(str(ROOT/"output"/f"SitWell-{__version__}-{name}.png"))
    try:
        def close_dialog():
            dialog = app.activeModalWidget()
            save(dialog, "close-choice")
            next(b for b in dialog.buttons() if b.text() == "后台运行").click()
        QTimer.singleShot(100, close_dialog)
        assert window._close_choice() == "background"
        assert window.background() and window.health.model.reminders["water"].enabled
        window.restore_window()
        window.quiet.toggle_quiet()
        save(window, "quiet-mode")
        assert window.tray.quiet_action.isChecked()
        window.quiet.toggle_quiet()
        session = window.store.start("demo", "screen")
        event = window.store.event(session, "alert", "合成验证：头部降低 / 头肩偏移 / 肩线变化", 10)
        window.store.checkpoint(session, window.session.engine, finish=True)
        window.feedback.set_latest(event)
        window.feedback.next_prompt_at = 0  # Isolated repeatable visual fixture.
        assert window.feedback.prompt(event)
        QTest.qWait(100)
        window.show_page(Page.POSTURE)
        window.pages.widget(Page.POSTURE).ensureWidgetVisible(window.feedback.panel)
        save(window, "feedback-inline")
        window.feedback.panel.buttons[1].click()
        save(window, "feedback-thanks")
        window.feedback.dismiss()
        window.open_latest_feedback()
        save(window, "feedback")
        window.feedback.save(event, "false_alarm")
        assert window.store.alert_reviews("demo")[0]["verdict"] == "false_alarm"
        save(window, "feedback-saved")
        window.records_page.filter_combo.setCurrentIndex(1)
        window.show_page(Page.RECORDS)
        save(window, "feedback-records")
        assert window.records_page.review_table.rowCount() > 0
        output = ROOT/"output"/f"verification-v{__version__}"
        output.mkdir(parents=True, exist_ok=True)
        report = dict(passed=True, source="isolated synthetic data, offscreen dialog, simulated tray, no desktop notifications",
            checks=["close choice", "background health reminders stay enabled", "restore", "quiet toggle", "local feedback persists", "feedback record source filter"])
        (output/"companion-ui.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report))
    finally:
        window.request_exit()


if __name__ == "__main__":
    main()
