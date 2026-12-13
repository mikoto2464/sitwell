/// Port of android/src/org/sitwell/companion/BreakSuggestions.java: local
/// ranking from the user's check-in, interests, time and past choices.
library;

enum Mood {
  tired('有点累'),
  restless('有点烦'),
  ok('还好');

  const Mood(this.label);
  final String label;
}

enum Interest {
  walk('走动'),
  music('音乐'),
  observe('观察与摄影'),
  quiet('安静放松');

  const Interest(this.label);
  final String label;
}

enum BreakOption {
  walk('走一小圈', Interest.walk, 2, Mood.restless, '在安全、熟悉的地方慢慢走一圈。留意脚步，时间到后回到座位。'),
  quiet('给眼睛放个假', Interest.quiet, 2, Mood.tired, '放下手机，看看远处，松一松肩膀。按自己舒服的节奏呼吸。'),
  music('听听周围的节奏', Interest.music, 2, Mood.restless, '留意周围的声音，选一种声音听一会儿。也可以在心里回想一段喜欢的旋律。'),
  light('寻找一处光影', Interest.observe, 3, Mood.ok, '在附近找一处吸引你的光影或颜色。看看它的变化，愿意的话拍一张留作记录。'),
  stretch('活动一下肩背', Interest.walk, 3, Mood.tired, '如果方便，站起来轻轻转动肩膀。动作以舒服为准，随时可以停下。');

  const BreakOption(this.title, this.interest, this.minutes, this.fit, this.guide);
  final String title;
  final Interest interest;
  final int minutes;
  final Mood fit;
  final String guide;
}

class History {
  const History(this.attempts, this.total);
  static const none = History(0, 0);

  final int attempts;

  /// Sum of feedback values: +1 更轻松, 0 差不多, -1 更累.
  final int total;
}

typedef FeedbackLookup = History Function(Mood mood, BreakOption option);

class Pick {
  const Pick(this.option, this.score, this.reason);
  final BreakOption option;
  final int score;
  final String reason;
}

/// Java's Math.round(float): round half up.
int _javaRound(double value) => (value + 0.5).floor();

/// Top two activities that fit in [minutes], scored by interest match (+5),
/// mood fit (+3), past feedback in the same mood (±4 scaled) and an
/// exploration bonus (+1) for never-tried options. Ties keep declaration order.
List<Pick> rankBreaks(Mood mood, Interest interest, int minutes, FeedbackLookup feedback) {
  final results = <Pick>[];
  for (final option in BreakOption.values) {
    if (option.minutes > minutes) continue;
    final previous = feedback(mood, option);
    final experience = _javaRound(4 * previous.total / (previous.attempts + 1));
    final score = (option.interest == interest ? 5 : 0) +
        (option.fit == mood ? 3 : 0) +
        experience +
        (previous.attempts == 0 ? 1 : 0);
    final reason = previous.total > 0
        ? '你在类似状态下尝试过，体验较好'
        : option.interest == interest
            ? '符合你选的兴趣'
            : option.fit == mood
                ? '适合你刚才选择的状态'
                : previous.attempts == 0
                    ? '一个你还没试过的小活动'
                    : '符合这次可用的时间';
    results.add(Pick(option, score, reason));
  }
  // Stable descending sort (Dart's List.sort is not guaranteed stable).
  final indexed = results.asMap().entries.toList()
    ..sort((a, b) {
      final byScore = b.value.score.compareTo(a.value.score);
      return byScore != 0 ? byScore : a.key.compareTo(b.key);
    });
  return [for (final e in indexed.take(2)) e.value];
}

String feedbackLabel(int score) => score > 0 ? '更轻松' : score < 0 ? '更累' : '差不多';
