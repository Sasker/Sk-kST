package io.github.sasker.skkst.extension.fields

import android.content.Context
import android.graphics.Paint
import android.graphics.Typeface
import android.text.SpannableString
import android.text.Spanned
import android.text.style.TypefaceSpan
import android.util.TypedValue
import android.view.View
import android.widget.RemoteViews
import io.github.sasker.skkst.R
import io.github.sasker.skkst.core.display.Display
import io.github.sasker.skkst.core.display.DisplaySettings
import io.github.sasker.skkst.core.display.FieldId
import io.github.sasker.skkst.core.display.FieldView
import io.github.sasker.skkst.core.display.Fields
import io.github.sasker.skkst.core.display.MultiId
import io.github.sasker.skkst.core.display.Previews
import io.github.sasker.skkst.core.display.Progress
import io.github.sasker.skkst.core.display.ProgressView
import io.github.sasker.skkst.core.display.RideData
import io.github.sasker.skkst.core.display.Swatch
import io.github.sasker.skkst.core.display.Tone
import io.github.sasker.skkst.core.display.Texts
import io.github.sasker.skkst.core.display.forCell
import io.github.sasker.skkst.extension.ViewPacer
import io.github.sasker.skkst.extension.isVisibleFlow
import io.github.sasker.skkst.extension.safeNext
import io.github.sasker.skkst.extension.safeUpdate
import io.github.sasker.skkst.runtime.SegmentRuntime
import io.github.sasker.skkst.settings.Settings
import io.hammerhead.karooext.KarooSystemService
import io.hammerhead.karooext.extension.DataTypeImpl
import io.hammerhead.karooext.internal.ViewEmitter
import io.hammerhead.karooext.models.UpdateGraphicConfig
import io.hammerhead.karooext.models.ViewConfig
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.conflate
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.emptyFlow
import kotlinx.coroutines.flow.flatMapLatest
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.onStart
import kotlinx.coroutines.launch
import kotlin.math.max
import kotlin.math.min

/**
 * Campo de texto de Sk-kST: simple ([FieldId]) o doble ([PairId]). Todos comparten el mismo estado
 * ([SegmentRuntime.display]); cada uno lo formatea con [Fields.render].
 *
 * Ahorro: solo redibuja si el texto o el color cambian, si el campo está en la página visible y
 * como mucho al ritmo del ajuste de refresco (nunca a menos de 950 ms).
 */
