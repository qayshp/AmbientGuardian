package com.qayshp.ambientguardian.node;

import android.graphics.*;
import android.media.Image;
import java.io.ByteArrayOutputStream;
import java.nio.ByteBuffer;

public final class ImageEncoder {
    /** YUV_420_888 planes can have independent row/pixel strides and share chroma memory. */
    public static byte[] nv21(Image image) {
        Rect crop = image.getCropRect();
        int width = crop.width(), height = crop.height();
        if ((width%2 | height%2 | crop.left%2 | crop.top%2) != 0)
            throw new IllegalArgumentException("unsupported crop");
        Image.Plane[] planes = image.getPlanes();
        return nv21(crop.left,crop.top,width,height,
                new Plane(planes[0]),new Plane(planes[1]),new Plane(planes[2]));
    }

    public static final class Plane {
        public final ByteBuffer storage;
        public final int rowStride, pixelStride;
        public Plane(ByteBuffer storage, int rowStride, int pixelStride) {
            this.storage = storage; this.rowStride = rowStride; this.pixelStride = pixelStride;
        }
        private Plane(Image.Plane plane) {
            this(plane.getBuffer(),plane.getRowStride(),plane.getPixelStride());
        }
    }

    public static byte[] nv21(int x, int y, int width, int height, Plane luma, Plane u, Plane v) {
        if (width <= 0 || height <= 0 || x < 0 || y < 0 ||
                ((width | height | x | y) & 1) != 0)
            throw new IllegalArgumentException("Expected nonempty even YUV crop");
        byte[] result = new byte[width*height*3/2];
        copy(luma,x,y,width,height,result,0,1);
        copy(v,x/2,y/2,width/2,height/2,result,width*height,2);
        copy(u,x/2,y/2,width/2,height/2,result,width*height+1,2);
        return result;
    }

    private static void copy(Plane plane, int x, int y, int w, int h,
            byte[] dest, int offset, int step) {
        ByteBuffer buf = plane.storage.duplicate(); int base = buf.position();
        for (int row=0; row<h; row++) {
            int i=base+(y+row)*plane.rowStride+x*plane.pixelStride;
            if (step==1 && plane.pixelStride==1) {
                buf.position(i); buf.get(dest,offset,w); offset += w;
            } else for (int col=0; col<w; col++) {
                dest[offset]=buf.get(i); offset+=step; i+=plane.pixelStride;
            }
        }
    }

    public static byte[] jpeg(byte[] nv21, int width, int height, int degrees) {
        YuvImage yuv = new YuvImage(nv21, ImageFormat.NV21, width, height, null);
        ByteArrayOutputStream raw = new ByteArrayOutputStream();
        if (!yuv.compressToJpeg(new Rect(0,0,width,height), 75,raw)) throw new IllegalStateException("encode");
        byte[] data = raw.toByteArray();
        int orientation;
        switch (degrees) {
            case 0: return data;
            case 90: orientation=6; break;
            case 180: orientation=3; break;
            case 270: orientation=8; break;
            default: throw new IllegalArgumentException("unsupported rotation");
        }
        // EXIF TIFF Orientation; raw front-camera pixels remain unmirrored.
        byte[] header = {(byte)0xff,(byte)0xd8,(byte)0xff,(byte)0xe1,0,34,'E','x','i','f',0,0,
                'M','M',0,42,0,0,0,8,0,1,1,18,0,3,0,0,0,1,0,(byte)orientation,0,0,0,0,0,0};
        byte[] result = new byte[header.length+data.length-2];
        System.arraycopy(header,0,result,0,header.length);
        System.arraycopy(data,2,result,header.length,data.length-2);
        return result;
    }
}
