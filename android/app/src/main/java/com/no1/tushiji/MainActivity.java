package com.no1.tushiji;

import android.app.Activity;
import android.os.Bundle;
import android.widget.TextView;
import android.widget.ScrollView;
import org.json.*;
import java.io.*;

public class MainActivity extends Activity {
    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        ScrollView page = new ScrollView(this);
        TextView text = new TextView(this);
        int pad = Math.round(24 * getResources().getDisplayMetrics().density);
        text.setPadding(pad, pad * 2, pad, pad);
        text.setTextSize(20);
        text.setTextColor(0xff24463d);
        page.setBackgroundColor(0xfffaf8f1);
        page.addView(text);
        setContentView(page);
        text.setText("途拾记\n\n");
        try (BufferedReader in = new BufferedReader(new InputStreamReader(
                getAssets().open("trip.json"), "UTF-8"))) {
            StringBuilder raw = new StringBuilder();
            for (String line; (line = in.readLine()) != null;) raw.append(line);
            JSONObject trip = new JSONObject(raw.toString());
            if (trip.getInt("version") != 1) throw new JSONException("version");
            JSONArray events = trip.getJSONArray("episodes");
            text.append("旅程样例  /  " + trip.getString("city") + "\n");
            for (int i = 0; i < events.length(); i++) {
                JSONObject event = events.getJSONObject(i);
                text.append("\n" + event.getString("place") + "  ·  " +
                    ("visited".equals(event.getString("status")) ? "已到访" : "未确认到访"));
            }
        } catch (FileNotFoundException e) {
            text.append("还没有旅程");
        } catch (IOException | JSONException e) {
            text.append("无法读取旅程样例");
        }
    }
}
