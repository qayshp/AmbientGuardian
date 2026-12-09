package com.qayshp.ambientguardian.node;

import java.nio.ByteBuffer;
import java.util.ArrayList;
import java.util.Arrays;
import org.junit.Test;
import static org.junit.Assert.*;

public class SceneSamplerTest {
    private final SceneSampler sampler = new SceneSampler();
    private final ArrayList<String> events = new ArrayList<>();
    private long tick;

    // A strided subset of the Y plane with a nonzero buffer position.
    private void frame(int level, int block, int degrees) {
        ByteBuffer y = ByteBuffer.allocate(150 * 52 + 3);
        y.position(3);
        Arrays.fill(y.array(), (byte)227);
        for (int row=0; row<48; row++) for (int col=0; col<64; col++) {
            boolean patch = block >= 0 && col >= block && col < block+10 && row >= 24 && row < 32;
            y.put(3 + (row+2)*150 + (col+3)*2, (byte)(patch ? level+70 : level));
        }
        String event = sampler.sample(tick, y, 3, 2, 64, 48, 150, 2, degrees);
        if (event != null) events.add(event);
        tick += 125;
    }
    private void stable(int level, int count) {
        for (int i=0; i<count; i++) frame(level, -1, 0);
    }
    @Test public void confirmsSustainedLightStepsOnceAndRejectsShortFlash() {
        stable(50,12); stable(140,2); stable(50,12);
        assertTrue(events.isEmpty());
        stable(120,25); stable(92,12);
        assertEquals(Arrays.asList("brightened","dimmed"), events);
    }
    @Test public void movingPartialPatchWithoutPersonModelAndRearmsAfterQuiet() {
        stable(60,12);
        for (int x=0; x<48; x+=2) frame(60,x,0);
        stable(60,14);
        for (int x=48; x>0; x-=2) frame(60,x,0);
        assertEquals(Arrays.asList("movement","movement"), events);
    }
    @Test public void startupRotationAndSamplingGapAcquireANewBaseline() {
        stable(40,12); tick+=2000; stable(150,12);
        for (int i=0;i<16;i++) frame(60,-1,90);
        assertTrue(events.isEmpty());
    }
}
