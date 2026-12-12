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
        if (!MainActivity.ACTION_RESULT.equals(intent.getAction())) return;
        SharedPreferences prefs = context.getSharedPreferences(MainActivity.PREFS, Context.MODE_PRIVATE);
        int id = intent.getIntExtra("session_id", -1);
        if (id < 0 || id != prefs.getInt("session_id", -1)) return;
        int status = intent.getIntExtra(PackageInstaller.EXTRA_STATUS,
                PackageInstaller.STATUS_FAILURE);
        String message = intent.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE);
        String label = intent.getStringExtra("label");
        String time = DateFormat.getDateTimeInstance().format(new Date());

        if (status == PackageInstaller.STATUS_PENDING_USER_ACTION) {
            try {
                Intent confirm = confirmIntent(intent);
                if (confirm == null) {
                    failedPrompt(context, prefs, id, "Missing system confirmation intent.");
                    return;
                }
                context.startActivity(confirm.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
                prefs.edit().putString("install_result",
                        "Confirmation requested at " + time + " for " + label + ". Awaiting result.").apply();
            } catch (RuntimeException e) {
                failedPrompt(context, prefs, id, "Could not request confirmation. "
                        + e.getClass().getSimpleName());
            }
            return;
        }

        String state = status == PackageInstaller.STATUS_SUCCESS
                ? "succeeded" : "failed (" + status + ")";
        String detail = message == null || message.isEmpty() ? "" : ": " + message;
        prefs.edit().remove("session_id").putString("install_result",
                "Install " + state + " at " + time + detail).apply();
        Toast.makeText(context, "Install " + state, Toast.LENGTH_LONG).show();
    }

    private static void failedPrompt(Context context, SharedPreferences prefs, int id, String reason) {
        prefs.edit().remove("session_id").putString("install_result", reason).apply();
        try {
            context.getPackageManager().getPackageInstaller().abandonSession(id);
        } catch (RuntimeException ignored) {
            // The installer may have already closed the failed session.
        }
    }

    private static Intent confirmIntent(Intent intent) {
        if (Build.VERSION.SDK_INT >= 33) {
            return intent.getParcelableExtra(Intent.EXTRA_INTENT, Intent.class);
        }
        return (Intent) intent.getParcelableExtra(Intent.EXTRA_INTENT);
    }
}
