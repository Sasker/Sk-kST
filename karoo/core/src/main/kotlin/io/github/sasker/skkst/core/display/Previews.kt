package io.github.sasker.skkst.core.display

import io.github.sasker.skkst.core.model.AbortReason
import io.github.sasker.skkst.core.model.Anchor
import io.github.sasker.skkst.core.model.ElevationProfile
import io.github.sasker.skkst.core.model.Segment
import io.github.sasker.skkst.core.model.Split
import io.github.sasker.skkst.core.tracker.LiveStatus

/**
 * Estados de ejemplo para el editor de páginas del Karoo: rotan para enseñar todos los momentos y
 * colores de cada campo (verde, gris, rojo, nuevo PR, anulado, aproximación).
 */
object Previews {
    /** Subida de 3,2 km con pendiente variable (para el perfil de ejemplo). */
    val SEGMENT: Segment = run {
        val grades = listOf(4, 5, 7, 8, 9, 7, 6, 10, 12, 9, 7, 6, 8, 5, 3, 2)
        val step = 200.0
        val elev = ArrayList<Double>()
        var e = 600.0
        elev += e
        for (g in grades) for (i in 0 until 8) { e += step / 8 * g / 100.0; elev += e }
        Segment(
            id = "000000000000", version = 1, name = "Alto del Pinar", lengthM = 3200.0,
            elevGainM = elev.last() - elev.first(), polyline = listOf(listOf(40.0, -3.7), listOf(40.03, -3.7)),
            start = Anchor(40.0, -3.7, 0.0), end = Anchor(40.03, -3.7, 0.0), checkpoints = emptyList(),
            profile = ElevationProfile(25.0, elev), bbox = listOf(40.0, -3.7, 40.03, -3.7), cell = "ezjm4",
            splits = listOf(Split(1000.0), Split(2000.0)),
        )
    }

    private fun active(elapsed: Double, progress: Double, delta: Double, deltaAvg: Double, off: Boolean = false) =
        Display.Active(LiveStatus(
            segment = SEGMENT, elapsedS = elapsed, progressM = progress, remainingM = SEGMENT.lengthM - progress,
            prS = 420.0, deltaS = delta, averageS = 445.0, averageCount = 6, deltaAverageS = deltaAvg,
            projectedS = 420.0 + delta, ghostProgressM = (progress + delta * 7.6).coerceIn(0.0, SEGMENT.lengthM),
            offCourse = off,
            splitsPassed = SEGMENT.splits.count { it.distM <= progress },
            lastSplitS = if (progress >= 1000.0) elapsed * 0.9 else null,
            lastSplitDeltaS = if (progress >= 1000.0) delta * 0.8 else null,
            lastSplitDeltaAverageS = if (progress >= 1000.0) deltaAvg * 0.8 else null,
            nextSplitInM = SEGMENT.splits.firstOrNull { it.distM > progress }?.let { it.distM - progress },
        ))

    private val approach = Display.Approach(SEGMENT, 180.0, RefSummary(420.0, 445.0, 6))

    private val newPr = Display.Result(
        SEGMENT, completed = true, elapsedS = 405.0, abortReason = null, prBeforeS = 420.0, averageBeforeS = 445.0,
        isNewRecord = true, prNowS = 405.0, averageNowS = 437.0, averageCountNow = 6, untilS = 0.0,
    )

    private val aborted = Display.Result(
        SEGMENT, completed = false, elapsedS = 95.0, abortReason = AbortReason.OFF_COURSE, prBeforeS = 420.0,
        averageBeforeS = 445.0, isNewRecord = false, prNowS = 420.0, averageNowS = 445.0, averageCountNow = 6,
        untilS = 0.0,
    )

    /** Secuencia común: aproximación, por delante (verde), igualado (gris), por detrás (rojo), nuevo PR. */
    val SEQUENCE: List<Display> = listOf(
        approach,
        active(130.0, 1150.0, -12.0, -31.0),
        active(205.0, 1700.0, 3.0, -18.0),
        active(290.0, 2250.0, 14.0, 2.0),
        newPr,
    )

    /** El campo de nombre enseña además el aviso de fuera del trazado y la anulación. */
    val SEGMENT_SEQUENCE: List<Display> = SEQUENCE + listOf(active(150.0, 1200.0, 0.0, 0.0, off = true), aborted)

    /** Límites de ejemplo si el perfil del Karoo no tiene zonas de pulso. */
    private val DEFAULT_HR_ZONES = listOf(120, 140, 155, 170, 190)

    /**
     * Datos de la salida de ejemplo, uno por cada color del desnivel; el pulso recorre las zonas
     * que tenga configuradas el usuario y la marcha pasa por batería bien, baja y crítica. El último
     * ejemplo es una pausa: todo en gris.
     */
    fun ride(profile: RideProfile): List<RideData> {
        val p = if (profile.hrZoneMax.isEmpty()) profile.copy(hrZoneMax = DEFAULT_HR_ZONES) else profile
        val grades = listOf(-12.4, -7.1, -3.2, 1.4, 3.2, 5.4, 8.3, 11.5, 14.6, 17.8, 21.0)
        val temps = listOf(-7.0, 0.0, 6.0, 12.0, 18.0, 23.0, 28.0, 33.0, 38.0)
        val moving = grades.indices.map { i ->
            RideData(
                profile = p,
                heartRate = p.hrZoneMax[i % p.hrZoneMax.size].coerceAtMost(200) - 3,
                grade = GradeReading(grades[i], stale = false),
                speedMs = 14.0 - i * 1.2,
                ascentM = 120.0 + i * 85,
                temperatureC = temps[i % temps.size],
                gear = GearReading(1, 1, 12 - i),
                battery = listOf(ShiftBattery.OK, ShiftBattery.LOW, ShiftBattery.CRITICAL)[i % 3],
            )
        }
        val last = moving[5]
        return moving + last.copy(
            grade = last.grade?.copy(stale = true), battery = ShiftBattery.OK, stale = FieldId.entries.filter { it.ride }.toSet(),
        )
    }

    const val STEP_MS = 2000L

    /** Ejemplo que toca ahora según el reloj: todos los campos del editor muestran el mismo a la vez. */
    fun <T> current(samples: List<T>, nowMs: Long = System.currentTimeMillis()): T =
        samples[((nowMs / STEP_MS) % samples.size).toInt()]

    /** Uno de cada dos ejemplos: alterna las vistas del Perfil zoom. */
    fun evenStep(nowMs: Long = System.currentTimeMillis()): Boolean = (nowMs / STEP_MS) % 2 == 0L

    /** Milisegundos hasta el siguiente cambio de ejemplo (alineado con el reloj). */
    fun untilNextStepMs(nowMs: Long = System.currentTimeMillis()): Long = STEP_MS - nowMs % STEP_MS + 20
}
