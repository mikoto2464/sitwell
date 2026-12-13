import 'dart:async';

import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import 'features/breaks/break_page.dart';
import 'features/home/home_page.dart';
import 'features/reminders/health_page.dart';
import 'features/session/app_state.dart';
import 'services/notifications.dart';
import 'ui/common.dart';

final navigatorKey = GlobalKey<NavigatorState>();

class SitWellApp extends StatefulWidget {
  const SitWellApp({super.key, required this.state, this.launchTarget});
  final AppState state;
  final NotificationTarget? launchTarget;

  @override
  State<SitWellApp> createState() => _SitWellAppState();
}

class _SitWellAppState extends State<SitWellApp> {
  StreamSubscription<NotificationTarget>? _targets;

  @override
  void initState() {
    super.initState();
    _targets = widget.state.notifications.targets.listen(_open);
    final launch = widget.launchTarget;
    if (launch != null) WidgetsBinding.instance.addPostFrameCallback((_) => _open(launch));
  }

  @override
  void dispose() {
    _targets?.cancel();
    super.dispose();
  }

  /// Notification tap → 健康提醒; "选一项休息" → 学习间歇 (back returns to 健康提醒).
  void _open(NotificationTarget target) {
    final nav = navigatorKey.currentState;
    if (nav == null) return;
    nav.popUntil((route) => route.isFirst);
    nav.push(SitWellRoute<void>((_) => const HealthPage()));
    if (target == NotificationTarget.breaks) nav.push(SitWellRoute<void>((_) => const BreakPage()));
  }

  @override
  Widget build(BuildContext context) {
    return ChangeNotifierProvider<AppState>.value(
      value: widget.state,
      child: MaterialApp(
        title: '坐伴',
        navigatorKey: navigatorKey,
        debugShowCheckedModeBanner: false,
        theme: buildTheme(),
        locale: const Locale('zh', 'CN'),
        home: const HomePage(),
      ),
    );
  }
}
