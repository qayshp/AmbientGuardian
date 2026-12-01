package com.qayshp.ambientguardian.node;

import java.util.LinkedHashMap;

/** Camera-handler only. Match exact sensor timestamps in either callback order. */
final class CaptureResultMatch<T> {
    private final LinkedHashMap<Long,T> recent=new LinkedHashMap<>();
    private long pendingTime=-1;
    private java.util.function.Consumer<T> pending;

    void result(long sensorTime,T metadata) {
        if(sensorTime==pendingTime && pending!=null) {
            java.util.function.Consumer<T> consumer=pending;
            pending=null;
            pendingTime=-1;
            consumer.accept(metadata);
        } else {
            recent.put(sensorTime,metadata);
            if(recent.size()>16) recent.remove(recent.keySet().iterator().next());
        }
    }

    void image(long sensorTime,java.util.function.Consumer<T> consumer) {
        // Supersede a previous unverified snapshot even when the newer one matches immediately.
        pending=null;
        pendingTime=-1;
        T match=recent.remove(sensorTime);
        if(match!=null) consumer.accept(match);
        else { pendingTime=sensorTime; pending=consumer; }
    }

    void clear() { recent.clear(); pending=null; pendingTime=-1; }
}
