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

data class EngineOptions(
    val tracker: TrackerOptions = TrackerOptions(),
    /** A menos de esta distancia de un inicio, su tracker recibe todos los fixes. */
    val wakeRadiusM: Double = 300.0,
    /** Velocidad máxima supuesta para espaciar las comprobaciones cuando estás lejos. */
    val maxSpeedMps: Double = 25.0,
    val reference: Reference = Reference.PR,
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
}

/** Próximo inicio de segmento cercano (para el campo de nombre cuando no hay ninguno activo). */
data class NextSegment(val segment: Segment, val distanceM: Double)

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

    /** Próximo inicio conocido (actualizado en cada comprobación de proximidad). */
    var next: NextSegment? = null
        private set

    fun onFix(fix: Fix): List<EngineEvent> {
        stats.fixes++
        val cell = Geohash.encode(fix.lat, fix.lon)
        if (cell != currentCell) loadAround(cell)

        if (fix.timeS >= nextProximityCheckS || awake.isNotEmpty()) checkProximity(fix)

        var events: MutableList<EngineEvent>? = null
        for ((id, t) in trackers) {
            if (!t.isActive && id !in awake) continue
            stats.trackerSteps++
            val ev = t.onFix(fix) ?: continue
            (events ?: ArrayList<EngineEvent>(2).also { events = it }).add(toEngineEvent(ev))
        }
        return events ?: emptyList()
    }

    /** Grabación detenida: aborta lo que esté en curso. */
    fun onRideStopped(): List<EngineEvent> =
        trackers.values.mapNotNull { it.onRideStopped()?.let(::toEngineEvent) }.also {
            awake.clear()
            nextProximityCheckS = Double.NEGATIVE_INFINITY
        }

    /** Métricas en vivo del segmento activo prioritario (el que antes termina), o null. */
    fun live(): LiveStatus? = trackers.values
        .filter { it.isActive }
        .mapNotNull { it.live(refsFor(it.segment), options.reference) }
        .minByOrNull { it.remainingM }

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
        for ((id, t) in trackers) {
            if (t.isActive) {
                awake.remove(id) // ya recibe todos los fixes por estar activo
                continue
            }
            val s = t.segment
            val d = hypot((s.start.lon - fix.lon) * kx, (s.start.lat - fix.lat) * ky)
            if (nearest == null || d < nearest.distanceM) nearest = NextSegment(s, d)
            if (d <= options.wakeRadiusM) {
                awake.add(id)
            } else {
                if (awake.remove(id)) t.forgetPrevious()
                if (d < minFar) minFar = d
            }
        }
        next = nearest
        nextProximityCheckS = if (minFar.isInfinite()) {
            Double.POSITIVE_INFINITY // nada lejano que vigilar hasta cambiar de celda o terminar un intento
        } else {
            fix.timeS + (minFar - options.wakeRadiusM) / options.maxSpeedMps
        }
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

private val ISO = DateTimeFormatter.ofPattern("yyyy-MM-dd'T'HH:mm:ss'Z'").withZone(ZoneOffset.UTC)

/** Mismo formato que la herramienta del PC (`2026-06-01T08:00:00Z`): ordena bien como texto. */
fun isoFromEpochSeconds(s: Double): String = ISO.format(Instant.ofEpochMilli((s * 1000).toLong()))
