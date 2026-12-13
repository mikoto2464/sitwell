package org.sitwell.companion;

final class StepActivityTest {
    private static final long SEC = 1_000_000_000L;

    private static void require(boolean condition, String message) {
        if (!condition) throw new AssertionError(message);
    }

    public static void main(String[] args) {
        StepActivity steps = new StepActivity();
        require(steps.counter(4500, SEC) == null, "First sample sets a baseline, not a daily total");
        require(steps.counter(4503, 2*SEC).count == 3, "Counter yields only the new steps");
        require(steps.counter(4504, 2*SEC) == null, "Ignore repeated sensor timestamps");
        require(steps.counter(4, 3*SEC) == null, "Counter reset does not create steps");
        require(steps.counter(6, 4*SEC).count == 2, "After reset, count against the new baseline");
        steps.resetSensor();
        require(steps.counter(5300, 5*SEC) == null, "Do not count steps while tracking was stopped");

        steps.watch("reminder-a", 6*SEC);
        require(!steps.observeWalk(steps.counter(5312, 7*SEC)), "Ignore a batch spanning the reminder");
        require(!steps.observeWalk(steps.counter(5316, 9*SEC)), "Four steps are not enough");
        steps.watch("reminder-a", 9*SEC);
        require(steps.observeWalk(steps.counter(5322, 12*SEC)), "Ten post-reminder steps confirm");
        require(!steps.observeWalk(steps.counter(5332, 16*SEC)), "Only confirm once per reminder");
        steps.watch("new-countdown", 17*SEC);
        require(!steps.observeWalk(steps.counter(5342, 20*SEC)), "Ignore batches spanning the new countdown");
        require(!steps.observeWalk(steps.counter(5352, 24*SEC)), "A continuous walk cannot reset the next countdown");
        require(!steps.observeWalk(steps.detector(47*SEC)), "A new walk starts after a pause");
        require(steps.progress() == 1, "Earlier steps do not carry over to the new walk");

        steps = new StepActivity();
        steps.watch("reminder-b", SEC);
        for (int i = 1; i <= 9; i++) {
            require(!steps.observeWalk(steps.detector(SEC + i*300_000_000L)), "Wait for ten steps");
        }
        require(!steps.observeWalk(steps.detector(30*SEC)), "A long pause resets the walk");
        require(steps.progress() == 1, "Start a fresh walk after the pause");
        for (int i = 1; i <= 8; i++) {
            require(!steps.observeWalk(steps.detector(30*SEC + i*300_000_000L)), "Wait for ten continuous steps");
        }
        require(steps.observeWalk(steps.detector(30*SEC + 9*300_000_000L)), "Step detector fallback confirms");
        steps.watch("reminder-c", 34*SEC);
        require(steps.progress() == 0, "New reminders start at zero");
        System.out.println("StepActivity: delta, reset, stale samples, new walks and deduplication passed");
    }
}
