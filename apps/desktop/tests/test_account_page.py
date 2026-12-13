"""GUI: the 账号与同步 page signs in against the real server app in-process."""
import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from cloud_support import PASSWORD, Server
from PySide6.QtWidgets import QApplication, QLabel

from sitwell_desktop.ui.main_window import MainWindow
from sitwell_desktop.ui.pages import Page


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def server(tmp_path):
    s = Server(tmp_path)
    yield s
    s.close()


@pytest.fixture
def window(app, monkeypatch, tmp_path, server):
    monkeypatch.setenv("SITWELL_DATA_DIR", str(tmp_path / "data"))
    w = MainWindow()
    w.timer.stop()
    w.cloud.engine.http_factory = server.factory
    yield w
    w.close()


def wait(app, window, until, timeout=8.):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        window.cloud.tick(time.monotonic())
        app.processEvents()
        if until():
            return
        time.sleep(0.01)
    raise AssertionError("condition not reached")


def test_account_page_register_link_devices_confirm_and_sign_out(app, window, server):
    page = window.account_page
    window.home_page.cards["account"].click()
    assert window.pages.currentIndex() == Page.ACCOUNT
    assert page.status.text().startswith("未登录") and not page.form_box.isHidden() and page.account_box.isHidden()
    assert page.server_edit.text() == "http://127.0.0.1:8000"

    page.email_edit.setText("gui@example.com")
    page.password_edit.setText("short")
    page.register_button.click()
    wait(app, window, lambda: page.register_button.isEnabled())
    assert "8 位" in page.form_message.text() and not window.cloud.status.signed_in

    page.password_edit.setText(PASSWORD)
    page.name_edit.setText("小明")
    page.register_button.click()
    wait(app, window, lambda: window.cloud.status.signed_in)
    assert page.form_box.isHidden() and not page.account_box.isHidden()
    assert "gui@example.com" in page.account_label.text() and page.password_edit.text() == ""
    assert "gui@example.com" in window.home_page.summaries["account"].text()
    wait(app, window, lambda: page.me is not None)
    assert [d.kind.value for d in page.me.devices] == ["desktop"]
    assert any("（本机）" in w.text() for w in page.findChildren(QLabel))

    page.link_button.click()
    wait(app, window, lambda: page.link is not None)
    assert not page.qr_label.pixmap().isNull() and page.link.code in page.qr_caption.text()
    assert "后失效" in page.qr_caption.text()

    # A confirmation on the health page reaches the server; the phone sees it.
    window.health_page._acknowledge("water")
    phone = server.phone("gui@example.com")
    window.cloud.engine._due.clear()
    wait(app, window, lambda: phone.state().today.water_confirmations == 1)
    wait(app, window, lambda: window.cloud.status.pending == 0 and "已全部上传" in page.status.text())
    assert "在线" in page.status.text()

    page.load_devices()
    wait(app, window, lambda: page.me is not None and len(page.me.devices) == 2)
    page.test_buttons["move"].click()
    wait(app, window, lambda: "测试通知" in page.account_message.text())
    assert [n.kind.value for n in phone.state().notifications] == ["move"]

    page.logout_button.click()
    assert window.cloud.status.state == "signed_out" and not page.form_box.isHidden()
    assert page.link is None and window.home_page.summaries["account"].text().startswith("未登录")
