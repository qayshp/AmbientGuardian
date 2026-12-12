package com.qayshp.ambientguardian.m0test;

import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageInfo;
import android.content.pm.PackageInstaller;
import android.content.pm.PackageManager;
import android.content.pm.Signature;
import android.net.Uri;
import android.os.Build;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.concurrent.atomic.AtomicBoolean;

/** Only the installed M0 package, signed with the same single test key. */
final class TestInstaller {
    static final int MAX_BYTES = 8 * 1024 * 1024;
    private static final AtomicBoolean busy = new AtomicBoolean();

    static void submit(Context context, Uri source) {
        if (!busy.compareAndSet(false, true)) return;
        SharedPreferences prefs = context.getSharedPreferences(MainActivity.PREFS, Context.MODE_PRIVATE);
        prefs.edit().remove("session_id").putString("install_result", "Checking APK").apply();
        new Thread(() -> {
            File copy = null;
            try {
                // Neither a picker URI nor external app storage is a stable source.
                copy = File.createTempFile("test-", ".apk", context.getCacheDir());
                try (InputStream in = context.getContentResolver().openInputStream(source);
                     OutputStream out = new FileOutputStream(copy)) {
                    if (in == null) throw new IOException("Missing input");
                    copyLimited(in, out);
                }
                install(context, prefs, copy);
            } catch (Exception e) {
                String reason = e instanceof IllegalArgumentException
                        ? e.getMessage() : e.getClass().getSimpleName();
                prefs.edit().remove("session_id").putString("install_result", "Install did not start. " + reason).apply();
            } finally {
                if (copy != null) copy.delete();
                busy.set(false);
            }
        }, "m0-apk").start();
    }

    static void copyLimited(InputStream in, OutputStream out) throws IOException {
        byte[] buffer = new byte[64 * 1024];
        int total = 0;
        int read;
        while ((read = in.read(buffer)) != -1) {
            total += read;
            if (total > MAX_BYTES) throw new IllegalArgumentException("APK exceeds 8 MiB.");
            out.write(buffer, 0, read);
        }
        if (total == 0) throw new IllegalArgumentException("Empty APK.");
    }

    private static Signature signer(PackageInfo info) {
        Signature[] signers = info.signingInfo == null ? null : info.signingInfo.getApkContentsSigners();
        if (signers == null || signers.length != 1 || signers[0] == null) {
            throw new IllegalArgumentException("Expected one readable signer.");
        }
        return signers[0];
    }

    static void checkUpdate(PackageInfo installed, PackageInfo archive) {
        if (archive == null || !installed.packageName.equals(archive.packageName)) {
            throw new IllegalArgumentException("Choose an M0 test APK.");
        }
        if (archive.getLongVersionCode() <= installed.getLongVersionCode()) {
            throw new IllegalArgumentException("Choose a higher version code.");
        }
        if (!signer(installed).equals(signer(archive))) {
            throw new IllegalArgumentException("Signing certificate mismatch.");
        }
    }

    private static void install(Context context, SharedPreferences prefs, File apk) throws Exception {
        PackageManager manager = context.getPackageManager();
        int flags = PackageManager.GET_SIGNING_CERTIFICATES;
        PackageInfo archive = manager.getPackageArchiveInfo(apk.getAbsolutePath(), flags);
        checkUpdate(manager.getPackageInfo(context.getPackageName(), flags), archive);
        PackageInstaller installer = manager.getPackageInstaller();
        PackageInstaller.SessionParams params =
                new PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL);
        params.setAppPackageName(context.getPackageName());
        if (Build.VERSION.SDK_INT >= 31) {
            params.setRequireUserAction(PackageInstaller.SessionParams.USER_ACTION_REQUIRED);
        }
        int id = installer.createSession(params);
        boolean committed = false;
        try (PackageInstaller.Session session = installer.openSession(id)) {
            try (InputStream in = new FileInputStream(apk);
                 OutputStream out = session.openWrite("m0.apk", 0, apk.length())) {
                copyLimited(in, out);
                session.fsync(out);
            }
            Intent result = new Intent(context, InstallResultReceiver.class)
                    .setAction(MainActivity.ACTION_RESULT)
                    .putExtra("session_id", id)
                    .putExtra("label", archive.versionName + " (" + archive.getLongVersionCode() + ")");
            int pendingFlags = PendingIntent.FLAG_UPDATE_CURRENT;
            if (Build.VERSION.SDK_INT >= 31) pendingFlags |= PendingIntent.FLAG_MUTABLE;
            PendingIntent callback = PendingIntent.getBroadcast(context, id, result, pendingFlags);
            prefs.edit().putInt("session_id", id).putString("install_result",
                    "Submitting to Android. Waiting for installer result.").apply();
            session.commit(callback.getIntentSender());
            committed = true;
        } finally {
            if (!committed) installer.abandonSession(id);
        }
    }
}
