package com.no1.tushiji;

import java.util.ArrayList;
import java.util.List;

/** 分享前的公开字段检查。仅已到访且明确 share 为 true 的经历可公开 place 和 tip。 */
final class PrivacyFilter {
    static final class Item {
        final String place;
        final String tip;

        Item(String place, String tip) {
            this.place = place;
            this.tip = tip;
        }
    }

    static final class Withheld {
        final String place;
        final String reason;

        Withheld(String place, String reason) {
            this.place = place;
            this.reason = reason;
        }
    }

    static final class Result {
        final List<Item> publicItems = new ArrayList<>();
        final List<Withheld> withheld = new ArrayList<>();
        int privateNotes;
    }

    static Result apply(List<Episode> episodes) {
        Result r = new Result();
        for (Episode e : episodes) {
            if (e.privateNote != null && !e.privateNote.isEmpty()) r.privateNotes++;
            if (!e.visited()) {
                r.withheld.add(new Withheld(e.place, "未确认到访，不进入回忆"));
            } else if (!e.share) {
                r.withheld.add(new Withheld(e.place, "未允许公开"));
            } else {
                r.publicItems.add(new Item(e.place, e.tip == null ? "" : e.tip));
            }
        }
        return r;
    }

    static String toShareText(Result r) {
        StringBuilder sb = new StringBuilder();
        for (Item i : r.publicItems) {
            if (sb.length() > 0) sb.append('\n');
            sb.append(i.place);
            if (!i.tip.isEmpty()) sb.append("：").append(i.tip);
        }
        return sb.toString();
    }
}
