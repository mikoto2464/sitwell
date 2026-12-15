# AGENTS.md — 坐伴 SitWell 维护与迁移指南

给接手这个项目的人和 AI 编程助手看（Claude Code 通过 `CLAUDE.md` 引用本文件）。改动代码之前先读完本文；涉及哪个领域，再按「文档地图」去读对应的文档。

## 1. 项目是什么

一个由三端组成的健康陪伴原型（参赛作品，在 v0.20.2 时交接，v0.21 做了整体重构）：

- **桌面端** `apps/desktop`：用摄像头（或视频文件）通过 MediaPipe 识别头肩关键点，与个人校准参考比较，持续偏离就提醒。另外提供喝水和起身提醒，以及本地 Qwen3-0.6B 生成的 AI 今日回顾。离线优先，数据存在本地 SQLite，登录账号后同步到云端。
- **云服务** `apps/server`：FastAPI 和 PostgreSQL。负责账号与设备、提醒状态（以服务端为准）、坐姿统计、回顾和学习间歇。
- **手机端** `apps/mobile`：Flutter 开发，只支持 Android。功能有提醒倒计时、本地通知、确认操作、走动识别、学习间歇、电脑概况和 AI 回顾查看。

**两条硬性约束**（任何改动都不能违反）：
1. 只上传统计数据和事件文字。**绝不上传或保存图像、视频、关键点坐标**。
2. 不做医学诊断，不使用“准确率”“矫正驼背”之类的说法。图像指标只是相对于个人校准参考的变化。

## 2. 仓库地图

```
pyproject.toml / uv.lock     uv workspace 根（虚拟根，不是一个包）；放 ruff 配置
apps/desktop/                桌面端：src/sitwell_desktop、tests、scripts、packaging、assets
  assets/models/             MediaPipe .task 模型（在 git 中）
  assets/review-model/       Qwen + llama.cpp（不在 git 中，缺失时自动从 HF / GitHub 下载，见 docs/build.md）
  data/                      源码运行时的用户数据（不在 git 中）
apps/server/                 云服务：src/sitwell_server、alembic、tests、Dockerfile
apps/mobile/                 Flutter 应用：lib、test、android
packages/protocol/           sitwell_protocol：API 请求/响应模型，Python 两端共用
deploy/                      compose.yaml、.env.example、部署说明
docs/                        api、build、desktop/vision、desktop/sync、user-guide、TESTING、history；
                             比赛附件模板与北极星-*.docx 材料，report-src/ 为材料生成脚本与图表
```

各模块的职责见 `ARCHITECTURE.md`。

## 3. 环境与命令

