package io.github.sasker.skkst.core.tracker

import io.github.sasker.skkst.core.geo.Geo
import io.github.sasker.skkst.core.geo.Geohash
import io.github.sasker.skkst.core.model.Pass
import io.github.sasker.skkst.core.model.Record
import io.github.sasker.skkst.core.model.Segment
import io.github.sasker.skkst.core.model.TimeProfile
import java.time.Instant
import java.time.ZoneOffset
import java.time.format.DateTimeFormatter
import kotlin.math.abs
import kotlin.math.atan2
import kotlin.math.cos
import kotlin.math.hypot

/** Origen de los segmentos de una celda (en el Karoo: ficheros cells/<geohash>.json.gz). */
fun interface CellSource {
    /** Segmentos cuyo inicio cae en [cell]; lista vacía si no hay. */
    fun load(cell: String): List<Segment>
}

/** PR y últimas pasadas por segmento. El motor los consulta y guarda cada pasada completada. */
interface RecordStore {
    fun get(segmentId: String): Record?
    fun put(segmentId: String, record: Record)
}

/** Referencia que usan la proyección y el fantasma (los deltas frente a PR y Media 6 son fijos). */
enum class Reference { PR, AVERAGE }

/** Qué segmento muestran los campos si hay varios activos a la vez (solapados). */
enum class OverlapPriority {
    /** El que antes termina (lo que menos queda). */
    FIRST_TO_END,
    /** El más largo (p. ej. el puerto entero antes que su último tramo). */
    LONGEST,
    /** El que empezó primero. */
    FIRST_STARTED,
}

data class EngineOptions(
    val tracker: TrackerOptions = TrackerOptions(),
    /** A menos de esta distancia de un inicio, su tracker recibe todos los fixes. */
    val wakeRadiusM: Double = 300.0,
    /** Hasta esta distancia se mira si de verdad vas hacia el inicio (para la aproximación). */
    val approachCheckM: Double = 600.0,
    /** Velocidad máxima supuesta para espaciar las comprobaciones cuando estás lejos. */
    val maxSpeedMps: Double = 25.0,
    val reference: Reference = Reference.PR,
    val overlap: OverlapPriority = OverlapPriority.FIRST_TO_END,
)

sealed interface EngineEvent {
    data class Started(val segment: Segment, val startS: Double) : EngineEvent
    data class Completed(
        val segment: Segment,
        val effort: EffortResult,
        val previousRecord: Record?,
        val isNewRecord: Boolean,
        /** Media 6 antes de esta pasada (null si no había pasadas). */
        val previousAverageS: Double?,
        /** Registro actualizado: PR vigente y nueva Media 6. */
        val record: Record,
    ) : EngineEvent
    data class Aborted(val segment: Segment, val effort: EffortResult) : EngineEvent

    /**
     * Paso por un parcial: [elapsedS] desde la salida y su diferencia con el PR y la Media 6 en ese
     * punto; [sectorS] es el tiempo del tramo desde el parcial anterior (o la salida).
     */
    data class Split(
        val segment: Segment,
        val index: Int,
        val elapsedS: Double,
        val deltaPrS: Double?,
        val deltaAverageS: Double?,
        val sectorS: Double,
        val sectorDeltaPrS: Double?,
    ) : EngineEvent
}

/**
 * Próximo inicio de segmento cercano (para el campo de nombre cuando no hay ninguno activo).
 * [approachable] es false si el inicio te queda detrás o vas por el segmento en sentido contrario:
 * entonces se muestra como "Próximo" pero sin aproximación ni avisos.
 */
data class NextSegment(val segment: Segment, val distanceM: Double, val approachable: Boolean = true)

/** Contadores para medir el coste real en el dispositivo. */
data class EngineStats(
    var fixes: Long = 0,
    var cellChanges: Long = 0,
    var cellLoads: Long = 0,
    var proximityChecks: Long = 0,
    var trackerSteps: Long = 0,
)

/** Referencias de un segmento preparadas para consultas rápidas. */
class SegmentRefs(val pr: TimeRef?, val average: TimeRef?, val averageCount: Int) {
    companion object {
        val NONE = SegmentRefs(null, null, 0)

        fun of(record: Record?, segment: Segment): SegmentRefs {
            if (record == null || record.segmentVersion != segment.version) return NONE
            val pr = TimeRef(record.timeS, record.timeProfile.stepM, record.timeProfile.t, segment.lengthM)
            val passes = record.passes()
            val n = passes.minOf { it.timeProfile.t.size }
            val avgProfile = List(n) { i -> passes.sumOf { it.timeProfile.t[i] } / passes.size }
            val avg = TimeRef(passes.sumOf { it.timeS } / passes.size, passes.last().timeProfile.stepM, avgProfile, segment.lengthM)
            return SegmentRefs(pr, avg, passes.size)
        }
    }
}

