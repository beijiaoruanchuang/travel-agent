package com.no1.tushiji;

import android.content.Context;
import android.view.View;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.util.List;

/** 此刻：当前旅程概况、下一站和待办。 */
final class NowPage {
    private NowPage() {}

    static View build(MainActivity a) {
        Context c = a;
        LinearLayout page = Ui.column(c);
        page.addView(Ui.label(c, "THIS MOMENT"));
        page.addView(Ui.title(c, "途拾记"), Ui.wrapWidth(c, 4, 4));
        page.addView(Ui.note(c, "随手收下灵感，出行时再整理成可核对的经历。"));

        List<InboxStore.Item> items = a.store.items();
        int images = 0;
        for (InboxStore.Item i : items) if (i.isImage()) images++;

        LinearLayout inbox = Ui.card(c);
        inbox.addView(Ui.label(c, "收件箱"));
        inbox.addView(Ui.heading(c, items.size() + " 件素材"), Ui.wrapWidth(c, 4, 2));
        inbox.addView(Ui.note(c, "照片 " + images + " 张，文字和链接 " + (items.size() - images) + " 条"));
        inbox.addView(Ui.primary(c, "随手拾取", () -> a.goTo(MainActivity.TAB_CAPTURE)),
            Ui.wrapWidth(c, 12, 0));
        page.addView(inbox, Ui.wrapWidth(c, 20, 0));

        if (a.trip == null) {
            LinearLayout empty = Ui.card(c);
            empty.addView(Ui.heading(c, a.tripNote));
            empty.addView(Ui.note(c, "没有旅程时仍可保存素材，不会丢失。"), Ui.wrapWidth(c, 6, 0));
            page.addView(empty, Ui.wrapWidth(c, 14, 0));
            return page;
        }

        Itinerary.Stop next = null;
        int visited = 0;
        int planned = 0;
        for (Itinerary.Stop s : a.plan.stops()) {
            if (s.episode.visited()) visited++;
            if ("planned".equals(s.episode.status)) planned++;
            if (next == null && !s.skipped && !s.episode.visited()
                && !"cancelled".equals(s.episode.status)) next = s;
        }

        LinearLayout trip = Ui.hero(c);
        trip.addView(Ui.text(c, "旅程样例 · " + a.trip.city, 13, 0xb3ffffff, false));
        trip.addView(Ui.text(c, next == null ? "没有待去的站点" : "下一站 " + next.episode.place, 26, Ui.WHITE, true),
            Ui.wrapWidth(c, 4, 6));
        trip.addView(Ui.text(c, "已到访 " + visited + " 站，计划中 " + planned + " 站。到访状态由 Agent 判断，这里只展示。",
            13, 0xccffffff, false));
        TextView go = Ui.primary(c, "查看旅程", () -> a.goTo(MainActivity.TAB_TRIP));
        trip.addView(go, Ui.wrapWidth(c, 14, 0));
        page.addView(trip, Ui.wrapWidth(c, 18, 0));

        int pending = a.store.commands().size();
        LinearLayout todo = Ui.card(c);
        todo.addView(Ui.label(c, "待 Agent 处理"));
        todo.addView(Ui.heading(c, pending + " 条确认或纠正"), Ui.wrapWidth(c, 4, 2));
        todo.addView(Ui.note(c, "Agent 接口尚未接入，这些记录保存在本机，接入后按序提交。"));
        todo.addView(Ui.secondary(c, "去记忆页", () -> a.goTo(MainActivity.TAB_MEMORY)),
            Ui.wrapWidth(c, 12, 0));
        page.addView(todo, Ui.wrapWidth(c, 14, 0));
        return page;
    }
}
