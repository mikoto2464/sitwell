# 桌面端坐姿识别流水线（维护者说明）

本文面向接手 `apps/desktop` 识别部分的开发者：从摄像头/视频取帧，到 MediaPipe 关键点、图像特征、个人校准、投票判定和计时提醒。所有路径相对 `apps/desktop/src/sitwell_desktop/`。

> 这些指标都是**图像中的相对量**，不是颈椎角度，不能用于医学判断。阈值是工程参数，不是医学标准。

## 1. 总览与数据流

```
            ┌──────────────── 采集子进程（multiprocessing spawn） ────────────────┐
SourceSpec ─▶ FrameReader ──BGR──▶ 镜像/缩放 ──RGB──▶ LandmarkDetector          │
(摄像头/视频)  vision/sources.py                    vision/detector.py          │
              实时节奏 ≤12 Hz                        Pose Lite + Face (VIDEO)    │
                                                           │ points/world/mask/face
                                                           ▼                     │
                                              ObservationTracker.observe         │
                                              vision/tracking.py（分组沿用 ≤1 s） │
                                                           │                     │
                                              extract_observation                │
                                              vision/observations.py             │
                                               ├ extract_body → posture/features.extract_features
                                               │   （实验：upper_shoulders 轮廓锚点）│
                                               └ posture/head.face_head（人脸 6 项）│
                                                           │                     │
              CaptureLoop.run（vision/camera.py）emit("frame", payload) ──Pipe──┐ │
            └───────────────────────────────────────────────────────────────────┼─┘
GUI 进程                                                                         ▼
  CameraProcess._poll（QTimer 24 ms，每次最多 4 条）→ frame_ready 信号
  → MainWindow._camera_frame → _consume → PostureEngine.update(features, timestamp, reason, held)
      posture/engine.py：校准 / 平滑 / 投票 / 偏离与恢复计时 / 提醒节流 → Decision → 界面
```

演示模式（`--demo`）不走子进程：`vision/demo.py:demo_points` 生成合成关键点，直接调用 `extract_features`。

## 2. 采集与进程间通信

| 位置 | 说明 |
| --- | --- |
| `vision/sources.py:SourceSpec` | 不可变、可 pickle 的来源描述：`kind="camera"`（`camera_index`）或 `"video"`（`path`、`loop`）。`SourceSpec.parse("0" / "camera:1" / "clip.mp4" / "video:路径")`，`label()` 返回“摄像头 0”/“视频 clip.mp4”。`as_source()` 接受 SourceSpec、int 或文本。 |
| `vision/sources.py:FrameReader` | 用 OpenCV 打开来源。摄像头：Windows 用 `CAP_DSHOW`，其它 `CAP_ANY`，请求 640×480；连续 12 次读帧失败报“摄像头画面中断”。视频：文件不存在/打不开/无画面都给出中文错误；按文件 FPS **实时**播放（处理慢于实时就 `grab()` 跳帧，绝不提前显示），`loop=True` 时到结尾回到第 0 帧（`set(POS_FRAMES)` 失败则重开文件）。两种来源的处理频率都限制在 `PROCESS_HZ = 12`。时钟、sleep、VideoCapture 都可注入，便于无摄像头测试（`tests/test_sources.py`）。 |
| `vision/detector.py:LandmarkDetector` | 加载两套模型，`detect(rgb, timestamp_ms)` 返回 `Detection(points, world, mask, face_points)`。 |
| `vision/camera.py:CaptureLoop` | 普通对象（不是 QThread）：读帧 → 水平镜像 → 宽度 >960 缩到 640 → BGR→RGB → 检测 → 跟踪 → `emit("frame", payload)`。状态与错误通过 `emit("status"/"failed", 文本)`。`MonotonicMs` 保证送给 MediaPipe 的毫秒时间戳严格递增（视频循环、时钟回退也不例外）。 |
| `vision/camera.py:_capture_in_process` | 子进程入口：把 emit 接到 `Pipe.send`，停止条件是 `stopping` Event；GUI 端管道断开时安静退出。 |
| `vision/camera.py:CameraProcess` | GUI 侧 `QObject`：`CameraProcess(model, source: SourceSpec | int, tracking_method, parent=None)`；信号 `frame_ready(object)`、`status(str)`、`failed(str)`、`finished()`；方法 `start()`、`requestInterruption()`。停止时先设 Event，1.2 s 内未退出就 `terminate()`（卡死的摄像头驱动也能结束）。子进程退出后会把管道里剩余的消息读完再发 `finished`（非循环视频的最后几帧不会丢）。 |

