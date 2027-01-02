package com.no1.tushiji;

import android.content.Context;
import android.content.SharedPreferences;
import android.text.Editable;
import android.text.InputType;
import android.text.TextWatcher;
import android.view.Gravity;
import android.view.View;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.util.function.Consumer;

/**
 * 我的：问候、统计、名字与账号、配色、版本更新。账号只存在这台手机上，
 * 收件箱和经历不按账号区分。
 */
final class MePage {
    private final MainActivity a;
    private final SharedPreferences prefs;
    private boolean registering;
    private boolean busy;
    private boolean confirmingDelete;
    private String name = "";
    private String password = "";
    private String repeat = "";
    private String error = "";
    private String rename;
    private String host;

    MePage(MainActivity a) {
        this.a = a;
        prefs = a.getSharedPreferences("account", Context.MODE_PRIVATE);
    }

    void reset() {
        confirmingDelete = false;
        error = "";
        rename = null;
        host = null;
    }

    private String current() {
        String user = prefs.getString("current", null);
        return user != null && prefs.contains("pass:" + user) ? user : null;
    }

    /** 已登录时的昵称，否则为 null。 */
    String nickname() {
        String user = current();
        return user == null ? null : prefs.getString("nick:" + user, user);
    }

    LinearLayout build() {
        Context c = a;
        LinearLayout page = Ui.column(c);
        TextView back = Ui.text(c, "‹", 34, Ui.INK, false);
        back.setContentDescription("返回");
        back.setMinWidth(Ui.dp(c, 48));
        back.setMinHeight(Ui.dp(c, 48));
        Ui.pressable(back);
        back.setOnClickListener(v -> a.leaveProfile());
        page.addView(back, Ui.lp(Ui.dp(c, 48), Ui.dp(c, 48)));
        page.addView(new Art(c, Art.FLOWER, 1), Ui.lp(LinearLayout.LayoutParams.MATCH_PARENT, Ui.dp(c, 140)));
        String nick = nickname();
        page.addView(Ui.text(c, "你好，" + (nick == null ? "旅人" : nick) + "。", 30, Ui.INK, true),
            Ui.wrapWidth(c, 14, 10));

        int visited = 0;
        if (a.trip != null) for (Episode e : a.trip.episodes) if (e.visited()) visited++;
        LinearLayout first = Ui.row(c);
        first.addView(stat(a.store.items().size(), "收下的素材"), Ui.weight(c, 0));
        first.addView(stat(visited, "到访经历"), Ui.weight(c, 0));
        page.addView(first);
        LinearLayout second = Ui.row(c);
        second.addView(stat(a.store.images().size(), "照片"), Ui.weight(c, 0));
        second.addView(stat(a.hypotheses.length(), "记住的理解"), Ui.weight(c, 0));
        page.addView(second, Ui.wrapWidth(c, 12, 0));

        LinearLayout account = Ui.panel(c);
        String user = current();
        if (user == null) signIn(account);
        else profile(account, user);
        page.addView(account, Ui.wrapWidth(c, 20, 0));
        page.addView(colors(), Ui.wrapWidth(c, 14, 0));
        if (a.updater.supported()) page.addView(version(), Ui.wrapWidth(c, 14, 0));
        return page;
    }

    private View stat(int number, String label) {
        LinearLayout l = Ui.column(a);
        l.addView(Ui.text(a, String.valueOf(number), 30, Ui.INK, true));
        l.addView(Ui.note(a, label));
        return l;
    }

    private void signIn(LinearLayout box) {
        LinearLayout modes = Ui.row(a);
        modes.addView(Ui.chip(a, "登录", Ui.PINE, !registering, () -> mode(false)), Ui.weight(a, 8));
        modes.addView(Ui.chip(a, "注册", Ui.PINE, registering, () -> mode(true)), Ui.weight(a, 0));
        box.addView(modes);
        box.addView(field("用户名", name, false, v -> name = v), Ui.wrapWidth(a, 14, 0));
        box.addView(field("密码（至少 8 位）", password, true, v -> password = v), Ui.wrapWidth(a, 10, 0));
        if (registering) {
            box.addView(field("再输一次密码", repeat, true, v -> repeat = v), Ui.wrapWidth(a, 10, 0));
        }
        if (!error.isEmpty()) box.addView(Ui.text(a, error, 14, Ui.CLAY, false), Ui.wrapWidth(a, 10, 0));
        TextView go = Ui.primary(a, busy ? "请稍候……" : registering ? "注册并登录" : "登录", this::submit);
        Ui.enabled(go, !busy);
        box.addView(go, Ui.wrapWidth(a, 14, 0));
        box.addView(Ui.note(a, "账号只保存在这台手机上，换手机不互通，忘记密码无法找回。不登录也能正常使用。"),
            Ui.wrapWidth(a, 10, 0));
    }

    private void profile(LinearLayout box, String user) {
        box.addView(Ui.note(a, "你的名字 · 用户名 " + user));
        LinearLayout line = Ui.row(a);
        EditText input = field("昵称", rename == null ? nickname() : rename, false, v -> rename = v);
        line.addView(input, Ui.weight(a, 10));
        line.addView(Ui.primary(a, "保存", () -> {
            String next = input.getText().toString().trim();
            if (next.isEmpty() || next.length() > 20) {
                a.toast("昵称需要 1–20 个字");
                return;
            }
            prefs.edit().putString("nick:" + user, next).apply();
            rename = null;
            a.toast("已保存");
            a.refresh();
        }));
        box.addView(line, Ui.wrapWidth(a, 10, 0));
        LinearLayout row = Ui.row(a);
        row.addView(Ui.secondary(a, "退出登录", () -> {
            prefs.edit().remove("current").apply();
            a.refresh();
        }), Ui.weight(a, 10));
        row.addView(Ui.secondary(a, confirmingDelete ? "确认删除？" : "删除账号", () -> {
            if (confirmingDelete) {
                prefs.edit().remove("current").remove("pass:" + user).remove("nick:" + user).apply();
                confirmingDelete = false;
            } else {
                confirmingDelete = true;
                a.toast("再点一次删除账号，口袋和经历会保留");
            }
            a.refresh();
        }), Ui.weight(a, 0));
        box.addView(row, Ui.wrapWidth(a, 12, 0));
    }

