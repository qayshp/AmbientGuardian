package com.qayshp.ambientguardian.node;

import static org.junit.Assert.*;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import org.junit.Test;

public final class CaptureResultMatchTest {
    @Test public void handlesBothCallbackOrdersAndNeverPairsDifferentSensorTimes() {
        CaptureResultMatch<String> match=new CaptureResultMatch<>();
        List<String> delivered=new ArrayList<>();
        match.result(100,"before");
        match.image(100,delivered::add);
        match.image(101,delivered::add);
        match.result(102,"other");
        assertEquals(Arrays.asList("before"),delivered);
        match.result(101,"after");
        assertEquals(Arrays.asList("before","after"),delivered);
    }
    @Test public void onlyOneSnapshotWaitsAndCleanupDropsIt() {
        CaptureResultMatch<String> match=new CaptureResultMatch<>();
        List<String> delivered=new ArrayList<>();
        match.image(1,delivered::add);
        match.image(2,delivered::add);
        match.result(1,"superseded");
        match.result(2,"latest");
        match.image(3,delivered::add);
        match.clear();
        match.result(3,"expired");
        assertEquals(Arrays.asList("latest"),delivered);
    }
    @Test public void oldMetadataIsEvicted() {
        CaptureResultMatch<String> match=new CaptureResultMatch<>();
        List<String> delivered=new ArrayList<>();
        for(int i=1;i<=17;i++) match.result(i,"result-"+i);
        match.image(1,delivered::add);
        assertTrue(delivered.isEmpty());
        match.image(2,delivered::add);
        assertEquals(Arrays.asList("result-2"),delivered);
    }
}
