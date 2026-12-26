package com.no1.tushiji;

import android.content.ContentValues;
import android.content.Context;
import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import android.database.sqlite.SQLiteOpenHelper;

import java.util.ArrayList;
import java.util.List;
import java.util.UUID;

/**
 * 本地收件箱、素材与经历的关联、待 Agent 处理的用户命令。
 * 素材以内容哈希去重。命令带 operationId 和 baseRevision，供后续接口使用。
 */
final class InboxStore extends SQLiteOpenHelper {
    static final class Item {
        long id;
        String kind;      // image / text / link
        String hash;
        String uri;       // 选图时的持久 URI；私有副本为 null
        String body;      // 文字或链接
        String takenAt;   // EXIF 拍摄时间，未知为 null
        boolean hasGeo;   // 原图是否带定位，坐标本身不保存
        String source;    // picker / share / paste
        long addedAt;

        boolean isImage() {
            return "image".equals(kind);
        }
    }

    static final class Command {
        String operationId;
        long baseRevision;
        String type;      // confirm / dispute / correct
        String target;
        String payload;
        long createdAt;
    }

    InboxStore(Context context) {
        super(context.getApplicationContext(), "tushiji.db", null, 1);
    }

    @Override public void onCreate(SQLiteDatabase db) {
        db.execSQL("CREATE TABLE inbox (id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL,"
            + " hash TEXT NOT NULL UNIQUE, uri TEXT, body TEXT, taken_at TEXT,"
            + " has_geo INTEGER NOT NULL DEFAULT 0, source TEXT NOT NULL, added_at INTEGER NOT NULL)");
        db.execSQL("CREATE TABLE links (episode_id TEXT NOT NULL, item_id INTEGER NOT NULL,"
            + " PRIMARY KEY (episode_id, item_id))");
        db.execSQL("CREATE TABLE commands (seq INTEGER PRIMARY KEY AUTOINCREMENT,"
            + " operation_id TEXT NOT NULL, base_revision INTEGER NOT NULL, type TEXT NOT NULL,"
            + " target TEXT NOT NULL, payload TEXT, created_at INTEGER NOT NULL)");
    }

    @Override public void onUpgrade(SQLiteDatabase db, int oldVersion, int newVersion) {
    }

    // ---- 收件箱 ----

    boolean hasHash(String hash) {
        try (Cursor c = getReadableDatabase().rawQuery(
                "SELECT 1 FROM inbox WHERE hash = ?", new String[] {hash})) {
            return c.moveToFirst();
        }
    }

    /** 返回新行 id；内容已存在时返回 -1。 */
    long addImage(String hash, String uri, String takenAt, boolean hasGeo, String source) {
        ContentValues v = new ContentValues();
        v.put("kind", "image");
        v.put("hash", hash);
        v.put("uri", uri);
        v.put("taken_at", takenAt);
        v.put("has_geo", hasGeo ? 1 : 0);
        v.put("source", source);
        v.put("added_at", System.currentTimeMillis());
        return getWritableDatabase().insertWithOnConflict(
            "inbox", null, v, SQLiteDatabase.CONFLICT_IGNORE);
    }

    long addText(String kind, String hash, String body) {
        ContentValues v = new ContentValues();
        v.put("kind", kind);
        v.put("hash", hash);
        v.put("body", body);
        v.put("source", "paste");
        v.put("added_at", System.currentTimeMillis());
        return getWritableDatabase().insertWithOnConflict(
            "inbox", null, v, SQLiteDatabase.CONFLICT_IGNORE);
    }

    List<Item> items() {
        List<Item> out = new ArrayList<>();
        try (Cursor c = getReadableDatabase().rawQuery(
                "SELECT id, kind, hash, uri, body, taken_at, has_geo, source, added_at"
                + " FROM inbox ORDER BY added_at DESC, id DESC", null)) {
            while (c.moveToNext()) out.add(read(c));
        }
        return out;
    }

    List<Item> images() {
        List<Item> out = new ArrayList<>();
        for (Item i : items()) if (i.isImage()) out.add(i);
        return out;
    }

    Item item(long id) {
        try (Cursor c = getReadableDatabase().rawQuery(
                "SELECT id, kind, hash, uri, body, taken_at, has_geo, source, added_at"
                + " FROM inbox WHERE id = ?", new String[] {String.valueOf(id)})) {
            return c.moveToFirst() ? read(c) : null;
        }
    }

