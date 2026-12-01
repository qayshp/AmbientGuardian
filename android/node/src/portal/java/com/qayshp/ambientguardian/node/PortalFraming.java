package com.qayshp.ambientguardian.node;

import android.content.Context;
import android.graphics.RectF;
import android.os.Build;
import android.os.SystemClock;

import com.facebook.portal.smartcamera.client.base.api.common.ModeSpec;
import com.facebook.portal.smartcamera.client.base.api.common.concurrent.AsyncResult;
import com.facebook.portal.smartcamera.client.base.api.control.ControlConnection;
import com.facebook.portal.smartcamera.client.base.api.control.SmartCameraControlConnectionFactory;
import com.facebook.portal.smartcamera.client.base.api.metadata.MetadataBuffer;
import com.facebook.portal.smartcamera.client.base.api.metadata.MetadataConnection;
import com.facebook.portal.smartcamera.client.base.api.metadata.SmartCameraMetadataConnectionFactory;
import com.facebook.portal.smartcamera.client.base.api.metadata.Topic;

import java.util.Arrays;
import java.util.List;
import java.util.concurrent.CancellationException;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;
import java.util.function.BooleanSupplier;
import java.util.function.Consumer;

/** Clock-only integration of the Meta Smart Camera 1.4.0 control/metadata protocol. */
public final class PortalFraming {
    private static final List<Topic.Frame<?>> TOPICS =
            Arrays.asList(Topic.Frame.Crop.key(), Topic.Frame.FullFovAspectRatio.key());

    private PortalFraming() {}

    public static boolean isSupportedDevice() {
        return "PortalGo".equalsIgnoreCase(Build.MODEL) && "terry".equalsIgnoreCase(Build.DEVICE);
    }

    public static void install() {
        CaptureService.setFramingFactory(PortalFraming::hold);
    }

    private static void ensureRunning(BooleanSupplier stop) {
        if(stop.getAsBoolean()) throw new CancellationException();
    }

    private static <T> T await(CompletableFuture<T> future, BooleanSupplier stop) throws Exception {
        long deadline=SystemClock.elapsedRealtime()+8000;
        for(;;) {
            ensureRunning(stop);
            if(SystemClock.elapsedRealtime()>=deadline) throw new TimeoutException("Smart Camera connection");
            try { return future.get(100,TimeUnit.MILLISECONDS); }
            catch(TimeoutException waiting) { /* Check Stop between waits. */ }
        }
    }

    private static <T> T connect(AsyncResult<T> operation, Consumer<T> close, BooleanSupplier stop) throws Exception {
        CompletableFuture<T> future=new CompletableFuture<>();
        operation.addListener(result -> {
            if(result.isSuccessful()) {
                T connection=result.getValue();
                if(!future.complete(connection)) close.accept(connection);
            } else future.completeExceptionally(result.getThrowable());
        },Runnable::run);
        try { return await(future,stop); }
        catch(Exception e) {
            // If a connection completes after timeout/Stop, release that connection too.
            if(!future.completeExceptionally(e) && !future.isCompletedExceptionally()) close.accept(future.get());
            throw e;
        }
    }

    private static boolean centeredWide(ModeSpec mode) {
        if(!(mode instanceof ModeSpec.Fixed)) return false;
        ModeSpec.Fixed f=(ModeSpec.Fixed)mode;
        return f.getRelativeCameraCropCenterX()==.5f && f.getRelativeCameraCropCenterY()==.5f
                && f.getRelativeCameraCropScale()==1f;
    }

    private static void hold(Context context, BooleanSupplier stop, CaptureService.FramingListener listener)
            throws Exception {
        if(!isSupportedDevice()) throw new IllegalStateException("Unsupported Portal hardware");
        ControlConnection control=null;
        MetadataConnection metadata=null;
        ControlConnection.ControlSession session=null;
        ModeSpec baseline=null;
        boolean changed=false;
        try {
            metadata=connect(new SmartCameraMetadataConnectionFactory(context).connect(),MetadataConnection::close,stop);
            control=connect(new SmartCameraControlConnectionFactory(context).connect(),ControlConnection::close,stop);
            CompletableFuture<Boolean> available=new CompletableFuture<>();
            control.subscribeControlAvailability().addSubscriber(value -> {
                if(Boolean.TRUE.equals(value)) available.complete(true);
            },Runnable::run,true);
            await(available,stop);
            baseline=metadata.getMode();
            if(baseline==null) throw new IllegalStateException("Prior framing unavailable");
            ensureRunning(stop);
            session=control.requestControls();
            if(session==null) throw new IllegalStateException("Framing controls unavailable");
            ModeSpec.Fixed target=ModeSpec.Fixed.newBuilder().setCameraFrameCrop(.5f,.5f,1f)
                    .setAutoCameraFaceMetering().build();
            ensureRunning(stop);
            changed=true;
            session.setMode(target);
            int consecutive=0;
            long lastGood=SystemClock.elapsedRealtime();
            String prior=baseline.getClass().getSimpleName();
            while(!stop.getAsBoolean()) {
                if(session.isRevoked() || session.getCloseFuture().isDone()) throw new IllegalStateException("Control lost");
                boolean fixed=centeredWide(metadata.getMode());
                MetadataBuffer info=metadata.getFrameMetadata(TOPICS);
                RectF crop=info!=null && info.containsTopic(Topic.Frame.Crop.key()) ? Topic.Frame.Crop.read(info) : null;
                Float aspect=info!=null && info.containsTopic(Topic.Frame.FullFovAspectRatio.key()) ?
                        Topic.Frame.FullFovAspectRatio.read(info) : null;
                boolean full=fixed && crop!=null && Math.abs(crop.left)<=.001f && Math.abs(1f-crop.right)<=.001f
                        && crop.top>=0 && crop.bottom<=1 && crop.bottom>crop.top && aspect!=null && aspect>0;
                consecutive=full?Math.min(2,consecutive+1):0;
                listener.reading(prior,fixed,crop==null?Float.NaN:crop.width(),aspect==null?Float.NaN:aspect,consecutive==2);
                long now=SystemClock.elapsedRealtime();
                if(consecutive==2) lastGood=now;
                else if(now-lastGood>12000) throw new IllegalStateException("Full width unconfirmed");
                SystemClock.sleep(400);
            }
        } catch(CancellationException e) {
            if(!stop.getAsBoolean()) throw e;
        } finally {
            try {
                if(changed) {
                    boolean restored=false;
                    try {
                        listener.reading(baseline.getClass().getSimpleName(),false,Float.NaN,Float.NaN,false);
                        session.setMode(baseline);
                        long deadline=SystemClock.elapsedRealtime()+1800;
                        do {
                            if(baseline.equals(metadata.getMode())) { restored=true; break; }
                            SystemClock.sleep(100);
                        } while(SystemClock.elapsedRealtime()<deadline);
                    } finally { listener.restored(baseline.getClass().getSimpleName(),restored); }
                } else if(stop.getAsBoolean()) listener.restored("prior mode unchanged",true);
            } finally {
                try { if(session!=null) session.close(); }
                finally {
                    try { if(control!=null) control.close(); }
                    finally { if(metadata!=null) metadata.close(); }
                }
            }
        }
    }
}
