package com.no1.tushiji;

import android.graphics.Canvas;
import android.graphics.ColorFilter;
import android.graphics.Paint;
import android.graphics.PixelFormat;
import android.graphics.drawable.Drawable;

/** 标题下半部的荧光笔划线。 */
final class Highlight extends Drawable {
    private final Paint paint = new Paint();

    Highlight(int color) {
        paint.setColor(color);
    }

    @Override public void draw(Canvas canvas) {
        float h = getBounds().height();
        canvas.drawRect(0, h * 0.6f, getBounds().width(), h * 0.92f, paint);
    }

    @Override public void setAlpha(int alpha) {
        paint.setAlpha(alpha);
    }

    @Override public void setColorFilter(ColorFilter filter) {
        paint.setColorFilter(filter);
    }

    @SuppressWarnings("deprecation")
    @Override public int getOpacity() {
        return PixelFormat.TRANSLUCENT;
    }
}
