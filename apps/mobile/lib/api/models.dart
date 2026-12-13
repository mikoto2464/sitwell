// Hand-written mirror of packages/protocol/src/sitwell_protocol/__init__.py.
//
// Keep field names (snake_case on the wire), optionality and enum values in
// sync with the pydantic models. Conventions:
// * timestamps are RFC 3339 UTC strings (`...Z`) on the wire and UTC
//   [DateTime]s in Dart;
// * calendar days (`date`) stay `YYYY-MM-DD` strings, interpreted in the
//   user's timezone by the server;
// * UUIDs are plain strings.

const String apiPrefix = '/api/v1';
const String protocolVersion = '1.0';
const int confirmCooldownSeconds = 300;
const int desktopOnlineSeconds = 30;
const int linkCodeTtlSeconds = 600;

typedef Json = Map<String, dynamic>;

// ------------------------------------------------------------------ helpers

DateTime parseTime(Object? value) {
  if (value is! String) {
    throw FormatException('expected RFC 3339 timestamp, got $value');
  }
  final parsed = DateTime.parse(value);
  final hasZone = value.endsWith('Z') ||
      value.endsWith('z') ||
      RegExp(r'[+-]\d\d:?\d\d$').hasMatch(value);
  if (!hasZone) throw FormatException('timestamp must include a timezone: $value');
  return parsed.toUtc();
}

DateTime? parseTimeOrNull(Object? value) => value == null ? null : parseTime(value);

/// RFC 3339 UTC, e.g. `2026-12-13T08:00:00.000Z`.
String formatTime(DateTime value) => value.toUtc().toIso8601String();

String? formatTimeOrNull(DateTime? value) => value == null ? null : formatTime(value);

int _int(Object? value) => (value as num).toInt();

T _enum<T extends WireEnum>(List<T> values, Object? wire) {
  for (final value in values) {
    if (value.wire == wire) return value;
  }
  throw FormatException('unknown enum value $wire');
}

T? _enumOrNull<T extends WireEnum>(List<T> values, Object? wire) =>
    wire == null ? null : _enum(values, wire);

abstract interface class WireEnum {
  String get wire;
}

// ------------------------------------------------------------------ enums

enum DeviceKind implements WireEnum {
  desktop('desktop'),
  mobile('mobile');

  const DeviceKind(this.wire);
  @override
  final String wire;
  static DeviceKind parse(Object? wire) => _enum(values, wire);
}

enum ReminderKind implements WireEnum {
  water('water'),
  move('move');

  const ReminderKind(this.wire);
  @override
  final String wire;
  static ReminderKind parse(Object? wire) => _enum(values, wire);
}

enum ConfirmSource implements WireEnum {
  desktop('desktop'),
  mobile('mobile'),

  /// Phone step/activity recognition silently reset the move timer.
  mobileMotion('mobile_motion');

  const ConfirmSource(this.wire);
  @override
  final String wire;
  static ConfirmSource parse(Object? wire) => _enum(values, wire);
}

enum ConfirmStatus implements WireEnum {
  accepted('accepted'),
  cooldown('cooldown'),
  duplicate('duplicate');

  const ConfirmStatus(this.wire);
  @override
  final String wire;
  static ConfirmStatus parse(Object? wire) => _enum(values, wire);
}

enum SessionSource implements WireEnum {
  camera('camera'),
  demo('demo');

  const SessionSource(this.wire);
  @override
  final String wire;
  static SessionSource parse(Object? wire) => _enum(values, wire);
}

enum SessionStatus implements WireEnum {
  active('active'),
  finished('finished'),
  interrupted('interrupted');

  const SessionStatus(this.wire);
  @override
  final String wire;
  static SessionStatus parse(Object? wire) => _enum(values, wire);
}

enum AlertVerdict implements WireEnum {
  useful('useful'),
  falseAlarm('false_alarm');

  const AlertVerdict(this.wire);
  @override
  final String wire;
  static AlertVerdict parse(Object? wire) => _enum(values, wire);
}

enum BreakFeedback implements WireEnum {
  easier('easier'),
  same('same'),
  tired('tired');

  const BreakFeedback(this.wire);
  @override
  final String wire;
  static BreakFeedback parse(Object? wire) => _enum(values, wire);
}

// ------------------------------------------------------------------ errors

