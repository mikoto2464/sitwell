// Port of android/tests/org/sitwell/companion/StepActivityTest.java.
import 'package:flutter_test/flutter_test.dart';
import 'package:sitwell_mobile/features/motion/step_activity.dart';

const sec = 1000000000;

void main() {
  test('counter deltas, resets and stale samples', () {
    final steps = StepActivity();
    expect(steps.counter(4500, sec), isNull, reason: 'First sample sets a baseline, not a daily total');
    expect(steps.counter(4503, 2 * sec)!.count, 3, reason: 'Counter yields only the new steps');
    expect(steps.counter(4504, 2 * sec), isNull, reason: 'Ignore repeated sensor timestamps');
    expect(steps.counter(4, 3 * sec), isNull, reason: 'Counter reset does not create steps');
    expect(steps.counter(6, 4 * sec)!.count, 2, reason: 'After reset, count against the new baseline');
    steps.resetSensor();
    expect(steps.counter(5300, 5 * sec), isNull, reason: 'Do not count steps while tracking was stopped');

    steps.watch('reminder-a', 6 * sec);
    expect(steps.observeWalk(steps.counter(5312, 7 * sec)), isFalse, reason: 'Ignore a batch spanning the reminder');
    expect(steps.observeWalk(steps.counter(5316, 9 * sec)), isFalse, reason: 'Four steps are not enough');
    steps.watch('reminder-a', 9 * sec);
    expect(steps.observeWalk(steps.counter(5322, 12 * sec)), isTrue, reason: 'Ten post-reminder steps confirm');
    expect(steps.observeWalk(steps.counter(5332, 16 * sec)), isFalse, reason: 'Only confirm once per reminder');
    steps.watch('new-countdown', 17 * sec);
    expect(steps.observeWalk(steps.counter(5342, 20 * sec)), isFalse,
        reason: 'Ignore batches spanning the new countdown');
    expect(steps.observeWalk(steps.counter(5352, 24 * sec)), isFalse,
        reason: 'A continuous walk cannot reset the next countdown');
    expect(steps.observeWalk(steps.detector(47 * sec)), isFalse, reason: 'A new walk starts after a pause');
    expect(steps.progress(), 1, reason: 'Earlier steps do not carry over to the new walk');
  });

  test('step detector fallback, pauses and new reminders', () {
    final steps = StepActivity();
    steps.watch('reminder-b', sec);
    for (var i = 1; i <= 9; i++) {
      expect(steps.observeWalk(steps.detector(sec + i * 300000000)), isFalse, reason: 'Wait for ten steps');
    }
    expect(steps.observeWalk(steps.detector(30 * sec)), isFalse, reason: 'A long pause resets the walk');
    expect(steps.progress(), 1, reason: 'Start a fresh walk after the pause');
    for (var i = 1; i <= 8; i++) {
      expect(steps.observeWalk(steps.detector(30 * sec + i * 300000000)), isFalse,
          reason: 'Wait for ten continuous steps');
    }
    expect(steps.observeWalk(steps.detector(30 * sec + 9 * 300000000)), isTrue,
        reason: 'Step detector fallback confirms');
    steps.watch('reminder-c', 34 * sec);
    expect(steps.progress(), 0, reason: 'New reminders start at zero');
  });
}
