"""账号与同步: sign in / register, sync status, phone QR login, devices and test notifications.

All network work goes through ``CloudController.engine`` (background worker); the
callbacks here run on the GUI thread from the scheduler tick.
"""
from __future__ import annotations

from datetime import UTC, datetime

import qrcode
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap
from PySide6.QtWidgets import (
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from sitwell_desktop.cloud.client import DEFAULT_SERVER
from sitwell_desktop.cloud.sync import OFFLINE, ONLINE, SyncStatus
from sitwell_desktop.ui.cloud import CloudController
from sitwell_desktop.ui.theme import card, label, section_layout
from sitwell_protocol import LinkCodeOut, MeOut

SIGNED_OUT_TEXT = "未登录 · 所有数据只保存在这台电脑"


def qr_pixmap(text: str, scale: int = 6) -> QPixmap:
    """Render ``text`` as a QR code without PIL (``qrcode`` matrix -> QImage)."""
    code = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, border=2)
    code.add_data(text)
    code.make(fit=True)
    matrix = code.get_matrix()
    size = len(matrix) * scale
    image = QImage(size, size, QImage.Format_RGB32)
    image.fill(QColor("white"))
    painter = QPainter(image)
    for y, row in enumerate(matrix):
        for x, dark in enumerate(row):
            if dark:
                painter.fillRect(x * scale, y * scale, scale, scale, QColor("black"))
    painter.end()
    return QPixmap.fromImage(image)


def status_text(status: SyncStatus) -> str:
    if not status.signed_in:
        return SIGNED_OUT_TEXT
    state = {ONLINE: "在线", OFFLINE: "离线"}.get(status.state, status.state)
    parts = [state]
    parts.append(f"待上传 {status.pending} 条" if status.pending else "已全部上传")
    parts.append(f"上次同步 {status.last_sync_text()}")
    return " · ".join(parts)


