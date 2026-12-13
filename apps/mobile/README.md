# 坐伴 手机端（Flutter，Android）

`apps/mobile` 是坐伴（SitWell）手机端，用来替代旧的 `android/`（纯 Java、局域网 HTTPS 直连电脑、扫码配对）。新架构以服务端为中心：手机和电脑都只和云端服务（`apps/server`，FastAPI）通信，接口见 `docs/api.md`，数据模型以 `packages/protocol/src/sitwell_protocol/__init__.py` 为准，在 `lib/api/models.dart` 中手工对应。

- applicationId：`org.sitwell.companion`，应用名：坐伴
- 只支持 Android（minSdk 24，targetSdk 36，compileSdk 37）

## 运行与构建

环境要求：Flutter 3.47 / Dart 3.13，Android SDK 需要安装 platform 37（`sdkmanager "platforms;android-37.0"`）。`flutter_local_notifications` 23 和 `permission_handler_android` 14 要求用 API 37 编译。

```bash
cd apps/mobile
flutter pub get
flutter analyze
flutter test
flutter run                 # 连接真机或模拟器
flutter build apk --debug   # 输出 build/app/outputs/flutter-apk/app-debug.apk
```

## 连接本地服务器

1. 在局域网内的电脑上启动服务端，监听所有网卡，例如 `uvicorn ... --host 0.0.0.0 --port 8000`。不要只监听 `127.0.0.1`，否则手机连不上。
2. 手机和服务器连入同一个 Wi-Fi。
3. 在手机上打开「账号与连接」，任选一种方式：
   - **扫码登录**：电脑端登录后，打开「手机登录」显示二维码，内容是 `sitwell://link?server=<url 编码后的地址>&code=<码>`，手机扫码后调用 `POST /auth/link`。
   - **手动登录或注册**：填写服务器地址（例如 `http://192.168.1.5:8000`，也可以只填 `192.168.1.5:8000`；末尾带不带 `/api/v1` 都可以），再填邮箱和密码。
4. 模拟器访问宿主机时，地址用 `http://10.0.2.2:8000`。

### ⚠️ 明文 HTTP 仅用于局域网测试

服务端目前部署在局域网，使用 HTTP，所以 `android/app/src/main/res/xml/network_security_config.xml` 允许所有主机走明文流量。**正式公网部署前必须改为只允许 HTTPS**：把 `cleartextTrafficPermitted` 改为 `false`，或者删掉这个配置文件以及 Manifest 里的 `android:networkSecurityConfig`。否则密码和令牌会以明文传输。登录后，如果服务器地址是 `http://` 开头，「账号与连接」页面也会显示提示。

## 功能与代码结构

```
lib/
  main.dart / app.dart          启动、依赖装配、主题、通知点击后的页面跳转
  api/
    models.dart                 协议模型（snake_case、RFC 3339 UTC、枚举用字符串）
    client.dart                 HTTP 客户端：Bearer 鉴权；遇到 401 时单飞刷新令牌（轮换）后重试
    token_store.dart            令牌存放在 flutter_secure_storage（Android Keystore）
    offline_queue.dart          离线发件箱：确认和休息记录各占一个键，按时间顺序重放，靠 UUID 实现幂等
  features/
    session/app_state.dart      全局状态：轮询 /state、时钟偏差、通知排程、走动识别
    auth/                       扫码（mobile_scanner）、账号密码登录和注册、退出登录
    home/                       首页卡片
    reminders/                  倒计时与偏差计算（countdown.dart）、健康提醒页
    breaks/                     学习间歇：推荐排序和本地记录（从 Java 移植）、引导倒计时页
    motion/                     StepActivity 和 MovementJournal（从 Java 移植）、活动记录页
    desktop/                    电脑概况、AI 今日回顾
    settings/                   权限设置
  services/
    notifications.dart          本地通知：排程、通知上的操作按钮、后台 isolate 中的确认
    motion_service.dart         原生计步传感器通道（MainActivity.kt）
  ui/common.dart                配色、180ms 滑动加淡入的页面切换、通用组件
```

**状态管理**：使用 `provider` 加一个 `ChangeNotifier`（`AppState`）。理由是这个应用只有一条数据流：轮询 `/state`，更新状态，然后刷新界面、通知和走动识别。页面数量少，也没有复杂的依赖关系。用一个对象集中管理，最容易看清前后顺序，比如先补传离线确认再拉取状态，还有令牌刷新和退出登录之间的交互。引入 riverpod 会多一层概念，收益不大。纯逻辑部分（倒计时、排序、计步、队列、客户端）都不依赖 Flutter，可以直接做单元测试。

