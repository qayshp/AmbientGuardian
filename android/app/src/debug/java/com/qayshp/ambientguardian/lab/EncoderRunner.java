package com.qayshp.ambientguardian.lab;

import android.app.Activity;
import android.app.Instrumentation;
import android.graphics.ImageFormat;
import android.media.*;
import android.os.Bundle;
import android.os.SystemClock;
import com.qayshp.ambientguardian.node.ImageEncoder;
import com.qayshp.ambientguardian.node.ImageEncoder.Plane;
import org.json.*;
import org.opencv.core.*;
import org.opencv.imgcodecs.Imgcodecs;
import org.opencv.dnn.Dnn;
import java.nio.ByteBuffer;
import java.util.Arrays;

/** Synthetic input only. The lab APK has no CAMERA permission. No image leaves RAM. */
public final class EncoderRunner extends Instrumentation {
    private static final int WIDTH=640, HEIGHT=480, MEASURED=40;
    private static int value(int component,int x,int y) {
        int w = component==0 ? WIDTH : WIDTH/2;
        int h = component==0 ? HEIGHT : HEIGHT/2;
        int q = (x>=w/2?1:0)+(y>=h/2?2:0);
        if (component==0) return 35+q*55+((x*53^y*71^(x*y>>2))&31);
        return component==1 ? 85+q*13 : 165-q*9;
    }

    private static Plane padded(int component,int pixel,int padding,int xCrop,int yCrop) {
        int w = (component==0?WIDTH:WIDTH/2)+2*xCrop;
        int h = (component==0?HEIGHT:HEIGHT/2)+2*yCrop;
        int row = w*pixel+padding;
        ByteBuffer buffer=ByteBuffer.allocateDirect(7+h*row);
        buffer.position(7);
        for(int y=0;y<h;y++) for(int x=0;x<w;x++)
            buffer.put(7+y*row+x*pixel,(byte)value(component,x-xCrop,y-yCrop));
        return new Plane(buffer,row,pixel);
    }

    private static void verifyNV21(byte[] packed) {
        int offset=0;
        for(int y=0;y<HEIGHT;y++) for(int x=0;x<WIDTH;x++)
            if((packed[offset++]&255)!=value(0,x,y))
                throw new AssertionError("padded NV21 Y mismatch at "+x+","+y+" expected="+value(0,x,y)+" actual="+(packed[offset-1]&255));
        for(int y=0;y<HEIGHT/2;y++) for(int x=0;x<WIDTH/2;x++)
            if((packed[offset++]&255)!=value(2,x,y) || (packed[offset++]&255)!=value(1,x,y))
                throw new AssertionError("padded NV21 chroma order or stride mismatch at "+x+","+y);
    }

    /** Compare the packed bytes with an independent scalar read of the real Y/U/V planes. */
    private static void verifyRealImage(String stage, Image image, byte[] packed) {
        android.graphics.Rect crop=image.getCropRect();
        if (crop.left!=0 || crop.top!=0 || crop.width()!=WIDTH || crop.height()!=HEIGHT
                || packed.length!=WIDTH*HEIGHT*3/2 || image.getPlanes().length!=3)
            throw new AssertionError(stage+" unexpected chart layout: "+crop.toShortString());
        StringBuilder changes=new StringBuilder();
        boolean chartChanged=false;
        for (int c=0;c<3;c++) {
            Image.Plane plane=image.getPlanes()[c];
            ByteBuffer raw=plane.getBuffer().duplicate();
            int w=c==0 ? WIDTH : WIDTH/2, h=c==0 ? HEIGHT : HEIGHT/2;
            int changed=0, maxDelta=0;
            String first="";
            for (int y=0;y<h;y++) for (int x=0;x<w;x++) {
                int actual=raw.get(raw.position()+y*plane.getRowStride()+x*plane.getPixelStride())&255;
                int slot=c==0 ? y*w+x : WIDTH*HEIGHT+2*(y*w+x)+(c==1 ? 1 : 0);
                int encoded=packed[slot]&255;
                if (actual!=encoded)
                    throw new AssertionError(stage+" NV21 packing "+"YUV".charAt(c)+"("+x+","+y
                        +") raw="+actual+" packed="+encoded+" row="+plane.getRowStride()+" pixel="+plane.getPixelStride());
                int expected=value(c,x,y);
                if (actual!=expected) {
                    chartChanged=true;
                    if (changed==0) first=" first=("+x+","+y+") expected="+expected+" raw="+actual;
                    changed++;
                    maxDelta=Math.max(maxDelta,Math.abs(expected-actual));
                }
            }
            changes.append(" ").append("YUV".charAt(c)).append(":n=").append(changed)
                .append(",maxDelta=").append(maxDelta).append(",row=").append(plane.getRowStride())
                .append(",pixel=").append(plane.getPixelStride()).append(first);
        }
        if (chartChanged) throw new AssertionError(stage+" raw chart mismatch; NV21 packing exact;"+changes);
    }

