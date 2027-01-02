package com.no1.tushiji;

import android.content.Context;
import android.text.Editable;
import android.text.TextWatcher;
import android.view.Gravity;
import android.view.View;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.util.ArrayList;
import java.util.List;

/**
 * 和 AI Agent 对话的界面。桥接服务还没有对话接口，这里只有界面：
 * 消息只存在本次运行的内存里，回复是固定的说明文字，不会发到任何地方。
 */
final class ChatPage {
    static final class Message {
        final boolean mine;
        final String text;

        Message(boolean mine, String text) {
            this.mine = mine;
            this.text = text;
        }
    }

    private static final String[] EXAMPLES = {
        "周六想在北京走走，别太赶",
        "第二站不去了",
        "用这趟的照片做本小册",
    };
    private static final String PENDING =
        "对话服务还没接入，这是界面预览。接入后，我会在这里帮你排行程、改站点、整理记忆和小册。";

    static final List<Message> history = new ArrayList<>();
    static String draft = "";

    private ChatPage() {}

    static View build(MainActivity a) {
        Context c = a;
        LinearLayout page = Ui.column(c);
        if (history.isEmpty()) {
            page.addView(bubble(c, new Message(false, "最近，想去哪儿走走？")), Ui.wrapWidth(c, 0, 0));
            page.addView(Ui.note(c, "试试这样说："), Ui.wrapWidth(c, 14, 6));
            for (String example : EXAMPLES) {
                page.addView(Ui.chip(c, example, Ui.OCHRE, false, () -> send(a, example)),
                    Ui.wrapWidth(c, 0, 8));
            }
        }
        for (Message m : history) page.addView(bubble(c, m), Ui.wrapWidth(c, 0, 10));

        LinearLayout bar = Ui.row(c);
        bar.setGravity(Gravity.BOTTOM);
        EditText input = Ui.input(c, "说一句……", 1);
        input.setText(draft);
        input.setMaxLines(4);
        input.addTextChangedListener(new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int start, int count, int after) {}
            @Override public void onTextChanged(CharSequence s, int start, int before, int count) {}
            @Override public void afterTextChanged(Editable s) {
                draft = s.toString();
            }
        });
        bar.addView(input, Ui.weight(c, 8));
        bar.addView(Ui.chip(c, "发送", Ui.CLAY, true, () -> send(a, draft)));
        page.addView(bar, Ui.wrapWidth(c, 12, 0));
        page.addView(Ui.note(c, "预览版：对话只保存在本次打开期间。"), Ui.wrapWidth(c, 8, 0));
        return page;
    }

    private static void send(MainActivity a, String raw) {
        String text = raw == null ? "" : raw.trim();
        if (text.isEmpty()) {
            a.toast("先说一句");
            return;
        }
        if (text.length() > 500) text = text.substring(0, 500);
        history.add(new Message(true, text));
        history.add(new Message(false, PENDING));
        draft = "";
        a.openChat();
    }

    private static View bubble(Context c, Message m) {
        LinearLayout line = Ui.row(c);
        line.setGravity(m.mine ? Gravity.END : Gravity.START);
        TextView t = Ui.text(c, m.text, 15, m.mine ? Ui.ON : Ui.INK, false);
        t.setPadding(Ui.dp(c, 14), Ui.dp(c, 10), Ui.dp(c, 14), Ui.dp(c, 10));
        t.setMaxWidth(Math.round(c.getResources().getDisplayMetrics().widthPixels * 0.72f));
        t.setBackground(m.mine ? Ui.rough(c, Ui.PRIMARY, Ui.INK, 14)
            : Ui.rough(c, Ui.CARD, Ui.INK, 14));
        t.setContentDescription((m.mine ? "我：" : "途拾记：") + m.text);
        line.addView(t);
        return line;
    }
}
