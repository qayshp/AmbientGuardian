package com.qayshp.ambientguardian.m0test;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageInstaller;
import android.os.Build;
import android.widget.Toast;

import java.text.DateFormat;
import java.util.Date;

public final class InstallResultReceiver extends BroadcastReceiver {
    @Override public void onReceive(Context context, Intent intent) {
        SharedPreferences prefs = context.getSharedPreferences(MainActivity.PREFS, Context.MODE_PRIVATE);
        int status = intent.getIntExtra(PackageInstaller.EXTRA_STATUS,
                PackageInstaller.STATUS_FAILURE);
        String message = intent.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE);
        String label = intent.getStringExtra("label");
        String time = DateFormat.getDateTimeInstance().format(new Date());

        if (status == PackageInstaller.STATUS_PENDING_USER_ACTION) {
            Intent confirm = confirmIntent(intent);
            prefs.edit().putString("install_result",
                    "System prompt opened at " + time + " for " + label).apply();
            if (confirm != null) {
                confirm.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                try {
                    context.startActivity(confirm);
                } catch (RuntimeException e) {
                    prefs.edit().putString("install_result",
                            "Could not open the system prompt: " + e.getClass().getSimpleName()).apply();
                }
            }
            return;
        }

        String state = status == PackageInstaller.STATUS_SUCCESS
                ? "succeeded" : "failed (" + status + ")";
        String detail = message == null || message.isEmpty() ? "" : ": " + message;
        prefs.edit().putString("install_result",
                "Install " + state + " at " + time + detail).apply();
        Toast.makeText(context, "Install " + state, Toast.LENGTH_LONG).show();
    }

    private static Intent confirmIntent(Intent intent) {
        if (Build.VERSION.SDK_INT >= 33) {
            return intent.getParcelableExtra(Intent.EXTRA_INTENT, Intent.class);
        }
        return (Intent) intent.getParcelableExtra(Intent.EXTRA_INTENT);
    }
}
