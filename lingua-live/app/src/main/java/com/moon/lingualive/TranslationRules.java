package com.moon.lingualive;

import java.nio.charset.StandardCharsets;

/** MyMemory's request limit is measured in UTF-8 bytes, not Java characters. */
final class TranslationRules {
    static final int MAX_BYTES = 500;
    private TranslationRules() { }
    static int byteCount(String text) { return text.getBytes(StandardCharsets.UTF_8).length; }
    static boolean fits(String text) { return byteCount(text) <= MAX_BYTES; }
}
