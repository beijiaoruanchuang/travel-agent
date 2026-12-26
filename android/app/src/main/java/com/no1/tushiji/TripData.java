package com.no1.tushiji;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

/** 按 v1 协议解析旅程。协议不满足时抛 JSONException，不做宽松猜测。 */
final class TripData {
    private static final Set<String> STATUSES = new HashSet<>(Arrays.asList(
        "planned", "candidate", "visited", "unknown", "cancelled", "skipped"));

    final String tripId;
    final String city;
    final List<String> assets;
    final List<Episode> episodes;

    private TripData(String tripId, String city, List<String> assets, List<Episode> episodes) {
        this.tripId = tripId;
        this.city = city;
        this.assets = assets;
        this.episodes = episodes;
    }

    static TripData parse(String raw) throws JSONException {
        JSONObject o = new JSONObject(raw);
        Object version = o.opt("version");
        if (!(version instanceof Integer) || (Integer) version != 1) {
            throw new JSONException("version");
        }
        String tripId = string(o, "tripId");
        String city = string(o, "city");
        List<String> assets = new ArrayList<>();
        JSONArray a = o.getJSONArray("assets");
        for (int i = 0; i < a.length(); i++) assets.add(string(a, i));
        List<Episode> episodes = new ArrayList<>();
        Set<String> seen = new HashSet<>();
        JSONArray arr = o.getJSONArray("episodes");
        for (int i = 0; i < arr.length(); i++) {
            JSONObject e = arr.getJSONObject(i);
            String id = string(e, "episodeId");
            String status = string(e, "status");
            String assetId = string(e, "assetId");
            if (!seen.add(id)) throw new JSONException("duplicate episodeId");
            if (!STATUSES.contains(status)) throw new JSONException("status");
            if (!assets.contains(assetId)) throw new JSONException("assetId");
            episodes.add(new Episode(id, string(e, "place"), status, assetId,
                Boolean.TRUE.equals(e.opt("share")),
                optString(e, "tip"), optString(e, "privateNote")));
        }
        return new TripData(tripId, city, assets, episodes);
    }

    private static String string(JSONObject o, String key) throws JSONException {
        Object v = o.opt(key);
        if (!(v instanceof String) || ((String) v).isEmpty()) throw new JSONException(key);
        return (String) v;
    }

    private static String string(JSONArray a, int i) throws JSONException {
        Object v = a.opt(i);
        if (!(v instanceof String)) throw new JSONException("assets");
        return (String) v;
    }

    private static String optString(JSONObject o, String key) {
        Object v = o.opt(key);
        return v instanceof String ? (String) v : null;
    }
}