    private static void verifyOrientation(byte[] packed,int degrees,int[] expected) {
        MatOfByte jpeg=new MatOfByte(ImageEncoder.jpeg(packed,WIDTH,HEIGHT,degrees));
        Mat decoded=null;
        try {
            decoded=Imgcodecs.imdecode(jpeg,Imgcodecs.IMREAD_GRAYSCALE);
            int w=degrees%180==0?WIDTH:HEIGHT, h=degrees%180==0?HEIGHT:WIDTH;
            if (decoded.cols()!=w || decoded.rows()!=h) throw new AssertionError("rotated dimensions "+degrees);
            double[] intensities=new double[4];
            for (int quadrant=0;quadrant<4;quadrant++) {
                int x=((quadrant%2)*2+1)*w/4, y=((quadrant/2)*2+1)*h/4;
                Mat patch=decoded.submat(y-5,y+6,x-5,x+6);
                try { intensities[quadrant]=Core.mean(patch).val[0]; } finally { patch.release(); }
            }
            for(int i=0;i<4;i++) for(int j=0;j<4;j++)
                if(expected[i]<expected[j] && intensities[i]+15>=intensities[j])
                    throw new AssertionError("orientation, mirror or quadrant mismatch "+degrees);
        } finally { if(decoded!=null) decoded.release(); jpeg.release(); }
    }

    private interface Input { byte[] pack(); }

    private static JSONObject timed(Input input) throws Exception {
        double[] convert=new double[MEASURED], jpeg=new double[MEASURED];
        int size=0;
        for(int run=-4;run<MEASURED;run++){
            long t0=SystemClock.elapsedRealtimeNanos();
            byte[] packed=input.pack();
            long t1=SystemClock.elapsedRealtimeNanos();
            byte[] frame=ImageEncoder.jpeg(packed,WIDTH,HEIGHT,90);
            long t2=SystemClock.elapsedRealtimeNanos();
            size=frame.length;
            if(run>=0){convert[run]=(t1-t0)/1e6; jpeg[run]=(t2-t1)/1e6;}
        }
        Arrays.sort(convert); Arrays.sort(jpeg);
        return new JSONObject().put("samples_after_4_warmups",MEASURED)
            .put("nv21_ms_p50",convert[19]).put("nv21_ms_p95",convert[37])
            .put("jpeg_exif_ms_p50",jpeg[19]).put("jpeg_exif_ms_p95",jpeg[37])
            .put("jpeg_bytes",size);
    }

