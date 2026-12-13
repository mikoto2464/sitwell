# 坐伴 SitWell

学习/办公时的健康陪伴原型。PC 端用摄像头观察坐姿变化并提醒，同时提供喝水、起身提醒和本地 AI 今日回顾；手机端同步提醒、确认、走动识别和学习间歇。两端都通过云服务同步数据。

| 组成 | 目录 | 技术 |
|---|---|---|
| 桌面端（Windows 发布，Linux 可开发） | `apps/desktop` | Python 3.12 · PySide6 · MediaPipe · OpenCV · SQLite |
| 云服务 | `apps/server` | FastAPI · SQLAlchemy · Alembic · PostgreSQL（开发时可用 SQLite） |
| 手机端（Android） | `apps/mobile` | Flutter 3.47 |
| 共享 API 模型 | `packages/protocol` | pydantic v2 |

> 隐私：画面只在本机处理。上传到云端的只有统计数据和事件文字，从不上传图像、视频或关键点。本项目不是医疗器械，图像指标是相对于个人校准参考的变化，不代表真实的颈椎角度。

## 快速开始（开发）

需要 [uv](https://docs.astral.sh/uv/)。Flutter 和 Docker 只在开发对应部分时才需要。

```bash
uv sync                                    # 一个 .venv 装好全部 Python 成员和开发工具

# 云服务（开发模式，SQLite）
export SITWELL_ENV=dev SITWELL_DATABASE_URL=sqlite:///./data/sitwell-server.db
uv run sitwell-server migrate
uv run sitwell-server serve --host 0.0.0.0 --port 8000

# 桌面端
uv run sitwell                             # 正常启动
uv run sitwell --demo                      # 合成数据演示
uv run sitwell --source path/to/video.mp4  # 没有摄像头时用视频文件代替

# 手机端
cd apps/mobile && flutter run
```

没有摄像头时，可以先生成测试视频，再跑完整的识别链路：`uv run python apps/desktop/scripts/make_test_video.py`，然后 `uv run python apps/desktop/scripts/verify_pipeline.py`。详见 `docs/desktop/vision.md`。

## 测试与检查

```bash
(cd apps/desktop && QT_QPA_PLATFORM=offscreen ../../.venv/bin/python -m pytest -q)
(cd apps/server  && ../../.venv/bin/python -m pytest -q)
uv run ruff check apps packages
(cd apps/mobile  && flutter analyze && flutter test)
```

## 文档

| 文档 | 内容 |
|---|---|
| `AGENTS.md` | **接手/迁移必读**：项目地图、命令、约定、坑、待办 |
| `ARCHITECTURE.md` | 系统架构与数据流 |
| `docs/api.md` | 云 API v1 契约 |
| `docs/desktop/vision.md` | PC 端视频识别原理与实现 |
| `docs/desktop/sync.md` | PC 端云同步设计 |
| `docs/build.md` | Windows EXE / APK / 服务镜像构建 |
| `deploy/README.md` | 云服务本地部署（docker compose） |
| `apps/mobile/README.md` | 手机端开发说明 |
| `docs/user-guide.md` | 面向使用者的功能说明 |
| `docs/TESTING.md` | 实机复测清单 |
| `docs/history/` | 早期开发记录与测试报告（v0.20.2 之前） |
| `THIRD_PARTY_NOTICES.md` | 第三方组件与许可 |
