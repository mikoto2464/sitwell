"""Shared facts, figure paths and GB/T 7714 references for all SitWell reports.

Every number here was measured on 2026-12-14 on the dev box (Arch Linux, kernel 7.3,
Python 3.12, mediapipe 0.10.35 CPU) unless stated otherwise. Do not invent numbers in
the reports - take them from here or measure them.
"""
from pathlib import Path

HERE = Path(__file__).parent
DOCS = HERE.parent
FIG = HERE / "figs"

VERSION = "0.21.0"
DATE = "2026-12-14"
TEAM = "北极星"
PROJECT = "坐伴"
PROJECT_EN = "SitWell"
REV_REASON = "按 v0.21 重写正文并补充图表"

# ---------------------------------------------------------------- measured facts
FACTS = dict(
    # 2026-12-15 re-run (after the review-model downloader and SQLite-dir fix added tests)
    tests_desktop=249, tests_server=34, tests_mobile=34, tests_mobile_live=1,
    tests_total=249 + 34 + 34,
    desktop_test_seconds=20.5, server_test_seconds=4.5,
    # Real camera (laptop, 2026-12-14): alerts fire on lowering/leaning, 0/8 over threshold when upright,
    # 20-25 ms per frame shown by the app. Emulator (API 30) cross-device run (2026-12-15): notification
    # fired on time, the in-notification confirm (background isolate) reached the server, desktop reset ~14 s later.
    real_cam_latency="20–25 ms", emu_sync_seconds=14,
    # Synthetic posture video (make_test_video.py: MediaPipe public portrait.jpg, 49 s, 15 fps)
    video_seconds=49, video_fps=15,
    # run A (scripts/verify_pipeline.py report)
    runA_frames=586, runA_fps=11.98, runA_latency_median=20.8, runA_latency_p95=22.6,
    runA_detected=0.959, runA_valid_s=44.65, runA_deviation_s=21.57, runA_alerts=1, runA_calibrated_s=1.07,
    runA_checks_passed=5, runA_checks_total=6,
    runD_checks_passed=6,  # 2026-12-15 re-run for the terminal figure: 6/6  # boundary frame in the occlusion segment judged 'tracking'
    # run B (per-frame export used for figures)
    runB_frames=586, runB_latency_median=21.2, runB_latency_p95=24.2, runB_calibrated_s=1.08,
    runB_alert_time_s=14.46, runB_alert_bad_s=5.02,
    # earlier run by the refactoring agent (same video, mediapipe 0.10.21): 6/6 checks passed
    runC_checks_passed=6, runC_latency_median=19.6, runC_latency_p95=21.4,
    lowered_conditions=["head_drop", "head_vertical", "approach_ratio"],  # 100% over threshold while lowered
    side_lean_conditions=["head_shift", "head_vertical", "shoulder_sink", "shoulder_tilt"],
    # Code size (non-blank lines, 2026-12-14)
    # filled by loc() below
)

FIGS = {name: FIG / f"{name}.png" for name in (
    "system_architecture", "desktop_layers", "vision_pipeline", "engine_states", "metrics_geometry",
    "sync_sequence", "qr_login", "er_server", "local_schema", "deployment", "offline_sync",
    "reminder_timeline", "pipeline_timeseries", "segment_detection", "latency_hist", "test_counts",
    "dev_timeline", "sensitivity", "test_strategy", "capability_matrix")}

