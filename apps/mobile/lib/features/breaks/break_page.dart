import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../ui/common.dart';
import '../reminders/countdown.dart';
import '../session/app_state.dart';
import 'break_journal.dart';
import 'break_suggestions.dart';

/// 学习间歇: check-in → two suggestions → guided countdown → feedback.
class BreakPage extends StatefulWidget {
  const BreakPage({super.key});

  @override
  State<BreakPage> createState() => _BreakPageState();
}

class _BreakPageState extends State<BreakPage> {
  late final BreakJournal _journal = context.read<AppState>().breaks;
  Mood _mood = Mood.ok;
  late Interest _interest = _journal.interest();
  late int _minutes = _journal.minutes();
  bool _showOptions = false;

  Future<void> _start(BreakOption option) async {
    if (_journal.session() != null) return;
    await _journal.start(option, _mood, _interest, _minutes);
    if (mounted) setState(() => _showOptions = false);
  }

  Future<void> _feedback(BreakSession session, int? value) async {
    final app = context.read<AppState>();
    if (value == null) {
      // 跳过反馈: keep the record without feedback.
      await _journal.discard();
      await app.syncBreak(session.toBreakIn());
    } else if (await _journal.record(session, value)) {
      await app.syncBreak(session.toBreakIn(feedbackValue: value, feedbackAt: DateTime.now()));
    }
    if (mounted) setState(() {});
  }

  Future<void> _end() async {
    await _journal.discard();
    if (mounted) setState(() {});
  }

  @override
  Widget build(BuildContext context) {
    final session = _journal.session();
    return PageBody(
      title: '学习间歇',
      children: session != null
          ? [_session(session)]
          : _showOptions
              ? _options()
              : _checkIn(),
    );
  }

  List<Widget> _checkIn() {
    final lastTime = _journal.lastTime();
    return [
      Panel(
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          _choice<Mood>('现在感觉怎么样？', Mood.values, _mood, (m) => m.label, (v) => setState(() => _mood = v)),
          _choice<Interest>('这次想试哪一类？', Interest.values, _interest, (i) => i.label,
              (v) => setState(() => _interest = v)),
          _choice<int>('有多少空闲时间？', const [2, 3], _minutes, (m) => '$m 分钟', (v) => setState(() => _minutes = v)),
          const SizedBox(height: 8),
          FilledButton(onPressed: () => setState(() => _showOptions = true), child: const Text('查看休息建议')),
        ]),
      ),
      if (_journal.lastActivity().isNotEmpty && lastTime != null)
        Muted('上次体验  ${_journal.lastActivity()} · ${feedbackLabel(_journal.lastValue())}\n'
            '${formatLocalTime(lastTime, withDate: true)}'),
      if (_journal.hasRecords())
        OutlinedButton(
          onPressed: () async {
            final ok = await showDialog<bool>(
              context: context,
              builder: (context) => AlertDialog(
                title: const Text('清除休息记录和偏好？'),
                content: const Text('只清除本机记录；已同步到服务器的休息记录不受影响。'),
                actions: [
                  TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('取消')),
                  TextButton(onPressed: () => Navigator.pop(context, true), child: const Text('清除')),
                ],
              ),
            );
            if (ok != true) return;
            await _journal.clear();
            setState(() {
              _interest = _journal.interest();
              _mood = Mood.ok;
              _minutes = _journal.minutes();
            });
          },
          child: const Text('清除休息记录和偏好'),
        ),
    ];
  }

  Widget _choice<T>(String caption, List<T> values, T selected, String Function(T) label, ValueChanged<T> onChanged) {
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Heading(caption, size: 15),
      Wrap(spacing: 8, runSpacing: 4, children: [
        for (final v in values)
          ChoiceChip(label: Text(label(v)), selected: v == selected, onSelected: (_) => onChanged(v)),
      ]),
      const SizedBox(height: 6),
    ]);
  }

  List<Widget> _options() {
    final picks = rankBreaks(_mood, _interest, _minutes, _journal.lookup);
    return [
      for (final pick in picks)
        Panel(
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Heading('${pick.option.title} · ${pick.option.minutes} 分钟', size: 18),
            Muted(pick.reason, color: Palette.accent),
            Muted(pick.option.guide, size: 15),
            const SizedBox(height: 4),
            FilledButton(onPressed: () => _start(pick.option), child: const Text('开始这项活动')),
          ]),
        ),
      OutlinedButton(
        onPressed: () => setState(() => _showOptions = false),
        child: const Text('修改感受、兴趣或时间'),
      ),
    ];
  }

  Widget _session(BreakSession session) {
    return Panel(
      color: Palette.move,
      child: Ticking(builder: (context) {
        final left = session.remaining(_journal.now());
        if (left == Duration.zero) {
          return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Heading(session.option.title, size: 20),
            const Heading('做完后，你现在感觉怎么样？'),
            for (final score in const [1, 0, -1]) ...[
              const SizedBox(height: 8),
              score == 1
                  ? FilledButton(onPressed: () => _feedback(session, score), child: Text(feedbackLabel(score)))
                  : OutlinedButton(onPressed: () => _feedback(session, score), child: Text(feedbackLabel(score))),
            ],
            const SizedBox(height: 8),
            OutlinedButton(onPressed: () => _feedback(session, null), child: const Text('跳过反馈')),
          ]);
        }
        final seconds = (left.inMilliseconds + 999) ~/ 1000;
        return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Heading(session.option.title, size: 20),
          Text(formatClock(Duration(seconds: seconds)),
              style: const TextStyle(fontSize: 34, fontWeight: FontWeight.bold, color: Palette.ink)),
          Muted(session.option.guide, size: 16, color: Palette.ink),
          const SizedBox(height: 8),
          OutlinedButton(onPressed: _end, child: const Text('结束这次休息')),
        ]);
      }),
    );
  }
}
