package com.no1.tushiji;

import android.content.Intent;
import android.net.Uri;
import android.view.View;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import java.io.IOException;
import java.util.Arrays;
import java.util.List;

/**
 * C 的交互路线地图。连上电脑时从桥接服务打开，可在线规划；否则打开安装包里的示例。
 * 页面没有任何原生 JS 接口。站外链接交给系统浏览器。
 */
final class MapPage {
    private static final String LOCAL = "appassets.local";
    private static final List<String> FILES = Arrays.asList("index.html", "map.css", "map.js", "art.js", "font.ttf");

    private final WebView web;
    private String loaded;

    MapPage(MainActivity a) {
        web = new WebView(a);
        web.setBackgroundColor(Ui.BG);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        web.setWebViewClient(new WebViewClient() {
            @Override public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest request) {
                Uri url = request.getUrl();
                String name = url.getLastPathSegment();
                boolean local = LOCAL.equals(url.getHost());
                if (name == null || !FILES.contains(name) || (!local && !"font.ttf".equals(name))) return null;
                String type = name.endsWith(".html") ? "text/html" : name.endsWith(".css") ? "text/css"
                    : name.endsWith(".js") ? "text/javascript" : "font/ttf";
                try {
                    return new WebResourceResponse(type, "UTF-8", a.getAssets().open(name));
                } catch (IOException e) {
                    return null;
                }
            }

            @Override public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                Uri url = request.getUrl();
                String host = url.getHost();
                if (LOCAL.equals(host) || "127.0.0.1".equals(host) || "10.0.2.2".equals(host)) return false;
                if ("https".equals(url.getScheme())) {
                    try {
                        a.startActivity(new Intent(Intent.ACTION_VIEW, url));
                    } catch (RuntimeException e) {
                        a.toast("没有可用的浏览器");
                    }
                }
                return true;
            }
        });
    }

    View view() {
        return web;
    }

    /** bridge 为 null 时打开离线示例。地址没变就保留当前页面和草稿。 */
    void load(String bridge) {
        String url = (bridge != null ? bridge + "/map?embed=1"
            : "https://" + LOCAL + "/index.html?embed=1&offline=1") + "&theme=" + Ui.theme;
        if (url.equals(loaded)) return;
        loaded = url;
        web.loadUrl(url);
    }

    void destroy() {
        web.destroy();
    }
}
