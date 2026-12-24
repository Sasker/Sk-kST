package io.github.sasker.skkst.extension.fields

import io.github.sasker.skkst.core.display.Lang
import io.github.sasker.skkst.core.display.Texts
import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.Path
import android.graphics.Typeface
import android.widget.RemoteViews
import io.github.sasker.skkst.R
import io.github.sasker.skkst.core.display.Display
import io.github.sasker.skkst.core.display.Previews
import io.github.sasker.skkst.core.display.ProfileView
import io.github.sasker.skkst.core.display.Profiles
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
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt

/**
 * Campo gráfico de perfil: elevación del segmento coloreada por pendiente (tramos del Desnivel), tu
 * posición (bolita blanca) y el fantasma de la referencia (bolita azul).
 *
 * Ahorro: el perfil coloreado se dibuja una vez por segmento y tamaño; en cada refresco solo se
 * copian las bolitas, y no se redibuja si no se han movido al menos un píxel.
 */
class ProfileField(
    private val runtime: SegmentRuntime,
    private val karoo: KarooSystemService,
    extension: String,
) : DataTypeImpl(extension, TYPE_ID) {

    override fun startView(context: Context, config: ViewConfig, emitter: ViewEmitter) {
        emitter.safeNext(UpdateGraphicConfig(showHeader = false))
        val scope = CoroutineScope(Dispatchers.Default + SupervisorJob())
        emitter.setCancellable { scope.cancel() }
        val painter = ProfilePainter(config.viewSize.first.coerceAtLeast(60), config.viewSize.second.coerceAtLeast(40),
            context.resources.displayMetrics.density)

        if (config.preview) {
            scope.launch {
                while (true) {
                    val d = Previews.current(Previews.SEGMENT_SEQUENCE)
                    emitter.safeUpdate(render(context, painter.draw(painter.key(Profiles.of(d), d))))
                    delay(Previews.untilNextStepMs())
                }
            }
            return
        }

        val pacer = ViewPacer()
        scope.launch {
            combine(runtime.display, runtime.settings, karoo.isVisibleFlow(dataTypeId).onStart { emit(true) }) { d, s, visible ->
                if (visible) Pair(painter.key(Profiles.of(d), d), s.refreshS) else null
            }
                .filterNotNull()
                .distinctUntilChanged { a, b -> a.first == b.first }
                .conflate()
                .collect { (key, refreshS) ->
                    pacer.awaitTurn(refreshS * 1000L)
                    emitter.safeUpdate(render(context, painter.draw(key)))
                }
        }
    }

    private fun render(context: Context, bitmap: Bitmap) =
        RemoteViews(context.packageName, R.layout.field_profile).apply { setImageViewBitmap(R.id.profile_image, bitmap) }

    companion object {
        const val TYPE_ID = "profile"
    }
}

/** Clave de redibujado: solo cambia si algo visible cambia (posiciones en píxeles, textos). */
data class ProfileKey(val segmentId: String?, val youPx: Int?, val ghostPx: Int?, val header: String, val view: ProfileView) {
    override fun equals(other: Any?) = other is ProfileKey && segmentId == other.segmentId &&
        youPx == other.youPx && ghostPx == other.ghostPx && header == other.header
    override fun hashCode() = listOf(segmentId, youPx, ghostPx, header).hashCode()
}

class ProfilePainter(private val w: Int, private val h: Int, density: Float) {
    private val pad = 4f * density
    private val headerH = 15f * density
    private val ball = 6f * density
    private var cacheId: String? = null
    private var cache: Bitmap? = null