帧 payload（UI 依赖，保持不变）：

| 键 | 内容 |
| --- | --- |
| `image` | RGB ndarray（已镜像） |
| `points` | 33 个显示用关键点；沿用点带 `held=True` |
| `features` | `Features` 或 `None` |
| `reason` | 不可判断原因 / 沿用说明 / “仅检测头部” |
| `latency_ms` | 本帧处理耗时 |
| `timestamp` | 处理完成时的 `time.monotonic()`（秒），引擎计时用它 |
| `tracking_method` | `"landmarks"` 或 `"upper_contour"` |
| `held` | `{分组名: 已沿用秒数}`，全部实时时为空 dict |

## 3. 模型

`vision/detector.py`，两者都是 **VIDEO 运行模式**（需要严格递增时间戳，模型内部会做跨帧跟踪）：

- **Pose Landmarker Lite**（`assets/models/pose_landmarker_lite.task`）：`num_poses=1`，检测/存在/跟踪置信度均为 `POSE_CONFIDENCE = 0.6`；只有实验轮廓方法才输出分割掩码。输出 33 个归一化点（x、y ∈ 0..1，带 visibility、presence）和世界坐标（米，髋部为原点）。
- **Face Landmarker**（`assets/models/face_landmarker.task`）：`num_faces=1`，三项置信度均为 `FACE_CONFIDENCE = 0.6`；输出 478 点面网格，点上不带 visibility/presence（为 `None`）。

模型由 `scripts/download_model.py` 从 Google 公开地址下载并校验 SHA-256。

## 4. 关键点可见性规则（统一定义）

`posture/landmarks.py` 是唯一来源：

| 常量 / 函数 | 值 | 用途 |
| --- | --- | --- |
| `LANDMARK_CONFIDENCE` | 0.65 | 任何参与测量的点，visibility 与 presence 都需 ≥0.65 |
| `CONTOUR_SEARCH_CONFIDENCE` | 0.55 | 仅实验轮廓：用耳/眼估计搜索带宽度时的较低门槛 |
| `FRAME_MARGIN` | 0.01 | x、y 需在 [0.01, 0.99] 内，否则视为出画 |
| `SHOULDER_SPAN_MIN/MAX` | 0.10 / 0.85 | 两肩距离占画面宽度的范围（太远/太近） |
| `landmark_visible(p)` | | 有限坐标 + 在画面内 + 置信度达标；模型没给出的 visibility/presence（`None`）不算拒绝 |
| `shoulder_span_ok(a, b, w, h)` | | 肩宽像素距离在上述范围内 |

还定义了关键点编号：Pose 鼻 0、眼 2/5、耳 7/8、肩 11/12；Face 鼻尖 1、外眼角 33/263。

## 5. 特征（`posture/features.py`、`posture/head.py`）

记号：鼻 N=(x,y)（归一化），两肩按 x 排序为 A、B，图像宽高 W、H；`span = |AB|`（像素）。所有长度先换算成像素，再按肩宽或画面宽归一化，因此与分辨率、纵横比无关。

### 5.1 头肩模式 8 项（`extract_shoulder_features`）

前提：鼻、双肩都 `landmark_visible`；肩宽在 10%–85% 画面宽；肩中点低于鼻子。

