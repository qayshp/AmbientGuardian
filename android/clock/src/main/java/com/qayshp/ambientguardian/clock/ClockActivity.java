package com.qayshp.ambientguardian.clock;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.view.View;
import android.view.WindowManager;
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

    private final Runnable refresh = new Runnable() {
        @Override public void run() {
            if (!resumed) return;
            render();
            ui.postDelayed(this, controlsVisible ? 250 : 1000 - System.currentTimeMillis() % 1000);
        }
    };

    @Override public void onCreate(Bundle saved) {
        super.onCreate(saved);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        setContentView(R.layout.clock_activity);
        clockPane = findViewById(R.id.clock_pane);
        cameraPane = findViewById(R.id.camera_pane);
        time = findViewById(R.id.clock_time);
        weekday = findViewById(R.id.clock_weekday);
        date = findViewById(R.id.clock_date);
        daypart = findViewById(R.id.clock_daypart);
        cameraStatus = findViewById(R.id.camera_status);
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
        ui.removeCallbacks(refresh);
        if (resumed) refresh.run();
    }

    private void render() {
        boolean active = CaptureService.isActive();
        if (!active) stopping = false;
        if (active) startingUntil = 0;
        if (!controlsVisible) {
            entry.setText(active ? R.string.camera_enabled : R.string.camera_controls);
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
                time.setText(face.time.format(now));
                weekday.setText(face.weekday.format(now));
                date.setText(face.date.format(now));
                daypart.setText(face.daypart.format(now));
                renderedMinute = minute;
            }
            return;
        }
        boolean starting = startingUntil > SystemClock.elapsedRealtime();
        start.setEnabled(!active && !starting && !stopping);
        stop.setEnabled(active || starting);
        String status = CaptureService.status();
        cameraStatus.setContentDescription(status);
        if (status.startsWith("Camera unavailable") || status.startsWith("Stopped\n")) {
            String firstLine = status.split("\n", 2)[0];
            String label = "Stopped".equals(firstLine) ? getString(R.string.camera_stopped) : firstLine;
            if (status.contains("restoration unverified:")) label += getString(R.string.restore_unconfirmed);
            else if (status.contains("restored:")) label += getString(R.string.restore_verified);
            cameraStatus.setText(label);
        } else if (stopping || status.startsWith("Stopping camera")) cameraStatus.setText(R.string.stopping_camera);
        else if (starting) cameraStatus.setText(R.string.starting_camera);
        else if (!active) cameraStatus.setText(R.string.camera_stopped);
        else if (status.contains("Portal framing") && !status.contains("confirmed=true"))
            cameraStatus.setText(R.string.waiting_for_wide);
        else if (status.startsWith("Waiting for full camera geometry")) cameraStatus.setText(R.string.waiting_for_geometry);
        else if (status.startsWith("Opening front camera")) cameraStatus.setText(R.string.starting_camera);
        else cameraStatus.setText(status.contains("confirmed=true") ? R.string.camera_on_wide : R.string.camera_on);
        if (active && !stopping) preview.update();
        else preview.hide();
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
        render();
    }

    private void stopCamera() {
        stopping = CaptureService.isActive();
        startingUntil = 0;
        preview.hide();
        stopService(new Intent(this, CaptureService.class));
        render();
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
        refresh.run();
    }

    @Override protected void onPause() {
        resumed = false;
        ui.removeCallbacks(refresh);
        preview.hide();
        super.onPause();
    }

    @Override protected void onDestroy() {
        preview.close();
        super.onDestroy();
    }
}
