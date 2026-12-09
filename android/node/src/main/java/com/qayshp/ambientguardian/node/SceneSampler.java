package com.qayshp.ambientguardian.node;

import java.nio.ByteBuffer;
import java.util.Arrays;

/** Camera-thread luma measurements. An event describes the confirmation frame. */
final class SceneSampler {
    private static final int COLS = 32, ROWS = 24, N = COLS * ROWS;
    private static final int STEP = 24, LOCAL = 18;
    private final int[] current = new int[N], previous = new int[N], baseline = new int[N];
    private final int[] histogram = new int[511], queue = new int[N];
    private final boolean[] changed = new boolean[N];
    private long last = -1, warmUntil, lightSince, lastMovement = -1;
    private int lightSign, movementTicks, oldLeft, oldTop, oldWidth, oldHeight, oldRotation;
    private boolean movementReported;

    void reset() { last = -1; }

    String sample(long captured, ByteBuffer yPlane, int left, int top, int width, int height,
                  int rowStride, int pixelStride, int rotation) {
        boolean restart = last < 0 || captured < last || captured - last > 800 || oldLeft != left
                || oldTop != top || oldWidth != width || oldHeight != height || oldRotation != rotation;
        if (!restart && captured - last < 125) return null;
        last = captured;
        oldLeft = left; oldTop = top; oldWidth = width; oldHeight = height; oldRotation = rotation;
        int origin = yPlane.position();
        for (int row = 0; row < ROWS; row++) {
            int y1 = origin + (top + (4 * row + 1) * height / (4 * ROWS)) * rowStride;
            int y2 = origin + (top + (4 * row + 3) * height / (4 * ROWS)) * rowStride;
            for (int col = 0; col < COLS; col++) {
                int x1 = (left + (4 * col + 1) * width / (4 * COLS)) * pixelStride;
                int x2 = (left + (4 * col + 3) * width / (4 * COLS)) * pixelStride;
                current[row * COLS + col] = ((yPlane.get(y1+x1) & 255) + (yPlane.get(y1+x2) & 255)
                        + (yPlane.get(y2+x1) & 255) + (yPlane.get(y2+x2) & 255)) / 4;
            }
        }
        if (restart) {
            warmUntil = captured + 750;
            lightSign = 0;
            movementTicks = 0;
            movementReported = false;
            lastMovement = -1;
        }
        String event = null;
        if (captured < warmUntil) {
            System.arraycopy(current, 0, baseline, 0, N);
        } else {
            event = classify(captured);
        }
        System.arraycopy(current, 0, previous, 0, N);
        return event;
    }

    private String classify(long now) {
        int brighter = 0, darker = 0;
        Arrays.fill(histogram, 0);
        for (int i = 0; i < N; i++) {
            int delta = current[i] - baseline[i];
            if (delta >= STEP) brighter++;
            if (delta <= -STEP) darker++;
            histogram[255 + current[i] - previous[i]]++;
        }
        int sign = brighter >= N * 3 / 4 ? 1 : darker >= N * 3 / 4 ? -1 : 0;
        if (sign != lightSign) { lightSign = sign; lightSince = now; }
        if (lightSign != 0) {
            movementTicks = 0;
            if (now - lightSince < 625) return null;
            System.arraycopy(current, 0, baseline, 0, N);
            lightSign = 0;
            return sign > 0 ? "brightened" : "dimmed";
        }
        // Follow slow daylight drift without adapting away an abrupt candidate.
        for (int i = 0; i < N; i++)
            baseline[i] += Integer.signum(current[i] - baseline[i]);
        int bucket = 0, total = histogram[0];
        while (total < N / 2) total += histogram[++bucket];
        int globalDelta = bucket - 255;
        int count = 0;
        for (int i = 0; i < N; i++) {
            changed[i] = Math.abs(current[i] - previous[i] - globalDelta) >= LOCAL;
            if (changed[i]) count++;
        }
        // A contiguous patch survives isolated sensor noise. Dispersed/global
        // change (including a camera being moved) is too ambiguous to report.
        boolean local = count >= 5 && count <= N / 3 && largestPatch() >= Math.max(4, (count + 3) / 4);
        if (!local) {
            movementTicks = 0;
            if (lastMovement >= 0 && now - lastMovement >= 1000) movementReported = false;
            return null;
        }
        lastMovement = now;
        if (++movementTicks >= 2 && !movementReported) {
            movementReported = true;
            return "movement";
        }
        return null;
    }

    private int largestPatch() {
        int largest = 0;
        for (int i = 0; i < N; i++) {
            if (!changed[i]) continue;
            int tail = enqueue(i, 0);
            for (int head = 0; head < tail; head++) {
                int p = queue[head];
                if (p % COLS != 0) tail = enqueue(p-1, tail);
                if (p % COLS != COLS-1) tail = enqueue(p+1, tail);
                if (p >= COLS) tail = enqueue(p-COLS, tail);
                if (p < N-COLS) tail = enqueue(p+COLS, tail);
            }
            largest = Math.max(largest, tail);
        }
        return largest;
    }

    private int enqueue(int i, int tail) {
        if (changed[i]) { changed[i] = false; queue[tail++] = i; }
        return tail;
    }
}
