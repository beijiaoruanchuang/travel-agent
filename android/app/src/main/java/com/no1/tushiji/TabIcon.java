package com.no1.tushiji;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.Path;
import android.view.View;

/** 底栏图标：30×30 网格上的墨线加一块水彩。 */
final class TabIcon extends View {
    private final int tab;
    private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);

    TabIcon(Context c, int tab) {
        super(c);
        this.tab = tab;
    }

    @Override protected void onDraw(Canvas c) {
        float s = getWidth() / 30f;
        boolean on = isSelected();
        Path wash = new Path();
        Path ink = new Path();
        int color;
        switch (tab) {
            case MainActivity.TAB_NOW:
                color = Ui.OCHRE;
                wash.addCircle(17, 17, 9, Path.Direction.CW);
                ink.addCircle(15, 15, 6, Path.Direction.CW);
                lines(ink, 15,3,15,6, 15,24,15,27, 3,15,6,15, 24,15,27,15,
                    6.5f,6.5f,8.5f,8.5f, 21.5f,21.5f,23.5f,23.5f, 23.5f,6.5f,21.5f,8.5f, 8.5f,21.5f,6.5f,23.5f);
                break;
            case MainActivity.TAB_TRIP:
                color = Ui.BLUE;
                poly(wash, true, 12,7, 20,10, 20,27, 12,24);
                poly(ink, true, 3,9, 11,5, 19,9, 27,5, 27,22, 19,26, 11,22, 3,26);
                lines(ink, 11,5,11,22, 19,9,19,26);
                break;
            case MainActivity.TAB_MEMORY:
                color = Ui.ROSE;
                poly(wash, true, 10,9, 24,9, 24,27, 10,27);
                poly(ink, true, 5,6, 20,4, 22,23, 7,25);
                poly(ink, false, 24,8, 27,9, 24,27, 11,26);
                poly(ink, false, 9,18, 13,13, 16,16, 19,12);
                break;
            default:
                color = Ui.MOSS;
                poly(wash, true, 17,9, 27,9, 27,26, 17,26);
                poly(ink, true, 3,7, 9,6, 15,8, 21,5, 27,7, 27,25, 21,23, 15,26, 9,23, 3,25);
                lines(ink, 15,8,15,26, 7,12,11,12, 7,16,11,16);
        }
        c.scale(s, s);
        float density = getResources().getDisplayMetrics().density / s;
        paint.setStyle(Paint.Style.FILL);
        paint.setColor((color & 0xffffff) | (0xd9 << 24));
        // 只有选中的图标带一块水彩。
        if (on) c.drawPath(Rough.roughen(wash, density * 0.6f, tab + 7), paint);
        paint.setStyle(Paint.Style.STROKE);
        paint.setStrokeCap(Paint.Cap.ROUND);
        paint.setStrokeJoin(Paint.Join.ROUND);
        paint.setStrokeWidth(on ? 2f : 1.6f);
        paint.setColor(on ? Ui.INK : Ui.MUTED);
        c.drawPath(Rough.roughen(ink, density * 0.6f, tab + 3), paint);
    }

    private static void poly(Path p, boolean close, float... xy) {
        p.moveTo(xy[0], xy[1]);
        for (int i = 2; i < xy.length; i += 2) p.lineTo(xy[i], xy[i + 1]);
        if (close) p.close();
    }

    private static void lines(Path p, float... xy) {
        for (int i = 0; i < xy.length; i += 4) {
            p.moveTo(xy[i], xy[i + 1]);
            p.lineTo(xy[i + 2], xy[i + 3]);
        }
    }
}
