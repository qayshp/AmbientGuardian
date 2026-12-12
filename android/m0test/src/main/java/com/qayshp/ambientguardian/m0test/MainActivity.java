package com.qayshp.ambientguardian.m0test;

import android.app.Activity;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.Settings;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import java.io.File;

public final class MainActivity extends Activity {
    static final String PREFS = "m0";
    static final String ACTION_RESULT = "com.qayshp.ambientguardian.m0test.INSTALL_RESULT";
    static final String UPDATE_FILE = "update.apk";
    private static final int PICK_APK = 1;
    static final int NOTIFICATION_PERMISSION = 2;

    private SharedPreferences prefs;
    private TextView status;
    private final SharedPreferences.OnSharedPreferenceChangeListener refresh =
            (preferences, key) -> render();

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        prefs = getSharedPreferences(PREFS, MODE_PRIVATE);
        LinearLayout panel = new LinearLayout(this);
        panel.setOrientation(LinearLayout.VERTICAL);
        panel.setPadding(32, 32, 32, 32);

        TextView notice = new TextView(this);
        notice.setText(R.string.notice);
        panel.addView(notice);

        Button install = new Button(this);
        install.setText(R.string.install);
        install.setOnClickListener(v -> chooseApk());
        panel.addView(install);

        Button allow = new Button(this);
        allow.setText(R.string.allow);
        allow.setOnClickListener(v -> openInstallSetting());
        panel.addView(allow);

        CheckBox startOnBoot = new CheckBox(this);
        startOnBoot.setText(R.string.start_on_boot);
        startOnBoot.setChecked(prefs.getBoolean("start_on_boot", false));
        startOnBoot.setOnCheckedChangeListener((box, checked) ->
                prefs.edit().putBoolean("start_on_boot", checked).apply());
        panel.addView(startOnBoot);

        Button start = new Button(this);
        start.setText(R.string.start);
        start.setOnClickListener(v -> startTestService());
        panel.addView(start);

        Button stop = new Button(this);
        stop.setText(R.string.stop);
        stop.setOnClickListener(v -> {
            startOnBoot.setChecked(false);
            stopService(new Intent(this, HeartbeatService.class));
        });
        panel.addView(stop);

        Button clear = new Button(this);
        clear.setText(R.string.clear);
        clear.setOnClickListener(v -> {
            prefs.edit().remove("install_result").remove("service_state")
                    .remove("boot_time").remove("boot_count")
                    .remove("replacement_time").remove("replacement_count").apply();
            render();
        });
        panel.addView(clear);

        status = new TextView(this);
        status.setTextIsSelectable(true);
        panel.addView(status);

        ScrollView scroller = new ScrollView(this);
        scroller.addView(panel);
        setContentView(scroller);
    }

    @Override protected void onResume() {
        super.onResume();
        prefs.registerOnSharedPreferenceChangeListener(refresh);
        render();
    }

    @Override protected void onPause() {
        prefs.unregisterOnSharedPreferenceChangeListener(refresh);
        super.onPause();
    }

    private void render() {
        PackageInfo info = null;
        try {
            info = getPackageManager().getPackageInfo(getPackageName(), 0);
        } catch (PackageManager.NameNotFoundException ignored) {
            // The app cannot be missing itself. Keep the screen usable if it is.
        }
        StringBuilder text = new StringBuilder();
        text.append("Package: ").append(getPackageName()).append('\n');
        if (info != null) {
            text.append("Installed: ").append(info.versionName).append(" (")
                    .append(info.getLongVersionCode()).append(")\n");
        }
        text.append("Install permission: ").append(canInstall() ? "allowed" : "blocked").append('\n');
        text.append("Last service event: ").append(prefs.getString("service_state", "not started")).append('\n');
        text.append("Boots: ").append(prefs.getInt("boot_count", 0))
                .append("   Last: ").append(prefs.getString("boot_time", "none")).append('\n');
        text.append("Replacements: ").append(prefs.getInt("replacement_count", 0))
                .append("   Last: ").append(prefs.getString("replacement_time", "none")).append('\n');
        File update = updateFile();
        if (update != null && update.isFile()) text.append("App folder update.apk available\n");
        String result = prefs.getString("install_result", null);
        text.append("Last install: ").append(result == null ? "none yet" : result).append('\n');
        text.append("\nA newer build needs a higher versionCode. Build it with -Pm0VersionCode=2.");
        status.setText(text.toString());
    }

    private void chooseApk() {
        if (!canInstall()) {
            toast("Allow installs from this app first.");
            openInstallSetting();
            return;
        }
        File staged = updateFile();
        if (staged != null && staged.isFile()) {
            TestInstaller.submit(getApplicationContext(), Uri.fromFile(staged));
            return;
        }
        Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        intent.addCategory(Intent.CATEGORY_OPENABLE);
        intent.setType("*/*");
        try {
            startActivityForResult(intent, PICK_APK);
        } catch (RuntimeException e) {
            toast("No file picker is available. Copy the APK to the app folder.");
        }
    }

    private File updateFile() {
        File folder = getExternalFilesDir(null);
        return folder == null ? null : new File(folder, UPDATE_FILE);
    }

    @Override protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        if (request != PICK_APK || result != RESULT_OK || data == null) return;
        Uri uri = data.getData();
        if (uri != null && "content".equals(uri.getScheme())) {
            TestInstaller.submit(getApplicationContext(), uri);
        }
    }

    private void startTestService() {
        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(
                android.Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{android.Manifest.permission.POST_NOTIFICATIONS},
                    NOTIFICATION_PERMISSION);
            return;
        }
        HeartbeatService.start(this);
    }

    @Override public void onRequestPermissionsResult(int request, String[] names, int[] results) {
        super.onRequestPermissionsResult(request, names, results);
        if (request != NOTIFICATION_PERMISSION) return;
        if (results.length != 0 && results[0] == PackageManager.PERMISSION_GRANTED) {
            HeartbeatService.start(this);
        } else {
            prefs.edit().putString("service_state", "notification permission denied").apply();
        }
    }

    private boolean canInstall() {
        return getPackageManager().canRequestPackageInstalls();
    }

    private void openInstallSetting() {
        Intent intent = new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                Uri.parse("package:" + getPackageName()));
        try {
            startActivity(intent);
        } catch (RuntimeException e) {
            toast("Open Settings > Apps > Special access > Install unknown apps.");
        }
    }

    private void toast(String message) {
        Toast.makeText(this, message, Toast.LENGTH_LONG).show();
    }
}