class ErrorOut {
  const ErrorOut({required this.detail, required this.code});
  final String detail;
  final String code;

  factory ErrorOut.fromJson(Json j) =>
      ErrorOut(detail: '${j['detail'] ?? ''}', code: '${j['code'] ?? ''}');
  Json toJson() => {'detail': detail, 'code': code};
}

// ------------------------------------------------------------------ auth

class DeviceInfo {
  const DeviceInfo({required this.name, required this.kind, this.platform = ''});
  final String name;
  final DeviceKind kind;
  final String platform;

  factory DeviceInfo.fromJson(Json j) => DeviceInfo(
        name: j['name'] as String,
        kind: DeviceKind.parse(j['kind']),
        platform: (j['platform'] as String?) ?? '',
      );
  Json toJson() => {'name': name, 'kind': kind.wire, 'platform': platform};
}

class RegisterIn {
  const RegisterIn({
    required this.email,
    required this.password,
    this.displayName = '',
    this.timezone = 'Asia/Shanghai',
    required this.device,
  });
  final String email;
  final String password;
  final String displayName;
  final String timezone;
  final DeviceInfo device;

  factory RegisterIn.fromJson(Json j) => RegisterIn(
        email: j['email'] as String,
        password: j['password'] as String,
        displayName: (j['display_name'] as String?) ?? '',
        timezone: (j['timezone'] as String?) ?? 'Asia/Shanghai',
        device: DeviceInfo.fromJson(j['device'] as Json),
      );
  Json toJson() => {
        'email': email,
        'password': password,
        'display_name': displayName,
        'timezone': timezone,
        'device': device.toJson(),
      };
}

class LoginIn {
  const LoginIn({required this.email, required this.password, required this.device});
  final String email;
  final String password;
  final DeviceInfo device;

  factory LoginIn.fromJson(Json j) => LoginIn(
        email: j['email'] as String,
        password: j['password'] as String,
        device: DeviceInfo.fromJson(j['device'] as Json),
      );
  Json toJson() => {'email': email, 'password': password, 'device': device.toJson()};
}

class RefreshIn {
  const RefreshIn({required this.refreshToken});
  final String refreshToken;

  factory RefreshIn.fromJson(Json j) => RefreshIn(refreshToken: j['refresh_token'] as String);
  Json toJson() => {'refresh_token': refreshToken};
}

class LinkIn {
  const LinkIn({required this.code, required this.device});
  final String code;
  final DeviceInfo device;

  factory LinkIn.fromJson(Json j) =>
      LinkIn(code: j['code'] as String, device: DeviceInfo.fromJson(j['device'] as Json));
  Json toJson() => {'code': code, 'device': device.toJson()};
}

class UserOut {
  const UserOut({
    required this.id,
    required this.email,
    required this.displayName,
    required this.timezone,
    required this.createdAt,
  });
  final String id;
  final String email;
  final String displayName;
  final String timezone;
  final DateTime createdAt;

  factory UserOut.fromJson(Json j) => UserOut(
        id: j['id'] as String,
        email: j['email'] as String,
        displayName: (j['display_name'] as String?) ?? '',
        timezone: j['timezone'] as String,
        createdAt: parseTime(j['created_at']),
      );
  Json toJson() => {
        'id': id,
        'email': email,
        'display_name': displayName,
        'timezone': timezone,
        'created_at': formatTime(createdAt),
      };
}

class DeviceOut {
  const DeviceOut({
    required this.id,
    required this.name,
    required this.kind,
    required this.platform,
    required this.createdAt,
    required this.lastSeenAt,
  });
  final String id;
  final String name;
  final DeviceKind kind;
  final String platform;
  final DateTime createdAt;
  final DateTime? lastSeenAt;

  factory DeviceOut.fromJson(Json j) => DeviceOut(
        id: j['id'] as String,
        name: j['name'] as String,
        kind: DeviceKind.parse(j['kind']),
        platform: (j['platform'] as String?) ?? '',
        createdAt: parseTime(j['created_at']),
        lastSeenAt: parseTimeOrNull(j['last_seen_at']),
      );
  Json toJson() => {
        'id': id,
        'name': name,
        'kind': kind.wire,
        'platform': platform,
        'created_at': formatTime(createdAt),
        'last_seen_at': formatTimeOrNull(lastSeenAt),
      };
}