    private val textPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = 0xFFFFFFFF.toInt(); textSize = 11f * density; typeface = Typeface.DEFAULT_BOLD
    }
    private val textStroke = Paint(textPaint).apply {
        color = 0xFF000000.toInt(); style = Paint.Style.STROKE; strokeWidth = 3f * density
    }

    private fun x(m: Double, length: Double) = (pad + (m / length).coerceIn(0.0, 1.0) * (w - 2 * pad)).toFloat()

    fun key(v: ProfileView, d: Display): ProfileKey {
        val seg = v.segment
        val header = header(v, d)
        if (seg == null) return ProfileKey(null, null, null, header, v)
        return ProfileKey(seg.id, v.youM?.let { x(it, seg.lengthM).roundToInt() },
            v.ghostM?.let { x(it, seg.lengthM).roundToInt() }, header, v)
    }

    private fun header(v: ProfileView, d: Display): String {
        val seg = v.segment ?: return if (d is Display.NotRiding) "Sk-kST" else Texts.of(Lang.current()).noSegment
        val grade = v.gradePct
        return if (grade != null) {
            "%.1f %%  ·  +%d m".format(grade, (v.ascentLeftM ?: 0.0).roundToInt()).replace('.', Texts.of(Lang.current()).decimalSep)
        } else "${seg.name}  ·  +${seg.elevGainM.roundToInt()} m"
    }

    fun draw(k: ProfileKey): Bitmap {
        val v = k.view
        val out = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888)
        val c = Canvas(out)
        val seg = v.segment
        if (seg != null) {
            if (cacheId != seg.id) { cache?.recycle(); cache = base(seg); cacheId = seg.id }
            c.drawBitmap(cache!!, 0f, 0f, null)
            val len = seg.lengthM
            fun yAt(m: Double) = yOf(seg, Profiles.elevAt(seg, m))
            v.ghostM?.let { drawBall(c, x(it, len), yAt(it) - ball, 0xFF4AA8FF.toInt(), 0xFF0B2A4A.toInt()) }
            v.youM?.let { drawBall(c, x(it, len), yAt(it) - ball, 0xFFFFFFFF.toInt(), 0xFF000000.toInt()) }
        }
        drawText(c, k.header, pad, headerH - 4f)
        return out
    }

    private var minE = 0.0
    private var maxE = 1.0

    private fun yOf(seg: io.github.sasker.skkst.core.model.Segment, e: Double): Float {
        val top = headerH + ball * 2
        val bottom = h - pad
        return (bottom - (e - minE) / (maxE - minE) * (bottom - top)).toFloat()
    }

    /** Perfil coloreado del segmento (se dibuja una vez y se reutiliza). */
    private fun base(seg: io.github.sasker.skkst.core.model.Segment): Bitmap {
        val e = seg.profile.elev
        minE = e.min()
        maxE = max(e.max(), minE + 20.0)
        val bmp = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888)
        val c = Canvas(bmp)
        val step = seg.profile.stepM
        val fill = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.FILL_AND_STROKE; strokeWidth = 1f }
        for (k in 0 until e.size - 1) {
            val a = max(0, k - 1)
            val b = min(e.size - 1, k + 2)
            val grade = (e[b] - e[a]) / ((b - a) * step) * 100.0
            fill.color = Profiles.gradeColor(grade).toInt()
            val m0 = k * step
            val m1 = min((k + 1) * step, seg.lengthM)
            val p = Path().apply {
                moveTo(x(m0, seg.lengthM), (h - pad))
                lineTo(x(m0, seg.lengthM), yOf(seg, e[k]))
                lineTo(x(m1, seg.lengthM), yOf(seg, e[k + 1]))
                lineTo(x(m1, seg.lengthM), (h - pad))
                close()
            }
            c.drawPath(p, fill)
        }
        val line = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = 0xFFFFFFFF.toInt(); style = Paint.Style.STROKE; strokeWidth = 1.5f }
        val outline = Path()
        for (k in e.indices) {
            val px = x(min(k * step, seg.lengthM), seg.lengthM)
            val py = yOf(seg, e[k])
            if (k == 0) outline.moveTo(px, py) else outline.lineTo(px, py)
        }
        c.drawPath(outline, line)
        // Parciales: línea vertical discontinua (blanca con borde negro, se ve sobre cualquier color).
        val dash = android.graphics.DashPathEffect(floatArrayOf(4f, 3f), 0f)
        val under = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = 0xFF000000.toInt(); style = Paint.Style.STROKE; strokeWidth = 3f; pathEffect = dash }
        val over = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = 0xFFFFFFFF.toInt(); style = Paint.Style.STROKE; strokeWidth = 1.5f; pathEffect = dash }
        for (sp in seg.splits) {
            val px = x(sp.distM, seg.lengthM)
            val top = yOf(seg, Profiles.elevAt(seg, sp.distM)) - ball
            c.drawLine(px, top, px, h - pad, under)
            c.drawLine(px, top, px, h - pad, over)
        }
        return bmp
    }

    private fun drawBall(c: Canvas, rawX: Float, cy: Float, fill: Int, stroke: Int) {
        val r = ball + 1.5f
        val cx = rawX.coerceIn(r, w - r) // al principio y al final del segmento no se corta
        val p = Paint(Paint.ANTI_ALIAS_FLAG)
        p.color = stroke; c.drawCircle(cx, cy, ball + 1.5f, p)
        p.color = fill; c.drawCircle(cx, cy, ball, p)
    }

    private fun drawText(c: Canvas, text: String, x: Float, y: Float) {
        c.drawText(text, x, y, textStroke)
        c.drawText(text, x, y, textPaint)
    }
}
