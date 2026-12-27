package com.no1.tushiji;

import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNotEquals;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;

import org.junit.Test;

public class PasswordTest {
    @Test public void hashIsSaltedAndVerifiable() {
        String a = Password.hash("correct-horse");
        assertNotEquals(a, Password.hash("correct-horse"));
        assertFalse(a.contains("correct-horse"));
        assertTrue(Password.matches("correct-horse", a));
        assertFalse(Password.matches("correct-horsf", a));
        assertFalse(Password.matches("x", null));
    }

    @Test public void rejectsBadInput() {
        assertNull(Password.problem("小岑_01", "12345678"));
        assertNotNull(Password.problem("a", "12345678"));
        assertNotNull(Password.problem("a:b", "12345678"));
        assertNotNull(Password.problem("小岑", "1234567"));
    }
}
