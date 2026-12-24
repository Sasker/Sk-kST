package io.github.sasker.skkst.extension.fields

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.RectF
import android.util.TypedValue
import android.view.View
import android.widget.RemoteViews
import io.github.sasker.skkst.R
import io.github.sasker.skkst.core.display.Display
import io.github.sasker.skkst.core.display.Previews
import io.github.sasker.skkst.core.display.Progress
import io.github.sasker.skkst.core.display.ProgressView
import io.github.sasker.skkst.core.display.Tone
import io.github.sasker.skkst.extension.ViewPacer
import io.github.sasker.skkst.extension.isVisibleFlow
import io.github.sasker.skkst.extension.safeNext
import io.github.sasker.skkst.extension.safeUpdate
import io.github.sasker.skkst.runtime.SegmentRuntime
import io.hammerhead.karooext.KarooSystemService
import io.hammerhead.karooext.extension.DataTypeImpl
import io.hammerhead.karooext.internal.ViewEmitter
import io.hammerhead.karooext.models.UpdateGraphicConfig
import io.hammerhead.karooext.models.ViewConfig
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.conflate
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.filterNotNull
import kotlinx.coroutines.flow.onStart
import kotlinx.coroutines.launch
import kotlin.math.roundToInt

/**
 * Campo "Segmento + progreso" (pensado para una fila completa): nombre, % recorrido, lo que queda
 * (distancia y desnivel) y una barra con tu posición y la del fantasma de la referencia.
 * Sustituye a los campos Segmento + Restante.
 */
class ProgressField(
    private val runtime: SegmentRuntime,
    private val karoo: KarooSystemService,
    extension: String,
) : DataTypeImpl(extension, TYPE_ID) {

    override fun startView(context: Context, config: ViewConfig, emitter: ViewEmitter) {
        emitter.safeNext(UpdateGraphicConfig(showHeader = false))
        val scope = CoroutineScope(Dispatchers.Default + SupervisorJob())
        emitter.setCancellable { scope.cancel() }

        fun view(d: Display) = Progress.render(d, runtime.settings.value.display(runtime.metric.value))

        if (config.preview) {
            scope.launch {
                while (true) {
                    emitter.safeUpdate(ProgressRenderer.render(context, view(Previews.current(Previews.SEGMENT_SEQUENCE)), config))
                    delay(Previews.untilNextStepMs())
                }
            }
            return
        }

        val pacer = ViewPacer()
        scope.launch {
            combine(runtime.display, runtime.settings, runtime.metric, karoo.isVisibleFlow(dataTypeId).onStart { emit(true) }) { d, s, metric, visible ->
                if (visible) Pair(Progress.render(d, s.display(metric)), s.refreshS) else null
            }
                .filterNotNull()
                // La barra solo se redibuja si se mueve al menos un 0,5 % (≈ 2 px en una fila completa).
                .distinctUntilChanged { a, b -> with(ProgressRenderer) { a.first.quantized() == b.first.quantized() } }
                .conflate()
                .collect { (v, refreshS) ->
                    pacer.awaitTurn(refreshS * 1000L)
                    emitter.safeUpdate(ProgressRenderer.render(context, v, config))
                }
        }
    }

    companion object {
        const val TYPE_ID = "segment-progress"
    }
}

/** Dibujo de la parte "Segmento + progreso" (lo reutiliza el campo Segmento + panel). */
object ProgressRenderer {
    /** Para no redibujar la barra si se mueve menos de un 0,5 % (≈ 2 px en una fila completa). */
    fun ProgressView.quantized() =
        copy(fraction = fraction?.let { (it * 200).roundToInt() / 200.0 }, ghost = ghost?.let { (it * 200).roundToInt() / 200.0 })

    /**
     * @param compact franja de una sola línea (para Segmento + panel en huecos bajos): el nombre va
     *   en la cabecera junto al % y debajo solo la barra; todo el resto del alto queda para el panel.
     */
    fun render(context: Context, v: ProgressView, config: ViewConfig, compact: Boolean = false): RemoteViews {
        val dm = context.resources.displayMetrics
        fun dp(x: Float) = x * dm.density
        fun sp(x: Float) = TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_SP, x, dm)
        val w = config.viewSize.first.toFloat()
        val h = config.viewSize.second.toFloat()

