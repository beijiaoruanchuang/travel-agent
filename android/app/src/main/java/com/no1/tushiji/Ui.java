package com.no1.tushiji;

import android.content.Context;
import android.content.res.ColorStateList;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.view.Gravity;
import android.view.View;
import android.widget.LinearLayout;
import android.widget.TextView;

/** 原生视图的小工具。风格：暖桃底、深青墨字、珊瑚红点缀、大圆角卡片加柔和阴影。 */
final class Ui {
    static final int BG = 0xfffff1e4;
    static final int INK = 0xff0b2a3a;
    static final int MUTED = 0xff5f7380;
    static final int GREEN = 0xff2b4a3f;
    static final int CORAL = 0xfff2194d;
    static final int ACCENT = CORAL;
    static final int YELLOW = 0xffffe6b0;
    static final int LINE = 0xffefdfd0;
    static final int PAPER = 0xffffe9d6;
    static final int WHITE = 0xffffffff;

    static final int TINT_GREEN = 0xffdcf3e3;
    static final int FG_GREEN = 0xff1e7a3c;
    static final int TINT_PURPLE = 0xffeae3ff;
    static final int FG_PURPLE = 0xff6b4fd8;
    static final int TINT_ORANGE = 0xffffe2d3;
    static final int FG_ORANGE = 0xffd9561f;
    static final int TINT_NAVY = 0xffe2eaf0;

    private Ui() {}

    static int dp(Context c, int v) {
        return Math.round(v * c.getResources().getDisplayMetrics().density);
    }

    static LinearLayout column(Context c) {
        LinearLayout l = new LinearLayout(c);
        l.setOrientation(LinearLayout.VERTICAL);
        return l;
    }

    static LinearLayout row(Context c) {
        LinearLayout l = new LinearLayout(c);
        l.setOrientation(LinearLayout.HORIZONTAL);
        l.setGravity(Gravity.CENTER_VERTICAL);
        return l;
    }

    static LinearLayout.LayoutParams lp(int w, int h) {
        return new LinearLayout.LayoutParams(w, h);
    }

    static LinearLayout.LayoutParams wrapWidth(Context c, int top, int bottom) {
        LinearLayout.LayoutParams p = lp(LinearLayout.LayoutParams.MATCH_PARENT,
            LinearLayout.LayoutParams.WRAP_CONTENT);
        p.topMargin = dp(c, top);
        p.bottomMargin = dp(c, bottom);
        return p;
    }

    static TextView text(Context c, CharSequence s, int sp, int color, boolean bold) {
        TextView t = new TextView(c);
        t.setText(s);
        t.setTextSize(sp);
        t.setTextColor(color);
        t.setLineSpacing(0, 1.2f);
        t.setTypeface(bold ? Typeface.create("sans-serif-medium", Typeface.BOLD) : Typeface.DEFAULT);
        return t;
    }

    static TextView title(Context c, CharSequence s) {
        TextView t = text(c, s, 30, INK, true);
        t.setLetterSpacing(-0.01f);
        return t;
    }

    static TextView heading(Context c, CharSequence s) {
        return text(c, s, 18, INK, true);
    }

    /** 珊瑚红手写感小标，像图里的 TRIP OVERVIEW。 */
    static TextView label(Context c, CharSequence s) {
        TextView t = text(c, s, 13, CORAL, false);
        t.setTypeface(Typeface.create("casual", Typeface.BOLD));
        t.setLetterSpacing(0.12f);
        return t;
    }

    static TextView note(Context c, CharSequence s) {
        return text(c, s, 14, MUTED, false);
    }

    static GradientDrawable fill(Context c, int color, int radiusDp) {
        GradientDrawable d = new GradientDrawable();
        d.setColor(color);
        d.setCornerRadius(dp(c, radiusDp));
        return d;
    }

    static GradientDrawable outline(Context c, int fill, int stroke, int radiusDp) {
        GradientDrawable d = fill(c, fill, radiusDp);
        d.setStroke(dp(c, 1), stroke);
        return d;
    }

    private static TextView pressable(Context c, String label, int sp, int fg, int bg) {
        TextView t = text(c, label, sp, fg, true);
        t.setGravity(Gravity.CENTER);
        t.setMinHeight(dp(c, 48));
        t.setPadding(dp(c, 18), dp(c, 6), dp(c, 18), dp(c, 6));
        t.setBackground(new RippleDrawable(ColorStateList.valueOf(0x22000000), fill(c, bg, 26), null));
        t.setClickable(true);
        t.setFocusable(true);
        return t;
    }

