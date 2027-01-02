package com.no1.tushiji;

import android.view.Gravity;
import android.view.View;
import android.view.animation.OvershootInterpolator;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.TextView;

/**
 * 点加号弹出的三个圆圈：随手记、聊聊、口袋。盖在页面上、底栏之上，
 * 底栏保持可点，加号变成 ✕ 再点一次收起。
 */
final class PlusMenu extends FrameLayout {
    private static final int[] KINDS = {TabIcon.NOTE, TabIcon.CHAT, TabIcon.POCKET};
    private static final String[] NAMES = {"随手记", "聊聊", "口袋"};
    private static final String[] HINTS = {"语音、相册、拍物件、粘链接", "和 AI 对话", "收下的素材"};
    /** 每个圆圈相对加号的水平偏移和离底栏的高度，单位 dp。聊聊在中间最高处。 */
    private static final int[][] SPOTS = {{-84, 8}, {0, 52}, {84, 8}};
    /** 菜单底边到加号中心的距离，圆圈从这里弹出。 */
    private static final int ORIGIN = 40;
    private static final int DISC = 50;

    private final MainActivity a;
    private final View dim;
    private final LinearLayout[] items = new LinearLayout[KINDS.length];
    private final TextView count;
    private boolean open;

    PlusMenu(MainActivity a) {
        super(a);
        this.a = a;
        dim = new View(a);
        dim.setBackgroundColor(Ui.SCRIM);
        dim.setContentDescription("收起菜单");
        dim.setOnClickListener(v -> a.closePlus());
        addView(dim, new LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.MATCH_PARENT));

        TextView badge = null;
        for (int i = 0; i < KINDS.length; i++) {
            final int index = i;
            LinearLayout item = Ui.column(a);
            item.setGravity(Gravity.CENTER_HORIZONTAL);
            FrameLayout disc = new FrameLayout(a);
            disc.setBackground(Ui.rough(a, Ui.CARD, Ui.INK, DISC / 2));
            TabIcon icon = new TabIcon(a, KINDS[i]);
            icon.setSelected(true);
            disc.addView(icon, new LayoutParams(Ui.dp(a, 28), Ui.dp(a, 28), Gravity.CENTER));
            if (KINDS[i] == TabIcon.POCKET) {
                badge = Ui.text(a, "", 11, Ui.INK, true);
                badge.setGravity(Gravity.CENTER);
                badge.setIncludeFontPadding(false);
                badge.setMinWidth(Ui.dp(a, 20));
                badge.setMinHeight(Ui.dp(a, 20));
                badge.setPadding(Ui.dp(a, 4), 0, Ui.dp(a, 4), 0);
                badge.setBackground(Ui.rough(a, Ui.OCHRE, Ui.INK, 10));
                disc.addView(badge, new LayoutParams(LayoutParams.WRAP_CONTENT, LayoutParams.WRAP_CONTENT,
                    Gravity.TOP | Gravity.END));
            }
            item.addView(disc, Ui.lp(Ui.dp(a, DISC), Ui.dp(a, DISC)));
            TextView label = Ui.text(a, NAMES[i], 13, Ui.INK, true);
            label.setGravity(Gravity.CENTER);
            label.setPadding(Ui.dp(a, 8), Ui.dp(a, 1), Ui.dp(a, 8), Ui.dp(a, 2));
            label.setBackground(Ui.rough(a, Ui.CARD, 0, 8));
            LinearLayout.LayoutParams lp = Ui.lp(LinearLayout.LayoutParams.WRAP_CONTENT,
                LinearLayout.LayoutParams.WRAP_CONTENT);
            lp.topMargin = Ui.dp(a, 6);
            item.addView(label, lp);
            item.setContentDescription(NAMES[i] + "，" + HINTS[i]);
            Ui.pressable(item);
            item.setOnClickListener(v -> pick(index));
            LayoutParams p = new LayoutParams(LayoutParams.WRAP_CONTENT, LayoutParams.WRAP_CONTENT,
                Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL);
            p.bottomMargin = Ui.dp(a, SPOTS[i][1]);
            addView(item, p);
            items[i] = item;
        }
        count = badge;
        setVisibility(GONE);
    }

    boolean isOpen() {
        return open;
    }

    private void pick(int index) {
        if (index == 0) a.openCapture();
        else if (index == 1) a.openChat();
        else a.openPocket();
    }

    void open() {
        if (open) return;
        open = true;
        int n = a.store.items().size();
        count.setText(n > 99 ? "99+" : String.valueOf(n));
        count.setVisibility(n == 0 ? GONE : VISIBLE);
        setVisibility(VISIBLE);
        dim.animate().cancel();
        dim.setAlpha(0);
        dim.animate().alpha(1).setDuration(200).start();
        for (int i = 0; i < items.length; i++) {
            View v = items[i];
            v.animate().cancel();
            v.setTranslationX(0);
            v.setTranslationY(Ui.dp(a, SPOTS[i][1] + ORIGIN));
            v.setScaleX(0.2f);
            v.setScaleY(0.2f);
            v.setAlpha(0);
            v.animate().translationX(Ui.dp(a, SPOTS[i][0])).translationY(0).scaleX(1).scaleY(1).alpha(1)
                .setStartDelay(i * 40L).setDuration(300).setInterpolator(new OvershootInterpolator(1.3f)).start();
        }
    }

    void close() {
        if (!open) return;
        open = false;
        dim.animate().cancel();
        dim.animate().alpha(0).setDuration(160).start();
        for (int i = 0; i < items.length; i++) {
            View v = items[i];
            v.animate().cancel();
            v.animate().translationX(0).translationY(Ui.dp(a, SPOTS[i][1] + ORIGIN)).scaleX(0.2f).scaleY(0.2f)
                .alpha(0).setStartDelay(0).setDuration(160).setInterpolator(null).start();
        }
        postDelayed(() -> {
            if (!open) setVisibility(GONE);
        }, 170);
    }
}
