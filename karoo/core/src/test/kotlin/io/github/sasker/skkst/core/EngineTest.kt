package io.github.sasker.skkst.core

import io.github.sasker.skkst.core.geo.Geohash
import io.github.sasker.skkst.core.geo.LocalProjection
import io.github.sasker.skkst.core.model.Record
import io.github.sasker.skkst.core.model.Segment
import io.github.sasker.skkst.core.model.SkKstJson
import io.github.sasker.skkst.core.tracker.CellSource
import io.github.sasker.skkst.core.tracker.EngineEvent
import io.github.sasker.skkst.core.tracker.Fix
import io.github.sasker.skkst.core.tracker.LiveStatus
import io.github.sasker.skkst.core.tracker.RecordStore
import io.github.sasker.skkst.core.tracker.SegmentEngine
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.double
import kotlinx.serialization.json.jsonPrimitive
import java.io.File
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertNotNull
import kotlin.test.assertTrue

class EngineTest {
    private fun fixture(name: String): Pair<Segment, List<Fix>> {
        val root = Json.parseToJsonElement(File(sharedDir, "fixtures/tracker/$name.json").readText()).jsonObject
        val seg = SkKstJson.decodeFromJsonElement(Segment.serializer(), root["segment"]!!)
        val fixes = root["track"]!!.jsonArray.map { p ->
            val a = p.jsonArray
            Fix(a[0].jsonPrimitive.double, a[1].jsonPrimitive.double, a[2].jsonPrimitive.double)
        }
        return seg to fixes
    }

    private class MemoryRecords : RecordStore {
        val map = HashMap<String, Record>()
        override fun get(segmentId: String) = map[segmentId]
        override fun put(segmentId: String, record: Record) { map[segmentId] = record }
    }

    private fun engineFor(vararg segments: Segment, records: RecordStore = MemoryRecords()): Pair<SegmentEngine, MutableList<String>> {
        val byCell = segments.groupBy { it.cell }
        val loaded = mutableListOf<String>()
        val source = CellSource { cell -> loaded += cell; byCell[cell].orEmpty() }
        return SegmentEngine(source, records) to loaded
    }

    @Test
    fun completesAndStoresRecord() {
        val (seg, fixes) = fixture("perfect")
        val records = MemoryRecords()
        val (engine, loaded) = engineFor(seg, records = records)
        val events = fixes.flatMap { engine.onFix(it) } + engine.onRideStopped()

        assertTrue(events[0] is EngineEvent.Started)
        val done = events[1] as EngineEvent.Completed
        assertTrue(done.isNewRecord)
        assertEquals(250.3, done.effort.elapsedS, 0.1)
        assertEquals(250.3, records.map[seg.id]!!.timeS, 0.1)
        assertEquals(2, events.size)
        // Solo se carga el vecindario de la celda (9 celdas) y una vez por cambio de celda.
        assertEquals(engine.stats.cellChanges * 9, loaded.size.toLong())
        assertTrue(Geohash.encode(seg.start.lat, seg.start.lon) in loaded)
    }

    @Test
    fun projectionTrustsYourPaceOnlyGradually() {
        // Segunda vuelta (10 m/s frente a un PR de 8 m/s, termina en 200 s). A los 150 m solo lleva
        // la mitad de confianza en el ritmo: entre «ritmo de PR» (≈ 246 s) y «tu ritmo» (200 s).
        val (seg, fixes) = fixture("two_laps")
        val (engine, _) = engineFor(seg)
        val early = ArrayList<Double>()
        var completed = 0
        for (f in fixes) {
            for (e in engine.onFix(f)) if (e is EngineEvent.Completed) completed++
            val live = engine.live() ?: continue
            if (completed == 1 && live.progressM in 140.0..160.0) early += live.projectedS!!
        }
        assertTrue(early.isNotEmpty())
        early.forEach { assertTrue(it in 218.0..228.0, "$it") }
    }

