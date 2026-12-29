package com.qayshp.ambientguardian.node;

import android.app.*;
import android.Manifest;
import android.content.*;
import android.content.pm.PackageManager;
import android.graphics.ImageFormat;
import android.graphics.Rect;
import android.hardware.camera2.*;
import android.hardware.camera2.params.StreamConfigurationMap;
import android.media.*;
import android.os.*;
import android.util.*;
import android.view.WindowManager;
import com.qayshp.ambientguardian.transport.FrameSource;
import com.qayshp.ambientguardian.transport.DirectLink;
import java.util.*;
import java.util.concurrent.atomic.AtomicLong;
import java.util.function.BooleanSupplier;

/** Visible opt-in only. Never opens a camera at boot, on install or from instrumentation. */
public final class CaptureService extends Service {
    private static final String CHANNEL="guardian_camera";
    public static final String EXTRA_PORTAL_WIDE="portal_fixed_wide";
    public static final String EXTRA_SCENE_EVENTS="scene_events";
    public static final String ACTION_STOP="STOP";
    private static volatile CaptureService current;
    private static final String CLOCK_REQUEST="clock_request";
    // Activity callbacks and onStartCommand run on the same main thread.
    // Never persist this request or accept a redelivery in a new process.
    private static String pendingClockStart;
    private static volatile String stoppedState="Stopped";
    private volatile String state="Opening front camera";
    private volatile String framingState="";
    private volatile long lastFrame;
    private volatile PreviewFrame preview;
    private volatile boolean cameraClosed, framingClosed=true;
    private volatile boolean failed;
    private boolean wide;
    private Rect activeArray;
    private final CaptureResultMatch<Rect> matches=new CaptureResultMatch<>();
    private static volatile WideFraming framing;
    private volatile long wideSince=-1, wideSample=-1;
    private long lastWideMatch;

    public interface FramingListener {
        void reading(String prior, boolean fixed, float width, float aspect, boolean confirmed);
        void restored(String prior, boolean verified, String observed);
    }
    public interface WideFraming {
        void hold(Context context, BooleanSupplier stop, FramingListener listener) throws Exception;
    }
    public static void setFramingFactory(WideFraming implementation) { framing=implementation; }
    public static final class PreviewFrame {
        public final long sequence, captureMs;
        public final int rotationDegrees;
        public final byte[] jpeg;
        private PreviewFrame(long seq,long capture,int degrees,byte[] bytes) {
            sequence=seq; captureMs=capture; rotationDegrees=degrees; jpeg=bytes;
        }
    }
    /** Read-only JPEG shared with the authenticated endpoint; callers must never mutate it. */
    public static PreviewFrame previewFrame() {
        CaptureService service=current;
        if(service==null || service.stopping) return null;
        PreviewFrame frame=service.preview;
        return frame!=null && fresh(frame.captureMs) ? frame : null;
    }
    private static boolean fresh(long captured) {
        long age=SystemClock.elapsedRealtime()-captured;
        return age>=0 && age<=2000;
    }
    public static boolean isActive() { return current!=null; }

    public static Intent clockStart(Context context) {
        pendingClockStart=UUID.randomUUID().toString();
        return new Intent(context,CaptureService.class).putExtra(CLOCK_REQUEST,pendingClockStart);
    }

    /** Revoke even a queued Start. Stop an active instance under its publication
     * lock during the tap, without a second trip through the Android queue. */
    public static boolean stopFromClock(Context context) {
        pendingClockStart=null;
        CaptureService service=current;
        if(service==null) {
            ResumeMarker.clear(context,null);
            return false;
        }
        service.beginStop(null);
        return true;
    }

    private static boolean takeClockRequest(Intent intent) {
        String requested=intent.getStringExtra(CLOCK_REQUEST);
        if(requested==null || !requested.equals(pendingClockStart)) return false;
        pendingClockStart=null;
        return true;
    }
    private HandlerThread thread;
    private Handler work;
    private CameraDevice device;
    private CameraCaptureSession session;
    private ImageReader reader;
    private volatile FrameSource source;
    private boolean opening, closed, sawFreshFrame;
    private volatile boolean stopping, destroyed;
    private long begin, inputCount, encodedCount, nextEncode, lastSensorTimestamp;
    private int sensorDegrees;
    private MotionSampler motion;
    private SceneSampler scene;
    private final AtomicLong geometryEpoch = new AtomicLong();
    private long sampledEpoch;
    private String wifiBind, wifiAllow;
    private boolean sensorRealtime;
    private Size size;

