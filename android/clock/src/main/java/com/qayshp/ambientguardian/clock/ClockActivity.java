package com.qayshp.ambientguardian.clock;

import android.Manifest;
import android.app.Activity;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.text.TextUtils;
import android.view.View;
import android.view.WindowManager;
import android.view.accessibility.AccessibilityNodeInfo;
import android.widget.Button;
import android.widget.TextView;
import android.widget.Toast;
import com.qayshp.ambientguardian.node.CaptureService;
import com.qayshp.ambientguardian.node.PortalFraming;
import java.util.ArrayList;
import java.util.Date;
import java.util.Locale;
import java.util.TimeZone;

public final class ClockActivity extends Activity {
    private static final int CAMERA_PERMISSIONS = 1;
    private final Handler ui = new Handler(Looper.getMainLooper());
    private View clockPane, cameraPane;
    private TextView time, weekday, date, daypart, cameraStatus;
    private Button entry, start, stop;
    private CameraPreview preview;
    private ClockFace face;
    private String zoneId;
    private long renderedMinute = Long.MIN_VALUE;
    private boolean controlsVisible, resumed, stopping;
    private long startingUntil;
    private final BroadcastReceiver timeChanged = new BroadcastReceiver() {
        @Override public void onReceive(Context context, Intent intent) {
            renderedMinute = Long.MIN_VALUE;
            if (!controlsVisible) refreshNow();
        }
    };

    private final Runnable refresh = new Runnable() {
        @Override public void run() {
            if (!resumed) return;
            boolean active = CaptureService.isActive();
            render(active);
            boolean pending = startingUntil > SystemClock.elapsedRealtime() || stopping;
            if (controlsVisible) {
                if (active || pending) ui.postDelayed(this, 250);
            } else {
                long toMinute = 60000 - System.currentTimeMillis() % 60000;
                ui.postDelayed(this, active || pending ? Math.min(2000, toMinute) : toMinute);
            }
        }
    };

    @Override public void onCreate(Bundle saved) {
        super.onCreate(saved);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        setContentView(R.layout.clock_activity);
        View root = findViewById(R.id.clock_root);
        // Portal Go's unreported Control Center intercepts the bottom 25 px at 160 dpi.
        int portalClearance = PortalFraming.isSupportedDevice()
                ? Math.round(32 * getResources().getDisplayMetrics().density) : 0;
        root.setOnApplyWindowInsetsListener((view, insets) -> {
            int bottom = Math.max(portalClearance, insets.getSystemWindowInsetBottom());
            if (Build.VERSION.SDK_INT >= 29) bottom = Math.max(bottom, insets.getSystemGestureInsets().bottom);
            view.setPadding(insets.getSystemWindowInsetLeft(), insets.getSystemWindowInsetTop(),
                    insets.getSystemWindowInsetRight(), bottom);
            return insets.consumeSystemWindowInsets();
        });
        clockPane = findViewById(R.id.clock_pane);
        cameraPane = findViewById(R.id.camera_pane);
        time = findViewById(R.id.clock_time);
        weekday = findViewById(R.id.clock_weekday);
        date = findViewById(R.id.clock_date);
        daypart = findViewById(R.id.clock_daypart);
        cameraStatus = findViewById(R.id.camera_status);
        // Sampling diagnostics is read-only. Updating a description on each camera callback
        // would send accessibility-change events even when the visible status stays the same.
        cameraStatus.setAccessibilityDelegate(new View.AccessibilityDelegate() {
            @Override public void onInitializeAccessibilityNodeInfo(View host, AccessibilityNodeInfo info) {
                super.onInitializeAccessibilityNodeInfo(host, info);
                info.setContentDescription(CaptureService.status());
            }
        });
        entry = findViewById(R.id.camera_entry);
        start = findViewById(R.id.camera_start);
        stop = findViewById(R.id.camera_stop);
        preview = new CameraPreview(findViewById(R.id.preview_image), findViewById(R.id.preview_status), ui);
        PortalFraming.install();
        entry.setOnClickListener(v -> showControls(true));
        findViewById(R.id.back_to_clock).setOnClickListener(v -> showControls(false));
        start.setOnClickListener(v -> requestCamera());
        stop.setOnClickListener(v -> stopCamera());
        boolean openControls = saved == null ? getIntent().getBooleanExtra("show_camera_controls", false)
                : saved.getBoolean("controls");
        showControls(openControls);
    }

    private void showControls(boolean show) {
        controlsVisible = show;
        if (show) getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        else {
            preview.hide();
            getWindow().clearFlags(WindowManager.LayoutParams.FLAG_SECURE);
        }
        clockPane.setVisibility(show ? View.GONE : View.VISIBLE);
        cameraPane.setVisibility(show ? View.VISIBLE : View.GONE);
        refreshNow();
    }

    private void refreshNow() {
        ui.removeCallbacks(refresh);
        if (resumed) refresh.run();
    }

    static void setTextIfChanged(TextView view, CharSequence text) {
        if (!TextUtils.equals(view.getText(), text)) view.setText(text);
    }

