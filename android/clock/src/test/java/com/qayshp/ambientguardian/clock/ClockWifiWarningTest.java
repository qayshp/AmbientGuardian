package com.qayshp.ambientguardian.clock;

import android.content.Context;
import android.graphics.Rect;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.net.NetworkInfo;
import android.os.Looper;
import android.text.Editable;
import android.text.TextWatcher;
import android.view.View;
import android.view.ViewGroup;
import android.view.accessibility.AccessibilityManager;
import android.widget.TextView;
import java.time.Duration;
import java.util.Set;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.function.BooleanSupplier;
import org.junit.After;
import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.Robolectric;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.RuntimeEnvironment;
import org.robolectric.android.controller.ActivityController;
import org.robolectric.annotation.Config;
import org.robolectric.shadows.ShadowAccessibilityManager;
import org.robolectric.shadows.ShadowBuild;
import org.robolectric.shadows.ShadowConnectivityManager;
import org.robolectric.shadows.ShadowNetwork;
import org.robolectric.shadows.ShadowNetworkCapabilities;
import org.robolectric.shadows.ShadowNetworkInfo;
import org.robolectric.shadow.api.Shadow;
import static org.junit.Assert.*;
import static org.robolectric.Shadows.shadowOf;

@RunWith(RobolectricTestRunner.class)
@Config(sdk = 28)
public class ClockWifiWarningTest {
    private static final long FIXED_WALL = 1700000000000L;
    private final ConnectivityManager cm = (ConnectivityManager)
            RuntimeEnvironment.getApplication().getSystemService(Context.CONNECTIVITY_SERVICE);

    @Before public void resetNetwork() {
        ShadowConnectivityManager.reset();
        shadowOf(cm).clearAllNetworks();
    }

    @After public void restoreFont() {
        RuntimeEnvironment.setFontScale(1f);
    }

