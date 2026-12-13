import 'package:sitwell_mobile/api/models.dart';

Json reminderJson(String kind, {
  bool enabled = true,
  String nextDue = '2026-12-13T08:30:00Z',
  String? cooldown,
}) =>
    {
      'kind': kind,
      'enabled': enabled,
      'interval_minutes': 30,
      'anchor_at': '2026-12-13T08:00:00Z',
      'snoozed_until': null,
      'next_due_at': enabled ? nextDue : null,
      'cooldown_until': cooldown,
      'last_confirmed_at': null,
      'updated_at': '2026-12-13T08:00:00Z',
    };

Json userJson() => {
      'id': '6f1c2d4e-0000-4000-8000-000000000001',
      'email': 'a@example.com',
      'display_name': 'A',
      'timezone': 'Asia/Shanghai',
      'created_at': '2026-12-01T00:00:00Z',
    };

Json tokenPairJson(String access, String refresh) => {
      'access_token': access,
      'refresh_token': refresh,
      'token_type': 'bearer',
      'expires_in': 1800,
      'user': userJson(),
      'device_id': '6f1c2d4e-0000-4000-8000-0000000000d1',
    };

Json stateJson({List<Json>? notifications, Json? desktop, Json? review}) => {
      'server_time': '2026-12-13T08:10:00Z',
      'reminders': [reminderJson('water'), reminderJson('move', nextDue: '2026-12-13T08:45:00Z')],
      'desktop': desktop,
      'today': {
        'day': '2026-12-13',
        'sessions': 2,
        'valid_seconds': 3600,
        'deviation_seconds': 120,
        'alerts': 3,
        'water_confirmations': 1,
        'move_confirmations': 0,
      },
      'latest_review': review,
      'notifications': notifications ?? [],
    };

Json desktopJson() => {
      'guarding': true,
      'calibrated': true,
      'posture_state': 'tracking',
      'active_session_id': '6f1c2d4e-0000-4000-8000-0000000000a1',
      'quiet_until': '2026-12-13T09:00:00Z',
      'device_id': '6f1c2d4e-0000-4000-8000-0000000000d2',
      'device_name': 'Mikoto-PC',
      'online': true,
      'reported_at': '2026-12-13T08:09:55Z',
    };

Json reviewJson() => {
      'encouragement': '今天坐姿保持得不错。',
      'suggestion': '下午多起身走动。',
      'generated_at': '2026-12-13T08:00:00Z',
      'facts': {'alerts': 3, 'nested': {'a': [1, 2]}},
      'day': '2026-12-13',
    };
