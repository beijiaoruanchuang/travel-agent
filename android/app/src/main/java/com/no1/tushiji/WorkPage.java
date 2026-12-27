package com.no1.tushiji;

import android.content.Context;
import android.content.Intent;
import android.view.View;
import android.widget.LinearLayout;

import java.util.ArrayList;
import java.util.List;

/** 作品：私人回忆与朋友攻略预览。分享前列出会公开的字段和被隐藏的内容。 */
final class WorkPage {
    private WorkPage() {}

    static View build(MainActivity a) {
        Context c = a;
        LinearLayout page = Ui.column(c);
        page.addView(Ui.label(c, "YOUR WORKS"));
        page.addView(Ui.title(c, "预览与分享"), Ui.wrapWidth(c, 4, 4));
        if (a.trip == null) {
            page.addView(Ui.note(c, a.tripNote));
            return page;
        }

        List<Episode> visited = new ArrayList<>();
        for (Episode e : a.trip.episodes) if (e.visited()) visited.add(e);

        page.addView(Ui.heading(c, "私人回忆"), Ui.wrapWidth(c, 18, 4));
        LinearLayout mine = Ui.card(c);
        mine.addView(Ui.label(c, "仅自己可见"));
        if (visited.isEmpty()) {
            mine.addView(Ui.note(c, "还没有已到访的经历。"));
        }
        for (Episode e : visited) {
            mine.addView(Ui.text(c, "· " + e.place, 16, Ui.INK, true), Ui.wrapWidth(c, 6, 0));
            if (e.privateNote != null && !e.privateNote.isEmpty()) {
                mine.addView(Ui.note(c, "　" + e.privateNote));
            }
        }
        mine.addView(Ui.note(c, "小册排版由创作模块生成，这里先展示已到访的经历。"), Ui.wrapWidth(c, 10, 0));
        page.addView(mine);

        PrivacyFilter.Result r = PrivacyFilter.apply(a.trip.episodes);
        page.addView(Ui.heading(c, "朋友攻略预览"), Ui.wrapWidth(c, 24, 4));
        LinearLayout pub = Ui.card(c);
        pub.addView(Ui.label(c, "将公开的内容"));
        if (r.publicItems.isEmpty()) {
            pub.addView(Ui.note(c, "没有可公开的内容。需要已到访，且在数据里明确允许公开。"));
        }
        for (PrivacyFilter.Item i : r.publicItems) {
            pub.addView(Ui.text(c, i.place, 16, Ui.INK, true), Ui.wrapWidth(c, 8, 0));
            if (!i.tip.isEmpty()) pub.addView(Ui.note(c, i.tip));
        }
        page.addView(pub);

        LinearLayout hidden = Ui.card(c);
        hidden.addView(Ui.label(c, "不会公开"));
        hidden.addView(Ui.note(c, "私人手记（" + r.privateNotes + " 条）、同行人、精确坐标永远不会出现在分享内容里。"),
            Ui.wrapWidth(c, 4, 0));
        for (PrivacyFilter.Withheld w : r.withheld) {
            hidden.addView(Ui.note(c, "· " + w.place + "：" + w.reason), Ui.wrapWidth(c, 4, 0));
        }
        page.addView(hidden, Ui.wrapWidth(c, 10, 0));

        if (!r.publicItems.isEmpty()) {
            String text = PrivacyFilter.toShareText(r);
            page.addView(Ui.primary(c, "确认以上内容并分享", () -> {
                Intent send = new Intent(Intent.ACTION_SEND);
                send.setType("text/plain");
                send.putExtra(Intent.EXTRA_TEXT, text);
                a.startActivity(Intent.createChooser(send, "分享朋友攻略"));
            }), Ui.wrapWidth(c, 16, 0));
        }
        return page;
    }
}