        val rv = RemoteViews(context.packageName, R.layout.field_progress)
        rv.setTextViewText(R.id.progress_right, v.right ?: "")
        if (compact) {
            // "SEGMENTO · 38 %" → "Alto del Pinar · 38 %"; "EN 450 M" → "EN 450 M · Alto del Pinar".
            val header = if (v.header.startsWith("SEGMENTO")) v.name + v.header.removePrefix("SEGMENTO")
            else "${v.header} · ${v.name}"
            rv.setTextViewText(R.id.progress_header, header)
            rv.setTextViewTextSize(R.id.progress_header, TypedValue.COMPLEX_UNIT_SP, 13f)
            rv.setViewVisibility(R.id.progress_name, View.GONE)
        } else {
            rv.setTextViewText(R.id.progress_header, v.header)
            rv.setTextViewText(R.id.progress_name, v.name)
            val barH = if (v.fraction != null) dp(14f) else 0f
            val nameH = h - dp(3f + 4f + 14f) - barH
            val maxPx = sp(config.textSize.toFloat().coerceAtLeast(16f)) * 0.7f
            rv.setTextViewTextSize(R.id.progress_name, TypedValue.COMPLEX_UNIT_PX,
                FieldRenderer.fitName(v.name, w - dp(12f), nameH, maxPx, sp(12f)))
        }

        if (v.fraction != null) {
            rv.setViewVisibility(R.id.progress_bar, View.VISIBLE)
            rv.setImageViewBitmap(R.id.progress_bar, bar(context, (w - dp(12f)).toInt(), dp(14f).toInt(), v))
        }
        if (v.tone != Tone.NONE) {
            val bg = when (v.tone) {
                Tone.BETTER -> R.color.kst_better
                Tone.NEUTRAL -> R.color.kst_neutral
                Tone.WORSE -> R.color.kst_worse
                else -> R.color.kst_highlight
            }
            rv.setInt(R.id.progress_root, "setBackgroundColor", context.getColor(bg))
            rv.setTextColor(R.id.progress_name, context.getColor(R.color.kst_text_on_color))
            val label = context.getColor(R.color.kst_label_on_color)
            rv.setTextColor(R.id.progress_header, label)
            rv.setTextColor(R.id.progress_right, label)
        }
        return rv
    }

    /** Barra: pista gris, tramo recorrido en naranja, fantasma (azul) y tu posición (blanca). */
    fun bar(context: Context, w: Int, h: Int, v: ProgressView): Bitmap {
        val bmp = Bitmap.createBitmap(w.coerceAtLeast(20), h.coerceAtLeast(6), Bitmap.Config.ARGB_8888)
        val c = Canvas(bmp)
        val p = Paint(Paint.ANTI_ALIAS_FLAG)
        val r = bmp.height / 2f
        val trackH = bmp.height * 0.5f
        val top = (bmp.height - trackH) / 2f
        p.color = 0xFF555555.toInt()
        c.drawRoundRect(RectF(r, top, bmp.width - r, top + trackH), trackH / 2, trackH / 2, p)
        fun x(f: Double) = (r + f.coerceIn(0.0, 1.0) * (bmp.width - 2 * r)).toFloat()
        val f = v.fraction ?: 0.0
        p.color = if (v.tone == Tone.NONE) context.getColor(R.color.kst_accent) else 0xFFFFFFFF.toInt()
        if (f > 0) c.drawRoundRect(RectF(r, top, x(f), top + trackH), trackH / 2, trackH / 2, p)
        v.ghost?.let { g ->
            p.color = 0xFF0B2A4A.toInt(); c.drawCircle(x(g), r, r, p)
            p.color = 0xFF4AA8FF.toInt(); c.drawCircle(x(g), r, r - 2f, p)
        }
        if (f > 0 && f < 1) {
            p.color = 0xFF000000.toInt(); c.drawCircle(x(f), r, r, p)
            p.color = 0xFFFFFFFF.toInt(); c.drawCircle(x(f), r, r - 2f, p)
        }
        return bmp
    }
}
