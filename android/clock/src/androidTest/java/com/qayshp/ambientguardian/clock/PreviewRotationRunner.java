package com.qayshp.ambientguardian.clock;

import android.app.Activity;
import android.app.Instrumentation;
import android.graphics.Bitmap;
import android.graphics.Color;
import android.graphics.drawable.BitmapDrawable;
import android.os.Bundle;
import android.widget.ImageView;
import com.qayshp.ambientguardian.node.ImageEncoder;
import java.util.Arrays;

/** Camera-free native Android encode, decode, rotate and display check. */
public final class PreviewRotationRunner extends Instrumentation {
    private static final int WIDTH = 128, HEIGHT = 96;
    private static final int[] LUMA = {32, 80, 144, 208};
    private static final int[][] CORNERS = {{0, 1, 2, 3}, {2, 0, 3, 1}, {3, 2, 1, 0}, {1, 3, 0, 2}};

    private String recovery;

    @Override public void onCreate(Bundle args) {
        super.onCreate(args);
        recovery = args == null ? null : args.getString("recovery");
        start();
    }

    @Override public void onStart() {
        Bundle result = new Bundle();
        try {
            if (recovery != null) {
                RecoveryProbe.run(this, recovery);
                result.putString("recovery", recovery);
                result.putInt("clock_pid", android.os.Process.myPid());
                finish(Activity.RESULT_OK, result);
                return;
            }
            byte[] nv21 = new byte[WIDTH * HEIGHT * 3 / 2];
            Arrays.fill(nv21, WIDTH * HEIGHT, nv21.length, (byte) 128);
            for (int y = 0; y < HEIGHT; y++) for (int x = 0; x < WIDTH; x++)
                nv21[y * WIDTH + x] = (byte) LUMA[(x >= WIDTH / 2 ? 1 : 0) + (y >= HEIGHT / 2 ? 2 : 0)];
            for (int turn = 0; turn < 4; turn++) verify(nv21, turn);
            result.putString("preview_rotations", "0,90,180,270");
            finish(Activity.RESULT_OK, result);
        } catch (Exception | AssertionError error) {
            result.putString("error", error.toString());
            finish(Activity.RESULT_CANCELED, result);
        }
    }

    private void verify(byte[] nv21, int turn) throws Exception {
        int degrees = turn * 90;
        byte[] jpeg = ImageEncoder.jpeg(nv21, WIDTH, HEIGHT, degrees);
        if (hasExif(jpeg) != (degrees != 0)) throw new AssertionError("EXIF presence at " + degrees);
        CameraPreview.Decoded frame = CameraPreview.decode(jpeg, degrees);
        ImageView[] views = new ImageView[1];
        runOnMainSync(() -> {
            ImageView view = new ImageView(getTargetContext());
            view.setScaleType(ImageView.ScaleType.FIT_CENTER);
            view.setImageBitmap(frame.bitmap);
            views[0] = view;
        });
        Bitmap bitmap = ((BitmapDrawable) views[0].getDrawable()).getBitmap();
        int width = bitmap.getWidth(), height = bitmap.getHeight();
        if (frame.width != WIDTH || frame.height != HEIGHT || frame.degrees != degrees ||
                width != (turn % 2 == 0 ? WIDTH : HEIGHT) || height != (turn % 2 == 0 ? HEIGHT : WIDTH))
            throw new AssertionError("Preview dimensions/rotation at " + degrees);
        for (int i = 0; i < 4; i++) {
            int x = (i % 2 == 0 ? 1 : 3) * width / 4;
            int y = (i < 2 ? 1 : 3) * height / 4;
            int intensity = Color.green(bitmap.getPixel(x, y));
            // The four levels are separated by 48 or more. Allow normal YUV/JPEG range conversion.
            if (Math.abs(intensity - LUMA[CORNERS[turn][i]]) >= 24)
                throw new AssertionError("Preview rotation/mirror at " + degrees + ", corner " + i + ": " + intensity);
        }
    }

    private static boolean hasExif(byte[] jpeg) {
        for (int offset = 2; offset + 10 < jpeg.length && (jpeg[offset] & 255) == 255;) {
            int marker = jpeg[offset + 1] & 255;
            if (marker == 0xda || marker == 0xd9) break;
            int size = ((jpeg[offset + 2] & 255) << 8) | (jpeg[offset + 3] & 255);
            if (size < 2) break;
            if (marker == 0xe1 && size >= 8 && jpeg[offset + 4] == 'E' && jpeg[offset + 5] == 'x' &&
                    jpeg[offset + 6] == 'i' && jpeg[offset + 7] == 'f' && jpeg[offset + 8] == 0 &&
                    jpeg[offset + 9] == 0) return true;
            offset += 2 + size;
        }
        return false;
    }
}
