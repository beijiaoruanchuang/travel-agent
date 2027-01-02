package com.no1.tushiji;

import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.util.Arrays;

import javax.crypto.SecretKeyFactory;
import javax.crypto.spec.PBEKeySpec;

/** 本机账号的输入检查和口令哈希。只保存盐和哈希。纯 Java，便于单元测试。 */
final class Password {
    private static final int ITERATIONS = 120_000;

    private Password() {}

    /** 合格返回 null，否则返回给用户看的原因。 */
    static String problem(String name, String password) {
        if (!name.matches("[\\p{L}\\p{N}_]{2,20}")) return "用户名用 2–20 个汉字、字母、数字或下划线";
        if (password.length() < 8 || password.length() > 64) return "密码需要 8–64 位";
        return null;
    }

    /** 返回 "盐:哈希"，均为十六进制。 */
    static String hash(String password) {
        byte[] salt = new byte[16];
        new SecureRandom().nextBytes(salt);
        return hex(salt) + ":" + hex(derive(password, salt));
    }

    static boolean matches(String password, String stored) {
        if (stored == null) return false;
        int colon = stored.indexOf(':');
        if (colon < 0) return false;
        return MessageDigest.isEqual(derive(password, unhex(stored.substring(0, colon))),
            unhex(stored.substring(colon + 1)));
    }

    private static byte[] derive(String password, byte[] salt) {
        PBEKeySpec spec = new PBEKeySpec(password.toCharArray(), salt, ITERATIONS, 256);
        try {
            return SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256").generateSecret(spec).getEncoded();
        } catch (GeneralSecurityException e) {
            throw new IllegalStateException(e);
        } finally {
            spec.clearPassword();
        }
    }

    private static String hex(byte[] bytes) {
        StringBuilder sb = new StringBuilder();
        for (byte b : bytes) sb.append(String.format("%02x", b & 0xff));
        return sb.toString();
    }

    private static byte[] unhex(String s) {
        byte[] out = new byte[s.length() / 2];
        for (int i = 0; i < out.length; i++) out[i] = (byte) Integer.parseInt(s.substring(2 * i, 2 * i + 2), 16);
        return Arrays.copyOf(out, out.length);
    }
}