    @Test
    fun liveDeltaProjectionAndGhostAgainstPr() {
        // Dos vueltas: la primera (8 m/s, 250 s) fija el PR; en la segunda (10 m/s, 200 s) vamos por delante.
        val (seg, fixes) = fixture("two_laps")
        val (engine, _) = engineFor(seg)
        var midLap2: LiveStatus? = null
        var completed = 0
        for (f in fixes) {
            for (e in engine.onFix(f)) if (e is EngineEvent.Completed) completed++
            val live = engine.live()
            if (completed == 1 && live != null && midLap2 == null && live.progressM >= 1000.0) midLap2 = live
        }
        val live = assertNotNull(midLap2)
        // En 1000 m: PR ≈ 125 s, ahora ≈ 100 s → delta ≈ −25 s.
        // Proyección = ahora + lo que le faltaba al PR desde aquí, a tu ritmo: vas al 80 % del tiempo
        // del PR (100 / 125), así que 100 + 0,8 × (250 − 125) ≈ 200 s, que es lo que acaba haciendo.
        assertEquals(-25.0, live.deltaS!!, 1.5)
        assertEquals(200.0, live.projectedS!!, 2.0)
        // El fantasma (8 m/s) va por detrás de nosotros: ≈ 100 s × 8 m/s = 800 m.
        assertEquals(800.0, live.ghostProgressM!!, 15.0)
        // length_m del JSON (haversine, redondeado a 0,1 m) y la longitud en proyección local difieren en cm.
        assertEquals(seg.lengthM - live.progressM, live.remainingM, 0.5)
    }

    @Test
    fun everyCompletedPassFeedsMedia6() {
        // Dos vueltas (8 y 10 m/s, en el mismo reloj): ambas entran en el historial, no solo el PR.
        val (seg, fixes) = fixture("two_laps")
        val records = MemoryRecords()
        val (engine, _) = engineFor(seg, records = records)
        val completed = fixes.flatMap { engine.onFix(it) }.filterIsInstance<EngineEvent.Completed>()
        assertEquals(2, completed.size)
        assertEquals(null, completed[0].previousAverageS)
        assertEquals(completed[0].effort.elapsedS, completed[1].previousAverageS!!, 1e-9)
        val rec = records.map[seg.id]!!
        assertEquals(2, rec.passes().size)
        assertEquals((250.3 + 200.2) / 2, engine.refsFor(seg).average!!.totalS, 0.2)
        assertEquals(200.2, rec.timeS, 0.1)
    }

    @Test
    fun noPrMeansNoDelta() {
        val (seg, fixes) = fixture("perfect")
        val (engine, _) = engineFor(seg)
        var seen: LiveStatus? = null
        for (f in fixes) { engine.onFix(f); engine.live()?.let { seen = it } }
        val live = assertNotNull(seen)
        assertEquals(null, live.deltaS)
        assertEquals(null, live.projectedS)
    }

    @Test
    fun proximityChecksAreSparse() {
        // Aproximación de 5 km hasta la ruta de la fixture: lejos del inicio no se comprueba en cada fix.
        val (seg, fixes) = fixture("perfect")
        val proj = LocalProjection(fixes[0].lat, fixes[0].lon)
        val approach = (0 until 625).map { i ->
            val (lat, lon) = proj.toLatLon(-5000.0 + i * 8.0, 0.0)
            Fix(i.toDouble(), lat, lon)
        }
        val ride = approach + fixes.map { it.copy(timeS = it.timeS + 625.0) }
        val (engine, _) = engineFor(seg)
        val events = ride.flatMap { engine.onFix(it) }

        assertTrue(events.any { it is EngineEvent.Completed })
        val st = engine.stats
        // ~1200 fixes: las comprobaciones de proximidad se concentran cerca del inicio.
        assertTrue(st.proximityChecks < st.fixes / 5, "comprobaciones=${st.proximityChecks} fixes=${st.fixes}")
        // El tracker solo trabaja cerca y durante el segmento (≈ 40 s despierto + 250 s activo).
        assertTrue(st.trackerSteps < 400, "pasos=${st.trackerSteps}")
    }

    @Test
    fun noSegmentsMeansAlmostNoWork() {
        val (_, fixes) = fixture("perfect")
        val (engine, _) = engineFor()
        fixes.forEach { engine.onFix(it) }
        assertEquals(0L, engine.stats.trackerSteps)
        assertTrue(engine.stats.proximityChecks <= engine.stats.cellChanges)
    }
}
