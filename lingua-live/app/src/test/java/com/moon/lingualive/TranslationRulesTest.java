package com.moon.lingualive;

import static org.junit.Assert.*;
import org.junit.Test;

public class TranslationRulesTest {
    @Test public void acceptsExactly500AsciiBytes() { assertTrue(TranslationRules.fits(repeat("a", 500))); }
    @Test public void rejects501AsciiBytes() { assertFalse(TranslationRules.fits(repeat("a", 501))); }
    @Test public void countsAccentsAsUtf8Bytes() { assertEquals(4, TranslationRules.byteCount("año")); }
    @Test public void countsEmojiAsFourBytes() { assertEquals(4, TranslationRules.byteCount("🌎")); }
    @Test public void appliesByteLimitToMultibyteText() { assertTrue(TranslationRules.fits(repeat("🌎", 125))); assertFalse(TranslationRules.fits(repeat("🌎", 126))); }
    @Test public void acceptsEmptyStringAtRuleLevel() { assertTrue(TranslationRules.fits("")); }
    private static String repeat(String s, int times) { StringBuilder b = new StringBuilder(); for (int i=0; i<times; i++) b.append(s); return b.toString(); }
}
