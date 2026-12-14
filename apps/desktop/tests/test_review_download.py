"""Review asset downloader: verification, resume, safe extraction, and the auto-download path."""
from __future__ import annotations

import hashlib
import io
import os
import tarfile
import threading
import zipfile
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from sitwell_desktop.review import download


class RangeHandler(SimpleHTTPRequestHandler):
    """Static files with single-range support (enough for resume tests)."""

    def log_message(self, format, *args):  # noqa: A002 - silence test server logs
        pass

    def do_GET(self):
        path = Path(self.translate_path(self.path))
        if not path.is_file():
            self.send_error(404)
            return
        data = path.read_bytes()
        start = 0
        rng = self.headers.get("Range")
        if rng and rng.startswith("bytes="):
            start = int(rng[6:].split("-")[0])
            self.send_response(206)
        else:
            self.send_response(200)
        body = data[start:]
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@pytest.fixture
def server(tmp_path):
    root = tmp_path / "www"
    root.mkdir()
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), partial(RangeHandler, directory=str(root)))
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield root, f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def test_fetch_verifies_and_resumes(server, tmp_path):
    root, base = server
    payload = os.urandom(3 * download.CHUNK + 123)
    (root / "m.gguf").write_bytes(payload)
    dest = tmp_path / "out" / "m.gguf"
    dest.parent.mkdir()
    dest.with_name("m.gguf.part").write_bytes(payload[:1000])  # interrupted earlier
    seen = []
    download.fetch(download.Asset(f"{base}/m.gguf", sha(payload), len(payload)), dest, "下载", lambda *a: seen.append(a))
    assert dest.read_bytes() == payload
    assert not dest.with_name("m.gguf.part").exists()
    assert seen[-1][1] == len(payload)


def test_fetch_rejects_wrong_hash_and_removes_partial(server, tmp_path):
    root, base = server
    (root / "m.gguf").write_bytes(b"not the model")
    dest = tmp_path / "m.gguf"
    with pytest.raises(download.DownloadError, match="SHA-256"):
        download.fetch(download.Asset(f"{base}/m.gguf", "0" * 64), dest, "下载")
    assert not dest.exists() and not dest.with_name("m.gguf.part").exists()


def test_fetch_network_error_is_user_facing(tmp_path):
    with pytest.raises(download.DownloadError, match="代理"):
        download.fetch(download.Asset("http://127.0.0.1:9/none", "0" * 64), tmp_path / "x", "下载", timeout=2)


def _tar(members: dict[str, bytes], links: dict[str, str] | None = None) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as t:
        top = tarfile.TarInfo("llama-b1")
        top.type = tarfile.DIRTYPE
        t.addfile(top)
        for name, data in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mode = 0o755 if name.endswith("completion") else 0o644
            t.addfile(info, io.BytesIO(data))
        for name, target in (links or {}).items():
            info = tarfile.TarInfo(name)
            info.type = tarfile.SYMTYPE
            info.linkname = target
            t.addfile(info)
    return buf.getvalue()


def test_install_runtime_flattens_tar_and_keeps_links(server, tmp_path, monkeypatch):
    root, base = server
    archive = _tar({"llama-b1/llama-completion": b"#!/bin/sh\n", "llama-b1/libllama.so.1.0": b"lib"},
                   {"llama-b1/libllama.so.1": "libllama.so.1.0"})
    (root / "rt.tar.gz").write_bytes(archive)
    monkeypatch.setattr(download, "runtime_asset", lambda: download.Asset(f"{base}/rt.tar.gz", sha(archive)))
    monkeypatch.setattr(download, "runtime_name", lambda: "llama-completion")
    target = tmp_path / "rm"
    runtime = download.install_runtime(target)
    assert runtime == target / "llama-completion" and os.access(runtime, os.X_OK)
    assert (target / "libllama.so.1").is_symlink() and (target / "libllama.so.1").read_bytes() == b"lib"
    assert not list(target.glob(".llama-*"))  # archive removed after extraction


def test_install_runtime_rejects_path_traversal(server, tmp_path, monkeypatch):
    root, base = server
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("../evil", b"x")
        z.writestr("llama-completion.exe", b"x")
    data = buf.getvalue()
    (root / "rt.zip").write_bytes(data)
    monkeypatch.setattr(download, "runtime_asset", lambda: download.Asset(f"{base}/rt.zip", sha(data)))
    with pytest.raises(download.DownloadError, match="不安全"):
        download.install_runtime(tmp_path / "rm")
    assert not (tmp_path / "evil").exists()


def test_ensure_assets_reuses_existing_files(tmp_path, monkeypatch):
    bundled, target = tmp_path / "bundled", tmp_path / "dl"
    bundled.mkdir()
    (bundled / download.LEGACY_MODEL_FILE).write_bytes(b"m")
    (bundled / download.runtime_name()).write_bytes(b"r")
    monkeypatch.setattr(download, "fetch", lambda *a, **k: pytest.fail("must not download"))
    assert download.ensure_assets([bundled, target], target) == (bundled / download.runtime_name(), bundled / download.LEGACY_MODEL_FILE)


def test_hf_endpoint_mirror_is_used(monkeypatch):
    monkeypatch.setenv("HF_ENDPOINT", "https://hf-mirror.com/")
    url = download.model_asset().url
    assert url.startswith("https://hf-mirror.com/Qwen/Qwen3-0.6B-GGUF/resolve/") and download.HF_REVISION in url


def test_generate_downloads_missing_assets_then_generates(tmp_path, monkeypatch):
    from PySide6.QtCore import QCoreApplication
    from PySide6.QtWidgets import QApplication

    _app = QApplication.instance() or QApplication([])

    from sitwell_desktop.review import runner
    from sitwell_desktop.storage import Store

    root = tmp_path / "review-model"
    monkeypatch.setattr(runner, "review_roots", lambda: [root])
    monkeypatch.setattr(runner, "download_root", lambda: root)

    def fake_ensure(roots, target, progress=None, cancelled=None):
        target.mkdir(parents=True, exist_ok=True)
        progress("下载 Qwen3 模型", 5, 10)
        (target / download.MODEL_FILE).write_bytes(b"m")
        (target / runner.runtime_name()).write_bytes(b"r")
        return target / runner.runtime_name(), target / download.MODEL_FILE

    monkeypatch.setattr(download, "ensure_assets", fake_ensure)
    started = []
    monkeypatch.setattr(runner.LlamaRunner, "start", lambda self, rt, model, prompt, grammar: started.append((rt, model)) or True)
    store = Store(tmp_path / "s.sqlite3")
    review = runner.DailyReview(store, {}, lambda: "2026-12-14")
    assert not review.available
    review.generate({"sessions": 1, "valid_seconds": 600, "deviation_seconds": 120, "alerts": 1}, {"water_count": 2, "move_count": 1})
    assert review.downloading or review._download is not None
    for _ in range(200):
        QCoreApplication.processEvents()
        if started:
            break
        threading.Event().wait(0.01)
    assert review.available
    assert started == [(root / runner.runtime_name(), root / download.MODEL_FILE)]
    store.close()
