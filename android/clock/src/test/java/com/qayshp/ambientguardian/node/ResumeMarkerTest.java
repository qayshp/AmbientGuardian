package com.qayshp.ambientguardian.node;

import android.app.Application;
import android.content.Context;
import android.content.ContextWrapper;
import android.content.SharedPreferences;
import java.io.File;
import java.lang.reflect.Proxy;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.RuntimeEnvironment;
import org.robolectric.annotation.Config;
import static org.junit.Assert.*;

@RunWith(RobolectricTestRunner.class)
@Config(sdk = 28)
public class ResumeMarkerTest {
    private final Application app = RuntimeEnvironment.getApplication();
    private final SharedPreferences prefs = app.getSharedPreferences("clockRecovery", 0);
    private final File proof = new File(app.getNoBackupFilesDir(), "camera-resume.once");
    private final long stamp = CaptureService.installation(app);

    private void arm() {
        ResumeMarker.arm(app, prefs.edit().putBoolean("enabled", true).putBoolean("camera", true), stamp);
        assertTrue(proof.isFile());
        assertEquals(stamp, prefs.getLong("live", -1));
    }

    private SharedPreferences.Editor failedWrite(boolean throwsError) {
        return (SharedPreferences.Editor) Proxy.newProxyInstance(getClass().getClassLoader(),
                new Class<?>[] { SharedPreferences.Editor.class }, (proxy, method, args) -> {
                    switch (method.getName()) {
                        case "remove":
                        case "putLong":
                            return proxy;
                        case "commit":
                            if (throwsError) throw new IllegalStateException("unavailable");
                            return false;
                        default:
                            throw new AssertionError("Unexpected call " + method.getName());
                    }
                });
    }

    private static final class InterruptedWrite extends Error {}

    // Unlike the emulator control, both choices are on here. A missing proof
    // must be enough to prevent recovery even with a valid installation stamp.
    @Test public void interruptionDuringArmLeavesNoUsablePreviousProof() {
        arm();
        Context cut = new ContextWrapper(app) {
            int requests;
            @Override public File getNoBackupFilesDir() {
                if (++requests == 2) throw new InterruptedWrite();
                return super.getNoBackupFilesDir();
            }
        };
        try {
            ResumeMarker.arm(cut, prefs.edit().putBoolean("witness", true), stamp);
            fail("Expected interruption before proof creation");
        } catch (InterruptedWrite expected) {
            assertTrue(prefs.getBoolean("witness", false));
            assertEquals(stamp, prefs.getLong("live", -1));
            assertFalse(proof.exists());
            assertFalse(ResumeMarker.consume(app));
            assertFalse(prefs.contains("live"));
        }
    }

    @Test public void interruptionDuringStopLeavesOnlyAnIneligiblePreference() {
        arm();
        Context cut = new ContextWrapper(app) {
            @Override public SharedPreferences getSharedPreferences(String name, int mode) {
                throw new InterruptedWrite();
            }
        };
        try {
            ResumeMarker.clear(cut, null);
            fail("Expected interruption before preference removal");
        } catch (InterruptedWrite expected) {
            assertEquals(stamp, prefs.getLong("live", -1));
            assertFalse(proof.exists());
            assertFalse(ResumeMarker.consume(app));
            assertFalse(prefs.contains("live"));
        }
    }

    @Test public void failedArmCannotKeepAnEarlierPermit() {
        for (boolean error : new boolean[] {false, true}) {
            arm();
            ResumeMarker.arm(app, failedWrite(error), stamp);
            assertFalse(proof.exists());
            assertFalse(ResumeMarker.consume(app));
        }
    }

    @Test public void failedPreferenceRemovalLeavesNoIndependentProof() {
        for (boolean error : new boolean[] {false, true}) {
            arm();
            assertFalse(ResumeMarker.clear(app, failedWrite(error)));
            assertTrue(prefs.contains("live"));  // Control. The failed editor changed nothing.
            assertFalse(proof.exists());
            assertFalse(ResumeMarker.consume(app));
            assertFalse(prefs.contains("live"));
        }
    }

    @Test public void missingPrivateDirectoryPreventsConsumptionAndLaterReuse() {
        arm();
        Context unavailable = new ContextWrapper(app) {
            @Override public File getNoBackupFilesDir() { return null; }
        };
        assertFalse(ResumeMarker.consume(unavailable));
        assertTrue(proof.isFile());
        assertFalse(prefs.contains("live"));
        assertFalse(ResumeMarker.consume(app));
        assertFalse(proof.exists());
        ResumeMarker.arm(unavailable, prefs.edit(), stamp);
        assertFalse(prefs.contains("live"));
        assertFalse(ResumeMarker.consume(app));
    }

    @Test public void oneUseAndExplicitFreshRearm() {
        arm();
        assertTrue(ResumeMarker.consume(app));
        assertFalse(proof.exists());
        assertFalse(prefs.contains("live"));
        assertFalse(ResumeMarker.consume(app));
        arm();
        assertTrue(ResumeMarker.consume(app));
    }
}
