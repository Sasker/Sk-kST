package io.github.sasker.skkst.core.display

import io.github.sasker.skkst.core.TimeFormat
import io.github.sasker.skkst.core.model.AbortReason
import io.github.sasker.skkst.core.model.Segment
import io.github.sasker.skkst.core.tracker.Reference
import kotlin.math.abs
import kotlin.math.max
import kotlin.math.roundToInt

/** Campos numéricos/de texto (el perfil es gráfico y va aparte). typeId = el de extension_info.xml.
 *  Sus etiquetas, en cada idioma, están en [Texts]. */
enum class FieldId(val typeId: String, /** Dato de la salida (sensores del Karoo), no del segmento. */ val ride: Boolean = false) {
    SEGMENT("segment"),
    TIME("time"),
    PR("pr"),
    DELTA_PR("delta-pr"),
    PROJECTION("projection"),
    REMAINING("remaining"),
    AVERAGE("average"),
    DELTA_AVERAGE("delta-average"),
    SPLIT("split-delta"),
    HEART_RATE("ride-hr", ride = true),
    GRADE("ride-grade", ride = true),
    SPEED("ride-speed", ride = true),
    ASCENT("ride-ascent", ride = true),
    TEMPERATURE("ride-temperature", ride = true),
    GEAR("ride-gear", ride = true),
}

/**
 * Versión para una casilla de campo compuesto: etiqueta corta (respetando las especiales, como
 * "AL INICIO") y sin línea secundaria ("6 pasadas", "antes 7:00"): todo el sitio para el número.
 */
fun FieldView.forCell(id: FieldId, t: UiText) = copy(label = if (label == t.label(id)) t.short(id) else label, sub = null)

/**
 * Color de fondo de campos y avisos, con un solo significado cada uno: mejor (verde), casi igual
 * (gris), peor (rojo), nuevo PR (dorado), información (azul) y anulado o a punto de anularse (morado).
 */
enum class Tone { NONE, BETTER, NEUTRAL, WORSE, HIGHLIGHT, INFO, VOID }

/** Lo que pinta un campo: cabecera, valor grande, línea secundaria opcional y color. */
data class FieldView(
    val label: String,
    val value: String,
    val sub: String? = null,
    val tone: Tone = Tone.NONE,
    /** Fondo de los datos de la salida (zonas, desnivel…); manda sobre [tone]. */
    val swatch: Swatch? = null,
)

/** Formato de cada campo en cada momento (especificación: docs/CAMPOS.md). */
object Fields {
    const val NONE = "--"

    fun render(id: FieldId, d: Display, s: DisplaySettings, ride: RideData = RideData()): FieldView =
        with(Texts.of(s.lang)) { if (id.ride) ride(id, ride, s) else renderIn(id, d, s) }

    /** Datos de la salida: no dependen del segmento, solo del último valor del sensor. */
    private fun UiText.ride(id: FieldId, r: RideData, s: DisplaySettings): FieldView {
        val (value, swatch) = when (id) {
            FieldId.HEART_RATE -> r.heartRate?.let { "$it" to RideColors.heartRate(it, r.profile.hrZoneMax) }
            FieldId.GRADE -> r.grade?.let {
                "${signed(it.percent, 1, decimalSep)}%" to if (it.stale) Swatch.MUTED else RideColors.grade(it.percent)
            }
            FieldId.SPEED -> r.speedMs?.let { decimal(it * if (s.metric) 3.6 else 2.2369363, 1, decimalSep) to null }
            FieldId.ASCENT -> r.ascentM?.let { decimal(if (r.profile.metricElevation) it else it * 3.28084, 0, decimalSep) to null }
            FieldId.TEMPERATURE -> r.temperatureC?.let {
                "${signed(if (r.profile.metricTemperature) it else it * 1.8 + 32, 0, decimalSep)}°" to RideColors.temperature(it)
            }
            FieldId.GEAR -> r.gear?.rear?.let { rear ->
                // Con un solo plato basta el piñón; con dos o más, "2-9".
                val front = r.gear.front?.takeIf { (r.gear.frontMax ?: it) > 1 }
                (if (front != null) "$front-$rear" else "$rear") to RideColors.battery(r.battery)
            } ?: (NONE to RideColors.battery(r.battery))
            else -> null
        } ?: (NONE to null)
        // Un dato que no es de ahora va en gris, salvo que haya que avisar de la batería del cambio.
        val old = id in r.stale && value != NONE && (id != FieldId.GEAR || swatch == null)
        return FieldView(label(id), value, swatch = if (old) Swatch.MUTED else swatch)
    }

