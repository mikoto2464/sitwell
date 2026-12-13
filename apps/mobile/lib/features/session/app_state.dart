import 'dart:async';
import 'dart:convert';

import 'package:flutter/widgets.dart';
import 'package:permission_handler/permission_handler.dart';
import 'package:uuid/uuid.dart';

import '../../api/client.dart';
import '../../api/models.dart';
import '../../api/offline_queue.dart';
import '../../services/motion_service.dart';
import '../../services/notifications.dart';
import '../auth/link_uri.dart';
import '../breaks/break_journal.dart';
import '../motion/movement_journal.dart';
import '../reminders/countdown.dart';

enum SyncStatus { signedOut, connecting, online, offline }

/// App-wide state: session, `/state` polling, reminders, offline queue,
/// notification scheduling and motion watching. One ChangeNotifier keeps the
/// data flow easy to follow (see README for the rationale).
class AppState extends ChangeNotifier with WidgetsBindingObserver {
  AppState({
    required this.api,
    required this.queue,
    required this.notifications,
    required this.motion,
    required this.movement,
    required this.breaks,
    required this.store,
    this.pollInterval = const Duration(seconds: 5),
  }) {
    api.onSessionExpired = () => unawaited(_forgetSession(expired: true));
    motion.onWalk = _onWalk;
  }

  static const _stateCacheKey = 'sitwell.state_cache';
  static const _remindersEnabledKey = 'sitwell.notify.enabled';
  static const testLifetime = Duration(minutes: 10);

  final ApiClient api;
  final OfflineQueue queue;
  final NotificationService notifications;
  final MotionService motion;
  final MovementJournal movement;
  final BreakJournal breaks;
  final KeyValueStore store;
  final Duration pollInterval;
  final ServerClock clock = ServerClock();

  StateOut? state;
  DateTime? lastSync;
  SyncStatus status = SyncStatus.signedOut;
  String? problem;

  /// One-off message for the UI (e.g. a confirmation hit the cooldown).
  String? notice;
  Set<ReminderKind> pendingConfirms = {};
  Set<ReminderKind> pendingTestConfirms = {};

  /// Most recent desktop test notification still worth showing on the health page.
  NotificationOut? activeTest;

  bool notificationsAllowed = false;
  bool exactAlarms = false;
  bool motionPermission = false;
  bool cameraPermission = false;
  bool hasStepSensor = false;
  bool remindersEnabled = true;

  final Set<String> _handledNotifications = {};
  Timer? _timer;
  bool _foreground = true;
  bool _polling = false;
  bool _pollAgain = false;
  bool _disposed = false;

  bool get signedIn => api.signedIn;
  String get email => api.session?.email ?? '';
  String get serverUrl => api.session?.serverUrl ?? '';
  bool get online => status == SyncStatus.online;

  // ---------------------------------------------------------------- lifecycle

  Future<void> init() async {
    await Future.wait([movement.load(), breaks.load()]);
    remindersEnabled = (await store.getString(_remindersEnabledKey)) != 'false';
    final offset = int.tryParse(await store.getString(clockOffsetKey) ?? '');
    if (offset != null) clock.offset = Duration(milliseconds: offset);
    WidgetsBinding.instance.addObserver(this);
    if (await api.load() != null) {
      status = SyncStatus.connecting;
      final cached = await store.getString(_stateCacheKey);
      if (cached != null) {
        try {
          state = StateOut.fromJson(jsonDecode(cached) as Json);
        } catch (_) {}
      }
      _startPolling();
    }
    await refreshPermissions();
    notifications.confirmed.listen((_) => refresh());
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    switch (state) {
      case AppLifecycleState.resumed:
        _foreground = true;
        unawaited(refreshPermissions());
        _startPolling();
      case AppLifecycleState.paused:
      case AppLifecycleState.hidden:
      case AppLifecycleState.detached:
        // Background: stop polling and step listening; scheduled notifications
        // keep reminding (see README "后台行为").
        _foreground = false;
        _timer?.cancel();
        _timer = null;
        motion.stop();
      case AppLifecycleState.inactive:
        break;
    }
  }

  void _startPolling() {
    if (!signedIn || !_foreground) return;
    _timer?.cancel();
    _timer = Timer.periodic(pollInterval, (_) => refresh());
    unawaited(refresh());
  }

