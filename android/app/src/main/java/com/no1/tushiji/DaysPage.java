package com.no1.tushiji;

import android.content.Context;
import android.widget.LinearLayout;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** 两日行程（C 的多日接口，合成数据）：试排、按天优化、换天换序、确认采纳、撤销。 */
final class DaysPage {
    private final MainActivity a;
    private JSONObject proposal;
    private JSONObject adopted;
    private int tripRevision;
    private boolean canAdopt;
    private boolean busy;
    private String note = "";

    DaysPage(MainActivity a) {
        this.a = a;
    }

    /** 读取已采纳的行程。 */
    void load() {
        call("state", Bridge.body(), data -> {
            tripRevision = data.optInt("tripRevision");
            adopted = data.optJSONObject("trip");
        });
    }

    private interface Done {
        void on(JSONObject data) throws JSONException;
    }

    private void call(String action, JSONObject body, Done done) {
        if (busy) return;
        busy = true;
        Bridge.post("/api/app/days/" + action, body, (data, error) -> {
            busy = false;
            if (a.isDestroyed()) return;
            if (data == null) {
                note = Bridge.explain(error);
            } else {
                note = "";
                try {
                    done.on(data);
                } catch (JSONException e) {
                    note = "返回的数据不符合协议";
                }
            }
            a.refresh();
        });
    }

    private JSONObject request(Object... more) {
        JSONObject body = Bridge.body(more);
        try {
            body.put("operationId", Bridge.operationId());
            body.put("tripRevision", tripRevision);
        } catch (JSONException e) {
            throw new IllegalStateException(e);
        }
        return body;
    }

    private void preview() {
        call("suggest", request(), data -> {
            proposal = data.getJSONObject("proposal");
            canAdopt = data.optBoolean("canAdopt");
        });
    }

    private void arrange(JSONArray days) {
        call("edit", request("proposalId", proposal.optString("proposalId"), "arrange", days), data -> {
            proposal = data.getJSONObject("proposal");
            canAdopt = data.optBoolean("canAdopt");
            if (data.optBoolean("preserved")) note = "这样改排不出可行路线，保留原预览";
        });
    }

    LinearLayout build() {
        Context c = a;
        LinearLayout page = Ui.column(c);
        page.addView(Ui.header(c, "两日行程", "合成样例"));
        page.addView(Ui.note(c, "价格和交通都是测试数据。确认采纳后才写入。"), Ui.wrapWidth(c, 8, 8));
        if (!note.isEmpty()) page.addView(Ui.text(c, note, 15, Ui.CLAY, false), Ui.wrapWidth(c, 0, 8));

        JSONObject route = proposal != null ? proposal.optJSONObject("route")
            : adopted != null ? adopted.optJSONObject("route") : null;
        if (route != null) {
            boolean editing = proposal != null;
            page.addView(Ui.heading(c, (editing ? "预览" : "已采纳") + " · 预计 "
                + yuan(route.optInt("spentFen")) + " / 预算 " + yuan(route.optInt("budgetFen"))), Ui.wrapWidth(c, 4, 4));
            JSONArray days = route.optJSONArray("days");
            if (days == null) page.addView(Ui.note(c, "当前条件下排不出可行路线。"));
            else for (int d = 0; d < days.length(); d++) {
                page.addView(dayCard(days, d, editing), Ui.wrapWidth(c, 10, 0));
            }
        }
        if (proposal != null) {
            TextView adopt = Ui.primary(c, "确认采纳这份行程", () -> call("adopt",
                request("proposalId", proposal.optString("proposalId"),
                    "confirmationId", proposal.optString("confirmationId")), data -> {
                        tripRevision = data.getInt("tripRevision");
                        adopted = data.optJSONObject("trip");
                        proposal = null;
                    }));
            Ui.enabled(adopt, canAdopt);
            page.addView(adopt, Ui.wrapWidth(c, 14, 0));
        }
        page.addView(Ui.secondary(c, proposal == null ? "试排两日行程" : "重新试排", this::preview),
            Ui.wrapWidth(c, 10, 0));
        if (adopted != null) {
            page.addView(Ui.secondary(c, "撤销采纳", () -> call("undo", request(), data -> {
                tripRevision = data.getInt("tripRevision");
                adopted = data.optJSONObject("trip");
                proposal = null;
            })), Ui.wrapWidth(c, 10, 0));
        }
        return page;
    }

