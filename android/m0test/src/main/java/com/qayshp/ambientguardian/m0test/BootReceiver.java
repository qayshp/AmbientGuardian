package com.qayshp.ambientguardian.m0test;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;

import java.text.DateFormat;
import java.util.Date;

public final class BootReceiver extends BroadcastReceiver {
    @Override public void onReceive(Context context, Intent intent) {
        SharedPreferences prefs = context.getSharedPreferences(MainActivity.PREFS, Context.MODE_PRIVATE);
        String action = intent.getAction() == null ? "unknown" : intent.getAction();
        prefs.edit()
                .putString("last_boot_action", action)
                .putString("last_boot_time", DateFormat.getDateTimeInstance().format(new Date()))
                .putInt("boot_count", prefs.getInt("boot_count", 0) + 1)
                .apply();
        if (prefs.getBoolean("start_on_boot", true)) HeartbeatService.start(context);
    }
}
