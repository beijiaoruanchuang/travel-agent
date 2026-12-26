package com.no1.tushiji;

import android.app.AlertDialog;
import android.content.Context;
import android.text.InputType;
import android.view.View;
import android.widget.EditText;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.text.DateFormat;
import java.util.Date;
import java.util.List;

/** 拾取：选图、粘贴文字或链接，查看和删除收件箱。 */
final class CapturePage {
    private CapturePage() {}

    static View build(MainActivity a) {
        Context c = a;
        LinearLayout page = Ui.column(c);
        page.addView(Ui.label(c, "CAPTURE"));
        page.addView(Ui.title(c, "随手收下"), Ui.wrapWidth(c, 4, 4));
        page.addView(Ui.note(c, "也可以从相册或其他应用，用系统分享把图片、文字、链接发到途拾记。"));

        LinearLayout actions = Ui.row(c);
        actions.addView(Ui.primary(c, "选择照片", a::pickPhotos), weight());
        actions.addView(Ui.secondary(c, "粘贴文字或链接", () -> pasteDialog(a)), weight());
        page.addView(actions, Ui.wrapWidth(c, 18, 0));

        if (Importer.busy) {
            page.addView(Ui.note(c, "正在导入，请稍候……"), Ui.wrapWidth(c, 12, 0));
        } else if (Importer.last != null) {
            TextView t = Ui.text(c, "上次导入：" + Importer.last.summary(), 13,
                Importer.last.failed > 0 ? Ui.ACCENT : Ui.MUTED, false);
            page.addView(t, Ui.wrapWidth(c, 12, 0));
        }

        List<InboxStore.Item> items = a.store.items();
        page.addView(Ui.heading(c, "收件箱（" + items.size() + "）"), Ui.wrapWidth(c, 24, 6));
        if (items.isEmpty()) {
            LinearLayout empty = Ui.card(c);
            empty.addView(Ui.note(c, "还没有素材。选几张照片，或粘贴一段想去的地方。"));
            page.addView(empty);
        }
        for (InboxStore.Item item : items) {
            page.addView(itemRow(a, item), Ui.wrapWidth(c, 0, 8));
        }
        return page;
    }

    private static LinearLayout.LayoutParams weight() {
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1);
        p.rightMargin = 8;
        return p;
    }

    private static View itemRow(MainActivity a, InboxStore.Item item) {
        Context c = a;
        LinearLayout row = Ui.card(c);
        LinearLayout top = Ui.row(c);
        row.addView(top);

        TextView info = Ui.text(c, "", 14, Ui.INK, false);
        if (item.isImage()) {
            int size = Ui.dp(c, 72);
            ImageView iv = new ImageView(c);
            iv.setScaleType(ImageView.ScaleType.CENTER_CROP);
            iv.setBackground(Ui.fill(c, Ui.LINE, 8));
            iv.setContentDescription("照片缩略图");
            top.addView(iv, Ui.lp(size, size));
            Thumbs.load(c, item, iv, size * 2, () -> {
                info.append("\n素材无法读取，可能授权已失效或文件已删除");
            });
            info.setText(imageSummary(item));
        } else {
            info.setText(("link".equals(item.kind) ? "链接\n" : "文字\n") + item.body);
            info.setMaxLines(4);
            info.setEllipsize(android.text.TextUtils.TruncateAt.END);
        }
        LinearLayout.LayoutParams ip = new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1);
        ip.leftMargin = item.isImage() ? Ui.dp(c, 12) : 0;
        top.addView(info, ip);

        LinearLayout bottom = Ui.row(c);
        TextView added = Ui.note(c, "加入于 " + DateFormat.getDateTimeInstance(
            DateFormat.SHORT, DateFormat.SHORT).format(new Date(item.addedAt)));
        bottom.addView(added, new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1));
        bottom.addView(Ui.small(c, "删除", false, () -> confirmDelete(a, item)));
        row.addView(bottom, Ui.wrapWidth(c, 6, 0));
        return row;
    }

    static String imageSummary(InboxStore.Item item) {
        String time = item.takenAt == null ? "拍摄时间未知" : "拍摄于 " + item.takenAt;
        String geo = item.hasGeo ? "含定位（坐标未保存）" : "无定位信息";
        return "照片\n" + time + "\n" + geo;
    }

    private static void confirmDelete(MainActivity a, InboxStore.Item item) {
        new AlertDialog.Builder(a)
            .setMessage(item.isImage() && item.uri == null
                ? "删除这件素材？应用内的副本会一并删除，不影响相册原图。"
                : "从收件箱移除这件素材？不影响原文件。")
            .setNegativeButton("取消", null)
            .setPositiveButton("删除", (d, w) -> {
                a.importer.delete(item.id);
                a.refresh();
            })
            .show();
    }

    private static void pasteDialog(MainActivity a) {
        EditText input = new EditText(a);
        input.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_MULTI_LINE);
        input.setMinLines(3);
        input.setHint("想去的地方、攻略片段或链接");
        new AlertDialog.Builder(a)
            .setTitle("粘贴文字或链接")
            .setView(input)
            .setNegativeButton("取消", null)
            .setPositiveButton("保存", (d, w) -> a.saveText(input.getText().toString()))
            .show();
    }
}
