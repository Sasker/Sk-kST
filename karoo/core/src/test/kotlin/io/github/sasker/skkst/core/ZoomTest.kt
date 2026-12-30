package io.github.sasker.skkst.core

import io.github.sasker.skkst.core.display.Display
import io.github.sasker.skkst.core.display.Previews
import io.github.sasker.skkst.core.display.ZoomMode
import io.github.sasker.skkst.core.display.ZoomPlanner
import io.github.sasker.skkst.core.display.Zooms
import io.github.sasker.skkst.core.tracker.LiveStatus
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertNotNull
import kotlin.test.assertNull
import kotlin.test.assertTrue

class ZoomTest {
    private val base = Previews.SEQUENCE.filterIsInstance<Display.Active>().first().live // segmento de 3200 m
    private fun at(m: Double, t: Double = m / 3, ghost: Double? = null): LiveStatus =
        base.copy(elapsedS = t, progressM = m, remainingM = 3200 - m, ghostProgressM = ghost)

    @Test
    fun windowFollowsYouAndStopsAtBothEnds() {
        fun range(m: Double) = Zooms.of(at(m), 500.0)!!.let { it.fromM to it.toM }
        assertEquals(0.0 to 600.0, range(0.0))
        assertEquals(0.0 to 600.0, range(90.0))
        assertEquals(900.0 to 1500.0, range(1000.0))
        assertEquals(2600.0 to 3200.0, range(3000.0))
        assertEquals(2600.0 to 3200.0, range(3200.0))
    }

    @Test
    fun positionJumpsEvery25MetersAndTheGhostKeepsItsRealGap() {
        val v = Zooms.of(at(1010.0, ghost = 1050.0), 500.0)!!
        assertEquals(1000.0, v.youM)
        assertEquals(1040.0, v.ghostM)
        assertEquals(v.fromM, Zooms.of(at(1005.0), 500.0)!!.fromM)
    }

    @Test
    fun ghostThatHasFinishedStaysAtTheFinish() {
        val v = Zooms.of(at(3190.0, ghost = 3200.0), 500.0)!!
        assertEquals(3200.0, v.youM)
        assertEquals(v.toM, v.ghostM)
    }

    @Test
    fun shortSegmentsAreShownWhole() {
        val short = at(100.0).let { it.copy(segment = it.segment.copy(lengthM = 800.0)) }
        assertNull(Zooms.of(short, 500.0))
        assertNotNull(Zooms.of(short, 400.0))
    }

    @Test
    fun aheadDependsOnSpeedWithinLimits() {
        assertEquals(400.0, Zooms.aheadFor(0.0))
        assertEquals(720.0, Zooms.aheadFor(4.0))
        assertEquals(1500.0, Zooms.aheadFor(12.0))
    }

    @Test
    fun plannerUsesRecentSpeedAndDoesNotDance() {
        val p = ZoomPlanner()
        var last = p.plan(at(0.0, 0.0))!!
        fun ahead() = last.toM - last.fromM - Zooms.BEHIND_M
        assertEquals(1400.0, ahead()) // sin medida todavía: el ritmo del PR (3200 m en 420 s)
        var m = 0.0
        for (t in 1..60) { m += 4.0; last = p.plan(at(m, t.toDouble()))!! }
        assertEquals(700.0, ahead()) // 4 m/s
        val seen = (61..200).map { t -> m += if (t % 10 < 5) 3.8 else 4.3; last = p.plan(at(m, t.toDouble()))!!; ahead() }
        assertEquals(setOf(700.0), seen.toSet())
        last = p.plan(at(10.0, 2.0))!! // intento nuevo: empieza de cero
        assertEquals(1400.0, ahead())
    }

    @Test
    fun zoomDependsOnTheLengthNotOnTheSpeed() {
        fun ahead(len: Double, prS: Double): Double? {
            val l = at(100.0).let { it.copy(segment = it.segment.copy(lengthM = len), prS = prS) }
            return ZoomPlanner().plan(l)?.let { it.toM - it.fromM - Zooms.BEHIND_M }
        }
        assertNull(ahead(700.0, 300.0))
        assertEquals(500.0, ahead(940.0, 60.0)) // muy rápido, pero no cabe más
        assertEquals(500.0, ahead(940.0, 300.0))
        assertEquals(400.0, ahead(940.0, 900.0))
    }

    @Test
    fun modesShareTheTimeAndTellWhenTheyChange() {
        for (mode in ZoomMode.entries) {
            val zoom = (0 until 180).count { mode.showsZoom(it * 1000L) }
            assertEquals(mapOf(ZoomMode.EVEN to 90, ZoomMode.MORE_ZOOM to 120, ZoomMode.ALWAYS to 180)[mode], zoom)
        }
        for (now in listOf(0L, 9_999L, 10_000L, 19_500L)) {
            val next = now + ZoomMode.EVEN.untilSwitchMs(now)
            assertTrue(ZoomMode.EVEN.showsZoom(now) != ZoomMode.EVEN.showsZoom(next))
            assertEquals(ZoomMode.EVEN.showsZoom(now), ZoomMode.EVEN.showsZoom(next - 1))
        }
    }
}
