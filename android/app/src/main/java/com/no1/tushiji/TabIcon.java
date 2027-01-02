package com.no1.tushiji;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.Path;
import android.view.View;

/** 底栏和加号菜单的图标：30×30 网格上的墨线加一块水彩。 */
final class TabIcon extends View {
    /** 加号菜单里的三个入口，取值避开底栏页码。 */
    static final int CHAT = 10;
    static final int NOTE = 11;
    static final int POCKET = 12;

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
            case CHAT:
                // 对话气泡，三个点，右上角一颗小星表示 AI。
                color = Ui.BLUE;
                wash.addCircle(15, 16, 8, Path.Direction.CW);
                poly(ink, true, 3,9, 20,8, 22,21, 12,21, 6,27, 7,21, 4,21);
                lines(ink, 9,15,9.2f,15, 13,15,13.2f,15, 17,15,17.2f,15);
                lines(ink, 25.5f,1.5f,25.5f,8.5f, 22,5,29,5);
                break;
            case NOTE:
                // 翻开的小本子，斜放的铅笔，笔下一道波浪线。
                color = Ui.CLAY;
                poly(wash, true, 8,8, 19,8, 19,26, 8,26);
                poly(ink, true, 4,6, 18,5, 19,26, 5,27);
                lines(ink, 8,11,14,11, 8,15,13,15);
                ink.moveTo(7, 21);
                ink.quadTo(9, 18, 11, 21);
                ink.quadTo(13, 24, 15, 21);
                poly(ink, true, 26,5, 29,8, 18,20, 14,22, 15,17);
                lines(ink, 24,7,27,10);
                break;
            case POCKET:
                // 布口袋，袋口一圈虚线缝线，露出一角票据。
                color = Ui.PINE;
                poly(wash, true, 8,14, 24,14, 23,22, 15,27, 8,22);
                poly(ink, false, 10,11, 11,4, 20,5, 19,11);
                lines(ink, 13,7.5f,17,7.5f);
                poly(ink, true, 4,11, 26,11, 25,21, 15,27, 5,21);
                lines(ink, 7,14.5f,9,14.5f, 11,14.5f,13,14.5f, 15,14.5f,17,14.5f, 19,14.5f,21,14.5f, 23,14.5f,24,14.5f);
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
