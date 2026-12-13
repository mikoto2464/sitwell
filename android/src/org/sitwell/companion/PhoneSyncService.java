package org.sitwell.companion;

import android.Manifest;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.content.pm.ServiceInfo;
import android.hardware.Sensor;
import android.hardware.SensorEvent;
import android.hardware.SensorEventListener;
import android.hardware.SensorManager;
import android.os.Build;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.SystemClock;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.TimeUnit;
import org.json.JSONObject;

/** Owns the local desktop connection while the phone UI is open or in the background. */
public final class PhoneSyncService extends Service implements SensorEventListener {
    static final String[] SLOTS = {"water", "move", "demo"};
    static final String OPEN_REMINDERS = "org.sitwell.companion.OPEN_REMINDERS";
    private static final String CONFIRM = "org.sitwell.companion.CONFIRM";
    private static final String CONNECTION_CHANNEL = "sitwell_connection";
    private static final String REMINDER_CHANNEL = "sitwell_health";
    private static final Object QUEUE = new Object();
    private static volatile Snapshot latest = Snapshot.empty();

    static final class Snapshot {
        final String token;
        final JSONObject data;
        final boolean online;
        final long received;
        final String status;
        Snapshot(String token, JSONObject data, boolean online, long received, String status) {
            this.token = token;
            this.data = data;
            this.online = online;
            this.received = received;
            this.status = status;
        }
        static Snapshot empty() { return new Snapshot("", new JSONObject(), false, 0, "等待连接电脑"); }
    }

    static Snapshot snapshot(String token) {
        Snapshot view = latest;
        return token != null && token.equals(view.token) ? view : Snapshot.empty();
    }

    static JSONObject reminder(JSONObject data, String slot) {
        JSONObject reminders = data.optJSONObject("reminders");
        return reminders == null ? null : reminders.optJSONObject(slot);
    }

    static JSONObject event(JSONObject data, String slot) {
        if ("demo".equals(slot)) return data.optJSONObject("demo");
        JSONObject item = reminder(data, slot);
        return item == null ? null : item.optJSONObject("event");
    }

    static String pending(SharedPreferences prefs, String slot) {
        return prefs.getString("queue." + slot, "");
    }

    static void queue(SharedPreferences prefs, String slot, String id, boolean automatic) {
        queue(prefs, slot, id, automatic, false);
    }

    static long confirmationRemaining(Snapshot view, String slot) {
        JSONObject timer = reminder(view.data, slot);
        if (timer == null) return 0;
        long age = Math.max(0, (SystemClock.elapsedRealtime() - view.received) / 1000);
        return Math.max(0, timer.optInt("confirmation_remaining") - age);
    }

    private static void queue(SharedPreferences prefs, String slot, String id, boolean automatic, boolean notify) {
        if (!validSlot(slot) || id == null || !id.matches("[a-f0-9]{32}")) return;
        synchronized (QUEUE) {
            if (prefs.getString("token", "").isEmpty() || !pending(prefs, slot).isEmpty()) return;
            prefs.edit().putString("queue." + slot, id).putBoolean("auto." + slot, automatic)
                    .putBoolean("notify." + slot, notify).apply();
        }
    }

    static void clearLink(SharedPreferences prefs) {
        synchronized (QUEUE) {
            SharedPreferences.Editor edit = prefs.edit().remove("token").remove("host").remove("port").remove("pin")
                    .remove("pending").remove("pending_auto").remove("desktop_summary");
            for (String slot : SLOTS) edit.remove("queue." + slot).remove("auto." + slot)
                    .remove("notify." + slot).remove("notified." + slot);
            edit.apply();
            latest = Snapshot.empty();
        }
    }

    private static boolean validSlot(String slot) {
        return "water".equals(slot) || "move".equals(slot) || "demo".equals(slot);
    }

    static boolean notificationsAllowed(Context context) {
        if (Build.VERSION.SDK_INT >= 33
                && context.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) return false;
        NotificationManager manager = (NotificationManager) context.getSystemService(NOTIFICATION_SERVICE);
        if (manager == null || !manager.areNotificationsEnabled()) return false;
        if (Build.VERSION.SDK_INT >= 26) {
            NotificationChannel channel = manager.getNotificationChannel(REMINDER_CHANNEL);
            if (channel != null && channel.getImportance() == NotificationManager.IMPORTANCE_NONE) return false;
        }
        return true;
    }

