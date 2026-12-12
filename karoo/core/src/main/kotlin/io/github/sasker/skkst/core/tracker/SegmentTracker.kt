package io.github.sasker.skkst.core.tracker

import io.github.sasker.skkst.core.geo.Geo
import io.github.sasker.skkst.core.geo.LocalProjection
import io.github.sasker.skkst.core.geo.SegProj
import io.github.sasker.skkst.core.model.AbortReason
import io.github.sasker.skkst.core.model.Segment
import kotlin.math.abs
import kotlin.math.ceil
import kotlin.math.hypot
import kotlin.math.max
import kotlin.math.min

/** Posición GPS. [timeS] en segundos (epoch o cualquier reloj monótono). */
data class Fix(val timeS: Double, val lat: Double, val lon: Double)

/** Tolerancias. Mismos valores por defecto que `MatchOptions` en Python. */
data class TrackerOptions(
    val gateHalfWidthM: Double = 30.0,
    val corridorM: Double = 35.0,
    val offCourseGraceS: Double = 15.0,
    val maxFixGapM: Double = 250.0,
    val searchWindowM: Double = 400.0,
    val profileStepM: Double = 25.0,
    val minTimeoutS: Double = 1800.0,
    /**
     * La salida se confirma al avanzar esto por el segmento (aviso, pitido, campos). Si el intento se
     * anula antes, no era una salida (cruzar la línea de lado en un cruce, ir al revés) y se descarta
     * sin evento. El tiempo cuenta igualmente desde la línea. Igual que `start_confirm_m` en Python.
     */
    val startConfirmM: Double = 20.0,
)

/** Geometría del segmento precalculada en metros locales (origen = inicio). Se crea una vez por segmento. */
class SegmentGeometry(val segment: Segment) {
    val proj = LocalProjection(segment.start.lat, segment.start.lon)
    private val n = segment.polyline.size
    val xs = DoubleArray(n) { proj.x(segment.polyline[it][1]) }
    val ys = DoubleArray(n) { proj.y(segment.polyline[it][0]) }
    val cum = DoubleArray(n).also { c ->
        for (i in 1 until n) c[i] = c[i - 1] + hypot(xs[i] - xs[i - 1], ys[i] - ys[i - 1])
    }
    val length = cum[n - 1]
    val startU = Geo.bearingUnit(segment.start.bearing)
    val endX = proj.x(segment.end.lon)
    val endY = proj.y(segment.end.lat)
    val endU = Geo.bearingUnit(segment.end.bearing)
    val cpX = DoubleArray(segment.checkpoints.size) { proj.x(segment.checkpoints[it].lon) }
    val cpY = DoubleArray(segment.checkpoints.size) { proj.y(segment.checkpoints[it].lat) }
    val cpDist = DoubleArray(segment.checkpoints.size) { segment.checkpoints[it].distM }
    /** Distancias de los parciales, en orden. */
    val splitDist = DoubleArray(segment.splits.size) { segment.splits[it].distM }.also { it.sort() }

    private val sp = SegProj()

    /**
     * Proyecta P sobre el trazado hacia delante desde el tramo [fromIdx], considerando solo tramos que
     * empiezan antes de fromProgress + window (para que un trazado que vuelve sobre sí mismo no salte).
     * Escribe progreso, separación e índice en [out].
     */
    fun project(x: Double, y: Double, fromIdx: Int, fromProgress: Double, windowM: Double, out: Projection) {
        var bestD = Double.POSITIVE_INFINITY
        var bestP = 0.0
        var bestK = fromIdx
        val limit = fromProgress + windowM
        var k = max(0, fromIdx - 1)
        while (k < xs.size - 1 && cum[k] <= limit) {
            Geo.pointSegmentDistance(x, y, xs[k], ys[k], xs[k + 1], ys[k + 1], sp)
            if (sp.dist < bestD) {
                bestD = sp.dist
                bestP = cum[k] + sp.t * (cum[k + 1] - cum[k])
                bestK = k
            }
            k++
        }
        out.progress = bestP
        out.offset = bestD
        out.index = bestK
    }

    class Projection {
        var progress = 0.0
        var offset = 0.0
        var index = 0
    }
}

/** Resultado de un intento. [startS] en el mismo reloj que los fixes. */
data class EffortResult(
    val segmentId: String,
    val segmentVersion: Int,
    val startS: Double,
    val elapsedS: Double,
    val completed: Boolean,
    val abortReason: AbortReason? = null,
    val timeProfile: List<Double>? = null,
    val profileStepM: Double = 25.0,
)

sealed interface TrackerEvent {
    val tracker: SegmentTracker
    data class Started(override val tracker: SegmentTracker, val startS: Double) : TrackerEvent
    data class Finished(override val tracker: SegmentTracker, val effort: EffortResult) : TrackerEvent
}

