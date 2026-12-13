# 坐伴源码重建说明

源码包包含 Windows 源码、Android 源码、MediaPipe 视觉模型，以及 Qwen3-0.6B、llama.cpp 和 Android 构建工具。请先把 ZIP 完整解压到可写目录，不要在 ZIP 预览窗口中直接运行脚本。

## 重建 Windows WithQwen EXE

1. 安装 64 位 Python 3.12，并确保 `py -3.12` 可用。
2. 在源码根目录打开 Windows PowerShell 或 PowerShell 7，首次运行会创建 `.venv` 并下载锁定版本的 Python 依赖。
3. 执行：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools/rebuild_windows.ps1
```

4. 生成文件位于 `output\SitWell-0.20.2-Windows-x64-WithQwen.exe`。首次启动单文件版会解压运行时资源，需预留约 1 GiB 临时空间。

## 重建 Android APK

源码包内已包含 JDK 17、Android Build Tools 36、Android Platform 36 和 ZXing Core，不需要另装 Android Studio 或配置环境变量。在源码根目录执行：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools/build_android_bundled.ps1
```

生成文件位于 `output\SitWell-0.20.2-Android.apk`。

Android 构建脚本使用本地测试证书签名。证书口令和别名仅用于测试分发，发布到应用商店前应替换为正式签名。

## 修改后重建

修改 `sitwell/`、`app.py` 或 Android 的 `android/src/` 后，分别重新执行上述重建命令即可。版本号由 `sitwell/__init__.py` 和 `android/AndroidManifest.xml` 控制，发布新版本时应同时更新。

## 不在 git 中的二进制依赖

以下目录体积过大（合计约 1 GB），已在 `.gitignore` 中排除，从 git 克隆后需要从原始源码包（ZIP）或下列官方来源手动放回原路径：

| 路径 | 内容 | 用途 | 校验 / 版本 |
| --- | --- | --- | --- |
| `review-model/qwen3-0.6b-q4.gguf` | Qwen3-0.6B Q4 量化模型 | AI 今日回顾 | SHA-256 `7f4030143c1c477224c5434f8272c662a8b042079a0a584f0a27a1684fe2e1fa` |
| `review-model/*.exe, *.dll, LICENSE-*` | llama.cpp Windows x64 CPU 版运行器及许可 | 同上 | 需含 `llama-completion.exe` |
| `tools/android-build-kit/jdk/` | Azul Zulu JDK 17.0.21 (Windows x64) | Android 构建 | |
| `tools/android-build-kit/build-tools/` | Android SDK Build Tools 36.0.0 | Android 构建 | |
| `tools/android-build-kit/platform/android.jar` | Android Platform 36 | Android 构建 | |
| `tools/android-build-kit/zxing-core-3.5.3.jar` | ZXing Core 3.5.3 | 扫码配对 | SHA-256 `8d8064c1636fdaef7189dd9055c7d59950a8940a12f2293956446ec3c109fd82` |

- 缺少 `review-model/` 时仍可构建和运行不含 Qwen 的版本（`tools/build.ps1` 不加 `-IncludeQwen`）。
- 缺少 `tools/android-build-kit/` 时，可改用 `tools/build_android.ps1` 并通过参数指定本机已安装的 JDK / SDK 路径。
- `models/*.task`（MediaPipe 模型，约 9 MB）已纳入 git；也可用 `tools/download_model.py` 按 `models/*.json` 中的地址与 SHA-256 重新下载。
