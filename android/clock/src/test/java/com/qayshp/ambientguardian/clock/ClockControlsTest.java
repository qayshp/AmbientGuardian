package com.qayshp.ambientguardian.clock;

import android.content.Context;
import android.os.Looper;
import android.text.Editable;
import android.text.TextWatcher;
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
import static org.junit.Assert.*;
import static org.robolectric.Shadows.shadowOf;

@RunWith(RobolectricTestRunner.class)
@Config(sdk = 28)
public class ClockControlsTest {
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
