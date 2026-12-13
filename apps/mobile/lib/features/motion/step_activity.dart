/// Port of StepActivity.java: recognizes a short walk from step sensor
/// samples, at most once per continuous bout and once per watched reminder
/// period. Timestamps are sensor nanoseconds (elapsedRealtimeNanos domain).
library;

class StepDelta {
  const StepDelta(this.count, this.from, this.at);
  final int count;
  final int from;
  final int at;
}

class StepActivity {
  static const walkSteps = 10;
  static const second = 1000000000;
  static const maxStepGap = 20 * second;

  int _previousCounter = -1;
  int _previousSample = 0;
  String _watched = '';
  int _watchStarted = 0, _walkStarted = 0, _lastStep = 0;
  int _confirmedStep = 0;
  int _walkSteps = 0;

  String get watched => _watched;

  /// TYPE_STEP_COUNTER sample (cumulative since boot). The first sample only
  /// sets a baseline; counter resets and stale timestamps yield nothing.
  StepDelta? counter(int total, int at) {
    if (total < 0 || (_previousCounter >= 0 && at <= _previousSample)) return null;
    final old = _previousCounter;
    final from = _previousSample;
    _previousCounter = total;
    _previousSample = at;
    if (old < 0 || total <= old) return null;
    return StepDelta(total - old, from, at);
  }

  /// TYPE_STEP_DETECTOR sample: one step.
  StepDelta? detector(int at) {
    if (at <= _previousSample) return null;
    _previousSample = at;
    return StepDelta(1, at, at);
  }

  void resetSensor() {
    _previousCounter = -1;
    _previousSample = 0;
    watch('', 0);
  }

  /// Start watching a reminder period; a new [id] starts from zero steps.
  void watch(String id, int now) {
    if (_watched == id) return;
    _watched = id;
    _watchStarted = now;
    _walkStarted = _lastStep = 0;
    _walkSteps = 0;
  }

  int progress() => _walkSteps < walkSteps ? _walkSteps : walkSteps;

  bool observeWalk(StepDelta? delta) {
    if (_watched.isEmpty ||
        delta == null ||
        delta.count <= 0 ||
        delta.at <= _watchStarted ||
        delta.from < _watchStarted ||
        delta.at <= _lastStep) {
      return false;
    }
    // A walk that already confirmed one period cannot confirm the next one.
    if (_confirmedStep != 0 && delta.from - _confirmedStep <= maxStepGap) {
      _confirmedStep = delta.at;
      return false;
    }
    if (_lastStep == 0 || delta.at - _lastStep > maxStepGap) {
      _walkSteps = 0;
      _walkStarted = delta.from;
    }
    _lastStep = delta.at;
    _walkSteps += delta.count;
    final accepted = _walkSteps >= walkSteps && delta.at - _walkStarted >= 2 * second;
    if (accepted) _confirmedStep = delta.at;
    return accepted;
  }
}
