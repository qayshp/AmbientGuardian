package com.qayshp.ambientguardian.lab;

import android.graphics.BitmapFactory;
import android.content.Context;
import android.os.SystemClock;
import org.opencv.core.*;
import org.opencv.imgcodecs.Imgcodecs;
import org.opencv.imgproc.Imgproc;
import org.opencv.objdetect.HOGDescriptor;

final class Detector {
    static final String NAME = "opencv-4.12.0-hog-cpu-1t";
    final HOGDescriptor hog;
    final NanoDet nano;
    final String name;

    Detector() {
        this(null, "hog");
    }

    Detector(Context context, String backend) { this(context,backend,NanoDet.MODEL_ASSET); }

    Detector(Context context, String backend, String modelAsset) {
        System.loadLibrary("opencv_java4");
        Core.setNumThreads(1);
        if ("nanodet".equals(backend)) {
            nano = new NanoDet(context,modelAsset);
            hog = null;
            name = "nanodet-plus-416-opencv-cpu";
            return;
        }
        if (!"hog".equals(backend)) throw new IllegalArgumentException("unknown_backend");
        nano = null;
        name = NAME;
        hog = new HOGDescriptor();
        MatOfFloat weights = HOGDescriptor.getDefaultPeopleDetector();
        try { hog.setSVMDetector(weights); } finally { weights.release(); }
    }

    static double now() { return SystemClock.elapsedRealtimeNanos() / 1e6; }

    static final class Result {
        int count;
        double score = Double.NaN;
        double decodeMs, preprocessMs, inferenceMs;
        boolean insufficient;
    }

    Result run(byte[] jpeg) {
        if (jpeg.length < 3 || (jpeg[0] & 255) != 255 || (jpeg[1] & 255) != 216) {
            throw new IllegalArgumentException("expected_jpeg");
        }
        double start = now();
        BitmapFactory.Options options = new BitmapFactory.Options();
        options.inJustDecodeBounds = true;
        BitmapFactory.decodeByteArray(jpeg, 0, jpeg.length, options);
        if (options.outWidth <= 0 || options.outHeight <= 0 ||
                (long) options.outWidth * options.outHeight > 2000000 ||
                options.outWidth > 2048 || options.outHeight > 2048)
            throw new IllegalArgumentException("unsupported_dimensions");

        MatOfByte input = new MatOfByte(jpeg);
        if (nano != null) {
            try { return nano.analyze(input, start); }
            finally { input.release(); }
        }
        Mat gray = null;
        MatOfRect hits = new MatOfRect();
        MatOfDouble scores = new MatOfDouble();
        MatOfDouble mean = new MatOfDouble(), deviation = new MatOfDouble();
        try {
            gray = Imgcodecs.imdecode(input, Imgcodecs.IMREAD_GRAYSCALE);
            if (gray.empty()) throw new IllegalArgumentException("decode_failed");
            Result result = new Result();
            double decoded = now();
            result.decodeMs = decoded - start;
            double scale = Math.min(1.0, 640.0 / Math.max(gray.cols(), gray.rows()));
            if (scale < 1) Imgproc.resize(gray, gray, new Size(Math.round(gray.cols()*scale),
                    Math.round(gray.rows()*scale)), 0, 0, Imgproc.INTER_AREA);
            Core.meanStdDev(gray, mean, deviation);
            result.insufficient = gray.cols() < 64 || gray.rows() < 128 || deviation.toArray()[0] < 2.0;
            double prepared = now();
            result.preprocessMs = prepared - decoded;
            if (!result.insufficient) {
                hog.detectMultiScale(gray, hits, scores, 0.0, new Size(8,8), new Size(8,8), 1.05, 2.0, false);
                result.count = hits.rows();
                for (double score : scores.toArray())
                    if (Double.isNaN(result.score) || score > result.score) result.score = score;
            }
            result.inferenceMs = now() - prepared;
            return result;
        } finally {
            input.release(); if (gray != null) gray.release(); hits.release();
            scores.release(); mean.release(); deviation.release();
        }
    }
}
