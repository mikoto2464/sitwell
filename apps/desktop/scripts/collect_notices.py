"""Preserve original distribution notices alongside the portable application."""
import argparse
import json
import shutil
import sys
from importlib import metadata
from pathlib import Path


def main():
    root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser()
    parser.add_argument("--destination", type=Path, default=root / "dist" / "SitWell" / "THIRD_PARTY_LICENSES")
    destination = parser.parse_args().destination
    destination.mkdir(parents=True, exist_ok=True)
    manifest = []
    for distribution in metadata.distributions():
        name = distribution.metadata.get("Name", "unknown")
        version = distribution.version
        notices = []
        for item in distribution.files or []:
            lowered = str(item).lower()
            if not any(word in Path(lowered).name for word in ("license", "notice", "copying")) and "/licenses/" not in lowered:
                continue
            source = Path(distribution.locate_file(item))
            if not source.is_file():
                continue
            # Only metadata-owned relative file paths; never follow ../ outside.
            safe = [part for part in item.parts if part not in ("..", ".")]
            target = destination / name / Path(*safe)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
            notices.append(str(target.relative_to(destination)))
        manifest.append({"name": name, "version": version,
                         "license_expression": distribution.metadata.get("License-Expression"),
                         "homepage": distribution.metadata.get("Home-page"), "notice_files": notices})
    python_license = Path(sys.base_prefix) / "LICENSE.txt"
    if python_license.exists():
        shutil.copy2(python_license, destination / "PYTHON-LICENSE.txt")
    (destination / "distributions.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Collected upstream notice files for {len(manifest)} installed distributions.")


if __name__ == "__main__":
    main()
