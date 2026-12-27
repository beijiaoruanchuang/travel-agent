package com.no1.tushiji;

import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** 把 EXIF 时间 "yyyy:MM:dd HH:mm:ss" 规范成 "yyyy-MM-dd HH:mm:ss"。无法确认的返回 null，不猜。 */
final class ExifTime {
    private static final Pattern P = Pattern.compile(
        "^(\\d{4}):(\\d{2}):(\\d{2})[ T](\\d{2}):(\\d{2}):(\\d{2})");

    private ExifTime() {}

    static String normalize(String raw) {
        if (raw == null) return null;
        Matcher m = P.matcher(raw.trim());
        if (!m.find()) return null;
        int y = Integer.parseInt(m.group(1));
        int mo = Integer.parseInt(m.group(2));
        int d = Integer.parseInt(m.group(3));
        int h = Integer.parseInt(m.group(4));
        int mi = Integer.parseInt(m.group(5));
        int s = Integer.parseInt(m.group(6));
        if (y < 1970 || y > 2100 || mo < 1 || mo > 12) return null;
        if (d < 1 || d > daysIn(y, mo) || h > 23 || mi > 59 || s > 59) return null;
        return String.format("%04d-%02d-%02d %02d:%02d:%02d", y, mo, d, h, mi, s);
    }

    private static int daysIn(int y, int m) {
        if (m == 2) return (y % 4 == 0 && (y % 100 != 0 || y % 400 == 0)) ? 29 : 28;
        return (m == 4 || m == 6 || m == 9 || m == 11) ? 30 : 31;
    }
}