class TokenPair {
  const TokenPair({
    required this.accessToken,
    required this.refreshToken,
    this.tokenType = 'bearer',
    required this.expiresIn,
    required this.user,
    required this.deviceId,
  });
  final String accessToken;
  final String refreshToken;
  final String tokenType;
  final int expiresIn;
  final UserOut user;
  final String deviceId;

  factory TokenPair.fromJson(Json j) => TokenPair(
        accessToken: j['access_token'] as String,
        refreshToken: j['refresh_token'] as String,
        tokenType: (j['token_type'] as String?) ?? 'bearer',
        expiresIn: _int(j['expires_in']),
        user: UserOut.fromJson(j['user'] as Json),
        deviceId: j['device_id'] as String,
      );
  Json toJson() => {
        'access_token': accessToken,
        'refresh_token': refreshToken,
        'token_type': tokenType,
        'expires_in': expiresIn,
        'user': user.toJson(),
        'device_id': deviceId,
      };
}

class MeOut {
  const MeOut({required this.user, required this.devices});
  final UserOut user;
  final List<DeviceOut> devices;

  factory MeOut.fromJson(Json j) => MeOut(
        user: UserOut.fromJson(j['user'] as Json),
        devices: [for (final d in j['devices'] as List) DeviceOut.fromJson(d as Json)],
      );
  Json toJson() => {
        'user': user.toJson(),
        'devices': [for (final d in devices) d.toJson()],
      };
}

class LinkCodeOut {
  const LinkCodeOut({required this.code, required this.expiresAt, required this.linkUri});
  final String code;
  final DateTime expiresAt;
  final String linkUri;

  factory LinkCodeOut.fromJson(Json j) => LinkCodeOut(
        code: j['code'] as String,
        expiresAt: parseTime(j['expires_at']),
        linkUri: j['link_uri'] as String,
      );
  Json toJson() => {'code': code, 'expires_at': formatTime(expiresAt), 'link_uri': linkUri};
}

// ------------------------------------------------------------------ reminders

class ReminderState {
  const ReminderState({
    required this.kind,
    required this.enabled,
    required this.intervalMinutes,
    required this.anchorAt,
    required this.snoozedUntil,
    required this.nextDueAt,
    required this.cooldownUntil,
    required this.lastConfirmedAt,
    required this.updatedAt,
  });
  final ReminderKind kind;
  final bool enabled;
  final int intervalMinutes;
  final DateTime anchorAt;
  final DateTime? snoozedUntil;
  final DateTime? nextDueAt;
  final DateTime? cooldownUntil;
  final DateTime? lastConfirmedAt;
  final DateTime updatedAt;

  factory ReminderState.fromJson(Json j) => ReminderState(
        kind: ReminderKind.parse(j['kind']),
        enabled: j['enabled'] as bool,
        intervalMinutes: _int(j['interval_minutes']),
        anchorAt: parseTime(j['anchor_at']),
        snoozedUntil: parseTimeOrNull(j['snoozed_until']),
        nextDueAt: parseTimeOrNull(j['next_due_at']),
        cooldownUntil: parseTimeOrNull(j['cooldown_until']),
        lastConfirmedAt: parseTimeOrNull(j['last_confirmed_at']),
        updatedAt: parseTime(j['updated_at']),
      );
  Json toJson() => {
        'kind': kind.wire,
        'enabled': enabled,
        'interval_minutes': intervalMinutes,
        'anchor_at': formatTime(anchorAt),
        'snoozed_until': formatTimeOrNull(snoozedUntil),
        'next_due_at': formatTimeOrNull(nextDueAt),
        'cooldown_until': formatTimeOrNull(cooldownUntil),
        'last_confirmed_at': formatTimeOrNull(lastConfirmedAt),
        'updated_at': formatTime(updatedAt),
      };
}

class ReminderPatch {
  const ReminderPatch({this.enabled, this.intervalMinutes});
  final bool? enabled;
  final int? intervalMinutes;

  factory ReminderPatch.fromJson(Json j) => ReminderPatch(
        enabled: j['enabled'] as bool?,
        intervalMinutes: (j['interval_minutes'] as num?)?.toInt(),
      );

  /// Only set fields are sent (PATCH semantics).
  Json toJson() => {
        if (enabled != null) 'enabled': enabled,
        if (intervalMinutes != null) 'interval_minutes': intervalMinutes,
      };
}

