# 桌面端云同步

桌面端坚持**离线优先**：所有数据先写本地 SQLite，未登录或网络不通时功能与以前完全一样。登录账号后，后台把本地数据补传到服务端（`apps/server`，接口见 `docs/api.md`），并以服务端为准同步喝水/起身提醒。

## 模块

| 文件 | 作用 |
|---|---|
| `sitwell_desktop/cloud/client.py` | `SitWellClient`：同步 httpx 客户端，请求/响应全部使用 `sitwell_protocol` 模型。服务器地址规范化（补 `http://`、去掉末尾 `/` 和 `/api/v1`）；Bearer 鉴权，遇到 401（`token_expired` / `invalid_token`）自动刷新一次再重试；刷新得到的新 refresh token 通过 `on_tokens` 回调**立即落盘**。错误映射为 `OfflineError`（连不上、超时、5xx）、`ApiError`（4xx，带服务端 `code`）、`AuthError`（401，需重新登录），`message` 是可直接显示的中文。可注入任意 `httpx.Client`（测试里注入 FastAPI `TestClient`）。 |
| `cloud/credentials.py` | `CredentialStore`：数据目录下的 `cloud.json`（服务器地址、access/refresh token、设备 id、用户 id、邮箱、昵称），原子写入，POSIX 上权限 0600。退出登录或刷新被拒时清空令牌，只保留服务器地址。 |
| `cloud/outbox.py` | 纯函数：本地行 → `SessionIn` / `EventIn` / `FeedbackIn` / `ConfirmIn`，AI 回顾 → `DailyReviewIn`；`build_batch()` 组装一批上传。 |
| `cloud/sync.py` | `SyncEngine`（不依赖 Qt）：调度、离线退避、提醒镜像、状态模型 `SyncStatus`。 |
| `ui/cloud.py` | `CloudController`：把 `HealthController` 的 `confirmed` / `snoozed` / `configured` 信号接到引擎，把引擎的状态和提醒变化转成 Qt 信号。 |
| `ui/pages/account.py` | “账号与同步”页面。 |

## 线程模型

- 主窗口每 100 ms 调一次 `_tick`，其中 `("sync", cloud.tick)` 一步与其他步骤一样做了异常隔离。
- `SyncEngine.tick(now)` 运行在 **GUI 线程**，只做廉价工作：读写本地 SQLite、组装请求体、把闭包交给**唯一一个后台工作线程**（`ThreadPoolExecutor(max_workers=1)`），从不等待网络。
- 工作线程只调用 `SitWellClient` 发 HTTP，**从不访问 SQLite 和提醒模型**（SQLite 连接只属于 GUI 线程）。唯一的例外是刷新令牌后写 `cloud.json`，`CredentialStore` 有锁，并且只在账号未变时写入（`rotate()`），避免退出登录后被旧请求“复活”。
- 任务完成后把结果放进队列，由下一次 `tick` 在 GUI 线程上应用（标记已同步、镜像提醒、更新状态）。每次登录/退出会递增 `epoch`，旧账号的迟到结果直接丢弃。
- 同一类任务（push、confirm、state 等）同时最多一个在途；单线程 FIFO 保证“先提交的确认/修改，先于随后的状态轮询”执行。
- 退出程序时 `cloud.stop()` 取消排队任务；正在进行的请求最多等到超时（连接 5 s、总 10 s）。

## 本地表结构（schema v2）

`storage.py` 的 `MIGRATIONS[2]` 在一个显式事务里升级 v1 数据库，不丢数据（`tests/test_cloud_sync.py::test_v1_database_migrates_to_v2_without_data_loss_and_uploads`）：

| 表 | 新列 | 含义 |
|---|---|---|
| `sessions` | `uuid`、`rev`、`synced_rev` | `uuid` 是上传用的客户端 id（旧行用 SQLite `randomblob` 回填 v4 UUID，唯一索引）。每次本地修改（开始、checkpoint、结束、标记中断）`rev+1`；服务端确认后 `synced_rev = max(synced_rev, 上传时的 rev)`。`rev > synced_rev` 即待上传。上传过程中又发生的修改不会被误标为已同步。 |
| `events` | `uuid`、`synced` | 事件不可变，`synced=1` 表示已上传。 |
| `alert_feedback` | `rev`、`synced_rev` | 同 sessions；修改判定会 `rev+1` 并重新上传。 |
| `health_confirmations` | `uuid`、`pending`、`result` | `pending=1` 表示还没送到 `/reminders/{kind}/confirm`；`result` 记录服务端结果（`accepted` / `duplicate` / `cooldown` / `rejected`）。 |

