package com.qayshp.ambientguardian.clock;

import android.app.AlertDialog;
import android.app.Application;
import android.graphics.Rect;
import android.os.Build;
import android.os.Looper;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.widget.TextView;
import com.qayshp.ambientguardian.node.CaptureService;
import java.time.Duration;
import java.util.concurrent.atomic.AtomicLong;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.Robolectric;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.RuntimeEnvironment;
import org.robolectric.android.controller.ActivityController;
import org.robolectric.android.controller.ServiceController;
import org.robolectric.annotation.Config;
import org.robolectric.shadows.ShadowAlertDialog;
import org.robolectric.util.ReflectionHelpers;
import static org.junit.Assert.*;
import static org.robolectric.Shadows.shadowOf;

@RunWith(RobolectricTestRunner.class)
@Config(sdk = {28, 33, 35})
public class ImmersiveModeTest {
    private final Application app = RuntimeEnvironment.getApplication();

    private static boolean modern() {
        return Build.VERSION.SDK_INT >= Build.VERSION_CODES.R;
    }

    private static void assertImmersive(ClockActivity activity) {
        Window window = activity.getWindow();
        if (modern()) {
            WindowInsetsController controller = window.getInsetsController();
            assertNotNull("Modern window needs an insets controller", controller);
            assertEquals(WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE,
                    controller.getSystemBarsBehavior());
            assertTrue("Both system bars should be requested hidden",
                    systemBarsRequestedHidden(controller));
        } else {
            int flags = window.getDecorView().getSystemUiVisibility();
            assertEquals(ImmersiveMode.LEGACY_FLAGS, flags & ImmersiveMode.LEGACY_FLAGS);
        }
    }

    private static void requestBarsVisible(ClockActivity activity) {
        Window window = activity.getWindow();
        if (modern()) {
            WindowInsetsController controller = window.getInsetsController();
            controller.show(WindowInsets.Type.systemBars());
            assertFalse("Test setup should reveal system bars",
                    systemBarsRequestedHidden(controller));
        } else {
            window.getDecorView().setSystemUiVisibility(0);
            assertEquals(0, window.getDecorView().getSystemUiVisibility() & ImmersiveMode.LEGACY_FLAGS);
        }
    }

    private static boolean systemBarsRequestedHidden(WindowInsetsController controller) {
        try {
            java.lang.reflect.Method get = controller.getClass().getMethod("getRequestedVisibleTypes");
            int visible = (Integer) get.invoke(controller);
            return (visible & WindowInsets.Type.systemBars()) == 0;
        } catch (NoSuchMethodException ignored) {
            // Android 13 exposes the state through one bar type at a time.
        } catch (ReflectiveOperationException error) {
            throw new AssertionError(error);
        }
        try {
            java.lang.reflect.Method is = controller.getClass().getMethod("isRequestedVisible", int.class);
            return !(Boolean) is.invoke(controller, WindowInsets.Type.statusBars())
                    && !(Boolean) is.invoke(controller, WindowInsets.Type.navigationBars());
        } catch (ReflectiveOperationException error) {
            throw new AssertionError(error);
        }
    }

    @Test public void initialClockDisplayHidesBothSystemBars() {
        try (ActivityController<ClockActivity> controller =
                     Robolectric.buildActivity(ClockActivity.class).setup()) {
            ClockActivity activity = controller.get();
            assertTrue(activity.findViewById(R.id.clock_pane).isShown());
            assertFalse(activity.findViewById(R.id.camera_pane).isShown());
            assertImmersive(activity);
            for (int id : new int[]{R.id.clock_time, R.id.clock_weekday, R.id.clock_date, R.id.clock_daypart})
                assertFalse(((TextView) activity.findViewById(id)).getText().toString().trim().isEmpty());
            assertTrue(activity.findViewById(R.id.camera_entry).isShown());
        }
    }

    @Test public void returningFromCameraControlsHidesSystemBarsAgain() {
        try (ActivityController<ClockActivity> controller =
                     Robolectric.buildActivity(ClockActivity.class).setup()) {
            ClockActivity activity = controller.get();
            activity.findViewById(R.id.camera_entry).performClick();
            assertTrue(activity.findViewById(R.id.camera_pane).isShown());
            assertImmersive(activity);
            requestBarsVisible(activity);
            activity.findViewById(R.id.back_to_clock).performClick();
            assertTrue(activity.findViewById(R.id.clock_pane).isShown());
            assertImmersive(activity);
        }
    }

