package io.github.sasker.skkst.core.display

import io.github.sasker.skkst.core.TimeFormat
import io.github.sasker.skkst.core.display.FieldId.ASCENT
import io.github.sasker.skkst.core.display.FieldId.AVERAGE
import io.github.sasker.skkst.core.display.FieldId.DELTA_AVERAGE
import io.github.sasker.skkst.core.display.FieldId.DELTA_PR
import io.github.sasker.skkst.core.display.FieldId.GEAR
import io.github.sasker.skkst.core.display.FieldId.GRADE
import io.github.sasker.skkst.core.display.FieldId.HEART_RATE
import io.github.sasker.skkst.core.display.FieldId.PR
import io.github.sasker.skkst.core.display.FieldId.PROJECTION
import io.github.sasker.skkst.core.display.FieldId.REMAINING
import io.github.sasker.skkst.core.display.FieldId.SPEED
import io.github.sasker.skkst.core.display.FieldId.TEMPERATURE
import io.github.sasker.skkst.core.display.FieldId.TIME
import kotlin.math.roundToInt

/**
 * Campos compuestos: varios campos simples en un mismo hueco, cada casilla con su color.
 * La disposición (fila, columna, 2×2, 2×3…) la elige la app según la forma del hueco.
 * Los configurables se pueden cambiar en los ajustes; [defaults] es la composición inicial.
 */
enum class MultiId(
    val typeId: String,
    val defaults: List<FieldId>,
    val configurable: Boolean,
    /** Columnas en un hueco ancho (p. ej. fila completa) y en uno estrecho o casi cuadrado (media fila). */
    val wideCols: Int,
    val narrowCols: Int,
    /** Lleva encima la franja "Segmento + progreso" (nombre, %, lo que queda y barra). */
    val withProgress: Boolean = false,
) {
    PR_AVERAGE("pr-average", listOf(PR, AVERAGE), false, wideCols = 2, narrowCols = 1),
    DELTAS("deltas", listOf(DELTA_PR, DELTA_AVERAGE), false, wideCols = 2, narrowCols = 1),
    TRIPLE("triple", listOf(TIME, REMAINING, PROJECTION), true, wideCols = 3, narrowCols = 1),
    HUD("hud", listOf(TIME, REMAINING, DELTA_PR, DELTA_AVERAGE), true, wideCols = 4, narrowCols = 2),
    HUD_REFS("hud-refs", listOf(PR, AVERAGE, DELTA_PR, DELTA_AVERAGE), true, wideCols = 4, narrowCols = 2),
    PANEL("panel", listOf(TIME, REMAINING, PROJECTION, PR, DELTA_PR, DELTA_AVERAGE), true, wideCols = 3, narrowCols = 2),

    /** Libres: sin relación con el segmento de fábrica y siempre en horizontal (1×3, 1×4 y 3+3). */
    FREE3("free-3", listOf(HEART_RATE, GRADE, SPEED), true, wideCols = 3, narrowCols = 3),
    FREE4("free-4", listOf(HEART_RATE, GRADE, SPEED, GEAR), true, wideCols = 4, narrowCols = 4),
    FREE6("free-6", listOf(HEART_RATE, GRADE, TEMPERATURE, SPEED, ASCENT, GEAR), true, wideCols = 3, narrowCols = 3),

    /** Segmento + progreso arriba y 3, 4 o 6 casillas debajo, en un solo campo. */
    SEGMENT_HUD3("segment-hud3", listOf(DELTA_PR, HEART_RATE, GRADE), true, wideCols = 3, narrowCols = 3, withProgress = true),
    SEGMENT_HUD4("segment-hud4", listOf(DELTA_PR, REMAINING, HEART_RATE, GRADE), true, wideCols = 4, narrowCols = 2, withProgress = true),

    /** Segmento + HUD6: el antiguo "Segmento + panel"; conserva el typeId para no perderlo de las páginas. */
    SEGMENT_PANEL("segment-panel", listOf(TIME, REMAINING, PROJECTION, PR, DELTA_PR, DELTA_AVERAGE),
        true, wideCols = 3, narrowCols = 2, withProgress = true);

    /** Etiquetas pequeñas (9 sp) en los de 6 casillas, para que los números quepan a su lado. */
    val smallLabels: Boolean get() = slots >= 6

    val slots: Int get() = defaults.size

    /** Columnas para un hueco de w × h píxeles: fila completa = "ancho" (relación ≥ 2,2). */
    fun cols(w: Float, h: Float) = if (w / h >= 2.2f) wideCols else narrowCols

    companion object {
        /** Datos que se pueden poner en una casilla (el nombre del segmento no cabe en una celda). */
        val SLOT_CHOICES = listOf(TIME, REMAINING, PROJECTION, PR, AVERAGE, DELTA_PR, DELTA_AVERAGE, FieldId.SPLIT,
            HEART_RATE, GRADE, SPEED, ASCENT, TEMPERATURE, GEAR)

        /** Nombre corto para los selectores de la pantalla de ajustes. */
        fun choiceName(id: FieldId, lang: Lang = Lang.ES) = Texts.of(lang).choiceName(id)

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
    fun render(d: Display, s: DisplaySettings): ProgressView = with(Texts.of(s.lang)) { renderIn(d, s) }

    private fun UiText.renderIn(d: Display, s: DisplaySettings): ProgressView = when (d) {
        Display.NotRiding -> ProgressView(headerSegment, "Sk-kST", noActivity, null, null)
        is Display.Far -> if (d.next != null && d.distanceM != null) {
            ProgressView(headerNext, d.next.name, Fields.distance(d.distanceM, s), null, null)
        } else ProgressView(headerSegment, noSegmentsNear, null, null, null)
        is Display.Approach -> ProgressView(
            headerAt(Fields.distance(d.distanceM, s).uppercase()), d.segment.name,
            "${Fields.distance(d.segment.lengthM, s)} · +${d.segment.elevGainM.roundToInt()} m", 0.0, null,
        )
        is Display.Active -> {
            val len = d.live.segment.lengthM.coerceAtLeast(1.0)
            val frac = (d.live.progressM / len).coerceIn(0.0, 1.0)
            val left = Profiles.ascentLeft(d.live.segment, d.live.progressM).roundToInt()
            ProgressView(
                header = headerProgress((frac * 100).roundToInt()),
                name = d.live.segment.name,
                right = if (d.live.offCourse) backOnCourse
                else leftWithGain(Fields.distance(d.live.remainingM, s), left),
                fraction = frac,
                ghost = d.live.ghostProgressM?.let { (it / len).coerceIn(0.0, 1.0) },
                tone = if (d.live.offCourse) Tone.WORSE else Tone.NONE,
            )
        }
        is Display.Result -> {
            val seg = Fields.render(FieldId.SEGMENT, d, s) // mismo texto de resultado que el campo Segmento
            ProgressView(headerResult, seg.value, d.segment.name, if (d.completed) 1.0 else null, null, seg.tone)
        }
    }

    /** Texto del tiempo para cabeceras compactas. */
    fun time(s: Double) = TimeFormat.elapsed(s)
}
