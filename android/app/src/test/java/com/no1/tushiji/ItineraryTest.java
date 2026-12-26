package com.no1.tushiji;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import java.util.ArrayList;
import java.util.List;
import org.junit.Before;
import org.junit.Test;

public class ItineraryTest {
    private List<Episode> eps;
    private Itinerary plan;

    private static Episode ep(String id) {
        return new Episode(id, "地点" + id, "planned", "a", false, null, null);
    }

    private String order() {
        StringBuilder sb = new StringBuilder();
        for (Itinerary.Stop s : plan.stops()) sb.append(s.episode.id);
        return sb.toString();
    }

    @Before public void setUp() {
        eps = new ArrayList<>();
        for (String id : new String[] {"1", "2", "3", "4"}) eps.add(ep(id));
        plan = new Itinerary(eps);
    }

    @Test public void moveReorders() {
        assertTrue(plan.move(0, 2));
        assertEquals("2314", order());
    }

    @Test public void moveRejectsBadIndexAndNoop() {
        assertFalse(plan.move(-1, 1));
        assertFalse(plan.move(0, 4));
        assertFalse(plan.move(1, 1));
        assertEquals("1234", order());
        assertFalse(plan.canUndo());
    }

    @Test public void lockedStopCannotMove() {
        plan.toggleLock(1);
        assertFalse(plan.move(1, 3));
        assertEquals("1234", order());
    }

    @Test public void lockedStopIsNotDisplaced() {
        plan.toggleLock(1);
        assertFalse(plan.move(0, 2));
        assertFalse(plan.move(3, 0));
        assertEquals("1234", order());
        assertTrue(plan.move(2, 3));
        assertEquals("1243", order());
    }

    @Test public void lockAndSkipAreExclusive() {
        assertTrue(plan.toggleSkip(0));
        assertFalse(plan.toggleLock(0));
        assertTrue(plan.toggleSkip(0));
        assertTrue(plan.toggleLock(0));
        assertFalse(plan.toggleSkip(0));
    }

    @Test public void undoRestoresEachStep() {
        plan.move(0, 3);
        plan.toggleSkip(0);
        assertTrue(plan.undo());
        assertEquals("2341", order());
        assertFalse(plan.stops().get(0).skipped);
        assertTrue(plan.undo());
        assertEquals("1234", order());
        assertFalse(plan.undo());
    }

    @Test public void saveAndRestoreKeepsOrderAndFlags() {
        plan.move(0, 2);
        plan.toggleLock(0);
        plan.toggleSkip(3);
        Itinerary back = Itinerary.restore(eps, plan.save());
        assertEquals(plan.save(), back.save());
        assertFalse(back.canUndo());
    }

    @Test public void restoreFallsBackOnMismatch() {
        String defaults = new Itinerary(eps).save();
        assertEquals(defaults, Itinerary.restore(eps, "1\t\n2\t").save());
        assertEquals(defaults, Itinerary.restore(eps, "1\t\n1\t\n2\t\n3\t").save());
        assertEquals(defaults, Itinerary.restore(eps, "9\t\n2\t\n3\t\n4\t").save());
        assertEquals(defaults, Itinerary.restore(eps, "garbage").save());
        assertEquals(defaults, Itinerary.restore(eps, "1\tLS\n2\t\n3\t\n4\t").save());
        assertEquals(defaults, Itinerary.restore(eps, null).save());
    }
}
