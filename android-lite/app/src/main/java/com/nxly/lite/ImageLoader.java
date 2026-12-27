package com.nxly.lite;

import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.os.Handler;
import android.os.Looper;
import android.util.LruCache;
import android.widget.ImageView;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * Tiny low-RAM poster loader with aggressive RGB_565 + inSampleSize downsampling
 * so 768 MB devices (Samsung GT-S7580) never hit OutOfMemoryError.
 */
public final class ImageLoader {

    private static final int MAX_CACHE_KB = 4096; // Hard cap 4 MB RAM for thumbnails
    private static final LruCache<String, Bitmap> CACHE = new LruCache<String, Bitmap>(MAX_CACHE_KB) {
        @Override
        protected int sizeOf(String key, Bitmap value) {
            return value.getByteCount() / 1024;
        }
    };

    private static final ExecutorService POOL = Executors.newFixedThreadPool(2);
    private static final Handler MAIN = new Handler(Looper.getMainLooper());

    public static void load(final ImageView view, final String url, final int reqWidth, final int reqHeight) {
        if (view == null) return;
        view.setTag(url);
        if (url == null || url.isEmpty()) {
            view.setImageBitmap(null);
            return;
        }
        Bitmap cached = CACHE.get(url);
        if (cached != null && !cached.isRecycled()) {
            view.setImageBitmap(cached);
            return;
        }
        view.setImageBitmap(null);

        POOL.execute(() -> {
            Bitmap bmp = downloadDownsampled(url, reqWidth, reqHeight);
            if (bmp != null) {
                CACHE.put(url, bmp);
                MAIN.post(() -> {
                    if (url.equals(view.getTag())) {
                        view.setImageBitmap(bmp);
                    }
                });
            }
        });
    }

    public static void clearMemory() {
        CACHE.evictAll();
    }

    private static Bitmap downloadDownsampled(String rawUrl, int reqW, int reqH) {
        HttpURLConnection conn = null;
        try {
            URL u = new URL(rawUrl);
            conn = (HttpURLConnection) u.openConnection();
            conn.setConnectTimeout(7000);
            conn.setReadTimeout(9000);
            conn.setInstanceFollowRedirects(true);
            conn.setRequestProperty("User-Agent", "Mozilla/5.0");
            if (conn.getResponseCode() != 200) return null;

            InputStream is = conn.getInputStream();
            ByteArrayOutputStream baos = new ByteArrayOutputStream();
            byte[] buf = new byte[8192];
            int n;
            int total = 0;
            // Cap single poster download to 2 MB to protect RAM
            while ((n = is.read(buf)) != -1) {
                total += n;
                if (total > 2 * 1024 * 1024) break;
                baos.write(buf, 0, n);
            }
            is.close();
            byte[] data = baos.toByteArray();

            BitmapFactory.Options bounds = new BitmapFactory.Options();
            bounds.inJustDecodeBounds = true;
            BitmapFactory.decodeByteArray(data, 0, data.length, bounds);

            int sample = 1;
            int w = bounds.outWidth;
            int h = bounds.outHeight;
            while (w / sample > reqW * 2 && h / sample > reqH * 2) {
                sample *= 2;
            }

            BitmapFactory.Options opts = new BitmapFactory.Options();
            opts.inSampleSize = sample;
            opts.inPreferredConfig = Bitmap.Config.RGB_565; // Half the RAM of ARGB_8888!
            return BitmapFactory.decodeByteArray(data, 0, data.length, opts);
        } catch (Throwable ignored) {
            return null;
        } finally {
            if (conn != null) conn.disconnect();
        }
    }
}

