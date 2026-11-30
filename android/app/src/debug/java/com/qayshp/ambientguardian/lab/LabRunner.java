package com.qayshp.ambientguardian.lab;

import com.qayshp.ambientguardian.transport.FrameSource;
import android.app.Activity;
import android.app.Instrumentation;
import android.content.Context;
import android.os.Bundle;
import android.os.Debug;
import android.os.Process;
import android.os.SystemClock;
import org.json.JSONObject;
import java.io.*;
import java.net.*;
import java.text.SimpleDateFormat;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicLong;

/** Debug APK only. No Activity, camera, screen or clock access. */
public final class LabRunner extends Instrumentation {
    private Bundle args;
    private String mode;
    private long intervalMs, maxAgeMs;
    private int port;
    private boolean show;
    private final SimpleDateFormat utc = new SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss.SSS'Z'", Locale.US);
    private final Map<String,Stats> inputs = new LinkedHashMap<>();

    @Override public void onCreate(Bundle arguments) { super.onCreate(arguments); args = arguments; start(); }
    private String opt(String key, String fallback) { return args.getString(key, fallback); }
    private int number(String key, int fallback, int min, int max) {
        int value = Integer.parseInt(opt(key, Integer.toString(fallback)));
        if (value < min || value > max) throw new IllegalArgumentException(key);
        return value;
    }
    private static byte[] read(InputStream input, int limit) throws IOException {
        return read(input,limit,Long.MAX_VALUE);
    }
    private static byte[] read(InputStream input,int limit,long deadline) throws IOException {
        try (InputStream source = input; ByteArrayOutputStream data = new ByteArrayOutputStream()) {
            byte[] buffer = new byte[8192]; int n;
            while ((n = source.read(buffer)) != -1) {
                if (SystemClock.elapsedRealtime() > deadline) throw new SocketTimeoutException("frame deadline");
                if (data.size() + n > limit) throw new IOException("oversized_frame");
                data.write(buffer, 0, n);
            }
            return data.toByteArray();
        }
    }

    private static final class Stats {
        long accepted, visible, insufficient, unavailable, stale, duplicate, skipped, bytes, sourceSkipped;
        String session = "";
        long sequence = -1, previousCapture = -1;
        final Map<String,LatencySamples> samples = new LinkedHashMap<>();
        void add(String key, double value) { samples.computeIfAbsent(key, k -> new LatencySamples()).add(value); }
        JSONObject summary(double seconds) throws Exception {
            JSONObject result = new JSONObject().put("processed", accepted).put("visible", visible)
                .put("insufficient", insufficient).put("unavailable", unavailable).put("stale",stale)
                .put("duplicate",duplicate).put("schedule_skipped",skipped).put("source_sequences_skipped",sourceSkipped)
                .put("jpeg_bytes_received",bytes).put("effective_fps",accepted/seconds);
            for (Map.Entry<String,LatencySamples> entry : samples.entrySet())
                result.put(entry.getKey(),entry.getValue().summary());
            return result;
        }
    }

    private static class Fetch {
        String session, timeBasis; Boolean motion; long sequence, capture, age; byte[] jpeg;
    }
    private com.qayshp.ambientguardian.transport.DirectLink direct;

