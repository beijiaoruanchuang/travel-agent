package com.no1.tushiji;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewConfiguration;
import android.view.animation.PathInterpolator;
import android.widget.ScrollView;

/** 页面滚动：两端带 iOS 式回弹，顶部下拉过阈值后同步。 */
final class PullScroll extends ScrollView {
    private final Runnable onRefresh;
    private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private float lastY;
    private float pulled;
    private float downX;
    private float downY;

    PullScroll(Context c, Runnable onRefresh) {
        super(c);
        this.onRefresh = onRefresh;
        setOverScrollMode(OVER_SCROLL_NEVER);
        setFillViewport(true);
        paint.setTextSize(Ui.dp(c, 13));
        paint.setTextAlign(Paint.Align.CENTER);
        paint.setTypeface(Ui.font(c));
        paint.setColor(Ui.MUTED);
        setWillNotDraw(false);
    }

    private float threshold() {
        return Ui.dp(getContext(), 72);
    }

    @Override public boolean dispatchTouchEvent(MotionEvent e) {
        View child = getChildAt(0);
        if (child == null) return super.dispatchTouchEvent(e);
        int action = e.getActionMasked();
        if (action == MotionEvent.ACTION_DOWN) {
            lastY = e.getRawY();
            downX = e.getRawX();
            downY = lastY;
            pulled = 0;
            child.animate().cancel();
        } else if (action == MotionEvent.ACTION_MOVE) {
            float dy = e.getRawY() - lastY;
            lastY = e.getRawY();
            boolean atTop = !canScrollVertically(-1);
            boolean atBottom = !canScrollVertically(1);
            // 超过系统滑动阈值且以纵向为主才算拉动，避免吞掉轻微抖动的点击。
            float total = Math.abs(e.getRawY() - downY);
            boolean drag = total > ViewConfiguration.get(getContext()).getScaledTouchSlop()
                && total > Math.abs(e.getRawX() - downX);
            if (pulled != 0 || (drag && ((atTop && dy > 0) || (atBottom && dy < 0)))) {
                float next = pulled + dy;
                if (pulled != 0 && next * pulled <= 0) next = 0;
                if (pulled == 0 && next != 0) {
                    // 开始过界时取消子视图的点击。
                    MotionEvent cancel = MotionEvent.obtain(e);
                    cancel.setAction(MotionEvent.ACTION_CANCEL);
                    super.dispatchTouchEvent(cancel);
                    cancel.recycle();
                }
                pulled = next;
                child.setTranslationY(pulled * 0.45f);
                invalidate();
                return true;
            }
        } else if (action == MotionEvent.ACTION_UP || action == MotionEvent.ACTION_CANCEL) {
            if (pulled != 0) {
                boolean refresh = action == MotionEvent.ACTION_UP && pulled * 0.45f > threshold();
                pulled = 0;
                child.animate().translationY(0).setDuration(420)
                    .setInterpolator(new PathInterpolator(0.32f, 0.72f, 0f, 1f))
                    .setUpdateListener(a -> invalidate()).start();
                if (refresh) onRefresh.run();
                return true;
            }
        }
        return super.dispatchTouchEvent(e);
    }

    @Override public void draw(Canvas c) {
        super.draw(c);
        View child = getChildAt(0);
        if (child != null && child.getTranslationY() > 24) {
            String hint = child.getTranslationY() > threshold() ? "松开同步" : "下拉同步";
            c.drawText(hint, getWidth() / 2f, getScrollY() + child.getTranslationY() * 0.6f, paint);
        }
    }
}
