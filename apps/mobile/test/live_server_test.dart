// End-to-end check of ApiClient against a REAL running server.
// Skipped unless SITWELL_SERVER is set, e.g.:
//   SITWELL_SERVER=http://127.0.0.1:8000 flutter test test/live_server_test.dart
import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:sitwell_mobile/api/client.dart';
import 'package:sitwell_mobile/api/models.dart';
import 'package:sitwell_mobile/api/token_store.dart';
import 'package:uuid/uuid.dart';

void main() {
  final server = Platform.environment['SITWELL_SERVER'];

  test('mobile client works against live server', () async {
    final api = '$server/api/v1';
    final email = 'it-${DateTime.now().microsecondsSinceEpoch}@example.com';

    // Desktop side (raw HTTP): register, heartbeat, create QR link code.
    final reg = await http.post(Uri.parse('$api/auth/register'),
        headers: {'content-type': 'application/json'},
        body: jsonEncode({
          'email': email,
          'password': 'correct-horse-1',
          'device': {'name': 'IT-PC', 'kind': 'desktop', 'platform': 'linux'},
        }));
    expect(reg.statusCode, 201, reason: reg.body);
    final desktopAuth = {
      'authorization': 'Bearer ${jsonDecode(reg.body)['access_token']}',
      'content-type': 'application/json',
    };
    final hb = await http.put(Uri.parse('$api/devices/me/status'),
        headers: desktopAuth, body: jsonEncode({'guarding': true, 'calibrated': true, 'posture_state': 'tracking'}));
    expect(hb.statusCode, 204, reason: hb.body);
    final codeRes = await http.post(Uri.parse('$api/auth/link-codes'), headers: desktopAuth);
    expect(codeRes.statusCode, 201, reason: codeRes.body);
    final linkUri = Uri.parse(jsonDecode(codeRes.body)['link_uri'] as String);
    expect(linkUri.scheme, 'sitwell');

    // Phone side: the real client.
    final client = ApiClient(MemoryTokenStore());
    final session = await client.link(
      linkUri.queryParameters['server']!,
      LinkIn(
        code: linkUri.queryParameters['code']!,
        device: const DeviceInfo(name: 'IT-Phone', kind: DeviceKind.mobile, platform: 'android'),
      ),
    );
    expect(session, isNotNull);

    var state = await client.state();
    expect(state.reminders.length, 2);
    expect(state.desktop?.online, isTrue);
    expect(state.desktop?.deviceName, 'IT-PC');

    final now = DateTime.now().toUtc();
    final first = await client.confirm(ReminderKind.water,
        ConfirmIn(id: const Uuid().v4(), occurredAt: now, source: ConfirmSource.mobile));
    expect(first.status, ConfirmStatus.accepted);
    expect(first.reminder.cooldownUntil, isNotNull);
    final again = await client.confirm(ReminderKind.water,
        ConfirmIn(id: const Uuid().v4(), occurredAt: now, source: ConfirmSource.mobile));
    expect(again.status, ConfirmStatus.cooldown);

    final patched = await client.patchReminder(ReminderKind.move, const ReminderPatch(intervalMinutes: 20));
    expect(patched.intervalMinutes, 20);
    final snoozed = await client.snooze(ReminderKind.move);
    expect(snoozed.snoozedUntil, isNotNull);

    final breakId = const Uuid().v4();
    await client.putBreak(BreakIn(
        id: breakId, startedAt: now, activityId: 'stretch', minutes: 2, feedback: BreakFeedback.easier, feedbackAt: now));
    expect((await client.breaks()).map((b) => b.id), contains(breakId));

    // Desktop sends a test notification; phone sees it in /state and acks it.
    final note = await http.post(Uri.parse('$api/notifications/test'),
        headers: desktopAuth, body: jsonEncode({'kind': 'water'}));
    expect(note.statusCode, 201, reason: note.body);
    state = await client.state();
    expect(state.notifications, hasLength(1));
    await client.ackNotification(state.notifications.single.id);
    expect((await client.state()).notifications, isEmpty);
    expect(state.today.waterConfirmations, 1);

    expect(await client.latestReview(), isNull);
    await client.logout();
  }, skip: server == null ? 'set SITWELL_SERVER to run' : false);
}
