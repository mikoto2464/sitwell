"""Download the AI daily-review assets (Qwen3-0.6B GGUF from Hugging Face + llama.cpp runner).

    uv run python apps/desktop/scripts/download_review_model.py            # into the default location
    uv run python apps/desktop/scripts/download_review_model.py --target DIR
    HF_ENDPOINT=https://hf-mirror.com uv run python ...                    # Hugging Face mirror
    https_proxy=http://127.0.0.1:7897 uv run python ...                    # via proxy

The app does the same automatically when “生成今日回顾” is clicked and the assets are missing.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from sitwell_desktop.review import download
from sitwell_desktop.review.runner import download_root, review_roots


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--target", type=Path, help="destination directory (default: the app's review-model dir)")
    args = parser.parse_args()
    target = args.target or download_root()
    roots = [target] if args.target else review_roots()
    last = [""]

    def progress(stage: str, done: int, total: int) -> None:
        mb = 1024 * 1024
        line = f"\r{stage}: {done / mb:7.1f} / {total / mb:.1f} MB" if total else f"\r{stage}: {done / mb:7.1f} MB"
        if stage != last[0] and last[0]:
            print()
        last[0] = stage
        print(line, end="", flush=True)

    try:
        runtime, model = download.ensure_assets(roots, target, progress)
    except KeyboardInterrupt:
        print("\n已中断；再次运行会从断点继续。")
        return 130
    except download.DownloadError as exc:
        print(f"\n{exc}", file=sys.stderr)
        return 1
    print(f"\n模型：{model}\n运行器：{runtime}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
