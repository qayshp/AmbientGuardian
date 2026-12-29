package com.qayshp.ambientguardian.clock;

import android.Manifest;
import android.app.Activity;
import android.app.Instrumentation;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.SystemClock;
import com.qayshp.ambientguardian.node.CaptureService;

/** Three fresh processes on the CI emulator. Neither recovery option is ever enabled. */
final class RecoveryProbe {
    private static final String GUARD = "stopProbe";
    private static final String CASE = "camera-free-v1";

    private static void require(boolean result, String reason) {
        if (!result) throw new AssertionError(reason);
    }

    static void run(Instrumentation test, String phase) {
        Context c = test.getTargetContext();
        require(("ranchu".equals(Build.HARDWARE) || "goldfish".equals(Build.HARDWARE))
                && "com.qayshp.ambientguardian.clock".equals(c.getPackageName()), "CI emulator only");
        require(c.checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_DENIED,
                "Camera must be disarmed");
        SharedPreferences prefs = Recovery.prefs(c);
        java.io.File proof = new java.io.File(c.getNoBackupFilesDir(), "camera-resume.once");
        long stamp = CaptureService.installation(c);
        require(stamp >= 0 && !CaptureService.isActive(), "Expected an idle test installation");
        require(!prefs.contains("enabled") && !prefs.contains("camera"), "Unexpected recovery options");
        if ("seed".equals(phase)) {
            require(prefs.getAll().isEmpty(), "Expected a new emulator profile");
            // A synthetic marker, no opt-ins and no service request. Verify it survives
            // the intervening process stop before testing explicit cancellation.
            require(prefs.edit().putString(GUARD, CASE).putLong("live", stamp).commit(), "Seed failed");
            try {
                require(proof.createNewFile(), "Proof setup failed");
            } catch (java.io.IOException error) {
                throw new AssertionError(error);
            }
            return;
        }
        require(CASE.equals(prefs.getString(GUARD, "")), "Missing same-profile witness");
        if ("stop".equals(phase)) {
            require(proof.isFile() && prefs.getLong("live", -1) == stamp, "Control marker did not survive");
            Activity clock = test.startActivitySync(new Intent(c, ClockActivity.class)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
            try {
                test.waitForIdleSync();
                require(prefs.getLong("live", -1) == stamp, "Ineligible launch consumed the control");
                Intent stop = new Intent(c, CaptureService.class).setAction(CaptureService.ACTION_STOP);
                require(c.startService(stop) != null, "Stop delivery failed");
                long end = SystemClock.elapsedRealtime() + 5000;
                while (prefs.contains("live") && SystemClock.elapsedRealtime() < end)
                    SystemClock.sleep(40);
                require(!prefs.contains("live") && !proof.exists(), "Stop was not handled");
            } finally {
                test.runOnMainSync(clock::finish);
            }
        } else if ("verify".equals(phase)) {
            require(!prefs.contains("live") && !proof.exists() && !Recovery.consumeLive(c),
                    "Marker returned after Stop");
            require(prefs.edit().remove(GUARD).commit(), "Witness cleanup failed");
        } else throw new AssertionError("Unknown recovery check");
        require(!CaptureService.isActive() && c.checkSelfPermission(Manifest.permission.CAMERA)
                == PackageManager.PERMISSION_DENIED, "Camera state changed");
    }
}
