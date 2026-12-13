"""Desktop entry point: ``sitwell`` / ``python -m sitwell_desktop [--demo]``."""
import argparse
import logging
import sys
from logging.handlers import RotatingFileHandler


def make_error_reporter(log_path):
    """Log each failure once; never nest modal loops on repeated camera frames."""
    import traceback

    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QMessageBox

    seen = set()
    current_dialog = None

    def report(exc_type, exc, tb):
        nonlocal current_dialog
        frames = traceback.extract_tb(tb)
        site = (frames[-1].filename, frames[-1].lineno) if frames else None
        key = (exc_type, str(exc), site)
        if key in seen:
            return
        seen.add(key)
        logging.error("Unhandled error", exc_info=(exc_type, exc, tb))
        if current_dialog is not None:
            return
        dialog = QMessageBox(QMessageBox.Icon.Critical, "坐伴遇到问题",
                             f"{exc}\n\n错误已写入 {log_path}", QMessageBox.StandardButton.Ok)
        dialog.setWindowModality(Qt.WindowModality.NonModal)
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        def cleared(*_):
            nonlocal current_dialog
            current_dialog = None
        dialog.finished.connect(cleared)
        current_dialog = dialog
        dialog.show()
    return report


def parse_source(text):
    """argparse type for ``--source``: camera index, ``camera:N`` or a video path."""
    from sitwell_desktop.vision.sources import SourceSpec
    try:
        return SourceSpec.parse(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from exc


def verify_startup(window, target):
    """Check the quiet start (no camera, no calibration) and page wiring; write JSON."""
    import json
    from pathlib import Path

    from sitwell_desktop.ui.pages import Page
    from sitwell_desktop.ui.pages.account import SIGNED_OUT_TEXT

    session = window.session
    checks = dict(camera_not_started=session.worker is None,
                  guard_not_started=not session.active,
                  no_calibration_popup=window.calibration.dialog is None,
                  details_collapsed=not window.posture_page.details_toggle.isChecked(),
                  health_tools_available=set(window.health.model.reminders) == {"water", "move"},
                  session_not_started=session.session_id is None,
                  separate_pages=window.pages.count() == len(Page),
                  starts_on_overview=window.pages.currentIndex() == Page.HOME)
    window.home_page.cards["review"].click()
    checks["review_card_opens_page"] = window.pages.currentIndex() == Page.REVIEW
    checks["review_button_on_page"] = window.pages.currentWidget().isAncestorOf(window.review_panel.button)
    window.home_button.click()
    window.home_page.cards["account"].click()
    checks["account_card_opens_page"] = window.pages.currentIndex() == Page.ACCOUNT
    checks["account_page_shown"] = (window.account_page.status.text() == SIGNED_OUT_TEXT
                                    or window.cloud.status.signed_in)
    window.home_button.click()
    checks["camera_still_off"] = session.worker is None and not session.active
    path = Path(target)
    path.parent.mkdir(parents=True, exist_ok=True)
    passed = all(checks.values())
    path.write_text(json.dumps(dict(passed=passed, checks=checks), indent=2), encoding="utf-8")
    window.request_exit()
    return 0 if passed else 1


def main():
    from sitwell_desktop.paths import data_root

    log_path = data_root() / "sitwell.log"
    logging.basicConfig(level=logging.INFO, handlers=[RotatingFileHandler(log_path, maxBytes=1_000_000, backupCount=2, encoding="utf-8")],
                        format="%(asctime)s %(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="坐伴 SitWell 本地姿态伴学")
    parser.add_argument("--demo", action="store_true", help="预选合成数据演示，点击开始后才校准")
    parser.add_argument("--screenshot", help="保存安静首页截图，供界面验证")
    parser.add_argument("--quit-after", type=float, help="自动退出秒数，供冒烟验证")
    parser.add_argument("--verify-model", metavar="JSON", help="离线加载模型并处理空白图片，将自检结果写入 JSON")
    parser.add_argument("--fixture-image", help="配合 --verify-model 对公开 pose.jpg 样本执行上肩裁剪回归")
    parser.add_argument("--face-fixture", help="配合 --verify-model 验证公开人像的独立头部检测")
    parser.add_argument("--verify-startup", metavar="JSON", help="检查首页未自动开启摄像头或校准，然后退出")
    parser.add_argument("--source", metavar="SOURCE", type=parse_source,
                        help="预选输入：摄像头编号（0、camera:1）或视频文件路径；点击开始后才打开")
    args = parser.parse_args()
    if args.verify_model:
        from sitwell_desktop.vision.diagnostics import verify_model
        return verify_model(args.verify_model, args.fixture_image, args.face_fixture)
    from PySide6.QtCore import QTimer
    from PySide6.QtGui import QFont, QFontDatabase
    from PySide6.QtWidgets import QApplication, QMessageBox

    from sitwell_desktop.instance import InstanceGate
    from sitwell_desktop.ui.main_window import MainWindow

    app = QApplication(sys.argv[:1])
    app.setApplicationName("坐伴 SitWell")
    app.setOrganizationName("SitWell")
    # Window hiding is background mode. Only completed shutdown ends the app.
    app.setQuitOnLastWindowClosed(False)
    # Qt's offscreen platform has no automatic Windows font discovery.
    # Load installed system fonts in that case; do not redistribute font files.
    if not QFontDatabase.families():
        import os
        from pathlib import Path

        from PySide6.QtCore import QByteArray
        font_root = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
        for name in ("msyh.ttc", "msyhbd.ttc", "segoeui.ttf"):
            font_path = font_root / name
            if font_path.exists():
                QFontDatabase.addApplicationFontFromData(QByteArray(font_path.read_bytes()))
    app.setFont(QFont("Microsoft YaHei UI", 10))
    gate = InstanceGate(data_root(), app)
    if not gate.acquire():
        if gate.activate_existing():
            return 0
        QMessageBox.information(None, "坐伴暂未响应", "坐伴可能正在启动或退出，请稍后重试。若仍无法打开，可在任务管理器中结束 SitWell 后重新打开。")
        return 0
    sys.excepthook = make_error_reporter(log_path)
    window = MainWindow()
    window.shutdown_ready.connect(app.quit)
    gate.serve(window.activate_existing_window)
    window.show()
    if args.source is not None:
        window.posture_page.select_source(args.source)
    if args.demo:
        window.posture_page.select_source(None)
        window.posture_page.show_demo_selected()
        window.status("已选择合成数据演示。进入坐姿陪伴，点击开始坐姿守护后再完成校准。")
    if args.screenshot:
        QTimer.singleShot(900, lambda: window.grab().save(args.screenshot))
    if args.verify_startup:
        QTimer.singleShot(1200, lambda: app.exit(verify_startup(window, args.verify_startup)))
    if args.quit_after:
        QTimer.singleShot(int(args.quit_after * 1000), window.request_exit)
    try:
        code = app.exec()
    finally:
        gate.close()
    return code


def run():
    """Console-script / PyInstaller entry: wraps main() with startup-crash reporting."""
    from multiprocessing import freeze_support
    freeze_support()
    try:
        raise SystemExit(main())
    except Exception:
        # Frozen windowed builds have no stderr. Preserve startup tracebacks too.
        import traceback

        from sitwell_desktop.paths import data_root
        failure = traceback.format_exc()
        (data_root() / "startup-error.txt").write_text(failure, encoding="utf-8")
        logging.exception("Startup failed")
        import os
        if os.name == "nt" and os.environ.get("QT_QPA_PLATFORM") != "offscreen":
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, "启动失败，详细信息已保存到：\n" + str(data_root() / "startup-error.txt"), "坐伴启动失败", 0x10)
        raise SystemExit(1) from None


if __name__ == "__main__":
    run()
