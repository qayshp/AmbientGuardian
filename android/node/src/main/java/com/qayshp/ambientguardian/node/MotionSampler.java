package com.qayshp.ambientguardian.node;

import java.nio.ByteBuffer;

/** Coarse scene change for scheduling. Never interprets motion as a person. */
final class MotionSampler {
    private static final int COLS = 24, ROWS = 18;
    private final int[] previous = new int[COLS * ROWS];
    private long nextCheck, activeUntil, lastEncoded;
    private boolean initialized, encoded;

    boolean shouldEncode(long now, ByteBuffer luma, int left, int top, int width,
                         int height, int rowStride, int pixelStride) {
        if (!initialized || now >= nextCheck) {
            int changed = 0;
            int index = 0;
            int origin = luma.position();
            for (int row = 0; row < ROWS; row++) {
                int y = top + (2 * row + 1) * height / (2 * ROWS);
                for (int col = 0; col < COLS; col++) {
                    int x = left + (2 * col + 1) * width / (2 * COLS);
                    int value = luma.get(origin + y * rowStride + x * pixelStride) & 255;
                    if (Math.abs(previous[index] - value) >= 18) changed++;
                    previous[index++] = value;
                }
            }
            if (initialized && changed >= 18) activeUntil = now + 3000;
            initialized = true;
            nextCheck = now + 200;
        }
        if (encoded && now - lastEncoded < (moving(now) ? 400 : 1500)) return false;
        lastEncoded = now;
        encoded = true;
        return true;
    }

    boolean moving(long now) { return now < activeUntil; }
}