/** Metros hasta fiarse del todo de tu ritmo para la proyección. */
private const val PROJECTION_TRUST_M = 300.0

/** Paso por el parcial [index] (desde 0) con [elapsedS] desde la salida. */
data class SplitPass(val index: Int, val elapsedS: Double)

/**
 * Máquina de estados de UN segmento, alimentada fix a fix. Traducción en streaming de
 * `tools/src/sk_kst/matcher.py` (mismo orden de comprobaciones y mismos umbrales):
 *
 *   IDLE ──cruza la línea de salida (en sentido del segmento)──► ACTIVE
 *   ACTIVE ──checkpoints en orden + cruza la meta──► completado
 *   ACTIVE ──checkpoint saltado / fuera del pasillo > gracia / timeout──► abortado
 */
class SegmentTracker(val geometry: SegmentGeometry, private val o: TrackerOptions = TrackerOptions()) {
    val segment get() = geometry.segment
    val isActive get() = active
    /** Intento en curso y ya confirmado (ha avanzado [TrackerOptions.startConfirmM] por el segmento). */
    val isConfirmed get() = active && confirmed

    private val g = geometry
    private val sp = SegProj()
    private val pr = SegmentGeometry.Projection()
    private val timeout = o.minTimeoutS + g.length / 1.0

    // Fix anterior (en metros locales).
    private var hasPrev = false
    private var px = 0.0
    private var py = 0.0
    private var pt = 0.0

    // Estado del intento activo.
    private var active = false
    private var confirmed = false
    private var startS = 0.0
    private var lastT = 0.0
    var progressMax = 0.0
        private set
    private var segIdx = 0
    private var nextCp = 0
    private var offSince = Double.NaN
    private val sampleDist = ArrayList<Double>()
    private val sampleTime = ArrayList<Double>()
    /** Tiempos de paso por los parciales ya cruzados en este intento. */
    private val splitTimes = ArrayList<Double>()
    private val pendingSplits = ArrayDeque<SplitPass>()

    /** Siguiente paso por un parcial pendiente de avisar (después de [onFix]), o null. */
    fun pollSplit(): SplitPass? = pendingSplits.removeFirstOrNull()

    /** Olvida el fix anterior (cuando el tracker deja de recibir fixes por estar lejos). */
    fun forgetPrevious() {
        if (!active) hasPrev = false
    }

    fun onFix(fix: Fix): TrackerEvent? = onFixXY(g.proj.x(fix.lon), g.proj.y(fix.lat), fix.timeS)

    private fun onFixXY(x: Double, y: Double, t: Double): TrackerEvent? {
        if (!hasPrev) {
            remember(x, y, t)
            return null
        }
        val x0 = px; val y0 = py; val t0 = pt
        remember(x, y, t)

        if (!active) {
            if (hypot(x - x0, y - y0) > o.maxFixGapM) return null
            val f = crossing(x0, y0, x, y, 0.0, 0.0, g.startU.x, g.startU.y) ?: return null
            begin(t0 + f * (t - t0))
            // El mismo tramo que cruza la salida se procesa ya como primer paso activo (como en Python).
        }
        return step(x0, y0, t0, x, y, t) ?: confirmIfReady()
    }

    /** Started en cuanto se ha avanzado lo bastante por el segmento (una sola vez por intento). */
    private fun confirmIfReady(): TrackerEvent? {
        if (!active || confirmed || progressMax < o.startConfirmM) return null
        confirmed = true
        return TrackerEvent.Started(this, startS)
    }

    /** Fin de la actividad (grabación detenida): un intento en curso queda abortado. */
    fun onRideStopped(): TrackerEvent? {
        hasPrev = false
        if (!active) return null
        return abort(AbortReason.RIDE_STOPPED, lastT)
    }

    private fun remember(x: Double, y: Double, t: Double) {
        px = x; py = y; pt = t; hasPrev = true
    }

    private fun begin(s: Double) {
        active = true
        confirmed = false
        startS = s
        lastT = s
        progressMax = 0.0
        segIdx = 0
        nextCp = 0
        offSince = Double.NaN
        sampleDist.clear(); sampleTime.clear()
        sampleDist.add(0.0); sampleTime.add(0.0)
        splitTimes.clear(); pendingSplits.clear()
    }

