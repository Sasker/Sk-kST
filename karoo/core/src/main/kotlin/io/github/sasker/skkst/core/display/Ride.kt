package io.github.sasker.skkst.core.display

/**
 * Colores de fondo de los datos de la salida: paleta "Barberfish" de zonas y desnivel
 * (https://github.com/jpweytjens/Barberfish, © 2026 Johannes Weytjens, Apache 2.0).
 * [darkText]: texto negro encima (si no, blanco), el de mayor contraste según esa misma paleta.
 */
enum class Swatch(val argb: Long, val darkText: Boolean) {
    NAVY(0xFF104F89, false),
    BLUE(0xFF1A74B3, false),
    AZURE(0xFF3298C4, false),
    GREEN(0xFF5CC066, true),
    LIME(0xFFB2D40F, true),
    YELLOW(0xFFF5E313, true),
    ORANGE(0xFFFCA40E, true),
    RED_ORANGE(0xFFED6707, false),
    RED(0xFFD7040A, false),
    /** Propio de Sk-kST: entre el rojo y el lila, solo en el desnivel. */
    MAROON(0xFF8E0B1E, false),
    PURPLE(0xFF7404A8, false),
    /** Dato antiguo: en pausa, parado (desnivel) o recién vuelto a la página. */
    MUTED(0xFF6E6E6E, false),
}

/** Batería del cambio electrónico. */
enum class ShiftBattery { UNKNOWN, OK, LOW, CRITICAL;
    companion object {
        /**
         * El Karoo da el estado como posición en `BatteryStatus` de karoo-ext:
         * 0 nueva, 1 buena, 2 ok, 3 baja, 4 crítica, 5 no válida.
         */
        fun of(status: Double?): ShiftBattery = when (status?.toInt()) {
            0, 1, 2 -> OK
            3 -> LOW
            4 -> CRITICAL
            else -> UNKNOWN
        }

        /** Con dos cambios, el que peor esté. */
        fun worst(statuses: List<Double?>): ShiftBattery = statuses.maxOfOrNull { of(it) } ?: UNKNOWN
    }
}

data class GearReading(val front: Int?, val frontMax: Int?, val rear: Int?)

/** Datos del perfil del ciclista que necesitan los campos de la salida. */
data class RideProfile(
    /** Límite superior (ppm) de cada zona de pulso configurada en el Karoo, de menor a mayor. */
    val hrZoneMax: List<Int> = emptyList(),
    val metricElevation: Boolean = true,
    val metricTemperature: Boolean = true,
)

/** Últimos valores de los sensores del Karoo; null = sin dato (el campo enseña "--"). */
data class RideData(
    val profile: RideProfile = RideProfile(),
    val heartRate: Int? = null,
    val grade: GradeReading? = null,
    val speedMs: Double? = null,
    val ascentM: Double? = null,
    val temperatureC: Double? = null,
    val gear: GearReading? = null,
    val battery: ShiftBattery = ShiftBattery.UNKNOWN,
    /** Datos que no son de ahora, sino el último valor que hubo (en gris). El desnivel lleva el suyo. */
    val stale: Set<FieldId> = emptySet(),
)

/** Qué color toca en cada dato (tablas en docs/CAMPOS.md → Datos de la salida). */
object RideColors {
    /** Las 9 zonas posibles, de menor a mayor. */
    private val ZONES = listOf(
        Swatch.BLUE, Swatch.AZURE, Swatch.GREEN, Swatch.LIME, Swatch.YELLOW,
        Swatch.ORANGE, Swatch.RED_ORANGE, Swatch.RED, Swatch.PURPLE,
    )

    /** Fila n: colores (índices de [ZONES]) de un perfil con n + 1 zonas. */
    private val SELECTION = listOf(
        listOf(4),
        listOf(2, 7),
        listOf(2, 4, 7),
        listOf(2, 4, 5, 7),
        listOf(2, 3, 4, 5, 7),
        listOf(2, 3, 4, 5, 7, 8),
        listOf(2, 3, 4, 5, 6, 7, 8),
        listOf(1, 2, 3, 4, 5, 6, 7, 8),
        listOf(0, 1, 2, 3, 4, 5, 6, 7, 8),
    )

    /** Zona (desde 1) de un pulso; por encima de la última, la última. null si no hay zonas. */
    fun hrZone(bpm: Int, zoneMax: List<Int>): Int? {
        if (zoneMax.isEmpty()) return null
        return zoneMax.indexOfFirst { bpm <= it }.let { if (it < 0) zoneMax.size else it + 1 }
    }

    fun zone(zone: Int, total: Int): Swatch {
        val row = SELECTION[total.coerceIn(1, SELECTION.size) - 1]
        return ZONES[row[(zone - 1).coerceIn(0, row.lastIndex)]]
    }

    fun heartRate(bpm: Int, zoneMax: List<Int>): Swatch? = hrZone(bpm, zoneMax)?.let { zone(it, zoneMax.size) }

    /** Colores de Barberfish más un granate, con tramos propios de Sk-kST (subidas cada 3 % desde el 4 %). */
    fun grade(percent: Double): Swatch = when {
        percent >= 19 -> Swatch.PURPLE
        percent >= 16 -> Swatch.MAROON
        percent >= 13 -> Swatch.RED
        percent >= 10 -> Swatch.RED_ORANGE
        percent >= 7 -> Swatch.ORANGE
        percent >= 4 -> Swatch.YELLOW
        percent >= 2 -> Swatch.LIME
        percent >= -2 -> Swatch.GREEN
        percent >= -6 -> Swatch.AZURE
        percent >= -10 -> Swatch.BLUE
        else -> Swatch.NAVY
    }

    /** Nueve tramos en °C, cada uno con su límite superior incluido. El más frío usa el morado de la Z9. */
    fun temperature(celsius: Double): Swatch = when {
        celsius <= -5 -> Swatch.PURPLE
        celsius <= 2 -> Swatch.BLUE
        celsius <= 9 -> Swatch.AZURE
        celsius <= 14 -> Swatch.GREEN
        celsius <= 20 -> Swatch.LIME
        celsius <= 25 -> Swatch.YELLOW
        celsius <= 30 -> Swatch.ORANGE
        celsius <= 35 -> Swatch.RED_ORANGE
        else -> Swatch.RED
    }

    /** Marcha: sin color con la batería bien. */
    fun battery(b: ShiftBattery): Swatch? = when (b) {
        ShiftBattery.LOW -> Swatch.ORANGE
        ShiftBattery.CRITICAL -> Swatch.RED
        else -> null
    }
}
