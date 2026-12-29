package com.qayshp.ambientguardian.clock;

import android.app.Application;
import android.content.Intent;
import android.content.SharedPreferences;
import com.qayshp.ambientguardian.node.CaptureService;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.Robolectric;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.RuntimeEnvironment;
import org.robolectric.annotation.Config;
import org.robolectric.android.controller.ServiceController;
import org.robolectric.util.ReflectionHelpers;

import static org.junit.Assert.*;
import static org.robolectric.Shadows.shadowOf;

/** Characterize the current marker boundary. No camera, process kill or device reboot. */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 28)
public class CaptureMarkerTest {
    private final Application app = RuntimeEnvironment.getApplication();
    private final SharedPreferences prefs = Recovery.prefs(app);

    private void seedAfterWrite() {
        // Simulate process loss with an existing marker, before the next resume.
        long install = CaptureService.installation(app);
        assertTrue(install >= 0);
        assertTrue(prefs.edit().putBoolean("enabled", true).putBoolean("camera", true)
                .putLong("live", install).commit());
        try {
            assertTrue(new java.io.File(app.getNoBackupFilesDir(), "camera-resume.once").createNewFile());
        } catch (java.io.IOException e) {
            throw new AssertionError(e);
        }
        assertFalse(CaptureService.isActive());
        assertNull(CaptureService.previewFrame());
    }

    private void clearedWithOptionsIntact() {
        assertTrue(Recovery.enabled(app));
        assertTrue(prefs.getBoolean("camera", false));
        assertFalse(prefs.contains("live"));
        assertFalse(Recovery.consumeLive(app));
        assertNull(shadowOf(app).getNextStartedService());
    }

    @Test public void displayRetryExhaustionAloneDoesNotSpendTheMarker() {
        seedAfterWrite();
        Recovery receiver = new Recovery();
        for (int i = 0; i < 4; i++) {
            receiver.onReceive(app, new Intent(i == 0 ? Intent.ACTION_BOOT_COMPLETED : "clock.check"));
            // Discard the request without creating or resuming an activity.
            Intent launch = shadowOf(app).getNextStartedActivity();
            if (i < 3) assertNotNull(launch);
            else assertNull(launch);
            assertTrue(prefs.contains("live"));
        }
        assertTrue(Recovery.consumeLive(app));
        clearedWithOptionsIntact();
    }

    @Test public void destructionWithoutExplicitStopCanClearTheMarker() {
        seedAfterWrite();
        ServiceController<CaptureService> controller = Robolectric.buildService(CaptureService.class).create();
        assertTrue(prefs.contains("live"));
        controller.destroy();
        clearedWithOptionsIntact();
    }

    @Test public void reportedFailureClearsBeforeDestruction() {
        seedAfterWrite();
        ServiceController<CaptureService> controller = Robolectric.buildService(CaptureService.class).create();
        try {
            // Inject the callback's failure path without opening hardware or a publisher.
            ReflectionHelpers.callInstanceMethod(controller.get(), "fail",
                    ReflectionHelpers.ClassParameter.from(String.class, "camera error 4"));
            clearedWithOptionsIntact();
        } finally {
            controller.destroy();
        }
        clearedWithOptionsIntact();
    }
}
