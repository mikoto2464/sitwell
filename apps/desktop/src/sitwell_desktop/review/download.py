"""Fetch the AI-review assets when they are missing (Qt-free, safe to run in a thread).

* Model: the official ``Qwen/Qwen3-0.6B-GGUF`` (Apache-2.0) from Hugging Face, pinned to a
  revision and verified by SHA-256. ``HF_ENDPOINT`` (e.g. ``https://hf-mirror.com``) is honoured.
* Runner: the llama.cpp CPU build (MIT) from the pinned GitHub release, verified by SHA-256.

Network access goes through ``urllib``, so the usual ``https_proxy`` / ``HTTPS_PROXY`` variables
apply. Downloads resume from ``*.part`` files and are renamed into place only after verification.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import stat
import sys
import tarfile
import tempfile
import urllib.request
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

HF_REPO = "Qwen/Qwen3-0.6B-GGUF"
HF_REVISION = "23749fefcc72300e3a2ad315e1317431b06b590a"
MODEL_FILE = "Qwen3-0.6B-Q8_0.gguf"
MODEL_SHA256 = "9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031"
MODEL_SIZE = 639_446_688
#: Older bundles shipped a self-quantised Q4 file under this name; it is still accepted.
LEGACY_MODEL_FILE = "qwen3-0.6b-q4.gguf"
MODEL_FILES = (LEGACY_MODEL_FILE, MODEL_FILE)

LLAMA_TAG = "b13263"
_RUNTIME_ARCHIVES = {
    "linux": (f"llama-{LLAMA_TAG}-bin-ubuntu-x64.tar.gz", "b4cf70ee8598335b5b22c8a6b31f83470a2504095180a5bd9793ed9aa655443d"),
    "win32": (f"llama-{LLAMA_TAG}-bin-win-cpu-x64.zip", "e4d2fa1446471d3abc1de468a91744075b8ad0be3e180469526b57afde387777"),
}
CHUNK = 1 << 20

#: progress(stage, done_bytes, total_bytes); stage is a short Chinese label for the UI.
Progress = Callable[[str, int, int], None]


class DownloadError(RuntimeError):
    """User-facing failure (message is Chinese and safe to show)."""


class Cancelled(DownloadError):
    pass


@dataclass(frozen=True)
class Asset:
    url: str
    sha256: str
    size: int | None = None


def runtime_name() -> str:
    return "llama-completion.exe" if os.name == "nt" else "llama-completion"


def model_asset() -> Asset:
    endpoint = os.environ.get("HF_ENDPOINT", "https://huggingface.co").rstrip("/")
    return Asset(f"{endpoint}/{HF_REPO}/resolve/{HF_REVISION}/{MODEL_FILE}", MODEL_SHA256, MODEL_SIZE)


def runtime_asset() -> Asset:
    key = "win32" if sys.platform == "win32" else "linux" if sys.platform.startswith("linux") else None
    if key is None:
        raise DownloadError("当前系统没有可自动下载的 llama.cpp 运行器，请手动放入 llama-completion。")
    name, digest = _RUNTIME_ARCHIVES[key]
    return Asset(f"https://github.com/ggml-org/llama.cpp/releases/download/{LLAMA_TAG}/{name}", digest)


def find_model(roots: list[Path]) -> Path | None:
    for root in roots:
        for name in MODEL_FILES:
            if (root / name).is_file():
                return root / name
    return None


def find_runtime(roots: list[Path]) -> Path | None:
    for root in roots:
        if (root / runtime_name()).is_file():
            return root / runtime_name()
    return None


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(CHUNK):
            h.update(block)
    return h.hexdigest()


def fetch(asset: Asset, dest: Path, stage: str, progress: Progress | None = None,
          cancelled: Callable[[], bool] | None = None, timeout: float = 30) -> Path:
    """Download ``asset`` to ``dest`` (resuming ``dest.part``) and verify its SHA-256."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    have = part.stat().st_size if part.exists() else 0
    request = urllib.request.Request(asset.url, headers={"User-Agent": "SitWell-desktop"})
    if have:
        request.add_header("Range", f"bytes={have}-")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            if have and response.status != 206:  # server ignored the range: start over
                have = 0
            length = response.headers.get("Content-Length")
            total = asset.size or ((have + int(length)) if length else 0)
            with part.open("ab" if have else "wb") as stream:
                done = have
                while block := response.read(CHUNK):
                    if cancelled and cancelled():
                        raise Cancelled("已取消下载，已下载部分会在下次继续。")
                    stream.write(block)
                    done += len(block)
                    if progress:
                        progress(stage, done, total)
    except Cancelled:
        raise
    except OSError as exc:  # URLError, HTTPError, timeouts, disk errors
        raise DownloadError(f"{stage}失败：{exc}。可设置 https_proxy 代理或 HF_ENDPOINT 镜像后重试。") from exc
    if _sha256(part) != asset.sha256:
        part.unlink(missing_ok=True)
        raise DownloadError(f"{stage}校验失败（SHA-256 不匹配），已删除，请重试。")
    part.replace(dest)
    return dest


