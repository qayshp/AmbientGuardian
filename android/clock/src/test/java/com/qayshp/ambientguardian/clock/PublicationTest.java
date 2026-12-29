package com.qayshp.ambientguardian.clock;

import android.Manifest;
import android.app.Application;
import android.app.Notification;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.SystemClock;
import com.qayshp.ambientguardian.node.CaptureService;
import com.qayshp.ambientguardian.transport.FrameSource;
import java.io.InputStream;
import java.time.Duration;
import org.junit.After;
import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.Robolectric;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.RuntimeEnvironment;
import org.robolectric.android.controller.ActivityController;
import org.robolectric.android.controller.ServiceController;
import org.robolectric.annotation.Config;
import org.robolectric.shadows.ShadowSystemClock;
import org.robolectric.util.ReflectionHelpers;

import static org.junit.Assert.*;
import static org.robolectric.Shadows.shadowOf;
import static org.robolectric.util.ReflectionHelpers.ClassParameter.from;

/** Real local publisher and service publication path, without opening Camera2. */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 28)
public class PublicationTest {
    private final Application app = RuntimeEnvironment.getApplication();
    private final SharedPreferences prefs = Recovery.prefs(app);
    private ServiceController<CaptureService> controller;
    private CaptureService service;
    private FrameSource publisher;
    private byte[] jpeg;

    @Before public void setUp() throws Exception {
        shadowOf(app).grantPermissions(Manifest.permission.CAMERA);
        assertTrue(prefs.edit().putBoolean("enabled", true).putBoolean("camera", true)
                .remove("live").commit());
        ShadowSystemClock.advanceBy(Duration.ofSeconds(3));
        try (InputStream in = getClass().getResourceAsStream("/chelsea.jpg")) {
            assertNotNull(in);
            jpeg = in.readAllBytes();
        }
        controller = Robolectric.buildService(CaptureService.class).create();
        service = controller.get();
        publisher = new FrameSource(0, "test-key");
        // Only replace session setup. Real Stop handling and cleanup run below.
        ReflectionHelpers.setField(service, "source", publisher);
        ReflectionHelpers.setStaticField(CaptureService.class, "current", service);
    }

    @After public void close() throws Exception {
        if (publisher != null) publisher.close();
        if (controller != null) {
            controller.destroy();
            waitForStop();
        }
    }

    private void sceneMode() throws Exception {
        ReflectionHelpers.setField(service, "scene", ReflectionHelpers.callConstructor(
                Class.forName("com.qayshp.ambientguardian.node.SceneSampler")));
    }

    private boolean publish(long epoch, long ageMs) {
        long now = SystemClock.elapsedRealtime();
        return ReflectionHelpers.callInstanceMethod(service, "publishFrame",
                from(long.class, epoch), from(long.class, now - ageMs), from(long.class, now),
                from(int.class, 0), from(byte[].class, jpeg), from(Boolean.class, null),
                from(String.class, null));
    }

    private void disarmed() {
        assertFalse(prefs.contains("live"));
        assertFalse(new java.io.File(app.getNoBackupFilesDir(), "camera-resume.once").exists());
        assertNull(CaptureService.previewFrame());
        assertNull(shadowOf(app).getNextStartedService());
    }

    private void armed() {
        assertNotNull(CaptureService.previewFrame());
        assertTrue(new java.io.File(app.getNoBackupFilesDir(), "camera-resume.once").isFile());
        assertTrue(CaptureService.installation(app) >= 0);
        assertEquals(CaptureService.installation(app), prefs.getLong("live", -1));
    }

    @Test public void closedFeedCannotArm() {
        publisher.close();
        assertFalse(publish(0, 0));
        disarmed();
    }

    @Test public void closedSceneFeedCannotArmOrLeaveAnOldMarker() throws Exception {
        sceneMode();
        assertTrue(publish(0, 0));
        armed();
        publisher.close();
        assertFalse(publish(0, 0));
        disarmed();
    }

    @Test public void requiresCurrentGeometryAndFreshFrame() throws Exception {
        sceneMode();
        assertFalse(publish(1, 0));
        disarmed();
        assertTrue(publish(0, 2001));
        disarmed();
        assertTrue(publish(0, 2000));
        assertEquals(2, CaptureService.previewFrame().sequence);
        armed();
    }

    @Test public void wideFrameNeedsFreshFramingAndCapture() {
        long now = SystemClock.elapsedRealtime();
        ReflectionHelpers.setField(service, "wide", true);
        ReflectionHelpers.setField(service, "wideSince", now - 2500);
        ReflectionHelpers.setField(service, "wideSample", now - 2001);
        assertFalse(publish(0, 0));
        disarmed();
        ReflectionHelpers.setField(service, "wideSample", now);
        assertFalse(publish(0, 2001));
        disarmed();
        assertTrue(publish(0, 0));
        armed();
    }

    @Test public void futureTimestampIsNotEvidenceOfCurrentCapture() {
        assertTrue(publish(0, -1));
        disarmed();
        assertTrue(publish(0, 0));
        armed();
    }

