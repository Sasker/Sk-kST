package io.github.sasker.skkst.core.display

import io.github.sasker.skkst.core.TimeFormat
import io.github.sasker.skkst.core.model.AbortReason
import io.github.sasker.skkst.core.model.Segment
import io.github.sasker.skkst.core.tracker.Reference
import kotlin.math.abs
import kotlin.math.max
import kotlin.math.roundToInt

/** Campos numéricos/de texto (el perfil es gráfico y va aparte). typeId = el de extension_info.xml. */
enum class FieldId(val typeId: String, val label: String, /** Etiqueta en las casillas de los compuestos. */ val short: String) {
    SEGMENT("segment", "SEGMENTO", "SEGMENTO"),
    TIME("time", "TIEMPO", "TIEMPO"),
    PR("pr", "PR", "PR"),
    DELTA_PR("delta-pr", "Δ PR", "Δ PR"),
    PROJECTION("projection", "PROYECCIÓN", "PROY."),
    REMAINING("remaining", "RESTANTE", "RESTA"),
    AVERAGE("average", "MEDIA 6", "AVG"),
    DELTA_AVERAGE("delta-average", "Δ MEDIA 6", "Δ AVG"),
}

/**
 * Versión para una casilla de campo compuesto: etiqueta corta (respetando las especiales, como
 * "AL INICIO") y sin línea secundaria ("6 pasadas", "antes 7:00"): todo el sitio para el número.
 */
fun FieldView.forCell(id: FieldId) = copy(label = if (label == id.label) id.short else label, sub = null)

/** Color de fondo del campo. */
enum class Tone { NONE, BETTER, NEUTRAL, WORSE, HIGHLIGHT }

/** Lo que pinta un campo: cabecera, valor grande, línea secundaria opcional y color. */
data class FieldView(val label: String, val value: String, val sub: String? = null, val tone: Tone = Tone.NONE)

/** Formato de cada campo en cada momento (especificación: docs/CAMPOS.md). */
object Fields {
    const val NONE = "--"

    fun render(id: FieldId, d: Display, s: DisplaySettings): FieldView = when (id) {
        FieldId.SEGMENT -> segment(d, s)
        FieldId.TIME -> view(id, when (d) {
            is Display.Active -> TimeFormat.elapsed(d.live.elapsedS)
            is Display.Result -> TimeFormat.elapsed(d.elapsedS)
            else -> NONE
        })
        FieldId.PR -> when (d) {
            is Display.Approach -> view(id, d.refs.prS?.let(TimeFormat::elapsed) ?: "sin PR")
            is Display.Active -> view(id, d.live.prS?.let(TimeFormat::elapsed) ?: "sin PR")
            is Display.Result -> FieldView(id.label, d.prNowS?.let(TimeFormat::elapsed) ?: "sin PR",
                if (d.isNewRecord && d.prBeforeS != null) "antes ${TimeFormat.elapsed(d.prBeforeS)}" else null,
                if (d.isNewRecord) Tone.HIGHLIGHT else Tone.NONE)
            else -> view(id, NONE)
        }
        FieldId.DELTA_PR -> when (d) {
            is Display.Active -> delta(id, d.live.deltaS, s)
            is Display.Result -> delta(id, if (d.completed) d.prBeforeS?.let { d.elapsedS - it } else null, s)
            else -> view(id, NONE)
        }
        FieldId.PROJECTION -> projection(d, s)
        FieldId.REMAINING -> when (d) {
            is Display.Approach -> FieldView("AL INICIO", km(d.distanceM, s.metric))
            is Display.Active -> view(id, km(d.live.remainingM, s.metric))
            is Display.Result -> view(id, if (d.completed) km(0.0, s.metric) else NONE)
            else -> view(id, NONE)
        }
        FieldId.AVERAGE -> when (d) {
            is Display.Approach -> average(d.refs.averageS, d.refs.averageCount)
            is Display.Active -> average(d.live.averageS, d.live.averageCount)
            is Display.Result -> average(d.averageNowS, d.averageCountNow)
            else -> view(id, NONE)
        }
        FieldId.DELTA_AVERAGE -> when (d) {
            is Display.Active -> delta(id, d.live.deltaAverageS, s)
            is Display.Result -> delta(id, if (d.completed) d.averageBeforeS?.let { d.elapsedS - it } else null, s)
            else -> view(id, NONE)
        }
    }

    fun tone(deltaS: Double?, thresholdS: Double): Tone = when {
        deltaS == null -> Tone.NONE
        abs(deltaS) <= thresholdS -> Tone.NEUTRAL
        deltaS < 0 -> Tone.BETTER
        else -> Tone.WORSE
    }

