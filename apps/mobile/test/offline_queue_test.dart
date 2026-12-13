import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:sitwell_mobile/api/client.dart';
import 'package:sitwell_mobile/api/models.dart';
import 'package:sitwell_mobile/api/offline_queue.dart';
import 'package:sitwell_mobile/api/token_store.dart';
import 'package:sitwell_mobile/features/motion/movement_journal.dart';

import 'fixtures.dart';

ConfirmIn confirm(String id, {bool test = false, ConfirmSource source = ConfirmSource.mobile}) =>
    ConfirmIn(id: id, occurredAt: DateTime.utc(2026, 12, 13, 8, 31), source: source, test: test);

Future<ApiClient> client(Future<http.Response> Function(http.Request) handler) async {
  final api = ApiClient(
    MemoryTokenStore(const AuthSession(
        serverUrl: 'http://h', accessToken: 'a', refreshToken: 'r', deviceId: 'd', userId: 'u', email: 'e')),
    httpClient: MockClient(handler),
  );
  await api.load();
  return api;
}

http.Response ok(Object body) => http.Response(jsonEncode(body), 200);

void main() {
  test('jobs persist, keep order and survive being offline', () async {
    final store = MemoryKeyValueStore();
    final queue = OfflineQueue(store);
    await queue.enqueueConfirm(ReminderKind.water, confirm('c1'));
    await Future<void>.delayed(const Duration(milliseconds: 2));
    await queue.enqueueConfirm(ReminderKind.move, confirm('c2', test: true), notifyMotion: true);

    // A fresh queue over the same storage (app restart / other isolate) sees both.
    final reopened = OfflineQueue(store);
    expect((await reopened.jobs()).map((j) => j.id), ['c1', 'c2']);
    expect(await reopened.pendingConfirmKinds(), {ReminderKind.water}, reason: 'test confirms excluded');
    expect(await reopened.pendingConfirmKinds(includeTest: true), {ReminderKind.water, ReminderKind.move});

    final offline = await client((_) async => throw const SocketException('offline'));
    final first = await reopened.flush(offline);
    expect(first.sent, 0);
    expect(first.remaining, 2);
    expect(first.stoppedBy, isA<NetworkException>());

    final sentIds = <String>[];
    final online = await client((request) async {
      final body = jsonDecode(request.body) as Map<String, dynamic>;
      sentIds.add(body['id'] as String);
      return ok({'status': 'accepted', 'reminder': reminderJson(request.url.pathSegments[3])});
    });
    final second = await reopened.flush(online);
    expect(sentIds, ['c1', 'c2'], reason: 'oldest first, same idempotency keys as queued');
    expect(second.sent, 2);
    expect(second.confirmations.last.job.notifyMotion, isTrue);
    expect(second.confirmations.last.job.confirm!.test, isTrue);
    expect(await reopened.jobs(), isEmpty);
  });

  test('server errors keep the job, validation errors drop it, auth stops', () async {
    final queue = OfflineQueue(MemoryKeyValueStore());
    await queue.enqueueConfirm(ReminderKind.water, confirm('bad'));
    await Future<void>.delayed(const Duration(milliseconds: 2));
    await queue.enqueueConfirm(ReminderKind.water, confirm('good'));

    final failing = await client((_) async => http.Response('{"detail":"x","code":"internal"}', 503));
    expect((await queue.flush(failing)).remaining, 2);

    final api = await client((request) async {
      final body = jsonDecode(request.body) as Map<String, dynamic>;
      if (body['id'] == 'bad') return http.Response('{"detail":"x","code":"validation_error"}', 422);
      return ok({'status': 'duplicate', 'reminder': reminderJson('water')});
    });
    final result = await queue.flush(api);
    expect(result.dropped.single.id, 'bad');
    expect(result.confirmations.single.result.status, ConfirmStatus.duplicate);
    expect(await queue.jobs(), isEmpty);
  });

  test('a newer version of a break replaces the queued one', () async {
    final queue = OfflineQueue(MemoryKeyValueStore());
    final started = DateTime.utc(2026, 12, 13, 8);
    await queue.enqueueBreak(BreakIn(id: 'b1', startedAt: started, activityId: 'walk', minutes: 2));
    await queue.enqueueBreak(BreakIn(
        id: 'b1', startedAt: started, activityId: 'walk', minutes: 2, feedback: BreakFeedback.easier));
    final jobs = await queue.jobs();
    expect(jobs, hasLength(1));
    expect(jobs.single.payload['feedback'], 'easier');
  });

  test('a job updated during delivery is not deleted', () async {
    final queue = OfflineQueue(MemoryKeyValueStore());
    final started = DateTime.utc(2026, 12, 13, 8);
    await queue.enqueueBreak(BreakIn(id: 'b1', startedAt: started, activityId: 'walk', minutes: 2));
    final api = await client((request) async {
      // Feedback arrives while the first version is in flight.
      await queue.enqueueBreak(BreakIn(
          id: 'b1', startedAt: started, activityId: 'walk', minutes: 2, feedback: BreakFeedback.same));
      return ok(jsonDecode(request.body) as Object);
    });
    await queue.flush(api);
    expect((await queue.jobs()).single.payload['feedback'], 'same');
  });

  test('MovementJournal counts accepted confirmations once per id', () async {
    final journal = MovementJournal(MemoryKeyValueStore(), clock: () => DateTime(2026, 12, 13, 10));
    await journal.load();
    await journal.record('a', automatic: true);
    await journal.record('a', automatic: true);
    await journal.record('b', automatic: false);
    expect(journal.dayAgo(0), '2026-12-13');
    expect(journal.dayAgo(13), '2026-11-30');
    expect(journal.automatic('2026-12-13'), 1);
    expect(journal.manual('2026-12-13'), 1);
    expect(journal.trackingEnabled, isFalse);
    expect(journal.autoEnabled, isTrue);
  });
}
