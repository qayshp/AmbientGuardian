package com.qayshp.ambientguardian.m0test;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;

import java.text.DateFormat;
import java.util.Date;

public final class BootReceiver extends BroadcastReceiver {
    @Override public void onReceive(Context context, Intent intent) {
        String action = intent.getAction();
        boolean boot = Intent.ACTION_BOOT_COMPLETED.equals(action);
        if (!boot && !Intent.ACTION_MY_PACKAGE_REPLACED.equals(action)) return;
        SharedPreferences prefs = context.getSharedPreferences(MainActivity.PREFS, Context.MODE_PRIVATE);
        String event = boot ? "boot" : "replacement";
        prefs.edit()
                .putString(event + "_time", DateFormat.getDateTimeInstance().format(new Date()))
                .putInt(event + "_count", prefs.getInt(event + "_count", 0) + 1)
                .apply();
        if (boot && prefs.getBoolean("start_on_boot", false)) HeartbeatService.start(context);
    }
}