| 字段 | 公式 | 几何含义 | 对应投票指标 |
| --- | --- | --- | --- |
| `head_height` | (肩中点 y − 鼻 y)·H / span | 鼻子高出肩线多少个肩宽；低头/驼背时变小 | `head_drop` = 参考 − 当前（只看降低） |
| `head_offset` | (鼻 x − 肩中点 x)·W / span | 头相对肩中点的左右偏移 | `head_shift` = |Δ| |
| `shoulder_tilt` | atan2(dy, dx)（度） | 肩线与水平线夹角；侧倾、单肩下沉 | `shoulder_tilt` = |Δ| |
| `shoulder_span` | span / W | 肩宽占画面比例；前倾靠近镜头变大，侧身变小 | `approach_ratio` = 当前/参考，比较 |比值−1| |
| `head_depth`（可选） | ((左肩 z+右肩 z)/2 − 鼻 z) / 3D 肩宽 | 世界坐标估计的“头在肩前方多少”；需世界坐标有效且 3D 肩宽 >0.05 m | `head_forward` = Δ |
| `shoulder_level`（可选） | 肩中点 y·H / W | 肩线在画面中的绝对高度 | `shoulder_sink` = Δ / 参考肩宽 |
| `face_scale`（可选） | 两耳距离 / span（两耳都可见且 >2% 画面宽） | 头相对肩的投影大小；探头时变大 | `face_growth` = 当前/参考 − 1 |
| `head_level`（可选） | 鼻 y·H / W | 头在画面中的绝对高度 | `head_vertical` = Δ / 参考肩宽 |

前四项为必需组 `SHOULDER_FIELDS`，`Features.shoulders_visible` 要求它们齐全且 `shoulder_span > 0.03`。可选项缺失时对应指标不参与投票（也不算“正常”）。

### 5.2 仅头部 6 项（`measure_head`）

输入鼻点和两眼点（真实摄像头路径用 Face Landmarker：鼻尖 1、外眼角 33/263；演示/纯 Pose 路径用 Pose 0/2/5）。两眼按 x 排序为 a、b，`d = |ab|`（像素，需在画面宽 1.2%–70%），单位向量 u = ab/d，鼻相对两眼中点的像素偏移 n。

| 字段 | 公式 | 含义 | 投票指标（Δ = 当前 − 参考） | 基础阈值 |
| --- | --- | --- | --- | --- |
| `face_x` | 鼻 x | 头在画面中的左右位置 | `face_horizontal` = Δ / 参考 face_width | 0.40 |
| `face_y` | 鼻 y·H/W | 头在画面中的上下位置 | `face_vertical` = Δ / 参考 face_width | 0.35 |
| `face_width` | 2.5·d / W | 面部投影大小（≈脸宽）；靠近/远离镜头 | `face_scale_change` = 当前/参考 − 1 | 0.20 |
| `face_roll` | atan2(两眼 dy, dx)（度） | 头部侧倾 | `face_roll_change` | 12° |
| `face_pitch` | (n 在垂直于眼线方向的分量) / d | 鼻子在眼线下方多远；低头/抬头改变它 | `face_pitch_change` | 0.15 |
| `face_yaw` | (n 在眼线方向的分量) / d | 鼻子偏离两眼中点；左右转头 | `face_yaw_change` | 0.22 |

`Features.head_visible` 要求六项齐全且 `face_width ≥ 0.03`。

### 5.3 观察组合（`vision/observations.py:extract_observation`）

- `extract_body(points, world, mask, w, h, method)`：`landmarks`（默认）直接 `extract_features`；`upper_contour` 先找轮廓锚点代替肩关节（见第 10 节）。
- 摄像头路径总会传 `face_points`：六个头部字段**只**来自 Face Landmarker，不与 Pose 的眼鼻混用，避免参考与当前帧基准不一致。
- 肩不可见时返回“肩部不可见，仅检测头部”，显示点只保留头部（不画假的肩）。

## 6. 短时沿用（`vision/tracking.py:ObservationTracker`）

三组独立：Pose 头部点（0–10，判据是鼻子可见）、双肩（11–12 且肩宽合格；实验方法用轮廓锚点）、Face 网格（`face_head` 成功）。

- 某组本帧不合格时，沿用它**最后一次实时**坐标，最多 `HOLD_SECONDS = 1.0` 秒；沿用不刷新期限，超时即删除。
- 画面尺寸改变或时间倒退时清空所有组。
- 任一 Pose 组被沿用时丢弃世界坐标（不把旧 2D 点与新深度混用）。
- 返回的 `held` 只列出**对当前检测范围有影响**的组：头肩模式列出“头部姿态点”“肩部”；仅头部模式才列出“面部”。头肩模式下人脸网格不投票，所以单帧人脸漏检不会暂停头肩判断。
  - 已知边界：若参考只有头部（启动时肩不在画面内）而当前帧肩可见，引擎仍按仅头部判断，此时被沿用的人脸点不会标记为 held（最多 1 秒的旧人脸值参与判断）。

