package com.qayshp.ambientguardian.node;

import android.content.Context;
import android.content.SharedPreferences;
import java.io.File;
import java.io.IOException;

/** A stale preference snapshot alone cannot restore a stopped camera. Both
 * the installation stamp and a one-use empty file are required. All callers
 * share one app process. No retry on an ambiguous write or deletion. */
public final class ResumeMarker {
    private ResumeMarker() {}

    private static File proof(Context context) throws IOException {
        File dir = context.getNoBackupFilesDir();
        if (dir == null) throw new IOException("No private storage");
        return new File(dir, "camera-resume.once");
    }

    private static boolean takeProof(Context context) {
        try {
            File ticket = proof(context);
            return ticket.isFile() && ticket.delete();
        } catch (IOException | RuntimeException unavailable) {
            return false;
        }
    }

    /** Only the capture service can arm, after checking a fresh publication. */
    static synchronized void arm(Context context, SharedPreferences.Editor change, long stamp) {
        takeProof(context);
        try {
            if (stamp >= 0 && change.putLong("live", stamp).commit()
                    && proof(context).createNewFile()) return;
        } catch (IOException | RuntimeException unavailable) {
            // A marker with a missing second half is ineligible even if cleanup fails.
        }
        clear(context, null);
    }

    /** Delete first, even if acquiring or writing preferences then fails.
     * Storage errors must never interrupt camera shutdown. */
    public static synchronized boolean clear(Context context, SharedPreferences.Editor change) {
        boolean consumed = takeProof(context);
        try {
            if (change == null) change = context.getSharedPreferences("clockRecovery", 0).edit();
            return change.remove("live").commit() && consumed;
        } catch (RuntimeException unavailable) {
            return false;
        }
    }

    public static synchronized boolean consume(Context context) {
        try {
            SharedPreferences prefs = context.getSharedPreferences("clockRecovery", 0);
            Object saved = prefs.getAll().get("live");
            boolean enabled = prefs.getBoolean("enabled", false) && prefs.getBoolean("camera", false);
            return clear(context, prefs.edit()) && enabled && saved instanceof Long && (Long) saved >= 0
                    && (Long) saved == CaptureService.installation(context);
        } catch (RuntimeException unavailable) {
            clear(context, null);
            return false;
        }
    }
}