    private Fetch request(int targetPort, String token) throws IOException {
        long deadline = SystemClock.elapsedRealtime() + 2500;
        HttpURLConnection conn = direct != null && targetPort == port ? direct.open(targetPort)
            : (HttpURLConnection)new URL("http://127.0.0.1:"+targetPort+"/v1/frame").openConnection(Proxy.NO_PROXY);
        try {
            conn.setConnectTimeout(1200); conn.setReadTimeout(1500); conn.setUseCaches(false);
            conn.setInstanceFollowRedirects(false);
            conn.setRequestProperty("Authorization", "Bearer "+token);
            conn.setRequestProperty("Connection", "close");
            int response = conn.getResponseCode();
            if (response != 200) throw new IOException(response == 401 ? "auth_rejected" :
                    (response == 503 ? "camera_unavailable" : "source_unreachable"));
            Fetch frame = new Fetch(); frame.session = conn.getHeaderField("X-AG-Session");
            frame.timeBasis = conn.getHeaderField("X-AG-Time-Basis");
            if (!Arrays.asList("sensor-realtime","image-delivery","fixture-production").contains(frame.timeBasis))
                frame.timeBasis = "source-unverified";
            String motion = conn.getHeaderField("X-AG-Motion");
            if ("1".equals(motion)) frame.motion = true;
            else if ("0".equals(motion)) frame.motion = false;
            if (frame.session == null || !frame.session.matches("[a-zA-Z0-9_-]{1,80}") ||
                    !"image/jpeg".equalsIgnoreCase(conn.getContentType())) throw new IOException("invalid_headers");
            try {
                frame.age = Long.parseLong(conn.getHeaderField("X-AG-Age-Ms"));
                frame.sequence = Long.parseLong(conn.getHeaderField("X-AG-Sequence"));
                frame.capture = Long.parseLong(conn.getHeaderField("X-AG-Capture-Ms"));
                if (frame.age < 0 || frame.sequence < 0 || frame.capture < 0) throw new NumberFormatException();
            } catch (NumberFormatException e) { throw new IOException("invalid_headers"); }
            frame.jpeg = read(conn.getInputStream(), 1048576, deadline);
            return frame;
        } finally { conn.disconnect(); }
    }

    private void emit(JSONObject event) {
        if (!show) return;
        Bundle bundle = new Bundle(); bundle.putString("event",event.toString()); sendStatus(0,bundle);
    }
    private void analyze(String id, Detector detector, byte[] fixture, int targetPort, String token) throws Exception {
        Stats stats = inputs.computeIfAbsent(id,k -> new Stats());
        double start = Detector.now();
        JSONObject obs = new JSONObject().put("version",1).put("source_id",id)
                .put("backend", detector.name).put("person_visible",JSONObject.NULL).put("confidence",JSONObject.NULL)
                .put("score",JSONObject.NULL).put("posture",JSONObject.NULL).put("error",JSONObject.NULL)
                .put("freshness","unknown").put("age_upper_ms",JSONObject.NULL)
                .put("time_basis","source-unverified").put("motion",JSONObject.NULL).put("jpeg_bytes",0)
                .put("session",JSONObject.NULL).put("sequence",JSONObject.NULL).put("capture_elapsed_ms",JSONObject.NULL);
        JSONObject times = new JSONObject(); obs.put("timings_ms",times);
        try {
            Fetch frame;
            if (fixture != null) {
                frame = new Fetch(); frame.session = "fixture"; frame.timeBasis = "fixture-production"; frame.sequence = stats.sequence + 1;
                frame.capture = SystemClock.elapsedRealtime(); frame.age = 0; frame.jpeg = fixture;
            } else frame = request(targetPort, token);
            double received = Detector.now();
            obs.put("receipt_utc",utc.format(new Date())).put("session",frame.session).put("time_basis",frame.timeBasis)
                    .put("sequence",frame.sequence).put("capture_elapsed_ms",frame.capture);
            double elapsed = received - start, ageAtReceipt = frame.age + elapsed;
            times.put("request",elapsed); obs.put("jpeg_bytes",frame.jpeg.length);
            if (fixture == null) stats.bytes += frame.jpeg.length;
            stats.add("request_ms",elapsed);
            boolean sameSession = frame.session.equals(stats.session);
            boolean repeatedSensor = "sensor-realtime".equals(frame.timeBasis) && frame.capture == stats.previousCapture;
            boolean badCaptureTime = frame.capture < stats.previousCapture || repeatedSensor;
            if (ageAtReceipt > maxAgeMs) {
                stats.stale++; obs.put("freshness","stale").put("health","stale_frame").put("error","stale_frame")
                                  .put("age_upper_ms",ageAtReceipt);
            } else if (sameSession && (frame.sequence <= stats.sequence || badCaptureTime)) {
                stats.duplicate++; obs.put("freshness","stale").put("health","stale_frame").put("error",badCaptureTime ? "capture_time_did_not_advance" : "repeated_sequence")
                                      .put("age_upper_ms",ageAtReceipt);
            } else {
                if (sameSession) stats.sourceSkipped += frame.sequence - stats.sequence - 1;
                stats.session = frame.session; stats.sequence = frame.sequence; stats.previousCapture = frame.capture;
                Detector.Result result = detector.run(frame.jpeg);
                double processing = Detector.now() - start, resultAge = frame.age + processing;
                stats.add("decode_ms",result.decodeMs); stats.add("preprocess_ms",result.preprocessMs);
                stats.add("inference_ms",result.inferenceMs); stats.add("processing_ms",processing);
                stats.add("age_upper_ms",resultAge);
                times.put("decode",result.decodeMs).put("preprocess",result.preprocessMs)
                     .put("inference",result.inferenceMs).put("processing",processing);
                obs.put("age_upper_ms",resultAge);
                if (resultAge > maxAgeMs) {
                    stats.stale++; obs.put("health","stale_frame").put("freshness","stale").put("error","expired_during_analysis");
                } else if (result.insufficient) {
                    stats.insufficient++; obs.put("health","unusable_frame").put("freshness","fresh").put("error","low_information");
                } else {
                    stats.accepted++; if (result.count > 0) stats.visible++;
                    obs.put("health","ok").put("freshness","fresh").put("person_visible",result.count>0)
                            .put("motion",frame.motion == null ? JSONObject.NULL : frame.motion)
                            .put("score",Double.isNaN(result.score) ? JSONObject.NULL : result.score);
                }
            }
        } catch (IOException | RuntimeException e) {
            stats.unavailable++;
            String error = e.getMessage();
            String health = "camera_unavailable".equals(error) ? "camera_unavailable" :
                (e instanceof IOException ? "source_unreachable" : "unusable_frame");
            obs.put("health",health).put("error",health);
        }
        if (!obs.has("receipt_utc")) obs.put("receipt_utc",JSONObject.NULL);
        obs.put("result_utc",utc.format(new Date())); emit(obs);
    }

