package io.github.sasker.skkst.extension.fields

import io.github.sasker.skkst.core.display.Lang
import io.github.sasker.skkst.core.display.Texts
import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.Typeface
import io.github.sasker.skkst.core.display.Display
import io.github.sasker.skkst.core.display.Previews
import io.github.sasker.skkst.core.display.ProfileView
import io.github.sasker.skkst.core.display.Profiles
import io.github.sasker.skkst.core.model.Segment
import io.github.sasker.skkst.extension.isVisibleFlow
import io.github.sasker.skkst.extension.pacedLatest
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
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.filterNotNull
import kotlinx.coroutines.flow.onStart
import kotlinx.coroutines.launch
import kotlin.math.max
import kotlin.math.roundToInt

/**
 * Campo gráfico de perfil: elevación del segmento coloreada por pendiente (tramos del Desnivel), tu
 * posición (bolita blanca) y el fantasma de la referencia (bolita azul).
 *
 * Ahorro: el perfil coloreado se dibuja una vez por segmento y tamaño; en cada refresco solo se
 * pintan las bolitas, y solo si alguna se ha movido [ProfilePainter.STEP_PX] píxeles. Sin textos
 * encima: un número que cambia cada segundo obligaría a enviar la imagen entera cada segundo.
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
                    emitter.safeUpdate(ProfileDrawing.view(context, painter.draw(painter.key(Profiles.of(d), d))))
                    delay(Previews.untilNextStepMs())
                }
            }
            return
        }

        scope.launch {
            combine(runtime.display, runtime.settings, karoo.isVisibleFlow(dataTypeId).onStart { emit(true) }) { d, s, visible ->
                if (visible) Pair(painter.key(Profiles.of(d), d), s.refreshS) else null
            }
                .filterNotNull()
                .distinctUntilChanged { a, b -> a.first == b.first }
                .pacedLatest { it.second * 1000L }
                .collect { emitter.safeUpdate(ProfileDrawing.view(context, painter.draw(it.first))) }
        }
    }

    companion object {
        const val TYPE_ID = "profile"
    }
}

/** Clave de redibujado: solo cambia si algo visible cambia (posiciones, en saltos de unos píxeles, o el aviso). */
data class ProfileKey(val segmentId: String?, val youStep: Int?, val ghostStep: Int?, val message: String?, val view: ProfileView) {
    override fun equals(other: Any?) = other is ProfileKey && segmentId == other.segmentId &&
        youStep == other.youStep && ghostStep == other.ghostStep && message == other.message
    override fun hashCode() = listOf(segmentId, youStep, ghostStep, message).hashCode()
}

class ProfilePainter(private val w: Int, private val h: Int, density: Float) {
    private val pad = 4f * density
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
        if (seg == null) {
            return ProfileKey(null, null, null, if (d is Display.NotRiding) "Sk-kST" else Texts.of(Lang.current()).noSegment, v)
        }
        fun step(m: Double) = (x(m, seg.lengthM) / STEP_PX).roundToInt()
        return ProfileKey(seg.id, v.youM?.let(::step), v.ghostM?.let(::step), null, v)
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
            fun yAt(m: Double) = yOf(Profiles.elevAt(seg, m))
            v.ghostM?.let { ProfileDrawing.ghost(c, x(it, len), yAt(it), ball, w) }
            v.youM?.let { ProfileDrawing.you(c, x(it, len), yAt(it), ball, w) }
        }
        k.message?.let { drawText(c, it, pad, pad + textPaint.textSize) }
        return out
    }

    private var minE = 0.0
    private var maxE = 1.0

    private fun yOf(e: Double): Float {
        val top = pad + ball * 2 // sitio para la bolita en el punto más alto
        val bottom = h - pad
        return (bottom - (e - minE) / (maxE - minE) * (bottom - top)).toFloat()
    }

    /** Perfil coloreado del segmento (se dibuja una vez y se reutiliza). */
    private fun base(seg: Segment): Bitmap {
        minE = seg.profile.elev.min()
        maxE = max(seg.profile.elev.max(), minE + 20.0)
        val bmp = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888)
        ProfileDrawing.profile(Canvas(bmp), seg, 0.0, seg.lengthM, { x(it, seg.lengthM) }, { yOf(it) }, h - pad, ball)
        return bmp
    }

    private fun drawText(c: Canvas, text: String, x: Float, y: Float) {
        c.drawText(text, x, y, textStroke)
        c.drawText(text, x, y, textPaint)
    }

    companion object {
        /** Salto mínimo de una bolita para volver a enviar la imagen (la bolita mide más de 20 px). */
        const val STEP_PX = 3f
    }
}
