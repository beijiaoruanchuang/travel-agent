package com.no1.tushiji;

import android.content.Context;
import android.content.Intent;
import android.view.Gravity;
import android.view.View;
import android.widget.LinearLayout;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;

/** 作品：私人回忆大封面、书架、朋友攻略预览。分享前列出会公开和隐藏的内容。 */
final class WorkPage {
    private WorkPage() {}

    static LinearLayout build(MainActivity a) {
        Context c = a;
        LinearLayout page = Ui.column(c);
        if (a.trip == null) {
            page.addView(Ui.header(c, "作品", ""));
            page.addView(Ui.note(c, a.tripNote), Ui.wrapWidth(c, 12, 0));
            return page;
        }
        List<Episode> visited = new ArrayList<>();
        for (Episode e : a.trip.episodes) if (e.visited()) visited.add(e);
        page.addView(Ui.header(c, "作品", "到访 " + visited.size() + " 处"));

        LinearLayout cover = Ui.card(c);
        cover.setRotation(1f);
        cover.addView(visited.isEmpty() ? new Art(c, Art.HILL, 5) : MemoryPage.picture(a, visited.get(0), 5),
            Ui.lp(LinearLayout.LayoutParams.MATCH_PARENT, Ui.dp(c, 190)));
        cover.addView(Ui.text(c, "私人回忆", 22, Ui.INK, true), Ui.wrapWidth(c, 8, 0));
        cover.addView(Ui.note(c, "仅自己可见 · 草稿"));
        Ui.pressable(cover);
        cover.setOnClickListener(v -> ZineActivity.open(a, false));
        cover.setOnLongClickListener(v -> { mine(a, visited); return true; });
        page.addView(cover, Ui.wrapWidth(c, 16, 0));

        LinearLayout heading = Ui.row(c);
        heading.setGravity(Gravity.BOTTOM);
        heading.addView(Ui.heading(c, "书架"), Ui.weight(c, 0));
        heading.addView(new Art(c, Art.PLANT, 2), Ui.lp(Ui.dp(c, 46), Ui.dp(c, 58)));
        page.addView(heading, Ui.wrapWidth(c, 16, 4));
        LinearLayout shelf = Ui.row(c);
        // 五本一样大。虚线书脊是还没接入的版式。
        shelf.addView(spine(c, "私\n人\n小\n册", Ui.CLAY, () -> ZineActivity.open(a, false)), slot(c));
        shelf.addView(spine(c, "朋\n友\n攻\n略", Ui.BLUE, () -> ZineActivity.launch(a, "#guide")), slot(c));
        shelf.addView(later(a, "十\n个\n瞬\n间", Ui.OCHRE, "十个瞬间"), slot(c));
        shelf.addView(spine(c, "九\n宫\n格", Ui.PLUM, () -> ZineActivity.open(a, true)), slot(c));
        shelf.addView(later(a, "明\n信\n片", Ui.MOSS, "手绘明信片"), slot(c));
        page.addView(shelf);
        View board = new View(c);
        board.setBackground(Ui.rough(c, Ui.KRAFT, Ui.INK, 3));
        page.addView(board, Ui.lp(LinearLayout.LayoutParams.MATCH_PARENT, Ui.dp(c, 12)));
        page.addView(Ui.note(c, "点封面编辑小刊，长按查看到访手记。"), Ui.wrapWidth(c, 8, 0));

        page.addView(Ui.secondary(c, "核对公开范围与分享清单", () -> friends(a)), Ui.wrapWidth(c, 10, 0));
        if (a.fromBridge) {
            page.addView(Ui.secondary(c, "让记忆服务排一版草稿",
                () -> a.memory("compose", result -> draft(a, result), "audience", "friends")),
                Ui.wrapWidth(c, 10, 0));
        }
        return page;
    }

    private static TextView spine(Context c, String name, int color, Runnable action) {
        TextView t = Ui.text(c, name, 15, Ui.ON, true);
        t.setGravity(Gravity.CENTER);
        t.setBackground(Ui.rough(c, color, Ui.INK, Ui.HAND));
        Ui.pressable(t);
        t.setOnClickListener(v -> action.run());
        return t;
    }

