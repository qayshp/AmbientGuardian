package com.qayshp.ambientguardian.transport;

import android.content.Context;
import android.os.SystemClock;
import android.util.Base64;
import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.util.UUID;
import java.util.concurrent.*;

/** One completed immutable JPEG in RAM. No queue and no image files. */
public final class FrameSource implements Closeable {
    final String session = UUID.randomUUID().toString();
    private final ServerSocket server;
    private final InetAddress allowedPeer;
    private final byte[] authorization;
    private final String timeBasis;
    private final SceneJournal scenes = new SceneJournal();
    private boolean sceneAvailable;
    private volatile Frame latest;
    private volatile boolean closed;
    private volatile Socket activePeer;
    private final ScheduledExecutorService timeout = Executors.newSingleThreadScheduledExecutor();

    static final class Frame {
        final long sequence, captured;
        final byte[] jpeg;
        final Boolean motion;
        Frame(long sequence, long captured, byte[] jpeg, Boolean motion) {
            this.sequence = sequence; this.captured = captured; this.jpeg = jpeg; this.motion = motion;
        }
    }

    public static synchronized String token(Context context) throws IOException {
        File file = new File(context.getFilesDir(), "node-token");
        if (!file.exists()) {
            byte[] key = new byte[32];
            new SecureRandom().nextBytes(key);
            String token = Base64.encodeToString(key, Base64.URL_SAFE | Base64.NO_WRAP | Base64.NO_PADDING);
            try (OutputStream stream = context.openFileOutput("node-token", Context.MODE_PRIVATE)) {
                stream.write(token.getBytes(StandardCharsets.US_ASCII));
            }
        }
        return readToken(file);
    }

    public static String readToken(File file) throws IOException {
        try (BufferedReader reader = new BufferedReader(new FileReader(file))) {
            String value = reader.readLine();
            if (value == null || !value.matches("[A-Za-z0-9_-]{40,64}")) throw new IOException("invalid_token_file");
            return value;
        }
    }

    public FrameSource(int port, String token) throws IOException { this(port, token, "fixture-production"); }

    public FrameSource(int port, String token, String timeBasis) throws IOException {
        this(new ServerSocket(port, 2, InetAddress.getByName("127.0.0.1")), token, timeBasis, null);
    }

    public FrameSource(ServerSocket listener, String token, String timeBasis, InetAddress allowedPeer) {
        this.allowedPeer = allowedPeer;
        this.timeBasis = timeBasis;
        this.authorization = ("Bearer " + token).getBytes(StandardCharsets.US_ASCII);
        server = listener;
        timeout.scheduleWithFixedDelay(() -> {
            synchronized (this) { scenes.prune(SystemClock.elapsedRealtime()); }
        }, 1, 1, TimeUnit.SECONDS);
        new Thread(this::listen, "GuardianNode-loopback").start();
    }

    public void update(long sequence, long captured, byte[] jpeg) { update(sequence, captured, jpeg, null); }
    /** Accepted by this local publisher. No assertion about a downstream reader. */
    public synchronized boolean update(long sequence, long captured, byte[] jpeg, Boolean motion) {
        if (closed) return false;
        latest = new Frame(sequence, captured, jpeg, motion);
        return true;
    }
    public synchronized boolean updateScene(long sequence, long captured, byte[] jpeg, Boolean motion, String event) {
        if (closed) return false;
        sceneAvailable = true;
        if (event != null) scenes.add(sequence, captured, event, jpeg, SystemClock.elapsedRealtime());
        return update(sequence, captured, jpeg, motion);
    }
    public synchronized void invalidate() { latest = null; scenes.clear(); }

    private void listen() {
        while (!closed) {
            try (Socket peer = server.accept()) {
                if (allowedPeer != null && !allowedPeer.equals(peer.getInetAddress())) continue;
                activePeer = peer;
                if (closed) return;
                peer.setSoTimeout(1000);
                ScheduledFuture<?> task = timeout.schedule(() -> closeSocket(peer), 3, TimeUnit.SECONDS);
                try { serve(peer); } finally { task.cancel(false); activePeer = null; }
            } catch (IOException | RejectedExecutionException ignored) { /* timed out or closed */ }
        }
    }

