"""End-to-end check of the real capture path on a video file (no webcam needed).

Runs the same code the app uses — ``CameraProcess`` (spawned subprocess + Pipe)
-> ``CaptureLoop`` -> ``FrameReader`` (real-time paced) -> MediaPipe Pose Lite +
Face Landmarker (VIDEO mode) -> ``ObservationTracker`` -> features — on a video,
then replays the frames through ``PostureEngine`` (calibrate on the first
stable second, skip the contrast step) and reports detection rates, feature
ranges and policy outcomes, per scripted segment when a sidecar JSON exists.

    python scripts/make_test_video.py              # once: tmp/test-posture.mp4 + .json
    python scripts/verify_pipeline.py              # uses tmp/test-posture.mp4
    python scripts/verify_pipeline.py --video my.mp4 --in-process
    python scripts/verify_pipeline.py --source camera:0 --seconds 20   # real/virtual camera

Synthetic videos only exercise the chain; they say nothing about real accuracy.
Exit code 1 if the scripted expectations (synthetic video only) are not met.
"""
import argparse
import json
import os
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent  # apps/desktop
sys.path.insert(0, str(ROOT / "src"))
os.environ.setdefault("MPLCONFIGDIR", str(ROOT / "tmp" / "mpl"))
os.environ.setdefault("MPLBACKEND", "Agg")

from sitwell_desktop.paths import model_path  # noqa: E402
from sitwell_desktop.posture.engine import Features, PostureEngine, Settings  # noqa: E402
from sitwell_desktop.vision.sources import SourceSpec  # noqa: E402

DEFAULT_VIDEO = ROOT / "tmp" / "test-posture.mp4"
FIELDS = list(Features.__dataclass_fields__)


def collect_subprocess(spec, seconds, tracking_method):
    from PySide6.QtCore import QCoreApplication, QTimer

    from sitwell_desktop.vision.camera import CameraProcess
    app = QCoreApplication.instance() or QCoreApplication([])
    frames, errors, statuses = [], [], []
    worker = CameraProcess(model_path(), spec, tracking_method)
    worker.frame_ready.connect(lambda packet: frames.append(slim(packet)))
    worker.failed.connect(errors.append)
    worker.status.connect(statuses.append)
    worker.finished.connect(app.quit)
    QTimer.singleShot(int(seconds * 1000), worker.requestInterruption)
    QTimer.singleShot(int((seconds + 30) * 1000), lambda: (errors.append("timeout"), app.quit()))
    worker.start()
    app.exec()
    return frames, errors, statuses


def collect_in_process(spec, seconds, tracking_method):
    from sitwell_desktop.vision.camera import CaptureLoop
    frames, errors, statuses = [], [], []
    deadline = time.monotonic() + seconds

    def emit(kind, value):
        {"frame": lambda v: frames.append(slim(v)), "failed": errors.append, "status": statuses.append}[kind](value)

    CaptureLoop(model_path(), spec, tracking_method, emit=emit, should_stop=lambda: time.monotonic() > deadline).run()
    return frames, errors, statuses


def slim(packet):
    """Drop the image; keep what the policy and the report need."""
    return {k: packet[k] for k in ("features", "reason", "timestamp", "latency_ms", "held", "tracking_method")}


def replay(frames, settings):
    """Feed frames to the policy like MainWindow._consume does."""
    engine = PostureEngine(settings)
    engine.begin_calibration()
    calibrated_at = None
    for frame in frames:
        decision = engine.update(frame["features"], frame["timestamp"], frame["reason"], held=bool(frame["held"]))
        if decision.state == "ready":
            calibrated_at = frame["t"]
            engine.finish_calibration()  # skip the optional contrast step
        frame["decision"] = decision
    return engine, calibrated_at


def stats(values):
    values = [v for v in values if v is not None]
    if not values:
        return None
    return {"min": round(min(values), 4), "median": round(statistics.median(values), 4), "max": round(max(values), 4)}