# ---------------------------------------------------------------- references (GB/T 7714-2015)
REFS = {
    "who2020": "World Health Organization. WHO guidelines on physical activity and sedentary behaviour[M/OL]. Geneva: World Health Organization, 2020[2026-12-14]. https://www.who.int/publications/i/item/9789240015128.",
    "nbs2024": "国家统计局. 第三次全国时间利用调查公报（第二号）[EB/OL]. (2024-10-31)[2026-12-14]. https://www.stats.gov.cn/sj/zxfb/202410/t20241031_1957216.html.",
    "healthychina": "中共中央, 国务院. “健康中国2030”规划纲要[EB/OL]. (2016-10-25)[2026-12-14]. https://www.gov.cn/zhengce/2016-10/25/content_5124174.htm.",
    "owen2010": "Owen N, Healy G N, Matthews C E, et al. Too much sitting: the population health science of sedentary behavior[J]. Exercise and Sport Sciences Reviews, 2010, 38(3): 105-113.",
    "healy2008": "Healy G N, Dunstan D W, Salmon J, et al. Breaks in sedentary time: beneficial associations with metabolic risk[J]. Diabetes Care, 2008, 31(4): 661-666.",
    "hse": "Health and Safety Executive. Working with display screen equipment (DSE): work routine and breaks[EB/OL]. [2026-12-14]. https://www.hse.gov.uk/msd/dse/work-routine.htm.",
    "cornell": "Cornell University Ergonomics Web. Ergonomic guidelines for arranging a computer workstation[EB/OL]. [2026-12-14]. https://ergo.human.cornell.edu/ergoguide.html.",
    "mediapipe": "Lugaresi C, Tang J, Nash H, et al. MediaPipe: a framework for building perception pipelines[EB/OL]. (2019-06-14)[2026-12-14]. https://arxiv.org/abs/1906.08172.",
    "blazepose": "Bazarevsky V, Grishchenko I, Raveendran K, et al. BlazePose: on-device real-time body pose tracking[EB/OL]. (2020-06-17)[2026-12-14]. https://arxiv.org/abs/2006.10204.",
    "facemesh": "Kartynnik Y, Ablavatski A, Grishchenko I, et al. Real-time facial surface geometry from monocular video on mobile GPUs[EB/OL]. (2019-07-15)[2026-12-14]. https://arxiv.org/abs/1907.06724.",
    "openpose": "Cao Z, Hidalgo G, Simon T, et al. OpenPose: realtime multi-person 2D pose estimation using part affinity fields[J]. IEEE Transactions on Pattern Analysis and Machine Intelligence, 2021, 43(1): 172-186.",
    "mp_pose": "Google. Pose landmark detection guide[EB/OL]. [2026-12-14]. https://ai.google.dev/edge/mediapipe/solutions/vision/pose_landmarker.",
    "mp_face": "Google. Face landmark detection guide[EB/OL]. [2026-12-14]. https://ai.google.dev/edge/mediapipe/solutions/vision/face_landmarker.",
    "mad": "Rousseeuw P J, Croux C. Alternatives to the median absolute deviation[J]. Journal of the American Statistical Association, 1993, 88(424): 1273-1283.",
    "qwen3": "Qwen Team. Qwen3 technical report[EB/OL]. (2025-05-14)[2026-12-14]. https://arxiv.org/abs/2505.09388.",
    "llamacpp": "Gerganov G, et al. llama.cpp: LLM inference in C/C++[EB/OL]. [2026-12-14]. https://github.com/ggml-org/llama.cpp.",
    "jwt": "Jones M, Bradley J, Sakimura N. JSON web token (JWT): RFC 7519[S/OL]. (2015-05)[2026-12-14]. https://www.rfc-editor.org/rfc/rfc7519.",
    "oauth": "Hardt D. The OAuth 2.0 authorization framework: RFC 6749[S/OL]. (2012-10)[2026-12-14]. https://www.rfc-editor.org/rfc/rfc6749.",
    "argon2": "Biryukov A, Dinu D, Khovratovich D, et al. Argon2 memory-hard function for password hashing and proof-of-work applications: RFC 9106[S/OL]. (2021-09)[2026-12-14]. https://www.rfc-editor.org/rfc/rfc9106.",
    "ddia": "Kleppmann M. Designing data-intensive applications[M]. Sebastopol: O'Reilly Media, 2017.",
    "fastapi": "Ramírez S. FastAPI documentation[EB/OL]. [2026-12-14]. https://fastapi.tiangolo.com/.",
    "sqlalchemy": "SQLAlchemy Project. SQLAlchemy 2.0 documentation[EB/OL]. [2026-12-14]. https://docs.sqlalchemy.org/en/20/.",
    "pyside": "The Qt Company. Qt for Python (PySide6) documentation[EB/OL]. [2026-12-14]. https://doc.qt.io/qtforpython-6/.",
    "flutter": "Google. Flutter documentation[EB/OL]. [2026-12-14]. https://docs.flutter.dev/.",
    "android_motion": "Android Developers. Motion sensors[EB/OL]. [2026-12-14]. https://developer.android.com/develop/sensors-and-location/sensors/sensors_motion.",
    "android_alarm": "Android Developers. Schedule alarms[EB/OL]. [2026-12-14]. https://developer.android.com/develop/background-work/services/alarms/schedule.",
    "uv": "Astral. uv: an extremely fast Python package and project manager[EB/OL]. [2026-12-14]. https://docs.astral.sh/uv/.",
    "workrave": "Workrave Project. Workrave: a program that assists in the recovery and prevention of RSI[EB/OL]. [2026-12-14]. https://workrave.org/.",
    "stretchly": "Hovancik J. Stretchly: the break time reminder app[EB/OL]. [2026-12-14]. https://hovancik.net/stretchly/.",
    "pyinstaller": "PyInstaller Development Team. PyInstaller manual[EB/OL]. [2026-12-14]. https://pyinstaller.org/en/stable/.",
    "gbt7714": "全国信息与文献标准化技术委员会. 信息与文献 参考文献著录规则: GB/T 7714—2015[S]. 北京: 中国标准出版社, 2015.",
    "iso25010": "International Organization for Standardization. Systems and software engineering — Systems and software quality requirements and evaluation (SQuaRE) — Product quality model: ISO/IEC 25010:2023[S]. Geneva: ISO, 2023.",
    "sitwell_src": "北极星. 坐伴（SitWell）v0.21.0 应用程序源代码及版本提交记录[CP]. 2026.",
    "pytest": "Krekel H, et al. pytest documentation[EB/OL]. [2026-12-14]. https://docs.pytest.org/.",
}


class Cite:
    """Number references in order of first citation: c = Cite(); c('who2020') -> '[1]'; c.list() -> texts."""

    def __init__(self):
        self.order: list[str] = []

    def __call__(self, *keys):
        nums = []
        for k in keys:
            if k not in REFS:
                raise KeyError(k)
            if k not in self.order:
                self.order.append(k)
            nums.append(self.order.index(k) + 1)
        return "[" + ",".join(str(n) for n in nums) + "]"

    def list(self):
        return [REFS[k] for k in self.order]


def loc():
    """Non-blank source lines per component (for scale tables)."""
    root = DOCS.parent
    groups = {
        "桌面端 Python": ("apps/desktop/src", "*.py"),
        "桌面端测试": ("apps/desktop/tests", "*.py"),
        "云服务 Python": ("apps/server/src", "*.py"),
        "云服务测试": ("apps/server/tests", "*.py"),
        "共享协议": ("packages/protocol/src", "*.py"),
        "手机端 Dart": ("apps/mobile/lib", "*.dart"),
        "手机端测试": ("apps/mobile/test", "*.dart"),
    }
    out = {}
    for name, (d, pat) in groups.items():
        files = list((root / d).rglob(pat))
        out[name] = (len(files), sum(sum(1 for line in f.read_text(encoding="utf-8").splitlines() if line.strip()) for f in files))
    return out
