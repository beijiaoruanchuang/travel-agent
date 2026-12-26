package com.no1.tushiji;

import android.app.AlertDialog;
import android.content.ClipData;
import android.content.ClipDescription;
import android.content.Context;
import android.view.DragEvent;
import android.view.View;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.util.ArrayList;
import java.util.List;

/** 旅程：可长按拖动的行程单，支持上移下移、锁定、跳过、撤销，以及给经历关联照片。 */
final class TripPage {
    private static final String DRAG_LABEL = "tushiji-stop";

    private TripPage() {}

    static View build(MainActivity a) {
        Context c = a;
        LinearLayout page = Ui.column(c);
        page.addView(Ui.label(c, "TRIP OVERVIEW"));
        if (a.trip == null) {
            page.addView(Ui.title(c, "还没有旅程"), Ui.wrapWidth(c, 4, 4));
            page.addView(Ui.note(c, a.tripNote));
            return page;
        }
        LinearLayout hero = Ui.hero(c);
        hero.addView(Ui.text(c, "旅程样例", 13, 0xb3ffffff, false));
        hero.addView(Ui.text(c, a.trip.city, 34, Ui.WHITE, true), Ui.wrapWidth(c, 2, 4));
        hero.addView(Ui.text(c, a.plan.stops().size() + " 站。长按一行拖动排序，锁定的站点位置不变，跳过只影响行程，不改变经历状态。",
            13, 0xccffffff, false));
        page.addView(hero, Ui.wrapWidth(c, 12, 0));

        LinearLayout bar = Ui.row(c);
        TextView undo = Ui.small(c, "撤销", false, () -> {
            if (a.plan.undo()) {
                a.savePlan();
                a.refresh();
            }
        });
        undo.setEnabled(a.plan.canUndo());
        undo.setAlpha(a.plan.canUndo() ? 1f : 0.4f);
        bar.addView(undo);
        page.addView(bar, Ui.wrapWidth(c, 12, 4));

        List<Itinerary.Stop> stops = a.plan.stops();
        for (int i = 0; i < stops.size(); i++) {
            page.addView(stopRow(a, stops.get(i), i, stops.size()), Ui.wrapWidth(c, 0, 10));
        }
        return page;
    }

    private static View stopRow(MainActivity a, Itinerary.Stop stop, int index, int count) {
        Context c = a;
        Episode e = stop.episode;
        LinearLayout row = Ui.card(c);
        row.setAlpha(stop.skipped ? 0.55f : 1f);

        LinearLayout head = Ui.row(c);
        head.addView(Ui.badge(c, String.valueOf(index + 1)));
        TextView place = Ui.heading(c, e.place);
        if (stop.skipped) place.setPaintFlags(place.getPaintFlags() | android.graphics.Paint.STRIKE_THRU_TEXT_FLAG);
        LinearLayout.LayoutParams pp = new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1);
        pp.leftMargin = Ui.dp(c, 12);
        pp.rightMargin = Ui.dp(c, 8);
        head.addView(place, pp);
        head.addView(Ui.chip(c, e.status));
        row.addView(head);

        List<Long> linked = a.store.linkedItemIds(e.id);
        String evidence = "证据：" + e.assetId + "（样例素材）";
        if (!linked.isEmpty()) evidence += "，另关联 " + linked.size() + " 张照片";
        LinearLayout.LayoutParams ev = Ui.wrapWidth(c, 4, 0);
        ev.leftMargin = Ui.dp(c, 44);
        row.addView(Ui.note(c, evidence + (stop.locked ? "　已锁定" : "") + (stop.skipped ? "　已跳过" : "")), ev);

        LinearLayout actions = Ui.row(c);
        actions.addView(Ui.circle(c, "↑", "上移", () -> move(a, index, index - 1)), gap(c));
        actions.addView(Ui.circle(c, "↓", "下移", () -> move(a, index, index + 1)), gap(c));
        actions.addView(Ui.tinted(c, stop.locked ? "解锁" : "锁定", Ui.FG_PURPLE, Ui.TINT_PURPLE, stop.locked, () -> {
            if (!a.plan.toggleLock(index)) a.toast("已跳过的站点不能锁定");
            a.savePlan();
            a.refresh();
        }), gap(c));
        actions.addView(Ui.tinted(c, stop.skipped ? "恢复" : "跳过", Ui.FG_ORANGE, Ui.TINT_ORANGE, stop.skipped, () -> {
            if (!a.plan.toggleSkip(index)) a.toast("先解锁再跳过");
            a.savePlan();
            a.refresh();
        }), gap(c));
        actions.addView(Ui.tinted(c, "关联照片", Ui.FG_GREEN, Ui.TINT_GREEN, false, () -> linkDialog(a, e)), gap(c));
        android.widget.HorizontalScrollView hs = new android.widget.HorizontalScrollView(c);
        hs.setHorizontalScrollBarEnabled(false);
        hs.addView(actions);
        row.addView(hs, Ui.wrapWidth(c, 8, 0));

        setupDrag(a, row, index);
        return row;
    }

    private static LinearLayout.LayoutParams gap(Context c) {
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        p.rightMargin = Ui.dp(c, 8);
        return p;
    }

    private static void move(MainActivity a, int from, int to) {
        if (!a.plan.move(from, to)) {
            a.toast("这个位置不能移动，锁定的站点会保持原位");
            return;
        }
        a.savePlan();
        a.refresh();
    }

    private static void setupDrag(MainActivity a, View row, int index) {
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
                    v.setBackground(Ui.outline(a, Ui.PAPER, Ui.CORAL, 22));
                    return true;
                case DragEvent.ACTION_DRAG_EXITED:
                case DragEvent.ACTION_DRAG_ENDED:
                    v.setBackground(Ui.fill(a, Ui.WHITE, 22));
                    return true;
                case DragEvent.ACTION_DROP:
                    try {
                        int from = Integer.parseInt(event.getClipData().getItemAt(0).getText().toString());
                        move(a, from, index);
                    } catch (RuntimeException ignored) {
                        a.refresh();
                    }
                    return true;
                default:
                    return true;
            }
        });
    }

    private static void linkDialog(MainActivity a, Episode e) {
        List<InboxStore.Item> images = a.store.images();
        if (images.isEmpty()) {
            a.toast("收件箱里还没有照片，先去拾取");
            return;
        }
        List<Long> linked = a.store.linkedItemIds(e.id);
        CharSequence[] names = new CharSequence[images.size()];
        boolean[] checked = new boolean[images.size()];
        for (int i = 0; i < images.size(); i++) {
            InboxStore.Item it = images.get(i);
            names[i] = "照片 " + (i + 1) + "　" + (it.takenAt == null ? "时间未知" : it.takenAt);
            checked[i] = linked.contains(it.id);
        }
        new AlertDialog.Builder(a)
            .setTitle("关联到「" + e.place + "」")
            .setMultiChoiceItems(names, checked, (d, which, on) -> checked[which] = on)
            .setNegativeButton("取消", null)
            .setPositiveButton("保存", (d, w) -> {
                List<Long> ids = new ArrayList<>();
                for (int i = 0; i < checked.length; i++) if (checked[i]) ids.add(images.get(i).id);
                a.store.setLinks(e.id, ids);
                a.refresh();
            })
            .show();
    }
}