    /** 删除素材及其关联，返回被删项，调用方负责删除私有副本文件。 */
    Item delete(long id) {
        Item item = item(id);
        if (item == null) return null;
        SQLiteDatabase db = getWritableDatabase();
        db.beginTransaction();
        try {
            db.delete("links", "item_id = ?", new String[] {String.valueOf(id)});
            db.delete("inbox", "id = ?", new String[] {String.valueOf(id)});
            db.setTransactionSuccessful();
        } finally {
            db.endTransaction();
        }
        return item;
    }

    private static Item read(Cursor c) {
        Item i = new Item();
        i.id = c.getLong(0);
        i.kind = c.getString(1);
        i.hash = c.getString(2);
        i.uri = c.getString(3);
        i.body = c.getString(4);
        i.takenAt = c.getString(5);
        i.hasGeo = c.getInt(6) != 0;
        i.source = c.getString(7);
        i.addedAt = c.getLong(8);
        return i;
    }

    // ---- 经历与素材的关联 ----

    List<Long> linkedItemIds(String episodeId) {
        List<Long> out = new ArrayList<>();
        try (Cursor c = getReadableDatabase().rawQuery(
                "SELECT item_id FROM links WHERE episode_id = ? ORDER BY item_id",
                new String[] {episodeId})) {
            while (c.moveToNext()) out.add(c.getLong(0));
        }
        return out;
    }

    void setLinks(String episodeId, List<Long> itemIds) {
        SQLiteDatabase db = getWritableDatabase();
        db.beginTransaction();
        try {
            db.delete("links", "episode_id = ?", new String[] {episodeId});
            for (Long id : itemIds) {
                ContentValues v = new ContentValues();
                v.put("episode_id", episodeId);
                v.put("item_id", id);
                db.insertWithOnConflict("links", null, v, SQLiteDatabase.CONFLICT_IGNORE);
            }
            db.setTransactionSuccessful();
        } finally {
            db.endTransaction();
        }
    }

    // ---- 待 Agent 处理的命令 ----

    /** 当前修订号，单调增加，撤销也不回退。 */
    long revision() {
        try (Cursor c = getReadableDatabase().rawQuery(
                "SELECT seq FROM sqlite_sequence WHERE name = 'commands'", null)) {
            return c.moveToFirst() ? c.getLong(0) : 0;
        }
    }

    /**
     * 为同一目标写入命令。confirm 与 dispute 互斥，correct 单独保留一条，
     * 重复提交同类命令只保留最新一条。
     */
    String putCommand(String type, String target, String payload) {
        SQLiteDatabase db = getWritableDatabase();
        String opId = UUID.randomUUID().toString();
        db.beginTransaction();
        try {
            long base = revision();
            if ("correct".equals(type)) {
                db.delete("commands", "target = ? AND type = 'correct'", new String[] {target});
            } else {
                db.delete("commands", "target = ? AND type IN ('confirm','dispute')",
                    new String[] {target});
            }
            ContentValues v = new ContentValues();
            v.put("operation_id", opId);
            v.put("base_revision", base);
            v.put("type", type);
            v.put("target", target);
            v.put("payload", payload);
            v.put("created_at", System.currentTimeMillis());
            db.insert("commands", null, v);
            db.setTransactionSuccessful();
        } finally {
            db.endTransaction();
        }
        return opId;
    }

    void clearCommand(String type, String target) {
        getWritableDatabase().delete("commands", "target = ? AND type = ?",
            new String[] {target, type});
    }

    /** 撤销最近一条命令。没有可撤销命令时返回 false。 */
    boolean undoLastCommand() {
        return getWritableDatabase().delete("commands",
            "seq = (SELECT MAX(seq) FROM commands)", null) > 0;
    }

    List<Command> commands() {
        List<Command> out = new ArrayList<>();
        try (Cursor c = getReadableDatabase().rawQuery(
                "SELECT operation_id, base_revision, type, target, payload, created_at"
                + " FROM commands ORDER BY seq", null)) {
            while (c.moveToNext()) {
                Command m = new Command();
                m.operationId = c.getString(0);
                m.baseRevision = c.getLong(1);
                m.type = c.getString(2);
                m.target = c.getString(3);
                m.payload = c.getString(4);
                m.createdAt = c.getLong(5);
                out.add(m);
            }
        }
        return out;
    }
}