class AccountPage(QWidget):
    def __init__(self, cloud: CloudController):
        super().__init__()
        self.cloud = cloud
        self.engine = cloud.engine
        outer = section_layout(self, "账号与同步")
        box, col = card()
        self.status = label("", "dailySummary", True)
        col.addWidget(self.status)
        self.detail = label("", "muted", True)
        col.addWidget(self.detail)
        outer.addWidget(box)

        # -- signed out: server + credentials form --------------------------------------
        self.form_box, form_col = card()
        form_col.addWidget(label("登录或注册", "cardTitle"))
        form_col.addWidget(label("登录后，喝水与起身提醒、今日记录和 AI 回顾会通过服务器与手机同步。"
                                 "只上传统计数字和事件文字，不上传图像、视频或关键点。", "muted", True))
        form = QFormLayout()
        self.server_edit = QLineEdit(self.engine.credentials.current.server_url or DEFAULT_SERVER)
        self.server_edit.setPlaceholderText(DEFAULT_SERVER)
        self.email_edit = QLineEdit()
        self.email_edit.setPlaceholderText("name@example.com")
        self.password_edit = QLineEdit()
        self.password_edit.setEchoMode(QLineEdit.Password)
        self.password_edit.setPlaceholderText("至少 8 位")
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("注册时填写，可留空")
        form.addRow("服务器地址", self.server_edit)
        form.addRow("邮箱", self.email_edit)
        form.addRow("密码", self.password_edit)
        form.addRow("昵称", self.name_edit)
        form_col.addLayout(form)
        row = QHBoxLayout()
        self.login_button = QPushButton("登录")
        self.login_button.setObjectName("primary")
        self.login_button.clicked.connect(lambda: self._sign_in(register=False))
        self.register_button = QPushButton("注册新账号")
        self.register_button.clicked.connect(lambda: self._sign_in(register=True))
        self.password_edit.returnPressed.connect(self.login_button.click)
        row.addWidget(self.login_button)
        row.addWidget(self.register_button)
        row.addStretch()
        form_col.addLayout(row)
        self.form_message = label("", "muted", True)
        form_col.addWidget(self.form_message)
        outer.addWidget(self.form_box)

        # -- signed in: account, phone link, devices, test notifications ----------------
        self.account_box, account_col = card()
        self.account_label = label("", "cardTitle", True)
        account_col.addWidget(self.account_label)
        row = QHBoxLayout()
        self.link_button = QPushButton("手机扫码登录")
        self.link_button.setObjectName("primary")
        self.link_button.clicked.connect(self.create_link_code)
        self.devices_button = QPushButton("刷新设备列表")
        self.devices_button.clicked.connect(self.load_devices)
        self.logout_button = QPushButton("退出登录")
        self.logout_button.clicked.connect(self.sign_out)
        for button in (self.link_button, self.devices_button, self.logout_button):
            row.addWidget(button)
        row.addStretch()
        account_col.addLayout(row)
        qr_row = QHBoxLayout()
        self.qr_label = QLabel()
        self.qr_label.setAlignment(Qt.AlignCenter)
        qr_row.addWidget(self.qr_label)
        qr_text = QVBoxLayout()
        self.qr_caption = label("", "muted", True)
        qr_text.addWidget(self.qr_caption)
        qr_text.addStretch()
        qr_row.addLayout(qr_text, 1)
        account_col.addLayout(qr_row)
        account_col.addWidget(label("已登录的设备", "cardTitle"))
        self.devices_layout = QVBoxLayout()
        account_col.addLayout(self.devices_layout)
        account_col.addWidget(label("测试通知（发送到已登录的手机）", "cardTitle"))
        row = QHBoxLayout()
        self.test_buttons = {}
        for kind, text in (("water", "测试喝水通知"), ("move", "测试起身通知")):
            button = QPushButton(text)
            button.clicked.connect(lambda _=False, k=kind: self.send_test(k))
            row.addWidget(button)
            self.test_buttons[kind] = button
        row.addStretch()
        account_col.addLayout(row)
        self.account_message = label("", "muted", True)
        account_col.addWidget(self.account_message)
        outer.addWidget(self.account_box)
        outer.addStretch(1)

        self.link: LinkCodeOut | None = None
        self.me: MeOut | None = None
        self.qr_timer = QTimer(self)
        self.qr_timer.setInterval(1000)
        self.qr_timer.timeout.connect(self._render_link)
        cloud.status_changed.connect(self.render)
        cloud.signed_in.connect(self.load_devices)
        self.render(self.engine.status)
        if self.engine.status.signed_in:
            QTimer.singleShot(0, self.load_devices)

    # -- rendering ----------------------------------------------------------------------
    def render(self, status: SyncStatus) -> None:
        self.status.setText(status_text(status))
        signed_in = status.signed_in
        self.form_box.setVisible(not signed_in)
        self.account_box.setVisible(signed_in)
        if signed_in:
            self.detail.setText(f"服务器 {status.server_url}" + (f"\n{status.last_error}" if status.last_error else ""))
            self.account_label.setText(f"账号：{status.email}")
        else:
            self.detail.setText(status.last_error or "登录后可在手机上查看提醒和今日记录。")
            self._clear_link()
            self._set_devices(None)

    def _busy(self, busy: bool) -> None:
        for widget in (self.login_button, self.register_button):
            widget.setEnabled(not busy)

    # -- actions ------------------------------------------------------------------------
    def _sign_in(self, register: bool) -> None:
        self._busy(True)
        self.form_message.setText("正在注册…" if register else "正在登录…")

        def done(ok: bool, message: str) -> None:
            self._busy(False)
            self.form_message.setText(message)
            if ok:
                self.password_edit.clear()

        self.engine.sign_in(self.server_edit.text(), self.email_edit.text(), self.password_edit.text(), done,
                            register=register, display_name=self.name_edit.text())

    def sign_out(self) -> None:
        self.engine.sign_out()
        self.form_message.setText("已退出登录。本机数据保留，下次登录后继续同步。")

    def create_link_code(self) -> None:
        self.account_message.setText("正在生成登录码…")

        def done(link: LinkCodeOut | None, error: str) -> None:
            if link is None:
                self.account_message.setText(error)
                return
            self.account_message.setText("")
            self.link = link
            self.qr_label.setPixmap(qr_pixmap(link.link_uri))
            self.qr_timer.start()
            self._render_link()

        self.engine.request("link", lambda client: client.create_link_code(), done)

    def _render_link(self) -> None:
        if self.link is None:
            return
        left = int((self.link.expires_at - datetime.now(UTC)).total_seconds())
        if left <= 0:
            self._clear_link()
            self.qr_caption.setText("登录码已过期，请重新生成。")
            return
        self.qr_caption.setText(f"用坐伴手机端扫描二维码登录同一账号。\n也可手动输入登录码：{self.link.code}\n"
                                f"{left // 60:d}:{left % 60:02d} 后失效，只能使用一次。")

    def _clear_link(self) -> None:
        self.link = None
        self.qr_timer.stop()
        self.qr_label.clear()
        self.qr_caption.setText("")

    def load_devices(self) -> None:
        def done(me: MeOut | None, error: str) -> None:
            if me is None:
                self.account_message.setText(error)
                return
            self._set_devices(me)

        self.engine.request("me", lambda client: client.me(), done)

    def _set_devices(self, me: MeOut | None) -> None:
        self.me = me
        while self.devices_layout.count():
            item = self.devices_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        if me is None:
            return
        mine = self.engine.credentials.current.device_id
        for device in me.devices:
            row = QWidget()
            layout = QHBoxLayout(row)
            layout.setContentsMargins(0, 0, 0, 0)
            kind = "电脑" if device.kind.value == "desktop" else "手机"
            seen = device.last_seen_at.astimezone().strftime("%m-%d %H:%M") if device.last_seen_at else "—"
            this = "（本机）" if str(device.id) == mine else ""
            layout.addWidget(label(f"{kind} · {device.name}{this}    最近活动 {seen}"), 1)
            if not this:
                remove = QPushButton("移除")
                remove.clicked.connect(lambda _=False, device_id=str(device.id): self.remove_device(device_id))
                layout.addWidget(remove)
            self.devices_layout.addWidget(row)

    def remove_device(self, device_id: str) -> None:
        def done(_result: object, error: str) -> None:
            self.account_message.setText(error or "已移除设备。")
            self.load_devices()

        self.engine.request(f"remove-{device_id}", lambda client: client.delete_device(device_id), done)

    def send_test(self, kind: str) -> None:
        name = "喝水" if kind == "water" else "起身"

        def done(note: object, error: str) -> None:
            self.account_message.setText(error or f"已发送{name}测试通知，手机会在下次刷新时显示。")

        self.engine.request(f"test-{kind}", lambda client: client.test_notification(kind), done)
