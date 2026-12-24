package io.github.sasker.skkst.core.display

import io.github.sasker.skkst.core.model.Segment
import kotlin.math.max
import kotlin.math.min

/** Datos del campo gráfico de perfil: el dibujo lo hace la app; aquí solo los números. */
data class ProfileView(
    val segment: Segment?,
    /** Tu posición en el segmento (null: no dibujar). */
    val youM: Double?,
    /** Posición del fantasma de la referencia (null: no dibujar). */
    val ghostM: Double?,
    /** Pendiente en tu posición, en %. */
    val gradePct: Double?,
    /** Desnivel positivo que queda. */
    val ascentLeftM: Double?,
)

object Profiles {
    /** Color (ARGB) de una pendiente: los mismos tramos que el campo Desnivel. */
    fun gradeColor(pct: Double): Long = RideColors.grade(pct).argb

    fun of(d: Display): ProfileView = when (d) {
        is Display.Active -> ProfileView(
            d.live.segment, d.live.progressM, d.live.ghostProgressM,
            gradeAt(d.live.segment, d.live.progressM), ascentLeft(d.live.segment, d.live.progressM),
        )
        is Display.Approach -> ProfileView(d.segment, null, null, null, d.segment.elevGainM)
        is Display.Result -> ProfileView(d.segment, d.segment.lengthM, null, null, 0.0)
        else -> ProfileView(null, null, null, null, null)
    }

    /** Pendiente media en ±[halfWindowM] alrededor de [m], suavizada como en el editor del PC. */
    fun gradeAt(seg: Segment, m: Double, halfWindowM: Double = 50.0): Double {
        val a = max(0.0, m - halfWindowM)
        val b = min(seg.lengthM, m + halfWindowM)
        if (b - a < 1.0) return 0.0
        return (elevAt(seg, b) - elevAt(seg, a)) / (b - a) * 100.0
    }

    fun ascentLeft(seg: Segment, m: Double): Double {
        val step = seg.profile.stepM
        val e = seg.profile.elev
        var sum = 0.0
        var prev = elevAt(seg, m)
        var k = (m / step).toInt() + 1
        while (k < e.size) {
            if (e[k] > prev) sum += e[k] - prev
            prev = e[k]
            k++
        }
        return sum
    }

    fun elevAt(seg: Segment, m: Double): Double {
        val e = seg.profile.elev
        val x = (m / seg.profile.stepM).coerceIn(0.0, (e.size - 1).toDouble())
        val i = x.toInt().coerceAtMost(e.size - 2)
        val f = x - i
        return e[i] + f * (e[i + 1] - e[i])
    }
}
