package com.no1.tushiji;

import android.content.ClipboardManager;
import android.content.Context;
import android.text.Editable;
import android.text.TextWatcher;
import android.view.Gravity;
import android.view.View;
import android.widget.EditText;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.text.DateFormat;
import java.util.Date;
import java.util.List;

/** 拾取面板：输入框、语音、相册、拍物件、粘链接，下面是收件箱。 */
final class CapturePage {
    private CapturePage() {}

    static View build(MainActivity a) {
        Context c = a;
        LinearLayout page = Ui.column(c);

        EditText input = Ui.input(c, "想找个地方听雨……", 3);
        input.setText(a.captureDraft);
        input.addTextChangedListener(new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int start, int count, int after) {}
            @Override public void onTextChanged(CharSequence s, int start, int before, int count) {}
            @Override public void afterTextChanged(Editable s) {
                a.captureDraft = s.toString();
            }
        });
        page.addView(input, Ui.wrapWidth(c, 0, 0));

        LinearLayout tiles = Ui.row(c);
        tiles.addView(tile(c, "语音转写", Ui.CLAY, a::speak), Ui.weight(c, 8));
        tiles.addView(tile(c, "相册", Ui.BLUE, a::pickPhotos), Ui.weight(c, 8));
        tiles.addView(tile(c, "拍物件", Ui.MOSS, a::takePhoto), Ui.weight(c, 8));
        tiles.addView(tile(c, "粘链接", Ui.PLUM, () -> paste(a, input)), Ui.weight(c, 0));
        page.addView(tiles, Ui.wrapWidth(c, 14, 0));

        if (a.fromBridge && a.trip != null) {
            page.addView(Ui.chip(c, a.captureLinksTrip ? "关联当前旅程 · 点此移除" : "未关联旅程 · 点此关联",
                Ui.OCHRE, false, () -> {
                    a.captureLinksTrip = !a.captureLinksTrip;
                    a.refresh();
                }), Ui.wrapWidth(c, 14, 0));
        }
        page.addView(Ui.primary(c, "收好", () -> {
            if (a.captureDraft.trim().isEmpty()) a.toast("先写一句，或选一张照片");
            else a.saveText(a.captureDraft);
        }), Ui.wrapWidth(c, 14, 0));

        if (Importer.busy) {
            page.addView(Ui.note(c, "正在导入，请稍候……"), Ui.wrapWidth(c, 12, 0));
        } else if (Importer.last != null) {
            page.addView(Ui.text(c, "上次导入：" + Importer.last.summary(), 13,
                Importer.last.failed > 0 ? Ui.CLAY : Ui.MUTED, false), Ui.wrapWidth(c, 12, 0));
        }

        List<InboxStore.Item> items = a.store.items();
        page.addView(Ui.heading(c, "收件箱（" + items.size() + "）"), Ui.wrapWidth(c, 22, 8));
        if (items.isEmpty()) page.addView(Ui.note(c, "还没有素材。"));
        for (InboxStore.Item item : items) page.addView(itemRow(a, item), Ui.wrapWidth(c, 0, 8));
        return page;
    }

    private static View tile(Context c, String label, int color, Runnable action) {
        TextView t = Ui.text(c, label, 14, Ui.ON, true);
        t.setGravity(Gravity.CENTER);
        t.setMinHeight(Ui.dp(c, 64));
        t.setBackground(Ui.rough(c, color, Ui.INK, 3));
        Ui.pressable(t);
        t.setOnClickListener(v -> action.run());
        return t;
    }

    private static void paste(MainActivity a, EditText input) {
        ClipboardManager clips = (ClipboardManager) a.getSystemService(Context.CLIPBOARD_SERVICE);
        CharSequence text = clips.hasPrimaryClip() && clips.getPrimaryClip().getItemCount() > 0
            ? clips.getPrimaryClip().getItemAt(0).coerceToText(a) : null;
        if (text == null || text.length() == 0) {
            a.toast("剪贴板里没有内容，先复制链接");
            return;
        }
        input.append(text);
    }

    private static View itemRow(MainActivity a, InboxStore.Item item) {
        Context c = a;
        LinearLayout row = Ui.card(c);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        TextView info = Ui.text(c, "", 14, Ui.INK, false);
        String added = DateFormat.getDateTimeInstance(DateFormat.SHORT, DateFormat.SHORT)
            .format(new Date(item.addedAt));
        if (item.isImage()) {
            ImageView iv = new ImageView(c);
            iv.setScaleType(ImageView.ScaleType.CENTER_CROP);
            iv.setContentDescription("照片缩略图");
            LinearLayout.LayoutParams p = Ui.lp(Ui.dp(c, 64), Ui.dp(c, 64));
            p.rightMargin = Ui.dp(c, 12);
            row.addView(iv, p);
            Thumbs.load(c, item, iv, Ui.dp(c, 128), () -> info.append("\n素材无法读取，可能授权已失效"));
            info.setText(imageSummary(item) + "\n加入于 " + added);
        } else {
            info.setText(("link".equals(item.kind) ? "链接 · " : "文字 · ") + added + "\n" + item.body);
            info.setMaxLines(4);
            info.setEllipsize(android.text.TextUtils.TruncateAt.END);
        }
        row.addView(info, Ui.weight(c, 8));
        row.addView(Ui.chip(c, "删除", Ui.CLAY, false, () -> confirmDelete(a, item)));
        return row;
    }

    static String imageSummary(InboxStore.Item item) {
        String time = item.takenAt == null ? "拍摄时间未知" : "拍摄于 " + item.takenAt;
        return time + "\n" + (item.hasGeo ? "含定位（坐标未保存）" : "无定位信息");
    }

    private static void confirmDelete(MainActivity a, InboxStore.Item item) {
        a.openSheet("移除这件素材？", () -> {
            LinearLayout box = Ui.column(a);
            box.addView(Ui.note(a, item.isImage() && item.uri == null
                ? "应用内的副本会一并删除，不影响相册原图。" : "只从收件箱移除，不影响原文件。"));
            box.addView(Ui.primary(a, "删除", () -> {
                a.importer.delete(item.id);
                a.refresh();
                a.openCapture();
            }), Ui.wrapWidth(a, 16, 0));
            box.addView(Ui.secondary(a, "取消", a::openCapture), Ui.wrapWidth(a, 10, 0));
            return box;
        }, false);
    }
}
