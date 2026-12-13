"""Exclusive local data access and activation of the existing app window."""
import hashlib
import os
import time

from PySide6.QtCore import QObject, QLockFile
from PySide6.QtNetwork import QLocalServer, QLocalSocket


class InstanceGate(QObject):
    def __init__(self, directory, parent=None):
        super().__init__(parent)
        canonical = os.path.normcase(str(directory.resolve()))
        self.name = "SitWell-" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:32]
        self.lock = QLockFile(str(directory / "sitwell.lock"))
        self.lock.setStaleLockTime(0)
        self.server = QLocalServer(self)
        self.server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        self.server.newConnection.connect(self._accept)
        self.activate = None
        self.owns_lock = False

    def acquire(self):
        self.owns_lock = self.lock.tryLock(100)
        return self.owns_lock

    def serve(self, activate):
        if not self.owns_lock:
            raise RuntimeError("Instance activation requires the data lock")
        self.activate = activate
        QLocalServer.removeServer(self.name)
        if not self.server.listen(self.name):
            raise RuntimeError("无法建立本机窗口恢复入口：" + self.server.errorString())

    def _accept(self):
        while self.server.hasPendingConnections():
            socket = self.server.nextPendingConnection()
            socket.setReadBufferSize(256)
            socket.disconnected.connect(socket.deleteLater)
            socket.readyRead.connect(lambda s=socket: self._read(s))
            self._read(socket)

    def _read(self, socket):
        if socket.bytesAvailable() >= 256:
            socket.disconnectFromServer()
            return
        if not socket.canReadLine():
            return
        request = bytes(socket.readLine(256))
        if request != b"activate\n":
            socket.disconnectFromServer()
            return
        restored = self.activate() is not False
        socket.write(b"raised\n" if restored else b"closing\n")
        socket.flush()
        socket.disconnectFromServer()

    def activate_existing(self, timeout_ms=1800):
        deadline = time.monotonic() + timeout_ms / 1000
        while time.monotonic() < deadline:
            socket = QLocalSocket()
            socket.connectToServer(self.name)
            remaining = max(1, int((deadline-time.monotonic())*1000))
            if socket.waitForConnected(min(200, remaining)):
                socket.write(b"activate\n")
                socket.flush()
                response = b""
                while time.monotonic() < deadline:
                    response += bytes(socket.readAll())
                    if b"\n" in response:
                        socket.abort()
                        return response == b"raised\n"
                    remaining = max(1, int((deadline-time.monotonic())*1000))
                    if not socket.waitForReadyRead(remaining):
                        response += bytes(socket.readAll())
                        break
                socket.abort()
                return response == b"raised\n"
            socket.abort()
            time.sleep(min(.05, max(0, deadline-time.monotonic())))
        return False

    def close(self):
        self.server.close()
        if self.owns_lock:
            self.lock.unlock()
            self.owns_lock = False