class ConfirmIn {
  const ConfirmIn({
    required this.id,
    required this.occurredAt,
    required this.source,
    this.test = false,
  });
  final String id;
  final DateTime occurredAt;
  final ConfirmSource source;
  final bool test;

  factory ConfirmIn.fromJson(Json j) => ConfirmIn(
        id: j['id'] as String,
        occurredAt: parseTime(j['occurred_at']),
        source: ConfirmSource.parse(j['source']),
        test: (j['test'] as bool?) ?? false,
      );
  Json toJson() => {
        'id': id,
        'occurred_at': formatTime(occurredAt),
        'source': source.wire,
        'test': test,
      };
}

class ConfirmOut {
  const ConfirmOut({required this.status, required this.reminder});
  final ConfirmStatus status;
  final ReminderState reminder;

  factory ConfirmOut.fromJson(Json j) => ConfirmOut(
        status: ConfirmStatus.parse(j['status']),
        reminder: ReminderState.fromJson(j['reminder'] as Json),
      );
  Json toJson() => {'status': status.wire, 'reminder': reminder.toJson()};
}

class SnoozeIn {
  const SnoozeIn({this.minutes = 5});
  final int minutes;

  factory SnoozeIn.fromJson(Json j) => SnoozeIn(minutes: (j['minutes'] as num?)?.toInt() ?? 5);
  Json toJson() => {'minutes': minutes};
}

class ConfirmationOut {
  const ConfirmationOut({
    required this.id,
    required this.kind,
    required this.source,
    required this.occurredAt,
    required this.wasDue,
    required this.deviceId,
  });
  final String id;
  final ReminderKind kind;
  final ConfirmSource source;
  final DateTime occurredAt;
  final bool wasDue;
  final String? deviceId;

  factory ConfirmationOut.fromJson(Json j) => ConfirmationOut(
        id: j['id'] as String,
        kind: ReminderKind.parse(j['kind']),
        source: ConfirmSource.parse(j['source']),
        occurredAt: parseTime(j['occurred_at']),
        wasDue: j['was_due'] as bool,
        deviceId: j['device_id'] as String?,
      );
  Json toJson() => {
        'id': id,
        'kind': kind.wire,
        'source': source.wire,
        'occurred_at': formatTime(occurredAt),
        'was_due': wasDue,
        'device_id': deviceId,
      };
}

// ------------------------------------------------------------------ notifications

class TestNotificationIn {
  const TestNotificationIn({required this.kind});
  final ReminderKind kind;

  factory TestNotificationIn.fromJson(Json j) => TestNotificationIn(kind: ReminderKind.parse(j['kind']));
  Json toJson() => {'kind': kind.wire};
}

class NotificationOut {
  const NotificationOut({
    required this.id,
    required this.kind,
    required this.test,
    required this.createdAt,
  });
  final String id;
  final ReminderKind kind;
  final bool test;
  final DateTime createdAt;

  factory NotificationOut.fromJson(Json j) => NotificationOut(
        id: j['id'] as String,
        kind: ReminderKind.parse(j['kind']),
        test: j['test'] as bool,
        createdAt: parseTime(j['created_at']),
      );
  Json toJson() => {
        'id': id,
        'kind': kind.wire,
        'test': test,
        'created_at': formatTime(createdAt),
      };
}

// ------------------------------------------------------------------ desktop status

class DesktopStatusIn {
  const DesktopStatusIn({
    required this.guarding,
    this.calibrated = false,
    this.postureState = '',
    this.activeSessionId,
    this.quietUntil,
  });
  final bool guarding;
  final bool calibrated;
  final String postureState;
  final String? activeSessionId;
  final DateTime? quietUntil;

  factory DesktopStatusIn.fromJson(Json j) => DesktopStatusIn(
        guarding: j['guarding'] as bool,
        calibrated: (j['calibrated'] as bool?) ?? false,
        postureState: (j['posture_state'] as String?) ?? '',
        activeSessionId: j['active_session_id'] as String?,
        quietUntil: parseTimeOrNull(j['quiet_until']),
      );
  Json toJson() => {
        'guarding': guarding,
        'calibrated': calibrated,
        'posture_state': postureState,
        'active_session_id': activeSessionId,
        'quiet_until': formatTimeOrNull(quietUntil),
      };
}

