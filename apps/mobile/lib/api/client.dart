import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:http/http.dart' as http;

import 'models.dart';
import 'token_store.dart';

/// Server answered with a 4xx/5xx; [code] is the stable error code from `ErrorOut`.
class ApiException implements Exception {
  ApiException(this.status, this.code, this.detail);
  final int status;
  final String code;
  final String detail;

  bool get isUnauthorized => status == 401;
  bool get isClientError => status >= 400 && status < 500;

  @override
  String toString() => 'ApiException($status, $code, $detail)';
}

/// The refresh token was rejected; the user must sign in again.
class SessionExpiredException extends ApiException {
  SessionExpiredException(String detail) : super(401, 'session_expired', detail);
}

/// No usable response (offline, DNS, timeout, server down, malformed body).
class NetworkException implements Exception {
  NetworkException(this.cause);
  final Object cause;
  @override
  String toString() => 'NetworkException($cause)';
}

class NotSignedInException implements Exception {}

/// Thin typed client for `docs/api.md`.
///
/// * Adds the bearer token; on 401 refreshes once (single-flight, rotation
///   aware) and retries.
/// * [allowRefresh] = false is used from the notification background isolate,
///   which must never rotate the refresh token concurrently with the UI
///   isolate (reusing a rotated token revokes the whole device).
class ApiClient {
  ApiClient(this.store, {http.Client? httpClient, this.timeout = const Duration(seconds: 10)})
      : _http = httpClient ?? http.Client();

  final TokenStore store;
  final http.Client _http;
  final Duration timeout;
  AuthSession? _session;
  Future<void>? _refreshing;

  /// Called after the server rejected our refresh token (tokens already cleared).
  void Function()? onSessionExpired;

  AuthSession? get session => _session;
  bool get signedIn => _session != null;

  Future<AuthSession?> load() async => _session = await store.read();

  /// Accepts `192.168.1.5:8000`, `http://host:8000/`, `http://host:8000/api/v1`.
  static String normalizeServerUrl(String input) {
    var value = input.trim();
    if (value.isEmpty) throw const FormatException('请输入服务器地址');
    if (!value.contains('://')) value = 'http://$value';
    final uri = Uri.tryParse(value);
    if (uri == null || (uri.scheme != 'http' && uri.scheme != 'https') || uri.host.isEmpty) {
      throw const FormatException('服务器地址无效');
    }
    var path = uri.path;
    while (path.endsWith('/')) {
      path = path.substring(0, path.length - 1);
    }
    if (path.endsWith(apiPrefix)) path = path.substring(0, path.length - apiPrefix.length);
    return '${uri.scheme}://${uri.authority}$path';
  }

  // -------------------------------------------------------------- auth

  Future<AuthSession> register(String server, RegisterIn body) =>
      _authenticate(server, '/auth/register', body.toJson());

  Future<AuthSession> login(String server, LoginIn body) => _authenticate(server, '/auth/login', body.toJson());

  Future<AuthSession> link(String server, LinkIn body) => _authenticate(server, '/auth/link', body.toJson());

  Future<AuthSession> _authenticate(String server, String path, Json body) async {
    final base = normalizeServerUrl(server);
    final json = await _raw('POST', base, path, body: body);
    final pair = TokenPair.fromJson(json as Json);
    final session = AuthSession(
      serverUrl: base,
      accessToken: pair.accessToken,
      refreshToken: pair.refreshToken,
      deviceId: pair.deviceId,
      userId: pair.user.id,
      email: pair.user.email,
      displayName: pair.user.displayName,
    );
    await store.write(session);
    _session = session;
    return session;
  }

  /// Revokes this device on the server (best effort) and forgets the tokens.
  Future<void> logout() async {
    final current = _session;
    _session = null;
    await store.clear();
    if (current == null) return;
    try {
      await _raw('POST', current.serverUrl, '/auth/logout',
          body: RefreshIn(refreshToken: current.refreshToken).toJson());
    } catch (_) {
      // Offline or already revoked: the local sign-out still stands.
    }
  }

  Future<void> _refresh() {
    return _refreshing ??= () async {
      try {
        final current = _session;
        if (current == null) throw NotSignedInException();
        try {
          final json = await _raw('POST', current.serverUrl, '/auth/refresh',
              body: RefreshIn(refreshToken: current.refreshToken).toJson());
          final pair = TokenPair.fromJson(json as Json);
          final next = current.withTokens(pair.accessToken, pair.refreshToken);
          // Persist before anyone can use the new refresh token.
          await store.write(next);
          _session = next;
        } on ApiException catch (e) {
          if (e.isClientError) {
            _session = null;
            await store.clear();
            onSessionExpired?.call();
            throw SessionExpiredException(e.detail);
          }
          rethrow;
        }
      } finally {
        _refreshing = null;
      }
    }();
  }

  // -------------------------------------------------------------- endpoints

  Future<StateOut> state() async => StateOut.fromJson(await _send('GET', '/state') as Json);

  Future<MeOut> me() async => MeOut.fromJson(await _send('GET', '/me') as Json);

