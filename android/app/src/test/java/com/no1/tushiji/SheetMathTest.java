package com.no1.tushiji;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertTrue;

import org.junit.Test;

public class SheetMathTest {
    @Test public void flickGoesFurtherThanPosition() {
        assertEquals(0, Detents.settle(300, -2f, 0, 400, 1000), 0);
        assertEquals(400, Detents.settle(300, 0, 0, 400, 1000), 0);
        assertEquals(1000, Detents.settle(600, 3f, 0, 400, 1000), 0);
    }

    @Test public void rubberBandResistsPastEnds() {
        assertEquals(-25, Detents.rubber(-100, 0, 500), 0);
        assertEquals(525, Detents.rubber(600, 0, 500), 0);
        assertEquals(250, Detents.rubber(250, 0, 500), 0);
    }

    @Test public void jitterIsStableAndBounded() {
        for (int i = 0; i < 2000; i++) {
            float j = Jitter.at(i * 0.7f, 5);
            assertTrue(j >= -1 && j <= 1);
            assertEquals(j, Jitter.at(i * 0.7f, 5), 0);
        }
    }
}
