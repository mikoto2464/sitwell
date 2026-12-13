package org.sitwell.companion;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.app.NotificationManager;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.content.res.ColorStateList;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.graphics.drawable.StateListDrawable;
import android.hardware.Camera;
import android.hardware.Sensor;
import android.hardware.SensorManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.provider.Settings;
import android.view.Gravity;
import android.view.SurfaceHolder;
import android.view.SurfaceView;
import android.view.View;
import android.view.animation.DecelerateInterpolator;
import android.widget.Button;
import android.widget.ArrayAdapter;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.Spinner;
import android.widget.Switch;
import android.widget.TextView;
import com.google.zxing.BinaryBitmap;
import com.google.zxing.PlanarYUVLuminanceSource;
import com.google.zxing.common.HybridBinarizer;
import com.google.zxing.qrcode.QRCodeReader;
import java.text.DateFormat;
import java.util.Date;
import java.util.Locale;
import java.util.List;
import java.util.UUID;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import org.json.JSONObject;
import org.sitwell.companion.BreakSuggestions.Interest;
import org.sitwell.companion.BreakSuggestions.Mood;
import org.sitwell.companion.BreakSuggestions.Option;
import org.sitwell.companion.BreakSuggestions.Pick;

public final class MainActivity extends Activity {
    static final String OPEN_BREAK = "org.sitwell.companion.OPEN_BREAK";
    private static final int INK = 0xff14283e;
    private static final int ACCENT = 0xff0f7069;
    private static final int CANVAS = 0xffedf2f5;
    private static final int MUTED = 0xff4f6678;
    private static final int LINE = 0xffdae4ec;
    private static final int WATER = 0xffe9f1fa;
    private static final int MOVE = 0xffe5f4f0;
    private final Handler ui = new Handler(Looper.getMainLooper());
    private final ExecutorService work = Executors.newSingleThreadExecutor();
    private enum Screen { HOME, LINK, SCAN, HEALTH, BREAK, ACTIVITY, DESKTOP, PERMISSIONS, REVIEW }
    private Screen screen;
    private Screen renderedScreen;
    private View enteringPage;
    private SharedPreferences prefs;
    private MovementJournal movement;
    private BreakJournal breaks;
    private Mood breakMood = Mood.OK;
    private Interest breakInterest;
    private int breakMinutes;
    private BreakJournal.Session shownBreak;
    private TextView breakClock;
    private String clientId;
    private LinkClient link;
    private boolean foreground, pairing;
    private String syncProblem = "";
    private int generation;
    private LinearLayout content;
    private TextView status, healthNotice, waterClock, moveClock, desktopSummary;
    private TextView dailyReview, reviewTime, homeReview;
    private TextView demoStatus, movementHistory;
    private TextView homeHealth, homeDesktop, homeActivity, homeConnection, homePermissions, permissionStatus;
    private TextView homeWater, homeMove;
    private Button scan, waterDone, moveDone, demoDone, trackingButton;
    private Switch autoConfirm;
    private SurfaceView preview;
    private Camera camera;
    private final Runnable redraw = new Runnable() {
        @Override public void run() {
            if (!foreground) return;
            render();
            ui.postDelayed(this, 500);
        }
    };

