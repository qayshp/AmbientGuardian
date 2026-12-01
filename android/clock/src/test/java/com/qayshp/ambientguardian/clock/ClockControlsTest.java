package com.qayshp.ambientguardian.clock;

import android.content.Context;
import android.graphics.Rect;
import android.os.Looper;
import android.text.Editable;
import android.text.TextWatcher;
import android.view.View;
import android.view.ViewGroup;
import android.view.accessibility.AccessibilityManager;
import android.widget.TextView;
import java.time.Duration;
import java.util.concurrent.atomic.AtomicInteger;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.Robolectric;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.android.controller.ActivityController;
import org.robolectric.annotation.Config;
import org.robolectric.shadows.ShadowAccessibilityManager;
import org.robolectric.shadows.ShadowBuild;
import static org.junit.Assert.*;
import static org.robolectric.Shadows.shadowOf;

@RunWith(RobolectricTestRunner.class)
@Config(sdk = 28)
public class ClockControlsTest {
    @Test @Config(qualifiers = "w1280dp-h800dp-land-mdpi")
    public void portalButtonBoundsClearTheSystemGestureAreaWithoutInsets() {
        ShadowBuild.setModel("PortalGo");
        ShadowBuild.setDevice("terry");
        try (ActivityController<ClockActivity> controller = Robolectric.buildActivity(ClockActivity.class).setup()) {
            ClockActivity activity = controller.get();
            ViewGroup root = activity.findViewById(R.id.clock_root);
            assertClearsGestureArea(root, activity.findViewById(R.id.camera_entry));
            activity.findViewById(R.id.camera_entry).performClick();
            assertClearsGestureArea(root, activity.findViewById(R.id.camera_start));
            assertClearsGestureArea(root, activity.findViewById(R.id.camera_stop));
            assertClearsGestureArea(root, activity.findViewById(R.id.back_to_clock));
        }
    }

    private static void assertClearsGestureArea(ViewGroup root, View button) {
        root.measure(View.MeasureSpec.makeMeasureSpec(1280, View.MeasureSpec.EXACTLY),
                View.MeasureSpec.makeMeasureSpec(800, View.MeasureSpec.EXACTLY));
        root.layout(0, 0, 1280, 800);
        Rect bounds = new Rect();
        button.getDrawingRect(bounds);
        root.offsetDescendantRectToMyCoords(button, bounds);
        assertTrue("Button has a full tap target: " + bounds, bounds.height() >= 48 && bounds.width() >= 48);
        assertTrue("Button stays above y=775: " + bounds, bounds.bottom <= 775);
    }

    @Test public void stoppedControlsProduceNoTextOrAccessibilityChangesWhileIdle() {
        try (ActivityController<ClockActivity> controller = Robolectric.buildActivity(ClockActivity.class).setup()) {
            ClockActivity activity = controller.get();
            ShadowAccessibilityManager accessibility = shadowOf(
                    (AccessibilityManager) activity.getSystemService(Context.ACCESSIBILITY_SERVICE));
            accessibility.setEnabled(true);
            activity.findViewById(R.id.camera_entry).performClick();
            shadowOf(Looper.getMainLooper()).idleFor(Duration.ofSeconds(1));
            TextView status = activity.findViewById(R.id.camera_status);
            assertEquals("Camera stopped", status.getText().toString());
            assertEquals("Stopped", status.createAccessibilityNodeInfo().getContentDescription());
            AtomicInteger mutations = new AtomicInteger();
            TextWatcher watcher = new TextWatcher() {
                public void afterTextChanged(Editable text) { mutations.incrementAndGet(); }
                public void beforeTextChanged(CharSequence s, int start, int count, int after) {}
                public void onTextChanged(CharSequence s, int start, int before, int count) {}
            };
            status.addTextChangedListener(watcher);
            ((TextView) activity.findViewById(R.id.preview_status)).addTextChangedListener(watcher);
            int before = accessibility.getSentAccessibilityEvents().size();
            shadowOf(Looper.getMainLooper()).idleFor(Duration.ofSeconds(6));
            assertEquals(0, mutations.get());
            assertEquals(before, accessibility.getSentAccessibilityEvents().size());
            activity.findViewById(R.id.back_to_clock).performClick();
            assertTrue(activity.findViewById(R.id.clock_time).isShown());
        }
    }
}
