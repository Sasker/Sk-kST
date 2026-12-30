package io.github.sasker.skkst.core.display

import io.github.sasker.skkst.core.model.Segment
import io.github.sasker.skkst.core.tracker.LiveStatus
import kotlin.math.abs
import kotlin.math.floor
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt

/** Cómo reparte el tiempo el campo Perfil zoom entre la zona próxima y el perfil entero. */
enum class ZoomMode(val zoomS: Int, val fullS: Int) {
    EVEN(10, 10),
    MORE_ZOOM(12, 6),
    ALWAYS(1, 0);

    private val cycleMs get() = (zoomS + fullS) * 1000L

    /** true: toca el zoom. Va con el reloj, sin guardar estado. */
    fun showsZoom(nowMs: Long): Boolean = nowMs.mod(cycleMs) < zoomS * 1000L

    /** Cuánto falta para cambiar de vista. */
    fun untilSwitchMs(nowMs: Long): Long {
        val t = nowMs.mod(cycleMs)
        return if (t < zoomS * 1000L) zoomS * 1000L - t else cycleMs - t
    }
}

/** Trozo del segmento que se ve con zoom, de [fromM] a [toM]. */
data class ZoomView(
    val segment: Segment,
    val fromM: Double,
    val toM: Double,
    /** Tu posición, a saltos de [Zooms.STEP_M] (la imagen no se mueve a cada metro). */
    val youM: Double,
    /** El fantasma, a su distancia real de ti; puede quedar fuera del trozo. */
    val ghostM: Double?,
)

object Zooms {
    const val STEP_M = 25.0
    const val BEHIND_M = 100.0
    const val MIN_AHEAD_M = 400.0
    const val MAX_AHEAD_M = 1500.0

    /** Se enseña lo que se tarda en recorrer este tiempo. */
    const val AHEAD_S = 180.0

    /** Si el segmento entero no llega a esta proporción del trozo, el zoom no aporta nada. */
    private const val MIN_GAIN = 1.5

    /** El trozo que toca con [aheadM] metros por delante; null si no merece la pena frente al perfil entero. */
    fun of(live: LiveStatus, aheadM: Double): ZoomView? {
        val len = live.segment.lengthM
        val span = BEHIND_M + aheadM
        if (len < span * MIN_GAIN) return null
        val you = ((live.progressM / STEP_M).roundToInt() * STEP_M).coerceIn(0.0, len)
        // Al principio y al final el trozo se queda quieto y eres tú quien avanza por él.
        val from = (you - BEHIND_M).coerceIn(0.0, len - span)
        // Sin pasarse de la meta: un fantasma que ya ha llegado se queda en ella, no «fuera del trozo».
        val ghost = live.ghostProgressM?.let { (you + (it - live.progressM)).coerceIn(0.0, len) }
        return ZoomView(live.segment, from, from + span, you, ghost)
    }

    /** Lo máximo que se puede enseñar por delante para que el zoom siga ampliando; null si el segmento es corto. */
    fun maxAhead(lengthM: Double): Double? =
        (floor((lengthM / MIN_GAIN - BEHIND_M) / 100.0) * 100.0).coerceAtMost(MAX_AHEAD_M).takeIf { it >= MIN_AHEAD_M }

    /** Metros por delante para una velocidad en m/s. */
    fun aheadFor(speedMs: Double): Double = (speedMs * AHEAD_S).coerceIn(MIN_AHEAD_M, MAX_AHEAD_M)
}

/**
 * Elige cuántos metros enseñar según tu velocidad en los últimos 30 s, sacada del propio avance por
 * el segmento (sin escuchar ningún sensor). Los metros van de 100 en 100 y solo cambian si la
 * diferencia pasa del 35 %: con menos margen, la escala cambiaba 41 veces en una pasada real de media
 * hora. Que haya zoom o no depende solo del largo del segmento, para que no aparezca y desaparezca.
 */
class ZoomPlanner {
    private class Sample(val t: Double, val m: Double)

    private val samples = ArrayDeque<Sample>()
    private var segmentId: String? = null
    private var ahead = 0.0

    fun plan(live: LiveStatus): ZoomView? {
        val last = samples.lastOrNull()
        if (live.segment.id != segmentId || (last != null && live.elapsedS < last.t)) {
            samples.clear()
            segmentId = live.segment.id
            ahead = 0.0
        }
        if (samples.isEmpty() || live.elapsedS > samples.last().t) samples.addLast(Sample(live.elapsedS, live.progressM))
        while (samples.size > 2 && live.elapsedS - samples[1].t >= WINDOW_S) samples.removeFirst()

        val limit = Zooms.maxAhead(live.segment.lengthM) ?: return null
        val target = min(Zooms.aheadFor(speed(live)), limit)
        if (ahead == 0.0 || abs(target - ahead) >= max(100.0, ahead * CHANGE)) ahead = (target / 100.0).roundToInt() * 100.0
        return Zooms.of(live, ahead)
    }

    /** Recién empezado aún no hay medida: se supone el ritmo de tu PR. */
    private fun speed(live: LiveStatus): Double {
        val a = samples.first()
        val b = samples.last()
        if (b.t - a.t >= MIN_WINDOW_S) return max(0.0, (b.m - a.m) / (b.t - a.t))
        return live.prS?.takeIf { it > 0 }?.let { live.segment.lengthM / it } ?: 0.0
    }

    private companion object {
        const val WINDOW_S = 30.0
        const val MIN_WINDOW_S = 15.0
        const val CHANGE = 0.35
    }
}