class DesktopStatusOut extends DesktopStatusIn {
  const DesktopStatusOut({
    required super.guarding,
    super.calibrated,
    super.postureState,
    super.activeSessionId,
    super.quietUntil,
    required this.deviceId,
    required this.deviceName,
    required this.online,
    required this.reportedAt,
  });
  final String deviceId;
  final String deviceName;
  final bool online;
  final DateTime reportedAt;

  factory DesktopStatusOut.fromJson(Json j) {
    final base = DesktopStatusIn.fromJson(j);
    return DesktopStatusOut(
      guarding: base.guarding,
      calibrated: base.calibrated,
      postureState: base.postureState,
      activeSessionId: base.activeSessionId,
      quietUntil: base.quietUntil,
      deviceId: j['device_id'] as String,
      deviceName: j['device_name'] as String,
      online: j['online'] as bool,
      reportedAt: parseTime(j['reported_at']),
    );
  }
  @override
  Json toJson() => {
        ...super.toJson(),
        'device_id': deviceId,
        'device_name': deviceName,
        'online': online,
        'reported_at': formatTime(reportedAt),
      };
}

// ------------------------------------------------------------------ posture sync
// The phone never uploads posture data; these are mirrored for completeness.

class SessionIn {
  const SessionIn({
    required this.id,
    required this.startedAt,
    this.endedAt,
    required this.status,
    required this.source,
    required this.mode,
    required this.validSeconds,
    required this.deviationSeconds,
    required this.alerts,
  });
  final String id;
  final DateTime startedAt;
  final DateTime? endedAt;
  final SessionStatus status;
  final SessionSource source;
  final String mode;
  final double validSeconds;
  final double deviationSeconds;
  final int alerts;

  factory SessionIn.fromJson(Json j) => SessionIn(
        id: j['id'] as String,
        startedAt: parseTime(j['started_at']),
        endedAt: parseTimeOrNull(j['ended_at']),
        status: SessionStatus.parse(j['status']),
        source: SessionSource.parse(j['source']),
        mode: j['mode'] as String,
        validSeconds: (j['valid_seconds'] as num).toDouble(),
        deviationSeconds: (j['deviation_seconds'] as num).toDouble(),
        alerts: _int(j['alerts']),
      );
  Json toJson() => {
        'id': id,
        'started_at': formatTime(startedAt),
        'ended_at': formatTimeOrNull(endedAt),
        'status': status.wire,
        'source': source.wire,
        'mode': mode,
        'valid_seconds': validSeconds,
        'deviation_seconds': deviationSeconds,
        'alerts': alerts,
      };
}

class SessionOut extends SessionIn {
  const SessionOut({
    required super.id,
    required super.startedAt,
    super.endedAt,
    required super.status,
    required super.source,
    required super.mode,
    required super.validSeconds,
    required super.deviationSeconds,
    required super.alerts,
    required this.deviceId,
    required this.updatedAt,
  });
  final String deviceId;
  final DateTime updatedAt;

  factory SessionOut.fromJson(Json j) {
    final b = SessionIn.fromJson(j);
    return SessionOut(
      id: b.id,
      startedAt: b.startedAt,
      endedAt: b.endedAt,
      status: b.status,
      source: b.source,
      mode: b.mode,
      validSeconds: b.validSeconds,
      deviationSeconds: b.deviationSeconds,
      alerts: b.alerts,
      deviceId: j['device_id'] as String,
      updatedAt: parseTime(j['updated_at']),
    );
  }
  @override
  Json toJson() => {...super.toJson(), 'device_id': deviceId, 'updated_at': formatTime(updatedAt)};
}

class EventIn {
  const EventIn({
    required this.id,
    required this.sessionId,
    required this.createdAt,
    required this.kind,
    required this.detail,
    required this.elapsedSeconds,
  });
  final String id;
  final String sessionId;
  final DateTime createdAt;
  final String kind;
  final String detail;
  final double elapsedSeconds;

  factory EventIn.fromJson(Json j) => EventIn(
        id: j['id'] as String,
        sessionId: j['session_id'] as String,
        createdAt: parseTime(j['created_at']),
        kind: j['kind'] as String,
        detail: j['detail'] as String,
        elapsedSeconds: (j['elapsed_seconds'] as num).toDouble(),
      );
  Json toJson() => {
        'id': id,
        'session_id': sessionId,
        'created_at': formatTime(createdAt),
        'kind': kind,
        'detail': detail,
        'elapsed_seconds': elapsedSeconds,
      };
}