    private Network addWifi(int id, boolean validatedInternet) {
        Network network = ShadowNetwork.newInstance(id);
        NetworkCapabilities capabilities = ShadowNetworkCapabilities.newInstance();
        ShadowNetworkCapabilities shadow = Shadow.extract(capabilities);
        shadow.addTransportType(NetworkCapabilities.TRANSPORT_WIFI);
        if (validatedInternet) {
            shadow.addCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET);
            shadow.addCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED);
        }
        NetworkInfo info = ShadowNetworkInfo.newInstance(
                NetworkInfo.DetailedState.CONNECTED, ConnectivityManager.TYPE_WIFI, 0, true, true);
        shadowOf(cm).addNetwork(network, info);
        shadowOf(cm).setNetworkCapabilities(network, capabilities);
        return network;
    }

    private Network addVpn(int id) {
        Network network = ShadowNetwork.newInstance(id);
        NetworkCapabilities capabilities = ShadowNetworkCapabilities.newInstance();
        ShadowNetworkCapabilities shadow = Shadow.extract(capabilities);
        shadow.addTransportType(NetworkCapabilities.TRANSPORT_VPN);
        shadow.addCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET);
        shadow.addCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED);
        NetworkInfo info = ShadowNetworkInfo.newInstance(
                NetworkInfo.DetailedState.CONNECTED, ConnectivityManager.TYPE_VPN, 0, true, true);
        shadowOf(cm).addNetwork(network, info);
        shadowOf(cm).setNetworkCapabilities(network, capabilities);
        return network;
    }

    private ActivityController<ClockActivity> open(BooleanSupplier active) {
        ActivityController<ClockActivity> controller =
                Robolectric.buildActivity(ClockActivity.class).create();
        ClockActivity clock = controller.get();
        clock.captureActive = active;
        clock.wallMillis = () -> FIXED_WALL;
        controller.start().resume().visible();
        return controller;
    }

    private ConnectivityManager.NetworkCallback callback() {
        Set<ConnectivityManager.NetworkCallback> callbacks = shadowOf(cm).getNetworkCallbacks();
        assertEquals(1, callbacks.size());
        return callbacks.iterator().next();
    }

    private static void idle(long seconds) {
        shadowOf(Looper.getMainLooper()).idleFor(Duration.ofSeconds(seconds));
    }

    private static Rect bounds(ViewGroup root, View view) {
        Rect rect = new Rect();
        view.getDrawingRect(rect);
        root.offsetDescendantRectToMyCoords(view, rect);
        return rect;
    }

    private static void layout(ViewGroup root, int width, int height) {
        root.measure(View.MeasureSpec.makeMeasureSpec(width, View.MeasureSpec.EXACTLY),
                View.MeasureSpec.makeMeasureSpec(height, View.MeasureSpec.EXACTLY));
        root.layout(0, 0, width, height);
    }

    @Test public void activeClockWarnsAfterBoundedGraceOnColdStartAndClearsWhenCameraStops() {
        AtomicBoolean active = new AtomicBoolean(true);
        try (ActivityController<ClockActivity> controller = open(active::get)) {
            ClockActivity clock = controller.get();
            TextView warning = clock.findViewById(R.id.wifi_warning);
            assertEquals("Wi-Fi disconnected", warning.getText().toString());
            assertEquals(View.INVISIBLE, warning.getVisibility());
            idle(4);
            assertEquals(View.INVISIBLE, warning.getVisibility());
            idle(1);
            assertEquals(View.VISIBLE, warning.getVisibility());
            assertEquals("Camera · on",
                    ((TextView) clock.findViewById(R.id.camera_entry)).getText().toString());
            assertEquals(View.VISIBLE, clock.findViewById(R.id.camera_entry).getVisibility());
            assertTrue(clock.findViewById(R.id.camera_entry).isClickable());

            active.set(false);
            clock.findViewById(R.id.camera_entry).performClick();
            assertTrue(clock.findViewById(R.id.camera_pane).isShown());
            clock.findViewById(R.id.back_to_clock).performClick();
            assertTrue(clock.findViewById(R.id.clock_pane).isShown());
            assertEquals(View.INVISIBLE, warning.getVisibility());
            assertEquals("Camera", ((TextView) clock.findViewById(R.id.camera_entry)).getText().toString());

            active.set(true);
            clock.findViewById(R.id.camera_entry).performClick();
            clock.findViewById(R.id.back_to_clock).performClick();
            assertEquals(View.VISIBLE, warning.getVisibility());
        }
    }

    @Test public void controlsScreenHidesWarningWhileCaptureStaysActive() {
        AtomicBoolean active = new AtomicBoolean(true);
        try (ActivityController<ClockActivity> controller = open(active::get)) {
            ClockActivity clock = controller.get();
            TextView warning = clock.findViewById(R.id.wifi_warning);
            idle(5);
            assertEquals(View.VISIBLE, warning.getVisibility());

            clock.findViewById(R.id.camera_entry).performClick();
            assertTrue(clock.findViewById(R.id.camera_pane).isShown());
            assertEquals(View.INVISIBLE, warning.getVisibility());
            assertEquals(1, shadowOf(cm).getNetworkCallbacks().size());

            clock.findViewById(R.id.back_to_clock).performClick();
            assertTrue(clock.findViewById(R.id.clock_pane).isShown());
            assertEquals(View.VISIBLE, warning.getVisibility());
            assertTrue(active.get());
            assertEquals("Camera · on",
                    ((TextView) clock.findViewById(R.id.camera_entry)).getText().toString());
        }
    }

    @Test public void captureStoppedOutsideTheActivityClearsWarning() {
        AtomicBoolean active = new AtomicBoolean(true);
        try (ActivityController<ClockActivity> controller = open(active::get)) {
            TextView warning = controller.get().findViewById(R.id.wifi_warning);
            idle(5);
            assertEquals(View.VISIBLE, warning.getVisibility());

            active.set(false);
            idle(2);
            assertEquals(View.INVISIBLE, warning.getVisibility());
            assertEquals("Camera",
                    ((TextView) controller.get().findViewById(R.id.camera_entry)).getText().toString());
        }
    }

    @Test public void cameraOffStandaloneClockStaysQuietWhenDisconnected() {
        try (ActivityController<ClockActivity> controller = open(() -> false)) {
            TextView warning = controller.get().findViewById(R.id.wifi_warning);
            idle(6);
            assertEquals(View.INVISIBLE, warning.getVisibility());
            assertTrue(controller.get().findViewById(R.id.clock_time).isShown());
        }
    }

    @Test public void vpnDefaultAndOfflineLanStayQuietAndOnlyWifiLossWarns() {
        Network offlineLan = addWifi(1, false);
        addVpn(2);
        try (ActivityController<ClockActivity> controller = open(() -> true)) {
            ConnectivityManager.NetworkCallback callback = callback();
            TextView warning = controller.get().findViewById(R.id.wifi_warning);
            idle(6);
            assertEquals(View.INVISIBLE, warning.getVisibility());

            shadowOf(cm).removeNetwork(offlineLan);
            callback.onLost(offlineLan);
            idle(4);
            assertEquals(View.INVISIBLE, warning.getVisibility());
            idle(2);
            assertEquals(View.VISIBLE, warning.getVisibility());
        }
    }

    @Test public void lossWaitsForGraceAndReconnectClearsWarningImmediately() {
        Network wifi = addWifi(1, true);
        try (ActivityController<ClockActivity> controller = open(() -> true)) {
            ConnectivityManager.NetworkCallback callback = callback();
            TextView warning = controller.get().findViewById(R.id.wifi_warning);

            shadowOf(cm).removeNetwork(wifi);
            callback.onLost(wifi);
            idle(4);
            assertEquals(View.INVISIBLE, warning.getVisibility());
            Network replacement = addWifi(2, true);
            callback.onAvailable(replacement);
            idle(6);
            assertEquals(View.INVISIBLE, warning.getVisibility());

            shadowOf(cm).removeNetwork(replacement);
            callback.onLost(replacement);
            idle(5);
            assertEquals(View.VISIBLE, warning.getVisibility());
            Network back = addWifi(3, true);
            callback.onAvailable(back);
            assertEquals(View.INVISIBLE, warning.getVisibility());
            assertEquals("Camera · on",
                    ((TextView) controller.get().findViewById(R.id.camera_entry)).getText().toString());
            assertNull(shadowOf(RuntimeEnvironment.getApplication()).getNextStartedService());
            assertEquals(1, shadowOf(cm).getNetworkCallbacks().size());
        }
    }

    @Test public void replacementWifiBeforeOldLossCallbackNeverWarns() {
        Network oldWifi = addWifi(1, true);
        try (ActivityController<ClockActivity> controller = open(() -> true)) {
            ConnectivityManager.NetworkCallback callback = callback();
            TextView warning = controller.get().findViewById(R.id.wifi_warning);
            Network newWifi = addWifi(2, true);
            callback.onAvailable(newWifi);
            shadowOf(cm).removeNetwork(oldWifi);
            callback.onLost(oldWifi);
            idle(6);
            assertEquals(View.INVISIBLE, warning.getVisibility());
            callback.onLost(oldWifi);
            idle(6);
            assertEquals(View.INVISIBLE, warning.getVisibility());
        }
    }

    @Test public void pauseRemovesListenerAndResumeIgnoresStaleCallbacks() {
        Network wifi = addWifi(1, true);
        try (ActivityController<ClockActivity> controller = open(() -> true)) {
            ClockActivity clock = controller.get();
            ConnectivityManager.NetworkCallback stale = callback();
            TextView warning = clock.findViewById(R.id.wifi_warning);
            controller.pause();
            assertTrue(shadowOf(cm).getNetworkCallbacks().isEmpty());
            stale.onLost(wifi);
            shadowOf(cm).removeNetwork(wifi);
            controller.resume();
            assertEquals(1, shadowOf(cm).getNetworkCallbacks().size());
            ConnectivityManager.NetworkCallback fresh = callback();
            assertNotSame(stale, fresh);
            idle(4);
            assertEquals(View.INVISIBLE, warning.getVisibility());
            idle(2);
            assertEquals(View.VISIBLE, warning.getVisibility());

            Network back = addWifi(2, true);
            fresh.onAvailable(back);
            assertEquals(View.INVISIBLE, warning.getVisibility());
            stale.onLost(back);
            idle(6);
            assertEquals(View.INVISIBLE, warning.getVisibility());
        }
        assertTrue(shadowOf(cm).getNetworkCallbacks().isEmpty());
    }

    @Test public void warningDoesNotRepeatTextOrAccessibilityUpdatesWhileSteady() {
        Network wifi = addWifi(1, true);
        try (ActivityController<ClockActivity> controller = open(() -> true)) {
            ClockActivity clock = controller.get();
            ConnectivityManager.NetworkCallback callback = callback();
            TextView warning = clock.findViewById(R.id.wifi_warning);
            ShadowAccessibilityManager accessibility = shadowOf(
                    (AccessibilityManager) clock.getSystemService(Context.ACCESSIBILITY_SERVICE));
            accessibility.setEnabled(true);
            shadowOf(cm).removeNetwork(wifi);
            callback.onLost(wifi);
            idle(5);
            assertEquals(View.VISIBLE, warning.getVisibility());
            idle(1);
            AtomicInteger mutations = new AtomicInteger();
            TextWatcher watcher = new TextWatcher() {
                public void afterTextChanged(Editable text) { mutations.incrementAndGet(); }
                public void beforeTextChanged(CharSequence s, int start, int count, int after) {}
                public void onTextChanged(CharSequence s, int start, int before, int count) {}
            };
            warning.addTextChangedListener(watcher);
            ((TextView) clock.findViewById(R.id.camera_entry)).addTextChangedListener(watcher);
            int before = accessibility.getSentAccessibilityEvents().size();
            idle(10);
            assertEquals(0, mutations.get());
            assertEquals(before, accessibility.getSentAccessibilityEvents().size());
            assertEquals(View.VISIBLE, warning.getVisibility());
            assertEquals("Wi-Fi disconnected", warning.getText().toString());
            assertNotEquals(View.IMPORTANT_FOR_ACCESSIBILITY_NO,
                    warning.getImportantForAccessibility());
        }
    }

    private void assertStableLayout(int width, int height, boolean portalMargin) {
        Network wifi = addWifi(1, true);
        try (ActivityController<ClockActivity> controller = open(() -> true)) {
            ClockActivity clock = controller.get();
            ViewGroup root = clock.findViewById(R.id.clock_root);
            View daypart = clock.findViewById(R.id.clock_daypart);
            View time = clock.findViewById(R.id.clock_time);
            View weekday = clock.findViewById(R.id.clock_weekday);
            View date = clock.findViewById(R.id.clock_date);
            View entry = clock.findViewById(R.id.camera_entry);
            View warning = clock.findViewById(R.id.wifi_warning);
            View bottomRow = clock.findViewById(R.id.clock_bottom);
            layout(root, width, height);
            Rect dayBefore = bounds(root, daypart);
            Rect timeBefore = bounds(root, time);
            Rect weekdayBefore = bounds(root, weekday);
            Rect dateBefore = bounds(root, date);
            Rect entryBefore = bounds(root, entry);
            Rect warningBefore = bounds(root, warning);
            Rect rowBefore = bounds(root, bottomRow);
            assertEquals("Row matches the original camera button height",
                    entryBefore.height(), rowBefore.height());

            shadowOf(cm).removeNetwork(wifi);
            callback().onLost(wifi);
            idle(5);
            assertEquals(View.VISIBLE, warning.getVisibility());
            layout(root, width, height);
            assertEquals(dayBefore, bounds(root, daypart));
            assertEquals(timeBefore, bounds(root, time));
            assertEquals(weekdayBefore, bounds(root, weekday));
            assertEquals(dateBefore, bounds(root, date));
            assertEquals(entryBefore, bounds(root, entry));
            assertEquals(warningBefore, bounds(root, warning));
            assertEquals(rowBefore, bounds(root, bottomRow));
            Rect warningBounds = bounds(root, warning);
            Rect entryBounds = bounds(root, entry);
            assertTrue("Warning stays inside the root", warningBounds.left >= 0 && warningBounds.top >= 0
                    && warningBounds.right <= width && warningBounds.bottom <= height);
            assertTrue("Warning sits opposite the camera control", warningBounds.left < entryBounds.left);
            assertTrue("Camera button has a full tap target", entryBounds.height() >= 48
                    && entryBounds.width() >= 48);
            if (portalMargin) {
                assertTrue("Warning clears Portal gesture area: " + warningBounds,
                        warningBounds.bottom <= height - 25);
                assertTrue("Camera clears Portal gesture area: " + entryBounds,
                        entryBounds.bottom <= height - 25);
            }
        }
    }

    @Test @Config(qualifiers = "w411dp-h891dp-port-xhdpi")
    public void warningLayoutIsStableInPortrait() {
        assertStableLayout(822, 1782, false);
    }

    @Test @Config(qualifiers = "w1024dp-h600dp-land-mdpi")
    public void warningLayoutIsStableInLandscape() {
        assertStableLayout(1024, 600, false);
    }

    @Test @Config(qualifiers = "w600dp-h960dp-port-mdpi")
    public void warningLayoutIsStableOnSmallTablet() {
        assertStableLayout(600, 960, false);
    }

    @Test @Config(qualifiers = "w600dp-h1024dp-port-mdpi")
    public void warningLayoutIsStableWithLargeText() {
        RuntimeEnvironment.setFontScale(1.8f);
        assertStableLayout(600, 1024, false);
    }

    @Test @Config(qualifiers = "w1280dp-h800dp-land-mdpi")
    public void warningClearsPortalGestureAreaWithoutMovingTheClock() {
        ShadowBuild.setModel("PortalGo");
        ShadowBuild.setDevice("terry");
        assertStableLayout(1280, 800, true);
    }
}
