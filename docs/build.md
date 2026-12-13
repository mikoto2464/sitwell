# 构建与发布

三个可交付物：Windows 桌面程序、Android APK、云服务（Docker 镜像）。开发环境的准备见根目录 `README.md`。

## 1. Windows 桌面程序

在 Windows 10/11 x64 上执行（需要已安装 [uv](https://docs.astral.sh/uv/)，uv 会自动准备 Python 3.12）：

```powershell
# 首次：安装依赖并下载 MediaPipe 模型
powershell -NoProfile -ExecutionPolicy Bypass -File apps/desktop/scripts/install.ps1

# 便携文件夹：apps/desktop/dist/SitWell/SitWell.exe（分发时复制整个 SitWell 文件夹）
powershell -NoProfile -ExecutionPolicy Bypass -File apps/desktop/scripts/build.ps1

# 单文件 EXE，内置 Qwen：apps/desktop/output/SitWell-<版本>-Windows-x64-WithQwen.exe
powershell -NoProfile -ExecutionPolicy Bypass -File apps/desktop/scripts/rebuild_windows.ps1
```

- PyInstaller spec：`apps/desktop/packaging/SitWell.spec`，入口为 `packaging/entry.py`。模型打包到 `assets/models`，Qwen 打包到 `assets/review-model`，`先看这里.txt` 放在根目录。
- 单文件版首次启动会解压运行时资源，需要预留约 1 GiB 临时空间。用户数据保存在 EXE 同级的 `data/` 目录。
- 版本号同时写在 `apps/desktop/pyproject.toml` 和 `apps/desktop/src/sitwell_desktop/__init__.py`，发布时两处要一起改。
- Windows 上锁定 `mediapipe==1.2.2`（已验证），Linux 上使用 0.10.35，原因见 `AGENTS.md`。
- 目前打包脚本只在 Linux 上做过 spec 分析，**还没有在 Windows 上实际重新打包验证**。

### 不在 git 中的 Qwen 资源

`apps/desktop/assets/review-model/` 体积约 535 MB，已加入 `.gitignore`，需要从原始源码包或下列官方来源放回该目录：

| 文件 | 内容 | 校验 |
|---|---|---|
| `qwen3-0.6b-q4.gguf` | Qwen3-0.6B Q4 量化模型 | SHA-256 `7f4030143c1c477224c5434f8272c662a8b042079a0a584f0a27a1684fe2e1fa` |
| `llama-completion.exe`、`*.dll`、`LICENSE-*` | llama.cpp Windows x64 CPU 版运行器及许可文件 | 必须包含 `llama-completion.exe` |

在 Linux 上开发时，把 llama.cpp 的 `llama-completion` 可执行文件放进同一目录即可（运行器会按平台查找）。缺少这个目录时，AI 今日回顾不可用，其余功能正常；构建时不要加 `-IncludeQwen`。

MediaPipe 模型（`apps/desktop/assets/models/*.task`，约 9 MB）已纳入 git，也可以用 `apps/desktop/scripts/download_model.py` 按 `*.json` 中记录的地址和 SHA-256 重新下载。

## 2. Android APK（Flutter）

需要 Flutter 3.47 和 Android SDK（platform 37，`sdkmanager "platforms;android-37.0"`）。详见 `apps/mobile/README.md`。

```bash
cd apps/mobile
flutter pub get
flutter build apk --debug      # build/app/outputs/flutter-apk/app-debug.apk
flutter build apk --release    # 需要先配置 key.properties
```

正式签名：在 `apps/mobile/android/key.properties` 里配置 keystore 的路径和口令，这个文件和 `*.jks` 都已加入 `.gitignore`。**keystore 必须妥善备份**，换了 keystore 后，已安装的旧包无法覆盖升级。

> 旧的 Java 版 Android 工程，以及自带 JDK、Android SDK 的 `tools/android-build-kit/`，已在 v0.21 删除。旧代码可以在 git 提交 `59bb75a` 中查看。

## 3. 云服务

详见 `deploy/README.md`。

```bash
cp deploy/.env.example deploy/.env      # 修改 JWT 密钥、数据库口令和 PUBLIC_BASE_URL
docker compose -f deploy/compose.yaml up -d --build
```

镜像由 `apps/server/Dockerfile` 构建，构建上下文是仓库根目录，因为需要用到 `packages/protocol`。容器启动时会先执行数据库迁移。