def summarize(frames):
    n = len(frames)
    feats = [f["features"] for f in frames]
    decisions = [f.get("decision") for f in frames]
    states = {}
    for d in decisions:
        if d is not None:
            states[d.state] = states.get(d.state, 0) + 1
    return {
        "frames": n,
        "detected": round(sum(x is not None for x in feats) / n, 3) if n else None,
        "head_and_shoulders": round(sum(bool(x and x.shoulders_visible) for x in feats) / n, 3) if n else None,
        "face": round(sum(bool(x and x.head_visible) for x in feats) / n, 3) if n else None,
        "held_frames": sum(bool(f["held"]) for f in frames),
        "states": states,
        "alerts": sum(bool(d and d.alert) for d in decisions),
        "max_bad_seconds": round(max((d.bad_seconds for d in decisions if d), default=0), 2),
        "max_conditions": max((int(d.metrics.get("condition_count", 0)) for d in decisions if d), default=0),
        # Fraction of judged frames on which each indicator exceeded its threshold.
        "condition_rates": condition_rates(decisions),
    }


def condition_rates(decisions):
    judged = [d for d in decisions if d is not None and "condition_count" in d.metrics]
    names = sorted({k for d in judged for k in d.metrics if k.startswith("condition_") and k != "condition_count"})
    return {n[len("condition_"):]: round(sum(d.metrics.get(n, 0) for d in judged) / len(judged), 2)
            for n in names} if judged else {}


def feature_ranges(frames):
    return {name: stats([getattr(f["features"], name) for f in frames if f["features"] is not None]) for name in FIELDS}


def check(segments, calibrated_at):
    """Expectations for the scripted synthetic video (make_test_video.py)."""
    by = {s["label"]: s for s in segments}
    results = {
        "calibrated_during_reference": calibrated_at is not None and calibrated_at < by["reference"]["end"],
        "detection_ge_90pct_outside_occlusion": all(
            s["summary"]["detected"] >= .9 for s in segments if s["kind"] != "dark" and s["summary"]["frames"]),
        "occlusion_unavailable_after_hold": by["occluded"]["late_unavailable"],
        "alert_while_head_lowered": by["head_lowered"]["summary"]["alerts"] >= 1,
        "side_lean_deviates": by["side_lean"]["summary"]["states"].get("deviating", 0)
                              + by["side_lean"]["summary"]["states"].get("alert", 0) > 0,
        "no_alert_in_upright_segments": all(by[k]["summary"]["alerts"] == 0 for k in ("reference", "recovered", "final")),
    }
    return results, all(results.values())


