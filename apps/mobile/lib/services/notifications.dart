import 'dart:async';
import 'dart:convert';
import 'dart:ui';

import 'package:flutter/foundation.dart';
import 'package:flutter_local_notifications/flutter_local_notifications.dart';
import 'package:timezone/data/latest.dart' as tzdata;
import 'package:timezone/timezone.dart' as tz;
import 'package:uuid/uuid.dart';

import '../api/client.dart';
import '../api/models.dart';
import '../api/offline_queue.dart';
import '../api/token_store.dart';

const _channelId = 'sitwell_health';
const _channelName = '喝水与起身提醒';
const actionConfirm = 'confirm';
const actionBreak = 'break';

/// Key of the server-clock offset (ms) persisted for the background isolate.
const clockOffsetKey = 'sitwell.clock_offset_ms';

int reminderNotificationId(ReminderKind kind) => kind == ReminderKind.water ? 100 : 101;
int testNotificationId(ReminderKind kind) => kind == ReminderKind.water ? 102 : 103;
int motionNotificationId({required bool test}) => test ? 111 : 110;

/// Where a notification tap should take the user.
enum NotificationTarget { health, breaks }

/// Payload carried by reminder notifications.
class ReminderPayload {
  const ReminderPayload(this.kind, {this.test = false});
  final ReminderKind kind;
  final bool test;

  String encode() => jsonEncode({'kind': kind.wire, 'test': test});

  static ReminderPayload? decode(String? raw) {
    if (raw == null || raw.isEmpty) return null;
    try {
      final j = jsonDecode(raw) as Map<String, dynamic>;
      return ReminderPayload(ReminderKind.parse(j['kind']), test: j['test'] == true);
    } catch (_) {
      return null;
    }
  }
}

/// Enqueue a confirmation from a notification action and try to deliver it
/// with the stored access token. Never refreshes tokens (see [ApiClient]).
Future<void> confirmFromNotification(ReminderPayload payload) async {
  final prefs = PrefsKeyValueStore();
  final offsetMs = int.tryParse(await prefs.getString(clockOffsetKey) ?? '') ?? 0;
  final queue = OfflineQueue(prefs);
  await queue.enqueueConfirm(
    payload.kind,
    ConfirmIn(
      id: const Uuid().v4(),
      occurredAt: DateTime.now().toUtc().add(Duration(milliseconds: offsetMs)),
      source: ConfirmSource.mobile,
      test: payload.test,
    ),
  );
  final api = ApiClient(SecureTokenStore(), timeout: const Duration(seconds: 6));
  try {
    if (await api.load() != null) await queue.flush(api, allowRefresh: false);
  } catch (_) {
    // Stays queued; the app delivers it on next launch/resume.
  } finally {
    api.close();
  }
}

/// Runs in a background isolate when "我喝过了"/"已活动" is pressed on a notification.
@pragma('vm:entry-point')
Future<void> notificationBackgroundHandler(NotificationResponse response) async {
  DartPluginRegistrant.ensureInitialized();
  if (response.actionId != actionConfirm) return;
  final payload = ReminderPayload.decode(response.payload);
  if (payload != null) await confirmFromNotification(payload);
}

class NotificationService {
  NotificationService({FlutterLocalNotificationsPlugin? plugin, KeyValueStore? store})
      : _plugin = plugin ?? FlutterLocalNotificationsPlugin(),
        _store = store ?? PrefsKeyValueStore();

  final FlutterLocalNotificationsPlugin _plugin;
  final KeyValueStore _store;
  final _targets = StreamController<NotificationTarget>.broadcast();

  /// Confirmations made through a notification while the UI isolate handled it.
  final _confirmed = StreamController<void>.broadcast();
  bool _ready = false;

  Stream<NotificationTarget> get targets => _targets.stream;
  Stream<void> get confirmed => _confirmed.stream;

  AndroidFlutterLocalNotificationsPlugin? get _android =>
      _plugin.resolvePlatformSpecificImplementation<AndroidFlutterLocalNotificationsPlugin>();

  Future<NotificationTarget?> init() async {
    tzdata.initializeTimeZones();
    await _plugin.initialize(
      settings: const InitializationSettings(android: AndroidInitializationSettings('ic_stat_sitwell')),
      onDidReceiveNotificationResponse: _onResponse,
      onDidReceiveBackgroundNotificationResponse: notificationBackgroundHandler,
    );
    await _android?.createNotificationChannel(const AndroidNotificationChannel(
      _channelId,
      _channelName,
      importance: Importance.high,
    ));
    _ready = true;
    final launch = await _plugin.getNotificationAppLaunchDetails();
    if (launch?.didNotificationLaunchApp ?? false) {
      return _targetFor(launch!.notificationResponse);
    }
    return null;
  }

  NotificationTarget? _targetFor(NotificationResponse? response) {
    if (response == null) return null;
    return response.actionId == actionBreak ? NotificationTarget.breaks : NotificationTarget.health;
  }