需要的工具：[uv](https://docs.astral.sh/uv/)（会自动下载 Python 3.12）；Flutter 3.47 / Dart 3.13 和 Android SDK platform 37（只有开发手机端时才需要）；Docker（只有部署时才需要）。

```bash
uv sync                                         # 安装全部 Python 成员和开发工具到根目录 .venv
uv run ruff check apps packages                 # lint，必须通过
(cd apps/desktop && QT_QPA_PLATFORM=offscreen ../../.venv/bin/python -m pytest -q)
(cd apps/server  && ../../.venv/bin/python -m pytest -q)
(cd apps/mobile  && flutter analyze && flutter test)

# 本地联调
export SITWELL_ENV=dev SITWELL_DATABASE_URL=sqlite:///./data/sitwell-server.db
uv run sitwell-server migrate && uv run sitwell-server serve --host 0.0.0.0 --port 8000
uv run sitwell [--demo | --source <摄像头编号|camera:N|视频路径>]
(cd apps/mobile && SITWELL_SERVER=http://127.0.0.1:8000 flutter test test/live_server_test.dart)   # 手机端 API 对真实服务的端到端测试

# 没有摄像头时验证整条识别链路（真实模型 + 合成姿态视频）
uv run python apps/desktop/scripts/make_test_video.py
uv run python apps/desktop/scripts/verify_pipeline.py
```

当前基线（2026-12-15）：桌面端测试 249 项、服务端 34 项、手机端 34 项（另有 1 项端到端测试），ruff 和 `flutter analyze` 都没有问题。改动之后这些都必须保持全部通过。

## 4. 约定

- **语言**：界面文字和用户文档用中文；代码、标识符、代码注释用英文；提交信息格式为 `type(scope): 中文摘要`（例如 `feat(server): …`、`fix(desktop): …`）。
- **改 API**（顺序不能乱）：先改 `packages/protocol` → 然后服务端的 router/service 和测试 → 桌面端 `cloud/client.py` → 手机端 `lib/api/models.dart` 和 `client.dart` → 最后更新 `docs/api.md`。字段只增加不删除；需要不兼容的改动时，新开 `/api/v2`。
- **改数据库**：
  - 服务端：改完 `models.py` 后执行 `uv run alembic -c apps/server/alembic.ini revision --autogenerate -m "..."`，检查生成的脚本；`test_migrations` 会比对迁移结果和模型是否一致。
  - 桌面端：在 `storage.py` 的 `MIGRATIONS` 里追加一个新版本，并更新 `SCHEMA_VERSION`。必须能无损地迁移老用户的库。
- **桌面端分层**：`posture/`、`settings.py`、`wellbeing.py`、`cloud/` 不能 import Qt；界面控件只在 `ui/` 里；网络请求不能在 GUI 线程上执行；SQLite 只在 GUI 线程访问。
- **测试**：修 bug 时先写一个能复现问题的测试。界面测试统一用 `QT_QPA_PLATFORM=offscreen`。云同步的测试在进程内启动真实的服务端 app（FastAPI TestClient 加临时 SQLite），不用 mock 的 HTTP。
- **版本号**：桌面端的版本写在 `apps/desktop/pyproject.toml` 和 `sitwell_desktop/__init__.py` 两处；手机端写在 `pubspec.yaml` 的 `version`；服务端写在 `apps/server/pyproject.toml`。
- **换行符**：`.gitattributes` 规定 `.bat` 和 `.ps1` 检出时用 CRLF（cmd 解析中文需要），其余文件在仓库里一律存 LF。

## 5. 已知的坑

| 现象 | 原因与处理 |
|---|---|
| Linux 上一创建 MediaPipe landmarker 进程就被 SIGKILL | 在开发机上（Arch，kernel 7.3，NVIDIA GPU）mediapipe **所有 1.x** 的 Linux wheel 都有这个问题：不是内存不足，也不是进程自己发的信号，大概率和 GPU/EGL 初始化有关。`apps/desktop/pyproject.toml` 已经按平台区分：Windows 锁定 `1.2.2`（已验证），其他平台用 `0.10.35`。两个版本之间的差异（人脸点的 visibility）已在 `posture/head.py` 中兼容。 |
| `docker compose up` 提示 permission denied | 当前用户不在 `docker` 组里。执行 `sudo usermod -aG docker $USER` 后重新登录。 |
| 界面测试在没有显示器的环境里失败 | 设置 `QT_QPA_PLATFORM=offscreen`。布局类测试依赖固定高度（`reserve_text`），不要去掉。 |
| `uv sync --extra build` 报错 | 根目录是虚拟根，要写成 `uv sync --all-packages --extra build`。 |
| `pkill -f <pattern>` 把执行它的 shell 也杀掉了 | 按 PID 结束进程。 |
| Flutter 构建要求 compileSdk 37 | 这是 `flutter_local_notifications` 23 和 `permission_handler` 14 的要求。执行 `sdkmanager "platforms;android-37.0"` 安装。 |
| 手机连不上服务端 | 服务端必须监听 `0.0.0.0`；手机上填电脑的局域网 IP；如果用模拟器，地址填 `10.0.2.2`。 |
| 明文 HTTP | 只在局域网临时部署时使用（`network_security_config.xml` 允许明文）。**部署到公网之前，必须加上 HTTPS 反向代理，并关闭 App 的明文 HTTP**。 |
| 比赛材料 `docs/北极星-*.docx` | 由 `docs/report-src/build_*.py` 从 `report-src/base/` 中的初版生成（保留模板封面/目录/修订历史，重建正文）。**如果有人已在 Word 里手改（例如插入截图），再跑脚本会覆盖这些修改**。图表源码在 `figures.py`，实测数据与参考文献在 `common.py`，脚本用单独的 venv（需要 python-docx、matplotlib）。 |

## 6. 迁移到新机器的清单

1. `git clone` 后执行 `uv sync`。
2. AI 今日回顾的模型不在 git 中：首次点“生成今日回顾”会自动从 Hugging Face 下载（约 610 MB），也可以提前运行 `uv run python apps/desktop/scripts/download_review_model.py`；网络受限时设置 `https_proxy` 或 `HF_ENDPOINT=https://hf-mirror.com`。详见 `docs/build.md`。
3. 如果需要保留历史数据，拷贝 `apps/desktop/data/`（桌面端本地库），以及服务端数据库（`pg_dump`，见 `deploy/README.md`）。
4. 服务端：`cp deploy/.env.example deploy/.env`，生成新的 `SITWELL_JWT_SECRET`（`openssl rand -hex 32`）；如果要保持现有登录不失效，就沿用旧的密钥。把 `PUBLIC_BASE_URL` 改成新机器的地址，然后执行 `docker compose -f deploy/compose.yaml up -d --build`。
5. 手机端：安装 Flutter 和 Android SDK 37；发布用的 keystore 和 `key.properties` 要单独安全地迁移（不在 git 中）。
6. 跑一遍第 3 节的全部测试和联调命令。

## 7. 现状与待办（按优先级）

**验证现状（2026-12-15）**：
- 真实摄像头：已在 Arch 笔记本内置摄像头上实拍，低头、侧倾都会触发提醒，坐正时 0/8 项超阈值，每帧 20–25 ms；还没有多人试用和人工标注，给不出误报率。截图在 `docs/screenshots/`（已打码）。
- 手机端：真机（OnePlus PKG110）已验证登录、倒计时同步、确认与 5 分钟冷却、电脑在线状态；Android 模拟器（API 30）上跑通了学习间歇，以及定时通知按时弹出、在通知里点“我喝过了”后约 14 秒桌面倒计时重置。**真机上还没测**：通知内确认、计步、国产 ROM 后台限制。截图脚本见 `docs/screenshots/`（`capture_app.py`、`desktop_live.py`）。
- 还没验证：Windows 上的 PyInstaller 打包（单文件版和带 Qwen 的版本）；docker compose + PostgreSQL 的实际运行（测试只用过 SQLite）。

**功能缺口**：
1. 手机没有后台推送（没有接 FCM 或其他推送服务）：App 在后台时收不到测试通知，也无法得知“提醒已在电脑上确认”，所以已经排好的本地通知还是会弹出来。
2. 手机端的走动识别只在 App 处于前台时工作（旧的 Java 版用前台服务实现了后台识别）。
3. 公网部署所需的 HTTPS 还没做（需要反向代理、证书，并关闭 App 的明文 HTTP）。
4. 服务端的限流放在进程内存里，只适用于单个实例。
5. 没有修改账号资料的接口（例如 PATCH /me），也没有找回密码。
6. 无法单独删除某条学习间歇记录，`DELETE /history` 会清空全部记录。

7. 桌面端同步（详见 `docs/desktop/sync.md`）的几处取舍：
   - 视频文件产生的会话不上传，因为协议里只有 camera 和 demo 两种。
   - 手机端的确认只会同步到桌面的次数和倒计时，不会写进本机的确认表，所以 AI 回顾里带具体时间的记录只有本机的确认。
   - 离线时设置的“稍后提醒”如果超过 5 分钟还没送达服务端，就不再补发。
   - 注册账号时，时区靠推断得出；推断不出时用默认值 `Asia/Shanghai`，Windows 上就是这种情况。

**之前评审中提到、还没处理的**：上肩轮廓这个实验方法要么继续验证，要么删除；`DesktopStatusIn.posture_state` 的取值还没写进协议；Android 应用需要换成正式的签名 keystore。

## 8. 文档地图

| 想做的事 | 去读 |
|---|---|
| 了解整体结构 | `ARCHITECTURE.md` |
| 改坐姿识别或判定规则 | `docs/desktop/vision.md` |
| 改同步、离线和冲突处理 | `docs/desktop/sync.md`、`docs/api.md` |
| 改服务端接口 | `docs/api.md`、`packages/protocol` |
| 部署 | `deploy/README.md` |
| 打包发布、GitHub Actions | `docs/build.md`、`.github/workflows/` |
| 手机端 | `apps/mobile/README.md` |
| 产品行为（功能对用户怎么表现） | `docs/user-guide.md` |
| 实机复测 | `docs/TESTING.md` |
| 历史决策（v0.2–v0.20） | `docs/history/DEVELOPMENT.md` |