没有单独的 outbox 表：outbox 就是上面这些“脏”行，由 `Store.outbox()` 查询。v1 的历史行默认都是待上传状态，第一次登录后会全部补传到该账号。

## 同步内容与节奏

| 内容 | 接口 | 节奏与规则 |
|---|---|---|
| 坐姿会话 / 事件 / 反馈 | `POST /sync/posture` | 约 10 秒一次（结束守护、保存反馈时立即触发）。每批最多 200 会话、1000 事件、1000 反馈；事件只在其会话已上传或同批上传时才发，反馈同理。成功后才标记已同步。批量 upsert 幂等，重复上传不会产生重复数据，数值只增不减。 |
| 喝水/起身确认 | `POST /reminders/{kind}/confirm` | 本地确认先写库（带 UUID 和原始时间），再逐条补交；离线期间的确认恢复联网后带原始 `occurred_at` 上传。 |
| 提醒设置 / 稍后提醒 | `PATCH /reminders/{kind}`、`POST /reminders/{kind}/snooze` | 本地立即生效（乐观更新），再发给服务端。设置修改在 `settings.cloud_pending` 里持久化，直到服务端确认；稍后提醒只保留 5 分钟。 |
| 心跳 | `PUT /devices/me/status` | 约 10 秒一次：`guarding`、`calibrated`、`posture_state`、`active_session_id`、`quiet_until`（免打扰结束时间）。 |
| 状态轮询 | `GET /state` | 约 10 秒一次；用 `server_time` 估算时钟偏差（取请求前后的中点）。 |
| AI 今日回顾 | `PUT /reviews/{day}` | 生成成功后上传一次（`settings.cloud_review_uploaded` 记录已上传的“日期|生成时间”）。本地文本拆成 `encouragement` / `suggestion`，事实摘要放在 `facts.summary`。 |
| 清空历史 | `DELETE /history` | 已登录时在“观察记录 → 清空历史”后执行；持久化为待办，离线时恢复联网后先执行它，再上传之后的新数据。未登录时只清空本机。 |
| 测试通知 | `POST /notifications/test` | “账号与同步”页的两个按钮。 |

**不上传**：图像、视频、关键点、特征和任何姿态度量；只上传协议里定义的统计数字和事件文字。

**视频文件会话不上传**：`SessionSource` 只有 `camera` / `demo`，而视频文件会话是测试用途，因此 `source='video'` 的会话及其事件、反馈一律留在本机（`storage.CLOUD_SOURCES`），不计入云端统计，也不计入“待上传”。演示会话按 `demo` 上传，服务端今日汇总会统计全部来源。

会话状态映射：`ended_at` 为空且是当前运行中的会话 → `active`；`ended_at='interrupted'`（上次进程异常退出）→ `interrupted`，`ended_at` 为空；其他 → `finished`。

## 提醒：服务端为准

登录且在线时，`HealthReminders` 镜像服务端的 `ReminderState`：

- `enabled`、`interval_minutes` 直接采用；`next_due_at`、`cooldown_until` 按时钟偏差换算成本地单调时钟，作为倒计时终点和“确认冷却”终点。
- **不重复通知**：每个提醒记住触发通知时的截止时间 `fired_deadline`。已在“待确认”状态时，只有服务端把截止时间推到未来、且与已触发的截止时间相差超过 45 秒（`MIRROR_TOLERANCE_SECONDS`，属于新的周期，例如手机确认或稍后提醒）才会解除待确认；否则保持待确认、不再触发。
- **手机确认**：下一次 `/state` 轮询（≤10 秒）后，桌面倒计时从手机确认时刻重新开始，确认按钮进入服务端冷却倒计时，今日次数取服务端全设备汇总。
- **今日次数** = 服务端 `today.*_confirmations` + 本机今天尚未上传的确认（只在服务端日期与本地日期一致时采用）。
- **冷却规则一致**：本地和服务端都用 `sitwell_protocol.CONFIRM_COOLDOWN_SECONDS`（300 秒）。如果桌面在没看到手机确认之前点了确认，本地先记一次；服务端返回 `cooldown` 后，这条记录标为 `cooldown`，次数随下一次轮询回到服务端的值。
- **防止旧状态覆盖本地操作**：每种提醒有一个本地修改计数。轮询发出后本地又有确认/稍后/改设置，或该类提醒还有未送达的本地修改，这次轮询结果就不应用到该提醒，等下一次。
- 新**注册**的账号采用这台电脑当前的提醒间隔；**登录**已有账号时以服务端设置为准。
- 未登录或离线时完全使用本地计时，规则与以前相同。

