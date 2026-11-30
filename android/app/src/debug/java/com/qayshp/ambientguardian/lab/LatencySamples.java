package com.qayshp.ambientguardian.lab;

import java.util.Arrays;
import java.util.Random;
import org.json.JSONObject;

/** Exact for the first 4,096 samples, then a uniform bounded reservoir for long runs. */
final class LatencySamples {
    static final int LIMIT = 4096;
    private final Random random = new Random(0x47aa1214L);
    private final double[] values = new double[LIMIT];
    private int seen;

    void add(double value) {
        int slot = seen < LIMIT ? seen : random.nextInt(seen+1);
        seen++;
        if (slot < LIMIT) values[slot]=value;
    }

    JSONObject summary() throws Exception {
        int n = Math.min(seen,LIMIT);
        double[] sorted = Arrays.copyOf(values,n);
        Arrays.sort(sorted);
        return new JSONObject().put("p50",sorted[(int)Math.ceil(n*.5)-1])
                .put("p95",sorted[(int)Math.ceil(n*.95)-1]).put("population",seen).put("retained",n);
    }
}
