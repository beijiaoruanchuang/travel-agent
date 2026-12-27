package com.no1.tushiji;

import android.content.Context;
import android.view.View;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.text.SimpleDateFormat;
import java.util.Calendar;
import java.util.Date;
import java.util.List;
import java.util.Locale;

/** 此刻：一幅画、一句问候、一个主动作，下面随手记念头。 */
final class NowPage {
    private static final String[][] WISHES = {
        {"想看个展", "想喝杯茶"}, {"想拍张照", "想走一走"}, {"想吃点好的", "想找地方听雨"}};

    private NowPage() {}

    static LinearLayout build(MainActivity a) {
        Context c = a;
        LinearLayout page = Ui.column(c);

        List<InboxStore.Item> images = a.store.images();
        if (images.isEmpty()) {
            page.addView(new Art(c, Art.SKY, 2), Ui.lp(LinearLayout.LayoutParams.MATCH_PARENT, Ui.dp(c, 150)));
        } else {
            LinearLayout frame = Ui.card(c);
            frame.setRotation(-1.2f);
            ImageView iv = new ImageView(c);
            iv.setScaleType(ImageView.ScaleType.CENTER_CROP);
            iv.setContentDescription("最近收下的照片");
            frame.addView(iv, Ui.lp(LinearLayout.LayoutParams.MATCH_PARENT, Ui.dp(c, 220)));
            Thumbs.load(c, images.get(0), iv, Ui.dp(c, 320), null);
            page.addView(frame, Ui.wrapWidth(c, 8, 8));
        }

        int hour = Calendar.getInstance().get(Calendar.HOUR_OF_DAY);
        String hello = hour >= 18 || hour < 5 ? "晚上好" : hour < 11 ? "早上好" : hour < 14 ? "中午好" : "下午好";
        String name = a.mePage.nickname();
        page.addView(Ui.text(c, hello + (name == null ? "" : "，" + name) + "。\n今天想去哪儿？", 28, Ui.INK, true),
            Ui.wrapWidth(c, 16, 4));
        page.addView(Ui.text(c, new SimpleDateFormat("M月d日 EEEE", Locale.CHINA).format(new Date()),
            16, Ui.MUTED, false));

        Itinerary.Stop next = null;
        for (Itinerary.Stop s : a.plan.stops()) {
            if (!s.skipped && !s.episode.visited() && !"cancelled".equals(s.episode.status)) {
                next = s;
                break;
            }
        }
        LinearLayout plan = Ui.panel(c);
        if (next != null) {
            plan.addView(Ui.note(c, (a.fromBridge ? "" : "样例行程 · ") + "下一站"));
            plan.addView(Ui.text(c, next.episode.place, 22, Ui.INK, true), Ui.wrapWidth(c, 2, 12));
            plan.addView(Ui.primary(c, "看看下一站", () -> a.goTo(MainActivity.TAB_TRIP)));
        } else {
            plan.addView(Ui.note(c, "选几张旧照片，或收下一句想做的事。"), Ui.wrapWidth(c, 0, 12));
            plan.addView(Ui.primary(c, "选旧照片", a::pickPhotos));
        }
        page.addView(plan, Ui.wrapWidth(c, 22, 0));

        LinearLayout wishes = Ui.panel(c);
        wishes.addView(Ui.text(c, "随手记一个念头", 17, Ui.MUTED, false), Ui.wrapWidth(c, 0, 10));
        for (String[] pair : WISHES) {
            LinearLayout row = Ui.row(c);
            for (int i = 0; i < pair.length; i++) {
                String wish = pair[i];
                TextView t = Ui.secondary(c, wish, () -> {
                    a.captureDraft = wish;
                    a.openCapture();
                });
                row.addView(t, Ui.weight(c, i == 0 ? 10 : 0));
            }
            wishes.addView(row, Ui.wrapWidth(c, 0, 8));
        }
        page.addView(wishes, Ui.wrapWidth(c, 14, 0));

        View link = Ui.chip(c, a.fromBridge ? "已连接电脑上的记忆服务" : "未连接电脑 · 点此重试",
            a.fromBridge ? Ui.MOSS : Ui.BLUE, false, () -> a.sync(true));
        page.addView(link, Ui.wrapWidth(c, 14, 0));
        return page;
    }
}
