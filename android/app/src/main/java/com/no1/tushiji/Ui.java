package com.no1.tushiji;

import android.content.Context;
import android.graphics.Typeface;
import android.text.InputType;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;

/** 原生视图的小工具。风格见 taste/tushiji：暖白纸、墨线、毛边、文楷。 */
final class Ui {
    /* 随配色变化。默认是暖纸色。 */
    static int BG = 0xfff8f6f0;
    static int CARD = 0xfffffdf8;
    static int PANEL = 0xffefebe0;
    static int INK = 0xff242925;
    static int MUTED = 0xff6f7168;
    static int PRIMARY = 0xff24594c;
    static int PRIMARY_TEXT = 0xfffbf6e8;
    static String theme = "paper";

    /** 名称、底色、卡片、底板、墨色、次要文字、主按钮、主按钮文字。 */
    static final String[] THEMES = {"paper", "night", "forest"};
    static final String[] THEME_NAMES = {"暖纸", "夜空", "森林"};
    private static final int[][] PALETTES = {
        {0xfff8f6f0, 0xfffffdf8, 0xffefebe0, 0xff242925, 0xff6f7168, 0xff24594c, 0xfffbf6e8},
        {0xff192447, 0xff1f2b52, 0xff23315c, 0xfff1e9c6, 0xffaaa694, 0xfff1e9c6, 0xff192447},
        {0xff123f35, 0xff17483d, 0xff1d5345, 0xfff0e8c8, 0xffa8b8a2, 0xfff0e8c8, 0xff123f35},
    };

    static void theme(String name) {
        int index = 0;
        for (int i = 0; i < THEMES.length; i++) if (THEMES[i].equals(name)) index = i;
        theme = THEMES[index];
        int[] p = PALETTES[index];
        BG = p[0];
        CARD = p[1];
        PANEL = p[2];
        INK = p[3];
        MUTED = p[4];
        PRIMARY = p[5];
        PRIMARY_TEXT = p[6];
    }

    static boolean dark() {
        return !"paper".equals(theme);
    }

    /** 某套配色的底色和墨色，用于色卡。 */
    static int[] swatch(int index) {
        return new int[] {PALETTES[index][0], PALETTES[index][3]};
    }
    static final int PINE = 0xff24594c;
    static final int CLAY = 0xffb4533a;
    static final int OCHRE = 0xffe0a638;
    static final int BLUE = 0xff3d6f8e;
    static final int ROSE = 0xffdc8f83;
    static final int MOSS = 0xff86a05a;
    static final int PLUM = 0xff7d6290;
    static final int ON = 0xfffbf6e8;

    private static Typeface font;

    private Ui() {}

    static Typeface font(Context c) {
        if (font == null) {
            try {
                font = Typeface.createFromAsset(c.getAssets(), "font.ttf");
            } catch (RuntimeException e) {
                font = Typeface.SERIF;
            }
        }
        return font;
    }

    static int dp(Context c, int v) {
        return Math.round(v * c.getResources().getDisplayMetrics().density);
    }

    /** color 按比例盖在纸色上。 */
    static int tint(int color, float amount) {
        int out = 0xff000000;
        for (int shift = 0; shift <= 16; shift += 8) {
            int a = (BG >> shift) & 0xff;
            int b = (color >> shift) & 0xff;
            out |= Math.round(a + (b - a) * amount) << shift;
        }
        return out;
    }

