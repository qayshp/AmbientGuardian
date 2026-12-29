package com.qayshp.ambientguardian.clock;

import android.app.AlarmManager;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.SystemClock;

/** One outstanding process watchdog. Never open a camera from a receiver. */
public final class Recovery extends BroadcastReceiver {
    private static final String CHECK = "clock.check";
    private static ClockActivity visible;
    private static long since;
    static SharedPreferences prefs(Context c) {
        return c.getSharedPreferences("clockRecovery", Context.MODE_PRIVATE);
    }

    static boolean enabled(Context c) {
        return prefs(c).getBoolean("enabled", false);
    }

    static boolean consumeLive(Context c) {
        SharedPreferences p = prefs(c);
        if (!p.contains("live")) return false;
        Object saved = p.getAll().get("live");
        return p.edit().remove("live").commit() && saved instanceof Long && (Long) saved >= 0
                && (Long) saved == com.qayshp.ambientguardian.node.CaptureService.installation(c);
    }

    static void configure(ClockActivity c, boolean on) {
        prefs(c).edit().putBoolean("enabled", on).putInt("tries", 0)
                .remove("live").commit();
        watch(c, on);
    }

    static void watch(ClockActivity c, boolean on) {
        if (!on && visible != null && visible != c) return;
        visible = on ? c : null;
        since = SystemClock.elapsedRealtime();
        schedule(c, on && enabled(c));
    }

    private static void schedule(Context c, boolean on) {
        AlarmManager alarms = c.getSystemService(AlarmManager.class);
        PendingIntent check = PendingIntent.getBroadcast(c, 0,
                new Intent(c, Recovery.class).setAction(CHECK), PendingIntent.FLAG_IMMUTABLE);
        if (on) alarms.set(AlarmManager.ELAPSED_REALTIME, SystemClock.elapsedRealtime() + 30000, check);
        else alarms.cancel(check);
    }

    @Override public void onReceive(Context c, Intent intent) {
        boolean boot = Intent.ACTION_BOOT_COMPLETED.equals(intent.getAction());
        if ((!boot && !CHECK.equals(intent.getAction())) || !enabled(c)) return;
        SharedPreferences p = prefs(c);
        if (visible != null) {
            if (SystemClock.elapsedRealtime() - since >= 60000 && p.getInt("tries", 0) != 0)
                p.edit().putInt("tries", 0).commit();
            schedule(c, true);
            return;
        }
        int tries = boot ? 0 : p.getInt("tries", 0);
        if (tries >= 3 || !p.edit().putInt("tries", tries + 1).commit()) return;
        schedule(c, tries < 2);
        try {
            c.startActivity(new Intent(c, ClockActivity.class)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP));
        } catch (SecurityException | IllegalStateException blocked) {
            // Some builds require a manual foreground launch. Never bypass that policy.
        }
    }
}
