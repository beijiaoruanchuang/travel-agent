package com.no1.tushiji;

/**
 * 手绘毛边的抖动量。全应用只有这一组参数，所有控件的边缘观感一致。
 * 结果只取决于弧长和种子，重绘时边缘不会跳动。纯 Java，便于单元测试。
 */
final class Jitter {
    static final float AMPLITUDE_DP = 1.3f;
    static final float STEP_DP = 5f;
    private static final float WAVE_DP = 17f;

    private Jitter() {}

    /** 返回 [-1, 1] 之间的平滑噪声。distanceDp 是沿轮廓走过的长度。 */
    static float at(float distanceDp, int seed) {
        float x = distanceDp / WAVE_DP;
        return 0.65f * smooth(x, seed) + 0.35f * smooth(x * 2.7f, seed + 101);
    }

    private static float smooth(float x, int seed) {
        int i = (int) Math.floor(x);
        float t = x - i;
        float a = hash(i, seed);
        float b = hash(i + 1, seed);
        return a + (b - a) * t * t * (3 - 2 * t);
    }

    private static float hash(int i, int seed) {
        int h = i * 374761393 + seed * 668265263;
        h = (h ^ (h >>> 13)) * 1274126177;
        return ((h ^ (h >>> 16)) & 0xffff) / 32767.5f - 1f;
    }
}
