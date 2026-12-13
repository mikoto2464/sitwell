package org.sitwell.companion;

/** Recognizes a short walk from sensor deltas, once per continuous bout. */
final class StepActivity {
    static final int WALK_STEPS = 10;
    private static final long SECOND = 1_000_000_000L;
    private static final long MAX_STEP_GAP = 20 * SECOND;

    private long previousCounter = -1;
    private long previousSample;
    private String watched = "";
    private long watchStarted, walkStarted, lastStep;
    private long confirmedStep;
    private int walkSteps;

    static final class Delta {
        final int count;
        final long from, at;
        Delta(int count, long from, long at) {
            this.count = count;
            this.from = from;
            this.at = at;
        }
    }

    Delta counter(long total, long at) {
        if (total < 0 || (previousCounter >= 0 && at <= previousSample)) return null;
        long old = previousCounter;
        long from = previousSample;
        previousCounter = total;
        previousSample = at;
        if (old < 0 || total <= old) return null;
        return new Delta((int) Math.min(Integer.MAX_VALUE, total-old), from, at);
    }

    Delta detector(long at) {
        if (at <= previousSample) return null;
        previousSample = at;
        return new Delta(1, at, at);
    }

    void resetSensor() {
        previousCounter = -1;
        previousSample = 0;
        watch("", 0);
    }

    void watch(String id, long now) {
        if (watched.equals(id)) return;
        watched = id;
        watchStarted = now;
        walkStarted = lastStep = 0;
        walkSteps = 0;
    }

    int progress() { return Math.min(WALK_STEPS, walkSteps); }

    boolean observeWalk(Delta delta) {
        if (watched.isEmpty() || delta == null || delta.count <= 0
                || delta.at <= watchStarted || delta.from < watchStarted || delta.at <= lastStep) return false;
        if (confirmedStep != 0 && delta.from - confirmedStep <= MAX_STEP_GAP) {
            confirmedStep = delta.at;
            return false;
        }
        if (lastStep == 0 || delta.at - lastStep > MAX_STEP_GAP) {
            walkSteps = 0;
            walkStarted = delta.from;
        }
        lastStep = delta.at;
        walkSteps = (int) Math.min(Integer.MAX_VALUE, (long) walkSteps + delta.count);
        boolean accepted = walkSteps >= WALK_STEPS && delta.at - walkStarted >= 2 * SECOND;
        if (accepted) confirmedStep = delta.at;
        return accepted;
    }
}
