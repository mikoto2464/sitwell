import 'package:flutter/material.dart';

import 'api/client.dart';
import 'api/offline_queue.dart';
import 'api/token_store.dart';
import 'app.dart';
import 'features/breaks/break_journal.dart';
import 'features/motion/movement_journal.dart';
import 'features/session/app_state.dart';
import 'services/motion_service.dart';
import 'services/notifications.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  final store = PrefsKeyValueStore();
  final notifications = NotificationService(store: store);
  final launchTarget = await notifications.init();
  final state = AppState(
    api: ApiClient(SecureTokenStore()),
    queue: OfflineQueue(store),
    notifications: notifications,
    motion: MotionService(),
    movement: MovementJournal(store),
    breaks: BreakJournal(store),
    store: store,
  );
  await state.init();
  runApp(SitWellApp(state: state, launchTarget: launchTarget));
}
