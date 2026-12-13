import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../ui/common.dart';
import '../session/app_state.dart';

/// AI 今日回顾: generated on the desktop (local Qwen), read-only here.
class ReviewPage extends StatelessWidget {
  const ReviewPage({super.key});

  @override
  Widget build(BuildContext context) {
    final app = context.watch<AppState>();
    final s = app.state;
    final review = s?.latestReview;
    if (review == null) {
      return PageBody(title: 'AI 今日回顾', children: [
        Panel(
          child: Muted(
            !app.signedIn
                ? '在「账号与连接」登录后，可以查看回顾。'
                : app.online
                    ? '请在电脑首页打开「AI 今日回顾」，点击「生成今日回顾」。'
                    : '连接服务器后同步今日回顾。',
            size: 15,
            color: Palette.ink,
          ),
        ),
      ]);
    }
    final isToday = review.day == s?.today.day;
    return PageBody(title: 'AI 今日回顾', children: [
      Panel(
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Muted('${isToday ? '今日' : review.day} · 生成于 ${formatLocalTime(review.generatedAt, withDate: !isToday)}',
              size: 13),
          if (!isToday) const Muted('今天的回顾还没有生成，以下是最近一次。', size: 13),
          const SizedBox(height: 6),
          const Heading('鼓励'),
          Muted(review.encouragement, size: 15, color: Palette.ink, height: 1.6),
          const SizedBox(height: 6),
          const Heading('建议'),
          Muted(review.suggestion, size: 15, color: Palette.ink, height: 1.6),
        ]),
      ),
    ]);
  }
}
