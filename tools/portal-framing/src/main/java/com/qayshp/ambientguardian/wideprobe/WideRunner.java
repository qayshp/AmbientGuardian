package com.qayshp.ambientguardian.wideprobe;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Context;
import android.graphics.RectF;
import android.os.Bundle;
import android.os.SystemClock;

import com.facebook.portal.smartcamera.client.base.api.common.ModeSpec;
import com.facebook.portal.smartcamera.client.base.api.common.concurrent.AsyncResult;
import com.facebook.portal.smartcamera.client.base.api.control.ControlConnection;
import com.facebook.portal.smartcamera.client.base.api.control.SmartCameraControlConnectionFactory;
import com.facebook.portal.smartcamera.client.base.api.metadata.MetadataBuffer;
import com.facebook.portal.smartcamera.client.base.api.metadata.MetadataConnection;
import com.facebook.portal.smartcamera.client.base.api.metadata.SmartCameraMetadataConnectionFactory;
import com.facebook.portal.smartcamera.client.base.api.metadata.Topic;

import java.io.File;
import java.util.Arrays;
import java.util.List;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.TimeUnit;

public final class WideRunner extends Instrumentation {
    private static final List<Topic.Frame<?>> TOPICS =
        Arrays.asList(Topic.Frame.Crop.key(), Topic.Frame.FullFovAspectRatio.key());
    private Bundle args;

    @Override public void onCreate(Bundle arguments) {
        super.onCreate(arguments);
        args = arguments == null ? new Bundle() : arguments;
        start();
    }

    private static <T> T await(AsyncResult<T> operation) throws Exception {
        CompletableFuture<T> value = new CompletableFuture<>();
        operation.addListener(result -> {
            if (result.isSuccessful()) value.complete(result.getValue());
            else value.completeExceptionally(result.getThrowable());
        }, Runnable::run);
        return value.get(8, TimeUnit.SECONDS);
    }

    private void mark(String phase, String detail) {
        Bundle update = new Bundle();
        update.putString("wide_phase", phase);
        update.putString("detail", detail);
        update.putLong("elapsed_ms", SystemClock.elapsedRealtime());
        sendStatus(1, update);
    }

    private static String reason(Exception e) {
        Throwable cause = (e instanceof ExecutionException && e.getCause() != null) ? e.getCause() : e;
        return cause.getClass().getSimpleName() + ": " + cause.getMessage();
    }

    private static String modeName(ModeSpec mode) {
        if (mode == null) return "unknown";
        if (mode instanceof ModeSpec.Fixed) {
            ModeSpec.Fixed f = (ModeSpec.Fixed) mode;
            return "Fixed(" + f.getRelativeCameraCropCenterX() + "," +
                f.getRelativeCameraCropCenterY() + "," + f.getRelativeCameraCropScale() + ")";
        }
        return mode.getClass().getSimpleName();
    }

    private String crop(MetadataConnection metadata) {
        try {
            MetadataBuffer frame = metadata.getFrameMetadata(TOPICS);
            if (frame == null) return "unknown";
            RectF r = frame.containsTopic(Topic.Frame.Crop.key()) ? Topic.Frame.Crop.read(frame) : null;
            String aspect = frame.containsTopic(Topic.Frame.FullFovAspectRatio.key()) ?
                String.valueOf(Topic.Frame.FullFovAspectRatio.read(frame)) : "unknown";
            return "crop=" + (r == null ? "unknown" : r.toShortString()) + " full_fov_aspect=" + aspect;
        } catch (Exception e) {
            return "crop_unavailable=" + reason(e);
        }
    }

    @Override public void onStart() {
        Context context = getTargetContext();
        File release = new File(context.getFilesDir(), "release");
        MetadataConnection metadata = null;
        ControlConnection control = null;
        ControlConnection.ControlSession session = null;
        ModeSpec baseline = null;
        boolean attempted = false;
        boolean success = false;
        try {
            int seconds = Integer.parseInt(args.getString("seconds", "45"));
            if (seconds < 3 || seconds > 120) throw new IllegalArgumentException("seconds outside 3..120");
            if (release.exists() && !release.delete()) throw new IllegalStateException("old release marker");
            mark("CONNECTING", "Meta Smart Camera 1.4.0");
            metadata = await(new SmartCameraMetadataConnectionFactory(context).connect());
            control = await(new SmartCameraControlConnectionFactory(context).connect());
            CompletableFuture<Boolean> available = new CompletableFuture<>();
            control.subscribeControlAvailability().addSubscriber(value -> {
                if (Boolean.TRUE.equals(value)) available.complete(true);
            }, Runnable::run, true);
            available.get(8, TimeUnit.SECONDS);
            baseline = metadata.getMode();
            if (baseline == null) throw new IllegalStateException("missing baseline mode");
            mark("BASELINE", modeName(baseline) + " " + crop(metadata));
            session = control.requestControls();
            if (session == null) throw new IllegalStateException("control unavailable");
            ModeSpec.Fixed target = ModeSpec.Fixed.newBuilder().setCameraFrameCrop(.5f, .5f, 1f)
                .setAutoCameraFaceMetering().build();
            attempted = true;
            session.setMode(target);
            mark("FIXED_REQUESTED", modeName(target));
            long end = SystemClock.elapsedRealtime() + seconds * 1000L;
            boolean confirmed = false;
            long nextReport = 0;
            while (SystemClock.elapsedRealtime() < end && !release.exists()) {
                if (session.isRevoked() || session.getCloseFuture().isDone())
                    throw new IllegalStateException("control lost");
                long now = SystemClock.elapsedRealtime();
                if (now >= nextReport) {
                    ModeSpec actual = metadata.getMode();
                    boolean match = actual instanceof ModeSpec.Fixed &&
                        ((ModeSpec.Fixed) actual).getRelativeCameraCropCenterX() == .5f &&
                        ((ModeSpec.Fixed) actual).getRelativeCameraCropCenterY() == .5f &&
                        ((ModeSpec.Fixed) actual).getRelativeCameraCropScale() == 1f;
                    mark(match ? "FIXED_CONFIRMED" : "PENDING", modeName(actual) + " " + crop(metadata));
                    confirmed = match;
                    nextReport = now + 1000;
                }
                SystemClock.sleep(100);
            }
            success = confirmed;
        } catch (Exception e) {
            mark("FAILED", reason(e));
        } finally {
            if (attempted && session != null && metadata != null) {
                try {
                    session.setMode(baseline);
                    long stop = SystemClock.elapsedRealtime() + 1800L;
                    ModeSpec actual = metadata.getMode();
                    while (!baseline.equals(actual) && SystemClock.elapsedRealtime() < stop) {
                        SystemClock.sleep(100);
                        actual = metadata.getMode();
                    }
                    boolean restored = baseline.equals(actual);
                    mark(restored ? "RESTORED" : "RESTORE_UNCONFIRMED", modeName(actual));
                    success &= restored;
                } catch (Exception e) {
                    mark("RESTORE_FAILED", reason(e));
                    success = false;
                }
            }
            if (session != null) session.close();
            if (control != null) control.close();
            if (metadata != null) metadata.close();
            if (release.exists()) release.delete();
            mark("RELEASED", "SDK handles closed");
            Bundle summary = new Bundle();
            summary.putBoolean("wide_success", success);
            finish(success ? Activity.RESULT_OK : Activity.RESULT_CANCELED, summary);
        }
    }
}
