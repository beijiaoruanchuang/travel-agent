package com.no1.tushiji;

import android.app.AlertDialog;
import android.content.Context;
import android.text.InputType;
import android.view.View;
import android.widget.EditText;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.util.List;

/**
 * 记忆：经历草稿。页面只展示状态，不判断是否到访。
 * 用户的确认、有误、补充说明写成带 operationId 和 baseRevision 的待处理命令。
 */
final class MemoryPage {
    private MemoryPage() {}

    static View build(MainActivity a) {
        Context c = a;
        LinearLayout page = Ui.column(c);
        page.addView(Ui.label(c, "MEMORY"));
        page.addView(Ui.title(c, "经历草稿"), Ui.wrapWidth(c, 4, 4));
        if (a.trip == null) {
            page.addView(Ui.note(c, a.tripNote));
            return page;
        }
        page.addView(Ui.note(c, "状态由 Agent 返回，这里只展示。你的确认和纠正先存在本机，Agent 接入后提交，不会直接改写记忆。"));

        List<InboxStore.Command> commands = a.store.commands();
        LinearLayout bar = Ui.row(c);
        bar.addView(Ui.note(c, "待处理 " + commands.size() + " 条　修订号 " + a.store.revision()),
            new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1));
        TextView undo = Ui.small(c, "撤销上一条", false, () -> {
            if (a.store.undoLastCommand()) a.refresh();
        });
        undo.setEnabled(!commands.isEmpty());
        undo.setAlpha(commands.isEmpty() ? 0.4f : 1f);
        bar.addView(undo);
        page.addView(bar, Ui.wrapWidth(c, 10, 6));

        for (Episode e : a.trip.episodes) {
            page.addView(episodeCard(a, e, commands), Ui.wrapWidth(c, 0, 10));
        }
        return page;
    }

    private static InboxStore.Command find(List<InboxStore.Command> all, String target, String... types) {
        InboxStore.Command found = null;
        for (InboxStore.Command m : all) {
            if (!m.target.equals(target)) continue;
            for (String t : types) if (t.equals(m.type)) found = m;
        }
        return found;
    }

    private static View episodeCard(MainActivity a, Episode e, List<InboxStore.Command> commands) {
        Context c = a;
        LinearLayout card = Ui.card(c);
        LinearLayout head = Ui.row(c);
        head.addView(Ui.heading(c, e.place), new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1));
        head.addView(Ui.chip(c, e.status));
        card.addView(head);

        card.addView(Ui.note(c, "来源：" + e.assetId + "（样例素材）"), Ui.wrapWidth(c, 4, 0));
        if (!e.visited()) {
            card.addView(Ui.note(c, "尚未确认到访，不会进入回忆和公开内容。"));
        }

        List<Long> linked = a.store.linkedItemIds(e.id);
        if (!linked.isEmpty()) {
            LinearLayout photos = Ui.row(c);
            int size = Ui.dp(c, 56);
            for (Long id : linked) {
                InboxStore.Item item = a.store.item(id);
                if (item == null) continue;
                ImageView iv = new ImageView(c);
                iv.setScaleType(ImageView.ScaleType.CENTER_CROP);
                iv.setBackground(Ui.fill(c, Ui.LINE, 6));
                iv.setContentDescription("关联照片，" + (item.takenAt == null ? "时间未知" : item.takenAt));
                LinearLayout.LayoutParams p = Ui.lp(size, size);
                p.rightMargin = Ui.dp(c, 6);
                photos.addView(iv, p);
                Thumbs.load(c, item, iv, size * 2, null);
            }
            card.addView(photos, Ui.wrapWidth(c, 8, 0));
        }

        if (e.privateNote != null && !e.privateNote.isEmpty()) {
            TextView pn = Ui.text(c, "私人手记（仅自己可见）\n" + e.privateNote, 13, Ui.INK, false);
            pn.setPadding(Ui.dp(c, 12), Ui.dp(c, 10), Ui.dp(c, 12), Ui.dp(c, 10));
            pn.setBackground(Ui.fill(c, Ui.PAPER, 8));
            card.addView(pn, Ui.wrapWidth(c, 8, 0));
        }

        InboxStore.Command verdict = find(commands, e.id, "confirm", "dispute");
        InboxStore.Command correction = find(commands, e.id, "correct");
        boolean confirmed = verdict != null && "confirm".equals(verdict.type);
        boolean disputed = verdict != null && "dispute".equals(verdict.type);

        LinearLayout actions = Ui.row(c);
        actions.addView(Ui.small(c, "确认无误", confirmed, () -> {
            if (confirmed) a.store.clearCommand("confirm", e.id);
            else a.store.putCommand("confirm", e.id, "");
            a.refresh();
        }));
        actions.addView(Ui.small(c, "有误", disputed, () -> {
            if (disputed) a.store.clearCommand("dispute", e.id);
            else a.store.putCommand("dispute", e.id, "");
            a.refresh();
        }));
        actions.addView(Ui.small(c, correction == null ? "补一句" : "改补充", false, () -> correctDialog(a, e, correction)));
        card.addView(actions, Ui.wrapWidth(c, 10, 0));

        if (verdict != null || correction != null) {
            StringBuilder sb = new StringBuilder("已记录，待 Agent 处理：");
            if (verdict != null) sb.append(confirmed ? "确认无误" : "标记有误");
            if (correction != null) {
                if (verdict != null) sb.append("；");
                sb.append("补充「").append(correction.payload).append("」");
            }
            card.addView(Ui.text(c, sb, 12, Ui.ACCENT, false), Ui.wrapWidth(c, 6, 0));
        }
        return card;
    }

    private static void correctDialog(MainActivity a, Episode e, InboxStore.Command existing) {
        EditText input = new EditText(a);
        input.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_MULTI_LINE);
        input.setMinLines(2);
        input.setHint("比如：我是陪朋友去的");
        if (existing != null) input.setText(existing.payload);
        AlertDialog.Builder b = new AlertDialog.Builder(a)
            .setTitle("补充「" + e.place + "」")
            .setView(input)
            .setNegativeButton("取消", null)
            .setPositiveButton("保存", (d, w) -> {
                String text = input.getText().toString().trim();
                if (text.isEmpty()) a.store.clearCommand("correct", e.id);
                else a.store.putCommand("correct", e.id, text.length() > 500 ? text.substring(0, 500) : text);
                a.refresh();
            });
        b.show();
    }
}
