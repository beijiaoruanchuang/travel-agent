package com.no1.tushiji;

import android.content.Context;
import android.view.View;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;

import org.json.JSONObject;

import java.util.List;

/**
 * 记忆：经历列表和「关于我的理解」。页面不判断是否到访。
 * 确认和纠正先记在本机，连上记忆服务后按序提交。
 */
final class MemoryPage {
    private static final String[] FILTERS = {"全部", "已到访", "计划中", "灵感"};
    private static final int[] COLORS = {Ui.BLUE, Ui.MOSS, Ui.OCHRE, Ui.ROSE};
    private static final int[] ROWS = {Ui.ROSE, Ui.MOSS, Ui.BLUE, Ui.PLUM};
    private static int filter;

    private MemoryPage() {}

    static LinearLayout build(MainActivity a) {
        Context c = a;
        LinearLayout page = Ui.column(c);
        int count = a.trip == null ? 0 : a.trip.episodes.size();
        page.addView(Ui.header(c, "记忆", count + " 段经历"));

        LinearLayout chips = Ui.row(c);
        for (int i = 0; i < FILTERS.length; i++) {
            final int index = i;
            chips.addView(Ui.chip(c, FILTERS[i], COLORS[i], filter == i, () -> {
                filter = index;
                a.refresh();
            }), Ui.weight(c, i == FILTERS.length - 1 ? 0 : 8));
        }
        page.addView(chips, Ui.wrapWidth(c, 14, 4));

        List<InboxStore.Command> commands = a.store.commands();
        if (!commands.isEmpty()) {
            LinearLayout bar = Ui.row(c);
            bar.addView(Ui.note(c, "待提交 " + commands.size() + " 条，连上电脑后处理"), Ui.weight(c, 8));
            bar.addView(Ui.chip(c, "撤销上一条", Ui.CLAY, false, () -> {
                if (a.store.undoLastCommand()) a.refresh();
            }));
            page.addView(bar, Ui.wrapWidth(c, 8, 0));
        }

        if (filter == 3) {
            int shown = 0;
            for (InboxStore.Item item : a.store.items()) {
                if (item.isImage()) continue;
                LinearLayout card = Ui.card(c);
                card.addView(Ui.text(c, item.body, 16, Ui.INK, false));
                card.addView(Ui.note(c, "灵感 · 还没去"), Ui.wrapWidth(c, 4, 0));
                page.addView(card, Ui.wrapWidth(c, 10, 0));
                shown++;
            }
            if (shown == 0) page.addView(Ui.note(c, "还没有收下的话。"), Ui.wrapWidth(c, 12, 0));
        } else if (a.trip == null) {
            page.addView(Ui.note(c, a.tripNote), Ui.wrapWidth(c, 12, 0));
        } else {
            for (int i = 0; i < a.trip.episodes.size(); i++) {
                Episode e = a.trip.episodes.get(i);
                if (filter == 1 && !e.visited() || filter == 2 && !"planned".equals(e.status)) continue;
                page.addView(row(a, e, i, commands), Ui.wrapWidth(c, 10, 0));
            }
        }
        page.addView(understanding(a), Ui.wrapWidth(c, 18, 0));
        return page;
    }

    /** 样例经历的北京实拍配图，只在调试包里有。出处见 test-fixtures/photos/CREDITS.md。 */
    private static final String[][] SAMPLES = {
        {"湖边书屋", "photos/lakeside-bookshop.jpg", "北京后海 · Hermann Luyken · CC0 · Wikimedia Commons"},
        {"桥头茶室", "photos/bridge-teahouse.jpg", "北京银锭桥 · MarcBogonovich · CC BY-SA 4.0 · Wikimedia Commons"},
        {"运河步道", "photos/canal-walk.jpg", "北京通惠河 · EditQ · CC BY-SA 4.0 · Wikimedia Commons"},
    };

    private static String[] sample(Context c, Episode e) {
        for (String[] s : SAMPLES) if (s[0].equals(e.place) && Thumbs.hasAsset(c, s[1])) return s;
        return null;
    }

