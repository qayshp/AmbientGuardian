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
        new Thread(this::listen, "GuardianNode-loopback").start();
    }

    public void update(long sequence, long captured, byte[] jpeg) { update(sequence, captured, jpeg, null); }
    public void update(long sequence, long captured, byte[] jpeg, Boolean motion) {
        latest = new Frame(sequence, captured, jpeg, motion);
    }
    public void invalidate() { latest = null; }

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
        for (String line : lines) {
            int colon = line.indexOf(':');
            if (colon >= 0 && line.substring(0, colon).equalsIgnoreCase("Authorization"))
                allowed = MessageDigest.isEqual(authorization, line.substring(colon + 1).trim().getBytes(StandardCharsets.US_ASCII));
        }
        Frame frame = latest;
        OutputStream out = socket.getOutputStream();
        String status, extra = "";
        byte[] body = new byte[0];
        if (!allowed) status = "401 Unauthorized";
        else if (!lines[0].matches("GET /v1/frame HTTP/1\\.[01]")) status = "404 Not Found";
        else if (frame == null) status = "503 Service Unavailable";
        else {
            status = "200 OK"; body = frame.jpeg;
            String motion = frame.motion == null ? "" : "X-AG-Motion: " + (frame.motion ? "1" : "0") + "\r\n";
            extra = motion + "X-AG-Time-Basis: " + timeBasis + "\r\nContent-Type: image/jpeg\r\nX-AG-Session: " + session + "\r\nX-AG-Sequence: " + frame.sequence +
                    "\r\nX-AG-Capture-Ms: " + frame.captured + "\r\nX-AG-Age-Ms: " +
                    Math.max(0,SystemClock.elapsedRealtime() - frame.captured) + "\r\n";
        }
        out.write(("HTTP/1.1 "+status+"\r\nCache-Control: no-store\r\nConnection: close\r\n"+extra+
                "Content-Length: "+body.length+"\r\n\r\n").getBytes(StandardCharsets.US_ASCII));
        out.write(body);
    }

    private static void closeSocket(Socket peer) {
        if (peer != null) try { peer.close(); } catch (IOException ignored) {}
    }

    @Override public void close() {
        closed = true; latest = null;
        closeSocket(activePeer); timeout.shutdownNow();
        try { server.close(); } catch (IOException ignored) {}
    }
}