## 7. 校准（`posture/engine.py:PostureEngine._capture_reference`）

`begin_calibration()` 清空参考、噪声、个人对照后开始采样：

1. 每帧加入 `samples`；遇到不可用帧、沿用帧（`held=True`）或相邻帧间隔 >`MAX_FRAME_GAP = 0.8 s` 时清空重来——校准只用连续的实时画面。
2. **稳定性**：取最近 20 个样本，若某字段（≥6 个值）总体标准差超过 `CALIBRATION_STABILITY` 中的上限（head_height 0.1、head_offset 0.1、shoulder_tilt 4°、shoulder_span 8%（相对均值）、face_x/face_y 0.025、face_width 8%（相对）、face_roll 4°、face_pitch 0.10、face_yaw 0.12），判为移动，从当前帧重新开始。
3. 采满 `CALIBRATION_SECONDS = 1.0` 秒且 ≥`MIN_CALIBRATION_SAMPLES = 8` 帧后，每个字段若出现率 ≥75%（`CALIBRATION_PRESENCE`）取**中位数**，否则为 `None`；必需组（头肩 4 项、头部 6 项）只要有一项缺失整组置空。
4. 如果两组都被置空（没有可用参考），**不会**宣布完成，而是从当前帧继续采集。
5. 完成时用 `personalization.noise_estimate` 估计每个字段的参考噪声：`max(下限, 1.4826 × MAD)`（MAD 为中位数绝对偏差，各字段下限见 `NOISE_FLOORS`）。

第二步“漏检姿态”（`begin_problem_capture` → `_capture_problem`）同样采 1 秒 ≥8 帧，交给 `fit_contrast`，见第 11 节。

## 8. 阈值与灵敏度（`classify` / `classify_head`）

每项指标的阈值 = `max(基础阈值 × 灵敏度系数, 3 × 参考噪声 / 归一化除数)`。噪声项保证高灵敏度时也不会低于本人校准时的抖动。

`Settings.sensitivity_factor()`：`high` 0.55（默认）、`sensitive` 1.0、`standard` 1.35、`relaxed` 1.7；设置 `sensitivity_percent`（1–100）时为 `2.0 − 0.019 × 百分比`。

头肩模式基础阈值（`Settings`）：head_drop 0.12、head_shift 0.20、tilt 6°、approach_ratio 1.14（即 ±14%）、head_forward 0.18、shoulder_sink 0.13、face_growth 0.14、head_vertical 0.08（代码常量）。仅头部模式基础阈值见 5.2 表。

每项的 `ratio = |指标| / 阈值`（head_drop 只取正值），`ratio > 1` 计为超阈值。

## 9. 投票、平滑与计时（`PostureEngine.update`）

- **检测范围**：当前帧与参考都有头肩 → 头肩模式（8 项，**≥3 项**超阈值判偏离，`MIN_DEVIATION_CONDITIONS`）；否则仅头部模式（6 项，**≥2 项**，`MIN_HEAD_CONDITIONS`），且要求当前帧与参考都有头部。缺失指标不投票，也不计入“可用”。`metrics` 中写入每项 `condition_*`、`condition_count`、`available_conditions`、`trigger_ratio`。
- **平滑**：判定前对特征做指数平滑，`alpha = 1 − exp(−dt / 0.18 s)`（`_smooth`）；断帧、切换检测范围后重新起始。
- **时间**：`dt` 为相邻两次调用的时间差；`dt < 0` 或 `> 0.8 s` 视为断帧，`dt` 记 0 并重置连续性（保留 `bad_run`）。
- **偏离计时**：上一帧和本帧都是有效偏离时 `bad_run += dt`；`bad_run ≥ hold_seconds`（默认 5 s）、本段尚未提醒、距上次提醒 ≥`cooldown_seconds`（默认 60 s）且不在 `snoozed_until` 之前 → `alert`。每个偏离段只提醒一次。
- **恢复**：连续未偏离累计 `good_run ≥ recovery_seconds`（1 s）才把 `bad_run` 清零并允许下一段提醒；短暂恢复只暂停、保留 `bad_run`。
- **会话统计**：`valid_seconds`（有效观察）、`deviation_seconds`（偏离）、`alert_count`，由 `storage.py` 落库。
- **不可判断 / 断帧 / 切换检测范围**：不计时，保留 `bad_run`，但恢复确认要重新累计。
- **沿用帧（`held=True`）**：状态 `holding`，暂停而非重置——本帧不增加任何时间，不确认恢复，`bad_run`、`good_run`、上一帧有效/偏离状态和平滑都保持；`previous_time` 移到沿用帧，下一实时帧只累计“沿用帧之后”的那段时间，跨越沿用帧的整段间隔不计。实时/沿用逐帧交替时，计时以约一半速度继续，而不是冻结。
- **暂缓提醒**：UI 直接设置 `engine.snoozed_until`（`inf` 表示直到手动恢复）；暂缓期间照常观察和计时，只是不发提醒。

