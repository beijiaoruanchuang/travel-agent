package com.no1.tushiji;

import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageInfo;
import android.content.pm.PackageInstaller;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.provider.Settings;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.DatagramPacket;
import java.net.DatagramSocket;
import java.net.HttpURLConnection;
import java.net.InetAddress;
import java.net.InterfaceAddress;
import java.net.NetworkInterface;
import java.net.SocketTimeoutException;
import java.net.URL;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * 调试版的局域网更新：广播寻找电脑，下载后核对哈希、包名和版本，再交给系统安装器。
 * 签名与已装版本不一致时系统会拒绝安装。
 */
final class Updater {
    private static final int DISCOVERY_PORT = 8788;
    private static final int MAX_APK = 200 * 1024 * 1024;

    private final MainActivity a;
    private final SharedPreferences prefs;
    private final ExecutorService io = Executors.newSingleThreadExecutor();

    String status = "";
    boolean busy;
    /** 电脑上有更新的版本时非空。 */
    JSONObject available;
    private String server;

    Updater(MainActivity a) {
        this.a = a;
        prefs = a.getSharedPreferences("update", Context.MODE_PRIVATE);
    }

    boolean supported() {
        return (a.getApplicationInfo().flags & ApplicationInfo.FLAG_DEBUGGABLE) != 0;
    }

    /** 手动填写的电脑地址，空串表示自动寻找。 */
    String host() {
        return prefs.getString("host", "");
    }

    void setHost(String value) {
        prefs.edit().putString("host", value).apply();
    }

    static boolean validHost(String value) {
        return value.isEmpty() || value.matches("(\\d{1,3}\\.){3}\\d{1,3}(:\\d{1,5})?");
    }

    String versionName() {
        try {
            return a.getPackageManager().getPackageInfo(a.getPackageName(), 0).versionName;
        } catch (PackageManager.NameNotFoundException e) {
            return "?";
        }
    }

    @SuppressWarnings("deprecation")
    private int versionCode() {
        try {
            return a.getPackageManager().getPackageInfo(a.getPackageName(), 0).versionCode;
        } catch (PackageManager.NameNotFoundException e) {
            return 0;
        }
    }

    /** quiet 用于启动时的检查：只有发现新版本才提示。 */
    void check(boolean quiet) {
        if (busy || !supported()) return;
        busy = true;
        status = "正在寻找电脑……";
        if (!quiet) a.refresh();
        final String manual = host();
        io.execute(() -> {
            JSONObject meta = null;
            String found = null;
            String message = "没有找到电脑。确认同一 Wi-Fi、电脑服务带 --lan-update 启动";
            for (String base : candidates(manual)) {
                try {
                    JSONObject reply = new JSONObject(new String(read(base + "/api/update/latest", 100_000), "UTF-8"));
                    meta = reply.getJSONObject("data");
                    found = base;
                    break;
                } catch (IOException | JSONException e) {
                    // 试下一个地址
                }
            }
            if (meta != null) {
                message = meta.optInt("versionCode") > versionCode()
                    ? "发现新版本 " + meta.optString("versionName") : "已经是最新版本";
            }
            final JSONObject result = meta != null && meta.optInt("versionCode") > versionCode() ? meta : null;
            final String base = found;
            final String text = message;
            a.runOnUiThread(() -> {
                busy = false;
                server = base;
                available = result;
                status = text;
                if (a.isDestroyed()) return;
                if (quiet) {
                    if (result != null) a.toast(text + "，在「我的」里更新");
                    else status = "";
                }
                a.refresh();
            });
        });
    }

    private List<String> candidates(String manual) {
        List<String> out = new ArrayList<>();
        if (!manual.isEmpty()) out.add("http://" + (manual.contains(":") ? manual : manual + ":8787"));
        String found = discover();
        if (found != null) out.add(found);
        out.add("http://127.0.0.1:8787");
        out.add("http://10.0.2.2:8787");
        return out;
    }