    /**
     * 样例经历固定用北京实拍配图，即使关联了自己的照片也不替换（照片仍保留在关联里，小册照用）。
     * 其他经历有关联照片就用照片，否则画一张占位。
     */
    static View picture(MainActivity a, Episode e, int seed) {
        FrameLayout frame = new FrameLayout(a);
        String[] stock = sample(a, e);
        List<Long> linked = a.store.linkedItemIds(e.id);
        InboxStore.Item item = stock != null || linked.isEmpty() ? null : a.store.item(linked.get(0));
        if (item == null && stock == null) {
            frame.addView(new Art(a, Art.HILL, seed));
        } else {
            ImageView iv = new ImageView(a);
            iv.setScaleType(ImageView.ScaleType.CENTER_CROP);
            frame.addView(iv);
            if (item != null) {
                iv.setContentDescription("关联照片");
                Thumbs.load(a, item, iv, Ui.dp(a, 320), null);
            } else {
                iv.setContentDescription(e.place + "样例照片");
                Thumbs.asset(a, stock[1], iv, Ui.dp(a, 320));
            }
        }
        return frame;
    }

    private static View row(MainActivity a, Episode e, int index, List<InboxStore.Command> commands) {
        Context c = a;
        LinearLayout card = Ui.card(c);
        card.setBackground(Ui.rough(c, Ui.CARD, Ui.INK, 3).accent(ROWS[index % ROWS.length]));
        card.setOrientation(LinearLayout.HORIZONTAL);
        card.setGravity(android.view.Gravity.CENTER_VERTICAL);
        card.addView(picture(a, e, index), Ui.lp(Ui.dp(c, 64), Ui.dp(c, 56)));
        LinearLayout text = Ui.column(c);
        text.addView(Ui.heading(c, e.place));
        boolean waiting = false;
        for (InboxStore.Command m : commands) waiting |= m.target.equals(e.id);
        text.addView(Ui.note(c, waiting ? "有待提交的修改" : e.visited() ? "已确认到访" : "尚未确认到访"));
        LinearLayout.LayoutParams p = Ui.weight(c, 8);
        p.leftMargin = Ui.dp(c, 12);
        card.addView(text, p);
        card.addView(Ui.tag(c, e.status));
        Ui.pressable(card);
        card.setOnClickListener(v -> detail(a, e.id, index));
        return card;
    }

    private static InboxStore.Command find(List<InboxStore.Command> all, String target, String... types) {
        InboxStore.Command found = null;
        for (InboxStore.Command m : all) {
            if (!m.target.equals(target)) continue;
            for (String t : types) if (t.equals(m.type)) found = m;
        }
        return found;
    }