    private static String yuan(int fen) {
        return "¥" + (fen % 100 == 0 ? String.valueOf(fen / 100) : String.valueOf(fen / 100.0));
    }

    /** 当天的中途站 ID。没有 place 的步骤是回酒店或去车站。 */
    private static JSONArray ids(JSONObject day) {
        JSONArray out = new JSONArray();
        JSONArray steps = day.optJSONArray("steps");
        for (int i = 0; steps != null && i < steps.length(); i++) {
            JSONObject s = steps.optJSONObject(i);
            if (s.has("place")) out.put(s.optString("destination"));
        }
        return out;
    }

    private static JSONArray without(JSONArray ids, int index) {
        JSONArray out = new JSONArray();
        for (int i = 0; i < ids.length(); i++) if (i != index) out.put(ids.optString(i));
        return out;
    }

    private static JSONObject manual(JSONObject day, JSONArray ids) {
        return Bridge.body("date", day.optString("date"), "mode", "manual", "ids", ids);
    }

    private LinearLayout dayCard(JSONArray days, int d, boolean editing) {
        Context c = a;
        JSONObject day = days.optJSONObject(d);
        LinearLayout card = Ui.card(c);
        card.addView(Ui.heading(c, "第 " + (d + 1) + " 天 · " + day.optString("date")));
        card.addView(Ui.note(c, "步行 " + day.optInt("walkMeters") + " 米 · " + yuan(day.optInt("spentFen"))
            + " · 余量 " + day.optInt("slack") + " 分钟"), Ui.wrapWidth(c, 2, 6));
        JSONArray stops = ids(day);
        JSONArray steps = day.optJSONArray("steps");
        int index = 0;
        for (int i = 0; steps != null && i < steps.length(); i++) {
            JSONObject s = steps.optJSONObject(i);
            if (!s.has("place")) continue;
            final int at = index++;
            String entry = s.optString("entry");
            card.addView(Ui.text(c, (entry.length() > 16 ? entry.substring(11, 16) + "  " : "")
                + s.optString("place"), 17, Ui.INK, false), Ui.wrapWidth(c, 6, 4));
            if (!editing) continue;
            LinearLayout actions = Ui.row(c);
            if (stops.length() > 1) {
                actions.addView(Ui.chip(c, "当天换序", Ui.BLUE, false, () -> {
                    JSONArray next = without(stops, at);
                    JSONArray rotated = new JSONArray();
                    int to = (at + 1) % stops.length();
                    for (int k = 0; k <= next.length(); k++) {
                        if (k == to) rotated.put(stops.optString(at));
                        if (k < next.length()) rotated.put(next.optString(k));
                    }
                    arrange(new JSONArray().put(manual(day, rotated)));
                }), Ui.weight(c, 8));
            }
            for (int other = 0; other < days.length(); other++) {
                if (other == d) continue;
                JSONObject target = days.optJSONObject(other);
                actions.addView(Ui.chip(c, "移到第 " + (other + 1) + " 天", Ui.PLUM, false, () ->
                    arrange(new JSONArray().put(manual(day, without(stops, at)))
                        .put(manual(target, ids(target).put(stops.optString(at)))))), Ui.weight(c, 0));
            }
            card.addView(actions);
        }
        if (editing) {
            LinearLayout modes = Ui.row(c);
            modes.addView(Ui.chip(c, "这天省时", Ui.MOSS, false, () -> arrange(new JSONArray().put(
                Bridge.body("date", day.optString("date"), "mode", "fast")))), Ui.weight(c, 8));
            modes.addView(Ui.chip(c, "这天少走路", Ui.OCHRE, false, () -> arrange(new JSONArray().put(
                Bridge.body("date", day.optString("date"), "mode", "less_walk")))), Ui.weight(c, 0));
            card.addView(modes, Ui.wrapWidth(c, 8, 0));
        }
        return card;
    }
}