    /**
     * Distancia para el valor de un campo: siempre en km (o millas) con 2 decimales y **sin unidad**,
     * para dejar sitio a los números: 250 m → "0,25", 1,5 km → "1,50".
     */
    fun km(m: Double, metric: Boolean): String = decimal(if (metric) m / 1000 else m / 1609.344, 2)

    /** Distancia dentro de un texto ("quedan 1,50 km", "próximo · 3,40 km"): con unidad para no confundir. */
    fun distance(m: Double, metric: Boolean): String = km(m, metric) + if (metric) " km" else " mi"

    fun abortText(r: AbortReason?) = when (r) {
        AbortReason.OFF_COURSE -> "fuera del trazado"
        AbortReason.MISSED_CHECKPOINT -> "checkpoint saltado"
        AbortReason.TIMEOUT -> "tiempo máximo"
        AbortReason.RIDE_STOPPED, null -> "actividad detenida"
    }

    private fun segment(d: Display, s: DisplaySettings): FieldView {
        val label = FieldId.SEGMENT.label
        return when (d) {
            Display.NotRiding -> FieldView(label, "Sk-kST", "sin actividad")
            is Display.Far -> if (d.next != null && d.distanceM != null) {
                FieldView(label, d.next.name, "próximo · ${distance(d.distanceM, s.metric)}")
            } else FieldView(label, "Sin segmentos cerca")
            is Display.Approach -> FieldView(label, d.segment.name, "en ${distance(d.distanceM, s.metric)}")
            is Display.Active -> if (d.live.offCourse) {
                FieldView(label, d.live.segment.name, "⚠ Vuelve al trazado", Tone.WORSE)
            } else FieldView(label, d.live.segment.name, summary(d.live.segment, s.metric))
            is Display.Result -> if (!d.completed) {
                FieldView(label, "✖ Anulado", "${d.segment.name} · ${abortText(d.abortReason)}", Tone.WORSE)
            } else if (d.isNewRecord) {
                FieldView(label, "✔ ¡NUEVO PR! ${TimeFormat.elapsed(d.elapsedS)}", d.segment.name, Tone.HIGHLIGHT)
            } else {
                val vsPr = d.prBeforeS?.let { " · ${TimeFormat.delta(d.elapsedS - it)} PR" } ?: ""
                FieldView(label, "✔ ${TimeFormat.elapsed(d.elapsedS)}$vsPr", d.segment.name)
            }
        }
    }

    private fun projection(d: Display, s: DisplaySettings): FieldView {
        val id = FieldId.PROJECTION
        return when (d) {
            is Display.Approach -> view(id, refTotal(d.refs.prS, d.refs.averageS, s)?.let(TimeFormat::elapsed) ?: NONE)
            is Display.Active -> {
                val p = d.live.projectedS ?: return view(id, NONE)
                val ref = refTotal(d.live.prS, d.live.averageS, s)
                FieldView(id.label, TimeFormat.elapsed(p), tone = tone(ref?.let { p - it }, s.colorThresholdS))
            }
            is Display.Result -> if (d.completed) {
                val ref = refTotal(d.prBeforeS, d.averageBeforeS, s)
                FieldView(id.label, TimeFormat.elapsed(d.elapsedS), tone = tone(ref?.let { d.elapsedS - it }, s.colorThresholdS))
            } else view(id, NONE)
            else -> view(id, NONE)
        }
    }

    private fun refTotal(prS: Double?, averageS: Double?, s: DisplaySettings) =
        if (s.reference == Reference.AVERAGE) averageS ?: prS else prS

    private fun delta(id: FieldId, deltaS: Double?, s: DisplaySettings) =
        if (deltaS == null) view(id, NONE) else FieldView(id.label, TimeFormat.delta(deltaS), tone = tone(deltaS, s.colorThresholdS))

    /** Media 6: el tiempo grande y el nº de pasadas en la línea secundaria. */
    private fun average(avgS: Double?, count: Int) =
        if (avgS == null || count == 0) FieldView(FieldId.AVERAGE.label, "sin datos")
        else FieldView(FieldId.AVERAGE.label, TimeFormat.elapsed(avgS), if (count == 1) "1 pasada" else "$count pasadas")

    private fun summary(seg: Segment, metric: Boolean): String {
        val gain = if (metric) "+${seg.elevGainM.roundToInt()} m" else "+${(seg.elevGainM * 3.28084).roundToInt()} ft"
        return "${distance(seg.lengthM, metric)} · $gain"
    }

    private fun view(id: FieldId, value: String) = FieldView(id.label, value)

    private fun decimal(v: Double, digits: Int): String =
        "%.${digits}f".format(java.util.Locale.ROOT, max(0.0, v)).replace('.', ',')
}