    /** 珊瑚红主按钮，对应图里的 Get the app。 */
    static TextView primary(Context c, String label, Runnable action) {
        TextView t = pressable(c, label, 15, WHITE, CORAL);
        t.setOnClickListener(v -> action.run());
        return t;
    }

    /** 浅色次按钮。 */
    static TextView secondary(Context c, String label, Runnable action) {
        TextView t = pressable(c, label, 14, INK, TINT_NAVY);
        t.setOnClickListener(v -> action.run());
        return t;
    }

    /** 带色调的小药丸，淡底配同色字，选中时反色。 */
    static TextView tinted(Context c, String label, int fg, int bg, boolean on, Runnable action) {
        TextView t = pressable(c, label, 13, on ? WHITE : fg, on ? fg : bg);
        t.setMinHeight(dp(c, 44));
        t.setPadding(dp(c, 14), dp(c, 4), dp(c, 14), dp(c, 4));
        t.setOnClickListener(v -> action.run());
        return t;
    }

    /** 通用小按钮，选中为深绿。 */
    static TextView small(Context c, String label, boolean on, Runnable action) {
        return tinted(c, label, on ? GREEN : INK, on ? GREEN : TINT_NAVY, on, action);
    }

    /** 圆形图标按钮，如上移下移。 */
    static TextView circle(Context c, String glyph, String description, Runnable action) {
        TextView t = text(c, glyph, 18, INK, true);
        t.setGravity(Gravity.CENTER);
        t.setBackground(new RippleDrawable(ColorStateList.valueOf(0x22000000), fill(c, TINT_NAVY, 22), null));
        t.setContentDescription(description);
        t.setClickable(true);
        t.setFocusable(true);
        t.setOnClickListener(v -> action.run());
        t.setMinWidth(dp(c, 44));
        t.setMinHeight(dp(c, 44));
        return t;
    }

    static TextView chip(Context c, String status) {
        int bg;
        int fg = INK;
        switch (status) {
            case "visited": bg = GREEN; fg = WHITE; break;
            case "planned": bg = YELLOW; break;
            case "candidate": bg = TINT_PURPLE; fg = FG_PURPLE; break;
            case "cancelled":
            case "skipped": bg = LINE; fg = MUTED; break;
            default: bg = TINT_NAVY;
        }
        TextView t = text(c, Episode.statusLabel(status), 12, fg, true);
        t.setPadding(dp(c, 10), dp(c, 3), dp(c, 10), dp(c, 3));
        t.setBackground(fill(c, bg, 12));
        return t;
    }

    static View divider(Context c) {
        View v = new View(c);
        v.setBackgroundColor(LINE);
        v.setLayoutParams(lp(LinearLayout.LayoutParams.MATCH_PARENT, 1));
        return v;
    }

    /** 白色大圆角卡片，带柔和阴影。 */
    static LinearLayout card(Context c) {
        LinearLayout l = column(c);
        l.setPadding(dp(c, 18), dp(c, 16), dp(c, 18), dp(c, 16));
        l.setBackground(fill(c, WHITE, 22));
        l.setElevation(dp(c, 3));
        return l;
    }

    /** 深色渐变主卡，对应图里的深色预订卡。 */
    static LinearLayout hero(Context c) {
        LinearLayout l = column(c);
        l.setPadding(dp(c, 22), dp(c, 20), dp(c, 22), dp(c, 20));
        GradientDrawable d = new GradientDrawable(GradientDrawable.Orientation.TL_BR,
            new int[] {0xff0b2a3a, 0xff1c5a5c});
        d.setCornerRadius(dp(c, 26));
        l.setBackground(d);
        l.setElevation(dp(c, 6));
        return l;
    }

    /** 圆形序号徽章。 */
    static TextView badge(Context c, String s) {
        TextView t = text(c, s, 15, FG_ORANGE, true);
        t.setGravity(Gravity.CENTER);
        t.setBackground(fill(c, TINT_ORANGE, 16));
        t.setMinWidth(dp(c, 32));
        t.setMinHeight(dp(c, 32));
        return t;
    }
}
