package io.github.sasker.skkst.core

import io.github.sasker.skkst.core.model.Pass
import io.github.sasker.skkst.core.model.Record
import io.github.sasker.skkst.core.model.Segment
import io.github.sasker.skkst.core.model.SkKstJson
import io.github.sasker.skkst.core.model.TimeProfile
import io.github.sasker.skkst.core.tracker.Reference
import io.github.sasker.skkst.core.tracker.SegmentRefs
import java.io.File
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertNotNull
import kotlin.test.assertNull

/** Historial de pasadas (Media 6): mismas reglas que `library.apply_efforts` en Python. */
class RecordTest {
    private fun pass(day: Int, timeS: Double) = Pass(
        timeS = timeS,
        achievedAt = "2026-06-%02dT08:00:00Z".format(day),
        source = "test",
        timeProfile = TimeProfile(25.0, listOf(0.0, timeS / 2, timeS)),
    )

    @Test
    fun keepsLastSixChronologicalNotBest() {
        // Días 1 y 2 son los más rápidos; al llegar 8 pasadas, salen ellos (los más antiguos).
        val times = listOf(150.0, 160.0, 250.0, 240.0, 260.0, 230.0, 255.0, 245.0)
        var r = Record.first(1, pass(1, times[0]))
        times.drop(1).forEachIndexed { i, t -> r = r.withPass(pass(i + 2, t)) }
        val recent = r.passes()
        assertEquals(6, recent.size)
        assertEquals("2026-06-03T08:00:00Z", recent.first().achievedAt)
        assertEquals(150.0, r.timeS) // el PR no se pierde aunque su pasada salga de Media 6
        val avg = SegmentRefs.of(r, segment(lengthM = 50.0)).average!!
        assertEquals(times.drop(2).average(), avg.totalS, 1e-9)
    }

    @Test
    fun outOfOrderAndDuplicates() {
        var r = Record.first(1, pass(5, 200.0))
        r = r.withPass(pass(3, 210.0)) // llega una pasada más antigua: se ordena por fecha
        r = r.withPass(pass(5, 200.0)) // la misma pasada otra vez: no se duplica
        assertEquals(listOf("2026-06-03T08:00:00Z", "2026-06-05T08:00:00Z"), r.passes().map { it.achievedAt })
    }

    @Test
    fun legacyRecordWithoutRecent() {
        val legacy = Record(1, 300.0, "2026-06-01T08:00:00Z", "pc", TimeProfile(25.0, listOf(0.0, 150.0, 300.0)))
        assertNull(legacy.recent)
        assertEquals(1, legacy.passes().size)
        assertEquals(2, legacy.withPass(pass(2, 280.0)).passes().size)
    }

    @Test
    fun refsAverageAndReferenceChoice() {
        val seg = segment(lengthM = 50.0)
        val r = Record.first(1, pass(1, 100.0)).withPass(pass(2, 200.0))
        val refs = SegmentRefs.of(r, seg)
        assertEquals(100.0, refs.pr!!.totalS)
        assertEquals(150.0, refs.average!!.totalS)
        assertEquals(75.0, refs.average!!.timeAt(25.0), 1e-9) // media punto a punto: (50 + 100) / 2
        assertEquals(2, refs.averageCount)
        // Otra versión del segmento: sin referencias.
        assertEquals(SegmentRefs.NONE, SegmentRefs.of(r, seg.copy(version = 2)))
        assertNotNull(Reference.valueOf("AVERAGE"))
    }

    @Test
    fun readsRecentFromJson() {
        val json = """{"segment_version":1,"time_s":100,"achieved_at":"2026-06-01T08:00:00Z","source":"a",
            "time_profile":{"step_m":25,"t":[0,100]},
            "recent":[{"time_s":100,"achieved_at":"2026-06-01T08:00:00Z","source":"a","time_profile":{"step_m":25,"t":[0,100]}}]}"""
        assertEquals(1, SkKstJson.decodeFromString<Record>(json).recent!!.size)
    }

    private fun segment(lengthM: Double): Segment {
        val any = File(sharedDir, "fixtures/tracker/perfect.json").readText()
        val root = SkKstJson.parseToJsonElement(any).let { it as kotlinx.serialization.json.JsonObject }
        return SkKstJson.decodeFromJsonElement(Segment.serializer(), root["segment"]!!).copy(lengthM = lengthM, version = 1)
    }
}
