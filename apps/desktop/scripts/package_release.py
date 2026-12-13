"""Zip the portable build and a source snapshot, without any local user data.

Run after ``scripts/build.ps1``:  ``uv run python apps/desktop/scripts/package_release.py``
Outputs go to ``apps/desktop/output/``.
"""
import argparse
import hashlib
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from sitwell_desktop import __version__

DESKTOP = Path(__file__).resolve().parent.parent  # apps/desktop
REPO = DESKTOP.parent.parent
SKIP_PARTS = {"__pycache__", ".pytest_cache", ".ruff_cache"}


def source_files() -> list[tuple[Path, str]]:
    """(path, archive name) pairs for the source snapshot; missing items are skipped."""
    selected: list[Path] = [DESKTOP / "pyproject.toml", *sorted(DESKTOP.glob("*.bat"))]
    for directory in ("src", "tests", "scripts", "packaging", "assets/models"):
        root = DESKTOP / directory
        if root.is_dir():
            selected.extend(p for p in sorted(root.rglob("*"))
                            if p.is_file() and not SKIP_PARTS.intersection(p.parts) and p.suffix != ".pyc")
    pairs = [(path, "SitWell-source/apps/desktop/" + path.relative_to(DESKTOP).as_posix())
             for path in selected if path.is_file()]
    # Other workspace members are needed for ``uv sync`` against the root lockfile.
    for member in ("packages/protocol", "apps/server"):
        root = REPO / member
        for item in ("pyproject.toml", "src"):
            target = root / item
            files = [target] if target.is_file() else sorted(target.rglob("*")) if target.is_dir() else []
            pairs.extend((p, f"SitWell-source/{member}/" + p.relative_to(root).as_posix()) for p in files
                         if p.is_file() and not SKIP_PARTS.intersection(p.parts) and p.suffix != ".pyc")
    for name in ("README.md", "ARCHITECTURE.md", "THIRD_PARTY_NOTICES.md", "pyproject.toml", "uv.lock"):
        path = REPO / name
        if path.is_file():
            pairs.append((path, "SitWell-source/" + name))
    return pairs


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--portable-root", type=Path, default=DESKTOP / "dist" / "SitWell")
    args = parser.parse_args()
    output = DESKTOP / "output"
    output.mkdir(exist_ok=True)
    portable_root = args.portable_root
    if not (portable_root / "SitWell.exe").exists():
        raise SystemExit("Build the portable program first (scripts/build.ps1)")
    portable = output / f"SitWell-{__version__}-Windows.zip"
    with ZipFile(portable, "w", ZIP_DEFLATED, compresslevel=6) as archive:
        for path in sorted(portable_root.rglob("*")):
            relative = path.relative_to(portable_root)
            if path.is_file() and relative.parts[0].lower() != "data":
                archive.write(path, "SitWell/" + relative.as_posix())
    source = output / f"SitWell-{__version__}-source.zip"
    with ZipFile(source, "w", ZIP_DEFLATED, compresslevel=6) as archive:
        for path, name in source_files():
            archive.write(path, name)
    checksums = []
    for path in (portable, source):
        with ZipFile(path) as archive:
            assert archive.testzip() is None, "Archive CRC check failed"
            assert not any(name.startswith("SitWell/data/") for name in archive.namelist())
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        checksums.append(f"{digest}  {path.name}")
        print(f"{path.name}: {path.stat().st_size / 1024 / 1024:.1f} MiB, CRC passed")
    (output / f"SHA256SUMS-v{__version__}.txt").write_text("\n".join(checksums) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
