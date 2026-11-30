package com.qayshp.ambientguardian.node;

import android.app.*;
import android.Manifest;
import android.content.*;
import android.content.pm.PackageManager;
import android.graphics.ImageFormat;
import android.hardware.camera2.*;
import android.hardware.camera2.params.StreamConfigurationMap;
import android.media.*;
import android.os.*;
import android.util.*;
import android.view.WindowManager;
import com.qayshp.ambientguardian.transport.FrameSource;
import com.qayshp.ambientguardian.transport.DirectLink;
import java.util.*;

/** Visible opt-in only. Never opens a camera at boot, on install or from instrumentation. */
public final class CaptureService extends Service {
    private static final String CHANNEL="guardian_camera";
    private static volatile String state="Stopped";
    private static volatile long lastFrame;
    private static volatile boolean active;
    private HandlerThread thread;
    private Handler work;
    private CameraDevice device;
    private CameraCaptureSession session;
    private ImageReader reader;
    private FrameSource source;
    private boolean opening, closed;
    private volatile boolean stopping;
    private long begin, inputCount, encodedCount, nextEncode, lastSensorTimestamp;
    private int sensorDegrees;
    private MotionSampler motion;
    private String wifiBind, wifiAllow;
    private boolean sensorRealtime;
    private Size size;