    private static JSONObject androidImage() throws Exception {
        try(ImageReader reader=ImageReader.newInstance(WIDTH,HEIGHT,ImageFormat.YUV_420_888,2);
            ImageWriter writer=ImageWriter.newInstance(reader.getSurface(),2)) {
            Image writable=writer.dequeueInputImage();
            try {
                if (writable.getFormat()!=ImageFormat.YUV_420_888 || writable.getPlanes().length!=3)
                    throw new UnsupportedOperationException("allocator did not expose writable YUV planes");
                for(int component=0;component<3;component++) {
                    Image.Plane plane=writable.getPlanes()[component]; ByteBuffer data=plane.getBuffer();
                    int start=data.position(), w=component==0?WIDTH:WIDTH/2, h=component==0?HEIGHT:HEIGHT/2;
                    for(int y=0;y<h;y++) for(int x=0;x<w;x++)
                        data.put(start+y*plane.getRowStride()+x*plane.getPixelStride(),(byte)value(component,x,y));
                }
                verifyRealImage("before queue",writable,ImageEncoder.nv21(writable));
                writer.queueInputImage(writable); writable=null;
            } finally { if(writable!=null) writable.close(); }
            Image acquired=null;
            long deadline=SystemClock.elapsedRealtime()+3000;
            while(acquired==null && SystemClock.elapsedRealtime()<deadline) {
                acquired=reader.acquireNextImage();
                if(acquired==null) SystemClock.sleep(5);
            }
            if(acquired==null) throw new IllegalStateException("synthetic queue timed out");
            try(Image frame=acquired) {
                byte[] reference=ImageEncoder.nv21(frame);
                verifyRealImage("acquired from queue",frame,reference);
                verifyOrientation(reference,0,new int[]{0,1,2,3});
                verifyOrientation(reference,90,new int[]{2,0,3,1});
                verifyOrientation(reference,180,new int[]{3,2,1,0});
                verifyOrientation(reference,270,new int[]{1,3,0,2});
                JSONArray strides=new JSONArray();
                for(Image.Plane p:frame.getPlanes())
                    strides.put(new JSONArray().put(p.getRowStride()).put(p.getPixelStride()));
                return timed(() -> ImageEncoder.nv21(frame)).put("actual_plane_row_pixel_strides",strides)
                            .put("orientation_and_unmirrored_quadrants","pass");
            }
        }
    }

    private String nodePermission() {
        android.content.pm.PackageManager pm = getTargetContext().getPackageManager();
        String pkg = "com.qayshp.ambientguardian.node";
        try { pm.getPackageInfo(pkg,0); } catch (android.content.pm.PackageManager.NameNotFoundException e) {
            return "node_absent";
        }
        return pm.checkPermission(android.Manifest.permission.CAMERA,pkg) ==
                android.content.pm.PackageManager.PERMISSION_GRANTED ? "granted" : "denied";
    }

    @Override public void onCreate(Bundle args){super.onCreate(args);start();}
    @Override public void onStart(){
        super.onStart(); Bundle result=new Bundle();
        try {
            System.loadLibrary("opencv_java4"); Core.setNumThreads(1);
            Plane y=padded(0,1,17,4,2), u=padded(1,3,11,2,1), v=padded(2,2,7,2,1);
            Input synthetic=()->ImageEncoder.nv21(4,2,WIDTH,HEIGHT,y,u,v);
            byte[] reference=synthetic.pack(); verifyNV21(reference);
            verifyOrientation(reference,0,new int[]{0,1,2,3});
            verifyOrientation(reference,90,new int[]{2,0,3,1});
            verifyOrientation(reference,180,new int[]{3,2,1,0});
            verifyOrientation(reference,270,new int[]{1,3,0,2});
            JSONObject out=new JSONObject().put("width",WIDTH).put("height",HEIGHT)
                .put("node_camera_permission",nodePermission())
                .put("opencv_version",Core.VERSION).put("opencv_cpu_threads",Core.getNumThreads())
                .put("opencv_dnn_available_target_ids",new JSONArray(Dnn.getAvailableTargets(Dnn.DNN_BACKEND_OPENCV)))
                .put("synthetic_padded_planes",timed(synthetic))
                .put("padded_crop_and_nv21_chroma_order","pass").put("orientation_and_unmirrored_quadrants","pass");
            // A device's graphics allocator can decline software-producer YUV surfaces.
            try { out.put("android_memory_image",androidImage()); }
            catch (IllegalStateException | IllegalArgumentException | UnsupportedOperationException e) {
                out.put("android_memory_image_unavailable",e.getClass().getSimpleName());
            }
            result.putString("summary",out.toString());finish(Activity.RESULT_OK,result);
        } catch(Exception | AssertionError | LinkageError e) {
            result.putString("error",e.getClass().getSimpleName()+": "+e.getMessage());
            finish(Activity.RESULT_CANCELED,result);
        }
    }
}
