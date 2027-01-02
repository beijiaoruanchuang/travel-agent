package com.no1.tushiji;

import android.graphics.Canvas;
import android.graphics.ColorFilter;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.PixelFormat;
import android.graphics.RectF;
import android.graphics.drawable.Drawable;

/** 手画的圆圈：圈住选中的底栏项，也用作右上角「我的」和色卡。 */
final class Ring extends Drawable {
    private final float density;
    private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final int ink;
    private final int left;
    private final int right;

    /** 只描边的圆圈。 */
    Ring(float density, int ink) {
        this(density, ink, 0, 0);
    }

    /** left、right 非 0 时填左右两个半圆。 */
    Ring(float density, int ink, int left, int right) {
        this.density = density;
        this.ink = ink;
        this.left = left;
        this.right = right;
    }

    @Override public void draw(Canvas c) {
        RectF r = new RectF(getBounds());
        r.inset(2 * density, 2 * density);
        if (left != 0) {
            paint.setStyle(Paint.Style.FILL);
            paint.setColor(left);
            c.drawArc(r, 90, 180, true, paint);
            paint.setColor(right);
            c.drawArc(r, 270, 180, true, paint);
        }
        Path oval = new Path();
        oval.addOval(r, Path.Direction.CW);
        paint.setStyle(Paint.Style.STROKE);
        paint.setStrokeWidth(1.6f * density);
        paint.setColor(ink);
        c.drawPath(Rough.roughen(oval, density, 5), paint);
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