    private void render(boolean active) {
        if (!active) stopping = false;
        if (active) startingUntil = 0;
        if (!controlsVisible) {
            setTextIfChanged(entry, getText(active ? R.string.camera_enabled : R.string.camera_controls));
            long wallTime = System.currentTimeMillis();
            String currentZone = TimeZone.getDefault().getID();
            if (!currentZone.equals(zoneId)) {
                Locale locale = getResources().getConfiguration().getLocales().get(0);
                face = new ClockFace(locale, currentZone);
                zoneId = currentZone;
                renderedMinute = Long.MIN_VALUE;
            }
            long minute = Math.floorDiv(wallTime, 60000);
            if (renderedMinute != minute) {
                Date now = new Date(wallTime);
                setTextIfChanged(time, face.time.format(now));
                setTextIfChanged(weekday, face.weekday.format(now));
                setTextIfChanged(date, face.date.format(now));
                setTextIfChanged(daypart, face.daypart.format(now));
                renderedMinute = minute;
            }
            return;
        }
        boolean starting = startingUntil > SystemClock.elapsedRealtime();
        boolean canStart = !active && !starting && !stopping;
        boolean canStop = active || starting;
        if (start.isEnabled() != canStart) start.setEnabled(canStart);
        if (stop.isEnabled() != canStop) stop.setEnabled(canStop);
        String status = CaptureService.status();
        setTextIfChanged(cameraStatus, statusLabel(status, active, starting));
        if (active && !stopping) preview.update();
        else preview.hide();
    }

    private CharSequence statusLabel(String status, boolean active, boolean starting) {
        if (status.startsWith("Camera unavailable") || status.startsWith("Stopped\n")) {
            String firstLine = status.split("\n", 2)[0];
            String label = "Stopped".equals(firstLine) ? getString(R.string.camera_stopped) : firstLine;
            if (status.contains("restoration unverified:")) label += getString(R.string.restore_unconfirmed);
            else if (status.contains("restored:")) label += getString(R.string.restore_verified);
            return label;
        }
        if (stopping || status.startsWith("Stopping camera")) return getText(R.string.stopping_camera);
        if (starting) return getText(R.string.starting_camera);
        if (!active) return getText(R.string.camera_stopped);
        if (status.contains("Portal framing") && !status.contains("confirmed=true"))
            return getText(R.string.waiting_for_wide);
        if (status.startsWith("Waiting for full camera geometry")) return getText(R.string.waiting_for_geometry);
        if (status.startsWith("Opening front camera")) return getText(R.string.starting_camera);
        return getText(status.contains("confirmed=true") ? R.string.camera_on_wide : R.string.camera_on);
    }

    private void requestCamera() {
        ArrayList<String> needed = new ArrayList<>();
        if (checkSelfPermission(Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED)
            needed.add(Manifest.permission.CAMERA);
        if (Build.VERSION.SDK_INT >= 33 &&
                checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED)
            needed.add(Manifest.permission.POST_NOTIFICATIONS);
        if (needed.isEmpty()) startCamera();
        else requestPermissions(needed.toArray(new String[0]), CAMERA_PERMISSIONS);
    }

    @Override public void onRequestPermissionsResult(int request, String[] names, int[] results) {
        super.onRequestPermissionsResult(request, names, results);
        if (request != CAMERA_PERMISSIONS || !controlsVisible || results.length == 0) return;
        for (int grant : results) {
            if (grant != PackageManager.PERMISSION_GRANTED) {
                Toast.makeText(this, R.string.permission_required, Toast.LENGTH_LONG).show();
                return;
            }
        }
        startCamera();
    }

    private void startCamera() {
        Intent intent = new Intent(this, CaptureService.class);
        intent.putExtra(CaptureService.EXTRA_PORTAL_WIDE, PortalFraming.isSupportedDevice());
        try {
            startForegroundService(intent);
            startingUntil = SystemClock.elapsedRealtime() + 5000;
        } catch (SecurityException | IllegalStateException e) {
            Toast.makeText(this, R.string.camera_start_failed, Toast.LENGTH_LONG).show();
        }
        refreshNow();
    }

    private void stopCamera() {
        stopping = CaptureService.isActive();
        startingUntil = 0;
        preview.hide();
        startService(new Intent(this, CaptureService.class).setAction(CaptureService.ACTION_STOP));
        refreshNow();
    }

    @Override protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        if (intent.getBooleanExtra("show_camera_controls", false)) showControls(true);
    }

    @Override public void onBackPressed() {
        if (controlsVisible) showControls(false);
        else super.onBackPressed();
    }

    @Override protected void onSaveInstanceState(Bundle state) {
        super.onSaveInstanceState(state);
        state.putBoolean("controls", controlsVisible);
    }

    @Override protected void onResume() {
        super.onResume();
        resumed = true;
        renderedMinute = Long.MIN_VALUE;
        IntentFilter changes = new IntentFilter(Intent.ACTION_TIME_CHANGED);
        changes.addAction(Intent.ACTION_TIMEZONE_CHANGED);
        registerReceiver(timeChanged, changes);
        refreshNow();
    }

    @Override protected void onPause() {
        resumed = false;
        unregisterReceiver(timeChanged);
        ui.removeCallbacks(refresh);
        preview.hide();
        super.onPause();
    }

    @Override protected void onDestroy() {
        preview.close();
        super.onDestroy();
    }
}