def main(argv=None):
    parser = argparse.ArgumentParser(description="SitWell video end-to-end pipeline check")
    parser.add_argument("--video", help=f"video file (default {DEFAULT_VIDEO.relative_to(ROOT)}, generated if missing)")
    parser.add_argument("--source", help="any SourceSpec text instead, e.g. camera:0")
    parser.add_argument("--seconds", type=float, help="stop after N seconds (default: whole video / 20 s camera)")
    parser.add_argument("--in-process", action="store_true", help="run CaptureLoop here instead of CameraProcess")
    parser.add_argument("--tracking", default="landmarks", choices=("landmarks", "upper_contour"))
    parser.add_argument("--report", default=str(ROOT / "tmp" / "pipeline-check.json"))
    args = parser.parse_args(argv)

    meta = None
    if args.source:
        spec = SourceSpec.parse(args.source)
        if spec.kind == "video":
            spec = SourceSpec("video", path=spec.path, loop=False)
    else:
        video = Path(args.video) if args.video else DEFAULT_VIDEO
        if not video.exists() and not args.video:
            sys.path.insert(0, str(ROOT / "scripts"))
            import make_test_video
            video = make_test_video.main([])
        spec = SourceSpec("video", path=str(video), loop=False)
    if spec.kind == "video":
        sidecar = Path(spec.path).with_suffix(".json")
        meta = json.loads(sidecar.read_text(encoding="utf-8")) if sidecar.exists() else None
    seconds = args.seconds or ((meta["seconds"] + 5) if meta else (600 if spec.kind == "video" else 20))

    print(f"Running {spec.label()} via {'CaptureLoop (in-process)' if args.in_process else 'CameraProcess'} …", flush=True)
    tick = time.perf_counter()
    collect = collect_in_process if args.in_process else collect_subprocess
    frames, errors, statuses = collect(spec, seconds, args.tracking)
    wall = time.perf_counter() - tick
    if not frames:
        print(json.dumps({"errors": errors, "statuses": statuses}, ensure_ascii=False, indent=2))
        raise SystemExit(1)
    t0 = frames[0]["timestamp"]
    for f in frames:
        f["t"] = f["timestamp"] - t0  # ~ video time: the reader paces in real time
    engine, calibrated_at = replay(frames, Settings())
    latencies = sorted(f["latency_ms"] for f in frames)
    report = {
        "source": spec.label(), "path": spec.path, "mode": "in-process" if args.in_process else "subprocess",
        "tracking_method": args.tracking, "errors": errors, "statuses": statuses,
        "wall_seconds": round(wall, 2), "frames": len(frames),
        "processed_fps": round(len(frames) / max(1e-6, frames[-1]["t"]), 2),
        "latency_ms": {"median": round(statistics.median(latencies), 1),
                       "p95": round(latencies[int(.95 * (len(latencies) - 1))], 1)},
        "overall": summarize(frames),
        "calibrated_at_s": None if calibrated_at is None else round(calibrated_at, 2),
        "session": {"valid_seconds": round(engine.valid_seconds, 2), "deviation_seconds": round(engine.deviation_seconds, 2),
                    "alerts": engine.alert_count},
        "feature_ranges": feature_ranges(frames),
    }
    if meta:
        segments = []
        for seg in meta["segments"]:
            inside = [f for f in frames if seg["start"] <= f["t"] < seg["end"]]
            entry = dict(seg, summary=summarize(inside), features={
                name: (stats([getattr(f["features"], name) for f in inside if f["features"] is not None]) or {}).get("median")
                for name in FIELDS})
            if seg["kind"] == "dark":
                late = [f for f in inside if f["t"] >= seg["start"] + 1.2]
                entry["late_unavailable"] = bool(late) and all(f["features"] is None for f in late)
            segments.append(entry)
        report["segments"] = segments
        if all(seg["summary"]["frames"] for seg in segments):
            report["checks"], report["passed"] = check(segments, calibrated_at)
            report["passed"] = report["passed"] and not errors
        else:  # stopped early (--seconds): report only
            report["passed"] = not errors
    else:
        report["passed"] = not errors
    target = Path(args.report)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print_summary(report)
    print("Full report:", target)
    if not report["passed"]:
        raise SystemExit(1)


def print_summary(report):
    o = report["overall"]
    print(f"{report['source']}: {report['frames']} frames in {report['wall_seconds']} s "
          f"({report['processed_fps']} fps processed, latency median {report['latency_ms']['median']} ms, "
          f"p95 {report['latency_ms']['p95']} ms)")
    print(f"detected {o['detected']:.0%}  head+shoulders {o['head_and_shoulders']:.0%}  face {o['face']:.0%}  "
          f"held frames {o['held_frames']}  calibrated at {report['calibrated_at_s']} s  alerts {o['alerts']}")
    for seg in report.get("segments", []):
        s, f = seg["summary"], seg["features"]

        def fmt(name, digits=3):
            return "-" if f[name] is None else f"{f[name]:.{digits}f}"
        print(f"  {seg['label']:<13} {seg['start']:>5.1f}-{seg['end']:<5.1f} n={s['frames']:<3} det={'-' if s['detected'] is None else format(s['detected'], '.0%')} "
              f"head_h={fmt('head_height')} off={fmt('head_offset')} tilt={fmt('shoulder_tilt', 1)} "
              f"span={fmt('shoulder_span')} face_y={fmt('face_y')} roll={fmt('face_roll', 1)} "
              f"maxcond={s['max_conditions']} bad={s['max_bad_seconds']}s alerts={s['alerts']} states={s['states']}")
        hot = {k: v for k, v in s["condition_rates"].items() if v >= .2}
        if hot:
            print(f"  {'':<13} over threshold: " + ", ".join(f"{k} {v:.0%}" for k, v in hot.items()))
    for name, ok in report.get("checks", {}).items():
        print(f"  [{'ok' if ok else 'FAIL'}] {name}")
    print("PASSED" if report["passed"] else "FAILED", report["errors"] or "")


if __name__ == "__main__":
    main()