    private static String discover() {
        try (DatagramSocket socket = new DatagramSocket()) {
            socket.setBroadcast(true);
            socket.setSoTimeout(1500);
            byte[] question = "TUSHIJI_UPDATE?".getBytes("US-ASCII");
            List<InetAddress> targets = new ArrayList<>();
            targets.add(InetAddress.getByName("255.255.255.255"));
            for (NetworkInterface n : Collections.list(NetworkInterface.getNetworkInterfaces())) {
                for (InterfaceAddress address : n.getInterfaceAddresses()) {
                    if (address.getBroadcast() != null) targets.add(address.getBroadcast());
                }
            }
            for (InetAddress target : targets) {
                try {
                    socket.send(new DatagramPacket(question, question.length, target, DISCOVERY_PORT));
                } catch (IOException ignored) {
                    // 有些网卡不允许广播
                }
            }
            byte[] buffer = new byte[64];
            DatagramPacket reply = new DatagramPacket(buffer, buffer.length);
            socket.receive(reply);
            String[] words = new String(buffer, 0, reply.getLength(), "US-ASCII").split(" ");
            if (words.length == 2 && "TUSHIJI_UPDATE".equals(words[0])) {
                return "http://" + reply.getAddress().getHostAddress() + ":" + Integer.parseInt(words[1]);
            }
        } catch (SocketTimeoutException e) {
            return null;
        } catch (IOException | NumberFormatException e) {
            return null;
        }
        return null;
    }

    private static byte[] read(String url, int limit) throws IOException {
        HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
        c.setConnectTimeout(2500);
        c.setReadTimeout(60000);
        c.setInstanceFollowRedirects(false);
        try {
            if (c.getResponseCode() != 200) throw new IOException("HTTP " + c.getResponseCode());
            try (InputStream in = c.getInputStream()) {
                ByteArrayOutputStream raw = new ByteArrayOutputStream();
                byte[] buffer = new byte[65536];
                for (int n; (n = in.read(buffer)) > 0;) {
                    raw.write(buffer, 0, n);
                    if (raw.size() > limit) throw new IOException("too large");
                }
                return raw.toByteArray();
            }
        } finally {
            c.disconnect();
        }
    }

    void install() {
        if (busy || available == null || server == null) return;
        if (!a.getPackageManager().canRequestPackageInstalls()) {
            status = "先允许途拾记安装应用，回来再点一次";
            a.startActivity(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                Uri.parse("package:" + a.getPackageName())));
            a.refresh();
            return;
        }
        busy = true;
        status = "正在下载……";
        a.refresh();
        final String base = server;
        final String expected = available.optString("sha256");
        final Context app = a.getApplicationContext();
        io.execute(() -> {
            String message;
            File file = new File(app.getCacheDir(), "update.apk");
            try {
                byte[] apk = read(base + "/api/update/apk", MAX_APK);
                if (!sha256(apk).equals(expected)) throw new IOException("下载内容与版本信息不一致");
                try (OutputStream out = new FileOutputStream(file)) {
                    out.write(apk);
                }
                PackageInfo info = app.getPackageManager().getPackageArchiveInfo(file.getPath(), 0);
                if (info == null || !app.getPackageName().equals(info.packageName)) {
                    throw new IOException("这不是途拾记的安装包");
                }
                commit(app, file);
                message = "请在系统弹窗里确认安装";
            } catch (IOException | RuntimeException e) {
                message = "更新失败：" + e.getMessage();
            } finally {
                file.delete();
            }
            final String text = message;
            a.runOnUiThread(() -> {
                busy = false;
                status = text;
                a.refresh();
            });
        });
    }

    private static void commit(Context app, File file) throws IOException {
        PackageInstaller installer = app.getPackageManager().getPackageInstaller();
        PackageInstaller.SessionParams params =
            new PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL);
        params.setAppPackageName(app.getPackageName());
        int id = installer.createSession(params);
        try (PackageInstaller.Session session = installer.openSession(id)) {
            try (InputStream in = new FileInputStream(file);
                 OutputStream out = session.openWrite("app.apk", 0, file.length())) {
                byte[] buffer = new byte[65536];
                for (int n; (n = in.read(buffer)) > 0;) out.write(buffer, 0, n);
                session.fsync(out);
            }
            int flags = PendingIntent.FLAG_UPDATE_CURRENT
                | (Build.VERSION.SDK_INT >= 31 ? PendingIntent.FLAG_MUTABLE : 0);
            session.commit(PendingIntent.getBroadcast(app, id, new Intent(app, InstallReceiver.class), flags)
                .getIntentSender());
        }
    }

    private static String sha256(byte[] data) {
        try {
            StringBuilder sb = new StringBuilder();
            for (byte b : MessageDigest.getInstance("SHA-256").digest(data)) {
                sb.append(String.format("%02x", b & 0xff));
            }
            return sb.toString();
        } catch (NoSuchAlgorithmException e) {
            throw new IllegalStateException(e);
        }
    }
}
