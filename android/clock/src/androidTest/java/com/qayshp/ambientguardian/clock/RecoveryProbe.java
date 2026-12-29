package com.qayshp.ambientguardian.clock;

import android.Manifest;
import android.app.Activity;
import android.app.Instrumentation;
import android.app.PendingIntent;
import android.content.Context;
import android.content.ContextWrapper;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.SystemClock;
import com.qayshp.ambientguardian.node.CaptureService;
import com.qayshp.ambientguardian.node.ResumeMarker;

/** Fresh processes on the CI emulator. Neither recovery option is ever enabled. */
final class RecoveryProbe {
    private static final String GUARD = "stopProbe";
    private static final String CASE = "camera-free-v2";

    private static void require(boolean result, String reason) {
        if (!result) throw new AssertionError(reason);
    }

    // Interrupt the real two-part clear after file deletion, before preferences
    // can be acquired. Do not add a fault switch to the shipping service.
    private static final class InterruptedClear extends Error {}

    private static void interrupt(Context c) {
        try {
            ResumeMarker.clear(new ContextWrapper(c) {
                @Override public SharedPreferences getSharedPreferences(String name, int mode) {
                    require("clockRecovery".equals(name), "Wrong preference file");
                    throw new InterruptedClear();
                }
            }, null);
            throw new AssertionError("Interruption point not reached");
        } catch (InterruptedClear expected) {
            // Leave the partial state for the next instrumentation process.
        }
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
        boolean seed = "seed".equals(phase);
        if (!seed) require(CASE.equals(prefs.getString(GUARD, "")), "Missing same-profile witness");
        if (seed || "reseed".equals(phase)) {
            if (seed) {
                require(prefs.getAll().isEmpty(), "Expected a new emulator profile");
            } else {
                require(!proof.exists() && prefs.getLong("live", -1) == stamp,
                        "Interrupted clear did not leave just the preference");
                require(!Recovery.consumeLive(c) && !prefs.contains("live") && !proof.exists(),
                        "Partial state was retained");
            }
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
        if (!"verify".equals(phase))
            require(proof.isFile() && prefs.getLong("live", -1) == stamp, "Control marker did not survive");
        if ("interrupt".equals(phase)) {
            interrupt(c);
            require(!proof.exists() && prefs.getLong("live", -1) == stamp, "Wrong interruption point");
        } else if ("cancel".equals(phase) || "stop".equals(phase)) {
            Activity clock = test.startActivitySync(new Intent(c, ClockActivity.class)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
            try {
                test.waitForIdleSync();
                require(prefs.getLong("live", -1) == stamp, "Ineligible launch consumed the control");
                Intent stop = new Intent(c, CaptureService.class).setAction(CaptureService.ACTION_STOP);
                PendingIntent action = PendingIntent.getService(c, 1, stop,
                        PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
                boolean cancel = "cancel".equals(phase);
                if (cancel) action.cancel();
                try {
                    action.send();
                    require(!cancel, "Cancelled action unexpectedly sent");
                } catch (PendingIntent.CanceledException error) {
                    require(cancel, "Stop delivery failed");
                }
                if (cancel) {
                    require(proof.isFile() && prefs.getLong("live", -1) == stamp,
                            "An undelivered Stop must not count as handled");
                } else {
                    long end = SystemClock.elapsedRealtime() + 5000;
                    while (prefs.contains("live") && SystemClock.elapsedRealtime() < end)
                        SystemClock.sleep(40);
                    require(!prefs.contains("live") && !proof.exists(), "Stop was not handled");
                }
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