重置入口：`begin_calibration()` / `reset_reference()`（清参考，前者进入校准）、`reset_continuity()`（清连续性和本段偏离）、`pause_for_contrast()`、`finish_calibration()`。

## 10. 实验：上肩轮廓（`vision/upper_shoulders.py`）

需要 Pose 分割掩码。用鼻子（≥0.65）定位人体连通域，用耳距（或眼距 ×2.5，门槛 0.55）估计脸宽，在脸左右 0.80–1.35 倍脸宽、鼻下 0.25–3.5 倍脸宽的带内逐列找前景（概率 ≥0.65）的上边缘：要求下方连续前景、上方背景，候选点足够多且纵向离散度小，取最接近中位数的真实轮廓像素作为“肩”锚点，再走同一 `extract_features`。不外推出画面外的部位。只有在用户选择“上肩轮廓”时启用，切换需结束守护并重新校准。

## 11. 个人姿态对照（`posture/personalization.py`）

校准第二步采集用户“漏检的”姿态。对每个字段，若该姿态中位数与参考之差 ≥2 个噪声尺度，就记入方向向量；总分离度（噪声归一化差的范数）<4 时拒绝（“区分度不足”）。之后每帧计算当前偏移在该方向上的投影（0–2）与夹角（余弦 <0.45 记 0），写入 `metrics["contrast_match"]`。**仅作观察，不参与投票**；可用特征能量不足 70% 时返回 `None`（显示“个人对照暂不可判断”）。

## 12. 局限

- 单目 2D 相对量：侧身、遮挡、衣着、光照、镜头位置都会影响；移动镜头或换座位后必须重新校准。
- `head_depth` 来自 Pose 世界坐标估计，噪声大，只作为八项之一。
- 仅头部模式只能说明头部是否接近参考，不能推断肩背状态。
- 只跟踪一个人（`num_poses=1`、`num_faces=1`）；多人入镜可能跳到另一个人。
- 处理频率上限 12 Hz；较慢的电脑上实际帧率更低，平滑和计时按真实时间计算，不受影响。

## 13. 无摄像头测试

### 13.1 自动化测试（不需要模型）

```bash
cd apps/desktop && QT_QPA_PLATFORM=offscreen ../../.venv/bin/python -m pytest -q
```

`tests/test_sources.py` 用 OpenCV 现场写的小视频和假时钟、假检测器，覆盖解析、实时节奏、跳帧、循环、时间戳单调和中文错误信息。

### 13.2 合成测试视频 + 端到端检查（使用真实模型）

```bash
cd apps/desktop
../../.venv/bin/python scripts/make_test_video.py      # 首次会下载 MediaPipe 公开示例 portrait.jpg 到 tmp/fixtures/
../../.venv/bin/python scripts/verify_pipeline.py      # CameraProcess 子进程 + 真实模型，按实时节奏跑完整段视频
../../.venv/bin/python scripts/verify_pipeline.py --in-process --video 其他视频.mp4
../../.venv/bin/python scripts/verify_pipeline.py --source camera:0 --seconds 20   # 真实或虚拟摄像头
```

