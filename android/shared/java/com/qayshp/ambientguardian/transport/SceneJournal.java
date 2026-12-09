package com.qayshp.ambientguardian.transport;

import java.util.ArrayDeque;

/** Session-scoped metadata and opt-in evidence. Protected by the FrameSource lock. */
final class SceneJournal {
    static final int MAX_EVENTS = 16, MAX_STILLS = 4, MAX_BYTES = 2 * 1024 * 1024;
    static final long MAX_AGE_MS = 10_000, LEASE_MS = 6_000;
    static final class Event {
        final long id, sequence, captured;
        final String kind;
        byte[] evidence;
        Event(long id, long sequence, long captured, String kind) {
            this.id=id; this.sequence=sequence; this.captured=captured; this.kind=kind;
        }
    }
    private final ArrayDeque<Event> events = new ArrayDeque<>();
    private long lastId, leaseUntil = -1;

    void lease(boolean enable, long now) {
        prune(now);
        leaseUntil = enable ? now + LEASE_MS : -1;
        if (!enable) clearImages();
    }
    void add(long sequence, long captured, String kind, byte[] jpeg, long now) {
        if (!("brightened".equals(kind) || "dimmed".equals(kind) || "movement".equals(kind)))
            throw new IllegalArgumentException("Unknown scene event");
        prune(now);
        if (now-captured > MAX_AGE_MS) return;
        if (events.size() == MAX_EVENTS) events.removeFirst();
        Event event = new Event(++lastId,sequence,captured,kind);
        events.addLast(event);
        if (now >= leaseUntil || jpeg.length > MAX_BYTES) return;
        event.evidence = jpeg;
        int count = 0, bytes = 0;
        for (java.util.Iterator<Event> it = events.descendingIterator(); it.hasNext();) {
            Event item = it.next();
            if (item.evidence == null) continue;
            bytes += item.evidence.length;
            if (++count > MAX_STILLS || bytes > MAX_BYTES) item.evidence = null;
        }
    }
    String header(long now) {
        prune(now);
        StringBuilder value = new StringBuilder();
        for (Event e : events) {
            if (value.length() != 0) value.append(',');
            value.append(e.id).append(':').append(e.sequence).append(':').append(e.captured).append(':').append(e.kind);
        }
        return value.length() == 0 ? "none" : value.toString();
    }
    Event evidence(long id, long now) {
        prune(now);
        for (Event event : events) if (event.id == id && event.evidence != null) return event;
        return null;
    }
    void clear() { events.clear(); leaseUntil = -1; }
    private void clearImages() { for (Event e : events) e.evidence = null; }
    void prune(long now) {
        if (leaseUntil >= 0 && now >= leaseUntil) { clearImages(); leaseUntil = -1; }
        while (!events.isEmpty() && now-events.getFirst().captured > MAX_AGE_MS) events.removeFirst();
    }
}
