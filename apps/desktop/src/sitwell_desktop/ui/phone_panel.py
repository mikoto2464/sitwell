"""Desktop controls for opt-in pairing and activity handoff."""
import ipaddress
import logging
import time

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtNetwork import QNetworkInterface
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QPushButton

from sitwell_desktop.ui.motion import fade_in
from sitwell_desktop.phone_link import LinkServer


class PhonePanel:
    def __init__(self):
        from sitwell_desktop.ui.main_window import card, label
        self.server = None
        self.widget, layout = card()
        layout.addWidget(label("Android 手机", "cardTitle"))
        self.status = label("开启后，Android 手机可接收喝水和起身提醒。", "muted", True)
        layout.addWidget(self.status)
        controls = QHBoxLayout()
        self.address = QComboBox()
        self.address.setToolTip("选择与手机处于同一网络的电脑地址")
        controls.addWidget(self.address)
        self.refresh = QPushButton("刷新地址")
        self.refresh.clicked.connect(self.refresh_addresses)
        controls.addWidget(self.refresh)
        self.toggle = QPushButton("开启手机连接")
        self.toggle.clicked.connect(self.toggle_link)
        controls.addWidget(self.toggle)
        self.demo_buttons = {}
        for kind, title in (("water", "测试喝水通知"), ("move", "测试起身通知")):
            button = QPushButton(title)
            button.clicked.connect(lambda _=False, key=kind: self.send_demo(key))
            button.hide()
            controls.addWidget(button)
            self.demo_buttons[kind] = button
        controls.addStretch()
        layout.addLayout(controls)
        self.qr = label("")
        layout.addWidget(self.qr, alignment=Qt.AlignLeft)
        self.qr.hide()
        self.refresh_addresses()

    def refresh_addresses(self):
        networks = tuple(map(ipaddress.ip_network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))
        addresses = set()
        for address in QNetworkInterface.allAddresses():
            try:
                ip = ipaddress.IPv4Address(address.toString())
            except ipaddress.AddressValueError:
                continue
            if any(ip in network for network in networks):
                addresses.add(str(ip))
        previous = self.address.currentText()
        self.address.clear()
        self.address.addItems(sorted(addresses))
        if previous in addresses:
            self.address.setCurrentText(previous)
        self.toggle.setEnabled(bool(addresses) or self.server is not None)
        if not addresses:
            self.status.setText("请让电脑和手机加入同一 Wi-Fi 或热点，再刷新地址。")

    def toggle_link(self):
        if self.server is not None:
            self.close()
            self.status.setText("手机连接已关闭。")
            return
        try:
            self.server = LinkServer(self.address.currentText(), port=8765)
            self.qr.setPixmap(self._render_qr(self.server.pairing_text))
        except (OSError, ImportError, ValueError) as exc:
            logging.exception("Failed to open phone pairing")
            self.close()
            self.status.setText(f"无法开启手机连接：{exc}")
            return
        self.toggle.setText("关闭手机连接")
        self.address.setEnabled(False)
        self.refresh.setEnabled(False)
        for button in self.demo_buttons.values():
            button.show()
        self.qr.show()
        self.status.setText("用坐伴 Android 扫码配对。二维码在 10 分钟内有效。")
        fade_in(self.qr)

    @staticmethod
    def _render_qr(value):
        import qrcode

        code = qrcode.QRCode(border=4)
        code.add_data(value)
        matrix = code.get_matrix()
        size = len(matrix)
        image = QImage(size, size, QImage.Format_RGB32)
        image.fill(0xffffffff)
        for y, row in enumerate(matrix):
            for x, cell in enumerate(row):
                if cell:
                    image.setPixel(x, y, 0xff000000)
        scale = max(3, 220 // size)
        return QPixmap.fromImage(image.scaled(size*scale, size*scale))

    def send_demo(self, kind="move"):
        if self.server and self.server.link.snapshot()["online"]:
            self.server.link.publish_demo(kind)

    def finish_reminder(self, kind, source, confirm_after):
        if self.server:
            self.server.link.finish(kind, source, confirm_after)

    def connection_text(self):
        if not self.server:
            return "连接未开启\n在此扫码配对"
        state = self.server.link.snapshot()
        if not state["paired"]:
            return "等待手机扫码" if state["pairing_open"] else "配对码已过期"
        return "手机已连接" if state["online"] else "手机暂时离线"

    def sync(self, water, move, quiet, confirm_reminder, desktop_summary):
        if not self.server:
            return
        link = self.server.link
        now = time.monotonic()
        for kind, model in (("water", water), ("move", move)):
            link.track_reminder(kind, model.enabled, model.due, model.remaining(now), model.deadline, quiet, model.confirm_after)
            if link.confirming(kind):
                if not confirm_reminder(kind):
                    link.finish(kind, None)
                link.track_reminder(kind, model.enabled, model.due, model.remaining(now), model.deadline, quiet, model.confirm_after)
        if link.confirming("demo"):
            link.finish("demo", "phone")
        link.update_desktop(desktop_summary)
        state = link.snapshot()
        demo = state["demo"]
        last = state["last_confirmation"]
        testing = demo and demo["status"] in ("pending", "confirming")
        self.qr.setVisible(not state["paired"] and state["pairing_open"])
        for button in self.demo_buttons.values():
            button.setEnabled(state["online"] and not testing)
        if not state["paired"] and not state["pairing_open"]:
            text = "配对码已过期。关闭连接后重新开启即可刷新。"
        elif not state["paired"]:
            text = "用坐伴 Android 扫码配对。二维码在 10 分钟内有效。"
        elif not state["online"]:
            text = "手机暂时离线。打开手机坐伴可重新连接。"
        elif testing:
            text = "测试提醒等待手机确认。"
        elif last and last["source"] == "phone":
            action = "喝水" if last["kind"] == "water" else "起身活动"
            text = f"手机已确认测试提醒（{action}）。" if last["demo"] else f"手机已确认{action}。"
        else:
            text = "手机已连接。"
        if self.status.text() != text:
            self.status.setText(text)
            fade_in(self.status)

    def close(self):
        if self.server:
            self.server.close()
            self.server = None
        self.toggle.setText("开启手机连接")
        self.address.setEnabled(True)
        self.refresh.setEnabled(True)
        for button in self.demo_buttons.values():
            button.hide()
        self.qr.hide()
