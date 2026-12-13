import 'package:flutter/material.dart';
import 'package:permission_handler/permission_handler.dart';
import 'package:provider/provider.dart';

import '../../ui/common.dart';
import '../session/app_state.dart';

class PermissionsPage extends StatelessWidget {
  const PermissionsPage({super.key});

  @override
  Widget build(BuildContext context) {
    final app = context.watch<AppState>();
    final motionOn = app.movement.trackingEnabled && app.motionPermission;
    return PageBody(title: '权限设置', children: [
      Panel(
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Muted('系统通知 ${app.notificationsAllowed ? '已开启' : '未开启'}', size: 15, color: Palette.ink, height: 1.5),
          Muted('准时提醒（闹钟与提醒） ${app.exactAlarms ? '已允许' : '未允许，提醒可能稍有延迟'}',
              size: 15, color: Palette.ink, height: 1.5),
          Muted('相机 ${app.cameraPermission ? '已授权' : '未授权'}', size: 15, color: Palette.ink, height: 1.5),
          Muted('走动识别 ${!app.hasStepSensor ? '传感器不可用' : motionOn ? '已开启' : '已关闭'}',
              size: 15, color: Palette.ink, height: 1.5),
        ]),
      ),
      OutlinedButton(
        onPressed: () async {
          await app.requestNotifications();
          if (!app.notificationsAllowed) await openAppSettings();
        },
        child: const Text('授权或管理通知'),
      ),
      const SizedBox(height: 8),
      if (!app.exactAlarms) ...[
        OutlinedButton(onPressed: app.requestExactAlarms, child: const Text('允许准时提醒')),
        const SizedBox(height: 8),
      ],
      _Toggle(
        title: '到点发送提醒通知',
        subtitle: '关闭后只在打开坐伴时显示倒计时',
        value: app.remindersEnabled,
        onChanged: app.setRemindersEnabled,
      ),
      _Toggle(
        title: motionOn ? '走动识别（已开启）' : '走动识别（已关闭）',
        subtitle: '使用计步传感器，仅在坐伴处于前台时识别',
        value: motionOn,
        onChanged: app.hasStepSensor ? app.setTracking : null,
      ),
      _Toggle(
        title: '走动后自动确认起身提醒',
        value: app.movement.autoEnabled,
        onChanged: motionOn ? app.setAutoConfirm : null,
      ),
      const SizedBox(height: 8),
      OutlinedButton(onPressed: openAppSettings, child: const Text('管理系统应用权限')),
    ]);
  }
}

class _Toggle extends StatelessWidget {
  const _Toggle({required this.title, this.subtitle, required this.value, required this.onChanged});
  final String title;
  final String? subtitle;
  final bool value;
  final ValueChanged<bool>? onChanged;

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.only(bottom: 8),
        child: Material(
          color: Colors.white,
          shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(11), side: const BorderSide(color: Palette.line)),
          child: SwitchListTile(
            title: Text(title, style: const TextStyle(fontSize: 15, color: Palette.ink)),
            subtitle: subtitle == null ? null : Text(subtitle!, style: const TextStyle(fontSize: 12)),
            value: value,
            onChanged: onChanged,
          ),
        ),
      );
}