/**
 * Motor de segmentos del Karoo. Optimizado para batería:
 *  - Solo mantiene en memoria los segmentos de la celda actual y sus 8 vecinas (geohash-5).
 *  - Lejos de cualquier inicio no hace nada hasta que, a velocidad máxima, podrías haber llegado.
 *  - Cerca de un inicio, solo esos trackers reciben fixes; los activos, siempre.
 */
class SegmentEngine(
    private val cells: CellSource,
    private val records: RecordStore,
    private val options: EngineOptions = EngineOptions(),
    /** Convierte el inicio de un intento (reloj de los fixes) en fecha ISO para el historial. */
    private val isoTime: (Double) -> String = ::isoFromEpochSeconds,
) {
    val stats = EngineStats()

    private var currentCell: String? = null
    private val trackers = LinkedHashMap<String, SegmentTracker>()
    private val awake = HashSet<String>()
    private var nextProximityCheckS = Double.NEGATIVE_INFINITY
    private val refsCache = HashMap<String, SegmentRefs>()
    private val lastSplitS = HashMap<String, Double>() // tiempo de paso por el último parcial de cada intento

    // Últimas posiciones, para saber hacia dónde vas (rumbo medido sobre ~15 m, no punto a punto).
    private val recentLat = DoubleArray(HEADING_FIXES)
    private val recentLon = DoubleArray(HEADING_FIXES)
    private var recentCount = 0
    private var recentHead = 0
    private val projOut = SegmentGeometry.Projection()
    private val verdicts = HashMap<String, Boolean>() // última decisión de aproximación por segmento

    /** Próximo inicio conocido (actualizado en cada comprobación de proximidad). */
    var next: NextSegment? = null
        private set

    fun onFix(fix: Fix): List<EngineEvent> {
        stats.fixes++
        rememberFix(fix)
        val cell = Geohash.encode(fix.lat, fix.lon)
        if (cell != currentCell) loadAround(cell)

        if (fix.timeS >= nextProximityCheckS || awake.isNotEmpty()) checkProximity(fix)

        var events: MutableList<EngineEvent>? = null
        for ((id, t) in trackers) {
            if (!t.isActive && id !in awake) continue
            stats.trackerSteps++
            val ev = t.onFix(fix)
            // Parciales cruzados en este fix, salvo si el intento se acaba de anular (no tapan el «Anulado»).
            val aborted = ev is TrackerEvent.Finished && !ev.effort.completed
            while (true) {
                val sp = t.pollSplit() ?: break
                if (!aborted) (events ?: ArrayList<EngineEvent>(2).also { events = it }).add(splitEvent(t, sp))
            }
            if (ev != null) (events ?: ArrayList<EngineEvent>(2).also { events = it }).add(toEngineEvent(ev))
        }
        return events ?: emptyList()
    }

    /** Grabación detenida: aborta lo que esté en curso. */
    fun onRideStopped(): List<EngineEvent> =
        trackers.values.mapNotNull { it.onRideStopped()?.let(::toEngineEvent) }.also {
            awake.clear()
            nextProximityCheckS = Double.NEGATIVE_INFINITY
        }

    /** Métricas en vivo del segmento activo prioritario (según [EngineOptions.overlap]), o null. */
    fun live(): LiveStatus? {
        val all = trackers.values.filter { it.isConfirmed }.mapNotNull { it.live(refsFor(it.segment), options.reference) }
        return when (options.overlap) {
            OverlapPriority.FIRST_TO_END -> all.minByOrNull { it.remainingM }
            OverlapPriority.LONGEST -> all.maxByOrNull { it.segment.lengthM }
            // Empezó antes = lleva más tiempo dentro (a igualdad, el que antes termina).
            OverlapPriority.FIRST_STARTED -> all.maxWithOrNull(compareBy<LiveStatus> { it.elapsedS }.thenByDescending { it.remainingM })
        }
    }

    private fun splitEvent(t: SegmentTracker, sp: SplitPass): EngineEvent.Split {
        val s = t.segment
        val refs = refsFor(s)
        val d = t.geometry.splitDist[sp.index]
        val prevD = if (sp.index > 0) t.geometry.splitDist[sp.index - 1] else 0.0
        val prevS = if (sp.index > 0) lastSplitS[s.id] ?: 0.0 else 0.0
        lastSplitS[s.id] = sp.elapsedS
        val sector = sp.elapsedS - prevS
        return EngineEvent.Split(
            segment = s,
            index = sp.index,
            elapsedS = sp.elapsedS,
            deltaPrS = refs.pr?.let { sp.elapsedS - it.timeAt(d) },
            deltaAverageS = refs.average?.let { sp.elapsedS - it.timeAt(d) },
            sectorS = sector,
            sectorDeltaPrS = refs.pr?.let { sector - (it.timeAt(d) - it.timeAt(prevD)) },
        )
    }

    fun refsFor(segment: Segment): SegmentRefs =
        refsCache.getOrPut(segment.id) { SegmentRefs.of(records.get(segment.id), segment) }

    fun record(segment: Segment): Record? =
        records.get(segment.id)?.takeIf { it.segmentVersion == segment.version }

    val loadedSegments: Int get() = trackers.size

    /** Segmentos en memoria (celda actual y vecinas): para los POI del mapa. */
    fun segmentsLoaded(): List<Segment> = trackers.values.map { it.segment }

    // --- interno ------------------------------------------------------------------------------

    private fun loadAround(cell: String) {
        stats.cellChanges++
        currentCell = cell
        val wanted = LinkedHashMap<String, Segment>()
        for (c in Geohash.withNeighbors(cell)) {
            stats.cellLoads++
            for (s in cells.load(c)) wanted[s.id] = s
        }
        // Se conservan los trackers existentes (y siempre los activos, aunque su celda ya no esté).
        val keep = trackers.filter { (id, t) -> t.isActive || id in wanted }
        trackers.clear()
        trackers.putAll(keep)
        for ((id, s) in wanted) {
            if (id !in trackers) trackers[id] = SegmentTracker(SegmentGeometry(s), options.tracker)
        }
        awake.retainAll(trackers.keys)
        nextProximityCheckS = Double.NEGATIVE_INFINITY // reevaluar ya con los segmentos nuevos
    }

    private fun checkProximity(fix: Fix) {
        stats.proximityChecks++
        val kx = Geo.EARTH_RADIUS_M * Math.PI / 180.0 * cos(Math.toRadians(fix.lat))
        val ky = Geo.EARTH_RADIUS_M * Math.PI / 180.0
        var minFar = Double.POSITIVE_INFINITY
        var nearest: NextSegment? = null
        var nearestOk: NextSegment? = null
        val heading = heading()
        for ((id, t) in trackers) {
            if (t.isConfirmed) {
                awake.remove(id) // ya recibe todos los fixes por estar activo
                continue
            }
            val s = t.segment
            val d = hypot((s.start.lon - fix.lon) * kx, (s.start.lat - fix.lat) * ky)
            val ok = d > options.approachCheckM || approachable(t.geometry, fix, d, heading)
            if (nearest == null || d < nearest.distanceM) nearest = NextSegment(s, d, ok)
            if (ok && (nearestOk == null || d < nearestOk.distanceM)) nearestOk = NextSegment(s, d, true)
            if (t.isActive) continue // salida aún sin confirmar: recibe todos los fixes igualmente
            if (d <= options.wakeRadiusM) {
                awake.add(id)
            } else {
                if (awake.remove(id)) t.forgetPrevious()
                if (d < minFar) minFar = d
            }
        }
        // Si hay un inicio cercano al que sí vas, ese es el próximo aunque otro quede más cerca.
        next = nearestOk?.takeIf { it.distanceM <= options.approachCheckM } ?: nearest
        nextProximityCheckS = if (minFar.isInfinite()) {
            Double.POSITIVE_INFINITY // nada lejano que vigilar hasta cambiar de celda o terminar un intento
        } else {
            fix.timeS + (minFar - options.wakeRadiusM) / options.maxSpeedMps
        }
    }

    private fun rememberFix(fix: Fix) {
        recentLat[recentHead] = fix.lat
        recentLon[recentHead] = fix.lon
        recentHead = (recentHead + 1) % HEADING_FIXES
        if (recentCount < HEADING_FIXES) recentCount++
    }

    /** Rumbo de la marcha (grados) desde la posición de hace >= 15 m, o null si apenas te has movido. */
    private fun heading(): Double? {
        if (recentCount < 2) return null
        val last = (recentHead - 1 + HEADING_FIXES) % HEADING_FIXES
        for (k in 1 until recentCount) {
            val i = (last - k + HEADING_FIXES) % HEADING_FIXES
            if (Geo.haversine(recentLat[i], recentLon[i], recentLat[last], recentLon[last]) >= HEADING_MIN_M) {
                return Geo.initialBearing(recentLat[i], recentLon[i], recentLat[last], recentLon[last])
            }
        }
        return null
    }

    /**
     * ¿Vas de verdad hacia este inicio? No, si te queda detrás o si vas por el propio segmento en
     * sentido contrario (la vuelta de una ida y vuelta). Sí, si llegas por una calle lateral a un
     * inicio en un cruce. Sin rumbo conocido (parado), sí.
     */
    private fun approachable(g: SegmentGeometry, fix: Fix, d: Double, heading: Double?): Boolean {
        val id = g.segment.id
        // Muy cerca del inicio no se puede juzgar el sentido: vale lo decidido justo antes.
        if (d <= BEHIND_MIN_M) return verdicts[id] ?: true
        return approachableFar(g, fix, d, heading).also { verdicts[id] = it }
    }

    @Suppress("UNUSED_PARAMETER")
    private fun approachableFar(g: SegmentGeometry, fix: Fix, d: Double, heading: Double?): Boolean {
        if (heading == null) return true
        val toStart = Geo.initialBearing(fix.lat, fix.lon, g.segment.start.lat, g.segment.start.lon)
        if (angleDiff(heading, toStart) > BEHIND_DEG) return false // el inicio te queda detrás
        g.project(g.proj.x(fix.lon), g.proj.y(fix.lat), 0, 0.0, g.length + 1.0, projOut)
        if (projOut.offset <= options.tracker.corridorM && projOut.progress > REVERSE_MIN_PROGRESS_M) {
            val k = projOut.index
            val local = Math.toDegrees(atan2(g.xs[k + 1] - g.xs[k], g.ys[k + 1] - g.ys[k]))
            if (angleDiff(heading, local) > 90.0) return false
        }
        return true
    }

    private fun toEngineEvent(ev: TrackerEvent): EngineEvent {
        val s = ev.tracker.segment
        return when (ev) {
            is TrackerEvent.Started -> {
                awake.remove(s.id)
                EngineEvent.Started(s, ev.startS)
            }
            is TrackerEvent.Finished -> {
                awake.remove(s.id)
                // El segmento vuelve a ser candidato (vueltas repetidas): reevaluar en el siguiente fix.
                nextProximityCheckS = Double.NEGATIVE_INFINITY
                val e = ev.effort
                if (!e.completed) return EngineEvent.Aborted(s, e)

                val previous = record(s)
                val previousAvg = refsFor(s).average?.totalS
                val pass = Pass(e.elapsedS, isoTime(e.startS), "karoo", TimeProfile(e.profileStepM, e.timeProfile!!))
                val updated = previous?.withPass(pass) ?: Record.first(s.version, pass)
                records.put(s.id, updated)
                refsCache.remove(s.id)
                EngineEvent.Completed(
                    segment = s,
                    effort = e,
                    previousRecord = previous,
                    isNewRecord = previous == null || e.elapsedS < previous.timeS,
                    previousAverageS = previousAvg,
                    record = updated,
                )
            }
        }
    }
}

private const val HEADING_FIXES = 24
private const val HEADING_MIN_M = 15.0
/** Más allá de esto se comprueba que el inicio no te quede detrás (muy cerca, el rumbo hacia él baila). */
private const val BEHIND_MIN_M = 30.0
private const val BEHIND_DEG = 100.0
/** Ir al revés por el segmento solo cuenta pasado su arranque (cerca del inicio te puedes estar colocando). */
private const val REVERSE_MIN_PROGRESS_M = 30.0

/** Diferencia entre dos rumbos, de 0 a 180 grados. */
internal fun angleDiff(a: Double, b: Double): Double = abs(((a - b) % 360.0 + 540.0) % 360.0 - 180.0)

private val ISO = DateTimeFormatter.ofPattern("yyyy-MM-dd'T'HH:mm:ss'Z'").withZone(ZoneOffset.UTC)

/** Mismo formato que la herramienta del PC (`2026-06-01T08:00:00Z`): ordena bien como texto. */
fun isoFromEpochSeconds(s: Double): String = ISO.format(Instant.ofEpochMilli((s * 1000).toLong()))
