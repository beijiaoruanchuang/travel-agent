package com.no1.tushiji;

import android.graphics.Canvas;
import android.graphics.ColorFilter;
import android.graphics.DashPathEffect;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.PathMeasure;
import android.graphics.PixelFormat;
import android.graphics.Rect;
import android.graphics.RectF;
import android.graphics.drawable.Drawable;

/** 毛边圆角框：按钮、标签、卡片、输入框、图标块、面板都用它画底和边。 */
final class Rough extends Drawable {
    private final float density;
    private final float radius;
    private final Paint fill = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint line = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final int seed;
    private Path shape = new Path();
    private int accent;
    private boolean sheet;
    private Path edges;

    private static int nextSeed = 1;

    Rough(float density, int fillColor, int strokeColor, float radiusDp) {
        this.density = density;
        radius = radiusDp * density;
        seed = nextSeed++ % 97;
        fill.setColor(fillColor);
        line.setStyle(Paint.Style.STROKE);
        line.setStrokeWidth(1.6f * density);
        line.setStrokeJoin(Paint.Join.ROUND);
        line.setColor(strokeColor);
    }

    Rough dashed() {
        line.setPathEffect(new DashPathEffect(new float[] {6 * density, 4 * density}, 0));
        return this;
    }

    /** 左侧色条，用于记忆列表。 */
    Rough accent(int color) {
        accent = color;
        return this;
    }

    /** 底部面板：只有上面两个角是圆的，下边延伸到屏幕外。 */
    Rough sheet() {
        sheet = true;
        return this;
    }

    /** 沿原轮廓按弧长采样，并向法线方向偏移。 */
    static Path roughen(Path source, float density, int seed) {
        Path out = new Path();
        PathMeasure m = new PathMeasure(source, false);
        float[] p = new float[2];
        float[] t = new float[2];
        float amp = Jitter.AMPLITUDE_DP * density;
        do {
            float length = m.getLength();
            if (length <= 0) continue;
            int n = Math.max(4, (int) Math.ceil(length / (Jitter.STEP_DP * density)));
            for (int i = 0; i <= n; i++) {
                m.getPosTan(length * i / n, p, t);
                float j = amp * Jitter.at(length * i / n / density, seed);
                float x = p[0] - t[1] * j;
                float y = p[1] + t[0] * j;
                if (i == 0) out.moveTo(x, y);
                else out.lineTo(x, y);
            }
            if (m.isClosed()) out.close();
        } while (m.nextContour());
        return out;
    }

    /**
     * 小圆角走「速写框」：四条略弯的直线，在角上多画出一点。
     * 填充是同样略歪的四边形。
     */
    private void sketch(RectF r) {
        float[] x = {r.left, r.right, r.right, r.left};
        float[] y = {r.top, r.top, r.bottom, r.bottom};
        for (int i = 0; i < 4; i++) {
            x[i] += 1.2f * density * Jitter.at(i * 23f, seed);
            y[i] += 1.2f * density * Jitter.at(i * 31f + 7, seed + 3);
        }
        shape = new Path();
        shape.moveTo(x[0], y[0]);
        for (int i = 1; i < 4; i++) shape.lineTo(x[i], y[i]);
        shape.close();
        edges = new Path();
        float over = 2 * density;
        for (int i = 0; i < 4; i++) {
            int j = (i + 1) % 4;
            float dx = x[j] - x[i];
            float dy = y[j] - y[i];
            float length = (float) Math.max(1, Math.hypot(dx, dy));
            float ux = dx / length;
            float uy = dy / length;
            float bow = 1.1f * density * Jitter.at(i * 41f + 13, seed + 11);
            edges.moveTo(x[i] - ux * over, y[i] - uy * over);
            edges.quadTo((x[i] + x[j]) / 2 - uy * bow, (y[i] + y[j]) / 2 + ux * bow,
                x[j] + ux * over * 0.6f, y[j] + uy * over * 0.6f);
        }
    }

    @Override protected void onBoundsChange(Rect b) {
        float in = 2 * density;
        RectF r = new RectF(b.left + in, b.top + in, b.right - in, b.bottom - in);
        if (sheet) {
            r.bottom = b.bottom + 4 * radius;
            r.left = b.left - in / 2;
            r.right = b.right + in / 2;
        }
        if (!sheet && radius <= 4 * density) {
            r.inset(in / 2, in / 2);
            sketch(r);
            return;
        }
        edges = null;
        Path base = new Path();
        float rad = Math.min(radius, Math.min(r.width(), r.height()) / 2);
        base.addRoundRect(r, rad, rad, Path.Direction.CW);
        shape = roughen(base, density, seed);
    }

    @Override public void draw(Canvas canvas) {
        canvas.drawPath(shape, fill);
        if (accent != 0) {
            Paint a = new Paint(Paint.ANTI_ALIAS_FLAG);
            a.setColor(accent);
            canvas.save();
            canvas.clipPath(shape);
            canvas.drawRect(0, 0, 10 * density, getBounds().bottom, a);
            canvas.restore();
        }
        if (line.getColor() != 0) canvas.drawPath(edges != null ? edges : shape, line);
    }

    @Override public void setAlpha(int alpha) {
        fill.setAlpha(alpha);
        line.setAlpha(alpha);
    }

    @Override public void setColorFilter(ColorFilter filter) {
        fill.setColorFilter(filter);
        line.setColorFilter(filter);
    }

    @SuppressWarnings("deprecation")
    @Override public int getOpacity() {
        return PixelFormat.TRANSLUCENT;
    }
}
