package com.qayshp.ambientguardian.clock;

import android.Manifest;
import android.app.Application;
import android.content.Intent;
import android.content.pm.PackageManager;
import com.qayshp.ambientguardian.node.CaptureService;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.Robolectric;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.RuntimeEnvironment;
import org.robolectric.annotation.Config;
import static org.junit.Assert.*;
import static org.robolectric.Shadows.shadowOf;

@RunWith(RobolectricTestRunner.class)
@Config(sdk = 28)
public class RecoveryTest {
    private final Application app = RuntimeEnvironment.getApplication();

    @Test public void bootAndCrashAttemptsAreBoundedAndClockOnly() {
        Recovery r = new Recovery();
        Intent boot = new Intent(Intent.ACTION_BOOT_COMPLETED);
        r.onReceive(app, boot);
        assertNull(shadowOf(app).getNextStartedActivity());
        Recovery.prefs(app).edit().putBoolean("enabled", true).commit();
        for (int i = 0; i < 4; i++) {
            r.onReceive(app, i == 0 ? boot : new Intent("clock.check"));
            Intent launch = shadowOf(app).getNextStartedActivity();
            if (i < 3) assertEquals(ClockActivity.class.getName(), launch.getComponent().getClassName());
            else assertNull(launch);
        }
        assertNull(shadowOf(app).getNextStartedService());
    }

    private void interrupted() {
        Recovery.prefs(app).edit().putBoolean("enabled", true).putBoolean("camera", true)
                .putLong("live", CaptureService.installation(app)).commit();
    }

    @Test public void foregroundRestoresOnceOnly() {
        interrupted();
        shadowOf(app).grantPermissions(Manifest.permission.CAMERA);
        try (org.robolectric.android.controller.ActivityController<ClockActivity> controller = Robolectric.buildActivity(ClockActivity.class).setup()) {
            Intent start = shadowOf(app).getNextStartedService();
            assertEquals(CaptureService.class.getName(), start.getComponent().getClassName());
            assertTrue(start.getBooleanExtra(CaptureService.EXTRA_SCENE_EVENTS, false));
            controller.pause().resume();
            assertNull(shadowOf(app).getNextStartedService());
        }
    }

    @Test public void missingPermissionLeavesClockUsable() {
        interrupted();
        shadowOf(app).denyPermissions(Manifest.permission.CAMERA);
        try (org.robolectric.android.controller.ActivityController<ClockActivity> controller = Robolectric.buildActivity(ClockActivity.class).setup()) {
            assertNull(shadowOf(app).getNextStartedService());
            assertFalse(Recovery.prefs(app).contains("live"));
            assertTrue(controller.get().findViewById(R.id.clock_pane).isShown());
        }
    }

    private void assertClockOnly(ClockActivity clock) {
        assertTrue(clock.findViewById(R.id.clock_pane).isShown());
        assertNull(shadowOf(clock).getLastRequestedPermission());
        assertNull(shadowOf(app).getNextStartedService());
    }

    @Test public void cameraRecoveryOffIgnoresLeftoverLiveMarker() {
        interrupted();
        Recovery.prefs(app).edit().putBoolean("camera", false).commit();
        assertTrue(Recovery.prefs(app).contains("live"));
        shadowOf(app).grantPermissions(Manifest.permission.CAMERA);
        try (org.robolectric.android.controller.ActivityController<ClockActivity> controller =
                     Robolectric.buildActivity(ClockActivity.class).setup()) {
            assertClockOnly(controller.get());
            controller.pause().resume();
            assertClockOnly(controller.get());
        }
    }

    @Test public void bothOptionsOnWithoutAnInterruptedSessionLeavesClockOnly() {
        Recovery.prefs(app).edit().putBoolean("enabled", true).putBoolean("camera", true)
                .remove("live").commit();
        shadowOf(app).grantPermissions(Manifest.permission.CAMERA);
        try (org.robolectric.android.controller.ActivityController<ClockActivity> controller =
                     Robolectric.buildActivity(ClockActivity.class).setup()) {
            assertClockOnly(controller.get());
            controller.pause().resume();
            assertClockOnly(controller.get());
        }
    }

    @Test @Config(sdk = 33)
    public void deniedNotificationsConsumeMarkerAndLaterGrantCannotResumeCamera() {
        interrupted();
        assertTrue(Recovery.prefs(app).contains("live"));
        shadowOf(app).grantPermissions(Manifest.permission.CAMERA);
        shadowOf(app).denyPermissions(Manifest.permission.POST_NOTIFICATIONS);
        assertEquals(PackageManager.PERMISSION_DENIED,
                app.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS));
        try (org.robolectric.android.controller.ActivityController<ClockActivity> controller =
                     Robolectric.buildActivity(ClockActivity.class).setup()) {
            assertClockOnly(controller.get());
            assertFalse(Recovery.prefs(app).contains("live"));
            controller.pause();
            shadowOf(app).grantPermissions(Manifest.permission.POST_NOTIFICATIONS);
            assertEquals(PackageManager.PERMISSION_GRANTED,
                    app.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS));
            controller.resume();
            assertClockOnly(controller.get());
        }
    }

    @Test public void caregiverExitDisablesFutureLaunches() {
        try (org.robolectric.android.controller.ActivityController<ClockActivity> controller =
                     Robolectric.buildActivity(ClockActivity.class).setup()) {
            ClockActivity clock = controller.get();
            clock.findViewById(R.id.camera_entry).performClick();
            clock.findViewById(R.id.recover_clock).performClick();
            clock.findViewById(R.id.recover_camera).performClick();
            assertTrue(Recovery.enabled(app));
            assertFalse(Recovery.prefs(app).contains("live"));
            clock.onBackPressed();
            clock.onBackPressed();
            org.robolectric.shadows.ShadowAlertDialog.getLatestAlertDialog()
                    .getButton(android.app.AlertDialog.BUTTON_POSITIVE).performClick();
            org.robolectric.Shadows.shadowOf(android.os.Looper.getMainLooper()).idle();
            assertFalse(Recovery.enabled(app));
            assertTrue(clock.isFinishing());
        }
    }

    @Test public void changedInstallationCannotResume() {
        interrupted();
        Recovery.prefs(app).edit().putLong("live", CaptureService.installation(app) + 1).commit();
        assertFalse(Recovery.consumeLive(app));
        assertFalse(Recovery.prefs(app).contains("live"));
    }

    @Test public void notificationStopDisarmsRecovery() {
        interrupted();
        CaptureService service = Robolectric.buildService(CaptureService.class).create().get();
        service.onStartCommand(new Intent(CaptureService.ACTION_STOP), 0, 1);
        assertFalse(Recovery.prefs(app).contains("live"));
    }
}