`make_test_video.py` 把一张人物照片放进 640×480 画面，按时间线做几何变换：参考 8 s → 头部相对肩部下移并略微靠近镜头 10 s → 恢复 5 s → 整体侧倾 9° 8 s → 黑屏遮挡 3 s → 恢复，并附带轻微晃动和噪声；时间线写入同名 `.json`。`verify_pipeline.py` 报告处理帧率、延迟、检出率、每段特征中位数、引擎状态和提醒次数，并检查预期（参考段完成校准、低头段提醒、侧倾段判偏离、直立段无提醒、遮挡超过 1 s 后不可判断）。报告写入 `tmp/pipeline-check.json`。这只验证链路，不代表真实准确率。

`scripts/verify_head_pipeline.py tmp/fixtures/portrait.jpg` 检查仅头部画面和沿用/过期逻辑。

### 13.3 在应用中使用视频

启动参数 `--source` 接受与 `SourceSpec.parse` 相同的文本（`0`、`camera:1` 或视频路径，视频默认循环播放），例如 `python -m sitwell_desktop --source tmp/test-posture.mp4`；之后照常“开始坐姿守护”并校准。代码中直接构造 `CameraProcess(model, SourceSpec(...), tracking_method)` 即可。

### 13.4 虚拟摄像头

需要让应用“以为”自己在读摄像头时：

- **Linux：v4l2loopback**
  ```bash
  sudo modprobe v4l2loopback devices=1 video_nr=10 card_label="SitWell Test" exclusive_caps=1
  ffmpeg -re -stream_loop -1 -i apps/desktop/tmp/test-posture.mp4 -vf format=yuv420p -f v4l2 /dev/video10
  ```
  然后在应用中选择摄像头编号 10（或 `--source camera:10`）。
- **Windows / macOS：OBS 虚拟摄像机**：OBS 中添加“媒体源”指向测试视频并勾选循环，点击“启动虚拟摄像机”，在应用中切换到 OBS Virtual Camera 对应的编号（Windows 一般在物理摄像头之后，如 1）。

## 14. 代码索引

| 功能 | 文件:函数 |
| --- | --- |
| 来源描述与读帧节奏 | `vision/sources.py:SourceSpec`、`FrameReader.read` |
| 模型加载与推理 | `vision/detector.py:LandmarkDetector.detect` |
| 采集循环 / 子进程 / Qt 封装 | `vision/camera.py:CaptureLoop.run`、`_capture_in_process`、`CameraProcess` |
| 分组沿用 | `vision/tracking.py:ObservationTracker.observe` |
| 观察组合 | `vision/observations.py:extract_observation`、`extract_body` |
| 可见性常量 | `posture/landmarks.py` |
| 头肩特征 | `posture/features.py:extract_shoulder_features`、`extract_features` |
| 头部特征 | `posture/head.py:measure_head`、`face_head`、`pose_head` |
| 校准 | `posture/engine.py:PostureEngine._capture_reference` |
| 判定 | `posture/engine.py:PostureEngine.classify`、`classify_head`、`_votes` |
| 计时与提醒 | `posture/engine.py:PostureEngine.update` |
| 个人对照 | `posture/personalization.py:fit_contrast`、`ContrastTemplate.match` |
| 上肩轮廓 | `vision/upper_shoulders.py:upper_shoulder_points` |
| 离线模型自检 | `vision/diagnostics.py:verify_model` |
| 合成测试视频 / 端到端 | `scripts/make_test_video.py`、`scripts/verify_pipeline.py` |

## 15. 已知环境问题（2026-12）

- 在 Linux 开发机（Arch，Ryzen 5600X + NVIDIA GPU）上，锁定版本 `mediapipe==1.2.2` 在创建 PoseLandmarker 时进程被 SIGKILL（CPU delegate、禁用 EGL 均无效）；同机临时环境中的 `mediapipe==0.10.21` 正常。Windows 目标平台不受影响与否需实机确认。本机端到端检查是在临时 venv（mediapipe 0.10.21、opencv 4.11）中用 `PYTHONPATH=src` 运行的。
- Face Landmarker 的网格点在不同 MediaPipe 版本中 visibility/presence 为 `None` 或 `0.0`，因此 `face_head` 不使用逐点分数（`measure_head(..., use_scores=False)`），只要求点在画面内；人脸是否存在由模型的 presence 阈值决定。
