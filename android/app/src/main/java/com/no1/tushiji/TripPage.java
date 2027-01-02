package com.no1.tushiji;

import android.content.ClipData;
import android.content.ClipDescription;
import android.content.Context;
import android.view.DragEvent;
import android.view.View;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.util.ArrayList;
import java.util.List;

/** 旅程：地图（C 的交互地图）、行程单、两日行程。 */
final class TripPage {
    private static final String DRAG_LABEL = "tushiji-stop";
    private static final String[] MODES = {"地图", "行程单", "两日"};
    private static final int[] COLORS = {Ui.BLUE, Ui.PINE, Ui.CLAY};

    private final MainActivity a;
    private final LinearLayout root;
    private final LinearLayout bar;
    private final FrameLayout body;
    private final DaysPage days;
    private MapPage map;
    private int mode;

    TripPage(MainActivity a) {
        this.a = a;
        root = Ui.column(a);
        bar = Ui.row(a);
        bar.setPadding(Ui.dp(a, 16), Ui.dp(a, 8), Ui.dp(a, 16), Ui.dp(a, 6));
        root.addView(bar);
        body = new FrameLayout(a);
        root.addView(body, new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, 0, 1));
        days = new DaysPage(a);
    }

    View view() {
        return root;
    }

    void destroy() {
        if (map != null) map.destroy();
    }

    void render() {
        bar.removeAllViews();
        for (int i = 0; i < MODES.length; i++) {
            final int index = i;
            bar.addView(Ui.chip(a, MODES[i], COLORS[i], mode == i, () -> {
                mode = index;
                render();
                if (index == 2) days.load();
            }), Ui.weight(a, i == MODES.length - 1 ? 0 : 8));
        }
        if (mode == 0) {
            if (map == null) map = new MapPage(a);
            map.load(a.fromBridge ? Bridge.base : null);
            if (body.getChildAt(0) != map.view()) {
                body.removeAllViews();
                body.addView(map.view());
            }
            return;
        }
        LinearLayout page = mode == 1 ? itinerary() : days.build();
        int pad = Ui.dp(a, 18);
        page.setPadding(pad, pad / 2, pad, pad);
        View old = body.getChildAt(0);
        int y = old instanceof PullScroll && Integer.valueOf(mode).equals(old.getTag()) ? old.getScrollY() : 0;
        PullScroll scroll = new PullScroll(a, () -> {
            a.sync(true);
            if (mode == 2) days.load();
        });
        scroll.setTag(mode);
        scroll.addView(page);
        body.removeAllViews();
        body.addView(scroll);
        scroll.post(() -> scroll.scrollTo(0, y));
    }

    private LinearLayout itinerary() {
        Context c = a;
        LinearLayout page = Ui.column(c);
        if (a.trip == null) {
            page.addView(Ui.header(c, "行程单", ""));
            page.addView(Ui.note(c, a.tripNote), Ui.wrapWidth(c, 12, 0));
            return page;
        }
        page.addView(Ui.header(c, "行程单", (a.fromBridge ? "记忆服务 · " : "样例 · ") + a.trip.city));
        page.addView(Ui.note(c, "长按拖动排序。锁定的站点位置不变，跳过只影响行程。"), Ui.wrapWidth(c, 8, 8));
        TextView undo = Ui.chip(c, "撤销", Ui.PINE, false, () -> {
            if (a.plan.undo()) {
                a.savePlan();
                a.refresh();
            }
        });
        Ui.enabled(undo, a.plan.canUndo());
        page.addView(undo, Ui.lp(LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT));
        List<Itinerary.Stop> stops = a.plan.stops();
        for (int i = 0; i < stops.size(); i++) page.addView(stopRow(stops.get(i), i), Ui.wrapWidth(c, 10, 0));
        return page;
    }

    private View stopRow(Itinerary.Stop stop, int index) {
        Context c = a;
        Episode e = stop.episode;
        LinearLayout row = Ui.card(c);
        row.setAlpha(stop.skipped ? 0.55f : 1f);

        LinearLayout head = Ui.row(c);
        int[] badges = {Ui.PINE, Ui.CLAY, Ui.BLUE, Ui.PLUM};
        head.addView(Ui.badge(c, String.valueOf(index + 1), badges[index % badges.length]));
        TextView place = Ui.heading(c, e.place);
        if (stop.skipped) place.setPaintFlags(place.getPaintFlags() | android.graphics.Paint.STRIKE_THRU_TEXT_FLAG);
        LinearLayout.LayoutParams pp = Ui.weight(c, 8);
        pp.leftMargin = Ui.dp(c, 12);
        head.addView(place, pp);
        head.addView(Ui.tag(c, e.status));
        row.addView(head);

        List<Long> linked = a.store.linkedItemIds(e.id);
        String info = "证据：" + e.assetId;
        if (!linked.isEmpty()) info += " · 另关联 " + linked.size() + " 张照片";
        if (stop.locked) info += " · 已锁定";
        if (stop.skipped) info += " · 已跳过";
        row.addView(Ui.note(c, info), Ui.wrapWidth(c, 6, 8));

        LinearLayout actions = Ui.row(c);
        TextView up = Ui.chip(c, "↑", Ui.BLUE, false, () -> move(index, index - 1));
        up.setContentDescription("上移 " + e.place);
        TextView down = Ui.chip(c, "↓", Ui.BLUE, false, () -> move(index, index + 1));
        down.setContentDescription("下移 " + e.place);
        actions.addView(up, Ui.weight(c, 6));
        actions.addView(down, Ui.weight(c, 6));
        actions.addView(Ui.chip(c, stop.locked ? "解锁" : "锁定", Ui.PLUM, stop.locked, () -> {
            if (!a.plan.toggleLock(index)) a.toast("已跳过的站点不能锁定");
            a.savePlan();
            a.refresh();
        }), Ui.weight(c, 6));
        actions.addView(Ui.chip(c, stop.skipped ? "恢复" : "跳过", Ui.CLAY, stop.skipped, () -> {
            if (!a.plan.toggleSkip(index)) a.toast("先解锁再跳过");
            a.savePlan();
            a.refresh();
        }), Ui.weight(c, 0));
        row.addView(actions);
        setupDrag(row, index);
        return row;
    }

    private void move(int from, int to) {
        if (!a.plan.move(from, to)) {
            a.toast("这个位置不能移动，锁定的站点会保持原位");
            return;
        }
        a.savePlan();
        a.refresh();
    }

    private void setupDrag(View row, int index) {
        row.setOnLongClickListener(v -> {
            ClipData clip = ClipData.newPlainText(DRAG_LABEL, String.valueOf(index));
            return v.startDragAndDrop(clip, new View.DragShadowBuilder(v), null, 0);
        });
        row.setOnDragListener((v, event) -> {
            ClipDescription d = event.getClipDescription();
            boolean ours = d != null && DRAG_LABEL.equals(d.getLabel());
            switch (event.getAction()) {
                case DragEvent.ACTION_DRAG_STARTED:
                    return ours;
                case DragEvent.ACTION_DRAG_ENTERED:
                    v.setBackground(Ui.rough(a, Ui.tint(Ui.OCHRE, 0.25f), Ui.CLAY, 3));
                    return true;
                case DragEvent.ACTION_DRAG_EXITED:
                case DragEvent.ACTION_DRAG_ENDED:
                    v.setBackground(Ui.rough(a, Ui.CARD, Ui.INK, 3));
                    return true;
                case DragEvent.ACTION_DROP:
                    try {
                        move(Integer.parseInt(event.getClipData().getItemAt(0).getText().toString()), index);
                    } catch (RuntimeException ignored) {
                        a.refresh();
                    }
                    return true;
                default:
                    return true;
            }
        });
    }

    /** 给一段经历关联收件箱里的照片。 */
    static void linkSheet(MainActivity a, Episode e) {
        List<InboxStore.Item> images = a.store.images();
        if (images.isEmpty()) {
            a.toast("收件箱里还没有照片，先去拾取");
            return;
        }
        List<Long> chosen = new ArrayList<>(a.store.linkedItemIds(e.id));
        a.openSheet("关联到「" + e.place + "」", () -> {
            LinearLayout box = Ui.column(a);
            for (int i = 0; i < images.size(); i++) {
                InboxStore.Item it = images.get(i);
                boolean on = chosen.contains(it.id);
                String name = (on ? "✓ " : "") + "照片 " + (i + 1) + " · "
                    + (it.takenAt == null ? "时间未知" : it.takenAt);
                box.addView(Ui.chip(a, name, Ui.MOSS, on, () -> {
                    if (!chosen.remove(it.id)) chosen.add(it.id);
                    a.refresh();
                }), Ui.wrapWidth(a, 0, 8));
            }
            box.addView(Ui.primary(a, "保存", () -> {
                a.store.setLinks(e.id, chosen);
                a.closeSheet();
                a.refresh();
            }), Ui.wrapWidth(a, 12, 0));
            return box;
        }, true);
    }
}