    @Override public void onStart() {
        super.onStart();
        utc.setTimeZone(TimeZone.getTimeZone("UTC"));
        Bundle report = new Bundle();
        FrameSource source = null;
        ScheduledExecutorService localPublisher = null;
        try {
            Context ctx = getTargetContext();
            mode = opt("mode","local");
            if (!Arrays.asList("local","source","hub","dual","dual-cameras","dual-loopback").contains(mode)) throw new IllegalArgumentException("mode");
            int seconds = number("seconds", 20, 1, 86400);
            intervalMs = number("interval_ms", 2000, 100, 60000);
            maxAgeMs = number("max_age_ms", 5000, 100, 60000);
            port = number("port", 18774, 1024, 65535);
            show = "true".equals(opt("show","false"));
            boolean loopback = mode.equals("dual-loopback");
            boolean twoCameras = loopback || mode.equals("dual-cameras");
            boolean remote = mode.equals("hub") || mode.equals("dual") || twoCameras;
            int ownPort = number("own_port", loopback ? 18777 : 18774, 1024, 65535);
            String ownToken = loopback ? FrameSource.token(ctx) : (twoCameras ?
                    FrameSource.readToken(new File(ctx.getFilesDir(),"own-token")) : null);
            String tokenFile = opt("wifi_peer","").isEmpty() ? "remote-token" : "direct-token";
            String token = remote ? FrameSource.readToken(new File(ctx.getFilesDir(),tokenFile)) : null;
            String file = opt("fixture","walk.jpg");
            if (!file.matches("[a-zA-Z0-9_-]+\\.jpg")) throw new IllegalArgumentException("fixture");
            byte[] fixture = (mode.equals("hub") || mode.equals("dual-cameras")) ? null : read(ctx.getAssets().open(file),1048576);
            boolean serving = mode.equals("source");
            String directBind = opt("wifi_bind","");
            String directPeer = opt("wifi_peer","");
            if (!directPeer.isEmpty() && remote)
                direct = new com.qayshp.ambientguardian.transport.DirectLink(ctx, directPeer);
            if (direct != null) {
                // Exercise pinning and token rejection before measuring this direct route.
                try {
                    request(port, "deliberately-unpaired");
                    throw new IllegalStateException("unauthenticated_fetch_succeeded");
                } catch (javax.net.ssl.SSLException e) {
                    throw new IOException("tls_verification_failed");
                } catch (IOException e) {
                    if (!"auth_rejected".equals(e.getMessage())) throw new IOException("tls_probe_unreachable");
                }
            }
            long freezeAfter = number("freeze_after_ms",0,0,86400000);
            double initStart = Detector.now();
            Detector detector = null;
            if (!serving) {
                try { detector = new Detector(ctx,opt("backend","hog")); }
                catch (RuntimeException | LinkageError e) {
                    JSONObject failure = new JSONObject().put("version",1).put("backend",opt("backend","hog"))
                            .put("health","model_unavailable").put("error",e.getClass().getSimpleName())
                            .put("freshness","unknown").put("person_visible",JSONObject.NULL)
                            .put("processed",0).put("model_init_ms",Detector.now()-initStart);
                    report.putString("summary",failure.toString()); report.putString("error","model_unavailable");
                    finish(Activity.RESULT_CANCELED,report); return;
                }
            }
            double modelInit = Detector.now() - initStart;
            if (serving) {
                String key = FrameSource.token(ctx);
                InetAddress allowed = directBind.isEmpty() ? null :
                        com.qayshp.ambientguardian.transport.DirectLink.localV4(opt("wifi_allow",""));
                source = directBind.isEmpty() ? new FrameSource(port,key) :
                    new FrameSource(com.qayshp.ambientguardian.transport.DirectLink.listener(ctx,directBind,port),
                            key,"fixture-production", allowed);
            }
            if (loopback) {
                source = new FrameSource(ownPort,ownToken);
                final FrameSource publisher = source;
                final AtomicLong counter = new AtomicLong();
                publisher.update(counter.incrementAndGet(),SystemClock.elapsedRealtime(),fixture);
                localPublisher = Executors.newSingleThreadScheduledExecutor();
                localPublisher.scheduleWithFixedDelay(() -> publisher.update(counter.incrementAndGet(),
                        SystemClock.elapsedRealtime(),fixture), 500, 500, TimeUnit.MILLISECONDS);
            }
            long begin = SystemClock.elapsedRealtime(), next = begin, end = begin + seconds*1000L;
            long cpuBegin = Process.getElapsedCpuTime();
            long pssMax = 0, nextPssSample = begin;
            long produced = 0;
            while (SystemClock.elapsedRealtime() < end) {
                if (serving) {
                    if (freezeAfter == 0 || SystemClock.elapsedRealtime() - begin < freezeAfter)
                        source.update(++produced, SystemClock.elapsedRealtime(), fixture);
                }
                else {
                    if (remote) analyze("remote",detector,null,port,token);
                    if (twoCameras) analyze(loopback?"local-loopback-fixture":"local-camera",detector,null,ownPort,ownToken);
                    else if (!mode.equals("hub")) analyze("local-fixture",detector,fixture,0,null);
                }
                if (SystemClock.elapsedRealtime() >= nextPssSample) {
                    pssMax = Math.max(pssMax, Debug.getPss());
                    nextPssSample = SystemClock.elapsedRealtime() + 10000;
                }
                next += intervalMs;
                long now = SystemClock.elapsedRealtime();
                if (next < now) {
                    long missed = (now - next)/intervalMs + 1;
                    for (Stats entry : inputs.values()) entry.skipped += missed;
                    next += missed * intervalMs;
                }
                SystemClock.sleep(Math.max(0,Math.min(end,next)-SystemClock.elapsedRealtime()));
            }
            double elapsed = (SystemClock.elapsedRealtime()-begin)/1000.0;
            JSONObject output = new JSONObject().put("mode",mode).put("duration_s",elapsed)
                    .put("model_init_ms",modelInit).put("source_frames",produced)
                    .put("process_cpu_pct_one_core",(Process.getElapsedCpuTime()-cpuBegin)/(elapsed*10.0))
                    .put("sampled_peak_pss_kib",pssMax);
            if (!serving) output.put("opencv_threads",org.opencv.core.Core.getNumThreads());
            for (Map.Entry<String,Stats> entry : inputs.entrySet()) output.put(entry.getKey(),entry.getValue().summary(elapsed));
            report.putString("summary",output.toString()); finish(Activity.RESULT_OK,report);
        } catch (Exception | LinkageError e) {
            report.putString("error",e.getClass().getSimpleName()+": "+e.getMessage()); finish(Activity.RESULT_CANCELED,report);
        } finally {
            if (localPublisher != null) localPublisher.shutdownNow();
            if (source != null) source.close();
        }
    }
}
