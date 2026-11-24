package io.github.sasker.skkst.core

import kotlin.test.Test
import kotlin.test.assertEquals

class TimeFormatTest {
    @Test
    fun elapsed() {
        assertEquals("0:00", TimeFormat.elapsed(0.0))
        assertEquals("1:05", TimeFormat.elapsed(65.4))
        assertEquals("1:02:05", TimeFormat.elapsed(3725.0))
        assertEquals("0:00", TimeFormat.elapsed(-3.0))
    }

    @Test
    fun delta() {
        assertEquals("-0:12", TimeFormat.delta(-12.3))
        assertEquals("+1:15", TimeFormat.delta(75.0))
        assertEquals("0:00", TimeFormat.delta(0.2))
    }
}
