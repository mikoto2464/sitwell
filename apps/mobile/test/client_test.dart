import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:sitwell_mobile/api/client.dart';
import 'package:sitwell_mobile/api/models.dart';
import 'package:sitwell_mobile/api/token_store.dart';
import 'package:sitwell_mobile/features/auth/link_uri.dart';

import 'fixtures.dart';

AuthSession session(String access, String refresh) => AuthSession(
      serverUrl: 'http://10.0.0.2:8000',
      accessToken: access,
      refreshToken: refresh,
      deviceId: 'd',
      userId: 'u',
      email: 'a@example.com',
    );

http.Response json(Object body, [int status = 200]) =>
    http.Response(jsonEncode(body), status, headers: {'content-type': 'application/json; charset=utf-8'});

http.Response error(int status, String code) => json({'detail': code, 'code': code}, status);

const device = DeviceInfo(name: 'Pixel 9', kind: DeviceKind.mobile, platform: 'android');

void main() {
  test('normalizeServerUrl', () {
    expect(ApiClient.normalizeServerUrl('192.168.1.5:8000'), 'http://192.168.1.5:8000');
    expect(ApiClient.normalizeServerUrl(' http://host:8000/ '), 'http://host:8000');
    expect(ApiClient.normalizeServerUrl('https://sitwell.example/api/v1/'), 'https://sitwell.example');
    expect(ApiClient.normalizeServerUrl('https://example.com/sitwell?x=1'), 'https://example.com/sitwell');
    expect(() => ApiClient.normalizeServerUrl('ftp://x'), throwsFormatException);
    expect(() => ApiClient.normalizeServerUrl(''), throwsFormatException);
  });

  test('parseLinkUri', () {
    final t = parseLinkUri('sitwell://link?server=http%3A%2F%2F192.168.1.5%3A8000&code=K7Q2MZ');
    expect(t.server, 'http://192.168.1.5:8000');
    expect(t.code, 'K7Q2MZ');
    expect(() => parseLinkUri('sitwell://pair?v=1&host=1.2.3.4'), throwsFormatException);
    expect(() => parseLinkUri('sitwell://link?server=http%3A%2F%2Fh&code=1'), throwsFormatException);
  });

  test('QR link sign-in posts the code and stores tokens', () async {
    final store = MemoryTokenStore();
    late http.Request seen;
    final api = ApiClient(store, httpClient: MockClient((request) async {
      seen = request;
      return json(tokenPairJson('access-1', 'refresh-1'));
    }));
    await api.link('http://192.168.1.5:8000', const LinkIn(code: 'K7Q2MZ', device: device));
    expect(seen.method, 'POST');
    expect(seen.url.toString(), 'http://192.168.1.5:8000/api/v1/auth/link');
    expect(jsonDecode(seen.body), {
      'code': 'K7Q2MZ',
      'device': {'name': 'Pixel 9', 'kind': 'mobile', 'platform': 'android'},
    });
    expect(seen.headers['Authorization'], isNull);
    expect(store.session!.refreshToken, 'refresh-1');
    expect(store.session!.serverUrl, 'http://192.168.1.5:8000');
  });

  test('error body maps to ApiException code', () async {
    final api = ApiClient(MemoryTokenStore(),
        httpClient: MockClient((_) async => error(401, 'invalid_credentials')));
    await expectLater(
      api.login('http://h', const LoginIn(email: 'a@b.c', password: 'x', device: device)),
      throwsA(isA<ApiException>().having((e) => e.code, 'code', 'invalid_credentials')),
    );
    expect(describeError(ApiException(409, 'email_taken', '')), contains('已注册'));
  });

  test('401 triggers one refresh with rotation, then retries with the new token', () async {
    final store = MemoryTokenStore(session('old-access', 'refresh-1'));
    final calls = <String>[];
    final api = ApiClient(store, httpClient: MockClient((request) async {
      calls.add('${request.method} ${request.url.path} ${request.headers['Authorization'] ?? ''}');
      if (request.url.path.endsWith('/auth/refresh')) {
        expect(jsonDecode(request.body), {'refresh_token': 'refresh-1'});
        return json(tokenPairJson('new-access', 'refresh-2'));
      }
      if (request.headers['Authorization'] == 'Bearer old-access') return error(401, 'token_expired');
      return json(stateJson());
    }));
    await api.load();
    final state = await api.state();
    expect(state.today.alerts, 3);
    expect(calls, [
      'GET /api/v1/state Bearer old-access',
      'POST /api/v1/auth/refresh ',
      'GET /api/v1/state Bearer new-access',
    ]);
    expect(store.session!.refreshToken, 'refresh-2', reason: 'rotated token persisted');
  });

  test('concurrent 401s share a single refresh', () async {
    final store = MemoryTokenStore(session('old', 'r1'));
    var refreshes = 0;
    final api = ApiClient(store, httpClient: MockClient((request) async {
      if (request.url.path.endsWith('/auth/refresh')) {
        refreshes++;
        await Future<void>.delayed(const Duration(milliseconds: 20));
        return json(tokenPairJson('new', 'r2'));
      }
      if (request.headers['Authorization'] == 'Bearer old') return error(401, 'token_expired');
      return json(stateJson());
    }));
    await api.load();
    await Future.wait([api.state(), api.state(), api.state()]);
    expect(refreshes, 1, reason: 'reusing a rotated refresh token would revoke the device');
  });

  test('rejected refresh clears the session and reports expiry', () async {
    final store = MemoryTokenStore(session('old', 'r1'));
    var expired = false;
    final api = ApiClient(store, httpClient: MockClient((request) async => error(401, 'token_expired')))
      ..onSessionExpired = () => expired = true;
    await api.load();
    await expectLater(api.state(), throwsA(isA<SessionExpiredException>()));
    expect(expired, isTrue);
    expect(store.session, isNull);
    expect(api.signedIn, isFalse);
  });

  test('allowRefresh=false (background isolate) never refreshes', () async {
    final store = MemoryTokenStore(session('old', 'r1'));
    final api = ApiClient(store, httpClient: MockClient((request) async {
      expect(request.url.path.endsWith('/auth/refresh'), isFalse);
      return error(401, 'token_expired');
    }));
    await api.load();
    await expectLater(
      api.confirm(ReminderKind.water,
          ConfirmIn(id: 'c', occurredAt: DateTime.utc(2026), source: ConfirmSource.mobile),
          allowRefresh: false),
      throwsA(isA<ApiException>().having((e) => e.status, 'status', 401)),
    );
    expect(store.session, isNotNull);
  });

  test('network failures become NetworkException; 404 review is null', () async {
    final store = MemoryTokenStore(session('a', 'r'));
    final offline = ApiClient(store, httpClient: MockClient((_) async => throw const SocketException('down')));
    await offline.load();
    await expectLater(offline.state(), throwsA(isA<NetworkException>()));

    final api = ApiClient(store, httpClient: MockClient((_) async => error(404, 'not_found')));
    await api.load();
    expect(await api.latestReview(), isNull);
  });

  test('endpoints use the documented paths and bodies', () async {
    final seen = <String>[];
    final api = ApiClient(MemoryTokenStore(session('a', 'r')), httpClient: MockClient((request) async {
      seen.add('${request.method} ${request.url.path}${request.url.hasQuery ? '?${request.url.query}' : ''} ${request.body}');
      final path = request.url.path;
      if (path.endsWith('/confirm')) return json({'status': 'accepted', 'reminder': reminderJson('move')});
      if (path.endsWith('/ack')) return http.Response('', 204);
      if (path.contains('/breaks/')) return json(jsonDecode(request.body) as Object);
      return json(reminderJson('move'));
    }));
    await api.load();
    await api.patchReminder(ReminderKind.move, const ReminderPatch(enabled: false));
    await api.snooze(ReminderKind.move);
    await api.confirm(ReminderKind.move,
        ConfirmIn(id: 'c1', occurredAt: DateTime.utc(2026, 12, 13, 8), source: ConfirmSource.mobile));
    await api.ackNotification('n1');
    await api.putBreak(BreakIn(id: 'b1', startedAt: DateTime.utc(2026, 12, 13, 8), activityId: 'walk', minutes: 2));
    expect(seen, [
      'PATCH /api/v1/reminders/move {"enabled":false}',
      'POST /api/v1/reminders/move/snooze {"minutes":5}',
      'POST /api/v1/reminders/move/confirm {"id":"c1","occurred_at":"2026-12-13T08:00:00.000Z","source":"mobile","test":false}',
      'POST /api/v1/notifications/n1/ack ',
      'PUT /api/v1/breaks/b1 {"id":"b1","started_at":"2026-12-13T08:00:00.000Z","activity_id":"walk","mood":"","interests":[],"minutes":2,"feedback":null,"feedback_at":null}',
    ]);
  });
}
