package com.qayshp.ambientguardian.node;

import java.nio.ByteBuffer;
import java.util.Arrays;
import org.junit.Test;
import static org.junit.Assert.*;

public class MotionSamplerTest {
    @Test public void stationaryAtStartupAndPeriodicRefreshThroughPaddedRows() {
        MotionSampler policy = new MotionSampler();
        ByteBuffer pixels = ByteBuffer.allocate(48 * 22 + 3);
        pixels.position(3);
        assertTrue(policy.shouldEncode(0, pixels, 2, 2, 32, 18, 48, 1));
        assertFalse(policy.moving(0));
        assertFalse(policy.shouldEncode(1400, pixels, 2, 2, 32, 18, 48, 1));
        assertTrue(policy.shouldEncode(1500, pixels, 2, 2, 32, 18, 48, 1));
        assertTrue(policy.shouldEncode(9000, pixels, 2, 2, 32, 18, 48, 1));
    }

    @Test public void sceneChangeSpeedsSamplingAndExpiresInWallTime() {
        MotionSampler policy = new MotionSampler();
        ByteBuffer pixels = ByteBuffer.allocate(64 * 18);
        assertTrue(policy.shouldEncode(1000, pixels, 0, 0, 32, 18, 64, 2));
        Arrays.fill(pixels.array(), (byte)200);
        assertFalse(policy.shouldEncode(1200, pixels, 0, 0, 32, 18, 64, 2));
        assertTrue(policy.moving(1200));
        assertTrue(policy.shouldEncode(1400, pixels, 0, 0, 32, 18, 64, 2));
        assertTrue(policy.shouldEncode(1800, pixels, 0, 0, 32, 18, 64, 2));
        assertFalse(policy.moving(4200));
        assertTrue(policy.shouldEncode(4200, pixels, 0, 0, 32, 18, 64, 2));
        assertFalse(policy.shouldEncode(4600, pixels, 0, 0, 32, 18, 64, 2));
    }
}
