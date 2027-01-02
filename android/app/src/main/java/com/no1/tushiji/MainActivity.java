package com.no1.tushiji;

import android.app.Activity;
import android.content.ClipData;
import android.content.ContentValues;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.provider.MediaStore;
import android.speech.RecognizerIntent;
import android.view.Gravity;
import android.view.View;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.FileNotFoundException;
import java.io.IOException;
import java.io.InputStreamReader;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.function.Supplier;

public class MainActivity extends Activity {
    static final int TAB_NOW = 0;
    static final int TAB_TRIP = 1;
    static final int TAB_CAPTURE = 2;
    static final int TAB_MEMORY = 3;
    static final int TAB_WORK = 4;
    static final int TAB_ME = 5;

    private static final int REQ_PICK = 1001;
    private static final int REQ_CAMERA = 1002;
    private static final int REQ_VOICE = 1003;
    private static final String[] TAB_NAMES = {"此刻", "旅程", "拾取", "记忆", "作品"};
    private static final Handler MAIN = new Handler(Looper.getMainLooper());

    TripData trip;
    String tripNote = "还没有旅程";
    InboxStore store;
    Importer importer;
    Itinerary plan;

    /** 经历来自电脑上的记忆服务时为 true，否则是安装包里的样例。 */
    boolean fromBridge;
    int memoryRevision;
    JSONArray hypotheses = new JSONArray();

    /** 拾取面板里还没保存的文字。 */
    String captureDraft = "";
    boolean captureLinksTrip = true;

