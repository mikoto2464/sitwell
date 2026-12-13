import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../api/models.dart';
import '../../ui/common.dart';
import '../auth/account_page.dart';
import '../desktop/desktop_page.dart';
import '../desktop/review_page.dart';
import '../motion/activity_page.dart';
import '../reminders/countdown.dart';
import '../reminders/health_page.dart';
import '../session/app_state.dart';
import '../settings/permissions_page.dart';

String connectionLabel(AppState app) {
  switch (app.status) {
    case SyncStatus.signedOut:
      return app.problem ?? '未登录';
    case SyncStatus.connecting:
      return '正在连接服务器…';
    case SyncStatus.online:
      return '已连接服务器';
    case SyncStatus.offline:
      return '服务器暂时无法连接，正在重试';
  }
}

class HomePage extends StatelessWidget {
  const HomePage({super.key});

  @override
  Widget build(BuildContext context) {
    final app = context.watch<AppState>();
    final s = app.state;
    final review = s?.latestReview;
    final today = s?.today;
    final desktop = s?.desktop;
    final day = MovementJournalDay.today(app);
    return Scaffold(
      body: SafeArea(
        child: RefreshIndicator(
          onRefresh: app.refresh,
          child: ListView(
            padding: const EdgeInsets.fromLTRB(20, 16, 20, 24),
            children: [
              const Padding(
                padding: EdgeInsets.only(top: 10, bottom: 13),
                child: Text('坐伴', style: TextStyle(fontSize: 29, fontWeight: FontWeight.bold, color: Palette.ink)),
              ),
              Panel(
                color: Palette.ink,
                onTap: () => go(context, (_) => const HealthPage()),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Heading('健康提醒  ›', size: 21, color: Colors.white),
                    Ticking(builder: (context) {
                      final now = app.clock.now();
                      String label(ReminderKind k) => countdownLabel(evaluateReminder(s?.reminder(k), now),
                          signedIn: app.signedIn, hasState: s != null);
                      return Row(children: [
                        Expanded(child: _HomeClock('喝水', label(ReminderKind.water), Palette.water)),
                        const SizedBox(width: 10),
                        Expanded(child: _HomeClock('起身', label(ReminderKind.move), Palette.move)),
                      ]);
                    }),
                    const SizedBox(height: 8),
                    Text(
                      today == null
                          ? (app.signedIn ? '等待同步今日数据' : '登录后同步计时')
                          : '今日确认  喝水 ${today.waterConfirmations} 次  ·  起身 ${today.moveConfirmations} 次',
                      style: const TextStyle(fontSize: 13, color: Palette.onInk),
                    ),
                  ],
                ),
              ),
              Panel(
                onTap: () => go(context, (_) => const ReviewPage()),
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  const Heading('AI 今日回顾  ›'),
                  Muted(
                    review != null
                        ? (review.day == today?.day
                            ? '今日 ${formatLocalTime(review.generatedAt)} 已生成'
                            : '最近一次 · ${review.day}')
                        : !app.signedIn
                            ? '登录后同步电脑回顾'
                            : app.online
                                ? '今日尚未生成'
                                : '等待同步',
                    size: 13,
                  ),
                ]),
              ),
              _CardRow(children: [
                _MenuCard('账号与连接', app.signedIn ? connectionLabel(app) : '扫码或登录账号',
                    () => go(context, (_) => const AccountPage())),
                _MenuCard(
                  '电脑概况',
                  !app.signedIn
                      ? '登录后查看电脑数据'
                      : today == null
                          ? '等待同步'
                          : '${desktop == null ? '电脑未连接' : desktop.online ? '电脑在线' : '电脑离线'}\n'
                              '观察 ${today.sessions} 次  ·  坐姿提醒 ${today.alerts} 次',
                  () => go(context, (_) => const DesktopPage()),
                ),
              ]),
              _CardRow(children: [
                _MenuCard('活动记录', '自动确认 ${day.$1} 次  ·  手动确认 ${day.$2} 次',
                    () => go(context, (_) => const ActivityPage())),
                _MenuCard(
                  '权限设置',
                  '通知 ${app.notificationsAllowed ? '已开启' : '待授权'}  ·  走动识别 '
                      '${app.movement.trackingEnabled && app.motionPermission ? '已开启' : '已关闭'}',
                  () => go(context, (_) => const PermissionsPage()),
                ),
              ]),
            ],
          ),
        ),
      ),
    );
  }
}

/// (automatic, manual) move confirmations recorded on this phone today.
abstract final class MovementJournalDay {
  static (int, int) today(AppState app) {
    final day = app.movement.dayAgo(0);
    return (app.movement.automatic(day), app.movement.manual(day));
  }
}

class _HomeClock extends StatelessWidget {
  const _HomeClock(this.title, this.value, this.tint);
  final String title;
  final String value;
  final Color tint;

  @override
  Widget build(BuildContext context) => Container(
        padding: const EdgeInsets.fromLTRB(10, 6, 10, 7),
        decoration: BoxDecoration(color: tint, borderRadius: BorderRadius.circular(17)),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text(title, style: const TextStyle(fontSize: 13, fontWeight: FontWeight.bold, color: Palette.muted)),
          FittedBox(
            fit: BoxFit.scaleDown,
            alignment: Alignment.centerLeft,
            child: Text(value, style: const TextStyle(fontSize: 20, fontWeight: FontWeight.bold, color: Palette.ink)),
          ),
        ]),
      );
}

class _CardRow extends StatelessWidget {
  const _CardRow({required this.children});
  final List<Widget> children;

  @override
  Widget build(BuildContext context) => IntrinsicHeight(
        child: Row(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          for (var i = 0; i < children.length; i++) ...[
            if (i > 0) const SizedBox(width: 10),
            Expanded(child: children[i]),
          ],
        ]),
      );
}

class _MenuCard extends StatelessWidget {
  const _MenuCard(this.title, this.subtitle, this.onTap);
  final String title;
  final String subtitle;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) => Panel(
        onTap: onTap,
        child: ConstrainedBox(
          constraints: const BoxConstraints(minHeight: 82),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Heading('$title  ›'),
            Muted(subtitle, size: 13),
          ]),
        ),
      );
}
