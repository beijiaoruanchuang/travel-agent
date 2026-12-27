package com.no1.tushiji;

/** iOS 式面板的吸附计算。offset 是面板顶部距全展开位置的距离。纯 Java。 */
final class Detents {
    private Detents() {}

    /** 超出两端时按 1/4 的比例跟手（橡皮筋）。 */
    static float rubber(float offset, float min, float max) {
        if (offset < min) return min - (min - offset) * 0.25f;
        if (offset > max) return max + (offset - max) * 0.25f;
        return offset;
    }

    /** 按松手速度（像素/毫秒）向前投射 180 毫秒，取最近的档位。 */
    static float settle(float offset, float velocity, float... stops) {
        float aim = offset + velocity * 180;
        float best = stops[0];
        for (float s : stops) if (Math.abs(s - aim) < Math.abs(best - aim)) best = s;
        return best;
    }
}
