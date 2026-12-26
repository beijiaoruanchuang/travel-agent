package com.no1.tushiji;

import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

/**
 * 可调整的行程顺序。锁定的站点位置不变，跳过只影响行程，不改变经历状态。
 * 每次修改前压入快照，支持撤销。
 */
final class Itinerary {
    static final class Stop {
        final Episode episode;
        final boolean locked;
        final boolean skipped;

        Stop(Episode episode, boolean locked, boolean skipped) {
            this.episode = episode;
            this.locked = locked;
            this.skipped = skipped;
        }
    }

    private static final int MAX_UNDO = 50;

    private List<Stop> stops = new ArrayList<>();
    private final ArrayDeque<List<Stop>> undo = new ArrayDeque<>();

    Itinerary(List<Episode> episodes) {
        for (Episode e : episodes) stops.add(new Stop(e, false, false));
    }

    List<Stop> stops() {
        return Collections.unmodifiableList(stops);
    }

    boolean canUndo() {
        return !undo.isEmpty();
    }

    /** 把 from 处的站点移到 to。锁定站点不能动，也不能被挤到别的位置。 */
    boolean move(int from, int to) {
        int n = stops.size();
        if (from < 0 || to < 0 || from >= n || to >= n || from == to) return false;
        if (stops.get(from).locked) return false;
        List<Stop> next = new ArrayList<>(stops);
        Stop moved = next.remove(from);
        next.add(to, moved);
        for (int i = 0; i < n; i++) {
            if (stops.get(i).locked && next.get(i) != stops.get(i)) return false;
        }
        commit(next);
        return true;
    }

    boolean toggleLock(int index) {
        if (index < 0 || index >= stops.size()) return false;
        Stop s = stops.get(index);
        if (s.skipped) return false;
        List<Stop> next = new ArrayList<>(stops);
        next.set(index, new Stop(s.episode, !s.locked, false));
        commit(next);
        return true;
    }

    boolean toggleSkip(int index) {
        if (index < 0 || index >= stops.size()) return false;
        Stop s = stops.get(index);
        if (s.locked) return false;
        List<Stop> next = new ArrayList<>(stops);
        next.set(index, new Stop(s.episode, false, !s.skipped));
        commit(next);
        return true;
    }

    boolean undo() {
        if (undo.isEmpty()) return false;
        stops = undo.pop();
        return true;
    }

    private void commit(List<Stop> next) {
        undo.push(stops);
        while (undo.size() > MAX_UNDO) undo.removeLast();
        stops = next;
    }

    /** 序列化为 "id\tflags" 行，flags 里 L 表示锁定，S 表示跳过。 */
    String save() {
        StringBuilder sb = new StringBuilder();
        for (Stop s : stops) {
            if (sb.length() > 0) sb.append('\n');
            sb.append(s.episode.id).append('\t');
            if (s.locked) sb.append('L');
            if (s.skipped) sb.append('S');
        }
        return sb.toString();
    }

    /** 恢复顺序。保存内容与当前经历集合不一致时返回默认顺序，不报错。 */
    static Itinerary restore(List<Episode> episodes, String saved) {
        Itinerary plan = new Itinerary(episodes);
        if (saved == null || saved.isEmpty()) return plan;
        List<Stop> restored = new ArrayList<>();
        Set<String> seen = new HashSet<>();
        for (String line : saved.split("\n", -1)) {
            int tab = line.indexOf('\t');
            if (tab < 0) return plan;
            String id = line.substring(0, tab);
            String flags = line.substring(tab + 1);
            Episode found = null;
            for (Episode e : episodes) if (e.id.equals(id)) found = e;
            if (found == null || !seen.add(id)) return plan;
            boolean locked = flags.indexOf('L') >= 0;
            boolean skipped = flags.indexOf('S') >= 0;
            if (locked && skipped) return plan;
            restored.add(new Stop(found, locked, skipped));
        }
        if (restored.size() != episodes.size()) return plan;
        plan.stops = restored;
        return plan;
    }
}