    static String status() {
        long frame = lastFrame;
        if (!active || frame == 0) return state;
        long age=SystemClock.elapsedRealtime()-frame;
        return state+"\nLatest delivery "+age+" ms ago"+(age>5000 ? " (stale)" : "");
    }
    @Override public void onCreate() {
        super.onCreate(); thread=new HandlerThread("GuardianNode capture"); thread.start();
        work=new Handler(thread.getLooper());
    }
    private Notification notification() {
        NotificationManager nm=(NotificationManager)getSystemService(NOTIFICATION_SERVICE);
        Notification.Builder b;
        if (Build.VERSION.SDK_INT>=26) {
            nm.createNotificationChannel(new NotificationChannel(CHANNEL,"GuardianNode camera",NotificationManager.IMPORTANCE_LOW));
            b=new Notification.Builder(this,CHANNEL);
        } else b=new Notification.Builder(this);
        int flags=PendingIntent.FLAG_UPDATE_CURRENT|PendingIntent.FLAG_IMMUTABLE;
        PendingIntent open=PendingIntent.getActivity(this,0,new Intent(this,SettingsActivity.class),flags);
        PendingIntent stop=PendingIntent.getService(this,1,new Intent(this,CaptureService.class).setAction("STOP"),flags);
        return b.setSmallIcon(android.R.drawable.ic_menu_camera).setContentTitle("GuardianNode camera is enabled")
                .setContentText("Open for status or stop camera access.").setContentIntent(open)
                .addAction(android.R.drawable.ic_delete,"Stop",stop).setOngoing(true).build();
    }
    @Override public int onStartCommand(Intent intent,int flags,int startId) {
        if (intent != null && "STOP".equals(intent.getAction())) { stopSelf(); return START_NOT_STICKY; }
        startForeground(31,notification());
        boolean hybrid = intent != null && intent.getBooleanExtra("hybrid", false);
        String bind = intent == null ? null : intent.getStringExtra("wifi_bind");
        String allow = intent == null ? null : intent.getStringExtra("wifi_allow");
        work.post(() -> {
            if (!opening && !stopping) {
                opening=true;
                motion=hybrid ? new MotionSampler() : null;
                wifiBind=bind;
                wifiAllow=allow;
                open();
            }
        });
        return START_NOT_STICKY;
    }
    private void fail(String reason) {
        if (stopping) return;
        stopping=true; active=false; state="Camera unavailable ("+reason+"). Open GuardianNode and tap Start to retry.";
        if(source!=null) source.invalidate();
        stopSelf();
    }
    private void open() {
        try {
            if (checkSelfPermission(Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED) {
                fail("camera permission required");
                return;
            }
            CameraManager mgr=(CameraManager)getSystemService(CAMERA_SERVICE);
            String chosen=null;
            CameraCharacteristics c=null;
            for (String id:mgr.getCameraIdList()) {
                CameraCharacteristics info=mgr.getCameraCharacteristics(id);
                if (Objects.equals(info.get(CameraCharacteristics.LENS_FACING),CameraCharacteristics.LENS_FACING_FRONT)) {
                    chosen=id;c=info;break;
                }
            }
            if (chosen==null) { fail("no front camera");return; }
            StreamConfigurationMap config=c.get(CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP);
            Size[] sizes=config.getOutputSizes(ImageFormat.YUV_420_888);
            if (sizes!=null) for(Size s:sizes) {
                if(s.getWidth()<=640 && s.getHeight()<=480 &&
                    (size==null || (long)s.getWidth()*s.getHeight()>(long)size.getWidth()*size.getHeight())) size=s;
            }
            if(size==null) { fail("no supported YUV size at VGA or smaller");return; }
            sensorDegrees=c.get(CameraCharacteristics.SENSOR_ORIENTATION);
            sensorRealtime=Objects.equals(c.get(CameraCharacteristics.SENSOR_INFO_TIMESTAMP_SOURCE),
                    CameraCharacteristics.SENSOR_INFO_TIMESTAMP_SOURCE_REALTIME);
            Range<Integer>[] ranges=c.get(CameraCharacteristics.CONTROL_AE_AVAILABLE_TARGET_FPS_RANGES);
            Range<Integer> requested=null;
            if(ranges!=null) for(Range<Integer> r:ranges) {
                if (requested==null || r.getUpper()<requested.getUpper() ||
                    (r.getUpper().equals(requested.getUpper()) && r.getLower()<requested.getLower())) requested=r;
            }
            final Range<Integer> fps=requested;
            String basis=sensorRealtime?"sensor-realtime":"image-delivery";
            String key=FrameSource.token(this);
            if (wifiBind == null) source=new FrameSource(18774,key,basis);
            else {
                java.net.InetAddress peer=DirectLink.localV4(wifiAllow);
                source=new FrameSource(DirectLink.listener(this,wifiBind,18778),key,basis,peer);
            }
            reader=ImageReader.newInstance(size.getWidth(),size.getHeight(),ImageFormat.YUV_420_888,3);
            reader.setOnImageAvailableListener(this::arrived,work);
            state="Opening front camera"; lastFrame=0; active=true; begin=SystemClock.elapsedRealtime();
            mgr.openCamera(chosen,new CameraDevice.StateCallback(){
                @Override public void onOpened(CameraDevice camera) {
                    if(stopping){ camera.close();return; }
                    device=camera;
                    try {
                        CaptureRequest.Builder req=camera.createCaptureRequest(CameraDevice.TEMPLATE_PREVIEW);
                        req.addTarget(reader.getSurface());
                        if(fps!=null) req.set(CaptureRequest.CONTROL_AE_TARGET_FPS_RANGE,fps);
                        camera.createCaptureSession(Collections.singletonList(reader.getSurface()),new CameraCaptureSession.StateCallback(){
                            @Override public void onConfigured(CameraCaptureSession s){
                                if(stopping){s.close();return;}
                                session=s;
                                try { s.setRepeatingRequest(req.build(),null,work); }
                                catch(CameraAccessException|RuntimeException e){ fail("capture request"); }
                            }
                            @Override public void onConfigureFailed(CameraCaptureSession s){fail("configuration");}
                        },work);
                    } catch(CameraAccessException|RuntimeException e){ fail("session"); }
                }
                @Override public void onDisconnected(CameraDevice camera){camera.close();fail("disconnected");}
                @Override public void onError(CameraDevice camera,int error){camera.close();fail("camera error "+error);}
            },work);
        } catch (Exception e) { fail(e.getClass().getSimpleName()); }
    }
    private void arrived(ImageReader r) {
        if(stopping) return;
        try(Image image=r.acquireLatestImage()){
            if(image==null) return;
            inputCount++;
            long now=SystemClock.elapsedRealtime();
            if (image.getTimestamp() <= lastSensorTimestamp) { source.invalidate(); return; }
            lastSensorTimestamp=image.getTimestamp();
            Boolean moving = null;
            if (motion != null) {
                android.graphics.Rect crop = image.getCropRect();
                Image.Plane plane = image.getPlanes()[0];
                if (!motion.shouldEncode(now, plane.getBuffer(), crop.left, crop.top, crop.width(),
                        crop.height(), plane.getRowStride(), plane.getPixelStride())) return;
                moving = motion.moving(now);
            } else {
                if (now < nextEncode) return;
                nextEncode = now + 1000;
            }
            long captured=sensorRealtime ? image.getTimestamp()/1000000L : now;
            if(captured<=0 || captured>now+50){fail("invalid timestamp");return;}
            int rot=((WindowManager)getSystemService(WINDOW_SERVICE)).getDefaultDisplay().getRotation()*90;
            int degrees=(sensorDegrees+rot)%360;
            double convert=SystemClock.elapsedRealtimeNanos()/1e6;
            byte[] nv21=ImageEncoder.nv21(image);
            double encode=SystemClock.elapsedRealtimeNanos()/1e6;
            byte[] jpeg=ImageEncoder.jpeg(nv21,image.getCropRect().width(),image.getCropRect().height(),degrees);
            double done=SystemClock.elapsedRealtimeNanos()/1e6;
            source.update(++encodedCount,captured,jpeg,moving); lastFrame=now;
            double sec=Math.max(.001,(now-begin)/1000.0);
            state=String.format(Locale.US,"Active, front camera %s; rotation %d°\n"+
                    "YUV callbacks %.1f/s; JPEG %.2f/s; %d bytes\n"+
                    "Delivery lag %d ms (%s); conversion %.1f ms; JPEG %.1f ms",size,degrees,
                    inputCount/sec,encodedCount/sec,jpeg.length,now-captured,
                    sensorRealtime?"sensor-realtime":"delivery clock",encode-convert,done-encode);
        } catch (RuntimeException e) { fail("frame conversion"); }
    }
    @Override public void onDestroy(){
        stopping=true; active=false; lastFrame=0;
        if(!state.startsWith("Camera unavailable")) state="Stopped";
        work.post(() -> {
            if(closed) return; closed=true;
            if(session!=null) session.close();
            if(device!=null) device.close();
            if(reader!=null) reader.close();
            if(source!=null) source.close();
            thread.quitSafely();
        });
        stopForeground(true);
        super.onDestroy();
    }
    @Override public IBinder onBind(Intent intent){return null;}
}