  Future<void> _onResponse(NotificationResponse response) async {
    if (response.actionId == actionConfirm) {
      final payload = ReminderPayload.decode(response.payload);
      if (payload != null) await confirmFromNotification(payload);
      _confirmed.add(null);
      return;
    }
    final target = _targetFor(response);
    if (target != null) _targets.add(target);
  }

  // ------------------------------------------------------------ permissions

  Future<bool> enabled() async => _ready && ((await _android?.areNotificationsEnabled()) ?? false);

  Future<bool> requestPermission() async => (await _android?.requestNotificationsPermission()) ?? false;

  Future<bool> canScheduleExact() async => (await _android?.canScheduleExactNotifications()) ?? false;

  Future<void> requestExactAlarms() async => _android?.requestExactAlarmsPermission();

  // ------------------------------------------------------------ details

  NotificationDetails _details({required List<AndroidNotificationAction> actions, bool onlyOnce = false}) =>
      NotificationDetails(
        android: AndroidNotificationDetails(
          _channelId,
          _channelName,
          importance: Importance.high,
          priority: Priority.high,
          category: AndroidNotificationCategory.reminder,
          visibility: NotificationVisibility.private,
          autoCancel: true,
          onlyAlertOnce: onlyOnce,
          actions: actions,
        ),
      );

  List<AndroidNotificationAction> _reminderActions(ReminderKind kind) => [
        AndroidNotificationAction(actionConfirm, kind == ReminderKind.water ? '我喝过了' : '已活动'),
        if (kind == ReminderKind.move)
          const AndroidNotificationAction(actionBreak, '选一项休息', showsUserInterface: true),
      ];

  String _title(ReminderKind kind, {bool test = false}) =>
      '${test ? '测试 · ' : ''}${kind == ReminderKind.water ? '喝水提醒' : '起身提醒'}';

  String _body(ReminderKind kind) =>
      kind == ReminderKind.water ? '喝过后可以在手机上确认。' : '起来活动一下，完成后在手机上确认。';

  // ------------------------------------------------------------ scheduling

  /// Schedules (or replaces) the reminder notification for [kind] at local
  /// instant [at]; null cancels it. Calls with an unchanged plan are no-ops so
  /// a due notification is not re-posted on every poll. The plan is persisted
  /// so a cold start does not repeat an alarm that already fired.
  Future<void> planReminder(ReminderKind kind, DateTime? at) async {
    if (!_ready) return;
    final planKey = 'sitwell.notify.plan.${kind.wire}';
    final plan = at == null ? '' : formatTime(at);
    if (await _store.getString(planKey) == plan) return;
    final id = reminderNotificationId(kind);
    await _plugin.cancel(id: id);
    await _store.setString(planKey, plan);
    if (at == null) return;
    final details = _details(actions: _reminderActions(kind));
    final payload = ReminderPayload(kind).encode();
    if (!at.isAfter(DateTime.now().add(const Duration(seconds: 1)))) {
      if (await enabled()) {
        await _plugin.show(
            id: id, title: _title(kind), body: _body(kind), notificationDetails: details, payload: payload);
      }
      return;
    }
    final exact = await canScheduleExact();
    try {
      await _plugin.zonedSchedule(
        id: id,
        scheduledDate: tz.TZDateTime.from(at.toUtc(), tz.UTC),
        notificationDetails: details,
        androidScheduleMode:
            exact ? AndroidScheduleMode.exactAllowWhileIdle : AndroidScheduleMode.inexactAllowWhileIdle,
        title: _title(kind),
        body: _body(kind),
        payload: payload,
      );
    } catch (e) {
      debugPrint('schedule failed: $e');
      await _store.remove(planKey);
    }
  }

  Future<void> showTest(NotificationOut n) async {
    if (!_ready || !await enabled()) return;
    await _plugin.show(
      id: testNotificationId(n.kind),
      title: _title(n.kind, test: true),
      body: _body(n.kind),
      notificationDetails: _details(actions: [
        AndroidNotificationAction(actionConfirm, n.kind == ReminderKind.water ? '确认测试喝水' : '确认测试起身'),
      ]),
      payload: ReminderPayload(n.kind, test: true).encode(),
    );
  }

  Future<void> showMotionDetected({required bool test}) async {
    if (!_ready || !await enabled()) return;
    await _plugin.cancel(id: test ? testNotificationId(ReminderKind.move) : reminderNotificationId(ReminderKind.move));
    await _plugin.show(
      id: motionNotificationId(test: test),
      title: test ? '测试 · 已检测到活动' : '已检测到活动',
      body: test ? '起身测试已自动确认。' : '起身活动已记录，下次提醒重新计时。',
      notificationDetails: _details(actions: const [], onlyOnce: true),
    );
  }

  Future<void> cancelAll() async {
    if (!_ready) return;
    await _plugin.cancelAll();
    for (final kind in ReminderKind.values) {
      await _store.remove('sitwell.notify.plan.${kind.wire}');
    }
  }
}
