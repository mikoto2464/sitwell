import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../api/client.dart';
import '../../api/models.dart';
import '../../ui/common.dart';
import '../breaks/break_page.dart';
import '../home/home_page.dart';
import '../session/app_state.dart';
import 'countdown.dart';

const intervalChoices = [5, 10, 15, 20, 30, 45, 60, 90, 120, 180];

class HealthPage extends StatefulWidget {
  const HealthPage({super.key});

  @override
  State<HealthPage> createState() => _HealthPageState();
}

class _HealthPageState extends State<HealthPage> {
  @override
  Widget build(BuildContext context) {
    final app = context.watch<AppState>();
    final notice = app.takeNotice();
    if (notice != null) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted) showMessage(context, notice);
      });
    }
    final s = app.state;
    final last = s?.reminders
        .where((r) => r.lastConfirmedAt != null)
        .fold<ReminderState?>(null, (a, b) => a == null || b.lastConfirmedAt!.isAfter(a.lastConfirmedAt!) ? b : a);
    var info = app.signedIn ? connectionLabel(app) : '请先在「账号与连接」登录。';
    final quiet = app.quietUntil;
    if (quiet != null) info += ' · 电脑免打扰至 ${formatLocalTime(quiet)}';
    if (last != null) info += '\n最近确认 · ${reminderTitle(last.kind)} ${formatLocalTime(last.lastConfirmedAt!)}';
    final test = app.activeTest;
    return PageBody(title: '健康提醒', children: [
      Muted(info, size: 15),
      _ReminderCard(kind: ReminderKind.water, tint: Palette.water, label: '我喝过了'),
      _ReminderCard(
        kind: ReminderKind.move,
        tint: Palette.move,
        label: '已活动',
        extra: OutlinedButton(
          onPressed: () => go(context, (_) => const BreakPage()),
          child: const Text('选一项休息活动'),
        ),
      ),
      if (test != null || app.pendingTestConfirms.isNotEmpty) _TestCard(test: test),
    ]);
  }
}

class _ReminderCard extends StatelessWidget {
  const _ReminderCard({required this.kind, required this.tint, required this.label, this.extra});
  final ReminderKind kind;
  final Color tint;
  final String label;
  final Widget? extra;

  Future<void> _guard(BuildContext context, Future<void> Function() action) async {
    try {
      await action();
    } catch (e) {
      if (context.mounted) showMessage(context, describeError(e));
    }
  }

  @override
  Widget build(BuildContext context) {
    final app = context.watch<AppState>();
    final reminder = app.state?.reminder(kind);
    return Panel(
      color: tint,
      child: Ticking(builder: (context) {
        final view = evaluateReminder(reminder, app.clock.now());
        final pending = app.pendingConfirms.contains(kind);
        final canConfirm = app.signedIn && reminder != null && !pending && !view.inCooldown;
        final buttonText = pending
            ? (app.online ? '正在回传…' : '已记录，联网后回传')
            : view.inCooldown
                ? '${formatClock(view.cooldown)} 后可确认'
                : label;
        return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Row(children: [
            Expanded(child: Heading(reminderTitle(kind), size: 19)),
            if (reminder != null)
              IconButton(
                tooltip: '提醒设置',
                icon: const Icon(Icons.tune, color: Palette.muted),
                onPressed: () => _settings(context, app, reminder),
              ),
          ]),
          Text(
            countdownLabel(view, signedIn: app.signedIn, hasState: app.state != null),
            style: const TextStyle(fontSize: 34, fontWeight: FontWeight.bold, color: Palette.ink),
          ),
          if (reminder != null && reminder.enabled)
            Muted('每 ${reminder.intervalMinutes} 分钟提醒一次', size: 13),
          const SizedBox(height: 4),
          FilledButton(
            onPressed: canConfirm ? () => _guard(context, () => app.confirm(kind)) : null,
            child: Text(buttonText),
          ),
          if (view.isDue && app.online) ...[
            const SizedBox(height: 8),
            OutlinedButton(
              onPressed: () => _guard(context, () => app.snooze(kind)),
              child: const Text('稍后 5 分钟'),
            ),
          ],
          if (extra != null) ...[const SizedBox(height: 8), extra!],
        ]);
      }),
    );
  }

  Future<void> _settings(BuildContext context, AppState app, ReminderState reminder) async {
    var enabled = reminder.enabled;
    var interval = reminder.intervalMinutes;
    final choices = {...intervalChoices, interval}.toList()..sort();
    final save = await showModalBottomSheet<bool>(
      context: context,
      showDragHandle: true,
      builder: (context) => StatefulBuilder(
        builder: (context, setSheet) => Padding(
          padding: const EdgeInsets.fromLTRB(20, 0, 20, 24),
          child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
            Heading('${reminderTitle(kind)}提醒设置', size: 18),
            SwitchListTile(
              contentPadding: EdgeInsets.zero,
              title: const Text('开启提醒'),
              value: enabled,
              onChanged: (v) => setSheet(() => enabled = v),
            ),
            Row(children: [
              const Expanded(child: Text('提醒间隔', style: TextStyle(fontSize: 16))),
              DropdownButton<int>(
                value: interval,
                items: [for (final m in choices) DropdownMenuItem(value: m, child: Text('$m 分钟'))],
                onChanged: enabled ? (v) => setSheet(() => interval = v ?? interval) : null,
              ),
            ]),
            const Muted('修改后会从现在重新开始计时，电脑端同步生效。', size: 13),
            const SizedBox(height: 8),
            FilledButton(onPressed: () => Navigator.pop(context, true), child: const Text('保存')),
          ]),
        ),
      ),
    );
    if (save != true || !context.mounted) return;
    if (enabled == reminder.enabled && interval == reminder.intervalMinutes) return;
    await _guard(
      context,
      () => app.updateReminder(
        kind,
        enabled: enabled == reminder.enabled ? null : enabled,
        intervalMinutes: interval == reminder.intervalMinutes ? null : interval,
      ),
    );
  }
}

class _TestCard extends StatelessWidget {
  const _TestCard({required this.test});
  final NotificationOut? test;

  @override
  Widget build(BuildContext context) {
    final app = context.watch<AppState>();
    final kind = test?.kind ?? app.pendingTestConfirms.first;
    final action = kind == ReminderKind.water ? '喝水' : '起身';
    final pending = app.pendingTestConfirms.contains(kind);
    return Panel(
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Heading('测试 · $action提醒'),
        const Muted('电脑端发送的测试通知，确认后不会计入统计。', size: 13),
        const SizedBox(height: 4),
        OutlinedButton(
          onPressed: pending ? null : () => app.confirm(kind, test: true),
          child: Text(pending ? '正在回传…' : '确认测试$action'),
        ),
      ]),
    );
  }
}
