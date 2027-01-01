package com.no1.tushiji;

import android.app.Activity;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.util.Base64;
import android.webkit.*;
import android.widget.Toast;
import java.io.*;
import java.util.*;
import org.json.*;

public final class ZineActivity extends Activity {
    private static final String ORIGIN = "https://zine.invalid/";
    private WebView web;
    private ValueCallback<Uri[]> pending;
    private final Map<String, InboxStore.Item> photos = new HashMap<>();
    private String snapshot;
    private ByteArrayOutputStream buffer;
    private byte[] saving;

    static void open(MainActivity a, boolean grid) {
        JSONArray visited = new JSONArray();
        for (Episode e : a.trip.episodes) if (e.visited())
            visited.put(new JSONArray().put(e.id).put(e.place));
        a.startActivity(new Intent(a, ZineActivity.class)
            .putExtra("visited", visited.toString()).putExtra("city",a.trip.city)
            .putExtra("trip",a.trip.tripId).putExtra("grid",grid));
    }

    private void prepare() throws JSONException {
        JSONArray visits = new JSONArray(getIntent().getStringExtra("visited"));
        JSONArray rows = new JSONArray();
        try (InboxStore store = new InboxStore(this)) {
            for (int i=0; i<visits.length() && photos.size()<30; i++) {
                JSONArray visit=visits.getJSONArray(i);
                for (long id : store.linkedItemIds(visit.getString(0))) {
                    InboxStore.Item item=store.item(id);
                    String key="photo/"+id;
                    if (item==null || !item.isImage() || photos.containsKey(key)) continue;
                    photos.put(key,item);
                    rows.put(new JSONArray().put(visit.getString(0)).put(visit.getString(1)).put(key));
                    if (photos.size()==30) break;
                }
            }
        }
        snapshot=new JSONObject().put("rows",rows).put("city",getIntent().getStringExtra("city"))
            .put("trip",getIntent().getStringExtra("trip")).toString();
    }

    private WebResourceResponse local(String url) {
        try {
            if (!url.startsWith(ORIGIN)) throw new IOException();
            String name=url.substring(ORIGIN.length());
            if (name.equals("snapshot")) return new WebResourceResponse("application/json","UTF-8",
                new ByteArrayInputStream(snapshot.getBytes("UTF-8")));
            if (photos.containsKey(name)) return new WebResourceResponse("application/octet-stream",null,
                Importer.open(this,photos.get(name)));
            if (!name.matches("[a-z]+[.](html|css|js)")) throw new IOException();
            String mime=name.endsWith(".js")?"application/javascript":name.endsWith(".css")?"text/css":"text/html";
            return new WebResourceResponse(mime,"UTF-8",getAssets().open("zine/"+name));
        } catch (Exception ex) {
            return new WebResourceResponse("text/plain","UTF-8",404,"Missing",null,new ByteArrayInputStream(new byte[0]));
        }
    }

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        try { prepare(); } catch (Exception ex) { finish(); return; }
        web=new WebView(this);
        web.setFitsSystemWindows(true);
        setContentView(web);
        WebSettings settings=web.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setBlockNetworkLoads(true);
        web.setWebViewClient(new WebViewClient(){
            @Override public WebResourceResponse shouldInterceptRequest(WebView v,WebResourceRequest r) {
                return local(r.getUrl().toString());
            }
            @Override public boolean shouldOverrideUrlLoading(WebView v,WebResourceRequest r){return true;}
        });
        web.setWebChromeClient(new WebChromeClient(){
            @Override public boolean onShowFileChooser(WebView v,ValueCallback<Uri[]> cb,FileChooserParams p){
                if (pending!=null) pending.onReceiveValue(null);
                pending=cb;
                startActivityForResult(new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                    .setType("image/*").putExtra(Intent.EXTRA_ALLOW_MULTIPLE,true),1);
                return true;
            }
        });
        web.addJavascriptInterface(new Writer(),"ZineHost");
        web.loadUrl(ORIGIN+"index.html"+(getIntent().getBooleanExtra("grid",false)?"#grid":""));
    }

    public final class Writer {
        @JavascriptInterface public void back(){runOnUiThread(()->finish());}
        @JavascriptInterface public void begin(){buffer=new ByteArrayOutputStream();}
        @JavascriptInterface public boolean append(String text){
            if (buffer==null || text.length()>262144 || buffer.size()>40*1024*1024) return false;
            byte[] part=Base64.decode(text,Base64.DEFAULT);
            buffer.write(part,0,part.length);
            return true;
        }
        @JavascriptInterface public void save(boolean pdf){
            if(buffer==null)return;
            byte[] data=buffer.toByteArray();
            buffer=null;
            runOnUiThread(()->{
                if(saving!=null)return;
                saving=data;
                startActivityForResult(new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                    .setType(pdf?"application/pdf":"image/png").putExtra(Intent.EXTRA_TITLE,pdf?"Zine.pdf":"Zine.png"),2);
            });
        }
    }
    @Override protected void onActivityResult(int req,int result,Intent data){
        super.onActivityResult(req,result,data);
        Uri uri=result==RESULT_OK && data!=null?data.getData():null;
        if(req==1 && pending!=null){
            ArrayList<Uri> list=new ArrayList<>();
            if(uri!=null)list.add(uri);
            if(result==RESULT_OK && data!=null && data.getClipData()!=null)
                for(int i=0;i<data.getClipData().getItemCount();i++)
                    list.add(data.getClipData().getItemAt(i).getUri());
            pending.onReceiveValue(list.isEmpty()?null:list.toArray(new Uri[0]));
            pending=null;
        } else if(req==2){
            byte[] bytes=saving;
            saving=null;
            if(uri!=null && bytes!=null)new Thread(()->{
                try(OutputStream out=getContentResolver().openOutputStream(uri)){
                    out.write(bytes);
                }catch(Exception ex){message("保存失败");return;}
                message("作品已保存");
            }).start();
        }
    }
    private void message(String text){runOnUiThread(()->Toast.makeText(this,text,Toast.LENGTH_SHORT).show());}
    @Override protected void onDestroy(){
        if(pending!=null)pending.onReceiveValue(null);
        if(web!=null)web.destroy();
        super.onDestroy();
    }
}
