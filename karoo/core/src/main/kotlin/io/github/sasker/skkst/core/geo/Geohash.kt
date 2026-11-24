package io.github.sasker.skkst.core.geo

/** Geohash estándar (base32). Precisión 5 ≈ 4,9 × 4,9 km. Igual que `tools/src/sk_kst/geohash.py`. */
object Geohash {
    const val PRECISION = 5
    private const val BASE32 = "0123456789bcdefghjkmnpqrstuvwxyz"

    fun encode(lat: Double, lon: Double, precision: Int = PRECISION): String {
        var latLo = -90.0
        var latHi = 90.0
        var lonLo = -180.0
        var lonHi = 180.0
        val out = StringBuilder(precision)
        var bits = 0
        var ch = 0
        var even = true
        while (out.length < precision) {
            if (even) {
                val mid = (lonLo + lonHi) / 2
                if (lon >= mid) { ch = (ch shl 1) or 1; lonLo = mid } else { ch = ch shl 1; lonHi = mid }
            } else {
                val mid = (latLo + latHi) / 2
                if (lat >= mid) { ch = (ch shl 1) or 1; latLo = mid } else { ch = ch shl 1; latHi = mid }
            }
            even = !even
            if (++bits == 5) {
                out.append(BASE32[ch])
                bits = 0
                ch = 0
            }
        }
        return out.toString()
    }

    /** (latMin, lonMin, latMax, lonMax) de la celda. */
    fun bounds(gh: String): DoubleArray {
        var latLo = -90.0
        var latHi = 90.0
        var lonLo = -180.0
        var lonHi = 180.0
        var even = true
        for (c in gh) {
            val v = BASE32.indexOf(c)
            require(v >= 0) { "geohash inválido: $gh" }
            for (shift in 4 downTo 0) {
                val bit = (v shr shift) and 1
                if (even) {
                    val mid = (lonLo + lonHi) / 2
                    if (bit == 1) lonLo = mid else lonHi = mid
                } else {
                    val mid = (latLo + latHi) / 2
                    if (bit == 1) latLo = mid else latHi = mid
                }
                even = !even
            }
        }
        return doubleArrayOf(latLo, lonLo, latHi, lonHi)
    }

    /** La celda y sus 8 vecinas (robusto en el antimeridiano). */
    fun withNeighbors(gh: String): Set<String> {
        val (latLo, lonLo, latHi, lonHi) = bounds(gh).let { listOf(it[0], it[1], it[2], it[3]) }
        val dLat = latHi - latLo
        val dLon = lonHi - lonLo
        val cLat = (latLo + latHi) / 2
        val cLon = (lonLo + lonHi) / 2
        val out = LinkedHashSet<String>(9)
        for (dy in -1..1) for (dx in -1..1) {
            val lat = cLat + dy * dLat
            if (lat <= -90.0 || lat >= 90.0) continue
            val lon = ((cLon + dx * dLon + 540.0) % 360.0) - 180.0
            out.add(encode(lat, lon, gh.length))
        }
        return out
    }
}
