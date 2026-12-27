package com.no1.tushiji;

/** 一条经历，字段与 contracts/README.md 的 v1 协议一致。纯 Java，便于单元测试。 */
final class Episode {
    final String id;
    final String place;
    final String status;
    final String assetId;
    final boolean share;
    final String tip;
    final String privateNote;

    Episode(String id, String place, String status, String assetId,
            boolean share, String tip, String privateNote) {
        this.id = id;
        this.place = place;
        this.status = status;
        this.assetId = assetId;
        this.share = share;
        this.tip = tip;
        this.privateNote = privateNote;
    }

    boolean visited() {
        return "visited".equals(status);
    }

    static String statusLabel(String status) {
        switch (status) {
            case "planned": return "计划中";
            case "candidate": return "候选";
            case "visited": return "已到访";
            case "cancelled": return "已取消";
            case "skipped": return "已跳过";
            default: return "未知";
        }
    }
}
