package com.no1.tushiji;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;

import java.util.Arrays;
import org.junit.Test;

public class PrivacyAndTimeTest {
    private static final Episode E1 = new Episode("e1", "湖边书屋", "visited", "photo1", true, "傍晚窗边光线很好", "陪朋友去");
    private static final Episode E2 = new Episode("e2", "桥头茶室", "planned", "note2", false, null, null);
    private static final Episode E3 = new Episode("e3", "运河步道", "visited", "photo3", false, null, null);

    @Test public void onlyVisitedAndSharedAreExposed() {
        PrivacyFilter.Result r = PrivacyFilter.apply(Arrays.asList(E1, E2, E3));
        assertEquals(1, r.publicItems.size());
        assertEquals("湖边书屋", r.publicItems.get(0).place);
        assertEquals(2, r.withheld.size());
        assertEquals(1, r.privateNotes);
    }

    @Test public void shareTextNeverContainsPrivateNote() {
        String text = PrivacyFilter.toShareText(PrivacyFilter.apply(Arrays.asList(E1, E2, E3)));
        assertEquals("湖边书屋：傍晚窗边光线很好", text);
        assertTrue(!text.contains("陪朋友"));
    }

    @Test public void plannedWithShareTrueIsStillWithheld() {
        Episode e = new Episode("x", "某地", "planned", "a", true, "tip", null);
        PrivacyFilter.Result r = PrivacyFilter.apply(Arrays.asList(e));
        assertTrue(r.publicItems.isEmpty());
        assertEquals(1, r.withheld.size());
    }

    @Test public void exifTimeNormalizes() {
        assertEquals("2024-05-03 17:22:10", ExifTime.normalize("2024:05:03 17:22:10"));
        assertEquals("2024-02-29 00:00:00", ExifTime.normalize(" 2024:02:29 00:00:00 "));
    }

    @Test public void exifTimeRejectsUnknownValues() {
        assertNull(ExifTime.normalize(null));
        assertNull(ExifTime.normalize(""));
        assertNull(ExifTime.normalize("0000:00:00 00:00:00"));
        assertNull(ExifTime.normalize("2023:02:29 10:00:00"));
        assertNull(ExifTime.normalize("2024:13:01 10:00:00"));
        assertNull(ExifTime.normalize("2024:05:03 24:00:00"));
        assertNull(ExifTime.normalize("not a time"));
    }
}