class EventOut extends EventIn {
  const EventOut({
    required super.id,
    required super.sessionId,
    required super.createdAt,
    required super.kind,
    required super.detail,
    required super.elapsedSeconds,
    this.verdict,
  });
  final AlertVerdict? verdict;

  factory EventOut.fromJson(Json j) {
    final b = EventIn.fromJson(j);
    return EventOut(
      id: b.id,
      sessionId: b.sessionId,
      createdAt: b.createdAt,
      kind: b.kind,
      detail: b.detail,
      elapsedSeconds: b.elapsedSeconds,
      verdict: _enumOrNull(AlertVerdict.values, j['verdict']),
    );
  }
  @override
  Json toJson() => {...super.toJson(), 'verdict': verdict?.wire};
}

class FeedbackIn {
  const FeedbackIn({required this.eventId, required this.verdict, required this.updatedAt});
  final String eventId;
  final AlertVerdict verdict;
  final DateTime updatedAt;

  factory FeedbackIn.fromJson(Json j) => FeedbackIn(
        eventId: j['event_id'] as String,
        verdict: AlertVerdict.parse(j['verdict']),
        updatedAt: parseTime(j['updated_at']),
      );
  Json toJson() => {
        'event_id': eventId,
        'verdict': verdict.wire,
        'updated_at': formatTime(updatedAt),
      };
}

class PostureBatchIn {
  const PostureBatchIn({this.sessions = const [], this.events = const [], this.feedback = const []});
  final List<SessionIn> sessions;
  final List<EventIn> events;
  final List<FeedbackIn> feedback;

  factory PostureBatchIn.fromJson(Json j) => PostureBatchIn(
        sessions: [for (final s in (j['sessions'] as List?) ?? const []) SessionIn.fromJson(s as Json)],
        events: [for (final e in (j['events'] as List?) ?? const []) EventIn.fromJson(e as Json)],
        feedback: [for (final f in (j['feedback'] as List?) ?? const []) FeedbackIn.fromJson(f as Json)],
      );
  Json toJson() => {
        'sessions': [for (final s in sessions) s.toJson()],
        'events': [for (final e in events) e.toJson()],
        'feedback': [for (final f in feedback) f.toJson()],
      };
}

class BatchOut {
  const BatchOut({required this.sessions, required this.events, required this.feedback});
  final int sessions;
  final int events;
  final int feedback;

  factory BatchOut.fromJson(Json j) => BatchOut(
        sessions: _int(j['sessions']),
        events: _int(j['events']),
        feedback: _int(j['feedback']),
      );
  Json toJson() => {'sessions': sessions, 'events': events, 'feedback': feedback};
}

// ------------------------------------------------------------------ summary / review / breaks

class TodaySummary {
  const TodaySummary({
    required this.day,
    required this.sessions,
    required this.validSeconds,
    required this.deviationSeconds,
    required this.alerts,
    required this.waterConfirmations,
    required this.moveConfirmations,
  });

  /// `YYYY-MM-DD` in the user's timezone.
  final String day;
  final int sessions;
  final int validSeconds;
  final int deviationSeconds;
  final int alerts;
  final int waterConfirmations;
  final int moveConfirmations;

  factory TodaySummary.fromJson(Json j) => TodaySummary(
        day: j['day'] as String,
        sessions: _int(j['sessions']),
        validSeconds: _int(j['valid_seconds']),
        deviationSeconds: _int(j['deviation_seconds']),
        alerts: _int(j['alerts']),
        waterConfirmations: _int(j['water_confirmations']),
        moveConfirmations: _int(j['move_confirmations']),
      );
  Json toJson() => {
        'day': day,
        'sessions': sessions,
        'valid_seconds': validSeconds,
        'deviation_seconds': deviationSeconds,
        'alerts': alerts,
        'water_confirmations': waterConfirmations,
        'move_confirmations': moveConfirmations,
      };
}

class DailyReviewIn {
  const DailyReviewIn({
    required this.encouragement,
    required this.suggestion,
    required this.generatedAt,
    this.facts = const {},
  });
  final String encouragement;
  final String suggestion;
  final DateTime generatedAt;
  final Json facts;

