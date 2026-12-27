package com.no1.tushiji;

import android.os.Handler;
import android.os.Looper;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.UUID;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * 电脑上 routes.desktop_bridge 的客户端。真机用 adb reverse 走 127.0.0.1，模拟器走 10.0.2.2。
 * 请求按顺序执行，回调在主线程。
 */
final class Bridge {
    private static final String[] BASES = {"http://127.0.0.1:8787", "http://10.0.2.2:8787"};
    private static final ExecutorService IO = Executors.newSingleThreadExecutor();
    private static final Handler MAIN = new Handler(Looper.getMainLooper());

    interface Reply {
        /** data 为空时 error 是错误码，OFFLINE 表示连不上。 */
        void on(JSONObject data, String error);
    }

    /** 最近一次连通的地址，未连通时为 null。 */
    static volatile String base;

    private Bridge() {}

    static String operationId() {
        return UUID.randomUUID().toString();
    }

    static void post(String path, JSONObject body, Reply reply) {
        IO.execute(() -> {
            JSONObject data = null;
            String error = "OFFLINE";
            try {
                String at = base != null ? base : probe();
                if (at != null) {
                    JSONObject r = call(at, path, body);
                    if (r.optBoolean("ok")) {
                        data = r.getJSONObject("data");
                        error = null;
                    } else {
                        error = r.optString("error", "FAILED");
                    }
                }
            } catch (IOException | JSONException e) {
                base = null;
            }
            final JSONObject d = data;
            final String err = error;
            MAIN.post(() -> reply.on(d, err));
        });
    }

    private static String probe() {
        for (String candidate : BASES) {
            try {
                HttpURLConnection c = (HttpURLConnection) new URL(candidate + "/health").openConnection();
                c.setConnectTimeout(1500);
                c.setReadTimeout(1500);
                try {
                    if (c.getResponseCode() == 200) return base = candidate;
                } finally {
                    c.disconnect();
                }
            } catch (IOException ignored) {
                // 试下一个地址
            }
        }
        return null;
    }

    private static JSONObject call(String at, String path, JSONObject body) throws IOException, JSONException {
        HttpURLConnection c = (HttpURLConnection) new URL(at + path).openConnection();
        c.setConnectTimeout(3000);
        c.setReadTimeout(30000);
        c.setRequestMethod("POST");
        c.setRequestProperty("Content-Type", "application/json");
        c.setDoOutput(true);
        try {
            try (OutputStream out = c.getOutputStream()) {
                out.write(body.toString().getBytes("UTF-8"));
            }
            InputStream in = c.getResponseCode() < 400 ? c.getInputStream() : c.getErrorStream();
            if (in == null) throw new IOException("empty response");
            try (InputStream stream = in) {
                ByteArrayOutputStream raw = new ByteArrayOutputStream();
                byte[] buffer = new byte[8192];
                for (int n; (n = stream.read(buffer)) > 0;) {
                    raw.write(buffer, 0, n);
                    if (raw.size() > 2_000_000) throw new IOException("response too large");
                }
                return new JSONObject(raw.toString("UTF-8"));
            }
        } finally {
            c.disconnect();
        }
    }

    /** 由键值对组成请求体；值为 null 的键会省略。 */
    static JSONObject body(Object... pairs) {
        JSONObject o = new JSONObject();
        try {
            for (int i = 0; i < pairs.length; i += 2) o.put((String) pairs[i], pairs[i + 1]);
        } catch (JSONException e) {
            throw new IllegalArgumentException(e);
        }
        return o;
    }

    static String explain(String error) {
        switch (error) {
            case "OFFLINE": return "没有连上电脑上的桥接服务";
            case "REVISION_CONFLICT":
            case "TRIP_REVISION_CONFLICT":
            case "MEMORY_REVISION_CONFLICT": return "内容已经变化，请看过最新版本再操作";
            case "UNKNOWN_OR_STALE_PROPOSAL": return "预览已失效，请重新规划";
            case "UNAVAILABLE_OR_LOCKED_DATE": return "有锁定站或缺少那天的地点资料，不能这样移动";
            case "INVALID_DAY_ORDER": return "每天最多三个中途站";
            case "NOTHING_TO_UNDO": return "没有可撤销的内容";
            default: return "没有完成（" + error + "）";
        }
    }
}