    @Test public void explicitResumeNeedsBothChoicesAndCurrentPreview() {
        CaptureService.configureResume(app, false);
        assertTrue(publish(0, 0));
        assertFalse(prefs.contains("live"));
        CaptureService.configureResume(app, true);
        armed();
        CaptureService.configureResume(app, false);
        assertFalse(prefs.contains("live"));
        ShadowSystemClock.advanceBy(Duration.ofSeconds(3));
        CaptureService.configureResume(app, true);
        disarmed();
        assertTrue(prefs.edit().putBoolean("enabled", false).commit());
        assertTrue(publish(0, 0));
        CaptureService.configureResume(app, true);
        assertFalse(prefs.contains("live"));
    }

    private void deliverStop(Intent stop) {
        assertNotNull(stop);
        assertEquals(CaptureService.class.getName(), stop.getComponent().getClassName());
        assertEquals(CaptureService.ACTION_STOP, stop.getAction());
        assertEquals(CaptureService.START_NOT_STICKY, service.onStartCommand(stop, 0, 1));
        disarmed();
        assertFalse(publish(0, 0));
        disarmed();
    }

    private void waitForStop() throws Exception {
        Thread worker = ReflectionHelpers.getField(service, "thread");
        worker.join(3000);
        assertFalse(worker.isAlive());
        assertFalse(CaptureService.isActive());
    }

    private void notificationStop() throws Exception {
        Notification n = ReflectionHelpers.callInstanceMethod(service, "notification");
        n.actions[0].actionIntent.send();
        deliverStop(shadowOf(app).getNextStartedService());
        waitForStop();
        try (ActivityController<ClockActivity> clock = Robolectric.buildActivity(ClockActivity.class).setup()) {
            assertTrue(clock.get().findViewById(R.id.clock_pane).isShown());
            disarmed();
        }
    }

    @Test public void withdrawnNotificationDoesNotStopTheCameraButClockStopStillCan() throws Exception {
        assertTrue(publish(0, 0));
        armed();
        Notification n = ReflectionHelpers.callInstanceMethod(service, "notification");
        android.app.PendingIntent action = n.actions[0].actionIntent;
        action.cancel();
        try {
            action.send();
            fail("Cancelled Stop was sent");
        } catch (android.app.PendingIntent.CanceledException expected) {
            assertNull(shadowOf(app).getNextStartedService());
            armed();
        }
        stopUsingClock();
    }

    @Test public void notificationStopBeatsLateFirstFrame() throws Exception {
        notificationStop();
    }

    @Test public void notificationStopBeatsLaterFrames() throws Exception {
        assertTrue(publish(0, 0));
        armed();
        notificationStop();
    }

    @Test public void onScreenStopBeforeFirstFrameDoesNotNeedAServiceMessage() throws Exception {
        stopUsingClock();
    }

    @Test public void onScreenStopBeatsLaterFrames() throws Exception {
        assertTrue(publish(0, 0));
        armed();
        stopUsingClock();
    }

    @Test public void delayedStartCannotReplaceANewerSession() {
        Intent cancelled = CaptureService.clockStart(app);
        Intent newer = CaptureService.clockStart(app);
        assertTrue(publish(0, 0));
        armed();
        assertEquals(CaptureService.START_NOT_STICKY, service.onStartCommand(cancelled, 0, 2));
        assertFalse(shadowOf(service).isStoppedBySelf());
        assertEquals(1, CaptureService.previewFrame().sequence);
        armed();
        assertTrue(ReflectionHelpers.<Boolean>callStaticMethod(CaptureService.class,
                "takeClockRequest", from(Intent.class, new Intent(newer))));
        assertFalse(ReflectionHelpers.<Boolean>callStaticMethod(CaptureService.class,
                "takeClockRequest", from(Intent.class, newer)));
    }

    @Test public void stalePreferencesAloneCannotReviveAStoppedSession() throws Exception {
        assertTrue(publish(0, 0));
        armed();
        // Model storage returning its pre-Stop preference snapshot on the
        // next launch. The independent app-private directory is unchanged.
        long installed = prefs.getLong("live", -1);
        notificationStop();
        assertTrue(prefs.edit().putLong("live", installed).commit());
        try (ActivityController<ClockActivity> clock = Robolectric.buildActivity(ClockActivity.class).setup()) {
            assertTrue(clock.get().findViewById(R.id.clock_pane).isShown());
            disarmed();
        }
    }

    private void stopUsingClock() throws Exception {
        try (ActivityController<ClockActivity> clock = Robolectric.buildActivity(ClockActivity.class).setup()) {
            assertNull(shadowOf(app).getNextStartedService());
            clock.get().findViewById(R.id.camera_entry).performClick();
            assertTrue(clock.get().findViewById(R.id.camera_stop).performClick());
            // Withhold any queued message. The visible Stop must have won already.
            assertFalse(prefs.contains("live"));
            assertNull(CaptureService.previewFrame());
            assertFalse(publish(0, 0));
            disarmed();
            waitForStop();
            clock.pause().resume();
            disarmed();
        }
    }
}
