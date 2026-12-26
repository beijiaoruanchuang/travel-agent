package com.no1.tushiji;

import android.app.Activity;
import android.content.ClipData;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.view.Gravity;
import android.view.View;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONException;

import java.io.BufferedReader;
import java.io.FileNotFoundException;
import java.io.IOException;
import java.io.InputStreamReader;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

public class MainActivity extends Activity {
    static final int TAB_NOW = 0;
    static final int TAB_TRIP = 1;
    static final int TAB_CAPTURE = 2;
    static final int TAB_MEMORY = 3;
    static final int TAB_WORK = 4;

    private static final int REQ_PICK = 1001;
    private static final String[] TAB_NAMES = {"此刻", "旅程", "拾取", "记忆", "作品"};
    private static final Handler MAIN = new Handler(Looper.getMainLooper());

    TripData trip;
    String tripNote = "还没有旅程";
    InboxStore store;
    Importer importer;
    Itinerary plan;

    private SharedPreferences prefs;
    private FrameLayout content;
    private LinearLayout nav;
    private int tab = TAB_NOW;

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        store = new InboxStore(this);
        importer = new Importer(this, store);
        prefs = getSharedPreferences("plan", MODE_PRIVATE);
        loadTrip();

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(Ui.BG);
        root.setFitsSystemWindows(true);
        content = new FrameLayout(this);
        root.addView(content, new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT, 0, 1));
        nav = new LinearLayout(this);
        nav.setOrientation(LinearLayout.HORIZONTAL);
        nav.setGravity(Gravity.CENTER_VERTICAL);
        nav.setPadding(Ui.dp(this, 8), 0, Ui.dp(this, 8), 0);
        nav.setBackground(Ui.fill(this, Ui.WHITE, 30));
        nav.setElevation(Ui.dp(this, 8));
        LinearLayout.LayoutParams navLp = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT, Ui.dp(this, 60));
        navLp.setMargins(Ui.dp(this, 16), Ui.dp(this, 6), Ui.dp(this, 16), Ui.dp(this, 14));
        root.addView(nav, navLp);
        setContentView(root);
        lightSystemBars();

        if (state != null) tab = state.getInt("tab", TAB_NOW);
        show(tab);
        if (state == null) handleIntent(getIntent());
    }

    @Override protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        handleIntent(intent);
    }

    @Override protected void onSaveInstanceState(Bundle out) {
        super.onSaveInstanceState(out);
        out.putInt("tab", tab);
    }

    @SuppressWarnings("deprecation")
    private void lightSystemBars() {
        View decor = getWindow().getDecorView();
        decor.setSystemUiVisibility(decor.getSystemUiVisibility()
            | View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR | View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR);
    }

    // ---- 数据 ----

    private void loadTrip() {
        try (BufferedReader in = new BufferedReader(new InputStreamReader(
                getAssets().open("trip.json"), "UTF-8"))) {
            StringBuilder raw = new StringBuilder();
            for (String line; (line = in.readLine()) != null;) raw.append(line).append('\n');
            trip = TripData.parse(raw.toString());
            plan = Itinerary.restore(trip.episodes, prefs.getString("order-" + trip.tripId, null));
        } catch (FileNotFoundException e) {
            tripNote = "还没有旅程";
        } catch (IOException | JSONException e) {
            tripNote = "无法读取旅程样例，数据不符合 v1 协议";
        }
        if (trip == null) plan = new Itinerary(Collections.<Episode>emptyList());
    }

    void savePlan() {
        if (trip != null) prefs.edit().putString("order-" + trip.tripId, plan.save()).apply();
    }

    // ---- 页面切换 ----

    void goTo(int target) {
        show(target);
    }

    void refresh() {
        if (!isDestroyed()) show(tab);
    }

    void toast(String message) {
        Toast.makeText(this, message, Toast.LENGTH_SHORT).show();
    }

    private void show(int target) {
        tab = target;
        View page;
        switch (target) {
            case TAB_TRIP: page = TripPage.build(this); break;
            case TAB_CAPTURE: page = CapturePage.build(this); break;
            case TAB_MEMORY: page = MemoryPage.build(this); break;
            case TAB_WORK: page = WorkPage.build(this); break;
            default: page = NowPage.build(this);
        }
        int pad = Ui.dp(this, 22);
        page.setPadding(pad, pad, pad, pad);
        ScrollView scroll = new ScrollView(this);
        scroll.addView(page);
        content.removeAllViews();
        content.addView(scroll);
        buildNav();
    }

    private void buildNav() {
        nav.removeAllViews();
        for (int i = 0; i < TAB_NAMES.length; i++) {
            final int index = i;
            boolean on = i == tab;
            TextView t = Ui.text(this, TAB_NAMES[i], 14, on ? Ui.WHITE : Ui.MUTED, on);
            t.setGravity(Gravity.CENTER);
            t.setMinHeight(Ui.dp(this, 44));
            t.setClickable(true);
            t.setFocusable(true);
            t.setContentDescription(TAB_NAMES[i] + (on ? "，当前页" : ""));
            if (i == TAB_CAPTURE) {
                t.setTextColor(Ui.WHITE);
                t.setBackground(Ui.fill(this, Ui.CORAL, 24));
                LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(Ui.dp(this, 76), Ui.dp(this, 46));
                p.leftMargin = Ui.dp(this, 4);
                p.rightMargin = Ui.dp(this, 4);
                nav.addView(t, p);
            } else {
                if (on) t.setBackground(Ui.fill(this, Ui.GREEN, 22));
                LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(0, Ui.dp(this, 44), 1);
                p.leftMargin = Ui.dp(this, 2);
                p.rightMargin = Ui.dp(this, 2);
                nav.addView(t, p);
            }
            t.setOnClickListener(v -> show(index));
        }
    }

    // ---- 选图、分享、粘贴 ----

    void pickPhotos() {
        Intent pick = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        pick.addCategory(Intent.CATEGORY_OPENABLE);
        pick.setType("image/*");
        pick.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
        pick.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION);
        try {
            startActivityForResult(pick, REQ_PICK);
        } catch (RuntimeException e) {
            toast("没有可用的文件选择器");
        }
    }

    @Override protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        if (request != REQ_PICK || result != RESULT_OK || data == null) return;
        List<Uri> uris = new ArrayList<>();
        ClipData clip = data.getClipData();
        if (clip != null) {
            for (int i = 0; i < clip.getItemCount(); i++) uris.add(clip.getItemAt(i).getUri());
        } else if (data.getData() != null) {
            uris.add(data.getData());
        }
        runImport(uris, true);
    }

    void saveText(String raw) {
        int r = importer.importText(raw);
        if (r > 0) toast("已保存到收件箱");
        else if (r == 0) toast("已经收过这条了");
        else toast("内容为空或太长，没有保存");
        goTo(TAB_CAPTURE);
    }

    private void handleIntent(Intent intent) {
        if (intent == null) return;
        String action = intent.getAction();
        String type = intent.getType();
        if (Intent.ACTION_SEND.equals(action) && type != null) {
            if (type.startsWith("image/")) {
                Uri u = streamExtra(intent);
                List<Uri> one = new ArrayList<>();
                if (u != null) one.add(u);
                runImport(one, false);
            } else if (type.startsWith("text/")) {
                String text = intent.getStringExtra(Intent.EXTRA_TEXT);
                saveText(text);
            }
        } else if (Intent.ACTION_SEND_MULTIPLE.equals(action) && type != null && type.startsWith("image/")) {
            runImport(streamListExtra(intent), false);
        }
    }

    @SuppressWarnings("deprecation")
    private static Uri streamExtra(Intent intent) {
        if (Build.VERSION.SDK_INT >= 33) return intent.getParcelableExtra(Intent.EXTRA_STREAM, Uri.class);
        return intent.getParcelableExtra(Intent.EXTRA_STREAM);
    }

    @SuppressWarnings("deprecation")
    private static List<Uri> streamListExtra(Intent intent) {
        ArrayList<Uri> list = Build.VERSION.SDK_INT >= 33
            ? intent.getParcelableArrayListExtra(Intent.EXTRA_STREAM, Uri.class)
            : intent.getParcelableArrayListExtra(Intent.EXTRA_STREAM);
        return list == null ? new ArrayList<Uri>() : list;
    }

    private void runImport(List<Uri> uris, boolean fromPicker) {
        if (uris.isEmpty()) {
            toast("没有收到可用的图片");
            return;
        }
        Importer.busy = true;
        goTo(TAB_CAPTURE);
        final Importer worker = importer;
        Importer.IO.execute(() -> {
            Importer.Result r = worker.importImages(uris, fromPicker);
            MAIN.post(() -> {
                Importer.last = r;
                Importer.busy = false;
                if (!isDestroyed() && tab == TAB_CAPTURE) show(TAB_CAPTURE);
            });
        });
    }
}
