/*
 * Adaptado de Barberfish (https://github.com/jpweytjens/Barberfish), datatype/shared/GradeSmoother.kt
 * Copyright (c) 2026 Johannes Weytjens. Licencia Apache 2.0: http://www.apache.org/licenses/LICENSE-2.0
 * Cambios en Sk-kST: textos en español, sin avisos de fase, búfer con ArrayDeque y reinicio si la
 * distancia retrocede ([GradeTracker]).
 */
package io.github.sasker.skkst.core.display

/**
 * Desnivel suavizado: pendiente de la recta (mínimos cuadrados) de altitud frente a distancia en los
 * últimos 30 m. Devuelve null hasta recorrer esos 30 m y mientras estás parado.
 */
class GradeSmoother(
    private val baselineM: Double = 30.0,
    private val speedThresholdMs: Double = 0.5,
    private val minSampleSpacingM: Double = 0.5,
) {
    private class Sample(val dist: Double, val elev: Double)

    private val buf = ArrayDeque<Sample>()
    private var sumX = 0.0
    private var sumY = 0.0
    private var sumXY = 0.0
    private var sumXX = 0.0
    private var minAnchorD = 0.0

    private var elevAtPause: Double? = null
    private var wasMoving = false
    private var lastMovingElev: Double? = null

    fun update(elevM: Double, distM: Double, speedMs: Double): Double? {
        val moving = speedMs >= speedThresholdMs
        if (moving || lastMovingElev == null) lastMovingElev = elevM

        if (!moving && wasMoving) {
            elevAtPause = lastMovingElev // altitud justo antes de parar
        } else if (moving && !wasMoving) {
            // Al reanudar, si la altitud ha cambiado (deriva del barómetro) lo anterior ya no vale.
            if (elevAtPause != null && elevM != elevAtPause) minAnchorD = distM
            elevAtPause = null
        }
        wasMoving = moving
        if (!moving) return null

        // Una muestra cada medio metro como mucho: acota el búfer a unas 60.
        if (buf.isEmpty() || distM - buf.last().dist >= minSampleSpacingM) {
            buf.addLast(Sample(distM, elevM))
            sumX += distM
            sumY += elevM
            sumXY += distM * elevM
            sumXX += distM * distM
        }
        while (buf.isNotEmpty() && buf.first().dist < minAnchorD) removeOldest()
        // Se conserva la muestra más antigua que aún cubre los 30 m.
        while (buf.size > 1 && distM - buf[1].dist >= baselineM) removeOldest()

        if (buf.size < 2 || distM - buf.first().dist < baselineM) return null
        val n = buf.size
        val denom = n * sumXX - sumX * sumX
        if (denom <= 0.0) return null
        return 100.0 * (n * sumXY - sumX * sumY) / denom
    }

    private fun removeOldest() {
        val s = buf.removeFirst()
        sumX -= s.dist
        sumY -= s.elev
        sumXY -= s.dist * s.elev
        sumXX -= s.dist * s.dist
    }
}

/** Último desnivel conocido; [stale] = parado o sin datos (se pinta en gris). */
data class GradeReading(val percent: Double, val stale: Boolean)

/** Suavizado + último valor. Empieza de cero si la distancia retrocede (actividad nueva). */
class GradeTracker {
    private var smoother = GradeSmoother()
    private var lastDist = Double.NEGATIVE_INFINITY
    private var reading: GradeReading? = null

    fun update(elevM: Double?, distM: Double?, speedMs: Double?): GradeReading? {
        if (distM != null) {
            if (distM < lastDist - 1.0) {
                smoother = GradeSmoother()
                reading = null
            }
            lastDist = distM
        }
        val fresh = if (elevM == null || distM == null || speedMs == null) null else smoother.update(elevM, distM, speedMs)
        reading = if (fresh != null) GradeReading(fresh, false) else reading?.copy(stale = true)
        return reading
    }
}
