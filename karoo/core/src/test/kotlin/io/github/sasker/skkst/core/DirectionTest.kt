package io.github.sasker.skkst.core

import io.github.sasker.skkst.core.display.Display
import io.github.sasker.skkst.core.display.DisplaySettings
import io.github.sasker.skkst.core.display.DisplayModel
import io.github.sasker.skkst.core.geo.Geohash
import io.github.sasker.skkst.core.geo.LocalProjection
import io.github.sasker.skkst.core.model.Anchor
import io.github.sasker.skkst.core.model.Checkpoint
import io.github.sasker.skkst.core.model.ElevationProfile
import io.github.sasker.skkst.core.model.Record
import io.github.sasker.skkst.core.model.Segment
import io.github.sasker.skkst.core.tracker.CellSource
import io.github.sasker.skkst.core.tracker.EngineEvent
import io.github.sasker.skkst.core.tracker.Fix
import io.github.sasker.skkst.core.tracker.RecordStore
import io.github.sasker.skkst.core.tracker.SegmentEngine
import kotlin.math.hypot
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertTrue

/**
 * Sentido de la marcha en la salida y en la aproximación. Reproduce (con coordenadas inventadas)
 * lo que pasó en la salida real del 2026-11-28 en "Cementerio Up":
 *  - la salida buena llega por una calle lateral y gira ~100° justo en la línea;
 *  - a la vuelta se pasa por el inicio al revés y se gira por una calle casi paralela a la línea,
 *    que se cruza de lado a ~21 m del centro: eso no debe ser una salida.
 */
class DirectionTest {
    private val lat0 = 40.0
    private val lon0 = -3.0
    private val proj = LocalProjection(lat0, lon0)

    private fun ll(x: Double, y: Double) = proj.toLatLon(x, y) // (lat, lon)

    /** Segmento recto hacia el este (rumbo 90°), 1 km, checkpoints cada 200 m. */
    private val segment: Segment = run {
        val pts = (0..10).map { ll(it * 100.0, 0.0) }
        val (endLat, endLon) = pts.last()
        Segment(
            id = "dir", version = 1, name = "Este", lengthM = 1000.0, elevGainM = 0.0,
            polyline = pts.map { listOf(it.first, it.second) },
            start = Anchor(lat0, lon0, 90.0), end = Anchor(endLat, endLon, 90.0),
            checkpoints = (1..4).map { val (a, b) = ll(it * 200.0, 0.0); Checkpoint(a, b, it * 200.0) },
            profile = ElevationProfile(25.0, List(41) { 100.0 }),
            bbox = listOf(lat0, lon0, endLat, endLon), cell = Geohash.encode(lat0, lon0),
        )
    }

    private class Records : RecordStore {
        val map = HashMap<String, Record>()
        override fun get(segmentId: String) = map[segmentId]
        override fun put(segmentId: String, record: Record) { map[segmentId] = record }
    }

    private fun engine() = SegmentEngine(CellSource { c -> if (c == segment.cell) listOf(segment) else emptyList() }, Records())

    /** Fixes a 1 Hz recorriendo los puntos (x, y) dados a [speed] m/s. */
    private fun ride(vararg xy: Pair<Double, Double>, speed: Double = 6.0, t0: Double = 1000.0): List<Fix> {
        val out = ArrayList<Fix>()
        var t = t0
        for (k in 0 until xy.size - 1) {
            val (ax, ay) = xy[k]
            val (bx, by) = xy[k + 1]
            val len = hypot(bx - ax, by - ay)
            val n = maxOf(1, (len / speed).toInt())
            for (i in 0 until n) {
                val f = i.toDouble() / n
                val (lat, lon) = ll(ax + f * (bx - ax), ay + f * (by - ay))
                out += Fix(t, lat, lon); t += 1.0
            }
        }
        val (lat, lon) = ll(xy.last().first, xy.last().second)
        out += Fix(t, lat, lon)
        return out
    }

    @Test
    fun startFromSideStreetWithSharpTurnCounts() {
        // Llega por el sur (rumbo norte) y gira al este en el inicio: salida buena.
        val e = engine()
        val events = ride(0.0 to -400.0, 0.0 to -3.0, 3.0 to 0.0, 1100.0 to 0.0).flatMap { e.onFix(it) }
        assertTrue(events[0] is EngineEvent.Started, "$events")
        assertTrue(events.any { it is EngineEvent.Completed }, "$events")
    }

    @Test
    fun crossingTheLineSidewaysIsNotAStart() {
        // Vuelve del este al revés por el segmento, pasa el inicio, y gira por una calle que corre
        // casi junto a la línea de salida (avanzando apenas 7 m mientras se aleja 70 m de lado).
        val e = engine()
        val events = ride(600.0 to 0.0, -4.0 to 1.0, -5.0 to -3.0, 3.0 to -70.0, 8.0 to -400.0).flatMap { e.onFix(it) } +
            e.onRideStopped()
        assertEquals(emptyList(), events, "no debe haber salida, anulación ni pasada")
    }

    @Test
    fun noApproachWhenRidingTheSegmentBackwards() {
        // Ida y vuelta: a la vuelta se recorre el segmento al revés hacia su inicio.
        val e = engine()
        val state = DisplayModel(e, DisplaySettings(approachRadiusM = 250.0))
        val back = ride(1200.0 to 0.0, -300.0 to 0.0)
        var sawApproach = false
        for (f in back) {
            state.onEvents(e.onFix(f), f.timeS)
            if (state.current(f, f.timeS) is Display.Approach) sawApproach = true
        }
        assertFalse(sawApproach, "al ir al revés no hay aproximación ni aviso de 100 m")
    }

    @Test
    fun approachFromSideStreetStillWarns() {
        val e = engine()
        val state = DisplayModel(e, DisplaySettings(approachRadiusM = 250.0))
        var approachAt: Double? = null
        for (f in ride(0.0 to -400.0, 0.0 to -3.0, 3.0 to 0.0, 300.0 to 0.0)) {
            state.onEvents(e.onFix(f), f.timeS)
            val d = state.current(f, f.timeS)
            if (d is Display.Approach && approachAt == null) approachAt = d.distanceM
        }
        assertTrue(approachAt != null && approachAt!! in 200.0..250.0, "aproximación desde unos 250 m: $approachAt")
    }
}