    @Override public void onCreate(Bundle saved) {
        super.onCreate(saved);
        if (Build.VERSION.SDK_INT >= 26) {
            // Clear the channel left by upgrades from the former audio guide.
            getSystemService(NotificationManager.class).deleteNotificationChannel("sitwell_break_voice");
        }
        prefs = getSharedPreferences("pair", MODE_PRIVATE);
        movement = new MovementJournal(this);
        breaks = new BreakJournal(this);
        breakInterest = breaks.interest();
        breakMinutes = breaks.minutes();
        clientId = prefs.getString("client", UUID.randomUUID().toString());
        prefs.edit().putString("client", clientId).apply();
        if (prefs.contains("token")) {
            try {
                link = new LinkClient(prefs.getString("host", ""), prefs.getInt("port", 0),
                        prefs.getString("pin", ""), null, prefs.getString("token", ""));
            } catch (Exception ignored) { PhoneSyncService.clearLink(prefs); }
        }
        getWindow().setStatusBarColor(CANVAS);
        getWindow().setNavigationBarColor(CANVAS);
        getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR
                | (Build.VERSION.SDK_INT >= 26 ? View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR : 0));
        if (OPEN_BREAK.equals(getIntent().getAction())) showBreak(false);
        else if (PhoneSyncService.OPEN_REMINDERS.equals(getIntent().getAction())) showHealth();
        else showHome();
    }

    @Override protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        if (OPEN_BREAK.equals(intent.getAction())) showBreak(false);
        else if (PhoneSyncService.OPEN_REMINDERS.equals(intent.getAction())) showHealth();
    }

    private int dp(int value) { return Math.round(value * getResources().getDisplayMetrics().density); }

    private void layout(String heading) {
        finishPageTransition();
        Screen previous = renderedScreen;
        renderedScreen = screen;
        status = healthNotice = waterClock = moveClock = desktopSummary = null;
        dailyReview = reviewTime = homeReview = null;
        demoStatus = movementHistory = null;
        homeHealth = homeDesktop = homeActivity = homeConnection = homePermissions = permissionStatus = null;
        homeWater = homeMove = null;
        waterDone = moveDone = demoDone = trackingButton = null;
        autoConfirm = null;
        breakClock = null;
        shownBreak = null;
        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        scroll.setBackgroundColor(CANVAS);
        scroll.setVerticalScrollBarEnabled(false);
        scroll.setOnApplyWindowInsetsListener((view, insets) -> {
            view.setPadding(insets.getSystemWindowInsetLeft(), insets.getSystemWindowInsetTop(),
                    insets.getSystemWindowInsetRight(), insets.getSystemWindowInsetBottom());
            return insets.consumeSystemWindowInsets();
        });
        content = new LinearLayout(this);
        content.setOrientation(LinearLayout.VERTICAL);
        content.setPadding(dp(20), dp(16), dp(20), dp(24));
        scroll.addView(content);
        setContentView(scroll);
        scroll.requestApplyInsets();
        // The scanner's SurfaceView keeps a fixed position while its header enters.
        LinearLayout header = content;
        if (screen == Screen.SCAN) {
            header = stack();
            content.addView(header);
        }
        if (screen != Screen.HOME) {
            String backLabel = screen == Screen.SCAN ? "双端连接" : screen == Screen.BREAK ? "健康提醒" : "健康概览";
            Button back = button(header, "‹  " + backLabel, false, v -> leaveScreen());
            back.setLayoutParams(new LinearLayout.LayoutParams(-2, dp(44)));
        }
        TextView title = text(header, heading, 29, true, INK);
        title.setPadding(0, dp(10), 0, dp(13));
        if (previous != null && previous != screen) {
            boolean backwards = screen == Screen.HOME || (previous == Screen.SCAN && screen == Screen.LINK)
                    || (previous == Screen.BREAK && screen == Screen.HEALTH);
            animatePage(header, backwards);
        }
    }

    private void animatePage(View page, boolean backwards) {
        enteringPage = page;
        page.setTranslationX(dp(backwards ? -14 : 14));
        page.setAlpha(.76f);
        page.animate().translationX(0).alpha(1).setDuration(180)
                .setInterpolator(new DecelerateInterpolator(1.5f))
                .withEndAction(() -> enteringPage = null).start();
    }

    private void finishPageTransition() {
        if (enteringPage == null) return;
        View page = enteringPage;
        enteringPage = null;
        page.animate().cancel();
        page.setTranslationX(0);
        page.setAlpha(1);
    }

    private TextView text(String value, int size, boolean bold) {
        return text(content, value, size, bold, bold ? INK : MUTED);
    }

    private TextView text(LinearLayout parent, String value, int size, boolean bold, int color) {
        TextView view = new TextView(this);
        view.setText(value);
        view.setTextSize(size);
        view.setTextColor(color);
        if (bold) view.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        view.setPadding(0, dp(3), 0, dp(5));
        parent.addView(view);
        return view;
    }

    private Button button(String value, View.OnClickListener action) {
        return button(content, value, false, action);
    }

    private Button button(LinearLayout parent, String value, boolean primary, View.OnClickListener action) {
        Button view = new Button(this);
        view.setText(value);
        view.setAllCaps(false);
        view.setTextSize(15);
        view.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        int[][] states = {new int[]{-android.R.attr.state_enabled}, new int[0]};
        view.setTextColor(new ColorStateList(states, new int[]{MUTED, primary ? Color.WHITE : INK}));
        StateListDrawable backgrounds = new StateListDrawable();
        backgrounds.addState(states[0], surface(CANVAS, LINE, 11));
        backgrounds.addState(states[1], surface(primary ? ACCENT : Color.WHITE, primary ? ACCENT : LINE, 11));
        view.setBackground(new RippleDrawable(ColorStateList.valueOf(0x25147069), backgrounds, null));
        view.setPadding(dp(14), 0, dp(14), 0);
        view.setOnClickListener(action);
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, -2);
        params.topMargin = dp(8);
        view.setMinimumHeight(dp(46));
        parent.addView(view, params);
        return view;
    }

    private GradientDrawable surface(int fill, int border, int radius) {
        GradientDrawable shape = new GradientDrawable();
        shape.setColor(fill);
        shape.setCornerRadius(dp(radius));
        if (border != Color.TRANSPARENT) shape.setStroke(dp(1), border);
        return shape;
    }

    private LinearLayout stack() {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        return box;
    }

    private LinearLayout panel(int fill) {
        LinearLayout box = stack();
        box.setPadding(dp(16), dp(13), dp(16), dp(13));
        box.setBackground(surface(fill, fill == Color.WHITE ? LINE : Color.TRANSPARENT, 17));
        return box;
    }

    private void addSection(View view) {
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, -2);
        params.bottomMargin = dp(12);
        content.addView(view, params);
    }

    private void addColumn(LinearLayout row, View view) {
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(0, -1, 1);
        if (row.getChildCount() > 0) params.leftMargin = dp(10);
        row.addView(view, params);
    }

    private void clickablePanel(LinearLayout panel, View.OnClickListener action) {
        panel.setForeground(new RippleDrawable(ColorStateList.valueOf(0x22147069), null,
                surface(Color.WHITE, Color.TRANSPARENT, 17)));
        panel.setFocusable(true);
        panel.setOnClickListener(action);
    }

    private void showHome() {
        stopCamera();
        preview = null;
        screen = Screen.HOME;
        layout("坐伴");
        LinearLayout health = panel(INK);
        clickablePanel(health, v -> showHealth());
        text(health, "健康提醒  ›", 21, true, Color.WHITE);
        LinearLayout clocks = new LinearLayout(this);
        clocks.setBaselineAligned(false);
        health.addView(clocks);
        homeWater = homeClock(clocks, "喝水", WATER);
        homeMove = homeClock(clocks, "起身", MOVE);
        homeHealth = text(health, "", 13, false, 0xffd1e8ea);
        homeHealth.setPadding(0, dp(8), 0, 0);
        addSection(health);
        LinearLayout review = panel(Color.WHITE);
        clickablePanel(review, v -> showReview());
        text(review, "AI 今日回顾  ›", 16, true, INK);
        homeReview = text(review, "", 13, false, MUTED);
        addSection(review);
        LinearLayout devices = new LinearLayout(this);
        devices.setBaselineAligned(false);
        homeConnection = menuCard(devices, "双端连接", v -> showLink());
        homeDesktop = menuCard(devices, "电脑概况", v -> showDesktop());
        addSection(devices);
        LinearLayout tools = new LinearLayout(this);
        tools.setBaselineAligned(false);
        homeActivity = menuCard(tools, "活动记录", v -> showActivity());
        homePermissions = menuCard(tools, "权限设置", v -> showPermissions());
        addSection(tools);
        render();
    }

    private TextView homeClock(LinearLayout row, String title, int tint) {
        LinearLayout tile = panel(tint);
        tile.setPadding(dp(10), dp(6), dp(10), dp(7));
        text(tile, title, 13, true, MUTED);
        addColumn(row, tile);
        return text(tile, "—", 20, true, INK);
    }

    private TextView menuCard(LinearLayout row, String heading, View.OnClickListener action) {
        LinearLayout card = panel(Color.WHITE);
        card.setMinimumHeight(dp(108));
        clickablePanel(card, action);
        text(card, heading + "  ›", 16, true, INK);
        addColumn(row, card);
        return text(card, "", 13, false, MUTED);
    }

    private void showLink() {
        stopCamera();
        preview = null;
        screen = Screen.LINK;
        layout("双端连接");
        status = text("", 16, false);
        if (link == null) {
            text("电脑和手机加入同一 Wi-Fi，在电脑的「双端连接」开启连接。", 16, false);
            scan = button(content, "扫描电脑二维码", true, v -> {
                if (checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) showScanner();
                else requestPermissions(new String[]{Manifest.permission.CAMERA}, 10);
            });
            scan.setEnabled(!pairing);
        } else {
            button("查看健康提醒", v -> showHealth());
            button("解除配对", v -> {
                generation++;
                PhoneSyncService.clearLink(prefs);
                stopService(new Intent(this, PhoneSyncService.class));
                link = null;
                pairing = false;
                syncProblem = "";
                showLink();
            });
        }
        render();
    }

    private void showScanner() {
        screen = Screen.SCAN;
        layout("扫描坐伴二维码");
        status = text("将电脑上的二维码放入画面。", 15, false);
        preview = new SurfaceView(this);
        content.addView(preview, new LinearLayout.LayoutParams(-1, dp(360)));
        preview.getHolder().addCallback(new SurfaceHolder.Callback() {
            @Override public void surfaceCreated(SurfaceHolder holder) { openCamera(holder); }
            @Override public void surfaceChanged(SurfaceHolder holder, int format, int width, int height) {}
            @Override public void surfaceDestroyed(SurfaceHolder holder) { stopCamera(); }
        });
    }

    private void openCamera(SurfaceHolder holder) {
        if (!foreground || camera != null || pairing) return;
        try {
            camera = Camera.open();
            camera.setDisplayOrientation(90);
            Camera.Parameters params = camera.getParameters();
            if (params.getSupportedFocusModes() != null
                    && params.getSupportedFocusModes().contains(Camera.Parameters.FOCUS_MODE_CONTINUOUS_PICTURE)) {
                params.setFocusMode(Camera.Parameters.FOCUS_MODE_CONTINUOUS_PICTURE);
                camera.setParameters(params);
            }
            camera.setPreviewDisplay(holder);
            camera.startPreview();
            nextScan();
        } catch (Exception ex) {
            stopCamera();
            status.setText("无法打开相机，请确认相机权限后重试。");
        }
    }

    private void nextScan() {
        Camera current = camera;
        if (!foreground || current == null || pairing) return;
        current.setOneShotPreviewCallback((bytes, source) -> {
            Camera.Size size = source.getParameters().getPreviewSize();
            work.execute(() -> {
                String result = decode(bytes, size.width, size.height);
                ui.post(() -> {
                    if (source != camera || !foreground) return;
                    if (result != null && result.startsWith("sitwell://pair?")) {
                        stopCamera();
                        preview = null;
                        showLink();
                        connect(result);
                    } else {
                        ui.postDelayed(this::nextScan, 140);
                    }
                });
            });
        });
    }

    private static String decode(byte[] bytes, int width, int height) {
        try {
            PlanarYUVLuminanceSource pixels = new PlanarYUVLuminanceSource(bytes, width, height,
                    0, 0, width, height, false);
            return new QRCodeReader().decode(new BinaryBitmap(new HybridBinarizer(pixels))).getText();
        } catch (Exception ignored) { return null; }
    }

    private void stopCamera() {
        if (camera == null) return;
        Camera previous = camera;
        camera = null;
        previous.setPreviewCallback(null);
        previous.release();
    }

    private void connect(String qr) {
        if (pairing) return;
        pairing = true;
        syncProblem = "";
        render();
        int revision = generation;
        work.execute(() -> {
            try {
                LinkClient paired = LinkClient.fromQr(qr).pair(clientId);
                ui.post(() -> {
                    if (generation != revision) return;
                    pairing = false;
                    PhoneSyncService.clearLink(prefs);
                    link = paired;
                    prefs.edit().putString("host", link.host).putInt("port", link.port)
                            .putString("pin", link.fingerprint).putString("token", link.token).apply();
                    startSync();
                    if (screen == Screen.LINK) showLink(); else render();
                    if (foreground && Build.VERSION.SDK_INT >= 33
                            && !PhoneSyncService.notificationsAllowed(this) && !prefs.getBoolean("asked_notifications", false)) {
                        prefs.edit().putBoolean("asked_notifications", true).apply();
                        requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, 12);
                    }
                });
            } catch (Exception error) {
                ui.post(() -> {
                    if (generation != revision) return;
                    pairing = false;
                    syncProblem = error instanceof LinkClient.LinkError
                            ? "二维码已失效或电脑已配对，请重新生成二维码。"
                            : "连接未成功，请确认电脑和手机处于同一网络。";
                    if (screen == Screen.LINK) showLink(); else render();
                });
            }
        });
    }

    private void showHealth() {
        stopCamera();
        preview = null;
        screen = Screen.HEALTH;
        layout("健康提醒");
        healthNotice = text("", 15, false);
        LinearLayout water = panel(WATER);
        text(water, "喝水", 19, true, INK);
        waterClock = text(water, "", 34, true, INK);
        waterDone = button(water, "我喝过了", true, v -> confirm("water"));
        addSection(water);
        LinearLayout move = panel(MOVE);
        text(move, "起身活动", 19, true, INK);
        moveClock = text(move, "", 34, true, INK);
        moveDone = button(move, "已活动", true, v -> confirm("move"));
        button(move, "选一项休息活动", false, v -> showBreak(false));
        addSection(move);
        demoStatus = text("", 15, true);
        demoDone = button("确认测试提醒", v -> confirm("demo"));
        render();
    }

    private void showBreak(boolean options) {
        stopCamera();
        preview = null;
        screen = Screen.BREAK;
        layout("学习间歇");
        BreakJournal.Session session = breaks.session();
        if (session != null) {
            showBreakSession(session);
            return;
        }
        if (options) {
            showBreakOptions();
            return;
        }
        LinearLayout checkIn = panel(Color.WHITE);
        Spinner mood = breakChoice(checkIn, "现在感觉怎么样？",
                new String[]{Mood.TIRED.label, Mood.RESTLESS.label, Mood.OK.label}, breakMood.ordinal());
        Spinner interest = breakChoice(checkIn, "这次想试哪一类？",
                new String[]{Interest.WALK.label, Interest.MUSIC.label, Interest.OBSERVE.label, Interest.QUIET.label},
                breakInterest.ordinal());
        Spinner time = breakChoice(checkIn, "有多少空闲时间？", new String[]{"2 分钟", "3 分钟"}, breakMinutes - 2);
        button(checkIn, "查看休息建议", true, v -> {
            breakMood = Mood.values()[mood.getSelectedItemPosition()];
            breakInterest = Interest.values()[interest.getSelectedItemPosition()];
            breakMinutes = time.getSelectedItemPosition() + 2;
            showBreak(true);
        });
        addSection(checkIn);
        if (!breaks.lastActivity().isEmpty()) {
            String timeLabel = DateFormat.getDateTimeInstance(DateFormat.SHORT, DateFormat.SHORT)
                    .format(new Date(breaks.lastTime()));
            text("上次体验  " + breaks.lastActivity() + " · " + feedbackLabel(breaks.lastValue())
                    + "\n" + timeLabel, 14, false);
        }
        if (breaks.hasRecords()) {
            button("清除休息记录和偏好", v -> new AlertDialog.Builder(this).setTitle("清除休息记录和偏好？")
                    .setNegativeButton("取消", null).setPositiveButton("清除", (dialog, which) -> {
                        breaks.clear();
                        breakInterest = breaks.interest();
                        breakMood = Mood.OK;
                        breakMinutes = breaks.minutes();
                        showBreak(false);
                    }).show());
        }
    }

    private Spinner breakChoice(LinearLayout parent, String caption, String[] labels, int selected) {
        text(parent, caption, 15, true, INK);
        Spinner spinner = new Spinner(this, Spinner.MODE_DROPDOWN);
        ArrayAdapter<String> values = new ArrayAdapter<>(this, android.R.layout.simple_spinner_item, labels);
        values.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);
        spinner.setAdapter(values);
        spinner.setSelection(selected);
        spinner.setMinimumHeight(dp(44));
        spinner.setContentDescription(caption);
        parent.addView(spinner, new LinearLayout.LayoutParams(-1, -2));
        return spinner;
    }

    private void showBreakOptions() {
        List<Pick> suggestions = BreakSuggestions.rank(breakMood, breakInterest, breakMinutes, breaks::lookup);
        for (Pick pick : suggestions) {
            Option option = pick.option;
            LinearLayout card = panel(Color.WHITE);
            text(card, option.title + " · " + option.minutes + " 分钟", 18, true, INK);
            text(card, pick.reason, 14, false, ACCENT);
            text(card, option.guide, 15, false, MUTED);
            button(card, "开始这项活动", true, v -> startBreak(option));
            addSection(card);
        }
        button("修改感受、兴趣或时间", v -> showBreak(false));
    }

    private void startBreak(Option option) {
        if (breaks.session() != null) return;
        breaks.start(option, breakMood, breakInterest, breakMinutes);
        showBreak(false);
    }

    private void showBreakSession(BreakJournal.Session session) {
        LinearLayout card = panel(MOVE);
        text(card, session.option.title, 20, true, INK);
        shownBreak = session;
        if (session.remainingMs() == 0) {
            text(card, "做完后，你现在感觉怎么样？", 16, true, INK);
            for (int score : new int[]{1, 0, -1}) {
                button(card, feedbackLabel(score), score == 1, v -> {
                    breaks.record(session, score);
                    showBreak(false);
                });
            }
            button(card, "跳过反馈", false, v -> endBreak());
        } else {
            breakClock = text(card, "", 34, true, INK);
            text(card, session.option.guide, 16, false, INK);
            button(card, "结束这次休息", false, v -> endBreak());
        }
        addSection(card);
        renderBreak();
    }

    private void renderBreak() {
        if (shownBreak == null || breakClock == null) return;
        long seconds = (shownBreak.remainingMs() + 999) / 1000;
        if (seconds == 0) {
            showBreak(false);
            return;
        }
        breakClock.setText(String.format(Locale.ROOT, "%02d:%02d", seconds / 60, seconds % 60));
    }

    private void endBreak() {
        breaks.discard();
        showBreak(false);
    }

    private static String feedbackLabel(int score) {
        return score > 0 ? "更轻松" : score < 0 ? "更累" : "差不多";
    }

    private void showDesktop() {
        screen = Screen.DESKTOP;
        layout("电脑概况");
        LinearLayout overview = panel(Color.WHITE);
        desktopSummary = text(overview, "", 16, false, INK);
        desktopSummary.setLineSpacing(dp(9), 1);
        addSection(overview);
        render();
    }

    private void showReview() {
        screen = Screen.REVIEW;
        layout("AI 今日回顾");
        LinearLayout review = panel(Color.WHITE);
        reviewTime = text(review, "", 13, false, MUTED);
        dailyReview = text(review, "", 15, false, INK);
        dailyReview.setLineSpacing(dp(5), 1);
        addSection(review);
        render();
    }

    private void showActivity() {
        screen = Screen.ACTIVITY;
        layout("活动记录");
        LinearLayout history = panel(Color.WHITE);
        text(history, "近 7 天", 16, true, INK);
        movementHistory = text(history, "", 15, false, MUTED);
        movementHistory.setLineSpacing(dp(8), 1);
        addSection(history);
        render();
    }

    private void showPermissions() {
        screen = Screen.PERMISSIONS;
        layout("权限设置");
        LinearLayout permissions = panel(Color.WHITE);
        permissionStatus = text(permissions, "", 15, false, INK);
        permissionStatus.setLineSpacing(dp(6), 1);
        addSection(permissions);
        button("授权或管理通知", v -> requestNotifications());
        settingSwitch("后台接收提醒", prefs.getBoolean("background_reminders", true), checked ->
                prefs.edit().putBoolean("background_reminders", checked).apply());
        trackingButton = button("", v -> toggleMotion());
        autoConfirm = settingSwitch("走动后自动确认起身提醒", movement.autoEnabled(), checked -> {
            movement.setAuto(checked);
            startSync();
            render();
        });
        button("管理系统应用权限", v -> openAppSettings());
        render();
    }

    private interface ToggleAction { void change(boolean value); }

    private Switch settingSwitch(String name, boolean value, ToggleAction action) {
        Switch control = new Switch(this);
        control.setText(name);
        control.setTextSize(15);
        control.setTextColor(INK);
        control.setGravity(Gravity.CENTER_VERTICAL);
        control.setPadding(dp(12), dp(7), dp(12), dp(7));
        control.setMinimumHeight(dp(48));
        control.setBackground(surface(Color.WHITE, LINE, 11));
        control.setThumbTintList(new ColorStateList(new int[][]{
                new int[]{android.R.attr.state_checked}, new int[0]}, new int[]{ACCENT, 0xff81929f}));
        control.setChecked(value);
        control.setOnCheckedChangeListener((view, checked) -> action.change(checked));
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, -2);
        params.topMargin = dp(8);
        content.addView(control, params);
        return control;
    }

    private void requestNotifications() {
        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)
                != PackageManager.PERMISSION_GRANTED && (!prefs.getBoolean("asked_notifications", false)
                || shouldShowRequestPermissionRationale(Manifest.permission.POST_NOTIFICATIONS))) {
            prefs.edit().putBoolean("asked_notifications", true).apply();
            requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, 12);
        } else if (Build.VERSION.SDK_INT >= 26) {
            try { startActivity(new Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS)
                    .putExtra(Settings.EXTRA_APP_PACKAGE, getPackageName())); }
            catch (ActivityNotFoundException error) { openAppSettings(); }
        } else openAppSettings();
    }

    private void openAppSettings() {
        startActivity(new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                Uri.fromParts("package", getPackageName(), null)));
    }

    private boolean hasMotionSensor() {
        SensorManager sensors = (SensorManager) getSystemService(SENSOR_SERVICE);
        return sensors != null && (sensors.getDefaultSensor(Sensor.TYPE_STEP_DETECTOR) != null
                || sensors.getDefaultSensor(Sensor.TYPE_STEP_COUNTER) != null);
    }

    private boolean motionAllowed() {
        return Build.VERSION.SDK_INT < 29 || checkSelfPermission(Manifest.permission.ACTIVITY_RECOGNITION)
                == PackageManager.PERMISSION_GRANTED;
    }

    private void toggleMotion() {
        if (movement.trackingEnabled() && motionAllowed()) movement.setTracking(false);
        else if (!motionAllowed()) requestPermissions(new String[]{Manifest.permission.ACTIVITY_RECOGNITION}, 11);
        else movement.setTracking(true);
        startSync();
        render();
    }

    private PhoneSyncService.Snapshot snapshot() {
        return PhoneSyncService.snapshot(link == null ? null : link.token);
    }

    private void confirm(String slot) {
        JSONObject event = PhoneSyncService.event(snapshot().data, slot);
        if (live(event)) PhoneSyncService.queue(prefs, slot, event.optString("id"), false);
        render();
    }

    private static boolean live(JSONObject event) {
        if (event == null) return false;
        String phase = event.optString("status");
        return "scheduled".equals(phase) || "pending".equals(phase);
    }

    private String countdown(PhoneSyncService.Snapshot view, String slot) {
        JSONObject reminder = PhoneSyncService.reminder(view.data, slot);
        if (link == null) return "未配对";
        if (!view.online || reminder == null) return "等待同步";
        if (!reminder.optBoolean("enabled")) return "提醒已关闭";
        if (reminder.optBoolean("due")) return "到时间了";
        long age = Math.max(0, (SystemClock.elapsedRealtime() - view.received) / 1000);
        long seconds = Math.max(0, reminder.optInt("remaining") - age);
        return seconds == 0 ? "即将提醒" : String.format(Locale.ROOT, "%02d:%02d", seconds / 60, seconds % 60);
    }

    private void renderButton(Button button, PhoneSyncService.Snapshot view, String slot, String label) {
        boolean pending = !PhoneSyncService.pending(prefs, slot).isEmpty();
        long cooldown = PhoneSyncService.confirmationRemaining(view, slot);
        button.setText(pending ? "正在回传…" : cooldown > 0
                ? String.format(Locale.ROOT, "%02d:%02d 后可确认", cooldown / 60, cooldown % 60) : label);
        button.setEnabled(view.online && !pending && cooldown == 0 && live(PhoneSyncService.event(view.data, slot)));
    }

    private void render() {
        renderBreak();
        PhoneSyncService.Snapshot view = snapshot();
        String water = countdown(view, "water"), move = countdown(view, "move");
        JSONObject desktop = desktop(view);
        JSONObject review = desktop == null ? null : desktop.optJSONObject("daily_review");
        if (review != null && !MovementJournal.dayAgo(0).equals(review.optString("date"))) review = null;
        if (homeHealth != null) {
            homeWater.setText(water);
            homeMove.setText(move);
            homeHealth.setText(desktop == null ? "连接电脑后同步计时"
                    : "今日确认  喝水 " + desktop.optInt("water_count") + " 次  ·  起身 " + desktop.optInt("move_count") + " 次");
            homeDesktop.setText(desktop == null ? "配对后查看电脑数据"
                    : "观察 " + desktop.optInt("sessions") + " 次  ·  坐姿提醒 " + desktop.optInt("alerts") + " 次");
            homeReview.setText(review != null
                    ? (view.online ? "今日 " : "上次同步 · ") + review.optString("generated_at") + " 已生成"
                    : link == null ? "配对后同步电脑回顾" : view.online ? "今日尚未生成" : "等待电脑同步");
            String today = MovementJournal.dayAgo(0);
            homeActivity.setText("自动确认 " + movement.automatic(today) + " 次  ·  手动确认 " + movement.manual(today) + " 次");
            homeConnection.setText(link == null ? "扫码配对电脑" : view.status);
            homePermissions.setText("通知 " + (PhoneSyncService.notificationsAllowed(this) ? "已开启" : "待授权")
                    + "  ·  走动识别 " + (movement.trackingEnabled() && motionAllowed() ? "已开启" : "已关闭"));
        }
        if (screen == Screen.LINK && status != null) {
            status.setText(pairing ? "正在连接电脑…" : !syncProblem.isEmpty() ? syncProblem
                    : link == null ? "等待配对" : view.status);
        }
        if (healthNotice != null) {
            JSONObject last = view.data.optJSONObject("last_confirmation");
            String info = link == null ? "请先在双端连接配对电脑。" : view.status;
            if (view.online && view.data.optBoolean("quiet")) info += " · 电脑免打扰中";
            if (view.online && last != null) {
                String action = "water".equals(last.optString("kind")) ? "喝水" : "起身活动";
                info += "\n最近确认 · " + (last.optBoolean("demo") ? "测试" : "") + action;
            }
            healthNotice.setText(info);
            waterClock.setText(water);
            moveClock.setText(move);
            renderButton(waterDone, view, "water", "我喝过了");
            renderButton(moveDone, view, "move", "已活动");
            JSONObject demo = PhoneSyncService.event(view.data, "demo");
            boolean show = live(demo) || !PhoneSyncService.pending(prefs, "demo").isEmpty();
            demoStatus.setVisibility(show ? View.VISIBLE : View.GONE);
            demoDone.setVisibility(show ? View.VISIBLE : View.GONE);
            String action = demo != null && "water".equals(demo.optString("kind")) ? "喝水" : "起身";
            demoStatus.setText("测试 · " + action + "提醒");
            renderButton(demoDone, view, "demo", "确认测试" + action);
        }
        if (desktopSummary != null) desktopSummary.setText(desktopText(view));
        if (dailyReview != null) {
            reviewTime.setVisibility(review == null ? View.GONE : View.VISIBLE);
            if (review != null) reviewTime.setText((view.online ? "生成于 " : "上次同步 · 生成于 ")
                    + review.optString("generated_at"));
            dailyReview.setText(review != null ? review.optString("text") : link == null
                    ? "在「双端连接」配对电脑后，可以查看回顾。"
                    : view.online ? "请在电脑首页打开「AI 今日回顾」，点击「生成今日回顾」。"
                    : "连接电脑后同步今日回顾。");
        }
        if (movementHistory != null) {
            StringBuilder rows = new StringBuilder();
            for (int day = 0; day < 7; day++) {
                String date = MovementJournal.dayAgo(day);
                if (day > 0) rows.append('\n');
                rows.append(date.substring(5)).append("    自动 ").append(movement.automatic(date))
                        .append(" 次  ·  手动 ").append(movement.manual(date)).append(" 次");
            }
            movementHistory.setText(rows);
        }
        if (permissionStatus != null) {
            boolean motion = movement.trackingEnabled() && motionAllowed();
            permissionStatus.setText("系统通知 " + (PhoneSyncService.notificationsAllowed(this) ? "已开启" : "未开启")
                    + "\n相机 " + (checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED ? "已授权" : "未授权")
                    + "\n走动识别 " + (!hasMotionSensor() ? "传感器不可用" : motion ? "已开启" : "已关闭"));
            trackingButton.setEnabled(hasMotionSensor());
            trackingButton.setText(motion ? "暂停走动识别" : "开启走动识别");
            autoConfirm.setEnabled(motion);
        }
    }

    private JSONObject desktop(PhoneSyncService.Snapshot view) {
        if (link == null) return null;
        JSONObject current = view.data.optJSONObject("desktop");
        if (current != null && current.has("date")) return current;
        try { return new JSONObject(prefs.getString("desktop_summary", "")); }
        catch (org.json.JSONException ignored) { return null; }
    }

    private String desktopText(PhoneSyncService.Snapshot view) {
        JSONObject data = desktop(view);
        if (data == null) return link == null ? "配对后查看电脑概况。" : "等待电脑同步。";
        return data.optString("date") + (view.online ? " · 今日会话" : " · 上次同步")
                + "\n坐姿守护 " + (data.optBoolean("observing") ? "进行中" : "未开启")
                + "\n观察 " + data.optInt("sessions") + " 次  ·  坐姿提醒 " + data.optInt("alerts") + " 次"
                + "\n有效观察 " + formatTime(data.optInt("valid_seconds"))
                + "  ·  偏离 " + formatTime(data.optInt("deviation_seconds"))
                + "\n喝水确认 " + data.optInt("water_count") + " 次  ·  起身活动 " + data.optInt("move_count") + " 次";
    }

    private static String formatTime(int seconds) {
        return String.format(Locale.ROOT, "%d分%02d秒", seconds / 60, seconds % 60);
    }

    private void startSync() {
        if (!foreground || link == null) return;
        try {
            Intent service = new Intent(this, PhoneSyncService.class);
            if (Build.VERSION.SDK_INT >= 26) startForegroundService(service);
            else startService(service);
            syncProblem = "";
        } catch (IllegalStateException | SecurityException error) {
            syncProblem = "暂时无法开启提醒连接，请返回坐伴后重试。";
        }
    }

    @Override protected void onResume() {
        super.onResume();
        foreground = true;
        startSync();
        ui.removeCallbacks(redraw);
        ui.post(redraw);
        if (preview != null && preview.getHolder().getSurface().isValid()) openCamera(preview.getHolder());
    }

    @Override protected void onPause() {
        foreground = false;
        finishPageTransition();
        ui.removeCallbacks(redraw);
        if (!prefs.getBoolean("background_reminders", true)) stopService(new Intent(this, PhoneSyncService.class));
        stopCamera();
        super.onPause();
    }

    @Override protected void onDestroy() {
        generation++;
        ui.removeCallbacksAndMessages(null);
        work.shutdownNow();
        super.onDestroy();
    }

    @Override public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] results) {
        super.onRequestPermissionsResult(requestCode, permissions, results);
        boolean granted = results.length > 0 && results[0] == PackageManager.PERMISSION_GRANTED;
        if (requestCode == 10) {
            if (granted && screen == Screen.LINK) showScanner();
            else if (!granted && screen == Screen.LINK) syncProblem = "允许相机权限后才能扫码。";
        } else if (requestCode == 11 && granted) {
            movement.setTracking(true);
            startSync();
        } else if (requestCode == 12) {
            startSync();
        }
        render();
    }

    @Override public void onBackPressed() {
        if (screen != Screen.HOME) leaveScreen();
        else super.onBackPressed();
    }

    private void leaveScreen() {
        if (screen == Screen.SCAN) showLink();
        else if (screen == Screen.BREAK) showHealth();
        else showHome();
    }
}