    @Test public void foregroundReturnHidesBarsWithoutChangingClockFields() {
        try (ActivityController<ClockActivity> controller =
                     Robolectric.buildActivity(ClockActivity.class).setup()) {
            ClockActivity activity = controller.get();
            AtomicLong wall = new AtomicLong(1800000000000L);
            activity.wallMillis = wall::get;
            controller.pause().resume();
            String time = text(activity, R.id.clock_time);
            String weekday = text(activity, R.id.clock_weekday);
            String date = text(activity, R.id.clock_date);
            String daypart = text(activity, R.id.clock_daypart);
            String camera = text(activity, R.id.camera_entry);
            assertImmersive(activity);
            requestBarsVisible(activity);
            controller.pause().resume();
            assertImmersive(activity);
            assertEquals(time, text(activity, R.id.clock_time));
            assertEquals(weekday, text(activity, R.id.clock_weekday));
            assertEquals(date, text(activity, R.id.clock_date));
            assertEquals(daypart, text(activity, R.id.clock_daypart));
            assertEquals(camera, text(activity, R.id.camera_entry));
        }
    }

    @Test public void focusRestorationAfterSystemDialogHidesBarsAgain() {
        try (ActivityController<ClockActivity> controller =
                     Robolectric.buildActivity(ClockActivity.class).setup()) {
            ClockActivity activity = controller.get();
            controller.windowFocusChanged(false);
            requestBarsVisible(activity);
            controller.windowFocusChanged(true);
            assertImmersive(activity);
        }
    }

    @Test public void recoveryDialogAndPermissionRequestRemainUsableWithBarsHidden() {
        assertTrue(Recovery.prefs(app).edit().putBoolean("enabled", true).commit());
        try (ActivityController<ClockActivity> controller =
                     Robolectric.buildActivity(ClockActivity.class).setup()) {
            ClockActivity activity = controller.get();
            activity.onBackPressed();
            AlertDialog dialog = ShadowAlertDialog.getLatestAlertDialog();
            assertNotNull(dialog);
            assertTrue(dialog.isShowing());
            assertNotNull(dialog.getButton(AlertDialog.BUTTON_NEGATIVE));
            assertNotNull(dialog.getButton(AlertDialog.BUTTON_POSITIVE));
            dialog.dismiss();
            controller.windowFocusChanged(true);
            assertImmersive(activity);
            activity.findViewById(R.id.camera_entry).performClick();
            activity.findViewById(R.id.camera_start).performClick();
            assertNotNull(shadowOf(activity).getLastRequestedPermission());
            assertImmersive(activity);
        } finally {
            Recovery.prefs(app).edit().clear().commit();
        }
    }

    @Test public void recreationRestoresImmersiveModeAndOpenPane() {
        try (ActivityController<ClockActivity> controller =
                     Robolectric.buildActivity(ClockActivity.class).setup()) {
            ClockActivity activity = controller.get();
            requestBarsVisible(activity);
            controller.recreate();
            assertTrue(controller.get().findViewById(R.id.clock_pane).isShown());
            assertImmersive(controller.get());
            controller.get().findViewById(R.id.camera_entry).performClick();
            assertImmersive(controller.get());
            requestBarsVisible(controller.get());
            controller.recreate();
            assertTrue(controller.get().findViewById(R.id.camera_pane).isShown());
            assertImmersive(controller.get());
        }
    }

    @Test public void revealedBarsAreNotFoughtByTheClockRefreshLoop() {
        try (ActivityController<ClockActivity> controller =
                     Robolectric.buildActivity(ClockActivity.class).setup()) {
            ClockActivity activity = controller.get();
            assertImmersive(activity);
            requestBarsVisible(activity);
            shadowOf(Looper.getMainLooper()).idleFor(Duration.ofSeconds(61));
            if (modern()) {
                WindowInsetsController insets = activity.getWindow().getInsetsController();
                assertFalse("Refresh loop must leave a transient reveal to the system",
                        systemBarsRequestedHidden(insets));
            } else {
                assertEquals("Refresh loop must leave a transient reveal to the system", 0,
                        activity.getWindow().getDecorView().getSystemUiVisibility()
                                & ImmersiveMode.LEGACY_FLAGS);
            }
        }
    }

