package com.qayshp.ambientguardian.m0test;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.os.Build;
import android.os.IBinder;

import java.text.DateFormat;
import java.util.Date;

public final class HeartbeatService extends Service {
    private static final String CHANNEL = "m0-heartbeat";
    private static final int NOTE_ID = 7;

    static void start(Context context) {
        Intent intent = new Intent(context, HeartbeatService.class);
        if (Build.VERSION.SDK_INT >= 26) context.startForegroundService(intent);
        else context.startService(intent);
    }

    @Override public int onStartCommand(Intent intent, int flags, int startId) {
        String now = DateFormat.getDateTimeInstance().format(new Date());
        getSharedPreferences(MainActivity.PREFS, MODE_PRIVATE).edit()
                .putString("service_state", "started at " + now).apply();
        startForeground(NOTE_ID, notification(now));
        return START_STICKY;
    }

    private Notification notification(String now) {
        Notification.Builder builder;
        if (Build.VERSION.SDK_INT >= 26) {
            NotificationManager manager = getSystemService(NotificationManager.class);
            if (manager != null) {
                manager.createNotificationChannel(new NotificationChannel(
                        CHANNEL, "M0 test service", NotificationManager.IMPORTANCE_LOW));
            }
            builder = new Notification.Builder(this, CHANNEL);
        } else {
            builder = new Notification.Builder(this);
        }
        Intent open = new Intent(this, MainActivity.class);
        int flags = PendingIntent.FLAG_UPDATE_CURRENT;
        if (Build.VERSION.SDK_INT >= 31) flags |= PendingIntent.FLAG_IMMUTABLE;
        return builder.setSmallIcon(R.drawable.ic_m0_notification)
                .setContentTitle("M0 test service is running")
                .setContentText("Started " + now)
                .setContentIntent(PendingIntent.getActivity(this, 0, open, flags))
                .setOngoing(true)
                .build();
    }

    @Override public void onDestroy() {
        getSharedPreferences(MainActivity.PREFS, MODE_PRIVATE).edit()
                .putString("service_state", "stopped at "
                        + DateFormat.getDateTimeInstance().format(new Date())).apply();
        super.onDestroy();
    }

    @Override public IBinder onBind(Intent intent) {
        return null;
    }
}
