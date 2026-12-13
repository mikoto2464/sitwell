# SitWell 架构

## 总览

```
┌──────────────── 桌面端 apps/desktop ────────────────┐        ┌──── 手机端 apps/mobile ────┐
│ 摄像头/视频 ─► 识别子进程 ─► 坐姿引擎 ─► UI / 提醒     │        │ 倒计时 · 本地通知 · 确认    │
│                                  │                   │        │ 走动识别 · 学习间歇         │
│                 本地 SQLite（离线优先，带待上传标记）  │        │ 离线队列                    │
│                                  │                   │        └─────────────┬──────────────┘
│                    cloud/ 同步线程（HTTP）            │                      │ HTTP + JWT
└──────────────────────────┬───────────────────────────┘                      │
                           │ HTTP + JWT                                       │
                    ┌──────▼──────────────────────────────────────────────────▼──┐
                    │ 云服务 apps/server（FastAPI）── PostgreSQL                  │
                    │ 账号/设备 · 提醒状态（权威） · 坐姿会话/事件 · 回顾 · 间歇     │
                    └────────────────────────────────────────────────────────────┘
```

- **服务端是提醒状态的权威来源**。喝水、起身的间隔、倒计时起点、冷却和稍后提醒都以服务端为准，任一端确认后两端同步。
- **桌面端离线优先**：坐姿数据先写进本地 SQLite，再由同步线程补传。断网或没登录时，提醒按本地计时继续工作。
- **手机端没有后台推送**：用户的提醒通知按 `next_due_at` 在本地排程；测试通知只在 App 处于前台、轮询 `/state` 时送达。
- API 契约见 `docs/api.md`。Python 端共用 `packages/protocol` 里的模型，Dart 端在 `apps/mobile/lib/api/models.dart` 里手工维护一份对应的模型。

## 桌面端（`apps/desktop/src/sitwell_desktop`）

| 包 / 模块 | 职责 | 是否依赖 Qt |
|---|---|---|
| `app.py` | 命令行参数、日志、单实例检查，然后启动 `MainWindow` | 是 |
| `paths.py` | 资源目录、数据目录（源码运行和 PyInstaller 打包两种情况） | 否 |
| `settings.py` | 坐姿设置的加载、迁移，以及灵敏度档位 | 否 |
| `storage.py` | 本地 SQLite，用 `PRAGMA user_version` 做版本迁移 | 否 |
| `wellbeing.py` | 喝水/起身提醒的计时模型 `HealthReminders`，以及坐姿建议文案 | 否 |
| `posture/` | `engine.py` 是状态机（校准、投票判断、计时）；`features.py` 计算图像指标；`head.py` 处理仅头部模式；`landmarks.py` 定义关键点编号和可见性阈值；`personalization.py` 是个人对照 | 否 |
| `vision/` | `camera.py` 是识别子进程和管道；`sources.py` 选择摄像头或视频文件；`detector.py` 封装 MediaPipe；`tracking.py` 处理关键点短暂沿用；`observations.py` 区分测量方式；`upper_shoulders.py` 是实验性的上肩轮廓方法；`demo.py` 生成合成数据 | `camera.py` 用 Qt 信号，其余不用 |
| `review/` | `facts.py` 根据统计事实拼出受约束的生成输入；`runner.py` 用 QProcess 调用 llama.cpp | `runner.py` 是 |
| `cloud/` | `client.py` 是带类型的 HTTP 客户端，401 时自动刷新一次令牌；`credentials.py` 保存登录凭据；`outbox.py` 把本地数据行转换成协议模型；`sync.py` 是 `SyncEngine`，负责后台上传、心跳、状态轮询和提醒镜像（Qt 那一侧的适配在 `ui/cloud.py`） | 否 |
| `ui/` | `main_window.py` 包含顶栏、页面栈和 100 ms 调度器（各子系统的异常互相隔离），以及统一的关闭流程；`session.py` 管理一次守护会话；`calibration.py`、`quiet.py`、`feedback.py`、`tray.py`、`health.py` 各管一块；`pages/` 下是各个页面 | 是 |

### 坐姿识别数据流

```
识别子进程 (vision/camera.py)
  FrameSource(摄像头 / 视频, vision/sources.py)
    → LandmarkDetector: MediaPipe Pose Lite + Face Landmarker (VIDEO 模式, vision/detector.py)
    → ObservationTracker: 头/肩/脸分组, 最多沿用 1 s 并打 held 标记 (vision/tracking.py)
    → extract_observation → Features (posture/features.py, posture/head.py)
    → Pipe 发送 {image, points, features, held, timestamp}
GUI 进程
  CameraProcess 每 24 ms 轮询 → PostureSession → PostureEngine.update() → Decision
    → 坐姿页渲染 / 建议防抖 / 页内提醒面板或托盘通知 / storage 事件
```

判断规则、指标公式、阈值和各项限制都写在 `docs/desktop/vision.md`。

### 线程与进程

- **识别子进程**（spawn 方式启动）：独立运行 MediaPipe 推理，崩溃或卡死不会拖垮界面；停止时最多等 1.2 秒，超时就强制结束。
- **GUI 线程**：Qt 主循环。SQLite 只在这个线程里访问。
- **同步线程**：负责全部网络请求，结果交回 GUI 线程处理，见 `docs/desktop/sync.md`。
- **llama.cpp**：用 QProcess 启动的外部进程，超时 45 秒。

## 云服务（`apps/server/src/sitwell_server`）

`routers/` 只负责 HTTP 层，业务逻辑放在 `services/`（accounts、reminders、posture、status、summary），`models.py` 是 SQLAlchemy 2.0 模型，`alembic/` 存放数据库迁移。

- 鉴权：access token 是 JWT（HS256，30 分钟）；refresh token 是不透明随机串，只存哈希，每次刷新都轮换，旧 token 被复用时吊销整台设备。
- 时间一律存 UTC；“今天”按用户时区划分。
- 配置项通过 `SITWELL_*` 环境变量设置（见 `deploy/README.md`）。生产模式下，如果 JWT 密钥太弱，服务拒绝启动。

## 手机端（`apps/mobile/lib`）

`api/` 包含客户端、模型、令牌存储和离线队列；`features/<区域>/` 是各页面的状态和组件；`services/` 是通知和计步；全局状态 `AppState` 用 provider 加 ChangeNotifier 实现。前台时每 5 秒轮询一次 `/state`，切到后台就停止轮询，改由本地排程的通知兜底。详见 `apps/mobile/README.md`。

## 数据

| 位置 | 内容 |
|---|---|
| 桌面 `data/sitwell.sqlite3` | 设置、会话、事件、提醒反馈、健康确认、AI 回顾，以及同步标记 |
| 桌面 `data/cloud.json` | 服务器地址、令牌、设备 ID（权限 0600，原子写入） |
| 服务端 PostgreSQL | 用户、设备、令牌哈希、提醒、确认、会话、事件、反馈、回顾、休息记录、通知、桌面状态 |
| 手机 secure storage / shared_preferences | 令牌、离线队列、缓存的状态、休息偏好 |
