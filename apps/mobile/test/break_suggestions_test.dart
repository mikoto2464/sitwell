// Port of android/tests/org/sitwell/companion/BreakSuggestionsTest.java plus journal tests.
import 'package:flutter_test/flutter_test.dart';
import 'package:sitwell_mobile/api/models.dart';
import 'package:sitwell_mobile/api/offline_queue.dart';
import 'package:sitwell_mobile/features/breaks/break_journal.dart';
import 'package:sitwell_mobile/features/breaks/break_suggestions.dart';

History none(Mood m, BreakOption o) => History.none;

void main() {
  group('rankBreaks', () {
    test('time limits', () {
      final shortBreak = rankBreaks(Mood.ok, Interest.observe, 2, none);
      expect(shortBreak, hasLength(2), reason: 'Offer two choices even with only two minutes available');
      for (final pick in shortBreak) {
        expect(pick.option.minutes, lessThanOrEqualTo(2), reason: 'Never offer a longer break than requested');
      }
      expect(rankBreaks(Mood.ok, Interest.observe, 3, none).first.option, BreakOption.light,
          reason: 'Interest and time make the photography option available');
    });

    test('check-in and feedback', () {
      expect(rankBreaks(Mood.tired, Interest.walk, 3, none).first.option, BreakOption.stretch,
          reason: 'The first suggestion considers the current check-in');
      final afterBad = rankBreaks(Mood.tired, Interest.walk, 3,
          (m, o) => m == Mood.tired && o == BreakOption.stretch ? const History(1, -1) : History.none);
      expect(afterBad.first.option, BreakOption.walk, reason: 'Negative feedback changes the next recommendation');
      final afterGood = rankBreaks(Mood.restless, Interest.observe, 2,
          (m, o) => m == Mood.restless && o == BreakOption.music ? const History(1, 1) : History.none);
      expect(afterGood.first.option, BreakOption.music);
      expect(afterGood.first.reason, contains('体验较好'), reason: 'Positive feedback raises rank and explains it');
    });

    test('ties keep declaration order (Java stable sort)', () {
      final picks = rankBreaks(Mood.ok, Interest.observe, 2, none);
      expect(picks.map((p) => p.option), [BreakOption.walk, BreakOption.quiet]);
    });

    test('experience rounds half up like Math.round(float)', () {
      // 4 * -3 / (7 + 1) = -1.5 → Java rounds to -1 (Dart round() would give -2).
      final picks = rankBreaks(Mood.tired, Interest.walk, 3,
          (m, o) => o == BreakOption.stretch ? const History(7, -3) : History.none);
      final stretch = picks.firstWhere((p) => p.option == BreakOption.stretch);
      expect(stretch.score, 5 + 3 - 1);
    });
  });

  group('BreakJournal', () {
    late DateTime now;
    late BreakJournal journal;
    setUp(() async {
      now = DateTime(2026, 12, 13, 10);
      journal = BreakJournal(MemoryKeyValueStore(), clock: () => now);
      await journal.load();
    });

    test('start, countdown, feedback history and wire record', () async {
      expect(journal.hasRecords(), isFalse);
      final session = await journal.start(BreakOption.light, Mood.ok, Interest.observe, 3);
      expect(journal.session()!.id, session.id);
      expect(session.remaining(now), const Duration(minutes: 3));
      expect(await journal.record(session, 1), isFalse, reason: 'Cannot rate a break that is still running');
      now = now.add(const Duration(minutes: 3));
      expect(await journal.record(session, 1), isTrue);
      expect(journal.session(), isNull);
      expect(journal.lookup(Mood.ok, BreakOption.light).attempts, 1);
      expect(journal.lookup(Mood.ok, BreakOption.light).total, 1);
      expect(journal.lastActivity(), BreakOption.light.title);
      expect(journal.interest(), Interest.observe);
      expect(journal.minutes(), 3);

      final wire = session.toBreakIn(feedbackValue: -1, feedbackAt: now);
      expect(wire.activityId, 'light');
      expect(wire.mood, 'ok');
      expect(wire.interests, ['observe']);
      expect(wire.minutes, 3);
      expect(wire.feedback, BreakFeedback.tired);
    });

    test('state survives reload; clock jumping back discards the session; clear', () async {
      final store = MemoryKeyValueStore();
      journal = BreakJournal(store, clock: () => now);
      await journal.start(BreakOption.walk, Mood.restless, Interest.walk, 2);
      final reloaded = BreakJournal(store, clock: () => now);
      await reloaded.load();
      expect(reloaded.session()?.option, BreakOption.walk);
      now = now.subtract(const Duration(hours: 1));
      expect(reloaded.session(), isNull);
      await reloaded.clear();
      expect(reloaded.hasRecords(), isFalse);
      expect(store.data, isEmpty);
    });
  });
}
