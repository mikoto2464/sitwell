"""Save reproducible demo-only screenshots and exercise both calibration stages."""
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
from sitwell_desktop import __version__

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["SITWELL_DATA_DIR"] = str(ROOT / "tmp" / f"v{__version__}-ui-workflow")

from PySide6.QtCore import QByteArray
from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from sitwell_desktop.posture.engine import Decision, extract_features
from sitwell_desktop.posture.head import head_overlay
from sitwell_desktop.ui.main_window import MainWindow
from sitwell_desktop.vision.demo import demo_points
from sitwell_desktop.vision.tracking import ObservationTracker, point_copy

(ROOT / "output").mkdir(parents=True, exist_ok=True)  # screenshots


def main():
    app = QApplication.instance() or QApplication([])
    if not QFontDatabase.families():
        for name in ("msyh.ttc", "msyhbd.ttc", "segoeui.ttf"):
            path = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / name
            if path.exists():
                QFontDatabase.addApplicationFontFromData(QByteArray(path.read_bytes()))
    app.setFont(QFont("Microsoft YaHei UI", 10))
    window = MainWindow()
    window.timer.stop()
    window.show()
    assert window.calibration.dialog is None and not window.session.active and window.session.worker is None
    window.start(demo=True)

    def consume(now, phase=0):
        points, _ = demo_points(phase)
        features, reason = extract_features(points, 640, 480)
        window.session.consume(features, reason, now, points)
        app.processEvents()

    def screenshot(target, name):
        QTest.qWait(100)  # Allow nested layouts to settle after a scope change.
        app.processEvents()
        assert target.grab().save(str(ROOT / "output" / f"SitWell-{__version__}-{name}.png"))

    try:
        consume(0)
        screenshot(window.calibration.dialog, "calibration")
        window.calibration.start_capture()
        for i in range(43):
            consume(.1 + i * .1)
        assert window.calibration.dialog.stage == "problem"
        screenshot(window.calibration.dialog, "contrast")
        window.calibration.start_capture()
        for i in range(33):
            consume(4.4 + i * .1)
        assert "差异太小" in window.calibration.dialog.message.text()
        screenshot(window.calibration.dialog, "contrast-rejected")
        consume(8, 20)
        window.calibration.start_capture()
        for i in range(33):
            consume(8.1 + i * .1, 20)
        assert window.calibration.dialog is None
        assert window.session.engine.contrast_template is not None
        for i in range(65):
            consume(11.4 + i * .1, 20)
        assert window.session.last_decision.state == "alert"
        screenshot(window, "alert")
        for i in range(10):
            consume(18 + i * .1)
        assert window.session.last_decision.state == "tracking"
        assert window.session.last_decision.bad_seconds > 0
        assert "偏离保留" in window.posture_page.progress_text.text()
        screenshot(window, "recovery")
        for i in range(30):
            consume(19 + i * .1)
        assert window.session.last_decision.bad_seconds == 0
        screenshot(window, "preview")
        points, _ = demo_points(0)
        points[11].visibility = points[12].visibility = 0
        head, reason = extract_features(points, 640, 480)
        window.session.consume(head, reason, 24.5, head_overlay(points))
        assert "仅头部" in window.session.last_decision.title
        assert "未检测" == window.posture_page.measure_labels[7].text()
        screenshot(window, "head-only")
        assert "≥2" in window.posture_page.threshold_text.text()
        assert "肩背未判断" in window.posture_page.coach_scope.text()
        window.posture_page.details_toggle.setChecked(True)
        window.posture_page.video.ensurePolished()
        consume(24.6)
        assert window.session.last_decision.metrics["head_only"] == 0
        tracker = ObservationTracker()
        points, _ = demo_points(0)
        face = [point_copy(points[0]) for _ in range(478)]
        face[33], face[263] = point_copy(points[2]), point_copy(points[5])
        tracker.observe(points, None, None, 640, 480, face, 25)
        points[11].visibility = points[12].visibility = 0
        feature, reason, display, held = tracker.observe(points, None, None, 640, 480, face, 25.4)
        window.session.consume(feature, reason, 25.4, display, held=held)
        assert window.session.last_decision.state == "holding" and display[11].held and not display[0].held
        screenshot(window, "retained-shoulders")
        points, _ = demo_points(0)
        tracker.observe(points, None, None, 640, 480, face, 25.5)
        for p in points[:11]:
            p.visibility = 0
        feature, reason, display, held = tracker.observe(points, None, None, 640, 480, [], 26)
        window.session.consume(feature, reason, 26, display, held=held)
        assert display[0].held and not display[11].held
        screenshot(window, "retained-head")
        feature, reason, display, held = tracker.observe([], None, None, 640, 480, [], 27.01)
        assert feature is None and not held
        window.session.consume(feature, reason, 27.01, display, held=held)
        screenshot(window, "expired-positions")
        window.posture_page.details_toggle.setChecked(False)
        calm = Decision("tracking", "", "", calibrated=True)
        change = Decision("deviating", "", "", reasons=["demo"], calibrated=True, metrics={"condition_head_shift": 1})
        window.posture_page.render_coach(calm, now=0, force=True)
        old_title = window.posture_page.advice_title.text()
        for tick in range(1, 40):
            window.posture_page.render_coach(change, now=tick/10)
        assert "检测到姿态变化" in window.posture_page.advice_title.text()
        screenshot(window, "advice-held")
        window.posture_page.render_coach(change, now=4)
        assert window.posture_page.advice_title.text() != old_title
        screenshot(window, "advice-updated")
        window.posture_page.render_coach(Decision("deviating", "", "", reasons=["demo"], metrics={"condition_head_drop": 1}), now=5, force=True)
        assert "更低" in window.posture_page.advice_title.text()
        screenshot(window, "advice-head-lowered")
        window.posture_page.render_coach(Decision("deviating", "", "", reasons=["demo"], metrics={
            "condition_approach_ratio": 1, "approach_ratio": 1.25, "face_distance_change": .25}), now=6, force=True)
        assert "距离" in window.posture_page.advice_title.text()
        screenshot(window, "advice-distance")
        window.posture_page.settings_button.setChecked(True)
        screenshot(window, "posture-settings")
        window.posture_page.settings_button.setChecked(False)
        window.calibration.open("重新校准")
        assert window.session.engine.baseline is None
        assert window.calibration.dialog.stage == "reference"
        window.calibration.dialog.reject()
        assert not window.session.active
        report = {"passed": True, "source": "synthetic demo, not webcam accuracy",
                  "checks": ["quiet startup before explicit guard start", "reference gate", "contrast gate", "identical pose rejected",
                             "retry succeeds", "three-condition deviation alerts", "reference recovers",
                             "one-second recovery resets retained deviation", "head-only requires two conditions",
                             "head-only fallback and explicit scope", "shoulder recovery",
                             "orange retained shoulders and green live head", "orange retained head and green live shoulders",
                             "expired positions removed", "advice retains four seconds before stable update",
                             "manual calibration resets reference", "cancel ends session"]}
        directory = ROOT / "output" / f"verification-v{__version__}"
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "ui-workflow.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report))
    finally:
        window.close()


if __name__ == "__main__":
    main()
