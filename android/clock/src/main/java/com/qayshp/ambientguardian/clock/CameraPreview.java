package com.qayshp.ambientguardian.clock;

import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Matrix;
import android.graphics.RectF;
import android.graphics.drawable.Drawable;
import android.media.ExifInterface;
import android.os.Handler;
import android.os.SystemClock;
import android.view.View;
import android.view.accessibility.AccessibilityNodeInfo;
import android.widget.ImageView;
import android.widget.TextView;
import com.qayshp.ambientguardian.node.CaptureService;
import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** The camera service owns capture. This view only reads its latest completed JPEG. */
final class CameraPreview {
    private static final long MAX_AGE_MS = 2000;
    private final ImageView view;
    private final TextView status;
    private final Handler ui;
    private final ExecutorService decoder = Executors.newSingleThreadExecutor();
    private final Runnable expire = () -> {
        clear();
        showStatus(R.string.waiting_for_frame);
    };
    private byte[] attempted;
    private CaptureService.PreviewFrame displayed;
    private Decoded decoded;
    private int generation;
    private boolean decoding;

    CameraPreview(ImageView view, TextView status, Handler ui) {
        this.view = view;
        this.status = status;
        this.ui = ui;
        view.setAccessibilityDelegate(new View.AccessibilityDelegate() {
            @Override public void onInitializeAccessibilityNodeInfo(View host, AccessibilityNodeInfo info) {
                super.onInitializeAccessibilityNodeInfo(host, info);
                info.setContentDescription(describeRenderedFrame());
            }
        });
    }

    void update() {
        CaptureService.PreviewFrame frame = CaptureService.previewFrame();
        long now = SystemClock.elapsedRealtime();
        if (frame == null || now - frame.captureMs >= MAX_AGE_MS) {
            clear();
            showStatus(R.string.waiting_for_frame);
            return;
        }
        if (displayed != null) {
            if (now - displayed.captureMs >= MAX_AGE_MS) expire.run();
        }
        if (decoding || attempted == frame.jpeg) return;
        attempted = frame.jpeg;
        decoding = true;
        int generationAtStart = generation;
        decoder.execute(() -> {
            Decoded result;
            try { result = decode(frame.jpeg); }
            catch (IOException | RuntimeException e) { result = null; }
            Decoded completed = result;
            ui.post(() -> {
                decoding = false;
                CaptureService.PreviewFrame latest = CaptureService.previewFrame();
                long remaining = MAX_AGE_MS - (SystemClock.elapsedRealtime() - frame.captureMs);
                if (generation != generationAtStart || latest == null || latest.jpeg != frame.jpeg
                        || remaining <= 0) return;
                if (completed == null) {
                    clear();
                    showStatus(R.string.unreadable_frame);
                    return;
                }
                ui.removeCallbacks(expire);
                view.setImageBitmap(completed.bitmap);
                displayed = frame;
                decoded = completed;
                ui.postDelayed(expire, remaining);
                showStatus(R.string.fresh_frame);
            });
        });
    }

    private CharSequence describeRenderedFrame() {
        String label = view.getResources().getString(R.string.preview_description);
        Drawable drawable = view.getDrawable();
        if (displayed == null || drawable == null || SystemClock.elapsedRealtime() - displayed.captureMs >= MAX_AGE_MS)
            return label;
        // Bounds are relative to this ImageView. FIT_CENTER has no crop and no reflection.
        RectF bounds = new RectF(drawable.getBounds());
        view.getImageMatrix().mapRect(bounds);
        bounds.offset(view.getPaddingLeft(), view.getPaddingTop());
        return String.format(Locale.ROOT,
                "%s: sequence=%d captureMs=%d encoded=%dx%d oriented=%dx%d rotation=%d viewport=%dx%d fit=%.2f,%.2f,%.2f,%.2f",
                label, displayed.sequence, displayed.captureMs,
                decoded.width, decoded.height, decoded.bitmap.getWidth(), decoded.bitmap.getHeight(), decoded.degrees,
                view.getWidth(), view.getHeight(), bounds.left, bounds.top, bounds.right, bounds.bottom);
    }

    // This producer emits upright or quarter-turned, unmirrored JPEGs. Read the file tag
    // that a remote consumer also sees; BitmapFactory itself does not apply EXIF.
    static final class Decoded {
        final Bitmap bitmap;
        final int width, height, degrees;

        Decoded(Bitmap bitmap, int width, int height, int degrees) {
            this.bitmap = bitmap;
            this.width = width;
            this.height = height;
            this.degrees = degrees;
        }
    }

    static Decoded decode(byte[] jpeg) throws IOException {
        ExifInterface exif = new ExifInterface(new ByteArrayInputStream(jpeg));
        int degrees;
        switch (exif.getAttributeInt(ExifInterface.TAG_ORIENTATION, ExifInterface.ORIENTATION_NORMAL)) {
            case ExifInterface.ORIENTATION_NORMAL: degrees = 0; break;
            case ExifInterface.ORIENTATION_ROTATE_90: degrees = 90; break;
            case ExifInterface.ORIENTATION_ROTATE_180: degrees = 180; break;
            case ExifInterface.ORIENTATION_ROTATE_270: degrees = 270; break;
            default: throw new IOException("Unexpected camera orientation");
        }
        Bitmap image = BitmapFactory.decodeByteArray(jpeg, 0, jpeg.length);
        if (image == null) throw new IOException("Invalid camera JPEG");
        int width = image.getWidth(), height = image.getHeight();
        if (degrees != 0) {
            Matrix matrix = new Matrix();
            matrix.setRotate(degrees);
            image = Bitmap.createBitmap(image, 0, 0, width, height, matrix, true);
        }
        return new Decoded(image, width, height, degrees);
    }

    void hide() {
        if (decoding && attempted != null) generation++;
        attempted = null;
        clear();
        ClockActivity.setTextIfChanged(status, "");
    }

    private void showStatus(int message) {
        ClockActivity.setTextIfChanged(status, view.getResources().getText(message));
    }

    private void clear() {
        ui.removeCallbacks(expire);
        if (view.getDrawable() != null) view.setImageDrawable(null);
        displayed = null;
        decoded = null;
    }

    void close() {
        hide();
        decoder.shutdownNow();
    }
}