    private fun UiText.renderIn(id: FieldId, d: Display, s: DisplaySettings): FieldView = when (id) {
        FieldId.SEGMENT -> segment(d, s)
        FieldId.TIME -> view(id, when (d) {
            is Display.Active -> TimeFormat.elapsed(d.live.elapsedS)
            is Display.Result -> TimeFormat.elapsed(d.elapsedS)
            else -> NONE
        })
        FieldId.PR -> when (d) {
            is Display.Approach -> view(id, d.refs.prS?.let(TimeFormat::elapsed) ?: noPr)
            is Display.Active -> view(id, d.live.prS?.let(TimeFormat::elapsed) ?: noPr)
            is Display.Result -> FieldView(label(id), d.prNowS?.let(TimeFormat::elapsed) ?: noPr,
                if (d.isNewRecord && d.prBeforeS != null) before(TimeFormat.elapsed(d.prBeforeS)) else null,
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
            is Display.Approach -> FieldView(atStart, km(d.distanceM, s))
            is Display.Active -> view(id, km(d.live.remainingM, s))
            is Display.Result -> view(id, if (d.completed) km(0.0, s) else NONE)
            else -> view(id, NONE)
        }
        FieldId.AVERAGE -> when (d) {
            is Display.Approach -> average(d.refs.averageS, d.refs.averageCount)
            is Display.Active -> average(d.live.averageS, d.live.averageCount)
            is Display.Result -> average(d.averageNowS, d.averageCountNow)
            else -> view(id, NONE)
        }
        FieldId.SPLIT -> split(d, s)
        FieldId.DELTA_AVERAGE -> when (d) {
            is Display.Active -> delta(id, d.live.deltaAverageS, s)
            is Display.Result -> delta(id, if (d.completed) d.averageBeforeS?.let { d.elapsedS - it } else null, s)
            else -> view(id, NONE)
        }
        else -> view(id, NONE) // los de la salida van por [ride]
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
    fun km(m: Double, metric: Boolean, sep: Char = ','): String =
        decimal(if (metric) m / 1000 else m / 1609.344, 2, sep)

    fun km(m: Double, s: DisplaySettings): String = km(m, s.metric, Texts.of(s.lang).decimalSep)

    /** Distancia dentro de un texto ("quedan 1,50 km", "próximo · 3,40 km"): con unidad para no confundir. */
    fun distance(m: Double, metric: Boolean, sep: Char = ','): String = km(m, metric, sep) + if (metric) " km" else " mi"

    fun distance(m: Double, s: DisplaySettings): String = distance(m, s.metric, Texts.of(s.lang).decimalSep)

    fun abortText(r: AbortReason?, lang: Lang = Lang.ES) = Texts.of(lang).abortReason(r)

    private fun UiText.segment(d: Display, s: DisplaySettings): FieldView {
        val label = label(FieldId.SEGMENT)
        return when (d) {
            Display.NotRiding -> FieldView(label, "Sk-kST", noActivity)
            is Display.Far -> if (d.next != null && d.distanceM != null) {
                FieldView(label, d.next.name, nextAt(distance(d.distanceM, s)))
            } else FieldView(label, noSegmentsNear)
            is Display.Approach -> FieldView(label, d.segment.name, inDistance(distance(d.distanceM, s)))
            is Display.Active -> if (d.live.offCourse) {
                FieldView(label, d.live.segment.name, backOnCourse, Tone.VOID)
            } else FieldView(label, d.live.segment.name, summary(d.live.segment, s))
            is Display.Result -> if (!d.completed) {
                FieldView(label, voided, "${d.segment.name} · ${abortReason(d.abortReason)}", Tone.VOID)
            } else if (d.isNewRecord) {
                FieldView(label, newPr(TimeFormat.elapsed(d.elapsedS)), d.segment.name, Tone.HIGHLIGHT)
            } else {
                val vsPr = d.prBeforeS?.let { " · ${TimeFormat.delta(d.elapsedS - it)} PR" } ?: ""
                FieldView(label, "✔ ${TimeFormat.elapsed(d.elapsedS)}$vsPr", d.segment.name)
            }
        }
    }

    private fun UiText.projection(d: Display, s: DisplaySettings): FieldView {
        val id = FieldId.PROJECTION
        return when (d) {
            is Display.Approach -> view(id, refTotal(d.refs.prS, d.refs.averageS, s)?.let(TimeFormat::elapsed) ?: NONE)
            is Display.Active -> {
                val p = d.live.projectedS ?: return view(id, NONE)
                val ref = refTotal(d.live.prS, d.live.averageS, s)
                FieldView(label(id), TimeFormat.elapsed(p), tone = tone(ref?.let { p - it }, s.colorThresholdS))
            }
            is Display.Result -> if (d.completed) {
                val ref = refTotal(d.prBeforeS, d.averageBeforeS, s)
                FieldView(label(id), TimeFormat.elapsed(d.elapsedS), tone = tone(ref?.let { d.elapsedS - it }, s.colorThresholdS))
            } else view(id, NONE)
            else -> view(id, NONE)
        }
    }

    /**
     * Parcial: antes del primero, lo que falta hasta él; después, la diferencia con el PR (o con la
     * Media 6 si no hay PR) en el último parcial pasado, fija hasta el siguiente, y debajo lo que queda.
     */
    private fun UiText.split(d: Display, s: DisplaySettings): FieldView {
        val id = FieldId.SPLIT
        return when (d) {
            is Display.Approach -> d.segment.splits.size.let { n ->
                FieldView(label(id), NONE, if (n == 0) noSplits else splitsCount(n))
            }
            is Display.Active -> {
                val l = d.live
                if (l.segment.splits.isEmpty()) return FieldView(label(id), NONE, noSplits)
                val k = l.splitsPassed
                if (k == 0) return FieldView(label(id), km(l.nextSplitInM ?: l.remainingM, s), toSplit(1))
                val next = l.nextSplitInM?.let { splitIn(k + 1, distance(it, s)) } ?: finishIn(distance(l.remainingM, s))
                val (delta, ref) = if (l.lastSplitDeltaS != null) l.lastSplitDeltaS to "PR" else l.lastSplitDeltaAverageS to "AVG"
                val value = delta?.let(TimeFormat::delta) ?: l.lastSplitS?.let(TimeFormat::elapsed) ?: NONE
                FieldView(splitHeader(k, ref), value, next, tone(delta, s.colorThresholdS))
            }
            else -> view(id, NONE)
        }
    }

    private fun refTotal(prS: Double?, averageS: Double?, s: DisplaySettings) =
        if (s.reference == Reference.AVERAGE) averageS ?: prS else prS

    private fun UiText.delta(id: FieldId, deltaS: Double?, s: DisplaySettings) =
        if (deltaS == null) view(id, NONE) else FieldView(label(id), TimeFormat.delta(deltaS), tone = tone(deltaS, s.colorThresholdS))

    /** Media 6: el tiempo grande y el nº de pasadas en la línea secundaria. */
    private fun UiText.average(avgS: Double?, count: Int) =
        if (avgS == null || count == 0) FieldView(label(FieldId.AVERAGE), noData)
        else FieldView(label(FieldId.AVERAGE), TimeFormat.elapsed(avgS), passes(count))

    private fun summary(seg: Segment, s: DisplaySettings): String {
        val gain = if (s.metric) "+${seg.elevGainM.roundToInt()} m" else "+${(seg.elevGainM * 3.28084).roundToInt()} ft"
        return "${distance(seg.lengthM, s)} · $gain"
    }

    private fun UiText.view(id: FieldId, value: String) = FieldView(label(id), value)

    /** Con signo y sin "-0". */
    private fun signed(v: Double, digits: Int, sep: Char): String {
        val abs = decimal(abs(v), digits, sep)
        return if (v < 0 && abs.any { it in '1'..'9' }) "-$abs" else abs
    }

    private fun decimal(v: Double, digits: Int, sep: Char): String =
        "%.${digits}f".format(java.util.Locale.ROOT, max(0.0, v)).replace('.', sep)
}
