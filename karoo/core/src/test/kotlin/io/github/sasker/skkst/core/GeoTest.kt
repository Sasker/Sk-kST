package io.github.sasker.skkst.core

import io.github.sasker.skkst.core.geo.Geo
import io.github.sasker.skkst.core.geo.Geohash
import io.github.sasker.skkst.core.geo.LocalProjection
import kotlin.math.hypot
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertTrue

class GeoTest {
    @Test
    fun haversineOneDegree() {
        assertEquals(111_195.0, Geo.haversine(0.0, 0.0, 1.0, 0.0), 111.0)
    }

    @Test
    fun bearings() {
        assertEquals(0.0, Geo.initialBearing(40.0, -3.0, 41.0, -3.0), 0.5)
        assertEquals(90.0, Geo.initialBearing(40.0, -3.0, 40.0, -2.0), 1.0)
    }

    @Test
    fun localProjectionMatchesHaversine() {
        val p = LocalProjection(40.4, -3.7)
        val (lat, lon) = p.toLatLon(1000.0, 2000.0)
        assertEquals(hypot(1000.0, 2000.0), Geo.haversine(40.4, -3.7, lat, lon), hypot(1000.0, 2000.0) * 2e-3)
    }

    @Test
    fun geohashKnownValueAndNeighbors() {
        assertEquals("ezs42", Geohash.encode(42.6, -5.6))
        val cell = Geohash.encode(40.4, -3.7)
        val around = Geohash.withNeighbors(cell)
        assertEquals(9, around.size)
        assertTrue(cell in around)
        val b = Geohash.bounds(cell)
        assertTrue(b[0] <= 40.4 && 40.4 <= b[2] && b[1] <= -3.7 && -3.7 <= b[3])
    }

    @Test
    fun interpSaturates() {
        val xs = doubleArrayOf(0.0, 10.0, 20.0)
        val ys = doubleArrayOf(0.0, 100.0, 100.0)
        assertEquals(50.0, Geo.interp(xs, ys, 5.0), 1e-9)
        assertEquals(0.0, Geo.interp(xs, ys, -1.0), 1e-9)
        assertEquals(100.0, Geo.interp(xs, ys, 99.0), 1e-9)
    }
}