    private final Handler main = new Handler(Looper.getMainLooper());
    private final StepActivity walk = new StepActivity();
    private SharedPreferences prefs;
    private MovementJournal journal;
    private NotificationManager notifications;
    private SensorManager sensors;
    private ScheduledExecutorService worker;
    private LinkClient client;
    private volatile boolean alive;
    private boolean listening;
    private String watchSlot = "";
    private String watchId = "";
    private boolean watchNotified;

    @Override public void onCreate() {
        super.onCreate();
        prefs = getSharedPreferences("pair", MODE_PRIVATE);
        journal = new MovementJournal(this);
        notifications = (NotificationManager) getSystemService(NOTIFICATION_SERVICE);
        sensors = (SensorManager) getSystemService(SENSOR_SERVICE);
        if (Build.VERSION.SDK_INT >= 26) {
            notifications.createNotificationChannel(new NotificationChannel(CONNECTION_CHANNEL, "电脑连接", NotificationManager.IMPORTANCE_LOW));
            notifications.createNotificationChannel(new NotificationChannel(REMINDER_CHANNEL, "喝水与起身提醒", NotificationManager.IMPORTANCE_HIGH));
        }
    }

    @Override public int onStartCommand(Intent intent, int flags, int startId) {
        if (prefs.getString("token", "").isEmpty()) {
            stopSelf();
            return START_NOT_STICKY;
        }
        Notification ongoing = builder(CONNECTION_CHANNEL).setContentTitle("坐伴正在连接电脑")
                .setContentText("接收喝水和起身提醒").setOngoing(true).setOnlyAlertOnce(true)
                .setContentIntent(openReminders()).build();
        if (Build.VERSION.SDK_INT >= 29) {
            int type = ServiceInfo.FOREGROUND_SERVICE_TYPE_CONNECTED_DEVICE;
            if (Build.VERSION.SDK_INT >= 34 && journal.trackingEnabled() && journal.autoEnabled()
                    && checkSelfPermission(Manifest.permission.ACTIVITY_RECOGNITION) == PackageManager.PERMISSION_GRANTED) {
                type |= ServiceInfo.FOREGROUND_SERVICE_TYPE_HEALTH;
            }
            startForeground(90, ongoing, type);
        }
        else startForeground(90, ongoing);
        if (intent != null && CONFIRM.equals(intent.getAction())) {
            queue(prefs, intent.getStringExtra("slot"), intent.getStringExtra("event"), false);
        }
        if (worker == null) {
            alive = true;
            worker = Executors.newSingleThreadScheduledExecutor();
            worker.scheduleWithFixedDelay(this::poll, 0, 2, TimeUnit.SECONDS);
        }
        refreshWalk();
        return START_STICKY;
    }

    private void poll() {
        String token = prefs.getString("token", "");
        if (!alive || token.isEmpty()) return;
        try {
            if (client == null || !token.equals(client.token)) {
                client = new LinkClient(prefs.getString("host", ""), prefs.getInt("port", 0),
                        prefs.getString("pin", ""), null, token);
            }
            for (String slot : SLOTS) submit(slot, token);
            JSONObject state = client.state();
            synchronized (QUEUE) {
                if (!alive || !token.equals(prefs.getString("token", ""))) return;
                latest = new Snapshot(token, state, true, SystemClock.elapsedRealtime(), "已连接电脑");
                JSONObject desktop = state.optJSONObject("desktop");
                if (desktop != null && desktop.has("date") && !desktop.toString().equals(prefs.getString("desktop_summary", ""))) {
                    prefs.edit().putString("desktop_summary", desktop.toString()).apply();
                }
            }
            main.post(this::updateReminders);
        } catch (Exception error) {
            synchronized (QUEUE) {
                if (!alive || !token.equals(prefs.getString("token", ""))) return;
                Snapshot previous = snapshot(token);
                boolean unpaired = error instanceof LinkClient.LinkError && ((LinkClient.LinkError) error).status == 401;
                latest = new Snapshot(token, previous.data, false, previous.received,
                        unpaired ? "配对已失效，请重新扫码。" : "电脑暂时离线，正在重连");
            }
            main.post(this::refreshWalk);
        }
    }