## 离线、错误与重新登录

- 连不上、超时或 5xx：状态变为“离线”，按 5 s、10 s、30 s、60 s、120 s、300 s 退避；离线期间每次只发一个 `/state` 探测，成功后立即补传所有积压。
- 4xx 被拒（数据格式问题等）：记录日志并跳过这一批，避免无限重试。特例：服务端返回 `unknown_session` / `unknown_event`（服务端丢了我们以为已上传的数据）时，把全部同步标记清零重新上传一次（服务端 upsert 幂等）。
- 刷新令牌被拒（过期、被复用）或设备被移除（`device_revoked`）：清空本地令牌，状态回到“未登录”并显示原因；本地数据保留，重新登录后继续同步。
- 已上传的数据保持“已同步”标记：退出后登录**另一个**账号，不会把旧数据再传给新账号。

## 界面

“账号与同步”页：

- 未登录：服务器地址（默认 `http://127.0.0.1:8000`）、邮箱、密码、昵称，“登录”/“注册新账号”。
- 已登录：账号邮箱；同步状态（在线/离线 · 待上传 N 条 · 上次同步时间）；“手机扫码登录”生成一次性登录码，显示 `link_uri` 二维码、手动输入码和失效倒计时；设备列表（可移除其他设备）；测试喝水/起身通知；退出登录。
- 首页“账号与同步”卡片显示同一状态摘要。

## 测试

```bash
cd apps/desktop
QT_QPA_PLATFORM=offscreen ../../.venv/bin/python -m pytest -q tests/test_cloud_sync.py tests/test_account_page.py
```

测试在进程内启动**真实的服务端 app**（`sitwell_server.main.create_app()` + 临时 SQLite + `fastapi.testclient.TestClient`），通过 `SyncEngine(http_factory=...)` 注入；`tests/cloud_support.py` 里的 `FlakyClient` 可模拟断网，`Server.offset` 可拨快服务端时钟。覆盖：注册/登录/退出、扫码登录码、重复上传幂等与数值只增、离线排队与恢复、手机确认反映到桌面倒计时和次数、冷却期内的桌面确认、令牌过期自动刷新与轮换持久化、刷新被拒退出、v1→v2 迁移、心跳让手机看到桌面在线、回顾上传、清空历史、测试通知，以及 AccountPage 的界面登录流程。

手动冒烟：

```bash
SITWELL_ENV=dev SITWELL_DATABASE_URL=sqlite:////tmp/x.db uv run sitwell-server migrate
SITWELL_ENV=dev SITWELL_DATABASE_URL=sqlite:////tmp/x.db uv run sitwell-server serve --port 8766
uv run sitwell   # 在“账号与同步”填写 http://127.0.0.1:8766 注册，开启一次演示守护后到 /docs 查看 /sessions、/state
```

## 已知限制

- 时区：注册时从 `TZ` 或 `/etc/localtime` 推断 IANA 时区，推断不出时（例如 Windows）默认 `Asia/Shanghai`；本地日期与账号时区不同时，今日次数不采用服务端值。
- 手机的确认只同步到次数和倒计时，不写入本机 `health_confirmations`，所以本机 AI 回顾里的“带时间的记录”只包含本机确认。
- 已登录时清空历史会同时清空云端的确认记录，今日次数随之以服务端为准（本机清空时保留次数的规则只适用于未登录）。
- 稍后提醒在离线超过 5 分钟后不再补发；进程退出时未送达的稍后提醒会丢失（设置修改不会）。
