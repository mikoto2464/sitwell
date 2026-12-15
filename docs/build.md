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

### AI 今日回顾的模型与运行器（自动下载）

`apps/desktop/assets/review-model/` 不在 git 中。缺失时有两种获取方式：

- **自动**：在“AI 今日回顾”页点“下载回顾模型并生成”，程序在后台下载后自动生成。源码运行时下载到 `apps/desktop/assets/review-model/`，打包版下载到 EXE 同级的 `data/review-model/`（打包目录只读）。
- **手动预取**：`uv run python apps/desktop/scripts/download_review_model.py [--target DIR]`，中断后再次运行会断点续传。

| 组件 | 来源（固定版本） | 校验 |
|---|---|---|
| `Qwen3-0.6B-Q8_0.gguf`（约 610 MB） | Hugging Face 官方仓库 `Qwen/Qwen3-0.6B-GGUF`，revision `23749fef…`，Apache-2.0 | SHA-256 `9465e63a…3bb031` |
| `llama-completion` 及动态库 | GitHub `ggml-org/llama.cpp` release `b13263` 的 CPU 包（Linux `ubuntu-x64.tar.gz` / Windows `win-cpu-x64.zip`），MIT | 压缩包 SHA-256 固定在 `review/download.py` |

网络受限时，设置 `HF_ENDPOINT=https://hf-mirror.com` 使用 Hugging Face 镜像，或设置 `https_proxy=http://127.0.0.1:<端口>` 走代理。旧版随包的 `qwen3-0.6b-q4.gguf`（SHA-256 `7f403014…e1fa`，自行量化，Hugging Face 上没有同一文件）如果存在，程序会优先使用它。要更换模型或运行器版本，请同时修改 `review/download.py` 中的 URL 与 SHA-256。

构建带 Qwen 的 Windows 包（`-IncludeQwen`）之前，先运行上面的下载脚本，让 `assets/review-model/` 中有 GGUF 和 `llama-completion.exe`。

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

## 4. GitHub Actions 自动打包

- **CI**（`.github/workflows/ci.yml`）：每次推送到 main 或提 PR 时运行 ruff、桌面端测试、服务端测试、`flutter analyze` 和 `flutter test`。只改了文档的推送会跳过。
- **Build**（`.github/workflows/build.yml`）：
  - **手动运行**：在 Actions 页面打开 Build，点 Run workflow。会构建 Windows 单文件 EXE（不含 Qwen，首次使用 AI 回顾时自动下载模型）、Android APK 和服务端镜像（只构建不推送），产物在本次运行的 Artifacts 里保留 14 天。勾选 `include_qwen` 时，会额外构建内置 Qwen 的 EXE（约 0.8 GB）。
  - **推送版本标签**（`git tag v0.21.0 && git push origin v0.21.0`）：构建全部产物（含 Qwen 版），自动创建 GitHub Release 并附上 EXE 和 APK，服务端镜像推送到 `ghcr.io/<owner>/sitwell-server`。
  - Windows EXE 构建完成后会以离屏方式运行一次 `--verify-model` 自检，自检失败则本次构建失败。
- **APK 签名**：在仓库 Settings → Secrets 中配置 `ANDROID_KEYSTORE_BASE64`（`base64 -w0 release.jks`）、`ANDROID_KEYSTORE_PASSWORD`、`ANDROID_KEY_ALIAS`、`ANDROID_KEY_PASSWORD` 后，release APK 会用正式密钥签名；没有配置时退回 debug 签名，只适合测试。
- 私有仓库的 Actions 有免费分钟数和存储额度限制：Windows 运行器按 2 倍计时；Artifacts 占用存储额度，Release 附件不占。
