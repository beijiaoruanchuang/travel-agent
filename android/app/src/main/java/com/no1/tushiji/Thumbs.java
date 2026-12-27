package com.no1.tushiji;

import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.os.Handler;
import android.os.Looper;
import android.util.LruCache;
import android.widget.ImageView;

import java.io.IOException;
import java.io.InputStream;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** 异步缩略图。读取失败时回调 onFail，用于提示素材失效。 */
final class Thumbs {
    private static final ExecutorService POOL = Executors.newFixedThreadPool(2);
    private static final Handler MAIN = new Handler(Looper.getMainLooper());
    private static final LruCache<String, Bitmap> CACHE =
        new LruCache<String, Bitmap>(8 * 1024 * 1024) {
            @Override protected int sizeOf(String key, Bitmap b) {
                return b.getByteCount();
            }
        };

    private Thumbs() {}

    static void load(Context context, InboxStore.Item item, ImageView view, int px, Runnable onFail) {
        final Context app = context.getApplicationContext();
        final String key = item.id + ":" + px;
        view.setTag(key);
        view.setImageDrawable(null);
        Bitmap cached = CACHE.get(key);
        if (cached != null) {
            view.setImageBitmap(cached);
            return;
        }
        POOL.execute(() -> {
            Bitmap bmp = decode(app, item, px);
            MAIN.post(() -> {
                if (!key.equals(view.getTag())) return;
                if (bmp == null) {
                    if (onFail != null) onFail.run();
                } else {
                    CACHE.put(key, bmp);
                    view.setImageBitmap(bmp);
                }
            });
        });
    }

    private static Bitmap decode(Context context, InboxStore.Item item, int px) {
        try {
            BitmapFactory.Options bounds = new BitmapFactory.Options();
            bounds.inJustDecodeBounds = true;
            try (InputStream in = Importer.open(context, item)) {
                BitmapFactory.decodeStream(in, null, bounds);
            }
            if (bounds.outWidth <= 0 || bounds.outHeight <= 0) return null;
            int sample = 1;
            while (bounds.outWidth / (sample * 2) >= px && bounds.outHeight / (sample * 2) >= px) {
                sample *= 2;
            }
            BitmapFactory.Options opts = new BitmapFactory.Options();
            opts.inSampleSize = sample;
            try (InputStream in = Importer.open(context, item)) {
                return BitmapFactory.decodeStream(in, null, opts);
            }
        } catch (IOException | RuntimeException e) {
            return null;
        }
    }
}