    private static void detail(MainActivity a, String id, int index) {
        a.openSheet("这段经历", () -> {
            Context c = a;
            LinearLayout box = Ui.column(c);
            Episode e = null;
            if (a.trip != null) for (Episode x : a.trip.episodes) if (x.id.equals(id)) e = x;
            if (e == null) {
                box.addView(Ui.note(c, "这段经历已经不在了。"));
                return box;
            }
            final Episode episode = e;
            box.addView(picture(a, e, index), Ui.lp(LinearLayout.LayoutParams.MATCH_PARENT, Ui.dp(c, 180)));
            String[] stock = sample(c, e);
            if (stock != null) box.addView(Ui.text(c, "配图：" + stock[2], 11, Ui.MUTED, false), Ui.wrapWidth(c, 4, 0));
            LinearLayout head = Ui.row(c);
            head.addView(Ui.text(c, e.place, 24, Ui.INK, true), Ui.weight(c, 8));
            head.addView(Ui.tag(c, e.status));
            box.addView(head, Ui.wrapWidth(c, 12, 4));
            box.addView(Ui.note(c, "依据：" + e.assetId + (a.fromBridge ? "" : "（样例素材）")));
            if (!e.visited()) box.addView(Ui.note(c, "尚未确认到访，不会进入回忆和公开内容。"));
            if (e.privateNote != null && !e.privateNote.isEmpty()) {
                box.addView(Ui.text(c, "私人手记（仅自己可见）\n" + e.privateNote, 15, Ui.INK, false),
                    Ui.wrapWidth(c, 10, 0));
            }

            List<InboxStore.Command> commands = a.store.commands();
            InboxStore.Command verdict = find(commands, e.id, "confirm", "dispute");
            boolean confirmed = verdict != null && "confirm".equals(verdict.type);
            boolean disputed = verdict != null && "dispute".equals(verdict.type);
            LinearLayout actions = Ui.row(c);
            actions.addView(Ui.chip(c, "确认到访", Ui.PINE, confirmed, () -> {
                a.store.clearCommand("dispute", episode.id);
                if (confirmed) a.store.clearCommand("confirm", episode.id);
                else a.store.putCommand("confirm", episode.id, "");
                a.refresh();
                a.flush();
            }), Ui.weight(c, 8));
            actions.addView(Ui.chip(c, "有误", Ui.CLAY, disputed, () -> {
                a.store.clearCommand("confirm", episode.id);
                if (disputed) a.store.clearCommand("dispute", episode.id);
                else a.store.putCommand("dispute", episode.id, "");
                a.refresh();
                a.flush();
            }), Ui.weight(c, 0));
            box.addView(actions, Ui.wrapWidth(c, 14, 0));

            InboxStore.Command correction = find(commands, e.id, "correct");
            EditText input = Ui.input(c, "补一句，比如：我是陪朋友去的", 2);
            if (correction != null) input.setText(correction.payload);
            box.addView(input, Ui.wrapWidth(c, 12, 0));
            box.addView(Ui.secondary(c, "保存这句话", () -> {
                String text = input.getText().toString().trim();
                if (text.isEmpty()) a.store.clearCommand("correct", episode.id);
                else a.store.putCommand("correct", episode.id, text.length() > 500 ? text.substring(0, 500) : text);
                a.toast("已记下");
                a.refresh();
                a.flush();
            }), Ui.wrapWidth(c, 8, 0));
            box.addView(Ui.secondary(c, "关联照片", () -> TripPage.linkSheet(a, episode)), Ui.wrapWidth(c, 8, 0));
            return box;
        }, true);
    }

    private static View understanding(MainActivity a) {
        Context c = a;
        LinearLayout card = Ui.column(c);
        card.setPadding(Ui.dp(c, 16), Ui.dp(c, 14), Ui.dp(c, 16), Ui.dp(c, 14));
        card.setBackground(Ui.rough(c, Ui.tint(Ui.PLUM, 0.14f), Ui.PLUM, 16).dashed());
        card.addView(Ui.heading(c, "关于我的理解"));
        if (!a.fromBridge) {
            card.addView(Ui.note(c, "连上电脑上的记忆服务后可以添加和撤回。"), Ui.wrapWidth(c, 4, 0));
            return card;
        }
        card.addView(Ui.note(c, "只记你明确确认过的话，可随时撤回。"), Ui.wrapWidth(c, 4, 4));
        for (int i = 0; i < a.hypotheses.length(); i++) {
            JSONObject h = a.hypotheses.optJSONObject(i);
            LinearLayout row = Ui.row(c);
            row.addView(Ui.text(c, h.optString("statement")
                + ("enabled".equals(h.optString("status")) ? "" : "（已停用）"), 16, Ui.INK, false), Ui.weight(c, 8));
            row.addView(Ui.chip(c, "撤回", Ui.CLAY, false, () -> a.memory("forget", null, "id", h.optString("id"))));
            card.addView(row, Ui.wrapWidth(c, 6, 0));
        }
        EditText input = Ui.input(c, "比如：我喜欢窗边的光", 1);
        card.addView(input, Ui.wrapWidth(c, 10, 0));
        TextView add = Ui.secondary(c, "记住这句话", () -> {
            String text = input.getText().toString().trim();
            if (text.isEmpty() || text.length() > 200) a.toast("写一句不超过 200 字的话");
            else a.memory("learn", null, "statement", text);
        });
        card.addView(add, Ui.wrapWidth(c, 8, 0));
        return card;
    }
}