    private SharedPreferences prefs;
    private FrameLayout content;
    private LinearLayout nav;
    private Sheet sheet;
    private PlusMenu plus;
    private TextView plusMark;
    private TripPage tripPage;
    MePage mePage;
    Updater updater;
    private FrameLayout me;
    private int back = TAB_NOW;
    private String sheetTitle;
    private Supplier<View> sheetContent;
    private Uri cameraUri;
    private boolean flushing;
    private int tab = TAB_NOW;

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        Ui.theme(getSharedPreferences("look", MODE_PRIVATE).getString("theme", "paper"));
        mePage = new MePage(this);
        updater = new Updater(this);
        store = new InboxStore(this);
        importer = new Importer(this, store);
        prefs = getSharedPreferences("plan", MODE_PRIVATE);
        loadTrip();

        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(Ui.BG);
        root.setFitsSystemWindows(true);
        LinearLayout column = Ui.column(this);
        LinearLayout top = Ui.row(this);
        top.setPadding(Ui.dp(this, 20), Ui.dp(this, 8), Ui.dp(this, 8), 0);
        top.addView(Ui.text(this, "途拾记.", 24, Ui.INK, true), new LinearLayout.LayoutParams(0,
            LinearLayout.LayoutParams.WRAP_CONTENT, 1));
        me = new FrameLayout(this);
        me.setContentDescription("我的");
        me.addView(new View(this), new FrameLayout.LayoutParams(Ui.dp(this, 26), Ui.dp(this, 26), Gravity.CENTER));
        Ui.pressable(me);
        me.setOnClickListener(v -> show(TAB_ME));
        top.addView(me, Ui.lp(Ui.dp(this, 48), Ui.dp(this, 48)));
        column.addView(top);
        content = new FrameLayout(this);
        // 加号菜单盖在页面上方，不挡底栏，这样 ✕ 还能点。
        FrameLayout stage = new FrameLayout(this);
        stage.addView(content);
        plus = new PlusMenu(this);
        stage.addView(plus);
        column.addView(stage, new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, 0, 1));
        nav = Ui.row(this);
        nav.setPadding(Ui.dp(this, 6), Ui.dp(this, 4), Ui.dp(this, 6), Ui.dp(this, 6));
        column.addView(nav, Ui.lp(LinearLayout.LayoutParams.MATCH_PARENT, Ui.dp(this, 80)));
        root.addView(column);
        sheet = new Sheet(this);
        root.addView(sheet);
        getWindow().getDecorView().setBackgroundColor(Ui.BG);
        setContentView(root);
        systemBars();

        if (state != null) {
            tab = state.getInt("tab", TAB_NOW);
            captureDraft = state.getString("draft", "");
            String pending = state.getString("camera");
            if (pending != null) cameraUri = Uri.parse(pending);
        }
        show(tab);
        if (state == null) handleIntent(getIntent());
        sync(false);
        if (state == null) updater.check(true);
    }

    @Override protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        handleIntent(intent);
    }

    @Override protected void onSaveInstanceState(Bundle out) {
        super.onSaveInstanceState(out);
        out.putInt("tab", tab);
        out.putString("draft", captureDraft);
        if (cameraUri != null) out.putString("camera", cameraUri.toString());
    }

    @Override protected void onDestroy() {
        if (tripPage != null) tripPage.destroy();
        super.onDestroy();
    }

    @SuppressWarnings("deprecation")
    @Override public void onBackPressed() {
        if (sheet.isOpen()) sheet.dismiss();
        else if (plus.isOpen()) closePlus();
        else if (tab == TAB_ME) leaveProfile();
        else if (tab != TAB_NOW) show(TAB_NOW);
        else super.onBackPressed();
    }

    @SuppressWarnings("deprecation")
    private void systemBars() {
        getWindow().setStatusBarColor(Ui.BG);
        getWindow().setNavigationBarColor(Ui.BG);
        View decor = getWindow().getDecorView();
        int light = View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR | View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR;
        int flags = decor.getSystemUiVisibility();
        decor.setSystemUiVisibility(Ui.dark() ? flags & ~light : flags | light);
    }

    void useTheme(String theme) {
        if (theme.equals(Ui.theme)) return;
        getSharedPreferences("look", MODE_PRIVATE).edit().putString("theme", theme).apply();
        recreate();
    }

    void leaveProfile() {
        show(back);
    }

    // ---- 数据 ----

    private void loadTrip() {
        try (BufferedReader in = new BufferedReader(new InputStreamReader(
                getAssets().open("trip.json"), "UTF-8"))) {
            StringBuilder raw = new StringBuilder();
            for (String line; (line = in.readLine()) != null;) raw.append(line).append('\n');
            useTrip(TripData.parse(raw.toString()));
        } catch (FileNotFoundException e) {
            tripNote = "还没有旅程";
        } catch (IOException | JSONException e) {
            tripNote = "无法读取旅程样例，数据不符合 v1 协议";
        }
        if (trip == null) plan = new Itinerary(Collections.<Episode>emptyList());
    }

    private void useTrip(TripData next) {
        trip = next;
        plan = Itinerary.restore(next.episodes, prefs.getString("order-" + next.tripId, null));
    }

    void savePlan() {
        if (trip != null) prefs.edit().putString("order-" + trip.tripId, plan.save()).apply();
    }

    private boolean apply(JSONObject data) {
        try {
            useTrip(TripData.parse(data.getJSONObject("trip").toString()));
            memoryRevision = data.getInt("revision");
            hypotheses = data.getJSONArray("hypotheses");
            fromBridge = true;
            return true;
        } catch (JSONException e) {
            toast("记忆服务返回的数据不符合协议");
            return false;
        }
    }

    /** 读取记忆服务的最新状态，再按顺序提交本机待处理的确认和纠正。 */
    void sync(boolean announce) {
        Bridge.post("/api/app/memory/state", Bridge.body(), (data, error) -> {
            if (isDestroyed()) return;
            if (data == null) {
                fromBridge = false;
                if (announce) toast(Bridge.explain(error) + "，当前显示本机内容");
            } else if (apply(data)) {
                if (announce) toast("已同步");
                flush();
            }
            refresh();
        });
    }

    void flush() {
        List<InboxStore.Command> pending = store.commands();
        if (flushing || !fromBridge || pending.isEmpty()) return;
        InboxStore.Command command = pending.get(0);
        boolean note = "correct".equals(command.type);
        flushing = true;
        Bridge.post("/api/app/memory/" + (note ? "note" : "verdict"), Bridge.body(
            "operationId", Bridge.operationId(), "baseRevision", memoryRevision,
            "episodeId", command.target,
            "verdict", note ? null : command.type, "text", note ? command.payload : null), (data, error) -> {
                flushing = false;
                if (isDestroyed()) return;
                if (data != null && apply(data)) {
                    store.clearCommand(command.type, command.target);
                    refresh();
                    flush();
                } else if (data == null) {
                    toast(Bridge.explain(error) + "，记录仍保存在本机");
                }
            });
    }

    /** 带版本号写入记忆服务。pairs 为请求的其余字段。 */
    void memory(String action, java.util.function.Consumer<JSONObject> done, Object... pairs) {
        JSONObject body = Bridge.body(pairs);
        try {
            body.put("operationId", Bridge.operationId());
            body.put("baseRevision", memoryRevision);
        } catch (JSONException e) {
            throw new IllegalStateException(e);
        }
        Bridge.post("/api/app/memory/" + action, body, (data, error) -> {
            if (isDestroyed()) return;
            if (data != null && apply(data)) {
                refresh();
                if (done != null) done.accept(data.optJSONObject("result"));
            } else if (data == null) {
                toast(Bridge.explain(error));
                if ("REVISION_CONFLICT".equals(error)) sync(false);
            }
        });
    }

    // ---- 页面切换 ----

    void goTo(int target) {
        show(target);
    }

    void refresh() {
        if (isDestroyed()) return;
        // 旅程页保留地图，只重画列表部分。
        if (tab == TAB_TRIP && tripPage != null) tripPage.render();
        else show(tab);
        if (sheet.isOpen() && sheetContent != null) sheet.show(sheetTitle, sheetContent.get(), false);
    }

    void openSheet(String title, Supplier<View> builder, boolean full) {
        sheetTitle = title;
        sheetContent = builder;
        sheet.show(title, builder.get(), full);
    }

    void closeSheet() {
        sheet.dismiss();
    }

    void openCapture() {
        closePlus();
        openSheet("随手记", () -> CapturePage.build(this), false);
    }

    void openChat() {
        closePlus();
        openSheet("聊聊", () -> ChatPage.build(this), true);
    }

    void openPocket() {
        closePlus();
        openSheet("口袋", () -> CapturePage.pocket(this), false);
    }

    void togglePlus() {
        if (plus.isOpen()) closePlus();
        else {
            plus.open();
            turnPlus(true);
        }
    }

    void closePlus() {
        if (!plus.isOpen()) return;
        plus.close();
        turnPlus(false);
    }

    /** 加号转 45° 成 ✕。 */
    private void turnPlus(boolean open) {
        if (plusMark == null) return;
        plusMark.animate().rotation(open ? 45 : 0).setDuration(220).start();
        View item = (View) plusMark.getParent();
        item.setContentDescription(open ? "收起菜单" : "添加：随手记、聊聊、口袋");
    }

    void toast(String message) {
        Toast.makeText(this, message, Toast.LENGTH_SHORT).show();
    }

    private void show(int target) {
        if (target == TAB_CAPTURE) {
            togglePlus();
            return;
        }
        if (target != tab) closePlus();
        if (target == TAB_ME && tab != TAB_ME) {
            back = tab;
            mePage.reset();
        }
        tab = target;
        me.getChildAt(0).setBackground(new Ring(getResources().getDisplayMetrics().density, Ui.INK,
            target == TAB_ME ? 0 : Ui.INK, target == TAB_ME ? 0 : Ui.INK));
        View page;
        if (target == TAB_TRIP) {
            if (tripPage == null) tripPage = new TripPage(this);
            tripPage.render();
            page = tripPage.view();
        } else {
            LinearLayout body = target == TAB_MEMORY ? MemoryPage.build(this)
                : target == TAB_WORK ? WorkPage.build(this)
                : target == TAB_ME ? mePage.build() : NowPage.build(this);
            int pad = Ui.dp(this, 20);
            body.setPadding(pad, pad, pad, pad);
            PullScroll scroll = new PullScroll(this, () -> sync(true));
            scroll.addView(body);
            View old = content.getChildAt(0);
            if (old instanceof PullScroll && Integer.valueOf(target).equals(old.getTag())) {
                int y = old.getScrollY();
                scroll.post(() -> scroll.scrollTo(0, y));
            }
            scroll.setTag(target);
            page = scroll;
        }
        if (content.getChildAt(0) != page) {
            content.removeAllViews();
            content.addView(page);
        }
        buildNav();
    }

    private void buildNav() {
        nav.removeAllViews();
        for (int i = 0; i < TAB_NAMES.length; i++) {
            final int index = i;
            boolean on = i == tab;
            LinearLayout item = Ui.column(this);
            item.setGravity(Gravity.CENTER);
            if (on) item.setBackground(new Ring(getResources().getDisplayMetrics().density, Ui.INK));
            item.setContentDescription(i == TAB_CAPTURE
                ? (plus.isOpen() ? "收起菜单" : "添加：随手记、聊聊、口袋")
                : TAB_NAMES[i] + (on ? "，当前页" : ""));
            if (i == TAB_CAPTURE) {
                TextView plus = Ui.text(this, "＋", 30, Ui.ON, false);
                plus.setGravity(Gravity.CENTER);
                plus.setIncludeFontPadding(false);
                plus.setBackground(Ui.rough(this, Ui.CLAY, Ui.INK, 24));
                plus.setRotation(this.plus.isOpen() ? 45 : 0);
                plusMark = plus;
                item.addView(plus, Ui.lp(Ui.dp(this, 44), Ui.dp(this, 42)));
            } else {
                TabIcon icon = new TabIcon(this, i);
                icon.setSelected(on);
                item.addView(icon, Ui.lp(Ui.dp(this, 32), Ui.dp(this, 32)));
            }
            TextView label = Ui.text(this, TAB_NAMES[i], 12, on ? Ui.INK : Ui.MUTED, on);
            label.setGravity(Gravity.CENTER);
            item.addView(label);
            Ui.pressable(item);
            item.setOnClickListener(v -> {
                if (index != TAB_CAPTURE) closePlus();
                show(index);
            });
            if (i == TAB_CAPTURE) {
                item.setOnLongClickListener(v -> {
                    openCapture();
                    speak();
                    return true;
                });
            }
            nav.addView(item, new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.MATCH_PARENT, 1));
        }
    }

    // ---- 语音与拍摄 ----

    void speak() {
        Intent intent = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
        intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
        intent.putExtra(RecognizerIntent.EXTRA_PROMPT, "说一句想记下的话");
        try {
            startActivityForResult(intent, REQ_VOICE);
        } catch (RuntimeException e) {
            toast("这台设备没有语音识别，请打字记录");
        }
    }

    void takePhoto() {
        if (Build.VERSION.SDK_INT < 29) {
            toast("请用系统相机拍摄后，从相册选取");
            return;
        }
        ContentValues values = new ContentValues();
        values.put(MediaStore.Images.Media.DISPLAY_NAME, "tushiji-" + System.currentTimeMillis() + ".jpg");
        values.put(MediaStore.Images.Media.MIME_TYPE, "image/jpeg");
        try {
            cameraUri = getContentResolver().insert(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, values);
            Intent shot = new Intent(MediaStore.ACTION_IMAGE_CAPTURE);
            shot.putExtra(MediaStore.EXTRA_OUTPUT, cameraUri);
            shot.addFlags(Intent.FLAG_GRANT_WRITE_URI_PERMISSION);
            startActivityForResult(shot, REQ_CAMERA);
        } catch (RuntimeException e) {
            discardShot();
            toast("没有可用的相机");
        }
    }

    private void discardShot() {
        if (cameraUri != null) getContentResolver().delete(cameraUri, null, null);
        cameraUri = null;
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
        if (request == REQ_CAMERA) {
            if (result != RESULT_OK) {
                discardShot();
            } else if (cameraUri != null) {
                runImport(Collections.singletonList(cameraUri), false);
                cameraUri = null;
            }
            return;
        }
        if (request == REQ_VOICE) {
            ArrayList<String> heard = result == RESULT_OK && data != null
                ? data.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS) : null;
            if (heard != null && !heard.isEmpty()) {
                captureDraft = (captureDraft + " " + heard.get(0)).trim();
                openCapture();
            }
            return;
        }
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

    /** 先存本机收件箱，连上记忆服务时再同步文字。照片不会发出去。 */
    void saveText(String raw) {
        int r = importer.importText(raw);
        if (r > 0) {
            captureDraft = "";
            toast("已收好");
            if (fromBridge) {
                memory("capture", null, "rawText", raw.trim(),
                    "tripId", captureLinksTrip && trip != null ? trip.tripId : null);
            }
        } else if (r == 0) {
            captureDraft = "";
            toast("已经收过这条了");
        } else {
            toast("内容为空或太长，没有保存");
        }
        refresh();
        openCapture();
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
        openCapture();
        final Importer worker = importer;
        Importer.IO.execute(() -> {
            Importer.Result r = worker.importImages(uris, fromPicker);
            MAIN.post(() -> {
                Importer.last = r;
                Importer.busy = false;
                refresh();
            });
        });
    }
}
