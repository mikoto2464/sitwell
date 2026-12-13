import 'dart:convert';

import 'package:flutter_secure_storage/flutter_secure_storage.dart';

/// Everything needed to talk to the server as this phone.
class AuthSession {
  const AuthSession({
    required this.serverUrl,
    required this.accessToken,
    required this.refreshToken,
    required this.deviceId,
    required this.userId,
    required this.email,
    this.displayName = '',
  });

  /// Normalized base URL without the `/api/v1` prefix, e.g. `http://192.168.1.5:8000`.
  final String serverUrl;
  final String accessToken;
  final String refreshToken;
  final String deviceId;
  final String userId;
  final String email;
  final String displayName;

  AuthSession withTokens(String access, String refresh) => AuthSession(
        serverUrl: serverUrl,
        accessToken: access,
        refreshToken: refresh,
        deviceId: deviceId,
        userId: userId,
        email: email,
        displayName: displayName,
      );

  Map<String, dynamic> toJson() => {
        'server_url': serverUrl,
        'access_token': accessToken,
        'refresh_token': refreshToken,
        'device_id': deviceId,
        'user_id': userId,
        'email': email,
        'display_name': displayName,
      };

  factory AuthSession.fromJson(Map<String, dynamic> j) => AuthSession(
        serverUrl: j['server_url'] as String,
        accessToken: j['access_token'] as String,
        refreshToken: j['refresh_token'] as String,
        deviceId: j['device_id'] as String,
        userId: j['user_id'] as String,
        email: j['email'] as String,
        displayName: (j['display_name'] as String?) ?? '',
      );
}

abstract class TokenStore {
  Future<AuthSession?> read();
  Future<void> write(AuthSession session);
  Future<void> clear();
}

/// Android Keystore-backed storage (EncryptedSharedPreferences successor).
class SecureTokenStore implements TokenStore {
  SecureTokenStore([FlutterSecureStorage? storage]) : _storage = storage ?? const FlutterSecureStorage();

  static const _key = 'sitwell.session';
  final FlutterSecureStorage _storage;

  @override
  Future<AuthSession?> read() async {
    final raw = await _storage.read(key: _key);
    if (raw == null || raw.isEmpty) return null;
    try {
      return AuthSession.fromJson(jsonDecode(raw) as Map<String, dynamic>);
    } catch (_) {
      return null;
    }
  }

  @override
  Future<void> write(AuthSession session) => _storage.write(key: _key, value: jsonEncode(session.toJson()));

  @override
  Future<void> clear() => _storage.delete(key: _key);
}

class MemoryTokenStore implements TokenStore {
  MemoryTokenStore([this.session]);
  AuthSession? session;

  @override
  Future<AuthSession?> read() async => session;
  @override
  Future<void> write(AuthSession value) async => session = value;
  @override
  Future<void> clear() async => session = null;
}
