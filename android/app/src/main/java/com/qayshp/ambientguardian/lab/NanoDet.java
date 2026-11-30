package com.qayshp.ambientguardian.lab;

import android.content.Context;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import org.opencv.core.*;
import org.opencv.dnn.Dnn;
import org.opencv.dnn.Net;
import org.opencv.imgcodecs.Imgcodecs;
import org.opencv.imgproc.Imgproc;

/** CPU person visibility using the same graph and class decision as the computer GuardianHub. */
final class NanoDet {
    private static final int SIDE = 416;
    private static final List<String> HEADS = new ArrayList<>(Arrays.asList("792", "814", "836"));
    private final Net net;

    static final String MODEL_ASSET = "object_detection_nanodet_2022nov.onnx";

    NanoDet(Context context,String modelAsset) {
        try (InputStream in = context.getAssets().open(modelAsset);
             ByteArrayOutputStream data = new ByteArrayOutputStream()) {
            byte[] buffer = new byte[16384];
            int n;
            while ((n = in.read(buffer)) != -1) data.write(buffer, 0, n);
            MatOfByte bytes = new MatOfByte(data.toByteArray());
            try { net = Dnn.readNetFromONNX(bytes); }
            finally { bytes.release(); }
            net.setPreferableBackend(Dnn.DNN_BACKEND_OPENCV);
            net.setPreferableTarget(Dnn.DNN_TARGET_CPU);
        } catch (IOException e) {
            throw new IllegalStateException("model_load_failed", e);
        }
    }

    Detector.Result analyze(MatOfByte encoded, double start) {
        Detector.Result result = new Detector.Result();
        Mat rgb = Imgcodecs.imdecode(encoded, Imgcodecs.IMREAD_COLOR);
        Mat gray = new Mat(), resized = new Mat(), normalized = new Mat();
        MatOfDouble mean = new MatOfDouble(), deviation = new MatOfDouble();
        List<Mat> outputs = new ArrayList<>();
        try {
            if (rgb.empty()) throw new IllegalArgumentException("decode_failed");
            double decoded = Detector.now();
            result.decodeMs = decoded - start;
            Imgproc.cvtColor(rgb, gray, Imgproc.COLOR_BGR2GRAY);
            Core.meanStdDev(gray, mean, deviation);
            if (deviation.toArray()[0] < 2) {
                result.insufficient = true;
                result.preprocessMs = Detector.now() - decoded;
                return result;
            }
            Imgproc.cvtColor(rgb, rgb, Imgproc.COLOR_BGR2RGB);
            double scale = (double) SIDE / Math.max(rgb.cols(), rgb.rows());
            int width = Math.max(1, (int)(rgb.cols() * scale));
            int height = Math.max(1, (int)(rgb.rows() * scale));
            Imgproc.resize(rgb, resized, new Size(width, height), 0, 0, Imgproc.INTER_AREA);
            int top = (SIDE - height) / 2, left = (SIDE - width) / 2;
            Core.copyMakeBorder(resized, normalized, top, SIDE - height - top,
                left, SIDE - width - left, Core.BORDER_CONSTANT, Scalar.all(0));
            normalized.convertTo(normalized, CvType.CV_32F);
            Core.subtract(normalized, new Scalar(103.53, 116.28, 123.675), normalized);
            Core.divide(normalized, new Scalar(57.375, 57.12, 58.395), normalized);
            Mat blob = Dnn.blobFromImage(normalized);
            try { net.setInput(blob); }
            finally { blob.release(); }
            double prepared = Detector.now();
            result.preprocessMs = prepared - decoded;
            net.forward(outputs, HEADS);
            double best = 0;
            for (Mat head : outputs) {
                float[] scores = new float[(int) head.total()];
                head.get(new int[]{0, 0, 0}, scores);
                for (int offset = 0; offset < scores.length; offset += 80) {
                    float person = scores[offset];
                    if (person <= Math.max(best, 0.35)) continue;
                    boolean wins = true;
                    for (int id = 1; id < 80; id++) {
                        if (scores[offset + id] > person) { wins = false; break; }
                    }
                    if (wins) best = person;
                }
            }
            if (best > 0.35) {
                result.count = 1; // Visibility flag. This adapter never counts people.
                result.score = best;
            }
            result.inferenceMs = Detector.now() - prepared;
            return result;
        } finally {
            for (Mat output : outputs) output.release();
            rgb.release(); gray.release(); resized.release(); normalized.release();
            mean.release(); deviation.release();
        }
    }
}
