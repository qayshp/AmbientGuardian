package com.qayshp.ambientguardian.clock;

import android.os.Build;
import android.view.View;
import android.view.Window;
import android.view.WindowInsets;
import android.view.WindowInsetsController;

/** Requests hidden system bars that a caregiver can reveal by an edge swipe. */
final class ImmersiveMode {
    static final int LEGACY_FLAGS = View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
            | View.SYSTEM_UI_FLAG_FULLSCREEN
            | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
            | View.SYSTEM_UI_FLAG_LAYOUT_STABLE
            | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
            | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION;

    private ImmersiveMode() {}

    static void hideSystemBars(Window window) {
        if (window == null) return;
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            hideModern(window);
        } else {
            hideLegacy(window);
        }
    }

    static void hideLegacy(Window window) {
        window.getDecorView().setSystemUiVisibility(LEGACY_FLAGS);
    }

    static void hideModern(Window window) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.R) {
            hideLegacy(window);
            return;
        }
        WindowInsetsController controller = window.getInsetsController();
        if (controller == null) {
            // Keep a usable fullscreen request on a build without decor control.
            hideLegacy(window);
            return;
        }
        controller.setSystemBarsBehavior(WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE);
        controller.hide(WindowInsets.Type.systemBars());
    }
}
