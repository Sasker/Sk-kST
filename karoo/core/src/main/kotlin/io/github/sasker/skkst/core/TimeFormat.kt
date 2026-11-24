package io.github.sasker.skkst.core

import kotlin.math.abs
import kotlin.math.roundToLong

/** Formato de tiempos para los campos del Karoo. */
object TimeFormat {
    /** 65.4 → "1:05", 3725 → "1:02:05". */
    fun elapsed(seconds: Double): String {
        val s = seconds.coerceAtLeast(0.0).roundToLong()
        val h = s / 3600
        val m = (s % 3600) / 60
        val sec = s % 60
        return if (h > 0) "%d:%02d:%02d".format(h, m, sec) else "%d:%02d".format(m, sec)
    }

    /** Delta con signo: -12.3 → "-0:12", 75 → "+1:15", 0 → "0:00". */
    fun delta(seconds: Double): String {
        val rounded = seconds.roundToLong()
        val sign = when {
            rounded < 0 -> "-"
            rounded > 0 -> "+"
            else -> ""
        }
        return sign + elapsed(abs(rounded.toDouble()))
    }
}