  Future<List<ReminderState>> reminders() async =>
      [for (final r in await _send('GET', '/reminders') as List) ReminderState.fromJson(r as Json)];

  Future<ReminderState> patchReminder(ReminderKind kind, ReminderPatch patch) async =>
      ReminderState.fromJson(await _send('PATCH', '/reminders/${kind.wire}', body: patch.toJson()) as Json);

  Future<ConfirmOut> confirm(ReminderKind kind, ConfirmIn body, {bool allowRefresh = true}) async =>
      ConfirmOut.fromJson(await _send('POST', '/reminders/${kind.wire}/confirm',
          body: body.toJson(), allowRefresh: allowRefresh) as Json);

  Future<ReminderState> snooze(ReminderKind kind, {int minutes = 5}) async => ReminderState.fromJson(
      await _send('POST', '/reminders/${kind.wire}/snooze', body: SnoozeIn(minutes: minutes).toJson()) as Json);

  Future<void> ackNotification(String id) async => _send('POST', '/notifications/$id/ack');

  Future<BreakOut> putBreak(BreakIn body, {bool allowRefresh = true}) async =>
      BreakOut.fromJson(await _send('PUT', '/breaks/${body.id}', body: body.toJson(), allowRefresh: allowRefresh)
          as Json);

  Future<List<BreakOut>> breaks({int limit = 50}) async =>
      [for (final b in await _send('GET', '/breaks?limit=$limit') as List) BreakOut.fromJson(b as Json)];

  Future<DailyReviewOut?> latestReview() async {
    try {
      return DailyReviewOut.fromJson(await _send('GET', '/reviews/latest') as Json);
    } on ApiException catch (e) {
      if (e.status == 404) return null;
      rethrow;
    }
  }

  // -------------------------------------------------------------- transport

  Future<Object?> _send(String method, String path, {Object? body, bool allowRefresh = true}) async {
    final current = _session;
    if (current == null) throw NotSignedInException();
    try {
      return await _raw(method, current.serverUrl, path, body: body, token: current.accessToken);
    } on ApiException catch (e) {
      if (!e.isUnauthorized || !allowRefresh) rethrow;
      // Another call may already have rotated the tokens while this one was in flight.
      if (identical(_session, current)) await _refresh();
      final retry = _session;
      if (retry == null) throw NotSignedInException();
      return _raw(method, retry.serverUrl, path, body: body, token: retry.accessToken);
    }
  }

  Future<Object?> _raw(String method, String base, String path, {Object? body, String? token}) async {
    final request = http.Request(method, Uri.parse('$base$apiPrefix$path'));
    request.headers['Accept'] = 'application/json';
    if (token != null) request.headers['Authorization'] = 'Bearer $token';
    if (body != null) {
      request.headers['Content-Type'] = 'application/json; charset=utf-8';
      request.body = jsonEncode(body);
    }
    http.Response response;
    try {
      response = await http.Response.fromStream(await _http.send(request).timeout(timeout)).timeout(timeout);
    } on SocketException catch (e) {
      throw NetworkException(e);
    } on TimeoutException catch (e) {
      throw NetworkException(e);
    } on http.ClientException catch (e) {
      throw NetworkException(e);
    } on HandshakeException catch (e) {
      throw NetworkException(e);
    }
    final text = utf8.decode(response.bodyBytes, allowMalformed: true);
    if (response.statusCode >= 200 && response.statusCode < 300) {
      if (text.isEmpty) return null;
      try {
        return jsonDecode(text);
      } on FormatException catch (e) {
        throw NetworkException(e);
      }
    }
    var code = 'http_${response.statusCode}';
    var detail = text;
    try {
      final error = ErrorOut.fromJson(jsonDecode(text) as Json);
      if (error.code.isNotEmpty) code = error.code;
      detail = error.detail;
    } catch (_) {}
    throw ApiException(response.statusCode, code, detail);
  }

  void close() => _http.close();
}

/// Short Chinese message for UI from any error thrown by [ApiClient].
String describeError(Object error) {
  if (error is SessionExpiredException) return '登录已失效，请重新登录。';
  if (error is NetworkException) return '无法连接服务器，请检查网络和服务器地址。';
  if (error is NotSignedInException) return '尚未登录。';
  if (error is FormatException) return error.message;
  if (error is ApiException) {
    switch (error.code) {
      case 'invalid_credentials':
        return '邮箱或密码不正确。';
      case 'email_taken':
        return '该邮箱已注册，请直接登录。';
      case 'invalid_link_code':
        return '二维码已失效或已被使用，请在电脑上重新生成。';
      case 'validation_error':
        return '填写的内容不符合要求${error.detail.isEmpty ? '' : '：${error.detail}'}';
      case 'rate_limited':
        return '操作太频繁，请稍后再试。';
    }
    if (error.status >= 500) return '服务器出错了（${error.status}），请稍后再试。';
    return error.detail.isEmpty ? '请求失败（${error.status}）' : error.detail;
  }
  return '出现错误：$error';
}
