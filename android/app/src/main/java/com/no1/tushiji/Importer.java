package com.no1.tushiji;

import android.content.ContentResolver;
import android.content.Context;
import android.content.Intent;
import android.media.ExifInterface;
import android.net.Uri;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * 把选图、系统分享和粘贴内容放进收件箱。按内容哈希去重，失败如实计数。
 * 选图优先持久化 URI 授权，授权失败或来自系统分享时复制到应用私有目录。
 * 只保存拍摄时间和"是否带定位"，不保存坐标。
 */
final class Importer {
    static final class Result {
        int added;
        int duplicate;
        int failed;

        String summary() {
            return "新增 " + added + " 件，重复 " + duplicate + " 件，失败 " + failed + " 件";
        }
    }

    static final ExecutorService IO = Executors.newSingleThreadExecutor();
    static final int MAX_TEXT = 10000;
    private static final long MAX_BYTES = 64L * 1024 * 1024;

    /** 最近一次导入结果，Activity 重建后仍可显示。 */
    static volatile Result last;
    static volatile boolean busy;

    private final Context context;
    private final InboxStore store;

    Importer(Context context, InboxStore store) {
        this.context = context.getApplicationContext();
        this.store = store;
    }

    static File privateDir(Context context) {
        File dir = new File(context.getFilesDir(), "inbox");
        if (!dir.isDirectory()) dir.mkdirs();
        return dir;
    }

    /** 打开素材原件。无法读取时抛 IOException。 */
    static InputStream open(Context context, InboxStore.Item item) throws IOException {
        if (item.uri == null) return new FileInputStream(new File(privateDir(context), item.hash));
        InputStream in = context.getContentResolver().openInputStream(Uri.parse(item.uri));
        if (in == null) throw new IOException("unavailable");
        return in;
    }

    /** 在后台线程调用。fromPicker 为 true 时尝试持久化授权，否则一律复制。 */
    Result importImages(List<Uri> uris, boolean fromPicker) {
        Result r = new Result();
        for (Uri u : uris) {
            try {
                switch (importOne(u, fromPicker)) {
                    case 1: r.added++; break;
                    case 0: r.duplicate++; break;
                    default: r.failed++;
                }
            } catch (IOException | RuntimeException e) {
                r.failed++;
            }
        }
        return r;
    }

    /** 1 新增，0 重复。其他失败抛异常。 */
    private int importOne(Uri u, boolean fromPicker) throws IOException {
        ContentResolver cr = context.getContentResolver();
        if (!"content".equals(u.getScheme())) throw new IOException("scheme");
        String type = cr.getType(u);
        if (type != null && !type.startsWith("image/")) throw new IOException("type");

        boolean persisted = false;
        if (fromPicker) {
            try {
                cr.takePersistableUriPermission(u, Intent.FLAG_GRANT_READ_URI_PERMISSION);
                persisted = true;
            } catch (SecurityException | UnsupportedOperationException ignored) {
                persisted = false;
            }
        }
        String source = fromPicker ? "picker" : "share";

        if (persisted) {
            String hash;
            try (InputStream in = cr.openInputStream(u)) {
                if (in == null) throw new IOException("unavailable");
                hash = digest(in, null);
            }
            if (store.hasHash(hash)) return 0;
            ExifInfo info;
            try (InputStream in = cr.openInputStream(u)) {
                info = readExif(in);
            }
            return store.addImage(hash, u.toString(), info.takenAt, info.hasGeo, source) < 0 ? 0 : 1;
        }

        File dir = privateDir(context);
        File tmp = File.createTempFile("in", ".tmp", dir);
        try {
            String hash;
            try (InputStream in = cr.openInputStream(u); OutputStream out = new FileOutputStream(tmp)) {
                if (in == null) throw new IOException("unavailable");
                hash = digest(in, out);
            }
            if (store.hasHash(hash)) return 0;
            File dest = new File(dir, hash);
            if (!dest.exists() && !tmp.renameTo(dest)) throw new IOException("rename");
            ExifInfo info;
            try (InputStream in = new FileInputStream(dest)) {
                info = readExif(in);
            }
            if (store.addImage(hash, null, info.takenAt, info.hasGeo, source) < 0) {
                dest.delete();
                return 0;
            }
            return 1;
        } finally {
            tmp.delete();
        }
    }

    /** 保存文字或链接。返回 1 新增、0 重复、-1 内容无效。 */
    int importText(String raw) {
        if (raw == null) return -1;
        String text = raw.trim();
        if (text.isEmpty() || text.length() > MAX_TEXT) return -1;
        String kind = isLink(text) ? "link" : "text";
        String hash = sha256(text.getBytes(StandardCharsets.UTF_8));
        if (store.hasHash(hash)) return 0;
        return store.addText(kind, hash, text) < 0 ? 0 : 1;
    }

    static boolean isLink(String text) {
        return (text.startsWith("http://") || text.startsWith("https://")) && text.indexOf(' ') < 0
            && text.indexOf('\n') < 0;
    }

    /** 读取流并返回 SHA-256；out 非空时同时写出。超过大小上限抛异常。 */
    private static String digest(InputStream in, OutputStream out) throws IOException {
        MessageDigest md = newDigest();
        byte[] buf = new byte[16 * 1024];
        long total = 0;
        for (int n; (n = in.read(buf)) > 0;) {
            total += n;
            if (total > MAX_BYTES) throw new IOException("too large");
            md.update(buf, 0, n);
            if (out != null) out.write(buf, 0, n);
        }
        if (total == 0) throw new IOException("empty");
        return hex(md.digest());
    }

    private static MessageDigest newDigest() {
        try {
            return MessageDigest.getInstance("SHA-256");
        } catch (NoSuchAlgorithmException e) {
            throw new IllegalStateException(e);
        }
    }

    private static String sha256(byte[] data) {
        return hex(newDigest().digest(data));
    }

    private static String hex(byte[] bytes) {
        StringBuilder sb = new StringBuilder();
        for (byte b : bytes) sb.append(String.format("%02x", b));
        return sb.toString();
    }

    private static final class ExifInfo {
        String takenAt;
        boolean hasGeo;
    }

    @SuppressWarnings("deprecation")
    private static ExifInfo readExif(InputStream in) {
        ExifInfo info = new ExifInfo();
        if (in == null) return info;
        try {
            ExifInterface exif = new ExifInterface(in);
            String t = exif.getAttribute(ExifInterface.TAG_DATETIME_ORIGINAL);
            if (ExifTime.normalize(t) == null) t = exif.getAttribute(ExifInterface.TAG_DATETIME_DIGITIZED);
            if (ExifTime.normalize(t) == null) t = exif.getAttribute(ExifInterface.TAG_DATETIME);
            info.takenAt = ExifTime.normalize(t);
            info.hasGeo = exif.getLatLong(new float[2]);
        } catch (IOException | RuntimeException ignored) {
            // 没有可读的 EXIF 时按未知处理
        }
        return info;
    }

    /** 删除素材记录，并清理私有副本。 */
    void delete(long id) {
        InboxStore.Item item = store.delete(id);
        if (item != null && item.isImage() && item.uri == null) {
            new File(privateDir(context), item.hash).delete();
        }
    }
}