    private View colors() {
        LinearLayout box = Ui.panel(a);
        box.addView(Ui.text(a, "配色", 17, Ui.MUTED, false), Ui.wrapWidth(a, 0, 10));
        LinearLayout row = Ui.row(a);
        float density = a.getResources().getDisplayMetrics().density;
        for (int i = 0; i < Ui.THEMES.length; i++) {
            final String theme = Ui.THEMES[i];
            boolean on = theme.equals(Ui.theme);
            int[] swatch = Ui.swatch(i);
            LinearLayout item = Ui.row(a);
            item.setGravity(Gravity.CENTER);
            item.setMinimumHeight(Ui.dp(a, 52));
            item.setBackground(Ui.rough(a, 0, on ? Ui.INK : Ui.MUTED, Ui.HAND));
            View dot = new View(a);
            dot.setBackground(new Ring(density, Ui.MUTED, swatch[1], swatch[0]));
            item.addView(dot, Ui.lp(Ui.dp(a, 30), Ui.dp(a, 30)));
            TextView label = Ui.text(a, " " + Ui.THEME_NAMES[i], 16, Ui.INK, on);
            item.addView(label);
            item.setContentDescription(Ui.THEME_NAMES[i] + (on ? "，已选中" : ""));
            Ui.pressable(item);
            item.setOnClickListener(v -> a.useTheme(theme));
            row.addView(item, Ui.weight(a, i == Ui.THEMES.length - 1 ? 0 : 8));
        }
        box.addView(row);
        return box;
    }

    private View version() {
        LinearLayout box = Ui.panel(a);
        box.addView(Ui.text(a, "版本更新", 17, Ui.MUTED, false));
        box.addView(Ui.text(a, "当前版本 " + a.updater.versionName(), 18, Ui.INK, true), Ui.wrapWidth(a, 6, 0));
        if (!a.updater.status.isEmpty()) box.addView(Ui.note(a, a.updater.status), Ui.wrapWidth(a, 4, 0));
        if (a.updater.available != null) {
            String notes = a.updater.available.optString("notes");
            if (!notes.isEmpty()) box.addView(Ui.note(a, "更新内容：" + notes), Ui.wrapWidth(a, 4, 0));
            TextView install = Ui.primary(a, "下载并安装", a.updater::install);
            Ui.enabled(install, !a.updater.busy);
            box.addView(install, Ui.wrapWidth(a, 12, 0));
        }
        EditText address = field("电脑地址（可留空，自动寻找）", host == null ? a.updater.host() : host, false,
            v -> host = v);
        box.addView(address, Ui.wrapWidth(a, 12, 0));
        TextView check = Ui.secondary(a, "检查更新", () -> {
            String value = address.getText().toString().trim();
            if (!Updater.validHost(value)) {
                a.toast("地址形如 192.168.1.5，或留空");
                return;
            }
            a.updater.setHost(value);
            a.updater.check(false);
        });
        Ui.enabled(check, !a.updater.busy);
        box.addView(check, Ui.wrapWidth(a, 10, 0));
        return box;
    }

    private void mode(boolean register) {
        registering = register;
        error = "";
        a.refresh();
    }

    private void submit() {
        final String user = name.trim();
        final String secret = password;
        final boolean register = registering;
        final String stored = prefs.getString("pass:" + user, null);
        error = "";
        if (register) {
            String problem = Password.problem(user, secret);
            if (problem == null && !secret.equals(repeat)) problem = "两次输入的密码不一样";
            if (problem == null && stored != null) problem = "这个用户名已经注册过了";
            if (problem != null) error = problem;
        } else if (user.isEmpty() || secret.isEmpty()) {
            error = "请填写用户名和密码";
        }
        if (!error.isEmpty()) {
            a.refresh();
            return;
        }
        busy = true;
        a.refresh();
        // 哈希计算较慢，放到后台。
        new Thread(() -> {
            String made = register ? Password.hash(secret) : null;
            boolean ok = register || Password.matches(secret, stored);
            a.runOnUiThread(() -> {
                busy = false;
                if (a.isDestroyed()) return;
                if (ok) {
                    SharedPreferences.Editor edit = prefs.edit().putString("current", user);
                    if (register) edit.putString("pass:" + user, made);
                    edit.apply();
                    name = password = repeat = "";
                } else {
                    error = "用户名或密码不对";
                }
                a.refresh();
            });
        }).start();
    }

    private EditText field(String hint, String value, boolean secret, Consumer<String> store) {
        EditText e = Ui.input(a, hint, 1);
        e.setInputType(InputType.TYPE_CLASS_TEXT | (secret ? InputType.TYPE_TEXT_VARIATION_PASSWORD : 0));
        e.setTypeface(Ui.font(a));
        e.setGravity(Gravity.CENTER_VERTICAL);
        e.setMinHeight(Ui.dp(a, 50));
        e.setContentDescription(hint);
        e.setText(value);
        e.addTextChangedListener(new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int start, int count, int after) {}
            @Override public void onTextChanged(CharSequence s, int start, int before, int count) {}
            @Override public void afterTextChanged(Editable s) {
                store.accept(s.toString());
            }
        });
        return e;
    }
}