class KstField private constructor(
    private val runtime: SegmentRuntime,
    private val karoo: KarooSystemService,
    extension: String,
    typeId: String,
    /** Campo simple (un dato, con icono) o compuesto (rejilla de casillas). */
    private val single: FieldId?,
    private val multi: MultiId?,
    /** Datos de cada casilla según los ajustes (los compuestos configurables cambian sin reiniciar). */
    private val parts: (Settings) -> List<FieldId>,
) : DataTypeImpl(extension, typeId) {

    companion object {
        fun single(runtime: SegmentRuntime, karoo: KarooSystemService, extension: String, id: FieldId) =
            KstField(runtime, karoo, extension, id.typeId, id, null) { listOf(id) }

        fun multi(runtime: SegmentRuntime, karoo: KarooSystemService, extension: String, id: MultiId) =
            KstField(runtime, karoo, extension, id.typeId, null, id) { it.slotsFor(id) }
    }

    /** Lo que se pinta: las casillas y, en Segmento + panel, la franja de progreso. Sirve de clave de redibujado. */
    private data class Frame(val views: List<FieldView>, val progress: ProgressView?)

    private fun views(d: Display, s: Settings, metric: Boolean, ride: RideData): Frame = s.display(metric).let { ds ->
        val ids = parts(s)
        // En las casillas de los compuestos, etiquetas cortas: dejan más sitio al número.
        val cells = if (single != null) ids.map { Fields.render(it, d, ds, ride) } else ids.map { Fields.render(it, d, ds, ride).forCell(it, Texts.of(ds.lang)) }
        val progress = if (multi?.withProgress == true) with(ProgressRenderer) { Progress.render(d, ds).quantized() } else null
        Frame(cells, progress)
    }

    private fun draw(context: Context, f: Frame, config: ViewConfig): RemoteViews = when {
        single != null -> FieldRenderer.single(context, single, f.views[0], config)
        f.progress != null -> {
            // Segmento + panel. El Karoo decide el alto del hueco (en una página de 2 filas puede
            // darle solo un tercio), así que se adapta:
            //  - hueco alto: 40 % para el progreso (nombre grande) y 60 % para la rejilla;
            //  - hueco bajo: franja compacta (nombre en la cabecera + barra) y el resto para la rejilla.
            val (w, h) = config.viewSize
            val density = context.resources.displayMetrics.density
            val tall = h >= 160 * density
            val topH = if (tall) (h * 2) / 5 else ((3 + 4 + 16 + 14) * density).toInt()
            val root = RemoteViews(context.packageName, if (tall) R.layout.field_split else R.layout.field_split_compact)
            root.addView(R.id.split_top,
                ProgressRenderer.render(context, f.progress, config.copy(viewSize = w to topH), compact = !tall))
            root.addView(R.id.split_bottom, FieldRenderer.grid(context, f.views, config.copy(viewSize = w to h - topH), multi!!))
            root
        }
        else -> FieldRenderer.grid(context, f.views, config, multi!!)
    }

    @OptIn(ExperimentalCoroutinesApi::class)
    override fun startView(context: Context, config: ViewConfig, emitter: ViewEmitter) {
        emitter.safeNext(UpdateGraphicConfig(showHeader = false))
        val scope = CoroutineScope(Dispatchers.Default + SupervisorJob())
        emitter.setCancellable { scope.cancel() }

        if (config.preview) {
            // Editor de páginas: rota ejemplos, sincronizados con el reloj para que todos los
            // campos enseñen el mismo momento a la vez.
            scope.launch {
                while (true) {
                    val d = Previews.current(Previews.SEGMENT_SEQUENCE)
                    val ride = Previews.current(Previews.ride(runtime.rideProfile.value))
                    emitter.safeUpdate(draw(context, views(d, runtime.settings.value, runtime.metric.value, ride), config))
                    delay(Previews.untilNextStepMs())
                }
            }
            return
        }

        val pacer = ViewPacer()
        scope.launch {
            // Sensores que piden las casillas ahora mismo (cambian si se cambian los ajustes).
            val ride = runtime.settings
                .map { s -> parts(s).filter { it.ride }.toSet() }
                .distinctUntilChanged()
                .flatMapLatest { runtime.sensors.flow(it) }
            // Fuera de la página visible no se escucha ni se dibuja nada.
            karoo.isVisibleFlow(dataTypeId).onStart { emit(true) }.distinctUntilChanged()
                .flatMapLatest { visible ->
                    if (!visible) emptyFlow()
                    else combine(runtime.display, runtime.settings, runtime.metric, ride) { d, s, metric, r -> Pair(views(d, s, metric, r), s) }
                }
                .distinctUntilChanged { a, b -> a.first == b.first }
                .conflate()
                .collect { (v: Frame, s: Settings) ->
                    pacer.awaitTurn(s.refreshS * 1000L)
                    emitter.safeUpdate(draw(context, v, config))
                }
        }
    }
}

/**
 * RemoteViews de los campos de texto con el aspecto de los nativos del Karoo. El tamaño del valor
 * se calcula midiendo el texto para que quepa en el hueco real del campo ([ViewConfig.viewSize]):
 * nunca se corta ni se sale, sea cual sea la página (8, 10 casillas, dobles…).
 */
object FieldRenderer {
    /** Letra de etiquetas y nombres. */
    private val paint = Paint(Paint.ANTI_ALIAS_FLAG).apply { typeface = Typeface.create("sans-serif-medium", Typeface.NORMAL) }