    private void submit(String slot, String token) throws Exception {
        String id = pending(prefs, slot);
        if (id.isEmpty()) return;
        JSONObject result;
        try {
            result = client.complete(id);
            String status = result.optString("status");
            if (!"completed".equals(status) && !"cancelled".equals(status)) return;
        } catch (LinkClient.LinkError error) {
            if (error.status != 410) throw error;
            result = null;
        }
        synchronized (QUEUE) {
            if (!alive || !token.equals(prefs.getString("token", "")) || !id.equals(pending(prefs, slot))) return;
            if (result != null && "completed".equals(result.optString("status"))
                    && "phone".equals(result.optString("source")) && "move".equals(result.optString("kind"))) {
                boolean automatic = prefs.getBoolean("auto." + slot, false);
                if (!result.optBoolean("demo")) journal.record(id, automatic);
                if (automatic && prefs.getBoolean("notify." + slot, false)
                        && result.optBoolean("due") && !result.optBoolean("muted")
                        && !snapshot(token).data.optBoolean("quiet")) {
                    notifyWalkCompleted(slot, result.optBoolean("demo"));
                }
            }
            prefs.edit().remove("queue." + slot).remove("auto." + slot).remove("notify." + slot).apply();
        }
    }

    private void notifyWalkCompleted(String slot, boolean demo) {
        if (!notificationsAllowed(this)) return;
        notifications.cancel(demo ? 102 : 101);
        Notification notice = builder(REMINDER_CHANNEL)
                .setContentTitle(demo ? "测试 · 已检测到活动" : "已检测到活动")
                .setContentText(demo ? "起身测试已自动确认。" : "起身活动已记录，下次提醒重新计时。")
                .setContentIntent(openReminders()).setAutoCancel(true).setOnlyAlertOnce(true).build();
        notifications.notify(110 + ("demo".equals(slot) ? 1 : 0), notice);
    }

