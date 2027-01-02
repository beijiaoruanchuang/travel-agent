package com.no1.tushiji;

import android.content.Context;
import android.view.MotionEvent;
import android.view.VelocityTracker;
import android.view.View;
import android.view.ViewConfiguration;
import android.view.animation.PathInterpolator;
import android.view.inputmethod.InputMethodManager;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

/**
 * 底部上拉面板：半屏打开，上拉到接近全屏，下拉或点遮罩关闭。
 * 面板未到顶时拖动整个面板；到顶后先滚动内容，内容回到顶部再下拉才收起。
 */
final class Sheet extends FrameLayout {
    private final View dim;
    private final LinearLayout panel;
    private final ScrollView scroll;
    private final TextView title;
    private final int slop;
    private VelocityTracker tracker;
    private float downX;
    private float downY;
    private float base;
    private float half;
    private boolean dragging;
    private boolean full;
    private boolean closing;

    Sheet(Context c) {
        super(c);
        slop = ViewConfiguration.get(c).getScaledTouchSlop();
        dim = new View(c);
        dim.setBackgroundColor(Ui.SCRIM);
        dim.setContentDescription("关闭面板");
        dim.setOnClickListener(v -> dismiss());
        addView(dim);

        panel = Ui.column(c);
        panel.setBackground(Ui.rough(c, Ui.BG, Ui.INK, 26).sheet());
        panel.setClickable(true);
        View grab = new View(c);
        grab.setBackground(Ui.rough(c, Ui.tint(Ui.MUTED, 0.6f), 0, 4));
        LinearLayout.LayoutParams g = Ui.lp(Ui.dp(c, 44), Ui.dp(c, 9));
        g.gravity = android.view.Gravity.CENTER_HORIZONTAL;
        g.topMargin = Ui.dp(c, 8);
        panel.addView(grab, g);
        title = Ui.text(c, "", 22, Ui.INK, true);
        title.setPadding(Ui.dp(c, 22), Ui.dp(c, 8), Ui.dp(c, 22), Ui.dp(c, 4));
        panel.addView(title);
        scroll = new ScrollView(c);
        scroll.setOverScrollMode(OVER_SCROLL_NEVER);
        panel.addView(scroll, Ui.lp(LayoutParams.MATCH_PARENT, 0));
        ((LinearLayout.LayoutParams) scroll.getLayoutParams()).weight = 1;
        LayoutParams p = new LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.MATCH_PARENT);
        p.topMargin = Ui.dp(c, 24);
        addView(panel, p);
        setVisibility(GONE);
    }

    boolean isOpen() {
        return getVisibility() == VISIBLE && !closing;
    }

    /** 打开或原地更新内容。 */
    void show(String heading, View content, boolean startFull) {
        boolean wasOpen = isOpen();
        title.setText(heading);
        int pad = Ui.dp(getContext(), 20);
        content.setPadding(pad, pad / 2, pad, pad * 2);
        int y = scroll.getScrollY();
        scroll.removeAllViews();
        scroll.addView(content);
        if (wasOpen) {
            scroll.post(() -> scroll.scrollTo(0, y));
            return;
        }
        full = startFull;
        closing = false;
        panel.animate().cancel();
        setVisibility(VISIBLE);
        dim.setAlpha(0);
        panel.setTranslationY(getResources().getDisplayMetrics().heightPixels);
        post(() -> {
            half = panel.getHeight() * 0.38f;
            animateTo(full ? 0 : half);
        });
    }

    void dismiss() {
        if (!isOpen()) return;
        InputMethodManager ime = (InputMethodManager) getContext().getSystemService(Context.INPUT_METHOD_SERVICE);
        ime.hideSoftInputFromWindow(getWindowToken(), 0);
        animateTo(panel.getHeight());
    }

    private void animateTo(float target) {
        closing = target >= panel.getHeight();
        final boolean hide = closing;
        dim.animate().alpha(closing ? 0 : 1).setDuration(300).start();
        panel.animate().translationY(target).setDuration(420)
            .setInterpolator(new PathInterpolator(0.32f, 0.72f, 0f, 1f))
            .withEndAction(() -> {
                if (hide) {
                    closing = false;
                    setVisibility(GONE);
                    scroll.removeAllViews();
                }
            }).start();
        // 半屏时内容底部会在屏幕外，加内边距保证能滚到。
        scroll.setPadding(0, 0, 0, closing ? 0 : (int) target);
    }

    @Override public boolean onInterceptTouchEvent(MotionEvent e) {
        if (e.getActionMasked() == MotionEvent.ACTION_DOWN) {
            downX = e.getX();
            downY = e.getY();
            base = panel.getTranslationY();
            dragging = false;
            if (tracker != null) tracker.recycle();
            tracker = VelocityTracker.obtain();
            track(e);
        } else if (e.getActionMasked() == MotionEvent.ACTION_MOVE && tracker != null) {
            track(e);
            float dy = e.getY() - downY;
            boolean onPanel = downY > panel.getY();
            boolean vertical = Math.abs(dy) > slop && Math.abs(dy) > Math.abs(e.getX() - downX);
            if (onPanel && vertical && (base > 1 || (dy > 0 && !scroll.canScrollVertically(-1)))) {
                dragging = true;
                downY = e.getY();
                panel.animate().cancel();
                return true;
            }
        }
        return false;
    }

    @Override public boolean onTouchEvent(MotionEvent e) {
        if (tracker == null) return true;
        track(e);
        int action = e.getActionMasked();
        float dy = e.getY() - downY;
        if (action == MotionEvent.ACTION_MOVE) {
            if (!dragging && downY > panel.getY() && Math.abs(dy) > slop) dragging = true;
            if (dragging) {
                float t = Detents.rubber(base + dy, 0, panel.getHeight());
                panel.setTranslationY(t);
            }
        } else if ((action == MotionEvent.ACTION_UP || action == MotionEvent.ACTION_CANCEL) && dragging) {
            dragging = false;
            tracker.computeCurrentVelocity(1);
            float target = Detents.settle(panel.getTranslationY(), tracker.getYVelocity(), 0, half, panel.getHeight());
            animateTo(target);
        }
        return true;
    }

    private void track(MotionEvent e) {
        MotionEvent raw = MotionEvent.obtain(e);
        tracker.addMovement(raw);
        raw.recycle();
    }
}
