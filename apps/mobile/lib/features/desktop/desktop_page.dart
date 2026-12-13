import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../ui/common.dart';
import '../session/app_state.dart';

/// Posture-engine states reported by the desktop heartbeat (Decision.state).
String postureLabel(String state) => switch (state) {
      '' => '—',
      'tracking' => '坐姿良好',
      'deviating' => '检测到头肩偏离',
      'alert' => '已提醒调整姿态',
      'snoozed' => '提醒已暂缓',
      'holding' => '短暂遮挡，计时暂停',
      'partial' => '部分特征不可用',
      'calibrating' || 'learning' => '校准中',
      'ready' => '校准完成',
      'uncalibrated' || 'contrast_waiting' => '等待校准',
      'unavailable' => '暂无法判断',
      _ => state,
    };

/// 电脑概况: latest desktop heartbeat + today's summary from /state.
class DesktopPage extends StatelessWidget {
  const DesktopPage({super.key});

  @override
  Widget build(BuildContext context) {
    final app = context.watch<AppState>();
    final s = app.state;
    if (!app.signedIn || s == null) {
      return PageBody(title: '电脑概况', children: [
        Panel(child: Muted(app.signedIn ? '等待同步。' : '登录后查看电脑概况。', size: 16, color: Palette.ink)),
      ]);
    }
    final d = s.desktop;
    final t = s.today;
    final quiet = app.quietUntil;
    final stale = !app.online && app.lastSync != null ? '（上次同步 ${formatLocalTime(app.lastSync!)}）' : '';
    final lines = <String>[
      if (d == null) '还没有电脑连接到这个账号。'
      else ...[
        '${d.deviceName} · ${d.online ? '在线' : '离线（最后心跳 ${formatLocalTime(d.reportedAt, withDate: true)}）'}',
        '坐姿守护 ${d.guarding ? '进行中' : '未开启'}  ·  ${d.calibrated ? '已校准' : '未校准'}',
        if (d.guarding) '当前状态 ${postureLabel(d.postureState)}',
        if (quiet != null) '免打扰至 ${formatLocalTime(quiet)}',
      ],
    ];
    return PageBody(title: '电脑概况', children: [
      Panel(
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Heading('电脑状态$stale'),
          for (final l in lines) Muted(l, size: 15, color: Palette.ink, height: 1.5),
        ]),
      ),
      Panel(
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Heading('${t.day} · 今日汇总'),
          Muted('观察 ${t.sessions} 次  ·  坐姿提醒 ${t.alerts} 次', size: 15, color: Palette.ink, height: 1.5),
          Muted('有效观察 ${formatDuration(t.validSeconds)}  ·  偏离 ${formatDuration(t.deviationSeconds)}',
              size: 15, color: Palette.ink, height: 1.5),
          Muted('喝水确认 ${t.waterConfirmations} 次  ·  起身活动 ${t.moveConfirmations} 次',
              size: 15, color: Palette.ink, height: 1.5),
        ]),
      ),
    ]);
  }
}
