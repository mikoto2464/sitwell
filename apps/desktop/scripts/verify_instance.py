"""Check source/frozen process exit and duplicate activation with isolated data."""
import argparse
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from sitwell_desktop import __version__
from sitwell_desktop.instance import InstanceGate
from PySide6.QtCore import QCoreApplication


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--exe", type=Path)
    args = parser.parse_args()
    app = QCoreApplication.instance() or QCoreApplication([])
    source = "frozen" if args.exe else "source"
    command = [str(args.exe.resolve())] if args.exe else [sys.executable, "-m", "sitwell_desktop"]
    directory = ROOT / "tmp" / f"v{__version__}-{source}-instance-{time.time_ns()}"
    directory.mkdir(parents=True)
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "SITWELL_DATA_DIR": str(directory)}
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    checks = {}
    with (directory / "process.log").open("w", encoding="utf-8") as log:
        direct = subprocess.run(command + ["--quit-after", ".3"], cwd=ROOT, env=env,
                                stdout=log, stderr=log, creationflags=flags, timeout=15)
        checks["explicit_exit_returns"] = direct.returncode == 0
        gate = InstanceGate(directory)
        checks["exit_releases_lock"] = gate.acquire()
        gate.close()
        primary = subprocess.Popen(command + ["--quit-after", "5"], cwd=ROOT, env=env,
                                   stdout=log, stderr=log, creationflags=flags)
        secondary = None
        try:
            deadline = time.monotonic()+8
            while not (directory / "sitwell.lock").exists() and time.monotonic() < deadline and primary.poll() is None:
                time.sleep(.02)
            checks["primary_owns_lock"] = not gate.acquire()
            checks["primary_answers_activation"] = gate.activate_existing(timeout_ms=3000)
            secondary = subprocess.Popen(command, cwd=ROOT, env=env, stdout=log, stderr=log, creationflags=flags)
            checks["duplicate_exits_without_modal_block"] = secondary.wait(timeout=3) == 0
            checks["primary_survives_duplicate"] = primary.poll() is None
            checks["primary_eventually_exits"] = primary.wait(timeout=8) == 0
            checks["lock_released_after_duplicate"] = gate.acquire()
            gate.close()
        finally:
            for process in (secondary, primary):
                if process is not None and process.poll() is None:
                    process.kill()  # Only this tool's isolated test children.
                    process.wait()
    db = sqlite3.connect(directory / "sitwell.sqlite3")
    checks["no_camera_session_created"] = db.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 0
    db.close()
    report = dict(passed=all(checks.values()), source=source, checks=checks,
                  scope="isolated offscreen processes; no webcam or user data")
    output = ROOT / "output" / f"verification-v{__version__}" / f"{source}-instance.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
