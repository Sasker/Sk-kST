package io.github.sasker.skkst.core.geo

import kotlin.math.PI
import kotlin.math.asin
import kotlin.math.atan2
import kotlin.math.cos
import kotlin.math.hypot
import kotlin.math.min
import kotlin.math.sin
import kotlin.math.sqrt

/**
 * Geometría básica: traducción directa de `tools/src/sk_kst/geo.py` (mismas fórmulas, mismos
 * resultados), para que el PC y el Karoo midan exactamente igual.
 */
object Geo {
    const val EARTH_RADIUS_M = 6_371_008.8
    private const val DEG = PI / 180.0

    fun haversine(lat1: Double, lon1: Double, lat2: Double, lon2: Double): Double {
        val p1 = lat1 * DEG
        val p2 = lat2 * DEG
        val dp = p2 - p1
        val dl = (lon2 - lon1) * DEG
        val a = sin(dp / 2).let { it * it } + cos(p1) * cos(p2) * sin(dl / 2).let { it * it }
        return 2 * EARTH_RADIUS_M * asin(min(1.0, sqrt(a)))
    }

    /** Rumbo inicial en grados [0, 360). */
    fun initialBearing(lat1: Double, lon1: Double, lat2: Double, lon2: Double): Double {
        val p1 = lat1 * DEG
        val p2 = lat2 * DEG
        val dl = (lon2 - lon1) * DEG
        val x = sin(dl) * cos(p2)
        val y = cos(p1) * sin(p2) - sin(p1) * cos(p2) * cos(dl)
        return (Math.toDegrees(atan2(x, y)) + 360.0) % 360.0
    }

    /** Vector unitario (x = este, y = norte) de un rumbo. */
    fun bearingUnit(bearingDeg: Double): Vec {
        val r = bearingDeg * DEG
        return Vec(sin(r), cos(r))
    }

    /**
     * Distancia de P al segmento AB y parámetro t∈[0,1] del punto más cercano.
     * Devuelve el resultado en [out] para no crear objetos en el bucle por fix.
     */
    fun pointSegmentDistance(
        px: Double, py: Double, ax: Double, ay: Double, bx: Double, by: Double, out: SegProj,
    ) {
        val dx = bx - ax
        val dy = by - ay
        val len2 = dx * dx + dy * dy
        if (len2 == 0.0) {
            out.dist = hypot(px - ax, py - ay)
            out.t = 0.0
            return
        }
        var t = ((px - ax) * dx + (py - ay) * dy) / len2
        t = if (t < 0.0) 0.0 else if (t > 1.0) 1.0 else t
        out.dist = hypot(px - (ax + t * dx), py - (ay + t * dy))
        out.t = t
    }

    /** Interpolación lineal y(x) con xs no decreciente; satura en los extremos. */
    fun interp(xs: DoubleArray, ys: DoubleArray, x: Double): Double {
        if (x <= xs[0]) return ys[0]
        if (x >= xs[xs.size - 1]) return ys[ys.size - 1]
        var lo = 0
        var hi = xs.size - 1
        while (hi - lo > 1) {
            val mid = (lo + hi) ushr 1
            if (xs[mid] <= x) lo = mid else hi = mid
        }
        val span = xs[hi] - xs[lo]
        if (span == 0.0) return ys[hi]
        return ys[lo] + (x - xs[lo]) / span * (ys[hi] - ys[lo])
    }
}

data class Vec(val x: Double, val y: Double)

/** Resultado reutilizable de [Geo.pointSegmentDistance]. */
class SegProj {
    var dist = 0.0
    var t = 0.0
}

/** Proyección equirectangular local centrada en (lat0, lon0): x = este, y = norte, en metros. */
class LocalProjection(val lat0: Double, val lon0: Double) {
    private val ky = Geo.EARTH_RADIUS_M * PI / 180.0
    private val kx = ky * cos(lat0 * PI / 180.0)

    fun x(lon: Double) = (lon - lon0) * kx
    fun y(lat: Double) = (lat - lat0) * ky
    fun toXY(lat: Double, lon: Double) = Vec(x(lon), y(lat))
    fun toLatLon(x: Double, y: Double) = Pair(lat0 + y / ky, lon0 + x / kx)
}
