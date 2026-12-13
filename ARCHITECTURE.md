# SitWell 架构说明

面向开发者的代码结构与运行逻辑概览。用户功能说明见 `README.md`，构建见 `重建项目说明.md`，实机复测清单见 `TESTING.md`。

## 组成

| 部分 | 位置 | 技术 |
| --- | --- | --- |
| Windows 桌面端 | `app.py`、`sitwell/` | Python 3.12、PySide6、MediaPipe、OpenCV、SQLite |
| Android 伴侣端 | `android/` | 纯 Java（无 Gradle），`tools/build_android*.ps1` 直接调用 javac/d8/aapt2 |
| 本地 AI 回顾 | `review-model/`（不在 git 中） | llama.cpp + Qwen3-0.6B，子进程调用 |
| 视觉模型 | `models/*.task` | MediaPipe Pose Landmarker Lite、Face Landmarker |

## 桌面端模块

```
app.py
 ├─ instance.InstanceGate        单实例锁（QLockFile）+ 再次启动时唤回窗口（QLocalServer）
 └─ ui.MainWindow                QMainWindow + DashboardMixin + CompanionMixin
      ├─ storage.Store           SQLite（WAL），只在 GUI 线程访问
      ├─ engine.PostureEngine    校准、投票判定、偏离/恢复计时、提醒节流（纯逻辑，无 Qt）
      ├─ vision.CameraProcess    摄像头 + MediaPipe 推理在独立子进程，Pipe 回传结果
      ├─ wellbeing               喝水/起身提醒计时、坐姿建议文本与显示防抖（AdvicePresenter）
      ├─ dashboard               首页、坐姿页、健康页（MainWindow 的 mixin）
      ├─ companion               托盘、免打扰、暂停提醒、页内反馈面板（mixin）
      ├─ phone_panel + phone_link  双端连接页；HTTPS 服务在后台线程
      ├─ review_panel + daily_review  AI 今日回顾；QProcess 调 llama-completion
      └─ motion.PageStack        页面切换动画
```

`MainWindow` 内一个 100 ms 的 `QTimer`（`_tick`）统一驱动：唤回请求检查、免打扰到期、健康提醒、手机同步、演示数据推进、断帧判断，以及每 5 秒一次的会话落盘。

## 坐姿检测数据流

```
摄像头子进程 (vision.py)
  cv2 读帧 → MediaPipe Pose + Face
    → tracking.ObservationTracker   头/肩/脸分组；漏检时沿用上次实时坐标最多 1 秒，并标记 held
    → observations.extract_observation
         ├─ 默认：engine.extract_features（关键点）+ head.face_head（人脸）
         └─ 实验：upper_shoulders（分割轮廓找上肩）
    → Pipe 发送 {image, points, features, held, timestamp}
GUI 进程
  QTimer 24 ms 轮询 Pipe → _consume → engine.update(features, ts, held) → Decision
    → 界面渲染 / 建议防抖 / 页内提醒面板 / store.event
```

演示模式（`--demo`）跳过摄像头，由 `demo.demo_points` 生成合成关键点，直接进入 `extract_features`。

### PostureEngine 判定规则

- **校准**：约 1 秒稳定、连续可见的样本取中位数作为参考；可选第二步采集“漏检姿态”拟合个人对照（`personalization.py`，仅作观察，不投票）。
- **检测范围**：参考与当前帧都有肩 → 头肩模式（8 项指标，≥3 项超阈值判偏离）；否则仅头部模式（6 项人脸指标，≥2 项）。
- **计时**：偏离累计 `bad_run` 达到 `hold_seconds`（默认 5 s）触发提醒，每个偏离段只提醒一次，并受全局冷却限制；连续 `recovery_seconds`（1 s）未偏离才清零。
- **不可判断 / 沿用旧点 / 断帧 / 切换检测范围**：不计时，保留 `bad_run`。
- 灵敏度通过 `Settings.sensitivity_factor()` 统一缩放阈值，阈值下限受校准噪声约束。

## 双端连接协议

PC 为服务端，手机为客户端；只在用户主动开启时监听所选私网 IP 的 TCP 8765。

1. PC 每次开启都生成新的自签 P-256 证书（30 天）和 10 分钟有效的配对码。二维码：`sitwell://pair?v=1&host=&port=&pin=<证书SHA-256>&code=<配对码>`。
2. 手机通过证书指纹固定（pinning）建立 TLS，`POST /v1/pair {code, client}` 换取 Bearer token（只允许一台手机）。
3. 手机每 2 秒轮询 `GET /v1/state`（提醒倒计时、概况、AI 回顾等）；确认用 `POST /v1/complete {id}`，PC 在 GUI 线程 `sync()` 中落库。确认后各项进入 5 分钟冷却。

PC 重启或重新开启连接后证书和 token 都会变，手机需要重新扫码。

## 数据

- 位置：源码运行在 `data/`，便携版在 EXE 同级的 `data/`，可用 `SITWELL_DATA_DIR` 覆盖（`paths.py`）。
- `sitwell.sqlite`：设置、会话、事件、提醒反馈、健康确认、AI 回顾。不保存图像或视频。
- `sitwell.log`：本地错误日志。

## 测试

```bash
QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q   # Linux 无显示环境
```

`tools/verify_*.py` 是需要真实模型或界面的手工验证脚本；`android/tests/` 是 Android 端的纯 Java 单测，由构建脚本运行。

`tests/test_v0111.py::test_live_advice_and_inline_feedback_preserve_scroll_and_geometry` 中有两个参数组合在 Linux 上失败：缺少微软雅黑等字体，回退字体导致行高多 1 像素。Windows 上预期通过。

## 已知问题与待办

2026-12 接手审查中发现的问题，按优先级排列：

1. **沿用帧会清零连续性**（`engine.py` 中 `update` 的 held 分支调用了 `_break_observation`）：关键点在实时/沿用之间逐帧抖动时，偏离持续 20 秒也不会提醒（已用模拟复现）。README 的描述是“暂停计时”，代码实际是“重置连续性”。
2. 头肩模式下人脸单帧漏检也会被标记为沿用（`tracking.py` 中 `held["面部"]`），放大了第 1 条的影响。
3. 校准时肩、脸两组都达不到 75% 出现率，仍会返回“校准完成”，但参考为空，之后一直显示“缺少可用参考”。
4. `MainWindow.stop()` 先写库再释放摄像头；SQLite 出错时无法停止守护，也无法退出。
5. `_tick` 中某个子系统一旦抛异常，后面的坐姿处理和落盘都会被跳过；手机确认写库失败后会每 100 ms 重复抛错。
6. “直接暂停提醒”的状态跨会话保留，重新开始守护后提醒仍被压着。
7. 手机端：PC 重新开启连接后只会显示“离线重连”，不会提示需要重新扫码，前台服务也一直重试；Android 12+ 由 START_STICKY 在后台重启时，`startForeground` 可能崩溃。
8. Android 签名 keystore 每台机器临时生成（`tmp/android-signing`），换机器构建的 APK 无法覆盖安装旧版。
9. 结构问题：`ui.py`（约 1100 行）承担的职责过多，mixin 依赖初始化顺序；有一批死代码（如 `PostureEngine.snooze`、`feedback_dialog`、`advice_next`），可见性阈值在 5 处重复定义。