    private static LinearLayout.LayoutParams slot(Context c) {
        LinearLayout.LayoutParams p = Ui.lp(0, Ui.dp(c, 148));
        p.weight = 1;
        p.leftMargin = Ui.dp(c, 4);
        p.rightMargin = Ui.dp(c, 4);
        return p;
    }

    private static TextView later(MainActivity a, String name, int color, String format) {
        TextView t = spine(a, name, color, () -> a.toast(format + "版式还没有接入"));
        t.setBackground(Ui.rough(a, Ui.tint(color, 0.22f), color, Ui.HAND).dashed());
        t.setTextColor(Ui.MUTED);
        t.setContentDescription(format + "，还没有接入");
        return t;
    }

    private static void mine(MainActivity a, List<Episode> visited) {
        a.openSheet("私人回忆", () -> {
            LinearLayout box = Ui.column(a);
            if (visited.isEmpty()) box.addView(Ui.note(a, "还没有已到访的经历。"));
            for (Episode e : visited) {
                box.addView(Ui.heading(a, e.place), Ui.wrapWidth(a, 8, 0));
                if (e.privateNote != null && !e.privateNote.isEmpty()) box.addView(Ui.note(a, e.privateNote));
            }
            box.addView(Ui.note(a, "只列已到访的经历。"), Ui.wrapWidth(a, 16, 0));
            return box;
        }, false);
    }

    private static void friends(MainActivity a) {
        a.openSheet("朋友攻略预览", () -> {
            Context c = a;
            LinearLayout box = Ui.column(c);
            if (a.trip == null) return box;
            PrivacyFilter.Result r = PrivacyFilter.apply(a.trip.episodes);
            box.addView(Ui.heading(c, "将公开的内容"));
            if (r.publicItems.isEmpty()) box.addView(Ui.note(c, "没有可公开的内容。需要已到访且明确允许公开。"));
            for (PrivacyFilter.Item i : r.publicItems) {
                LinearLayout card = Ui.card(c);
                card.addView(Ui.heading(c, i.place));
                if (!i.tip.isEmpty()) card.addView(Ui.note(c, i.tip));
                box.addView(card, Ui.wrapWidth(c, 8, 0));
            }
            box.addView(Ui.heading(c, "不会公开"), Ui.wrapWidth(c, 16, 4));
            box.addView(Ui.note(c, "私人手记（" + r.privateNotes + " 条）、同行人、精确坐标永远不会出现在分享内容里。"));
            for (PrivacyFilter.Withheld w : r.withheld) {
                box.addView(Ui.note(c, "· " + w.place + "：" + w.reason), Ui.wrapWidth(c, 4, 0));
            }
            if (!r.publicItems.isEmpty()) {
                String text = PrivacyFilter.toShareText(r);
                box.addView(Ui.primary(c, "确认以上内容并分享", () -> {
                    Intent send = new Intent(Intent.ACTION_SEND);
                    send.setType("text/plain");
                    send.putExtra(Intent.EXTRA_TEXT, text);
                    a.startActivity(Intent.createChooser(send, "分享朋友攻略"));
                }), Ui.wrapWidth(c, 16, 0));
            }
            return box;
        }, true);
    }

    private static void draft(MainActivity a, JSONObject result) {
        JSONObject work = result == null ? null : result.optJSONObject("work");
        a.openSheet("记忆服务的草稿", () -> {
            LinearLayout box = Ui.column(a);
            if (work == null) {
                box.addView(Ui.note(a, "没有可生成的内容：需要已到访且允许公开的经历。"));
                return box;
            }
            box.addView(Ui.primary(a, "按当前公开范围编辑攻略", () -> ZineActivity.launch(a, "#guide")));
            JSONArray pages = work.optJSONArray("pages");
            for (int i = 0; pages != null && i < pages.length(); i++) {
                JSONArray layers = pages.optJSONObject(i).optJSONArray("layers");
                LinearLayout card = Ui.card(a);
                card.addView(Ui.note(a, "第 " + (i + 1) + " 页"));
                for (int k = 0; layers != null && k < layers.length(); k++) {
                    String text = layers.optJSONObject(k).optString("text");
                    if (!text.isEmpty()) card.addView(Ui.text(a, text, 17, Ui.INK, false));
                }
                box.addView(card, Ui.wrapWidth(a, 10, 0));
            }
            return box;
        }, true);
    }
}
