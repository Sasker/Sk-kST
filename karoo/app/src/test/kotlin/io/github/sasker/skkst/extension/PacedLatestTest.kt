package io.github.sasker.skkst.extension

import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.flow
import kotlinx.coroutines.runBlocking
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertTrue

class PacedLatestTest {
    /** Un dato cada 100 ms: en pantalla, uno por intervalo, y el que se acaba de recibir (no uno de hace 1 s). */
    @Test
    fun showsTheLatestValueWithoutLag() = runBlocking {
        fun now() = System.nanoTime() / 1_000_000
        val shown = mutableListOf<Pair<Long, Long>>() // (cuándo se dibuja, cuándo llegó el dato)
        flow { repeat(35) { emit(now()); delay(100) } }
            .pacedLatest { 1000L }
            .collect { shown += now() to it }
        assertTrue(shown.size in 4..5, "dibujos: ${shown.size}")
        for ((at, born) in shown.dropLast(1)) assertTrue(at - born < 400, "retraso de ${at - born} ms")
        for ((a, b) in shown.zipWithNext()) assertTrue(b.first - a.first >= 900, "demasiado seguidos: ${b.first - a.first} ms")
    }

    /** El último valor nunca se pierde, aunque llegue antes de tiempo. */
    @Test
    fun neverLosesTheLastValue() = runBlocking {
        val shown = mutableListOf<Int>()
        flow { emit(1); delay(50); emit(2); delay(50); emit(3) }.pacedLatest { 0L }.collect { shown += it }
        assertEquals(listOf(1, 3), shown)
    }
}
