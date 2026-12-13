"""Package source and portable files without including local user data."""
import hashlib
import argparse
from pathlib import Path
import sys
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from sitwell_desktop import __version__


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--portable-root", type=Path, default=ROOT / "dist" / "SitWell")
    args = parser.parse_args()
    output = ROOT / "output"
    output.mkdir(exist_ok=True)
    portable_root = args.portable_root
    if not (portable_root / "SitWell.exe").exists():
        raise SystemExit("Build the portable program first")
    portable = output / f"SitWell-{__version__}-Windows.zip"
    with ZipFile(portable, "w", ZIP_DEFLATED, compresslevel=6) as archive:
        for path in sorted(portable_root.rglob("*")):
            relative = path.relative_to(portable_root)
            if path.is_file() and relative.parts[0].lower() != "data":
                archive.write(path, "SitWell/" + relative.as_posix())
    source = output / f"SitWell-{__version__}-source.zip"
    selected = ["app.py", "SitWell.spec", "requirements.txt", "requirements-dev.txt",
                "pytest.ini", ".gitignore", "README.md", "TESTING.md", "TEST_REPORT.md",
                "DEVELOPMENT.md", "THIRD_PARTY_NOTICES.md", "先看这里.txt",
                "启动坐伴.bat", "演示模式.bat", "安装依赖.bat"]
    files = [ROOT / name for name in selected]
    for directory in ("sitwell", "tests", "tools", "models", "android"):
        files.extend(p for p in (ROOT / directory).rglob("*")
                     if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc")
    with ZipFile(source, "w", ZIP_DEFLATED, compresslevel=6) as archive:
        for path in sorted(files):
            archive.write(path, "SitWell-source/" + path.relative_to(ROOT).as_posix())
    checksums = []
    for path in (portable, source):
        with ZipFile(path) as archive:
            assert archive.testzip() is None, "Archive CRC check failed"
            assert not any(name.startswith("SitWell/data/") for name in archive.namelist())
        digest = hashlib.file_digest(path.open("rb"), "sha256").hexdigest()
        checksums.append(f"{digest}  {path.name}")
        print(f"{path.name}: {path.stat().st_size / 1024 / 1024:.1f} MiB, CRC passed")
    (output / f"SHA256SUMS-v{__version__}.txt").write_text("\n".join(checksums) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
