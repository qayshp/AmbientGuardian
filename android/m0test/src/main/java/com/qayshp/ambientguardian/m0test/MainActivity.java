package com.qayshp.ambientguardian.m0test;

import android.app.Activity;
import android.app.PendingIntent;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageInfo;
import android.content.pm.PackageInstaller;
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
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.text.DateFormat;
import java.util.Date;

public final class MainActivity extends Activity {
    static final String PREFS = "m0";
    static final String ACTION_RESULT = "com.qayshp.ambientguardian.m0test.INSTALL_RESULT";
    static final String UPDATE_FILE = "update.apk";
    private static final int PICK_APK = 1;
    private static final int NOTIFICATION_PERMISSION = 2;

    private SharedPreferences prefs;
    private TextView status;

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        prefs = getSharedPreferences(PREFS, MODE_PRIVATE);
        LinearLayout panel = new LinearLayout(this);
        panel.setOrientation(LinearLayout.VERTICAL);
        panel.setPadding(32, 32, 32, 32);

        TextView notice = new TextView(this);
        notice.setText("M0 test app. It installs a newer copy of itself and records a boot start. It has no camera, no network and no account. Use it only for the deployment tests.");
        panel.addView(notice);

        Button install = new Button(this);
        install.setText("Choose a newer APK and install");
        install.setOnClickListener(v -> chooseApk());
        panel.addView(install);

        Button allow = new Button(this);
        allow.setText("Allow installs from this app");
        allow.setOnClickListener(v -> openInstallSetting());
        panel.addView(allow);

        CheckBox startOnBoot = new CheckBox(this);
        startOnBoot.setText("Start the test service after boot (default on)");
        startOnBoot.setChecked(prefs.getBoolean("start_on_boot", true));
        startOnBoot.setOnCheckedChangeListener((box, checked) ->
                prefs.edit().putBoolean("start_on_boot", checked).apply());
        panel.addView(startOnBoot);

        Button start = new Button(this);
        start.setText("Start the test service");
        start.setOnClickListener(v -> startTestService());
        panel.addView(start);

        Button stop = new Button(this);
        stop.setText("Stop the test service");
        stop.setOnClickListener(v -> stopService(new Intent(this, HeartbeatService.class)));
        panel.addView(stop);

        Button clear = new Button(this);
        clear.setText("Clear the recorded log");
        clear.setOnClickListener(v -> {
            prefs.edit().remove("install_result").remove("last_boot_action")
                    .remove("last_boot_time").remove("boot_count").apply();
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
        render();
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
                    .append(versionCode(info)).append(")\n");
        }
        text.append("Install permission: ").append(canInstall() ? "allowed" : "blocked").append('\n');
        text.append("Service: ").append(prefs.getString("service_state", "not started")).append('\n');
        text.append("Boot and update events: ").append(prefs.getInt("boot_count", 0)).append('\n');
        String action = prefs.getString("last_boot_action", null);
        if (action != null) {
            text.append("Last event: ").append(action).append(" at ")
                    .append(prefs.getString("last_boot_time", "?")).append('\n');
        }
        File update = updateFile();
        if (update != null && update.isFile()) {
            PackageInfo archive = getPackageManager()
                    .getPackageArchiveInfo(update.getAbsolutePath(), 0);
            text.append("App folder update.apk: ");
            text.append(archive == null ? "not a readable APK"
                    : archive.versionName + " (" + versionCode(archive) + ")");
            text.append('\n');
        }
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
            install(staged);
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
        if (uri == null) return;
        File target = new File(getCacheDir(), UPDATE_FILE);
        try (InputStream in = getContentResolver().openInputStream(uri);
             FileOutputStream out = new FileOutputStream(target)) {
            if (in == null) throw new IllegalStateException("The picker returned no data.");
            byte[] buffer = new byte[64 * 1024];
            int read;
            while ((read = in.read(buffer)) > 0) out.write(buffer, 0, read);
        } catch (Exception e) {
            toast("Could not read the chosen file: " + e.getClass().getSimpleName());
            return;
        }
        install(target);
    }