**时钟偏差**：每次请求 `/state` 时，按 `offset = server_time - (发出时刻 + 往返时间/2)` 计算偏差。倒计时用服务器时钟计算，排程通知时再换算回本机时钟。偏差值会持久化，后台 isolate 里的确认也用它修正 `occurred_at`。

**离线确认**：「我喝过了」「已活动」、通知上的按钮和走动识别，都会先写入发件箱，再尝试发送。网络错误、5xx 或 401 会让这次发送停下来，下次再试。其他 4xx（服务器判定永远无法成功的请求）会被丢弃，并提示用户。服务端按 `id` 去重，所以重复发送是安全的。

## 权限

| 权限 | 用途 |
|---|---|
| `POST_NOTIFICATIONS`（Android 13+） | 喝水、起身提醒。登录后会请求一次，之后可以在「权限设置」里重新授权 |
| `SCHEDULE_EXACT_ALARM` | 可选。用户在系统的「闹钟和提醒」里允许后，提醒会准时到达；不允许时用非精确闹钟，可能晚几分钟 |
| `RECEIVE_BOOT_COMPLETED` | 重启或更新后重新排程已安排的提醒 |
| `ACTIVITY_RECOGNITION`（Android 10+） | 走动识别（计步传感器）。在「权限设置」里开启走动识别时才会请求 |
| `CAMERA` | 扫码登录，由 mobile_scanner 在打开扫码页时请求 |
| `INTERNET` | 访问服务器 |

## 后台行为与限制

- **只在前台时轮询**：应用在前台时每 5 秒请求一次 `/state`，切到后台就停止，不使用常驻前台服务。
- **提醒靠本地排程**：每次状态变化（确认、稍后提醒、修改间隔、电脑免打扰）都会按 `next_due_at` 重新排程本地通知。电脑免打扰（`desktop.quiet_until`）期间到期的提醒，会推迟到免打扰结束时再通知。
- **后台时的已知限制**：
  - 手机在后台时，如果在电脑上确认了提醒或修改了设置，手机不会知道，原来排好的通知仍然会弹出。打开应用后会立即同步并重新排程。
  - 来自电脑的「测试通知」只有在应用处于前台、轮询到 `/state.notifications` 时才会显示，之后调用 ack。服务端没有推送通道（FCM 等），所以后台收不到。
  - 走动识别只在应用处于前台时监听计步传感器。旧版 Java 应用靠前台服务（connectedDevice|health）在后台持续识别，新版暂未实现，见下文。
- **通知上的「我喝过了」「已活动」**：在后台 isolate 中处理，先写入发件箱，再用已保存的 access token 尝试发送。后台**不会**刷新令牌，因为与前台同时轮换 refresh token 会导致整台设备的会话被吊销。如果 access token 已经过期（30 分钟），这条确认会留在发件箱，下次打开应用时补交，`occurred_at` 仍然是按下按钮的时刻。
- 部分国产 ROM 会限制后台闹钟或自启动。如果提醒不准时，请在系统设置里允许坐伴的自启动、关闭电池优化，并允许「闹钟和提醒」。

## 发布签名（TODO）

当前 release 构建在没有配置时会回退到 debug 签名，**不能用于分发**。正式发布时：

1. 生成密钥库（不要放进仓库）：
   `keytool -genkey -v -keystore ~/keys/sitwell-release.jks -keyalg RSA -keysize 2048 -validity 10000 -alias sitwell`
2. 新建 `apps/mobile/android/key.properties`：
   ```properties
   storeFile=/home/you/keys/sitwell-release.jks
   storePassword=...
   keyAlias=sitwell
   keyPassword=...
   ```
   `storeFile` 可以写绝对路径，也可以写相对 `android/app/` 的路径。
3. 运行 `flutter build apk --release` 或 `flutter build appbundle`。

`key.properties`、`*.jks` 和 `*.keystore` 都已经写进 `apps/mobile/.gitignore`，**绝不要提交**。新版签名和旧 Java 版不同，所以无法覆盖安装旧版，需要先卸载旧版。

## 与旧版的差异

- 原来的「双端连接」（局域网扫码配对）改为「账号与连接」（扫码登录同一账号，或账号密码登录）。
- 原来的「免打扰」由电脑本地判断，现在读取 `/state.desktop.quiet_until`。
- 本机的休息偏好（兴趣、时长、反馈历史）仍然只保存在本地。每次休息结束后，会通过 `PUT /breaks/{id}` 同步到服务器。「清除休息记录和偏好」只清除本机数据。
