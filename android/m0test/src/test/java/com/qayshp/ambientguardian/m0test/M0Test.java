package com.qayshp.ambientguardian.m0test;

import android.app.Application;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageInfo;
import android.content.pm.PackageInstaller;
import android.content.pm.PackageManager;
import android.content.pm.Signature;
import android.content.pm.SigningInfo;
import android.os.Looper;
import android.view.ViewGroup;
import android.widget.TextView;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.OutputStream;

import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.Robolectric;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.RuntimeEnvironment;
import org.robolectric.android.controller.ActivityController;
import org.robolectric.annotation.Config;
import org.robolectric.shadow.api.Shadow;
import org.robolectric.shadows.ShadowSigningInfo;

import static org.junit.Assert.*;
import static org.robolectric.Shadows.shadowOf;

@RunWith(RobolectricTestRunner.class)
@Config(sdk = 28)
public class M0Test {
    private final Application app = RuntimeEnvironment.getApplication();
    private final SharedPreferences prefs = app.getSharedPreferences(MainActivity.PREFS, Context.MODE_PRIVATE);

    @Test public void bootIsPrivateOptInAndDistinctFromReplacement() throws Exception {
        BootReceiver receiver = new BootReceiver();
        assertFalse(app.getPackageManager().getReceiverInfo(
                new ComponentName(app, BootReceiver.class), 0).exported);
        receiver.onReceive(app, new Intent());
        receiver.onReceive(app, new Intent("unrelated"));
        assertTrue(prefs.getAll().isEmpty());
        receiver.onReceive(app, new Intent(Intent.ACTION_BOOT_COMPLETED));
        assertEquals(1, prefs.getInt("boot_count", 0));
        assertNull(shadowOf(app).getNextStartedService());
        prefs.edit().putBoolean("start_on_boot", true).apply();
        receiver.onReceive(app, new Intent(Intent.ACTION_MY_PACKAGE_REPLACED));
        assertEquals(1, prefs.getInt("boot_count", 0));
        assertEquals(1, prefs.getInt("replacement_count", 0));
        assertNull(shadowOf(app).getNextStartedService());
        receiver.onReceive(app, new Intent(Intent.ACTION_BOOT_COMPLETED));
        assertEquals(new ComponentName(app, HeartbeatService.class),
                shadowOf(app).getNextStartedService().getComponent());
    }

    @Test @Config(sdk = 35)
    public void denialAndCancellationDoNotRequestAgainOrStartService() {
        try (ActivityController<MainActivity> controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity a = controller.get();
            for (int[] results : new int[][] { {}, {PackageManager.PERMISSION_DENIED} }) {
                a.onRequestPermissionsResult(MainActivity.NOTIFICATION_PERMISSION,
                        new String[]{android.Manifest.permission.POST_NOTIFICATIONS}, results);
                assertNull(shadowOf(a).getLastRequestedPermission());
                assertNull(shadowOf(app).getNextStartedService());
                assertTrue(prefs.getString("service_state", "").contains("denied"));
            }
        }
    }

    private Intent result(int id, int status) {
        return new Intent(MainActivity.ACTION_RESULT).putExtra("session_id", id)
                .putExtra(PackageInstaller.EXTRA_STATUS, status);
    }

    @Test public void missingPromptNeverClaimsSuccessAndStaleCallbacksAreIgnored() {
        prefs.edit().putInt("session_id", 4).apply();
        InstallResultReceiver receiver = new InstallResultReceiver();
        receiver.onReceive(app, result(4, PackageInstaller.STATUS_PENDING_USER_ACTION));
        receiver.onReceive(app, result(4, PackageInstaller.STATUS_SUCCESS));
        assertTrue(prefs.getString("install_result", "").contains("Missing"));
        assertNull(shadowOf(app).getNextStartedActivity());
    }

    @Test public void requestAndTerminalResultsUpdateVisibleScreen() {
        try (ActivityController<MainActivity> controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            ViewGroup root = controller.get().findViewById(android.R.id.content);
            prefs.edit().putInt("session_id", 6).apply();
            InstallResultReceiver receiver = new InstallResultReceiver();
            receiver.onReceive(app, result(6, PackageInstaller.STATUS_PENDING_USER_ACTION)
                    .putExtra(Intent.EXTRA_INTENT, new Intent("confirm")));
            assertEquals("confirm", shadowOf(app).getNextStartedActivity().getAction());
            assertTrue(prefs.getString("install_result", "").contains("Confirmation requested"));
            receiver.onReceive(app, result(6, PackageInstaller.STATUS_FAILURE_ABORTED));
            shadowOf(Looper.getMainLooper()).idle();
            java.util.ArrayList<android.view.View> hits = new java.util.ArrayList<>();
            root.findViewsWithText(hits, "Install failed", TextView.FIND_VIEWS_WITH_TEXT);
            assertFalse(hits.isEmpty());
        }
    }

    private PackageInfo apk(String name, int version, int key) {
        PackageInfo info = new PackageInfo();
        info.packageName = name;
        info.setLongVersionCode(version);
        info.signingInfo = new SigningInfo();
        ShadowSigningInfo shadow = Shadow.extract(info.signingInfo);
        shadow.setSignatures(new Signature[]{ new Signature(new byte[]{(byte) key}) });
        return info;
    }

    @Test public void requireNewerSelfWithIdenticalCurrentSigner() {
        PackageInfo self = apk("test", 1, 10);
        TestInstaller.checkUpdate(self, apk("test", 2, 10));
        PackageInfo unreadable = apk("test", 2, 10);
        unreadable.signingInfo = null;
        for (PackageInfo bad : new PackageInfo[]{null, unreadable, apk("other", 2, 10),
                apk("test", 1, 10), apk("test", 0, 10), apk("test", 2, 11)}) {
            assertThrows(IllegalArgumentException.class, () -> TestInstaller.checkUpdate(self, bad));
        }
    }

    @Test public void privateCopyRejectsEmptyAndOversizedInputs() throws IOException {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] data = {1, 2, 3};
        TestInstaller.copyLimited(new ByteArrayInputStream(data), out);
        assertArrayEquals(data, out.toByteArray());
        for (int size : new int[]{0, TestInstaller.MAX_BYTES + 1}) {
            assertThrows(IllegalArgumentException.class, () -> TestInstaller.copyLimited(
                    new ByteArrayInputStream(new byte[size]), OutputStream.nullOutputStream()));
        }
    }
}