  @override
  void dispose() {
    _disposed = true;
    _timer?.cancel();
    motion.stop();
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  void _changed() {
    if (!_disposed) notifyListeners();
  }

  Future<void> refreshPermissions() async {
    notificationsAllowed = await notifications.enabled();
    exactAlarms = await notifications.canScheduleExact();
    motionPermission = await Permission.activityRecognition.isGranted;
    cameraPermission = await Permission.camera.isGranted;
    hasStepSensor = await PlatformInfo.hasStepSensor();
    _changed();
  }

  // ---------------------------------------------------------------- auth

  Future<DeviceInfo> _device() async =>
      DeviceInfo(name: await PlatformInfo.deviceName(), kind: DeviceKind.mobile, platform: 'android');

  Future<void> signInWithLink(String raw) async {
    final target = parseLinkUri(raw);
    await _signedIn(await api.link(target.server, LinkIn(code: target.code, device: await _device())));
  }

  Future<void> login(String server, String email, String password) async {
    await _signedIn(await api.login(server, LoginIn(email: email.trim(), password: password, device: await _device())));
  }

  Future<void> register(String server, String email, String password, String displayName) async {
    await _signedIn(await api.register(
      server,
      RegisterIn(email: email.trim(), password: password, displayName: displayName.trim(), device: await _device()),
    ));
  }

  Future<void> _signedIn(Object _) async {
    // Data from a previous account must not leak into this one.
    await queue.clear();
    await store.remove(_stateCacheKey);
    await notifications.cancelAll();
    state = null;
    activeTest = null;
    problem = null;
    status = SyncStatus.connecting;
    _changed();
    if (!notificationsAllowed) {
      await notifications.requestPermission();
      await refreshPermissions();
    }
    _startPolling();
  }

  Future<void> signOut() async {
    await api.logout();
    await _forgetSession(expired: false);
  }

  Future<void> _forgetSession({required bool expired}) async {
    _timer?.cancel();
    _timer = null;
    motion.stop();
    await queue.clear();
    await store.remove(_stateCacheKey);
    await notifications.cancelAll();
    state = null;
    activeTest = null;
    pendingConfirms = {};
    pendingTestConfirms = {};
    status = SyncStatus.signedOut;
    problem = expired ? '登录已失效，请重新登录。' : null;
    _changed();
  }

  // ---------------------------------------------------------------- polling

  /// Flush the outbox, then fetch `/state`. Re-entrant calls are coalesced.
  Future<void> refresh() async {
    if (!signedIn) return;
    if (_polling) {
      _pollAgain = true;
      return;
    }
    _polling = true;
    try {
      do {
        _pollAgain = false;
        await _poll();
      } while (_pollAgain && signedIn);
    } finally {
      _polling = false;
    }
  }

  Future<void> _poll() async {
    try {
      await _flush();
      final sent = DateTime.now();
      final next = await api.state();
      final received = DateTime.now();
      clock.sync(next.serverTime, sentAt: sent, receivedAt: received);
      await store.setString(clockOffsetKey, '${clock.offset.inMilliseconds}');
      state = next;
      lastSync = received;
      status = SyncStatus.online;
      problem = null;
      await store.setString(_stateCacheKey, jsonEncode(next.toJson()));
      await _handleServerNotifications(next);
      await _reschedule();
      await _refreshMotion();
    } on SessionExpiredException {
      return; // _forgetSession already ran via onSessionExpired
    } on NotSignedInException {
      return;
    } catch (e) {
      if (!signedIn) return;
      status = SyncStatus.offline;
      problem = describeError(e);
      motion.stop();
    } finally {
      if (signedIn) {
        pendingConfirms = await queue.pendingConfirmKinds();
        pendingTestConfirms = {
          for (final j in await queue.jobs())
            if (j.type == JobType.confirm && (j.confirm?.test ?? false)) j.kind!,
        };
      }
      _changed();
    }
  }

  Future<void> _flush() async {
    final result = await queue.flush(api);
    for (final delivery in result.confirmations) {
      final job = delivery.job;
      final out = delivery.result;
      final confirm = job.confirm!;
      _replaceReminder(out.reminder);
      if (out.status == ConfirmStatus.accepted) {
        if (confirm.test) {
          if (activeTest?.kind == job.kind) activeTest = null;
        } else if (job.kind == ReminderKind.move) {
          await movement.record(confirm.id, automatic: confirm.source == ConfirmSource.mobileMotion);
        }
        if (job.notifyMotion) await notifications.showMotionDetected(test: confirm.test);
      } else if (out.status == ConfirmStatus.cooldown && confirm.source != ConfirmSource.mobileMotion) {
        notice = '${reminderTitle(job.kind!)}刚确认过，5 分钟内的重复确认不计入。';
      }
    }
    if (result.dropped.isNotEmpty) notice = '有 ${result.dropped.length} 条记录被服务器拒绝，已丢弃。';
  }

  void _replaceReminder(ReminderState reminder) {
    final current = state;
    if (current == null) return;
    state = StateOut(
      serverTime: current.serverTime,
      reminders: [for (final r in current.reminders) r.kind == reminder.kind ? reminder : r],
      desktop: current.desktop,
      today: current.today,
      latestReview: current.latestReview,
      notifications: current.notifications,
    );
  }

  Future<void> _handleServerNotifications(StateOut s) async {
    for (final n in s.notifications) {
      if (!_handledNotifications.contains(n.id)) {
        _handledNotifications.add(n.id);
        if (n.test) activeTest = n;
        await notifications.showTest(n);
      }
      try {
        await api.ackNotification(n.id);
      } catch (_) {
        // Retried on the next poll; _handledNotifications prevents a second popup.
      }
    }
    final test = activeTest;
    if (test != null && clock.now().difference(test.createdAt) > testLifetime) activeTest = null;
  }

  Future<void> _reschedule() async {
    final s = state;
    for (final kind in ReminderKind.values) {
      final at = s == null || !remindersEnabled
          ? null
          : notificationTime(s.reminder(kind), clock, quietUntil: s.desktop?.quietUntil);
      await notifications.planReminder(kind, at);
    }
  }

  DateTime? get quietUntil {
    final q = state?.desktop?.quietUntil;
    return q != null && q.isAfter(clock.now()) ? q : null;
  }

  // ---------------------------------------------------------------- motion

  /// Mirrors PhoneSyncService.refreshWalk(): watch the current move period
  /// (or a desktop move test) while tracking + auto-confirm are on.
  Future<void> _refreshMotion() async {
    final s = state;
    if (s == null ||
        !_foreground ||
        !movement.trackingEnabled ||
        !movement.autoEnabled ||
        !motionPermission ||
        !online) {
      motion.stop();
      return;
    }
    final now = clock.now();
    final quiet = quietUntil != null;
    final test = activeTest;
    if (!quiet && test != null && test.kind == ReminderKind.move && !pendingTestConfirms.contains(ReminderKind.move)) {
      await motion.update(MotionWatch(id: 'test:${test.id}', notify: true, testNotificationId: test.id));
      return;
    }
    final move = s.reminder(ReminderKind.move);
    final view = evaluateReminder(move, now);
    if (move == null ||
        !move.enabled ||
        view.inCooldown ||
        pendingConfirms.contains(ReminderKind.move)) {
      motion.stop();
      return;
    }
    await motion.update(MotionWatch(
      id: 'move:${formatTime(move.anchorAt)}',
      notify: !quiet && view.isDue && remindersEnabled,
    ));
  }

  void _onWalk(MotionWatch watch) {
    unawaited(() async {
      await queue.enqueueConfirm(
        ReminderKind.move,
        ConfirmIn(id: const Uuid().v4(), occurredAt: clock.now(), source: ConfirmSource.mobileMotion, test: watch.test),
        notifyMotion: watch.notify,
      );
      (watch.test ? pendingTestConfirms : pendingConfirms).add(ReminderKind.move);
      _changed();
      await refresh();
    }());
  }

  Future<void> setTracking(bool enabled) async {
    if (enabled && !motionPermission) {
      motionPermission = (await Permission.activityRecognition.request()).isGranted;
      if (!motionPermission) {
        _changed();
        return;
      }
    }
    await movement.setTracking(enabled);
    await _refreshMotion();
    _changed();
  }

  Future<void> setAutoConfirm(bool enabled) async {
    await movement.setAuto(enabled);
    await _refreshMotion();
    _changed();
  }

  // ---------------------------------------------------------------- reminders

  /// Manual "我喝过了" / "已活动" (or a test confirmation). Queued first so it
  /// survives being offline; the UUID makes retries safe.
  Future<void> confirm(ReminderKind kind, {bool test = false}) async {
    final pending = test ? pendingTestConfirms : pendingConfirms;
    if (pending.contains(kind)) return;
    await queue.enqueueConfirm(
      kind,
      ConfirmIn(id: const Uuid().v4(), occurredAt: clock.now(), source: ConfirmSource.mobile, test: test),
    );
    pending.add(kind);
    _changed();
    await refresh();
  }

  Future<void> snooze(ReminderKind kind, {int minutes = 5}) async {
    _replaceReminder(await api.snooze(kind, minutes: minutes));
    await _reschedule();
    _changed();
  }

  Future<void> updateReminder(ReminderKind kind, {bool? enabled, int? intervalMinutes}) async {
    _replaceReminder(
        await api.patchReminder(kind, ReminderPatch(enabled: enabled, intervalMinutes: intervalMinutes)));
    await _reschedule();
    _changed();
  }

  Future<void> setRemindersEnabled(bool enabled) async {
    remindersEnabled = enabled;
    await store.setString(_remindersEnabledKey, '$enabled');
    await _reschedule();
    _changed();
  }

  Future<void> requestNotifications() async {
    await notifications.requestPermission();
    await refreshPermissions();
    await _reschedule();
  }

  Future<void> requestExactAlarms() async {
    await notifications.requestExactAlarms();
    await refreshPermissions();
  }

  String? takeNotice() {
    final value = notice;
    notice = null;
    return value;
  }

  // ---------------------------------------------------------------- breaks

  /// Upload a break record; queued so it survives being offline.
  Future<void> syncBreak(BreakIn record) async {
    await queue.enqueueBreak(record);
    if (signedIn) unawaited(refresh());
  }
}
