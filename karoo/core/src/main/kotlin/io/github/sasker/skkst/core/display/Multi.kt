package io.github.sasker.skkst.core.display

import io.github.sasker.skkst.core.TimeFormat
import io.github.sasker.skkst.core.display.FieldId.AVERAGE
import io.github.sasker.skkst.core.display.FieldId.DELTA_AVERAGE
import io.github.sasker.skkst.core.display.FieldId.DELTA_PR
import io.github.sasker.skkst.core.display.FieldId.PR
import io.github.sasker.skkst.core.display.FieldId.PROJECTION
import io.github.sasker.skkst.core.display.FieldId.REMAINING
import io.github.sasker.skkst.core.display.FieldId.TIME
import kotlin.math.roundToInt

/**
 * Campos compuestos: varios campos simples en un mismo hueco, cada casilla con su color.
 * La disposición (fila, columna, 2×2, 2×3…) la elige la app según la forma del hueco.
 * Los configurables se pueden cambiar en los ajustes; [defaults] es la composición inicial.
 */
enum class MultiId(
    val typeId: String,
    val title: String,
    val defaults: List<FieldId>,
    val configurable: Boolean,
    /** Columnas en un hueco ancho (p. ej. fila completa) y en uno estrecho o casi cuadrado (media fila). */
    val wideCols: Int,
    val narrowCols: Int,
    /** Lleva encima la franja "Segmento + progreso" (nombre, %, lo que queda y barra). */
    val withProgress: Boolean = false,
) {
    PR_AVERAGE("pr-average", "PR | AVG", listOf(PR, AVERAGE), false, wideCols = 2, narrowCols = 1),
    DELTAS("deltas", "Δ PR | Δ AVG", listOf(DELTA_PR, DELTA_AVERAGE), false, wideCols = 2, narrowCols = 1),
    TRIPLE("triple", "Triple", listOf(TIME, REMAINING, PROJECTION), true, wideCols = 3, narrowCols = 1),
    HUD("hud", "HUD", listOf(TIME, REMAINING, DELTA_PR, DELTA_AVERAGE), true, wideCols = 4, narrowCols = 2),
    HUD_REFS("hud-refs", "HUD referencias", listOf(PR, AVERAGE, DELTA_PR, DELTA_AVERAGE), true, wideCols = 4, narrowCols = 2),
    PANEL("panel", "Panel", listOf(TIME, REMAINING, PROJECTION, PR, DELTA_PR, DELTA_AVERAGE), true, wideCols = 3, narrowCols = 2),

    /** Para páginas de 2 filas: Segmento + progreso arriba y el panel debajo, en un solo campo. */
    SEGMENT_PANEL("segment-panel", "Segmento + panel", listOf(TIME, REMAINING, PROJECTION, PR, DELTA_PR, DELTA_AVERAGE),
        true, wideCols = 3, narrowCols = 2, withProgress = true);

    /** Etiquetas pequeñas (9 sp) en los de 6 casillas, para que los números quepan a su lado. */
    val smallLabels: Boolean get() = slots >= 6

    val slots: Int get() = defaults.size

    /** Columnas para un hueco de w × h píxeles: fila completa = "ancho" (relación ≥ 2,2). */
    fun cols(w: Float, h: Float) = if (w / h >= 2.2f) wideCols else narrowCols

    companion object {
        /** Datos que se pueden poner en una casilla (el nombre del segmento no cabe en una celda). */
        val SLOT_CHOICES = listOf(TIME, REMAINING, PROJECTION, PR, AVERAGE, DELTA_PR, DELTA_AVERAGE)

        /** Nombre corto para los selectores de la pantalla de ajustes. */
        fun choiceName(id: FieldId) = when (id) {
            TIME -> "Tiempo"; REMAINING -> "Restante"; PROJECTION -> "Proyección"; PR -> "PR"
            AVERAGE -> "AVG (Media 6)"; DELTA_PR -> "Δ PR"; DELTA_AVERAGE -> "Δ AVG"; FieldId.SEGMENT -> "Segmento"
        }

        /** Lectura tolerante de una composición guardada ("time,remaining,projection"). */
        fun parse(id: MultiId, csv: String?): List<FieldId> {
            val parsed = csv?.split(',')?.mapNotNull { t -> FieldId.entries.firstOrNull { it.typeId == t.trim() } }
                ?.filter { it in SLOT_CHOICES }
            return if (parsed != null && parsed.size == id.slots) parsed else id.defaults
        }

        fun format(slots: List<FieldId>) = slots.joinToString(",") { it.typeId }
    }
}

/** Campo "Segmento + progreso": nombre, % recorrido, lo que queda y barra con tu posición y el fantasma. */
data class ProgressView(
    val header: String,
    val name: String,
    val right: String?,
    /** Fracción recorrida (0–1) o null si no hay barra. */
    val fraction: Double?,
    /** Fracción del fantasma de la referencia, o null. */
    val ghost: Double?,
    val tone: Tone = Tone.NONE,
)

object Progress {
    fun render(d: Display, s: DisplaySettings): ProgressView = when (d) {
        Display.NotRiding -> ProgressView("SEGMENTO", "Sk-kST", "sin actividad", null, null)
        is Display.Far -> if (d.next != null && d.distanceM != null) {
            ProgressView("PRÓXIMO", d.next.name, Fields.distance(d.distanceM, s.metric), null, null)
        } else ProgressView("SEGMENTO", "Sin segmentos cerca", null, null, null)
        is Display.Approach -> ProgressView(
            "EN ${Fields.distance(d.distanceM, s.metric).uppercase()}", d.segment.name,
            "${Fields.distance(d.segment.lengthM, s.metric)} · +${d.segment.elevGainM.roundToInt()} m", 0.0, null,
        )
        is Display.Active -> {
            val len = d.live.segment.lengthM.coerceAtLeast(1.0)
            val frac = (d.live.progressM / len).coerceIn(0.0, 1.0)
            val left = Profiles.ascentLeft(d.live.segment, d.live.progressM).roundToInt()
            ProgressView(
                header = "SEGMENTO · ${(frac * 100).roundToInt()} %",
                name = d.live.segment.name,
                right = if (d.live.offCourse) "⚠ Vuelve al trazado"
                else "quedan ${Fields.distance(d.live.remainingM, s.metric)} · +$left m",
                fraction = frac,
                ghost = d.live.ghostProgressM?.let { (it / len).coerceIn(0.0, 1.0) },
                tone = if (d.live.offCourse) Tone.WORSE else Tone.NONE,
            )
        }
        is Display.Result -> {
            val seg = Fields.render(FieldId.SEGMENT, d, s) // mismo texto de resultado que el campo Segmento
            ProgressView("RESULTADO", seg.value, d.segment.name, if (d.completed) 1.0 else null, null, seg.tone)
        }
    }

    /** Texto del tiempo para cabeceras compactas. */
    fun time(s: Double) = TimeFormat.elapsed(s)
}