    @Test public void cameraOffAndSimulatedCameraOnKeepClockAndControlsImmersive() {
        try (ActivityController<ClockActivity> controller =
                     Robolectric.buildActivity(ClockActivity.class).setup()) {
            ClockActivity activity = controller.get();
            AtomicLong wall = new AtomicLong(1800000000000L);
            activity.wallMillis = wall::get;
            controller.pause().resume();
            assertImmersive(activity);
            String time = text(activity, R.id.clock_time);
            assertEquals("Camera", text(activity, R.id.camera_entry));
            activity.findViewById(R.id.camera_entry).performClick();
            assertTrue(activity.findViewById(R.id.camera_pane).isShown());
            assertEquals("Camera stopped", text(activity, R.id.camera_status));
            assertTrue(activity.findViewById(R.id.camera_start).isEnabled());
            assertFalse(activity.findViewById(R.id.camera_stop).isEnabled());
            assertImmersive(activity);
            activity.findViewById(R.id.back_to_clock).performClick();
            assertEquals(time, text(activity, R.id.clock_time));
            assertEquals("Camera", text(activity, R.id.camera_entry));

            ServiceController<CaptureService> service = Robolectric.buildService(CaptureService.class).create();
            try {
                ReflectionHelpers.setField(service.get(), "state", "Active, front camera 640 × 480; rotation 0°");
                ReflectionHelpers.setStaticField(CaptureService.class, "current", service.get());
                controller.pause().resume();
                assertTrue(CaptureService.isActive());
                assertEquals("Camera · on", text(activity, R.id.camera_entry));
                assertImmersive(activity);
                activity.findViewById(R.id.camera_entry).performClick();
                assertEquals("Camera on", text(activity, R.id.camera_status));
                assertTrue(activity.findViewById(R.id.back_to_clock).isShown());
                assertTrue(activity.findViewById(R.id.camera_stop).isEnabled());
                assertImmersive(activity);
                requestBarsVisible(activity);
                activity.findViewById(R.id.back_to_clock).performClick();
                assertEquals("Camera · on", text(activity, R.id.camera_entry));
                assertImmersive(activity);
            } finally {
                ReflectionHelpers.setStaticField(CaptureService.class, "current", null);
                service.destroy();
            }
        }
    }

    @Test @Config(qualifiers = "w1280dp-h800dp-land-mdpi")
    public void clockNoticeAndActionStayInsideBoundsWhenBarsAreHiddenOrRevealed() {
        try (ActivityController<ClockActivity> controller =
                     Robolectric.buildActivity(ClockActivity.class).setup()) {
            ClockActivity activity = controller.get();
            ViewGroup root = activity.findViewById(R.id.clock_root);
            Rect before = bounds(root, activity.findViewById(R.id.camera_entry));
            requestBarsVisible(activity);
            Rect after = bounds(root, activity.findViewById(R.id.camera_entry));
            assertEquals(before, after);
            assertTrue(after.width() >= 48 && after.height() >= 48);
            assertTrue(root.getWidth() >= after.right && root.getHeight() >= after.bottom);
            for (int id : new int[]{R.id.clock_time, R.id.clock_weekday, R.id.clock_date, R.id.clock_daypart}) {
                View field = activity.findViewById(id);
                assertTrue(field.isShown());
                Rect fieldBounds = bounds(root, field);
                assertTrue(fieldBounds.width() > 0 && fieldBounds.height() > 0);
                assertTrue(fieldBounds.left >= 0 && fieldBounds.top >= 0
                        && fieldBounds.right <= root.getWidth() && fieldBounds.bottom <= root.getHeight());
            }
        }
    }

    @Test @Config(sdk = {33, 35}, qualifiers = "w1280dp-h800dp-land-mdpi")
    public void stableNavigationAndGestureInsetsKeepActionClearWhenBarsAreHidden() {
        try (ActivityController<ClockActivity> controller =
                     Robolectric.buildActivity(ClockActivity.class).setup()) {
            ClockActivity activity = controller.get();
            ViewGroup root = activity.findViewById(R.id.clock_root);
            WindowInsets insets = new WindowInsets.Builder()
                    .setSystemWindowInsets(android.graphics.Insets.NONE)
                    .setInsetsIgnoringVisibility(WindowInsets.Type.navigationBars(),
                            android.graphics.Insets.of(0, 0, 48, 0))
                    .setInsets(WindowInsets.Type.mandatorySystemGestures(),
                            android.graphics.Insets.of(0, 0, 0, 48))
                    .setVisible(WindowInsets.Type.navigationBars(), false)
                    .setVisible(WindowInsets.Type.mandatorySystemGestures(), true)
                    .build();
            root.dispatchApplyWindowInsets(insets);
            Rect entry = bounds(root, activity.findViewById(R.id.camera_entry));
            assertTrue("Camera action clears the right navigation inset: " + entry,
                    entry.right <= 1280 - 48);
            assertTrue("Camera action clears the bottom gesture inset: " + entry,
                    entry.bottom <= 800 - 48);
        }
    }

    private static String text(ClockActivity activity, int id) {
        return ((TextView) activity.findViewById(id)).getText().toString();
    }

    private static Rect bounds(ViewGroup root, View view) {
        root.measure(View.MeasureSpec.makeMeasureSpec(1280, View.MeasureSpec.EXACTLY),
                View.MeasureSpec.makeMeasureSpec(800, View.MeasureSpec.EXACTLY));
        root.layout(0, 0, 1280, 800);
        Rect bounds = new Rect();
        view.getDrawingRect(bounds);
        root.offsetDescendantRectToMyCoords(view, bounds);
        return bounds;
    }
}
