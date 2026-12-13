import 'dart:convert';

import 'package:shared_preferences/shared_preferences.dart';

import 'client.dart';
import 'models.dart';

/// Minimal async key-value interface so the queue can be tested without plugins.
abstract class KeyValueStore {
  Future<String?> getString(String key);
  Future<void> setString(String key, String value);
  Future<void> remove(String key);
  Future<Set<String>> keys(String prefix);
}

/// Backed by [SharedPreferencesAsync], which has no in-memory cache, so the UI
/// isolate sees jobs that the notification background isolate enqueued.
class PrefsKeyValueStore implements KeyValueStore {
  PrefsKeyValueStore([SharedPreferencesAsync? prefs]) : _prefs = prefs ?? SharedPreferencesAsync();
  final SharedPreferencesAsync _prefs;

  @override
  Future<String?> getString(String key) => _prefs.getString(key);
  @override
  Future<void> setString(String key, String value) => _prefs.setString(key, value);
  @override
  Future<void> remove(String key) => _prefs.remove(key);
  @override
  Future<Set<String>> keys(String prefix) async =>
      (await _prefs.getKeys()).where((k) => k.startsWith(prefix)).toSet();
}

class MemoryKeyValueStore implements KeyValueStore {
  final Map<String, String> data = {};
  @override
  Future<String?> getString(String key) async => data[key];
  @override
  Future<void> setString(String key, String value) async => data[key] = value;
  @override
  Future<void> remove(String key) async => data.remove(key);
  @override
  Future<Set<String>> keys(String prefix) async => data.keys.where((k) => k.startsWith(prefix)).toSet();
}

enum JobType { confirm, breakRecord }

/// One request waiting to reach the server. Each job lives under its own key
/// so two isolates never overwrite each other's list.
class QueuedJob {
  QueuedJob({
    required this.type,
    required this.id,
    required this.payload,
    required this.createdAt,
    this.raw,
  });

  final JobType type;

  /// Stored representation, used to avoid deleting a newer version of the same job.
  final String? raw;

  /// Idempotency key: confirmation id or break id.
  final String id;
  final Json payload;
  final DateTime createdAt;

  String get key => '${OfflineQueue.prefix}${type.name}.$id';

  ReminderKind? get kind => type == JobType.confirm ? ReminderKind.parse(payload['kind']) : null;
  ConfirmIn? get confirm => type == JobType.confirm ? ConfirmIn.fromJson(payload['body'] as Json) : null;

  /// For automatic motion confirmations: the user had already seen the move notification.
  bool get notifyMotion => payload['notify_motion'] == true;

  Json toJson() => {'type': type.name, 'id': id, 'payload': payload, 'created_at': formatTime(createdAt)};

  factory QueuedJob.fromJson(Json j, {String? raw}) => QueuedJob(
        type: JobType.values.byName(j['type'] as String),
        id: j['id'] as String,
        payload: j['payload'] as Json,
        createdAt: parseTime(j['created_at']),
        raw: raw,
      );
}

class ConfirmDelivery {
  ConfirmDelivery(this.job, this.result);
  final QueuedJob job;
  final ConfirmOut result;
}

class FlushResult {
  final List<ConfirmDelivery> confirmations = [];
  final List<QueuedJob> dropped = [];
  int sent = 0;
  int remaining = 0;
  Object? stoppedBy;
}

/// Persistent outbox for confirmations and break records.
///
/// Delivery is at-least-once; the server de-duplicates by the client UUID.
class OfflineQueue {
  OfflineQueue(this.store);

  static const prefix = 'sitwell.queue.';
  final KeyValueStore store;
  Future<FlushResult>? _flushing;

  Future<void> enqueueConfirm(ReminderKind kind, ConfirmIn body, {bool notifyMotion = false}) => _put(QueuedJob(
        type: JobType.confirm,
        id: body.id,
        payload: {'kind': kind.wire, 'body': body.toJson(), 'notify_motion': notifyMotion},
        createdAt: DateTime.now().toUtc(),
      ));

  /// A later version of the same break (e.g. with feedback) replaces the earlier one.
  Future<void> enqueueBreak(BreakIn body) => _put(QueuedJob(
        type: JobType.breakRecord,
        id: body.id,
        payload: body.toJson(),
        createdAt: DateTime.now().toUtc(),
      ));

  Future<void> _put(QueuedJob job) => store.setString(job.key, jsonEncode(job.toJson()));

  Future<List<QueuedJob>> jobs() async {
    final result = <QueuedJob>[];
    for (final key in await store.keys(prefix)) {
      final raw = await store.getString(key);
      if (raw == null) continue;
      try {
        result.add(QueuedJob.fromJson(jsonDecode(raw) as Json, raw: raw));
      } catch (_) {
        await store.remove(key); // corrupt entry: never retry forever
      }
    }
    result.sort((a, b) => a.createdAt.compareTo(b.createdAt));
    return result;
  }

  /// Kinds that have a real (non-test) confirmation waiting to be delivered.
  Future<Set<ReminderKind>> pendingConfirmKinds({bool includeTest = false}) async => {
        for (final job in await jobs())
          if (job.type == JobType.confirm && (includeTest || !(job.confirm?.test ?? false))) job.kind!,
      };

  Future<void> _removeIfUnchanged(QueuedJob job) async {
    if (job.raw != null && await store.getString(job.key) != job.raw) return;
    await store.remove(job.key);
  }

  Future<void> clear() async {
    for (final key in await store.keys(prefix)) {
      await store.remove(key);
    }
  }

  /// Sends jobs oldest first. Stops at the first transient failure (offline,
  /// 5xx, auth) so ordering is preserved; drops jobs the server rejects with a
  /// non-auth 4xx because they can never succeed.
  Future<FlushResult> flush(ApiClient api, {bool allowRefresh = true}) {
    return _flushing ??= _flush(api, allowRefresh).whenComplete(() => _flushing = null);
  }

  Future<FlushResult> _flush(ApiClient api, bool allowRefresh) async {
    final result = FlushResult();
    final pending = await jobs();
    for (var i = 0; i < pending.length; i++) {
      final job = pending[i];
      try {
        switch (job.type) {
          case JobType.confirm:
            final out = await api.confirm(job.kind!, job.confirm!, allowRefresh: allowRefresh);
            result.confirmations.add(ConfirmDelivery(job, out));
          case JobType.breakRecord:
            await api.putBreak(BreakIn.fromJson(job.payload), allowRefresh: allowRefresh);
        }
        await _removeIfUnchanged(job);
        result.sent++;
      } on ApiException catch (e) {
        if (e.isUnauthorized || !e.isClientError) {
          result.stoppedBy = e;
          result.remaining = pending.length - i;
          return result;
        }
        await _removeIfUnchanged(job);
        result.dropped.add(job);
      } catch (e) {
        // NetworkException, NotSignedInException, ...
        result.stoppedBy = e;
        result.remaining = pending.length - i;
        return result;
      }
    }
    return result;
  }
}