    private fun step(x0: Double, y0: Double, t0: Double, x1: Double, y1: Double, t1: Double): TrackerEvent? {
        lastT = t1
        // 1. Checkpoints atravesados en este tramo (pueden ser varios con fixes espaciados).
        while (nextCp < g.cpX.size) {
            Geo.pointSegmentDistance(g.cpX[nextCp], g.cpY[nextCp], x0, y0, x1, y1, sp)
            if (sp.dist > o.corridorM) break
            nextCp++
        }
        // 2. Meta: todos los checkpoints y haber avanzado casi hasta el final.
        if (nextCp == g.cpX.size) {
            val f = crossing(x0, y0, x1, y1, g.endX, g.endY, g.endU.x, g.endU.y)
            if (f != null && progressMax >= g.length - max(100.0, o.corridorM * 2)) {
                val endS = t0 + f * (t1 - t0)
                val elapsed = endS - startS
                sampleDist.add(g.length); sampleTime.add(elapsed)
                return finish(EffortResult(
                    segment.id, segment.version, startS, elapsed, completed = true,
                    timeProfile = resample(elapsed), profileStepM = o.profileStepM,
                ))
            }
        }
        // 3. Progreso y pasillo.
        g.project(x1, y1, segIdx, progressMax, o.searchWindowM, pr)
        segIdx = pr.index
        if (pr.offset > o.corridorM) {
            if (offSince.isNaN()) offSince = t1
            if (t1 - offSince > o.offCourseGraceS) return abort(AbortReason.OFF_COURSE, t1)
        } else {
            offSince = Double.NaN
            if (pr.progress > progressMax) {
                val d0 = progressMax
                val e0 = sampleTime.last()
                progressMax = pr.progress
                sampleDist.add(progressMax); sampleTime.add(t1 - startS)
                // Parciales cruzados en este avance: tiempo interpolado en su distancia exacta.
                while (splitTimes.size < g.splitDist.size && progressMax >= g.splitDist[splitTimes.size]) {
                    val d = g.splitDist[splitTimes.size]
                    val f = if (progressMax > d0) (d - d0) / (progressMax - d0) else 1.0
                    val at = e0 + f.coerceIn(0.0, 1.0) * (t1 - startS - e0)
                    pendingSplits.addLast(SplitPass(splitTimes.size, at))
                    splitTimes.add(at)
                }
            }
        }
        // 4. Checkpoint saltado y 5. timeout.
        if (nextCp < g.cpX.size && progressMax > g.cpDist[nextCp] + max(2 * o.corridorM, 75.0)) {
            return abort(AbortReason.MISSED_CHECKPOINT, t1)
        }
        if (t1 - startS > timeout) return abort(AbortReason.TIMEOUT, t1)
        return null
    }

    private fun abort(reason: AbortReason, atS: Double): TrackerEvent? {
        if (progressMax < o.startConfirmM) {
            active = false // no llegó a recorrer el segmento: no era una salida, sin evento
            return null
        }
        return finish(EffortResult(
            segment.id, segment.version, startS, max(0.0, atS - startS), completed = false,
            abortReason = reason, profileStepM = o.profileStepM,
        ))
    }

    private fun finish(e: EffortResult): TrackerEvent {
        active = false
        return TrackerEvent.Finished(this, e)
    }

    /** Tiempo transcurrido en cada múltiplo de step (y en length), monótono no decreciente. */
    private fun resample(elapsed: Double): List<Double> {
        val n = max(1, ceil(g.length / o.profileStepM).toInt())
        val xs = sampleDist.toDoubleArray()
        val ts = sampleTime.toDoubleArray()
        val out = DoubleArray(n + 1) { k -> Geo.interp(xs, ts, min(k * o.profileStepM, g.length)) }
        out[0] = 0.0
        out[n] = elapsed
        for (k in 1..n) out[k] = max(out[k], out[k - 1])
        return out.toList()
    }

    // --- Estado en vivo (para los campos del Karoo) ----------------------------------------------

    /**
     * Métricas del intento activo, o null si no hay intento en curso. Los deltas frente al PR y a
     * Media 6 se dan siempre; proyección y fantasma usan la [reference] elegida en los ajustes.
     */
    fun live(refs: SegmentRefs, reference: Reference = Reference.PR): LiveStatus? {
        if (!active || !confirmed) return null
        val elapsed = lastT - startS
        val progress = progressMax
        val ref = if (reference == Reference.AVERAGE) refs.average ?: refs.pr else refs.pr
        val refAt = ref?.timeAt(progress)
        val k = splitTimes.size
        val lastD = if (k > 0) g.splitDist[k - 1] else null
        return LiveStatus(
            segment = segment,
            elapsedS = elapsed,
            progressM = progress,
            remainingM = max(0.0, g.length - progress),
            prS = refs.pr?.totalS,
            deltaS = refs.pr?.let { elapsed - it.timeAt(progress) },
            averageS = refs.average?.totalS,
            averageCount = refs.averageCount,
            deltaAverageS = refs.average?.let { elapsed - it.timeAt(progress) },
            projectedS = if (ref != null && refAt != null) projection(ref, refAt, elapsed, progress) else null,
            ghostProgressM = ref?.progressAt(elapsed),
            offCourse = !offSince.isNaN(),
            splitsPassed = k,
            lastSplitS = splitTimes.lastOrNull(),
            lastSplitDeltaS = lastD?.let { d -> refs.pr?.let { splitTimes[k - 1] - it.timeAt(d) } },
            lastSplitDeltaAverageS = lastD?.let { d -> refs.average?.let { splitTimes[k - 1] - it.timeAt(d) } },
            nextSplitInM = if (k < g.splitDist.size) max(0.0, g.splitDist[k] - progress) else null,
        )
    }

