# 开源组件与自主实现范围

本项目没有复制所讨论的 FIT、PoseGuard、JoyStickPC 或 intel_cup-3Dcamera 参赛项目源码。

## 外部组件

| 组件 | 用途 | 上游许可证 / 说明 |
|---|---|---|
| MediaPipe | 本机人体关键点推理 | Apache-2.0；https://github.com/google-ai-edge/mediapipe |
| MediaPipe Pose Landmarker Lite 模型 | 预训练姿态模型 | Google 发布的模型资源，参阅模型说明和适用条款；模型不是本项目训练成果 |
| MediaPipe Face Landmarker 模型 | 本地独立人脸关键点，肩部缺失时检测头部 | Google 发布的预训练模型，非本项目训练成果；参阅上游模型说明和适用条款 |
| OpenCV | 摄像头读取、图像格式处理 | Apache-2.0；https://github.com/opencv/opencv |
| PySide6 / Qt | 桌面界面 | LGPLv3 / GPLv3 / 商业许可；使用动态库，未修改 Qt；https://doc.qt.io/qtforpython-6/licenses.html |
| NumPy | 图像数据与模型依赖 | BSD-3-Clause；https://numpy.org/doc/stable/license.html |
| PyInstaller | 构建 Windows 便携程序 | GPL-2.0-or-later，附分发 bootloader 的例外；https://pyinstaller.org/en/stable/license.html |
| Qwen3-0.6B | 选择日常鼓励与建议 | Apache-2.0，使用 Ollama 发布的 Q4_K_M GGUF；https://ollama.com/library/qwen3:0.6b-q4_K_M |
| llama.cpp b12378 | Windows 本地 CPU 推理 | MIT；https://github.com/ggml-org/llama.cpp/releases/tag/b12378 |

模型来源：https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task

人脸模型来源：https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task
下载信息和固定校验值保存在 `models/face_landmarker.json`，运行期本地处理，不上传面部图像。

模型下载时保存 URL、文件大小和 SHA-256 摘要至 `models/pose_landmarker_lite.json`。依赖及打包产物中包含的上游 LICENSE/NOTICE 应随分发保留；本表不替代原始许可证。第三方库及模型的具体分发许可仍需在正式参赛或发布前结合实际分发包核对。

便携版的 `THIRD_PARTY_LICENSES/` 保留已安装依赖发布包中的原始许可证/通知，并附分发清单。Qt DLL 位于 `_internal/PySide6/`，未修改，采用动态链接；相应上游源代码入口为 https://code.qt.io/ 和 https://download.qt.io/official_releases/QtForPython/ 。

Qwen3 和 llama.cpp 的随附许可位于 `_internal/review-model/`，该目录也包含官方运行器附带的 LLVM OpenMP 许可。打包的模型 SHA-256 为 `7f4030143c1c477224c5434f8272c662a8b042079a0a584f0a27a1684fe2e1fa`。

## 本次自主设计与 AI 辅助实现

- 个人参考采集的连续可见性和稳定性检查。
- 基于图像相对特征的规则、阅读模式与时间状态机。
- 遮挡、帧间中断、恢复等待、单段提醒、冷却和暂缓逻辑。
- 桌面交互、真实与演示数据隔离、本地记录及 CSV 导出。
- 日常行为统计、建议候选筛选、模型输出约束和回顾的局域网同步。
- 相应的单元测试和原型测试流程。

以上代码由 AI 编程助手根据本次需求生成，需由参赛者审阅、测试并理解，不应声明完全由人工独立编码；详见 `DEVELOPMENT.md`。未自行训练姿态模型，未验证医疗结论。

### 手机接力

Android 应用内置 ZXing Core 3.5.3（Apache-2.0，许可证见 android/assets/third_party/ZXing-LICENSE.txt）。Windows 使用 qrcode 生成配对码，cryptography 生成局域网 TLS 证书。随 Windows 便携包分发的 Python 许可证位于 THIRD_PARTY_LICENSES。
