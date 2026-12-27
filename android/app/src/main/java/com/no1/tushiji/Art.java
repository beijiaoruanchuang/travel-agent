package com.no1.tushiji;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.Path;
import android.view.View;

/** 原创手绘插画：没有照片时占位。WINDOW 是雨中旧书店的窗，HILL 是山和太阳。 */
final class Art extends View {
    static final int WINDOW = 0;
    static final int HILL = 1;
    static final int PLANT = 2;
    /** 以下两种是只有墨线的线稿。SKY 按时段画月亮或太阳。 */
    static final int SKY = 3;
    static final int FLOWER = 4;
    private static final int[] TONES = {Ui.ROSE, Ui.MOSS, Ui.BLUE, Ui.OCHRE, Ui.PLUM, Ui.PINE};

    private final int kind;
    private final int seed;
    private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);

    Art(Context c, int kind, int seed) {
        super(c);
        this.kind = kind;
        this.seed = seed & 0x7fffffff;
        setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);
    }

    private void shape(Canvas c, Path p, int fill, boolean ink) {
        float density = getResources().getDisplayMetrics().density;
        Path r = Rough.roughen(p, density, seed % 97);
        if (fill != 0) {
            paint.setStyle(Paint.Style.FILL);
            paint.setColor(fill);
            c.drawPath(r, paint);
        }
        if (ink) {
            paint.setStyle(Paint.Style.STROKE);
            paint.setStrokeWidth(1.6f * density);
            paint.setColor(Ui.INK);
            c.drawPath(r, paint);
        }
    }

    private static Path poly(float... xy) {
        Path p = new Path();
        p.moveTo(xy[0], xy[1]);
        for (int i = 2; i < xy.length; i += 2) p.lineTo(xy[i], xy[i + 1]);
        p.close();
        return p;
    }

    private static Path oval(float x, float y, float rx, float ry) {
        Path p = new Path();
        p.addOval(x - rx, y - ry, x + rx, y + ry, Path.Direction.CW);
        return p;
    }

    private static int alpha(int color, int a) {
        return (color & 0xffffff) | (a << 24);
    }

    private void star(Canvas c, float x, float y, float s) {
        line(c, x - s, y, x + s, y);
        line(c, x, y - s, x, y + s);
    }

    private void line(Canvas c, float x0, float y0, float x1, float y1) {
        Path p = new Path();
        p.moveTo(x0, y0);
        p.lineTo(x1, y1);
        shape(c, p, 0, true);
    }

    private void sky(Canvas c, float x, float y, float r) {
        int hour = java.util.Calendar.getInstance().get(java.util.Calendar.HOUR_OF_DAY);
        if (hour >= 18 || hour < 6) {
            Path moon = new Path();
            moon.moveTo(x + r * 0.2f, y - r);
            moon.cubicTo(x - r * 1.1f, y - r * 0.6f, x - r * 0.9f, y + r, x + r * 0.7f, y + r * 0.8f);
            moon.cubicTo(x - r * 0.3f, y + r * 0.5f, x - r * 0.5f, y - r * 0.5f, x + r * 0.2f, y - r);
            shape(c, moon, 0, true);
        } else {
            shape(c, oval(x, y, r * 0.5f, r * 0.5f), 0, true);
            for (int i = 0; i < 8; i++) {
                float cos = (float) Math.cos(i * Math.PI / 4);
                float sin = (float) Math.sin(i * Math.PI / 4);
                line(c, x + cos * r * 0.72f, y + sin * r * 0.72f, x + cos * r, y + sin * r);
            }
        }
        star(c, x - r * 1.5f, y - r * 0.1f, r * 0.12f);
        star(c, x + r * 1.3f, y - r * 0.6f, r * 0.14f);
        star(c, x + r * 1.6f, y + r * 0.35f, r * 0.09f);
    }

    private void flower(Canvas c, float x, float h) {
        float cy = h * 0.24f;
        float petal = h * 0.085f;
        for (int i = 0; i < 6; i++) {
            float a = (float) (i * Math.PI / 3);
            shape(c, oval(x + petal * 1.25f * (float) Math.cos(a), cy + petal * 1.25f * (float) Math.sin(a),
                petal, petal), Ui.BG, true);
        }
        shape(c, oval(x, cy, petal * 0.9f, petal * 0.9f), Ui.BG, true);
        Path stem = new Path();
        stem.moveTo(x, cy + petal * 2.2f);
        stem.quadTo(x + h * 0.06f, h * 0.6f, x, h * 0.74f);
        shape(c, stem, 0, true);
        line(c, x - h * 0.66f, h * 0.75f, x + h * 0.66f, h * 0.73f);
        line(c, x, h * 0.74f, x - h * 0.22f, h * 0.95f);
        line(c, x, h * 0.74f, x + h * 0.26f, h * 0.93f);
    }

    @Override protected void onDraw(Canvas c) {
        float w = getWidth();
        float h = getHeight();
        int main = TONES[seed % TONES.length];
        int other = TONES[(seed + 3) % TONES.length];
        if (kind == SKY) {
            sky(c, w / 2, h / 2, h * 0.38f);
            return;
        }
        if (kind == FLOWER) {
            flower(c, w / 2, h);
            return;
        }
        if (kind == PLANT) {
            float base = h - 2;
            float pot = Math.min(w * 0.8f, h * 0.36f);
            float x = w / 2;
            float rim = base - pot * 0.9f;
            shape(c, oval(x - w * 0.2f, rim - h * 0.2f, w * 0.2f, h * 0.13f), Ui.MOSS, true);
            shape(c, oval(x + w * 0.2f, rim - h * 0.3f, w * 0.2f, h * 0.15f), Ui.PINE, true);
            shape(c, oval(x - w * 0.04f, rim - h * 0.44f, w * 0.18f, h * 0.14f), Ui.MOSS, true);
            shape(c, poly(x - pot / 2, rim, x + pot / 2, rim, x + pot * 0.36f, base, x - pot * 0.36f, base),
                Ui.CLAY, true);
            return;
        }
        c.drawColor(Ui.tint(kind == WINDOW ? Ui.BLUE : main, 0.22f));
        if (kind == HILL) {
            shape(c, oval(w * 0.74f, h * 0.3f, h * 0.13f, h * 0.13f), Ui.OCHRE, false);
            shape(c, poly(-9, h + 9, -9, h * 0.8f, w * 0.3f, h * 0.45f, w * 0.55f, h * 0.76f,
                w * 0.72f, h * 0.56f, w + 9, h * 0.86f, w + 9, h + 9), main, true);
            return;
        }
        shape(c, oval(w * 0.24f, h * 0.3f, w * 0.27f, h * 0.27f), alpha(Ui.MOSS, 130), false);
        shape(c, oval(w * 0.82f, h * 0.2f, w * 0.18f, h * 0.2f), alpha(Ui.OCHRE, 110), false);
        shape(c, oval(w * 0.14f, h * 0.82f, w * 0.2f, h * 0.18f), alpha(Ui.ROSE, 120), false);
        shape(c, oval(w * 0.82f, h * 0.76f, w * 0.26f, h * 0.24f), alpha(other, 60), false);
        float l = w * 0.24f;
        float r = w * 0.76f;
        float top = h * 0.26f;
        float base = h * 0.88f;
        shape(c, poly(l, top, r, top, r, base, l, base), alpha(Ui.OCHRE, 200), true);
        shape(c, poly(w * 0.5f, top, w * 0.51f, base), 0, true);
        shape(c, poly(l, h * 0.56f, r, h * 0.56f), 0, true);
        Path roof = new Path();
        roof.moveTo(w * 0.17f, top);
        roof.quadTo(w * 0.5f, h * 0.06f, w * 0.83f, top);
        roof.lineTo(w * 0.8f, top + h * 0.06f);
        roof.quadTo(w * 0.5f, h * 0.17f, w * 0.2f, top + h * 0.06f);
        roof.close();
        shape(c, roof, Ui.CLAY, true);
        int[] books = {Ui.PINE, Ui.CLAY, Ui.BLUE, Ui.OCHRE, Ui.PLUM};
        for (int i = 0; i < 6; i++) {
            float x = l + w * 0.03f + i * w * 0.031f;
            float y = h * (i % 2 == 0 ? 0.73f : 0.76f);
            shape(c, poly(x, y, x + w * 0.026f, y, x + w * 0.026f, base, x, base), books[i % 5], true);
        }
        shape(c, oval(w * 0.63f, h * 0.67f, h * 0.05f, h * 0.05f), Ui.INK, false);
        shape(c, poly(w * 0.58f, base, w * 0.6f, h * 0.74f, w * 0.67f, h * 0.74f, w * 0.7f, base), Ui.INK, false);
        shape(c, poly(w * 0.08f, base, w * 0.92f, base + 2), 0, true);
        for (int i = 0; i < 14; i++) {
            float x = w * (0.05f + i * 0.07f);
            float y = h * (0.04f + (i * 37 % 29) / 100f);
            paint.setStyle(Paint.Style.STROKE);
            paint.setColor(alpha(Ui.INK, 80));
            c.drawLine(x, y, x - w * 0.02f, y + h * 0.07f, paint);
        }
    }
}
