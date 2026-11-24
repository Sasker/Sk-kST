package io.github.sasker.skkst.core.tracker

import io.github.sasker.skkst.core.geo.Geo
import io.github.sasker.skkst.core.geo.Geohash
import io.github.sasker.skkst.core.model.Record
import io.github.sasker.skkst.core.model.Segment
import kotlin.math.cos
import kotlin.math.hypot

/** Origen de los segmentos de una celda (en el Karoo: ficheros cells/<geohash>.json.gz). */
fun interface CellSource {
    /** Segmentos cuyo inicio cae en [cell]; lista vacía si no hay. */
    fun load(cell: String): List<Segment>
}

/** Récords personales. El motor consulta el PR y guarda los nuevos. */
interface RecordStore {
    fun get(segmentId: String): Record?
    fun put(segmentId: String, record: Record)
}

data class EngineOptions(
    val tracker: TrackerOptions = TrackerOptions(),
    /** A menos de esta distancia de un inicio, su tracker recibe todos los fixes. */
    val wakeRadiusM: Double = 300.0,
    /** Velocidad máxima supuesta para espaciar las comprobaciones cuando estás lejos. */
    val maxSpeedMps: Double = 25.0,
)

sealed interface EngineEvent {
    data class Started(val segment: Segment, val startS: Double) : EngineEvent
    data class Completed(
        val segment: Segment,
        val effort: EffortResult,
        val previousRecord: Record?,
        val isNewRecord: Boolean,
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
    /** Convierte el inicio de un intento (reloj de los fixes) en fecha ISO para el PR. */
    private val isoTime: (Double) -> String = { it.toString() },
) {
    val stats = EngineStats()

    private var currentCell: String? = null
    private val trackers = LinkedHashMap<String, SegmentTracker>()
    private val awake = HashSet<String>()
    private var nextProximityCheckS = Double.NEGATIVE_INFINITY
    private val prCache = HashMap<String, PrProfile?>()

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
        .mapNotNull { it.live(prFor(it.segment)) }
        .minByOrNull { it.remainingM }

    fun prFor(segment: Segment): PrProfile? = prCache.getOrPut(segment.id) {
        records.get(segment.id)
            ?.takeIf { it.segmentVersion == segment.version }
            ?.let { PrProfile(it.timeS, it.timeProfile.stepM, it.timeProfile.t, segment.lengthM) }
    }

    fun record(segment: Segment): Record? =
        records.get(segment.id)?.takeIf { it.segmentVersion == segment.version }

    val loadedSegments: Int get() = trackers.size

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
            Double.POSITIVE_INFINITY // nada lejano que vigilar hasta cambiar de celda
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
                val isNew = previous == null || e.elapsedS < previous.timeS
                if (isNew) {
                    val rec = Record(
                        segmentVersion = s.version,
                        timeS = e.elapsedS,
                        achievedAt = isoTime(e.startS),
                        source = "karoo",
                        timeProfile = io.github.sasker.skkst.core.model.TimeProfile(e.profileStepM, e.timeProfile!!),
                    )
                    records.put(s.id, rec)
                    prCache.remove(s.id)
                }
                EngineEvent.Completed(s, e, previous, isNew)
            }
        }
    }
}