    /**
     * Letra de los números: la misma que usan los campos nativos del Karoo ("relative"), un 23 % más
     * estrecha, con el espaciado de los layouts. Si no existe, Android usa la normal y se mide igual.
     */
    private val numberPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        typeface = Typeface.create("relative", Typeface.NORMAL)
        letterSpacing = SPACING
    }
    private val textPaint = Paint(paint).apply { letterSpacing = SPACING }

    /** Igual que android:letterSpacing en los valores de field_cell, field_cell_inline y field_kst. */
    private const val SPACING = -0.04f

    /** Alto de línea / tamaño de letra sin "font padding", con un pequeño margen. */
    private const val LINE = 1.22f

    /** Alto que ocupan de verdad los dígitos y lo que baja de la línea (sin el hueco de arriba). */
    private const val DIGITS = 0.95f

    /** Los valores con letras (nombres, "Anulado") no van con la letra de los números: le faltan las tildes. */
    private fun isText(value: String) = value.any(Char::isLetter)

    private fun styled(value: String): CharSequence = if (!isText(value)) value else SpannableString(value).apply {
        setSpan(TypefaceSpan("sans-serif-medium"), 0, length, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
    }

    fun icon(id: FieldId) = when (id) {
        FieldId.SEGMENT -> R.drawable.ic_kst_segment
        FieldId.TIME -> R.drawable.ic_kst_time
        FieldId.PR -> R.drawable.ic_kst_pr
        FieldId.DELTA_PR, FieldId.DELTA_AVERAGE, FieldId.SPLIT -> R.drawable.ic_kst_delta
        FieldId.PROJECTION -> R.drawable.ic_kst_projection
        FieldId.REMAINING -> R.drawable.ic_kst_remaining
        FieldId.AVERAGE -> R.drawable.ic_kst_average
        FieldId.HEART_RATE -> R.drawable.ic_kst_heart
        FieldId.GRADE -> R.drawable.ic_kst_grade
        FieldId.SPEED -> R.drawable.ic_kst_speed
        FieldId.ASCENT -> R.drawable.ic_kst_ascent
        FieldId.TEMPERATURE -> R.drawable.ic_kst_temperature
        FieldId.GEAR -> R.drawable.ic_kst_gear
    }

    private class Metrics(context: Context, config: ViewConfig) {
        val dm = context.resources.displayMetrics
        val w = config.viewSize.first.toFloat()
        val h = config.viewSize.second.toFloat()
        val nativePx = sp(config.textSize.toFloat().coerceAtLeast(16f))
        fun dp(v: Float) = v * dm.density
        fun sp(v: Float) = TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_SP, v, dm)
    }

    /** Tamaño (px) más grande con el que [text] cabe en availW × availH, entre minPx y maxPx. */
    @Synchronized // el Paint se comparte entre los campos (hilos distintos)
    fun fit(text: String, availW: Float, availH: Float, maxPx: Float, minPx: Float): Float =
        fit(if (isText(text)) textPaint else numberPaint, text, availW, availH / LINE, maxPx, minPx)

    /** Como [fit], para un nombre pintado con la letra normal (Segmento + progreso). */
    @Synchronized
    fun fitName(text: String, availW: Float, availH: Float, maxPx: Float, minPx: Float): Float =
        fit(paint, text, availW, availH / LINE, maxPx, minPx)

    private fun fit(p: Paint, text: String, availW: Float, heightPx: Float, maxPx: Float, minPx: Float): Float {
        var size = min(maxPx, heightPx)
        p.textSize = size
        val tw = p.measureText(text)
        if (tw > availW && tw > 0f) size *= availW / tw * 0.98f
        return max(size, minPx)
    }

    fun single(context: Context, id: FieldId, v: FieldView, config: ViewConfig): RemoteViews {
        val m = Metrics(context, config)
        val rv = RemoteViews(context.packageName, R.layout.field_kst)
        rv.setImageViewResource(R.id.field_icon, icon(id))
        rv.setTextViewText(R.id.field_label, v.label)
        rv.setTextViewText(R.id.field_value, styled(v.value))

        val availW = m.w - m.dp(12f)
        val baseH = m.h - m.dp(3f + 2f + 14f + 1f) // padding + cabecera
        val subH = m.sp(11f) * LINE
        // La línea secundaria solo se muestra si deja sitio suficiente para el valor.
        val showSub = v.sub != null && baseH - subH >= m.sp(18f) * LINE
        val valueH = if (showSub) baseH - subH else baseH
        val maxPx = if (id == FieldId.SEGMENT) m.nativePx * 0.7f else m.nativePx
        rv.setTextViewTextSize(R.id.field_value, TypedValue.COMPLEX_UNIT_PX, fit(v.value, availW, valueH, maxPx, m.sp(12f)))
        if (showSub) {
            rv.setViewVisibility(R.id.field_sub, View.VISIBLE)
            rv.setTextViewText(R.id.field_sub, v.sub)
        }
        tone(context, rv, v, R.id.field_root, R.id.field_value, R.id.field_label, R.id.field_sub)
        return rv
    }

    /** Disposición elegida para una rejilla: filas × columnas y tipo de celda. */
    private data class GridPlan(val rows: Int, val cols: Int, val inline: Boolean, val cellW: Float, val cellH: Float)

    /**
     * Campo compuesto (2–6 casillas). Cada campo tiene una disposición fija para hueco ancho (fila
     * completa) y otra para hueco estrecho (media fila), elegidas para la bici: HUD 1×4, Panel 2×3,
     * dobles apilados en media fila ([MultiId.cols]). Las celdas altas ponen la etiqueta arriba; las
     * anchas y bajas, a la izquierda. Todas las casillas usan el mismo tamaño de letra para leerse
     * igual, y cada una tiene su propio color.
     */
    @Synchronized // comparte el Paint de medida con fit()
    fun grid(context: Context, views: List<FieldView>, config: ViewConfig, multi: MultiId): RemoteViews {
        val m = Metrics(context, config)
        val n = views.size
        // Panel y Segmento + panel: etiqueta más pequeña (9 sp) para que los números quepan al lado.
        val labelSp = if (multi.smallLabels) 9f else 11f
        paint.textSize = m.sp(labelSp)
        val labelW = views.maxOf { paint.measureText(it.label) } + m.dp(8f)
        val maxPx = m.nativePx * 0.85f

        fun plan(rows: Int, cols: Int): GridPlan {
            val cw = m.w / cols
            val ch = m.h / rows
            return GridPlan(rows, cols, cw / ch >= 2.4f, cw, ch)
        }
        fun valueBox(p: GridPlan, withSub: Boolean): Pair<Float, Float> = if (p.inline) {
            (p.cellW - m.dp(12f) - labelW) to (p.cellH - m.dp(6f))
        } else {
            // Padding (3+2) + etiqueta (13) + margen de seguridad (4) para que el número nunca se corte.
            val h = p.cellH - m.dp(3f + 2f + 13f + 4f) - if (withSub) m.sp(10f) * LINE else 0f
            (p.cellW - m.dp(6f)) to h
        }
        val cols = multi.cols(m.w, m.h).coerceIn(1, n).let { c -> if (n % c == 0) c else n }
        val best = plan(n / cols, cols)

        // Línea secundaria ("6 pasadas") solo si queda sitio para un valor legible.
        val showSub = views.any { it.sub != null } &&
            valueBox(best, true).second >= m.sp(16f) * LINE && (!best.inline || best.cellH >= m.sp(21f) * LINE)
        val (vw, vh) = valueBox(best, showSub && !best.inline)
        // Cada casilla con la letra más grande que le cabe: un valor largo ("2,05 km") no encoge a
        // los demás. Encima de la bici, números grandes valen más que la uniformidad.
        val sizes = if (best.inline) {
            views.map { fit(it.value, vw, vh, maxPx, m.sp(11f)) }
        } else {
            // Celda en bloque (etiqueta arriba-izquierda, número abajo-derecha, como los nativos):
            //  a) número a todo el alto, pero a la derecha de la etiqueta (sin pisarla), o
            //  b) número debajo de la etiqueta, a todo el ancho. Gana el que dé la letra mayor.
            val availW = best.cellW - m.dp(6f)
            val fullH = best.cellH - m.dp(3f + 1f + 3f)
            val labelH = m.sp(labelSp) * LINE + m.dp(2f)
            views.map { v ->
                paint.textSize = m.sp(labelSp)
                val beside = availW - paint.measureText(v.label) - m.dp(6f)
                // Debajo de la etiqueta los números pueden crecer más: el hueco vacío de encima de los
                // dígitos puede quedar a la altura de la etiqueta sin taparla.
                val belowH = if (isText(v.value)) fullH - labelH else min((fullH - labelH) * LINE / DIGITS, fullH)
                max(
                    fit(v.value, beside, fullH, maxPx, 1f),
                    fit(v.value, availW, belowH, maxPx, m.sp(11f)),
                )
            }
        }

        val root = RemoteViews(context.packageName, R.layout.field_grid)
        for (r in 0 until best.rows) {
            val row = RemoteViews(context.packageName, R.layout.field_grid_row)
            for (c in 0 until best.cols) {
                val idx = r * best.cols + c
                val v = views[idx]
                val cell = RemoteViews(context.packageName, if (best.inline) R.layout.field_cell_inline else R.layout.field_cell)
                cell.setTextViewText(R.id.cell_label, v.label)
                cell.setTextViewTextSize(R.id.cell_label, TypedValue.COMPLEX_UNIT_SP, labelSp)
                cell.setTextViewText(R.id.cell_value, styled(v.value))
                cell.setTextViewTextSize(R.id.cell_value, TypedValue.COMPLEX_UNIT_PX, sizes[idx])
                if (showSub && v.sub != null) {
                    cell.setViewVisibility(R.id.cell_sub, View.VISIBLE)
                    cell.setTextViewText(R.id.cell_sub, v.sub)
                }
                tone(context, cell, v, R.id.cell_root, R.id.cell_value, R.id.cell_label, R.id.cell_sub)
                row.addView(R.id.row_root, cell)
            }
            root.addView(R.id.grid_root, row)
        }
        return root
    }

    private fun tone(context: Context, rv: RemoteViews, v: FieldView, root: Int, value: Int, label: Int, sub: Int) {
        v.swatch?.let { return paint(rv, it, root, value, label, sub) }
        val bg = when (v.tone) {
            Tone.NONE -> return
            Tone.BETTER -> R.color.kst_better
            Tone.NEUTRAL -> R.color.kst_neutral
            Tone.WORSE -> R.color.kst_worse
            Tone.HIGHLIGHT -> R.color.kst_highlight
        }
        rv.setInt(root, "setBackgroundColor", context.getColor(bg))
        rv.setTextColor(value, context.getColor(R.color.kst_text_on_color))
        val labelColor = context.getColor(R.color.kst_label_on_color)
        rv.setTextColor(label, labelColor)
        rv.setTextColor(sub, labelColor)
    }

    /** Datos de la salida: fondo de la paleta y texto negro o blanco, el que mejor se lea encima. */
    private fun paint(rv: RemoteViews, s: Swatch, root: Int, value: Int, label: Int, sub: Int) {
        val text = if (s.darkText) 0xFF000000.toInt() else 0xFFFFFFFF.toInt()
        rv.setInt(root, "setBackgroundColor", s.argb.toInt())
        for (id in listOf(value, label, sub)) rv.setTextColor(id, text)
    }
}
