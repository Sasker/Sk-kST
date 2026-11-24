package io.github.sasker.skkst.core

import io.github.sasker.skkst.core.model.AbortReason
import io.github.sasker.skkst.core.model.Segment
import io.github.sasker.skkst.core.model.SkKstJson
import io.github.sasker.skkst.core.tracker.EffortResult
import io.github.sasker.skkst.core.tracker.Fix
import io.github.sasker.skkst.core.tracker.SegmentGeometry
import io.github.sasker.skkst.core.tracker.SegmentTracker
import io.github.sasker.skkst.core.tracker.TrackerEvent
import kotlinx.serialization.Serializable
import kotlinx.serialization.SerialName
import java.io.File
import kotlin.math.abs
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertTrue
import kotlin.test.fail

@Serializable
private data class Expected(
    val status: String,
    @SerialName("abort_reason") val abortReason: String?,
    @SerialName("start_s") val startS: Double,
    @SerialName("elapsed_s") val elapsedS: Double,
    @SerialName("time_profile") val timeProfile: List<Double>?,
)

@Serializable
private data class Fixture(
    val name: String,
    val description: String,
    val segment: Segment,
    val track: List<List<Double>>,
    val expected: List<Expected>,
)

/**
 * Paridad con la implementación de referencia en Python (`matcher.py`): mismas entradas →
 * mismos intentos, tiempos y perfiles. Las fixtures las genera `python -m sk_kst.fixtures`.
 */
class ParityTest {
    private val fixtures = File(sharedDir, "fixtures/tracker").listFiles { f -> f.extension == "json" }!!
        .sortedBy { it.name }
        .map { SkKstJson.decodeFromString<Fixture>(it.readText()) }

    @Test
    fun allScenariosMatchPython() {
        assertTrue(fixtures.size >= 9, "faltan fixtures")
        val failures = fixtures.mapNotNull { fx -> runCatching { check(fx) }.exceptionOrNull()?.let { "${fx.name}: ${it.message}" } }
        if (failures.isNotEmpty()) fail(failures.joinToString("\n"))
    }

    private fun check(fx: Fixture) {
        val tracker = SegmentTracker(SegmentGeometry(fx.segment))
        val got = ArrayList<EffortResult>()
        for ((t, lat, lon) in fx.track) {
            (tracker.onFix(Fix(t, lat, lon)) as? TrackerEvent.Finished)?.let { got += it.effort }
        }
        (tracker.onRideStopped() as? TrackerEvent.Finished)?.let { got += it.effort }

        assertEquals(fx.expected.size, got.size, "número de intentos")
        for ((e, g) in fx.expected.zip(got)) {
            assertEquals(e.status, if (g.completed) "completed" else "aborted", "estado")
            assertEquals(e.abortReason, g.abortReason?.wire(), "motivo")
            assertClose(e.startS, g.startS, "inicio")
            assertClose(e.elapsedS, g.elapsedS, "tiempo")
            if (e.timeProfile == null) {
                assertEquals(null, g.timeProfile, "perfil")
            } else {
                val gp = g.timeProfile ?: error("falta el perfil")
                assertEquals(e.timeProfile.size, gp.size, "longitud del perfil")
                e.timeProfile.zip(gp).forEachIndexed { i, (a, b) -> assertClose(a, b, "perfil[$i]") }
            }
        }
    }

    private fun assertClose(expected: Double, actual: Double, what: String) {
        if (abs(expected - actual) > 1e-3) fail("$what: Python=$expected Kotlin=$actual")
    }

    private fun AbortReason.wire() = when (this) {
        AbortReason.MISSED_CHECKPOINT -> "missed_checkpoint"
        AbortReason.OFF_COURSE -> "off_course"
        AbortReason.RIDE_STOPPED -> "ride_stopped"
        AbortReason.TIMEOUT -> "timeout"
    }
}