    private void updateReminders() {
        if (!alive) return;
        Snapshot view = snapshot(prefs.getString("token", ""));
        for (int i = 0; i < SLOTS.length; i++) {
            String slot = SLOTS[i];
            JSONObject event = event(view.data, slot);
            int id = 100 + i;
            if (!view.online || event == null || !event.optBoolean("due")
                    || !"pending".equals(event.optString("status")) || event.optBoolean("muted")
                    || confirmationRemaining(view, slot) > 0
                    || view.data.optBoolean("quiet") || !pending(prefs, slot).isEmpty()) {
                notifications.cancel(id);
                continue;
            }
            String eventId = event.optString("id");
            if (eventId.isEmpty() || eventId.equals(prefs.getString("notified." + slot, "")) || !notificationsAllowed(this)) continue;
            boolean water = "water".equals(event.optString("kind"));
            String title = (event.optBoolean("demo") ? "测试 · " : "") + (water ? "喝水提醒" : "起身提醒");
            Intent action = new Intent(this, PhoneSyncService.class).setAction(CONFIRM)
                    .putExtra("slot", slot).putExtra("event", eventId);
            PendingIntent confirm = PendingIntent.getService(this, id, action, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
            Notification.Builder notice = builder(REMINDER_CHANNEL).setContentTitle(title)
                    .setContentText(water ? "喝过后可以在手机上确认。" : "起来活动一下，完成后在手机上确认。")
                    .setContentIntent(openReminders()).setAutoCancel(true)
                    .addAction(android.R.drawable.ic_menu_agenda, water ? "我喝过了" : "已活动", confirm);
            if (!water) {
                Intent open = new Intent(this, MainActivity.class).setAction(MainActivity.OPEN_BREAK)
                        .addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP);
                PendingIntent choose = PendingIntent.getActivity(this, 122, open,
                        PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
                notice.addAction(android.R.drawable.ic_media_play, "选一项休息", choose);
            }
            notifications.notify(id, notice.build());
            prefs.edit().putString("notified." + slot, eventId).apply();
        }
        refreshWalk();
    }

    private Notification.Builder builder(String channel) {
        Notification.Builder b = Build.VERSION.SDK_INT >= 26 ? new Notification.Builder(this, channel) : new Notification.Builder(this);
        b.setSmallIcon(android.R.drawable.ic_dialog_info).setVisibility(Notification.VISIBILITY_PRIVATE);
        if (Build.VERSION.SDK_INT < 26 && REMINDER_CHANNEL.equals(channel)) b.setDefaults(Notification.DEFAULT_ALL);
        return b;
    }

    private PendingIntent openReminders() {
        Intent intent = new Intent(this, MainActivity.class).setAction(OPEN_REMINDERS)
                .addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        return PendingIntent.getActivity(this, 90, intent, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }

    private void refreshWalk() {
        if (!alive || sensors == null) return;
        Snapshot view = snapshot(prefs.getString("token", ""));
        JSONObject demo = event(view.data, "demo");
        boolean quiet = view.data.optBoolean("quiet");
        boolean testMove = !quiet && walkDue(demo) && "move".equals(demo.optString("kind"));
        String slot = testMove ? "demo" : "move";
        JSONObject current = event(view.data, slot);
        JSONObject move = reminder(view.data, "move");
        String phase = current == null ? "" : current.optString("status");
        boolean realMove = move != null && move.optBoolean("enabled")
                && confirmationRemaining(view, "move") == 0
                && ("scheduled".equals(phase) || "pending".equals(phase));
        boolean watch = view.online && (testMove || realMove)
                && pending(prefs, slot).isEmpty() && journal.trackingEnabled() && journal.autoEnabled()
                && (Build.VERSION.SDK_INT < 29 || checkSelfPermission(Manifest.permission.ACTIVITY_RECOGNITION) == PackageManager.PERMISSION_GRANTED);
        if (!watch) {
            stopWalk();
            return;
        }
        watchSlot = slot;
        watchId = current.optString("id");
        watchNotified = !quiet && walkDue(current) && watchId.equals(prefs.getString("notified." + slot, ""));
        if (!listening) {
            walk.resetSensor();
            for (int type : new int[]{Sensor.TYPE_STEP_DETECTOR, Sensor.TYPE_STEP_COUNTER}) {
                Sensor sensor = sensors.getDefaultSensor(type);
                try {
                    if (sensor != null && sensors.registerListener(this, sensor, SensorManager.SENSOR_DELAY_NORMAL)) {
                        listening = true;
                        break;
                    }
                } catch (SecurityException ignored) { break; }
            }
        }
        walk.watch(watchId, SystemClock.elapsedRealtimeNanos());
    }

    private static boolean walkDue(JSONObject event) {
        return event != null && event.optBoolean("due") && !event.optBoolean("muted")
                && "pending".equals(event.optString("status"));
    }

    private void stopWalk() {
        if (listening) sensors.unregisterListener(this);
        listening = false;
        watchSlot = watchId = "";
        walk.resetSensor();
    }

    @Override public void onSensorChanged(SensorEvent sample) {
        if (!listening || sample.values.length == 0 || !Float.isFinite(sample.values[0])) return;
        StepActivity.Delta delta = sample.sensor.getType() == Sensor.TYPE_STEP_COUNTER
                ? walk.counter(Math.round((double) sample.values[0]), sample.timestamp) : walk.detector(sample.timestamp);
        if (walk.observeWalk(delta)) {
            queue(prefs, watchSlot, watchId, true, watchNotified);
            stopWalk();
        }
    }

    @Override public void onAccuracyChanged(Sensor sensor, int accuracy) {}
    @Override public IBinder onBind(Intent intent) { return null; }

    @Override public void onDestroy() {
        alive = false;
        if (worker != null) worker.shutdownNow();
        main.removeCallbacksAndMessages(null);
        stopWalk();
        for (int i = 0; i < SLOTS.length; i++) notifications.cancel(100 + i);
        stopForeground(STOP_FOREGROUND_REMOVE);
        synchronized (QUEUE) {
            Snapshot view = latest;
            if (view.token.equals(prefs.getString("token", ""))) {
                latest = new Snapshot(view.token, view.data, false, view.received, "连接已暂停");
            }
        }
        super.onDestroy();
    }
}