    static Rough rough(Context c, int fill, int stroke, int radiusDp) {
        return new Rough(c.getResources().getDisplayMetrics().density, fill, stroke, radiusDp);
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

    static LinearLayout.LayoutParams weight(Context c, int rightDp) {
        LinearLayout.LayoutParams p = lp(0, LinearLayout.LayoutParams.WRAP_CONTENT);
        p.weight = 1;
        p.rightMargin = dp(c, rightDp);
        return p;
    }

    static TextView text(Context c, CharSequence s, int sp, int color, boolean bold) {
        TextView t = new TextView(c);
        t.setText(s);
        t.setTextSize(sp);
        t.setTextColor(color);
        t.setLineSpacing(0, 1.2f);
        t.setTypeface(font(c));
        t.getPaint().setFakeBoldText(bold);
        return t;
    }

    static TextView heading(Context c, CharSequence s) {
        return text(c, s, 18, INK, true);
    }

    static TextView note(Context c, CharSequence s) {
        return text(c, s, 14, MUTED, false);
    }

    /** 页面标题：大字加赭黄划线，右侧一行说明。 */
    static LinearLayout header(Context c, String title, CharSequence side) {
        LinearLayout l = row(c);
        l.setGravity(Gravity.BOTTOM);
        TextView t = text(c, title, 30, INK, true);
        t.setBackground(new Highlight(tint(OCHRE, 0.45f)));
        l.addView(t);
        TextView s = note(c, side);
        s.setGravity(Gravity.END);
        l.addView(s, weight(c, 0));
        return l;
    }

    /** 按下时缩小一点，松手弹回。 */
    static void pressable(View v) {
        v.setClickable(true);
        v.setFocusable(true);
        v.setOnTouchListener((view, e) -> {
            int action = e.getActionMasked();
            if (action == MotionEvent.ACTION_DOWN) {
                view.animate().scaleX(0.96f).scaleY(0.96f).setDuration(90).start();
            } else if (action == MotionEvent.ACTION_UP || action == MotionEvent.ACTION_CANCEL) {
                view.animate().scaleX(1f).scaleY(1f).setDuration(180).start();
            }
            return false;
        });
    }

    private static TextView button(Context c, String label, int sp, int fg, int bg, int stroke, int height,
                                   Runnable action) {
        TextView t = text(c, label, sp, fg, true);
        t.setGravity(Gravity.CENTER);
        t.setMinHeight(dp(c, height));
        t.setMinimumWidth(dp(c, 48));
        t.setPadding(dp(c, 14), dp(c, 6), dp(c, 14), dp(c, 6));
        t.setBackground(rough(c, bg, stroke, 3));
        pressable(t);
        t.setOnClickListener(v -> action.run());
        return t;
    }

    static TextView primary(Context c, String label, Runnable action) {
        return button(c, label, 18, PRIMARY_TEXT, PRIMARY, PRIMARY, 52, action);
    }

    static TextView secondary(Context c, String label, Runnable action) {
        return button(c, label, 15, INK, 0, INK, 48, action);
    }

    /** 带色调的小按钮，选中时实色。 */
    static TextView chip(Context c, String label, int color, boolean on, Runnable action) {
        TextView t = button(c, label, 14, on ? ON : INK, on ? color : tint(color, 0.2f), color, 44, action);
        t.setContentDescription(on ? label + "，已选中" : label);
        return t;
    }

    static void enabled(View v, boolean on) {
        v.setEnabled(on);
        v.setAlpha(on ? 1f : 0.4f);
    }

    static TextView tag(Context c, String status) {
        int color;
        switch (status) {
            case "visited": color = PINE; break;
            case "planned": color = OCHRE; break;
            case "candidate": color = PLUM; break;
            case "cancelled":
            case "skipped": color = MUTED; break;
            default: color = BLUE;
        }
        TextView t = text(c, Episode.statusLabel(status), 12, INK, false);
        t.setPadding(dp(c, 10), dp(c, 3), dp(c, 10), dp(c, 3));
        t.setBackground(rough(c, tint(color, 0.18f), color, 3));
        return t;
    }

    static TextView badge(Context c, String s, int color) {
        TextView t = text(c, s, 16, ON, true);
        t.setGravity(Gravity.CENTER);
        t.setBackground(rough(c, color, INK, 18));
        t.setMinWidth(dp(c, 36));
        t.setMinHeight(dp(c, 36));
        return t;
    }

    static LinearLayout card(Context c) {
        LinearLayout l = column(c);
        l.setPadding(dp(c, 16), dp(c, 14), dp(c, 16), dp(c, 14));
        l.setBackground(rough(c, CARD, INK, 3));
        return l;
    }

    /** 无描边的大圆角底板。 */
    static LinearLayout panel(Context c) {
        LinearLayout l = column(c);
        l.setPadding(dp(c, 18), dp(c, 16), dp(c, 18), dp(c, 18));
        l.setBackground(rough(c, PANEL, 0, 22));
        return l;
    }

    static EditText input(Context c, String hint, int lines) {
        EditText e = new EditText(c);
        e.setTypeface(font(c));
        e.setTextSize(16);
        e.setTextColor(INK);
        e.setHintTextColor(MUTED);
        e.setHint(hint);
        e.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_MULTI_LINE);
        e.setMinLines(lines);
        e.setGravity(Gravity.TOP);
        e.setBackground(rough(c, CARD, MUTED, 12));
        e.setPadding(dp(c, 14), dp(c, 12), dp(c, 14), dp(c, 12));
        return e;
    }
}