    private void install(File apk) {
        PackageManager manager = getPackageManager();
        PackageInfo archive = manager.getPackageArchiveInfo(apk.getAbsolutePath(), 0);
        if (archive == null) {
            toast("This file is not a readable APK.");
            return;
        }
        if (!getPackageName().equals(archive.packageName)) {
            toast("This APK is for " + archive.packageName + ".");
            return;
        }
        long installed = 0;
        try {
            installed = versionCode(manager.getPackageInfo(getPackageName(), 0));
        } catch (PackageManager.NameNotFoundException ignored) {
            // Treat a missing self as version zero.
        }
        long offered = versionCode(archive);
        if (offered <= installed) {
            toast("Not newer: versionCode " + offered + " is not above " + installed + ".");
            return;
        }
        PackageInstaller installer = manager.getPackageInstaller();
        PackageInstaller.SessionParams params =
                new PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL);
        if (Build.VERSION.SDK_INT >= 31) {
            params.setRequireUserAction(PackageInstaller.SessionParams.USER_ACTION_REQUIRED);
        }
        try {
            int id = installer.createSession(params);
            try (PackageInstaller.Session session = installer.openSession(id)) {
                try (InputStream in = new FileInputStream(apk);
                     OutputStream out = session.openWrite("m0.apk", 0, apk.length())) {
                    byte[] buffer = new byte[64 * 1024];
                    int read;
                    while ((read = in.read(buffer)) > 0) out.write(buffer, 0, read);
                    session.fsync(out);
                }
                session.commit(resultIntent(id, archive.versionName + " (" + offered + ")").getIntentSender());
            }
            prefs.edit().putString("install_result", "System prompt requested at " + now()).apply();
            toast("Opening the system installer.");
            render();
        } catch (Exception e) {
            toast("Install did not start: " + e.getClass().getSimpleName());
        }
    }

    private PendingIntent resultIntent(int sessionId, String label) {
        Intent intent = new Intent(this, InstallResultReceiver.class);
        intent.setAction(ACTION_RESULT);
        intent.putExtra("label", label);
        int flags = PendingIntent.FLAG_UPDATE_CURRENT;
        if (Build.VERSION.SDK_INT >= 31) flags |= PendingIntent.FLAG_MUTABLE;
        return PendingIntent.getBroadcast(this, sessionId, intent, flags);
    }

    private void startTestService() {
        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(
                android.Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{android.Manifest.permission.POST_NOTIFICATIONS},
                    NOTIFICATION_PERMISSION);
            return;
        }
        HeartbeatService.start(this);
        prefs.edit().putString("service_state", "started at " + now()).apply();
        toast("Test service started.");
        render();
    }

    @Override public void onRequestPermissionsResult(int request, String[] names, int[] results) {
        super.onRequestPermissionsResult(request, names, results);
        if (request == NOTIFICATION_PERMISSION) startTestService();
    }

    private boolean canInstall() {
        return Build.VERSION.SDK_INT < 26 || getPackageManager().canRequestPackageInstalls();
    }

    private void openInstallSetting() {
        if (Build.VERSION.SDK_INT < 26) {
            toast("This Android version installs from any app.");
            return;
        }
        Intent intent = new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                Uri.parse("package:" + getPackageName()));
        try {
            startActivity(intent);
        } catch (RuntimeException e) {
            toast("Open Settings > Apps > Special access > Install unknown apps.");
        }
    }

    private static long versionCode(PackageInfo info) {
        if (Build.VERSION.SDK_INT >= 28) return info.getLongVersionCode();
        return info.versionCode;
    }

    private static String now() {
        return DateFormat.getDateTimeInstance().format(new Date());
    }

    private void toast(String message) {
        Toast.makeText(this, message, Toast.LENGTH_LONG).show();
    }
}