    public static String status() {
        CaptureService service=current;
        if(service==null) return stoppedState;
        String text=service.state+service.framingState;
        long frame = service.lastFrame;
        if (service.stopping || frame == 0) return text;
        long age=SystemClock.elapsedRealtime()-frame;
        return text+"\nLatest delivery "+age+" ms ago"+(age>5000 ? " (stale)" : "");
    }
    @Override public void onCreate() {
        super.onCreate(); thread=new HandlerThread("GuardianNode capture"); thread.start();
        work=new Handler(thread.getLooper());
    }
    private Notification notification() {
        return notification(false);
    }
    private Notification notification(boolean cancelled) {
        NotificationManager nm=(NotificationManager)getSystemService(NOTIFICATION_SERVICE);
        Notification.Builder b;
        if (Build.VERSION.SDK_INT>=26) {
            nm.createNotificationChannel(new NotificationChannel(CHANNEL,"GuardianNode camera",NotificationManager.IMPORTANCE_LOW));
            b=new Notification.Builder(this,CHANNEL);
        } else b=new Notification.Builder(this);
        if(cancelled) return b.setSmallIcon(android.R.drawable.ic_menu_camera)
                .setContentTitle("Camera request cancelled").build();
        int flags=PendingIntent.FLAG_UPDATE_CURRENT|PendingIntent.FLAG_IMMUTABLE;
        Intent launcher=getPackageManager().getLaunchIntentForPackage(getPackageName());
        if(launcher!=null) launcher.putExtra("show_camera_controls", true);
        PendingIntent open=launcher==null?null:PendingIntent.getActivity(this,0,launcher,flags);
        PendingIntent stop=PendingIntent.getService(this,1,new Intent(this,CaptureService.class).setAction(ACTION_STOP),flags);
        return b.setSmallIcon(android.R.drawable.ic_menu_camera).setContentTitle("GuardianNode camera is enabled")
                .setContentText("Open for status or stop camera access.").setContentIntent(open)
                .addAction(android.R.drawable.ic_delete,"Stop",stop).setOngoing(true).build();
    }
    @Override public int onStartCommand(Intent intent,int flags,int startId) {
        if (intent != null && ACTION_STOP.equals(intent.getAction())) {
            pendingClockStart=null;
            beginStop(null);
            return START_NOT_STICKY;
        }
        if(intent!=null && intent.hasExtra(CLOCK_REQUEST) && !takeClockRequest(intent)) {
            // Satisfy a foreground request without opening the camera. A delayed
            // duplicate must not replace a newer request or stop a live session.
            if(current!=this) {
                startForeground(31,notification(true));
                stopSelf(startId);
            }
            return START_NOT_STICKY;
        }
        startForeground(31,notification());
        synchronized(CaptureService.class) {
            if(current!=null && current!=this) { stopSelf(); return START_NOT_STICKY; }
            current=this;
        }
        boolean hybrid = intent != null && intent.getBooleanExtra("hybrid", false);
        boolean senseScene = intent != null && intent.getBooleanExtra(EXTRA_SCENE_EVENTS, false);
        boolean requestWide=intent!=null && intent.getBooleanExtra(EXTRA_PORTAL_WIDE,false);
        String bind = intent == null ? null : intent.getStringExtra("wifi_bind");
        String allow = intent == null ? null : intent.getStringExtra("wifi_allow");
        work.post(() -> {
            if (!opening && !stopping) {
                opening=true;
                wide=requestWide;
                motion=hybrid ? new MotionSampler() : null;
                scene=senseScene ? new SceneSampler() : null;
                wifiBind=bind;
                wifiAllow=allow;
                open();
            }
        });
        return START_NOT_STICKY;
    }
    private void fail(String reason) {
        beginStop(reason);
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
                if((wide ? s.getWidth()==1280 && s.getHeight()==720 : s.getWidth()<=640 && s.getHeight()<=480) &&
                    (size==null || (long)s.getWidth()*s.getHeight()>(long)size.getWidth()*size.getHeight())) size=s;
            }
            if(size==null) { fail(wide?"1280 × 720 YUV unavailable":"no supported YUV size at VGA or smaller");return; }
            activeArray=c.get(CameraCharacteristics.SENSOR_INFO_ACTIVE_ARRAY_SIZE);
            if(wide && (framing==null || activeArray==null)) { fail("Portal fixed framing unavailable");return; }
            sensorDegrees=c.get(CameraCharacteristics.SENSOR_ORIENTATION);
            sensorRealtime=Objects.equals(c.get(CameraCharacteristics.SENSOR_INFO_TIMESTAMP_SOURCE),
                    CameraCharacteristics.SENSOR_INFO_TIMESTAMP_SOURCE_REALTIME);
            if(wide && !sensorRealtime) { fail("Portal sensor timestamp cannot verify fixed framing");return; }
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
            state="Opening front camera"; lastFrame=0; begin=SystemClock.elapsedRealtime();
            mgr.openCamera(chosen,new CameraDevice.StateCallback(){
                @Override public void onOpened(CameraDevice camera) {
                    if(stopping){ camera.close();return; }
                    device=camera;
                    try {
                        CaptureRequest.Builder req=camera.createCaptureRequest(CameraDevice.TEMPLATE_PREVIEW);
                        req.addTarget(reader.getSurface());
                        if(wide) req.set(CaptureRequest.SCALER_CROP_REGION,activeArray);
                        if(fps!=null) req.set(CaptureRequest.CONTROL_AE_TARGET_FPS_RANGE,fps);
                        camera.createCaptureSession(Collections.singletonList(reader.getSurface()),new CameraCaptureSession.StateCallback(){
                            @Override public void onConfigured(CameraCaptureSession s){
                                if(stopping){s.close();return;}
                                session=s;
                                try {
                                    s.setRepeatingRequest(req.build(),wide?wideCaptureResults():null,work);
                                    if(wide) startFraming();
                                }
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
    private CameraCaptureSession.CaptureCallback wideCaptureResults() {
        return new CameraCaptureSession.CaptureCallback() {
            @Override public void onCaptureCompleted(CameraCaptureSession session,CaptureRequest request,TotalCaptureResult result) {
                if(stopping) return;
                Long timestamp=result.get(CaptureResult.SENSOR_TIMESTAMP);
                Rect actual=result.get(CaptureResult.SCALER_CROP_REGION);
                long since=wideSince;
                if(since<0 || (timestamp!=null && timestamp/1000000L<=since)) return;
                if(timestamp==null || actual==null) { waitForGeometry("Camera2 crop metadata unavailable"); return; }
                if(!activeArray.equals(actual)) {
                    waitForGeometry("Camera2 crop "+actual.toShortString()+" differs from active array "+activeArray.toShortString());
                    return;
                }
                matches.result(timestamp,new Rect(actual));
            }
        };
    }
    private void waitForGeometry(String detail) {
        preview=null;
        invalidateScene();
        if(wideSince<0) return;
        state="Waiting for full camera geometry ("+detail+")";
        if(SystemClock.elapsedRealtime()-Math.max(wideSince,lastWideMatch)>6000) fail(detail);
    }
    private void startFraming() {
        framingClosed=false;
        framingState="\nPortal framing: waiting for confirmed full width";
        new Thread(() -> {
            try {
                framing.hold(this, () -> stopping, new FramingListener() {
                    public void reading(String prior,boolean fixed,float width,float aspect,boolean confirmed) {
                        synchronized(CaptureService.this) {
                            long now=SystemClock.elapsedRealtime();
                            if(confirmed && wideSince<0) wideSince=now;
                            if(!confirmed) { wideSince=-1; preview=null; invalidateScene(); }
                            wideSample=now;
                        }
                        framingState=String.format(Locale.US,"\nPortal framing: prior=%s, fixed=%s, width=%.3f, aspect=%.3f, confirmed=%s",
                                prior,fixed,width,aspect,confirmed);
                    }
                    public void restored(String prior,boolean verified,String observed) {
                        framingState="\nPortal framing "+(verified?"restored: ":"restoration unverified: ")+prior
                                +(verified?"":"; readback="+observed);
                    }
                });
            } catch(Exception | LinkageError e) {
                work.post(() -> fail("Portal framing: "+e.getClass().getSimpleName()));
            } finally {
                wideSince=-1;
                framingClosed=true;
                work.post(() -> { if(stopping) closeCamera(); });
            }
        },"GuardianNode Portal framing").start();
    }
    private void invalidateScene() {
        geometryEpoch.incrementAndGet();
        source.invalidate();
    }
    private void arrived(ImageReader r) {
        try(Image image=r.acquireLatestImage()){
            // Keep the camera producer draining during OEM restoration. No pixels are
            // inspected, encoded or published after Stop.
            if(image==null || stopping) return;
            inputCount++;
            long now=SystemClock.elapsedRealtime();
            final long imageTimestamp=image.getTimestamp();
            if (imageTimestamp <= lastSensorTimestamp) { matches.clear(); preview=null; invalidateScene(); return; }
            lastSensorTimestamp=imageTimestamp;
            long captured=sensorRealtime ? image.getTimestamp()/1000000L : now;
            if(wide && (wideSince<0 || captured<=wideSince || now-wideSample>2000)) {
                preview=null; invalidateScene(); return;
            }
            if(wide && (image.getWidth()!=1280 || image.getHeight()!=720 ||
                    !image.getCropRect().equals(new Rect(0,0,1280,720)))) {
                waitForGeometry("Image buffer or crop differs from full 1280 × 720"); return;
            }
            if(wide && now-Math.max(wideSince,lastWideMatch)>6000) {
                fail("No fresh Image matched a full Camera2 crop within six seconds"); return;
            }
            if(captured<=0 || captured>now+50){fail("invalid timestamp");return;}
            final long epoch = geometryEpoch.get();
            int rot=((WindowManager)getSystemService(WINDOW_SERVICE)).getDefaultDisplay().getRotation()*90;
            int degrees=(sensorDegrees+rot)%360;
            String event = null;
            if (scene != null) {
                if (epoch != sampledEpoch || now-captured > 2000) scene.reset();
                sampledEpoch = epoch;
                Rect crop = image.getCropRect();
                Image.Plane y = image.getPlanes()[0];
                if (now-captured <= 2000)
                    event = scene.sample(captured,y.getBuffer(),crop.left,crop.top,crop.width(),crop.height(),
                            y.getRowStride(),y.getPixelStride(),degrees);
            }
            Boolean moving = null;
            if (motion != null) {
                android.graphics.Rect crop = image.getCropRect();
                Image.Plane plane = image.getPlanes()[0];
                if (!motion.shouldEncode(now, plane.getBuffer(), crop.left, crop.top, crop.width(),
                        crop.height(), plane.getRowStride(), plane.getPixelStride()) && event == null) return;
                moving = motion.moving(now);
            } else {
                if (now < nextEncode && event == null) return;
                nextEncode = now + (wide?250:1000);
            }
            double convert=SystemClock.elapsedRealtimeNanos()/1e6;
            byte[] nv21=ImageEncoder.nv21(image);
            double encode=SystemClock.elapsedRealtimeNanos()/1e6;
            byte[] jpeg=ImageEncoder.jpeg(nv21,image.getCropRect().width(),image.getCropRect().height(),degrees);
            double done=SystemClock.elapsedRealtimeNanos()/1e6;
            final Boolean motionHint=moving;
            final String sceneEvent=event;
            java.util.function.Consumer<Rect> publish=cameraCrop -> {
                if(!publishFrame(epoch,captured,now,degrees,jpeg,motionHint,sceneEvent)) return;
                double sec=Math.max(.001,(now-begin)/1000.0);
                String description=String.format(Locale.US,"Active, front camera %s; rotation %d°\n"+
                        "YUV callbacks %.1f/s; JPEG %.2f/s; %d bytes\n"+
                        "Delivery lag %d ms (%s); conversion %.1f ms; JPEG %.1f ms",size,degrees,
                        inputCount/sec,encodedCount/sec,jpeg.length,now-captured,
                        sensorRealtime?"sensor-realtime":"delivery clock",encode-convert,done-encode);
                if(cameraCrop!=null) description+="\nCamera2 crop="+cameraCrop.toShortString()+" active="+activeArray.toShortString()
                        +" sensor_ns="+imageTimestamp+" · Image crop=[0,0][1280,720]";
                synchronized(this) { if(!stopping) state=description; }
            };
            if(wide) matches.image(imageTimestamp,publish);
            else publish.accept(null);
        } catch (RuntimeException e) { fail("frame conversion"); }
    }
    // The wide-camera metadata callback can deliver this after arrived() has
    // returned. Serialize both paths with Stop and handle publication failure here.
    private synchronized boolean publishFrame(long epoch, long captured, long delivered, int degrees,
                                              byte[] jpeg, Boolean moving, String event) {
        long now=SystemClock.elapsedRealtime();
        if(stopping || epoch!=geometryEpoch.get() || (wide && (wideSince<0 || captured<=wideSince ||
                now-wideSample>2000 || now-captured>2000))) return false;
        try {
            long sequence=encodedCount+1;
            boolean accepted = scene != null
                    ? source.updateScene(sequence,captured,jpeg,moving,event)
                    : source.update(sequence,captured,jpeg,moving);
            if(!accepted) {
                fail("local feed closed");
                return false;
            }
            encodedCount=sequence;
            lastFrame=delivered;
            if(wide) lastWideMatch=now;
            preview=new PreviewFrame(sequence,captured,degrees,jpeg);
            // A delayed first image can still carry scene history. Wait for a
            // current frame before arming a single future foreground recovery.
            if(!sawFreshFrame && fresh(captured)) {
                SharedPreferences recovery=getSharedPreferences("clockRecovery", 0);
                boolean enabled=recovery.getBoolean("enabled",false) && recovery.getBoolean("camera",false);
                long stamp=enabled ? installation(this) : -1;
                if(fresh(captured)) {
                    sawFreshFrame=true;
                    if(stamp>=0) ResumeMarker.arm(this,recovery.edit(),stamp);
                }
            }
            return true;
        } catch(RuntimeException e) {
            fail("frame publication");
            return false;
        }
    }
    public static long installation(Context context) {
        try {
            return context.getPackageManager().getPackageInfo(context.getPackageName(), 0).lastUpdateTime;
        } catch (android.content.pm.PackageManager.NameNotFoundException missing) {
            return -1;
        }
    }

    public static void configureResume(Context context, boolean on) {
        CaptureService service = current;
        synchronized (service == null ? CaptureService.class : service) {
            SharedPreferences prefs = context.getSharedPreferences("clockRecovery", 0);
            SharedPreferences.Editor e = prefs.edit().putBoolean("camera", on);
            if (on && service != null && service == current && prefs.getBoolean("enabled", false)) {
                long stamp = installation(context);
                if (stamp >= 0 && previewFrame() != null) {
                    ResumeMarker.arm(context, e, stamp);
                    return;
                }
            }
            ResumeMarker.clear(context, e);
        }
    }

    private synchronized void beginStop(String reason) {
        if(stopping) return;
        stopping=true;
        ResumeMarker.clear(this, null);
        preview=null;
        lastFrame=0;
        failed=reason!=null;
        state=failed?"Camera unavailable ("+reason+"). Tap Start to retry.":"Stopping camera";
        FrameSource publisher=source;
        if(publisher!=null) publisher.close();
        work.post(() -> {
            matches.clear();
            // Capture setup may have completed while the main thread processed Stop.
            if(source!=null) source.close();
            if(framingClosed) closeCamera();
            else work.postDelayed(this::closeCamera,6000);
        });
    }
    @Override public void onDestroy(){
        destroyed=true;
        beginStop(null);
        stopForeground(true);
        super.onDestroy();
    }
    private void closeCamera() {
        if(!closed) {
            closed=true;
            if(session!=null) session.close();
            if(device!=null) device.close();
            if(reader!=null) reader.close();
            cameraClosed=true;
            if(!framingClosed) framingState="\nPortal framing restoration unverified: SDK release timed out";
            if(!destroyed) stopSelf();
        }
        synchronized(CaptureService.class) {
            if(current==this && cameraClosed && framingClosed) {
                stoppedState=(failed?state:"Stopped")+framingState;
                current=null;
            }
        }
        // A late SDK response can finish releasing controls without keeping camera/network open.
        if(framingClosed) thread.quitSafely();
    }
    @Override public IBinder onBind(Intent intent){return null;}
}
