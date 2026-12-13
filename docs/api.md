# SitWell 云 API v1

服务端：`apps/server`（FastAPI）。数据模型的唯一来源是 `packages/protocol/src/sitwell_protocol/__init__.py`，本文只说明端点和语义。运行中的服务也提供 OpenAPI 文档：`/docs`、`/openapi.json`。

- 前缀：`/api/v1`
- 鉴权：`Authorization: Bearer <access_token>`。`/auth/register`、`/auth/login`、`/auth/refresh`、`/auth/link` 和 `/health` 不需要鉴权。
- 时间：一律使用 RFC 3339 UTC 格式（`2026-12-13T08:00:00Z`），并且必须带时区。
- 日期：“今天”“某一天”都按用户的 `timezone` 划分，默认 `Asia/Shanghai`。
- 错误：返回 4xx/5xx 状态码，响应体是 `{"detail": "...", "code": "..."}`。`code` 是稳定的英文标识，例如 `invalid_credentials`、`email_taken`、`token_expired`、`not_found`、`invalid_link_code`、`validation_error`。
- 幂等：客户端创建的记录（会话、事件、确认、休息）都用客户端生成的 UUID。重复提交是安全的，可以放心重试。
- 隐私：只上传统计数据和事件文字，**绝不上传图像、视频或关键点坐标**。

## 账号与设备

每次登录都对应一台设备（device），并绑定一组刷新令牌（refresh token）。

| 方法 | 路径 | 请求体 → 响应 | 说明 |
|---|---|---|---|
| GET | `/health` | → `{"status":"ok","version":...}` | 存活检查 |
| POST | `/auth/register` | `RegisterIn` → `TokenPair` (201) | 邮箱已被注册时返回 409 `email_taken` |
| POST | `/auth/login` | `LoginIn` → `TokenPair` | 失败时返回 401 `invalid_credentials` |
| POST | `/auth/refresh` | `RefreshIn` → `TokenPair` | 轮换机制：旧的 refresh token 立即失效。如果复用已经失效的 token，会吊销这台设备的全部会话 |
| POST | `/auth/logout` | `RefreshIn` → 204 | 吊销这台设备。不需要 Bearer，凭 refresh token 本身即可，重复调用也安全 |
| POST | `/auth/link-codes` | → `LinkCodeOut` (201) | 已登录的桌面端生成一次性码，10 分钟有效 |
| POST | `/auth/link` | `LinkIn` → `TokenPair` | 手机扫码后用这个码登录同一账号。码只能用一次 |
| GET | `/me` | → `MeOut` | 用户信息和设备列表 |
| DELETE | `/devices/{id}` | → 204 | 移除设备并吊销它的会话 |

令牌：access token 是 JWT（HS256），有效期 30 分钟，载荷为 `sub=user_id`、`did=device_id`。refresh token 是随机串，有效期 60 天，服务端只保存它的哈希值。

**扫码登录**：桌面端调用 `/auth/link-codes`，把 `link_uri`（`sitwell://link?server=<url 编码后的服务器地址>&code=<码>`）显示成二维码。手机扫码后拿到服务器地址和码，再调用 `/auth/link`。手机也可以手动输入服务器地址和账号密码登录。

## 健康提醒（喝水 water / 起身 move）

服务端是提醒状态的权威来源，客户端根据 `next_due_at` 自行倒计时。

| 方法 | 路径 | 请求体 → 响应 | 说明 |
|---|---|---|---|
| GET | `/reminders` | → `list[ReminderState]` | 第一次访问时自动创建默认值：喝水每 30 分钟、起身每 45 分钟，都默认开启 |
| PATCH | `/reminders/{kind}` | `ReminderPatch` → `ReminderState` | 修改间隔或重新开启时，`anchor_at` 设为当前时间，同时清除 `snoozed_until` |
| POST | `/reminders/{kind}/confirm` | `ConfirmIn` → `ConfirmOut` | 见下面的规则 |
| POST | `/reminders/{kind}/snooze` | `SnoozeIn` → `ReminderState` | 设置 `snoozed_until = now + minutes` |
| GET | `/confirmations?day=YYYY-MM-DD` | → `list[ConfirmationOut]` | 当天所有设备的确认记录，AI 回顾会用到 |

计算规则：
- `next_due_at = max(anchor_at + interval, snoozed_until)`。提醒关闭时为 `null`。
- 确认 `confirm` 的处理：
  - `id` 已经处理过：返回 `duplicate` 和当前状态。
  - `test=true`：返回 `accepted`，但不记录，也不改变状态。
  - 与同类任意一次已接受的确认相距不到 300 秒（无论在前还是在后）：返回 `cooldown`，不记录。这样离线补交的旧确认按它自己前后的确认来判断，不会因为后来有更新的确认而被误判为冷却。
  - 其他情况：返回 `accepted`。记录这次确认，其中 `was_due = occurred_at >= next_due_at`，同时设 `anchor_at = max(anchor_at, occurred_at)`，`cooldown_until = occurred_at + 300s`，清除 `snoozed_until`。
- 设备离线期间的确认会带着原始的 `occurred_at` 补交，服务端按上面同样的规则处理。

## 桌面状态与通知

| 方法 | 路径 | 请求体 → 响应 | 说明 |
|---|---|---|---|
| PUT | `/devices/me/status` | `DesktopStatusIn` → 204 | 桌面端每 10 秒左右发送一次心跳。只有 desktop 类型的设备可以调用 |
| POST | `/notifications/test` | `TestNotificationIn` → `NotificationOut` (201) | 桌面端触发“测试通知”，发给该用户的所有手机 |
| POST | `/notifications/{id}/ack` | → 204 | 手机确认已经展示 |

## 坐姿数据同步（桌面端 → 服务端）

| 方法 | 路径 | 请求体 → 响应 | 说明 |
|---|---|---|---|
| POST | `/sync/posture` | `PostureBatchIn` → `BatchOut` | 批量 upsert，桌面端从本地 outbox 补传 |
| GET | `/sessions?source=&limit=50&before=` | → `list[SessionOut]` | 按 `started_at` 倒序 |
| GET | `/sessions/{id}/events` | → `list[EventOut]` | |
| GET | `/summary/today` | → `TodaySummary` | |
| DELETE | `/history` | → 204 | 清空该用户的会话、事件、反馈、确认、回顾和休息记录，不影响提醒设置 |

会话 upsert 时，`valid_seconds`、`deviation_seconds`、`alerts` 都取已有值和新值中较大的那个。`status` 只能往前推进：从 active 变为 finished 或 interrupted，不会倒退。

## AI 今日回顾与学习间歇

| 方法 | 路径 | 请求体 → 响应 |
|---|---|---|
| PUT | `/reviews/{day}` | `DailyReviewIn` → `DailyReviewOut` |
| GET | `/reviews/latest` | → `DailyReviewOut`，没有时返回 404 |
| GET | `/reviews/{day}` | → `DailyReviewOut` |
| PUT | `/breaks/{id}` | `BreakIn` → `BreakOut` |
| GET | `/breaks?limit=50` | → `list[BreakOut]` |

AI 回顾由桌面端用本地 Qwen 生成，然后上传；手机只负责读取。

## 聚合轮询

| 方法 | 路径 | 响应 |
|---|---|---|
| GET | `/state` | `StateOut`：服务器时间、提醒、最新桌面状态（`online` 表示最近 30 秒内有心跳）、今日汇总、最新回顾，以及发给当前设备的未确认通知 |

手机在前台时每 5 秒轮询一次，桌面端每 10 秒左右轮询一次。客户端应该用 `server_time` 校正本地时钟偏差。