    private void serve(Socket socket) throws IOException {
        BufferedInputStream input = new BufferedInputStream(socket.getInputStream());
        ByteArrayOutputStream header = new ByteArrayOutputStream();
        int suffix = 0;
        long deadline = SystemClock.elapsedRealtime() + 1000;
        while (header.size() < 4096 && SystemClock.elapsedRealtime() < deadline) {
            int ch = input.read();
            if (ch < 0) return;
            header.write(ch);
            suffix = (suffix << 8) | ch;
            if (suffix == 0x0d0a0d0a) break;
        }
        if (suffix != 0x0d0a0d0a) return;
        String[] lines = header.toString("US-ASCII").split("\\r\\n");
        boolean allowed = false;
        String lease = null;
        for (String line : lines) {
            int colon = line.indexOf(':');
            if (colon >= 0 && line.substring(0, colon).equalsIgnoreCase("Authorization"))
                allowed = MessageDigest.isEqual(authorization, line.substring(colon + 1).trim().getBytes(StandardCharsets.US_ASCII));
            if (colon >= 0 && line.substring(0, colon).equalsIgnoreCase("X-AG-Evidence-Lease"))
                lease = line.substring(colon + 1).trim();
        }
        OutputStream out = socket.getOutputStream();
        String status, extra = "";
        byte[] body = new byte[0];
        synchronized (this) {
            long now = SystemClock.elapsedRealtime();
            Frame frame = latest;
            if (!allowed) status = "401 Unauthorized";
            else if (lines[0].matches("GET /v1/frame HTTP/1\\.[01]")) {
                if (sceneAvailable && ("1".equals(lease) || "0".equals(lease))) scenes.lease("1".equals(lease), now);
                if (frame == null || closed) status = "503 Service Unavailable";
                else {
                    status = "200 OK"; body = frame.jpeg;
                    String motion = frame.motion == null ? "" : "X-AG-Motion: " + (frame.motion ? "1" : "0") + "\r\n";
                    extra = motion + (sceneAvailable ? "X-AG-Scene-Events: " + scenes.header(now) + "\r\n" : "")
                            + frameHeaders(frame.sequence, frame.captured, now);
                }
            } else {
                status = "404 Not Found";
                String prefix = "GET /v1/events/" + session + "/";
                if (!closed && sceneAvailable && lines[0].startsWith(prefix)) {
                    String tail = lines[0].substring(prefix.length());
                    if (tail.matches("[1-9][0-9]{0,17}/frame HTTP/1\\.[01]")) {
                        long id = Long.parseLong(tail.substring(0,tail.indexOf('/')));
                        SceneJournal.Event event = scenes.evidence(id,now);
                        if (event != null) {
                            status = "200 OK"; body = event.evidence;
                            extra = "X-AG-Event-Id: "+id+"\r\n" + frameHeaders(event.sequence,event.captured,now);
                        }
                    }
                }
            }
        }
        out.write(("HTTP/1.1 "+status+"\r\nCache-Control: no-store\r\nConnection: close\r\n"+extra+
                "Content-Length: "+body.length+"\r\n\r\n").getBytes(StandardCharsets.US_ASCII));
        out.write(body);
    }

    private String frameHeaders(long sequence, long captured, long now) {
        return "X-AG-Time-Basis: " + timeBasis + "\r\nContent-Type: image/jpeg\r\nX-AG-Session: " + session
                + "\r\nX-AG-Sequence: " + sequence + "\r\nX-AG-Capture-Ms: " + captured
                + "\r\nX-AG-Age-Ms: " + Math.max(0, now-captured) + "\r\n";
    }

    private static void closeSocket(Socket peer) {
        if (peer != null) try { peer.close(); } catch (IOException ignored) {}
    }

    @Override public synchronized void close() {
        closed = true; invalidate();
        closeSocket(activePeer); timeout.shutdownNow();
        try { server.close(); } catch (IOException ignored) {}
    }
}
