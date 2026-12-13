import 'dart:convert';

import '../../api/offline_queue.dart';

/// Port of MovementJournal.java: local per-day counts of accepted move
/// confirmations made on this phone (automatic vs. manual) plus the motion
/// settings. Confirmations are recorded only after the server accepted them,
/// and de-duplicated by confirmation id (last 64 kept).
class MovementJournal {
  MovementJournal(this.store, {DateTime Function()? clock}) : _clock = clock ?? DateTime.now;

  static const key = 'sitwell.movement';
  final KeyValueStore store;
  final DateTime Function() _clock;
  Map<String, dynamic> _data = {};

  Future<void> load() async {
    final raw = await store.getString(key);
    try {
      _data = raw == null ? {} : Map<String, dynamic>.from(jsonDecode(raw) as Map);
    } catch (_) {
      _data = {};
    }
  }

  Future<void> _save() => store.setString(key, jsonEncode(_data));

  bool get trackingEnabled => _data['tracking'] as bool? ?? false;
  bool get autoEnabled => _data['auto'] as bool? ?? true;

  Future<void> setTracking(bool enabled) async {
    _data['tracking'] = enabled;
    await _save();
  }

  Future<void> setAuto(bool enabled) async {
    _data['auto'] = enabled;
    await _save();
  }

  static String day(DateTime time) {
    String two(int v) => v.toString().padLeft(2, '0');
    final t = time.toLocal();
    return '${t.year}-${two(t.month)}-${two(t.day)}';
  }

  String dayAgo(int offset) {
    final now = _clock();
    return day(DateTime(now.year, now.month, now.day - offset));
  }

  int automatic(String day) => (_data['auto.$day'] as int?) ?? 0;
  int manual(String day) => (_data['manual.$day'] as int?) ?? 0;

  Future<void> record(String id, {required bool automatic}) async {
    if (id.isEmpty) return;
    final recent = [for (final v in (_data['confirmed'] as List?) ?? const []) '$v'];
    if (recent.contains(id)) return;
    final updated = [...recent.skip(recent.length > 63 ? recent.length - 63 : 0), id];
    final counter = '${automatic ? 'auto' : 'manual'}.${dayAgo(0)}';
    _data['confirmed'] = updated;
    _data[counter] = ((_data[counter] as int?) ?? 0) + 1;
    await _save();
  }
}