def _safe_members(names: list[str]) -> tuple[str, list[str]]:
    """Common top-level folder to strip, after rejecting absolute / parent-relative paths."""
    parts = [PurePosixPath(n).parts for n in names]
    for name, p in zip(names, parts):
        if PurePosixPath(name).is_absolute() or ".." in p:
            raise DownloadError("运行器压缩包包含不安全的路径，已拒绝解压。")
    tops = {p[0] for p in parts if p}
    if len(tops) == 1:
        top = tops.pop()
        if all(len(p) > 1 or p == (top,) for p in parts):
            return top + "/", names
    return "", names


def install_runtime(target: Path, progress: Progress | None = None, cancelled: Callable[[], bool] | None = None) -> Path:
    """Download the llama.cpp build and extract its files (flattened) into ``target``."""
    asset = runtime_asset()
    target.mkdir(parents=True, exist_ok=True)
    archive = fetch(asset, target / f".llama-{LLAMA_TAG}{'.zip' if asset.url.endswith('.zip') else '.tar.gz'}",
                    "下载 llama.cpp 运行器", progress, cancelled)
    with tempfile.TemporaryDirectory(dir=target) as tmp:
        staging = Path(tmp)
        if asset.url.endswith(".zip"):
            with zipfile.ZipFile(archive) as z:
                prefix, _ = _safe_members(z.namelist())
                for info in z.infolist():
                    rel = info.filename[len(prefix):] if info.filename.startswith(prefix) else info.filename
                    if not rel or info.is_dir():
                        continue
                    out = staging / rel
                    out.parent.mkdir(parents=True, exist_ok=True)
                    with z.open(info) as src, out.open("wb") as dst:
                        shutil.copyfileobj(src, dst)
        else:
            with tarfile.open(archive) as t:
                members = t.getmembers()
                prefix, _ = _safe_members([m.name for m in members])
                for m in members:
                    rel = m.name[len(prefix):] if m.name.startswith(prefix) else m.name
                    if not rel or m.isdir():
                        continue
                    out = staging / rel
                    out.parent.mkdir(parents=True, exist_ok=True)
                    if m.issym():
                        link = PurePosixPath(m.linkname)
                        if link.is_absolute() or ".." in link.parts:
                            continue
                        out.unlink(missing_ok=True)
                        out.symlink_to(m.linkname)
                    elif m.isfile():
                        src = t.extractfile(m)
                        if src is None:
                            continue
                        with src, out.open("wb") as dst:
                            shutil.copyfileobj(src, dst)
                        out.chmod(0o755 if m.mode & 0o111 else 0o644)
        if not (staging / runtime_name()).is_file():
            raise DownloadError("运行器压缩包中没有 llama-completion，无法使用。")
        for item in staging.iterdir():
            dest = target / item.name
            if dest.is_symlink() or dest.is_file():
                dest.unlink()
            shutil.move(str(item), str(dest))
    archive.unlink(missing_ok=True)
    runtime = target / runtime_name()
    runtime.chmod(runtime.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return runtime


def ensure_assets(roots: list[Path], target: Path, progress: Progress | None = None,
                  cancelled: Callable[[], bool] | None = None) -> tuple[Path, Path]:
    """Return (runtime, model); download whichever is missing into ``target``."""
    model = find_model(roots) or fetch(model_asset(), target / MODEL_FILE, "下载 Qwen3 模型", progress, cancelled)
    runtime = find_runtime(roots) or install_runtime(target, progress, cancelled)
    return runtime, model