  factory DailyReviewIn.fromJson(Json j) => DailyReviewIn(
        encouragement: j['encouragement'] as String,
        suggestion: j['suggestion'] as String,
        generatedAt: parseTime(j['generated_at']),
        facts: (j['facts'] as Json?) ?? const {},
      );
  Json toJson() => {
        'encouragement': encouragement,
        'suggestion': suggestion,
        'generated_at': formatTime(generatedAt),
        'facts': facts,
      };
}

class DailyReviewOut extends DailyReviewIn {
  const DailyReviewOut({
    required super.encouragement,
    required super.suggestion,
    required super.generatedAt,
    super.facts,
    required this.day,
  });
  final String day;

  factory DailyReviewOut.fromJson(Json j) {
    final b = DailyReviewIn.fromJson(j);
    return DailyReviewOut(
      encouragement: b.encouragement,
      suggestion: b.suggestion,
      generatedAt: b.generatedAt,
      facts: b.facts,
      day: j['day'] as String,
    );
  }
  @override
  Json toJson() => {...super.toJson(), 'day': day};
}

class BreakIn {
  const BreakIn({
    required this.id,
    required this.startedAt,
    required this.activityId,
    this.mood = '',
    this.interests = const [],
    required this.minutes,
    this.feedback,
    this.feedbackAt,
  });
  final String id;
  final DateTime startedAt;
  final String activityId;
  final String mood;
  final List<String> interests;
  final int minutes;
  final BreakFeedback? feedback;
  final DateTime? feedbackAt;

  factory BreakIn.fromJson(Json j) => BreakIn(
        id: j['id'] as String,
        startedAt: parseTime(j['started_at']),
        activityId: j['activity_id'] as String,
        mood: (j['mood'] as String?) ?? '',
        interests: [for (final i in (j['interests'] as List?) ?? const []) i as String],
        minutes: _int(j['minutes']),
        feedback: _enumOrNull(BreakFeedback.values, j['feedback']),
        feedbackAt: parseTimeOrNull(j['feedback_at']),
      );
  Json toJson() => {
        'id': id,
        'started_at': formatTime(startedAt),
        'activity_id': activityId,
        'mood': mood,
        'interests': interests,
        'minutes': minutes,
        'feedback': feedback?.wire,
        'feedback_at': formatTimeOrNull(feedbackAt),
      };
}

class BreakOut extends BreakIn {
  const BreakOut({
    required super.id,
    required super.startedAt,
    required super.activityId,
    super.mood,
    super.interests,
    required super.minutes,
    super.feedback,
    super.feedbackAt,
  });

  factory BreakOut.fromJson(Json j) {
    final b = BreakIn.fromJson(j);
    return BreakOut(
      id: b.id,
      startedAt: b.startedAt,
      activityId: b.activityId,
      mood: b.mood,
      interests: b.interests,
      minutes: b.minutes,
      feedback: b.feedback,
      feedbackAt: b.feedbackAt,
    );
  }
}

class StateOut {
  const StateOut({
    required this.serverTime,
    required this.reminders,
    required this.desktop,
    required this.today,
    required this.latestReview,
    required this.notifications,
  });
  final DateTime serverTime;
  final List<ReminderState> reminders;
  final DesktopStatusOut? desktop;
  final TodaySummary today;
  final DailyReviewOut? latestReview;
  final List<NotificationOut> notifications;

  ReminderState? reminder(ReminderKind kind) {
    for (final r in reminders) {
      if (r.kind == kind) return r;
    }
    return null;
  }

  factory StateOut.fromJson(Json j) => StateOut(
        serverTime: parseTime(j['server_time']),
        reminders: [for (final r in j['reminders'] as List) ReminderState.fromJson(r as Json)],
        desktop: j['desktop'] == null ? null : DesktopStatusOut.fromJson(j['desktop'] as Json),
        today: TodaySummary.fromJson(j['today'] as Json),
        latestReview: j['latest_review'] == null ? null : DailyReviewOut.fromJson(j['latest_review'] as Json),
        notifications: [
          for (final n in (j['notifications'] as List?) ?? const []) NotificationOut.fromJson(n as Json)
        ],
      );
  Json toJson() => {
        'server_time': formatTime(serverTime),
        'reminders': [for (final r in reminders) r.toJson()],
        'desktop': desktop?.toJson(),
        'today': today.toJson(),
        'latest_review': latestReview?.toJson(),
        'notifications': [for (final n in notifications) n.toJson()],
      };
}
