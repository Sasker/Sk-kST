package io.github.sasker.skkst.core.display

import io.github.sasker.skkst.core.geo.Geo
import io.github.sasker.skkst.core.model.AbortReason
import io.github.sasker.skkst.core.model.Segment
import io.github.sasker.skkst.core.tracker.EngineEvent
import io.github.sasker.skkst.core.tracker.Fix
import io.github.sasker.skkst.core.tracker.LiveStatus
import io.github.sasker.skkst.core.tracker.Reference
import io.github.sasker.skkst.core.tracker.SegmentEngine

/** Ajustes que afectan a lo que muestran los campos (ver docs/CAMPOS.md). */
data class DisplaySettings(
    val colorThresholdS: Double = 5.0,
    val reference: Reference = Reference.PR,
    val resultHoldS: Double = 30.0,
    val approachRadiusM: Double = 250.0,
    val metric: Boolean = true,
    /** Idioma de los textos (el del Karoo). */
    val lang: Lang = Lang.ES,
)

/** Resumen de referencias de un segmento (PR y Media 6). */
data class RefSummary(val prS: Double?, val averageS: Double?, val averageCount: Int)

/** Lo que hay que mostrar ahora mismo. Ver los "momentos" en docs/CAMPOS.md. */
sealed interface Display {
    /** No se está grabando ninguna actividad. */
    data object NotRiding : Display

    /** Lejos: sin segmento activo ni inicio dentro del radio de aproximación. */
    data class Far(val next: Segment?, val distanceM: Double?) : Display

    /** Aproximación: el inicio de [segment] está a [distanceM]. */
    data class Approach(val segment: Segment, val distanceM: Double, val refs: RefSummary) : Display

    /** Dentro de un segmento. */
    data class Active(val live: LiveStatus) : Display

    /** Resultado del último intento, visible hasta [untilS]. */
    data class Result(
        val segment: Segment,
        val completed: Boolean,
        val elapsedS: Double,
        val abortReason: AbortReason?,
        val prBeforeS: Double?,
        val averageBeforeS: Double?,
        val isNewRecord: Boolean,
        val prNowS: Double?,
        val averageNowS: Double?,
        val averageCountNow: Int,
        val untilS: Double,
    ) : Display
}

/**
 * Máquina de "momentos" de los campos: combina el motor (segmento activo, próximo inicio) con el
 * resultado del último intento, que se mantiene [DisplaySettings.resultHoldS] salvo que empiece otro
 * segmento (en ese caso manda el segmento activo, al instante).
 */
class DisplayModel(private val engine: SegmentEngine, var settings: DisplaySettings = DisplaySettings()) {
    private var result: Display.Result? = null

    fun onEvents(events: List<EngineEvent>, nowS: Double) {
        for (e in events) when (e) {
            is EngineEvent.Started -> result = null
            is EngineEvent.Split -> Unit
            is EngineEvent.Completed -> {
                val passes = e.record.passes()
                result = Display.Result(
                    segment = e.segment,
                    completed = true,
                    elapsedS = e.effort.elapsedS,
                    abortReason = null,
                    prBeforeS = e.previousRecord?.timeS,
                    averageBeforeS = e.previousAverageS,
                    isNewRecord = e.isNewRecord,
                    prNowS = e.record.timeS,
                    averageNowS = passes.sumOf { it.timeS } / passes.size,
                    averageCountNow = passes.size,
                    untilS = nowS + settings.resultHoldS,
                )
            }
            is EngineEvent.Aborted -> {
                val refs = refs(e.segment)
                result = Display.Result(
                    segment = e.segment, completed = false, elapsedS = e.effort.elapsedS,
                    abortReason = e.effort.abortReason, prBeforeS = refs.prS, averageBeforeS = refs.averageS,
                    isNewRecord = false, prNowS = refs.prS, averageNowS = refs.averageS,
                    averageCountNow = refs.averageCount, untilS = nowS + settings.resultHoldS,
                )
            }
        }
    }

    /** Estado actual. [fix] es la última posición (para la distancia al próximo inicio). */
    fun current(fix: Fix?, nowS: Double): Display {
        engine.live()?.let { return Display.Active(it) }
        result?.let { r -> if (nowS < r.untilS) return r else result = null }
        val next = engine.next ?: return Display.Far(null, null)
        val d = fix?.let { Geo.haversine(it.lat, it.lon, next.segment.start.lat, next.segment.start.lon) }
            ?: next.distanceM
        // Solo hay aproximación (y aviso de los 100 m) si vas hacia el inicio en el sentido del segmento.
        return if (d <= settings.approachRadiusM && next.approachable) Display.Approach(next.segment, d, refs(next.segment))
        else Display.Far(next.segment, d)
    }

    fun refs(segment: Segment): RefSummary {
        val r = engine.refsFor(segment)
        return RefSummary(r.pr?.totalS, r.average?.totalS, r.averageCount)
    }
}
