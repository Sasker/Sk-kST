package io.github.sasker.skkst.core

import io.github.sasker.skkst.core.display.DisplaySettings
import io.github.sasker.skkst.core.display.Display
import io.github.sasker.skkst.core.display.FieldId
import io.github.sasker.skkst.core.display.Fields
import io.github.sasker.skkst.core.display.Tone
import io.github.sasker.skkst.core.geo.Geohash
import io.github.sasker.skkst.core.model.Anchor
import io.github.sasker.skkst.core.model.Checkpoint
import io.github.sasker.skkst.core.model.ElevationProfile
import io.github.sasker.skkst.core.model.Record
import io.github.sasker.skkst.core.model.Segment
import io.github.sasker.skkst.core.model.SkKstJson
import io.github.sasker.skkst.core.model.Split
import io.github.sasker.skkst.core.tracker.CellSource
import io.github.sasker.skkst.core.tracker.EngineEvent
import io.github.sasker.skkst.core.tracker.EngineOptions
import io.github.sasker.skkst.core.tracker.Fix
import io.github.sasker.skkst.core.tracker.LiveStatus
import io.github.sasker.skkst.core.tracker.OverlapPriority
import io.github.sasker.skkst.core.tracker.RecordStore
import io.github.sasker.skkst.core.tracker.SegmentEngine
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.double
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import java.io.File
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertNotNull
import kotlin.test.assertNull
import kotlin.test.assertTrue

class SplitsTest {
    /** Dos vueltas a "Esquina U" (2000 m): la primera a 8 m/s fija el PR, la segunda va a 10 m/s. */
    private fun twoLaps(): Pair<Segment, List<Fix>> {
        val root = Json.parseToJsonElement(File(sharedDir, "fixtures/tracker/two_laps.json").readText()).jsonObject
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

    private fun engine(vararg segs: Segment, options: EngineOptions = EngineOptions()): SegmentEngine {
        val byCell = segs.groupBy { it.cell }
        return SegmentEngine(CellSource { byCell[it].orEmpty() }, MemoryRecords(), options)
    }

    @Test
    fun splitEventsWithDeltasAgainstPr() {
        val (base, fixes) = twoLaps()
        val seg = base.copy(splits = listOf(Split(500.0, "Uno"), Split(1500.0)))
        val e = engine(seg)
        val splits = mutableListOf<EngineEvent.Split>()
        var liveAfterFirst: LiveStatus? = null
        var laps = 0
        for (f in fixes) {
            for (ev in e.onFix(f)) {
                if (ev is EngineEvent.Split) splits += ev
                if (ev is EngineEvent.Completed) laps++
            }
            val l = e.live()
            if (laps == 1 && liveAfterFirst == null && l != null && l.splitsPassed == 1) liveAfterFirst = l
        }
        assertEquals(4, splits.size, "$splits")
        // Vuelta 1 (8 m/s): sin PR todavía.
        assertEquals(listOf(0, 1), splits.take(2).map { it.index })
        assertEquals(62.5, splits[0].elapsedS, 1.0)
        assertEquals(187.5, splits[1].elapsedS, 1.5)
        assertNull(splits[0].deltaPrS)
        // Vuelta 2 (10 m/s): 50 s en el P1 (−12,5 s frente al PR) y el tramo P1→P2 en 100 s (−25 s).
        assertEquals(50.0, splits[2].elapsedS, 1.0)
        assertEquals(-12.5, splits[2].deltaPrS!!, 1.0)
        assertEquals(100.0, splits[3].sectorS, 1.5)
        assertEquals(-25.0, splits[3].sectorDeltaPrS!!, 1.5)

        val live = assertNotNull(liveAfterFirst)
        assertEquals(-12.5, live.lastSplitDeltaS!!, 1.0)
        assertTrue(live.nextSplitInM!! in 900.0..1000.0, "${live.nextSplitInM}")

        // Campo Parcial: delta del último parcial, en verde, y lo que falta hasta el siguiente.
        val v = Fields.render(FieldId.SPLIT, Display.Active(live), DisplaySettings())
        assertEquals("P1 · Δ PR", v.label)
        assertTrue(v.value == "-0:12" || v.value == "-0:13", v.value)
        assertEquals(Tone.BETTER, v.tone)
        assertTrue(v.sub!!.startsWith("P2 en"), v.sub)
    }

    @Test
    fun splitFieldBeforeFirstSplitAndWithoutSplits() {
        val (base, fixes) = twoLaps()
        val e = engine(base.copy(splits = listOf(Split(800.0))))
        var early: LiveStatus? = null
        for (f in fixes) {
            e.onFix(f)
            val l = e.live()
            if (l != null && l.progressM in 200.0..300.0) { early = l; break }
        }
        val l = assertNotNull(early)
        val v = Fields.render(FieldId.SPLIT, Display.Active(l), DisplaySettings())
        assertEquals("PARCIAL", v.label)
        assertEquals("hasta P1", v.sub)
        val none = Fields.render(FieldId.SPLIT, Display.Active(l.copy(segment = base)), DisplaySettings())
        assertEquals("sin parciales", none.sub)
    }

    /** Segundo tramo recto de "Esquina U" (de 1200 a 1800 m): un segmento dentro del otro. */
    private fun inner(base: Segment): Segment {
        val a = listOf(40.40182, -3.682286)
        val b = listOf(40.407216, -3.682286)
        return Segment(
            id = "inner0000000", version = 1, name = "Recta", lengthM = 600.0, elevGainM = 0.0,
            polyline = listOf(a, b), start = Anchor(a[0], a[1], 0.0), end = Anchor(b[0], b[1], 0.0),
            checkpoints = listOf(Checkpoint(40.403618, -3.682286, 200.0), Checkpoint(40.405417, -3.682286, 400.0)),
            profile = ElevationProfile(25.0, List(25) { 0.0 }), bbox = listOf(a[0], a[1], b[0], b[1]),
            cell = Geohash.encode(a[0], a[1]),
        ).also { check(base.id != it.id) }
    }

    private fun shownAt1500(priority: OverlapPriority): String {
        val (base, fixes) = twoLaps()
        val e = engine(base, inner(base), options = EngineOptions(overlap = priority))
        for (f in fixes) {
            e.onFix(f)
            val l = e.live() ?: continue
            if (l.segment.id == base.id && l.progressM >= 1500.0 || l.segment.name == "Recta" && l.progressM >= 300.0) {
                return l.segment.name
            }
        }
        error("no llegó")
    }

    @Test
    fun overlapPriority() {
        assertEquals("Recta", shownAt1500(OverlapPriority.FIRST_TO_END))
        assertEquals("Esquina U", shownAt1500(OverlapPriority.LONGEST))
        assertEquals("Esquina U", shownAt1500(OverlapPriority.FIRST_STARTED))
    }
}
