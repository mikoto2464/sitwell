import 'dart:async';

import 'package:flutter/services.dart';

import '../features/motion/step_activity.dart';

/// What the step recognizer is currently watching for.
class MotionWatch {
  const MotionWatch({required this.id, required this.notify, this.testNotificationId});

  /// Identity of the reminder period (changes with each new countdown).
  final String id;

  /// The move notification had already been shown, so announce the result.
  final bool notify;

  /// Set when watching a desktop test notification instead of the real timer.
  final String? testNotificationId;

  bool get test => testNotificationId != null;
}

/// Small wrapper around the native step sensor channel (see MainActivity.kt).
class PlatformInfo {
  static const _device = MethodChannel('org.sitwell.companion/device');

  static Future<String> deviceName() async {
    try {
      return (await _device.invokeMethod<String>('deviceName')) ?? 'Android 手机';
    } catch (_) {
      return 'Android 手机';
    }
  }

  static Future<bool> hasStepSensor() async {
    try {
      return (await _device.invokeMethod<bool>('hasStepSensor')) ?? false;
    } catch (_) {
      return false;
    }
  }

  static Future<int> elapsedRealtimeNanos() async =>
      (await _device.invokeMethod<int>('elapsedRealtimeNanos')) ?? 0;
}

/// Listens to step samples only while a move period is being watched and the
/// app is in the foreground. Recognition logic is the ported [StepActivity].
class MotionService {
  MotionService({this.onWalk});

  static const _steps = EventChannel('org.sitwell.companion/steps');
  final StepActivity _activity = StepActivity();
  StreamSubscription<dynamic>? _subscription;
  MotionWatch? _watch;
  String? lastError;

  void Function(MotionWatch watch)? onWalk;

  bool get listening => _subscription != null;
  int get progress => _activity.progress();
  MotionWatch? get current => _watch;

  Future<void> update(MotionWatch? target) async {
    if (target == null) {
      stop();
      return;
    }
    _watch = target;
    if (_subscription == null) {
      _activity.resetSensor();
      lastError = null;
      _subscription = _steps.receiveBroadcastStream().listen(_onSample, onError: (Object e) {
        lastError = e is PlatformException ? e.code : '$e';
        stop();
      });
    }
    _activity.watch(target.id, await PlatformInfo.elapsedRealtimeNanos());
  }

  void _onSample(dynamic sample) {
    final watch = _watch;
    if (watch == null || sample is! Map) return;
    final at = (sample['timestamp'] as num).toInt();
    final delta = sample['type'] == 'counter'
        ? _activity.counter((sample['value'] as num).toInt(), at)
        : _activity.detector(at);
    if (_activity.observeWalk(delta)) {
      stop();
      onWalk?.call(watch);
    }
  }

  void stop() {
    _subscription?.cancel();
    _subscription = null;
    _watch = null;
    _activity.resetSensor();
  }
}