    /**
     * Proyección: lo que llevas + lo que le queda a la referencia desde aquí, escalado por tu ritmo
     * medio frente a ella en lo recorrido (si llevas un 20 % menos de tiempo que el PR en este punto,
     * lo que queda también se supone un 20 % más rápido; el reparto por terreno sale del perfil de la
     * referencia). Al principio el ritmo pesa poco: hasta [PROJECTION_TRUST_M] pasa de «ritmo de la
     * referencia» a «tu ritmo».
     *
     * Comparado con «lo que llevas + lo que le queda a la referencia» (lo que hacía antes), con las
     * pasadas reales a ×1 el error medio baja de 79 s a 65 s, y a ×2 (ritmo muy distinto) de 270 s a 53 s.
     */
    private fun projection(ref: TimeRef, refAt: Double, elapsed: Double, progress: Double): Double {
        val left = max(0.0, ref.totalS - refAt)
        if (refAt < 1.0) return elapsed + left
        val pace = (elapsed / refAt).coerceIn(0.33, 3.0)
        val trust = min(1.0, progress / PROJECTION_TRUST_M)
        return elapsed + left * (1.0 + trust * (pace - 1.0))
    }

    /**
     * Fracción f∈(0,1] del tramo p0→p1 en que se cruza la línea de paso con origen O y rumbo u
     * (solo en el sentido de u y dentro del semiancho de la puerta), o null si no la cruza.
     */
    private fun crossing(
        x0: Double, y0: Double, x1: Double, y1: Double,
        ox: Double, oy: Double, ux: Double, uy: Double,
    ): Double? {
        val a0 = (x0 - ox) * ux + (y0 - oy) * uy
        val a1 = (x1 - ox) * ux + (y1 - oy) * uy
        if (!(a0 < 0.0 && 0.0 <= a1)) return null
        val l0 = -(x0 - ox) * uy + (y0 - oy) * ux
        val l1 = -(x1 - ox) * uy + (y1 - oy) * ux
        val f = -a0 / (a1 - a0)
        return if (abs(l0 + f * (l1 - l0)) > o.gateHalfWidthM) null else f
    }
}

/** Métricas en vivo del segmento activo. */
data class LiveStatus(
    val segment: Segment,
    val elapsedS: Double,
    val progressM: Double,
    val remainingM: Double,
    /** Tiempo del PR (null si no hay). */
    val prS: Double?,
    /** Tiempo actual − tiempo del PR en este mismo punto (negativo = vas mejor). */
    val deltaS: Double?,
    /** Media 6: tiempo medio de las últimas pasadas y cuántas son. */
    val averageS: Double?,
    val averageCount: Int,
    /** Tiempo actual − tiempo medio en este mismo punto (negativo = vas mejor que tu media). */
    val deltaAverageS: Double?,
    /** Tiempo final estimado conservando la diferencia con la referencia elegida (PR o Media 6). */
    val projectedS: Double?,
    /** Dónde iría el fantasma de la referencia elegida con el tiempo transcurrido. */
    val ghostProgressM: Double?,
    val offCourse: Boolean,
    /** Parciales ya pasados en este intento (0 si no hay o aún no se ha llegado al primero). */
    val splitsPassed: Int = 0,
    /** Tiempo de paso por el último parcial, y su diferencia con el PR y la Media 6 en ese punto. */
    val lastSplitS: Double? = null,
    val lastSplitDeltaS: Double? = null,
    val lastSplitDeltaAverageS: Double? = null,
    /** Distancia hasta el siguiente parcial; null si ya no quedan (entonces lo que queda es la meta). */
    val nextSplitInM: Double? = null,
)

/**
 * Perfil temporal de referencia (PR o Media 6) preparado para consultas rápidas: se crea una vez
 * por segmento y se consulta en cada refresco.
 */
class TimeRef(val totalS: Double, stepM: Double, times: List<Double>, lengthM: Double) {
    private val dist = DoubleArray(times.size) { min(it * stepM, lengthM) }
    private val time = times.toDoubleArray()

    /** Tiempo de la referencia al llegar a [progressM]. */
    fun timeAt(progressM: Double) = Geo.interp(dist, time, progressM)

    /** Distancia que llevaba la referencia a los [elapsedS] segundos. */
    fun progressAt(elapsedS: Double) = Geo.interp(time, dist, elapsedS)
}
