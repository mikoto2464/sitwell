import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:sitwell_mobile/api/models.dart';

import 'fixtures.dart';

/// Decode → encode → decode must be lossless and keep the snake_case wire names.
void roundTrip<T>(Json json, T Function(Json) fromJson, Json Function(T) toJson) {
  final first = toJson(fromJson(json));
  final second = toJson(fromJson(jsonDecode(jsonEncode(first)) as Json));
  expect(second, first);
  expect(first.keys.toSet(), json.keys.toSet(), reason: 'same wire fields as the pydantic model');
}

void main() {
  test('StateOut round trip with desktop, review and notifications', () {
    final json = stateJson(
      desktop: desktopJson(),
      review: reviewJson(),
      notifications: [
        {'id': '6f1c2d4e-0000-4000-8000-0000000000f1', 'kind': 'move', 'test': true, 'created_at': '2026-12-13T08:09:00Z'}
      ],
    );
    roundTrip(json, StateOut.fromJson, (s) => s.toJson());
    final s = StateOut.fromJson(json);
    expect(s.reminder(ReminderKind.move)!.nextDueAt, DateTime.utc(2026, 12, 13, 8, 45));
    expect(s.desktop!.quietUntil, DateTime.utc(2026, 12, 13, 9));
    expect(s.latestReview!.facts['nested'], {'a': [1, 2]});
    expect(s.notifications.single.kind, ReminderKind.move);
    expect(StateOut.fromJson(stateJson()).desktop, isNull);
  });

  test('timestamps are emitted as RFC 3339 UTC and offsets are normalised', () {
    final r = ReminderState.fromJson({...reminderJson('water'), 'anchor_at': '2026-12-13T16:00:00+08:00'});
    expect(r.anchorAt, DateTime.utc(2026, 12, 13, 8));
    expect(r.toJson()['anchor_at'], '2026-12-13T08:00:00.000Z');
    expect(() => parseTime('2026-12-13T08:00:00'), throwsFormatException, reason: 'naive timestamps rejected');
  });

  test('auth models', () {
    roundTrip(tokenPairJson('a', 'r'), TokenPair.fromJson, (t) => t.toJson());
    final link = LinkIn(code: 'ABC123', device: const DeviceInfo(name: 'Pixel', kind: DeviceKind.mobile, platform: 'android'));
    expect(link.toJson(), {
      'code': 'ABC123',
      'device': {'name': 'Pixel', 'kind': 'mobile', 'platform': 'android'},
    });
    roundTrip(link.toJson(), LinkIn.fromJson, (l) => l.toJson());
    roundTrip(
        const RegisterIn(email: 'a@b.c', password: '12345678', device: DeviceInfo(name: 'P', kind: DeviceKind.mobile))
            .toJson(),
        RegisterIn.fromJson,
        (r) => r.toJson());
    roundTrip({
      'user': userJson(),
      'devices': [
        {
          'id': 'd',
          'name': 'PC',
          'kind': 'desktop',
          'platform': 'linux',
          'created_at': '2026-12-01T00:00:00Z',
          'last_seen_at': null
        }
      ]
    }, MeOut.fromJson, (m) => m.toJson());
    roundTrip({'code': 'ABC123', 'expires_at': '2026-12-13T08:10:00Z', 'link_uri': 'sitwell://link?server=x&code=ABC123'},
        LinkCodeOut.fromJson, (l) => l.toJson());
  });

  test('confirm models and enums', () {
    final confirm = ConfirmIn(
      id: '6f1c2d4e-0000-4000-8000-0000000000c1',
      occurredAt: DateTime.utc(2026, 12, 13, 8, 31),
      source: ConfirmSource.mobileMotion,
    );
    expect(confirm.toJson()['source'], 'mobile_motion');
    expect(confirm.toJson()['test'], false);
    roundTrip(confirm.toJson(), ConfirmIn.fromJson, (c) => c.toJson());
    roundTrip({'status': 'cooldown', 'reminder': reminderJson('move')}, ConfirmOut.fromJson, (c) => c.toJson());
    roundTrip({
      'id': 'c',
      'kind': 'water',
      'source': 'desktop',
      'occurred_at': '2026-12-13T08:00:00Z',
      'was_due': true,
      'device_id': null
    }, ConfirmationOut.fromJson, (c) => c.toJson());
    expect(const ReminderPatch(intervalMinutes: 45).toJson(), {'interval_minutes': 45}, reason: 'PATCH sends only set fields');
    expect(const SnoozeIn().toJson(), {'minutes': 5});
    expect(() => ReminderKind.parse('sleep'), throwsFormatException);
  });

  test('break models', () {
    final json = {
      'id': '6f1c2d4e-0000-4000-8000-0000000000b1',
      'started_at': '2026-12-13T08:00:00Z',
      'activity_id': 'walk',
      'mood': 'restless',
      'interests': ['walk'],
      'minutes': 2,
      'feedback': 'easier',
      'feedback_at': '2026-12-13T08:03:00Z',
    };
    roundTrip(json, BreakIn.fromJson, (b) => b.toJson());
    roundTrip({...json, 'feedback': null, 'feedback_at': null}, BreakOut.fromJson, (b) => b.toJson());
  });

  test('posture sync models (mirrored for completeness)', () {
    final session = {
      'id': 's',
      'started_at': '2026-12-13T08:00:00Z',
      'ended_at': null,
      'status': 'active',
      'source': 'camera',
      'mode': 'standard',
      'valid_seconds': 12.5,
      'deviation_seconds': 0.0,
      'alerts': 0,
    };
    roundTrip({...session, 'device_id': 'd', 'updated_at': '2026-12-13T08:00:00Z'}, SessionOut.fromJson,
        (s) => s.toJson());
    final event = {
      'id': 'e',
      'session_id': 's',
      'created_at': '2026-12-13T08:00:00Z',
      'kind': 'alert',
      'detail': '头肩偏离',
      'elapsed_seconds': 3.0,
      'verdict': 'false_alarm',
    };
    roundTrip(event, EventOut.fromJson, (e) => e.toJson());
    roundTrip({
      'sessions': [session],
      'events': [
        {...event}..remove('verdict')
      ],
      'feedback': [
        {'event_id': 'e', 'verdict': 'useful', 'updated_at': '2026-12-13T08:00:00Z'}
      ],
    }, PostureBatchIn.fromJson, (b) => b.toJson());
    roundTrip({'sessions': 1, 'events': 2, 'feedback': 0}, BatchOut.fromJson, (b) => b.toJson());
    roundTrip({'detail': 'x', 'code': 'not_found'}, ErrorOut.fromJson, (e) => e.toJson());
  });
}
