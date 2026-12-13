import 'package:flutter_test/flutter_test.dart';
import 'package:sitwell_mobile/api/models.dart';
import 'package:sitwell_mobile/features/reminders/countdown.dart';

import 'fixtures.dart';

void main() {
  final serverNow = DateTime.utc(2026, 12, 13, 8, 10);

  test('clock offset uses the request midpoint', () {
    final clock = ServerClock();
    // Phone is 90 s behind the server; request took 2 s.
    final sent = DateTime.utc(2026, 12, 13, 8, 8, 29);
    clock.sync(serverNow, sentAt: sent, receivedAt: sent.add(const Duration(seconds: 2)));
    expect(clock.offset, const Duration(seconds: 90));
    expect(clock.now(DateTime.utc(2026, 12, 13, 8, 8, 30)), serverNow);
    // A server instant maps back onto the phone's clock for alarms.
    expect(clock.toLocal(DateTime.utc(2026, 12, 13, 8, 30)), DateTime.utc(2026, 12, 13, 8, 28, 30));
  });

  test('countdown, due, disabled, unknown', () {
    final r = ReminderState.fromJson(reminderJson('water'));
    final view = evaluateReminder(r, serverNow);
    expect(view.phase, ReminderPhase.counting);
    expect(view.remaining, const Duration(minutes: 20));
    expect(formatClock(view.remaining), '20:00');
    expect(countdownLabel(view, signedIn: true, hasState: true), '20:00');

    final almost = evaluateReminder(r, DateTime.utc(2026, 12, 13, 8, 29, 59, 500));
    expect(almost.remaining, const Duration(seconds: 1), reason: 'round up, never show 00:00 before due');

    final due = evaluateReminder(r, DateTime.utc(2026, 12, 13, 8, 30));
    expect(due.isDue, isTrue);
    expect(countdownLabel(due, signedIn: true, hasState: true), '到时间了');

    final off = evaluateReminder(ReminderState.fromJson(reminderJson('water', enabled: false)), serverNow);
    expect(countdownLabel(off, signedIn: true, hasState: true), '提醒已关闭');
    expect(countdownLabel(evaluateReminder(null, serverNow), signedIn: true, hasState: false), '等待同步');
    expect(countdownLabel(evaluateReminder(null, serverNow), signedIn: false, hasState: false), '未登录');
  });

  test('cooldown window', () {
    final r = ReminderState.fromJson(reminderJson('move', cooldown: '2026-12-13T08:12:30Z'));
    final view = evaluateReminder(r, serverNow);
    expect(view.inCooldown, isTrue);
    expect(formatClock(view.cooldown), '02:30');
    expect(evaluateReminder(r, DateTime.utc(2026, 12, 13, 8, 12, 30)).inCooldown, isFalse);
  });

  test('formatClock with hours', () {
    expect(formatClock(const Duration(minutes: 90, seconds: 5)), '1:30:05');
    expect(formatClock(const Duration(seconds: -3)), '00:00');
  });

  test('notification time honours skew and desktop quiet hours', () {
    final clock = ServerClock(const Duration(seconds: 90));
    final r = ReminderState.fromJson(reminderJson('water'));
    expect(notificationTime(r, clock), DateTime.utc(2026, 12, 13, 8, 28, 30));
    expect(notificationTime(r, clock, quietUntil: DateTime.utc(2026, 12, 13, 9)), DateTime.utc(2026, 12, 13, 8, 58, 30),
        reason: 'postponed to the end of do-not-disturb');
    expect(notificationTime(r, clock, quietUntil: DateTime.utc(2026, 12, 13, 8)), DateTime.utc(2026, 12, 13, 8, 28, 30),
        reason: 'past quiet period has no effect');
    expect(notificationTime(ReminderState.fromJson(reminderJson('water', enabled: false)), clock), isNull);
  });
}
