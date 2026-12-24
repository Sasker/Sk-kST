package io.github.sasker.skkst.core

import io.github.sasker.skkst.core.display.AlertView
import io.github.sasker.skkst.core.display.Alerts
import io.github.sasker.skkst.core.display.Finish
import io.github.sasker.skkst.core.display.Lang
import io.github.sasker.skkst.core.display.Tone
import io.github.sasker.skkst.core.model.AbortReason
import kotlin.test.Test
import kotlin.test.assertEquals

class AlertsTest {
    private val es = Lang.ES
    private fun end(e: Double, pr: Double?, avg: Double?, newPr: Boolean = false, saved: Boolean = true) =
        Alerts.finished(listOf(Finish("Pinar", e, pr, avg, newPr)), 5.0, es, saved)

    @Test
    fun informationIsBlue() {
        assertEquals(AlertView("En 90 m: Pinar", "PR 5:31\nAVG 5:52", Tone.INFO), Alerts.approach("Pinar", 95.0, 331.0, 352.0, es))
        assertEquals(AlertView("▶ Pinar", "Primera pasada", Tone.INFO), Alerts.started(listOf("Pinar"), null, null, es))
        assertEquals(AlertView("▶ Puerto + Pinar", "Pinar: PR 5:31", Tone.INFO), Alerts.started(listOf("Puerto", "Pinar"), 331.0, null, es))
    }

    @Test
    fun splitComparesWithPr() {
        fun split(pr: Double?, avg: Double?, name: String? = null) = Alerts.split("P1", name, "Pinar", 130.0, pr, avg, 5.0, es)
        assertEquals(AlertView("P1 · 2:10", "-0:08 PR\n+0:10 Media", Tone.BETTER), split(-8.0, 10.0))
        assertEquals("P1 · 2:10 Curvas", split(-8.0, 10.0, "Curvas").title) // el tiempo antes que el nombre
        assertEquals(Tone.NEUTRAL, split(5.0, -20.0).tone)
        assertEquals(Tone.WORSE, split(6.0, -20.0).tone)
        assertEquals(Tone.BETTER, split(null, -20.0).tone)
        assertEquals(AlertView("P1 · 2:10", "Pinar", Tone.INFO), split(null, null))
    }

    @Test
    fun finishWithoutPrComparesWithAverage() {
        assertEquals(AlertView("5:40 Pinar", "Mejor: -0:12 Media\n+0:09 PR", Tone.BETTER), end(340.0, 9.0, -12.0))
        assertEquals(AlertView("5:50 Pinar", "Igual: -0:02 Media\n+0:19 PR", Tone.NEUTRAL), end(350.0, 19.0, -2.0))
        assertEquals(AlertView("6:20 Pinar", "Peor: +0:28 Media\n+0:49 PR", Tone.WORSE), end(380.0, 49.0, 28.0))
        assertEquals(AlertView("5:48 Pinar", "Primera pasada guardada", Tone.INFO), end(348.0, null, null))
        assertEquals("Primera pasada", end(348.0, null, null, saved = false).detail)
    }

    @Test
    fun newPrIsGoldAndVoidedIsPurple() {
        assertEquals(AlertView("★ ¡NUEVO PR! 5:24", "-0:07 PR\nPinar", Tone.HIGHLIGHT), end(324.0, -7.0, -28.0, newPr = true))
        assertEquals(AlertView("✖ Anulado", "fuera del trazado\nPinar", Tone.VOID), Alerts.voided("Pinar", AbortReason.OFF_COURSE, es))
    }

    @Test
    fun severalFinishesTogether() {
        val a = Finish("Puerto", 2084.0, 46.0, 10.0, false)
        val b = Finish("Rampa", 370.0, -5.0, -9.0, true)
        assertEquals(AlertView("★ ¡NUEVO PR!", "34:44 Puerto\n★ 6:10 Rampa", Tone.HIGHLIGHT), Alerts.finished(listOf(a, b), 5.0, es))
        assertEquals(Tone.INFO, Alerts.finished(listOf(a, a), 5.0, es).tone)
    }

    @Test
    fun samplesCoverEveryColourInBothLanguages() {
        for (l in Lang.entries) assertEquals(Tone.entries.toSet() - Tone.NONE, Alerts.samples(l).map { it.tone }.toSet())
    }
}
