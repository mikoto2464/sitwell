import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../ui/common.dart';
import '../session/app_state.dart';

/// 活动记录: move confirmations made on this phone over the last 7 days.
class ActivityPage extends StatelessWidget {
  const ActivityPage({super.key});

  @override
  Widget build(BuildContext context) {
    final journal = context.watch<AppState>().movement;
    return PageBody(title: '活动记录', children: [
      Panel(
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          const Heading('近 7 天'),
          for (var day = 0; day < 7; day++)
            Builder(builder: (context) {
              final date = journal.dayAgo(day);
              return Muted(
                '${date.substring(5)}    自动 ${journal.automatic(date)} 次  ·  手动 ${journal.manual(date)} 次',
                size: 15,
                height: 1.6,
              );
            }),
        ]),
      ),
      const Muted('只统计这台手机上被服务器接受的起身确认。', size: 13),
    ]);
  }
}
