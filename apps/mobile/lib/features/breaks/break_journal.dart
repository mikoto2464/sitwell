import 'dart:convert';

import 'package:uuid/uuid.dart';

import '../../api/models.dart';
import '../../api/offline_queue.dart';
import 'break_suggestions.dart';

/// One running guided break.
class BreakSession {
  const BreakSession({
    required this.id,
    required this.option,
    required this.mood,
    required this.interest,
    required this.startedAt,
    required this.end,
  });

  final String id;
  final BreakOption option;
  final Mood mood;
  final Interest interest;
  final DateTime startedAt;
  final DateTime end;

  Duration remaining(DateTime now) {
    final left = end.difference(now);
    return left.isNegative ? Duration.zero : left;
  }

  /// Wire record for `PUT /breaks/{id}`.
  BreakIn toBreakIn({int? feedbackValue, DateTime? feedbackAt}) => BreakIn(
        id: id,
        startedAt: startedAt,
        activityId: option.name,
        mood: mood.name,
        interests: [interest.name],
        minutes: option.minutes,
        feedback: feedbackValue == null
            ? null
            : feedbackValue > 0
                ? BreakFeedback.easier
                : feedbackValue < 0
                    ? BreakFeedback.tired
                    : BreakFeedback.same,
        feedbackAt: feedbackAt?.toUtc(),
      );
}

/// Port of BreakJournal.java: the recoverable active break plus local
/// feedback history grouped by mood and activity, stored as one JSON blob.
///
/// The Java version used elapsedRealtime + boot count; here wall-clock time is
/// used and an end more than 3 minutes in the future (clock moved back) is
/// discarded, mirroring the original sanity check.
class BreakJournal {
  BreakJournal(this.store, {DateTime Function()? clock}) : _clock = clock ?? DateTime.now;

  static const key = 'sitwell.breaks';
  static const _maxAhead = Duration(seconds: 180);
  final KeyValueStore store;
  final DateTime Function() _clock;
  Map<String, dynamic> _data = {};

  DateTime now() => _clock();

  Future<void> load() async {
    final raw = await store.getString(key);
    try {
      _data = raw == null ? {} : Map<String, dynamic>.from(jsonDecode(raw) as Map);
    } catch (_) {
      _data = {};
    }
  }

  Future<void> _save() => store.setString(key, jsonEncode(_data));

  BreakSession? session() {
    final active = _data['active'];
    if (active is! Map) return null;
    try {
      final end = DateTime.fromMillisecondsSinceEpoch(active['end'] as int);
      if (end.difference(now()) > _maxAhead) {
        _data.remove('active');
        _save();
        return null;
      }
      return BreakSession(
        id: active['id'] as String,
        option: BreakOption.values.byName(active['option'] as String),
        mood: Mood.values.byName(active['mood'] as String),
        interest: Interest.values.byName(active['interest'] as String),
        startedAt: DateTime.fromMillisecondsSinceEpoch(active['started'] as int, isUtc: true),
        end: end,
      );
    } catch (_) {
      _data.remove('active');
      _save();
      return null;
    }
  }

  Future<BreakSession> start(BreakOption option, Mood mood, Interest interest, int minutes) async {
    final started = now();
    final session = BreakSession(
      id: const Uuid().v4(),
      option: option,
      mood: mood,
      interest: interest,
      startedAt: started.toUtc(),
      end: started.add(Duration(minutes: option.minutes)),
    );
    _data['active'] = {
      'id': session.id,
      'option': option.name,
      'mood': mood.name,
      'interest': interest.name,
      'started': started.millisecondsSinceEpoch,
      'end': session.end.millisecondsSinceEpoch,
    };
    _data['interest'] = interest.name;
    _data['minutes'] = minutes;
    await _save();
    return session;
  }

  Interest interest() => Interest.values.asNameMap()[_data['interest']] ?? Interest.quiet;
  int minutes() => (_data['minutes'] as int?) ?? 2;

  History lookup(Mood mood, BreakOption option) {
    final entry = (_data['history'] as Map?)?['${mood.name}.${option.name}'];
    if (entry is! Map) return History.none;
    return History(entry['tries'] as int? ?? 0, entry['total'] as int? ?? 0);
  }

  /// Records feedback for a finished break. Returns false (and records
  /// nothing) if [session] is not the active one or still running.
  Future<bool> record(BreakSession session, int value) async {
    final active = _data['active'];
    if (active is! Map || active['id'] != session.id || session.remaining(now()) > Duration.zero) return false;
    final previous = lookup(session.mood, session.option);
    final history = Map<String, dynamic>.from((_data['history'] as Map?) ?? {});
    history['${session.mood.name}.${session.option.name}'] = {
      'tries': previous.attempts + 1,
      'total': previous.total + value,
    };
    _data['history'] = history;
    _data['last'] = {
      'activity': session.option.title,
      'value': value,
      'time': now().millisecondsSinceEpoch,
    };
    _data.remove('active');
    await _save();
    return true;
  }

  String lastActivity() => ((_data['last'] as Map?)?['activity'] as String?) ?? '';
  int lastValue() => ((_data['last'] as Map?)?['value'] as int?) ?? 0;
  DateTime? lastTime() {
    final ms = (_data['last'] as Map?)?['time'] as int?;
    return ms == null ? null : DateTime.fromMillisecondsSinceEpoch(ms);
  }

  bool hasRecords() => _data.containsKey('interest');

  Future<void> discard() async {
    _data.remove('active');
    await _save();
  }

  Future<void> clear() async {
    _data = {};
    await store.remove(key);
  }
}
