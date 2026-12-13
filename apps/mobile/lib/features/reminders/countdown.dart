import '../../api/models.dart';

/// Estimates the server clock from `/state.server_time`.
///
/// `offset = server - local`; the server stamp is assumed to be taken halfway
/// through the request, so half the round trip is added.
class ServerClock {
  ServerClock([this.offset = Duration.zero]);

  Duration offset;

  void sync(DateTime serverTime, {required DateTime sentAt, required DateTime receivedAt}) {
    final midpoint = sentAt.toUtc().add(receivedAt.difference(sentAt) ~/ 2);
    offset = serverTime.toUtc().difference(midpoint);
  }

  /// Current time on the server's clock.
  DateTime now([DateTime? local]) => (local ?? DateTime.now()).toUtc().add(offset);

  /// The local wall-clock instant at which the server clock reads [serverInstant]
  /// (what the Android alarm manager must be given).
  DateTime toLocal(DateTime serverInstant) => serverInstant.toUtc().subtract(offset);
}

enum ReminderPhase { unknown, disabled, counting, due }

class ReminderView {
  const ReminderView({
    required this.phase,
    this.remaining = Duration.zero,
    this.cooldown = Duration.zero,
  });

  final ReminderPhase phase;

  /// Time until `next_due_at` (zero when due).
  final Duration remaining;

  /// Time left in the 5-minute window during which confirmations are rejected.
  final Duration cooldown;

  bool get inCooldown => cooldown > Duration.zero;
  bool get isDue => phase == ReminderPhase.due;
}

ReminderView evaluateReminder(ReminderState? reminder, DateTime serverNow) {
  if (reminder == null) return const ReminderView(phase: ReminderPhase.unknown);
  final cooldownUntil = reminder.cooldownUntil;
  final cooldown = cooldownUntil == null || !cooldownUntil.isAfter(serverNow)
      ? Duration.zero
      : _ceilSeconds(cooldownUntil.difference(serverNow));
  final due = reminder.nextDueAt;
  if (!reminder.enabled || due == null) {
    return ReminderView(phase: ReminderPhase.disabled, cooldown: cooldown);
  }
  if (!due.isAfter(serverNow)) return ReminderView(phase: ReminderPhase.due, cooldown: cooldown);
  return ReminderView(
    phase: ReminderPhase.counting,
    remaining: _ceilSeconds(due.difference(serverNow)),
    cooldown: cooldown,
  );
}

/// Round up to whole seconds so "00:00" is only shown when actually due.
Duration _ceilSeconds(Duration d) => Duration(seconds: (d.inMicroseconds + 999999) ~/ 1000000);

/// `mm:ss`, or `h:mm:ss` from one hour.
String formatClock(Duration d) {
  final total = d.isNegative ? 0 : d.inSeconds;
  final h = total ~/ 3600, m = (total % 3600) ~/ 60, s = total % 60;
  String two(int v) => v.toString().padLeft(2, '0');
  return h > 0 ? '$h:${two(m)}:${two(s)}' : '${two(m)}:${two(s)}';
}

String countdownLabel(ReminderView view, {required bool signedIn, required bool hasState}) {
  if (!signedIn) return '未登录';
  if (!hasState) return '等待同步';
  switch (view.phase) {
    case ReminderPhase.unknown:
      return '等待同步';
    case ReminderPhase.disabled:
      return '提醒已关闭';
    case ReminderPhase.due:
      return '到时间了';
    case ReminderPhase.counting:
      return formatClock(view.remaining);
  }
}

/// When (on the local clock) the reminder notification should fire, or null
/// when nothing should be scheduled. Desktop do-not-disturb postpones it to
/// the end of the quiet period instead of dropping it.
DateTime? notificationTime(ReminderState? reminder, ServerClock clock, {DateTime? quietUntil}) {
  if (reminder == null || !reminder.enabled) return null;
  var due = reminder.nextDueAt;
  if (due == null) return null;
  if (quietUntil != null && quietUntil.isAfter(due)) due = quietUntil;
  return clock.toLocal(due);
}

String reminderTitle(ReminderKind kind) => kind == ReminderKind.water ? '喝水' : '起身活动';
