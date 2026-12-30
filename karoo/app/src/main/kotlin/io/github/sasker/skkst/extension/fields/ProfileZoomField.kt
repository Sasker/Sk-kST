package io.github.sasker.skkst.extension.fields

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import io.github.sasker.skkst.core.display.Display
import io.github.sasker.skkst.core.display.Previews
import io.github.sasker.skkst.core.display.Profiles
import io.github.sasker.skkst.core.display.ZoomPlanner
import io.github.sasker.skkst.core.display.ZoomView
import io.github.sasker.skkst.core.display.Zooms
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
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.emptyFlow
import kotlinx.coroutines.flow.flatMapLatest
import kotlinx.coroutines.flow.flow
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.onStart
import kotlinx.coroutines.launch
import kotlin.math.max
import kotlin.math.roundToInt

/**
 * Campo Perfil zoom: alterna el perfil entero (igual que el campo Perfil) con la zona próxima
 * ampliada. Fuera de un segmento, y en los cortos, el perfil entero. Sin textos: el color ya dice la
 * pendiente (los % se probaron en la dev.19: se montaban con las bolitas y no aportaban).
 *
 * Ahorro: con zoom la imagen avanza a saltos de 25 m; entre salto y salto no se envía nada.
 */
class ProfileZoomField(
    private val runtime: SegmentRuntime,
    private val karoo: KarooSystemService,
    extension: String,
) : DataTypeImpl(extension, TYPE_ID) {

    /** Lo que se pinta: o el perfil entero o el zoom. Sirve de clave de redibujado. */
    private data class Frame(val full: ProfileKey?, val zoom: ZoomKey?)

    @OptIn(ExperimentalCoroutinesApi::class)
    override fun startView(context: Context, config: ViewConfig, emitter: ViewEmitter) {
        emitter.safeNext(UpdateGraphicConfig(showHeader = false))
        val scope = CoroutineScope(Dispatchers.Default + SupervisorJob())
        emitter.setCancellable { scope.cancel() }
        val w = config.viewSize.first.coerceAtLeast(60)
        val h = config.viewSize.second.coerceAtLeast(40)
        val density = context.resources.displayMetrics.density
        val full = ProfilePainter(w, h, density)
        val zoomed = ZoomPainter(w, h, density)

        fun frame(d: Display, zoom: ZoomView?) =
            if (zoom != null) Frame(null, zoomed.key(zoom)) else Frame(full.key(Profiles.of(d), d), null)
        fun draw(f: Frame) = ProfileDrawing.view(context, f.zoom?.let(zoomed::draw) ?: full.draw(f.full!!))

        if (config.preview) {
            // Editor de páginas: los mismos ejemplos que el resto, uno con zoom y otro entero.
            scope.launch {
                while (true) {
                    val d = Previews.current(Previews.SEGMENT_SEQUENCE)
                    val zoom = (d as? Display.Active)?.takeIf { Previews.evenStep() }?.let { Zooms.of(it.live, PREVIEW_AHEAD_M) }
                    emitter.safeUpdate(draw(frame(d, zoom)))
                    delay(Previews.untilNextStepMs())
                }
            }
            return
        }

        val planner = ZoomPlanner()
        // Qué vista toca, según el ajuste; avisa solo cuando cambia.
        val zoomTurn = runtime.settings.map { it.zoomMode }.distinctUntilChanged().flatMapLatest { mode ->
            flow {
                while (true) {
                    val now = System.currentTimeMillis()
                    emit(mode.showsZoom(now))
                    delay(mode.untilSwitchMs(now))
                }
            }.distinctUntilChanged()
        }
        scope.launch {
            // Fuera de la página visible no se escucha ni se dibuja nada.
            karoo.isVisibleFlow(dataTypeId).onStart { emit(true) }.distinctUntilChanged()
                .flatMapLatest { visible ->
                    if (!visible) emptyFlow()
                    else combine(runtime.display, runtime.settings, zoomTurn) { d, s, turn ->
                        // La velocidad se sigue midiendo aunque toque el perfil entero.
                        val plan = (d as? Display.Active)?.let { planner.plan(it.live) }
                        Pair(frame(d, plan.takeIf { turn }), s.refreshS)
                    }
                }
                .distinctUntilChanged { a, b -> a.first == b.first }
                .pacedLatest { it.second * 1000L }
                .collect { emitter.safeUpdate(draw(it.first)) }
        }
    }

    companion object {
        const val TYPE_ID = "profile-zoom"
        private const val PREVIEW_AHEAD_M = 500.0
    }
}

/** Clave de redibujado del zoom: el trozo, tu posición (cada 25 m) y el fantasma (en saltos de píxeles). */
data class ZoomKey(val segmentId: String, val fromM: Double, val toM: Double, val youM: Double, val ghostStep: Int?, val view: ZoomView) {
    override fun equals(other: Any?) = other is ZoomKey && segmentId == other.segmentId && fromM == other.fromM &&
        toM == other.toM && youM == other.youM && ghostStep == other.ghostStep
    override fun hashCode() = listOf(segmentId, fromM, toM, youM, ghostStep).hashCode()
}

class ZoomPainter(private val w: Int, private val h: Int, density: Float) {
    private val pad = 4f * density
    private val ball = 6f * density
    private fun x(v: ZoomView, m: Double) = (pad + (m - v.fromM) / (v.toM - v.fromM) * (w - 2 * pad)).toFloat()

    fun key(v: ZoomView): ZoomKey {
        val step = v.ghostM?.let {
            when {
                it < v.fromM -> Int.MIN_VALUE
                it > v.toM -> Int.MAX_VALUE
                else -> (x(v, it) / GHOST_STEP_PX).roundToInt()
            }
        }
        return ZoomKey(v.segment.id, v.fromM, v.toM, v.youM, step, v)
    }

    fun draw(k: ZoomKey): Bitmap {
        val v = k.view
        val seg = v.segment
        val out = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888)
        val c = Canvas(out)
        val bottom = h - pad
        val top = pad + ball * 2 // sitio para la bolita en el punto más alto

        val inside = seg.profile.elev.filterIndexed { i, _ -> i * seg.profile.stepM in v.fromM..v.toM } +
            Profiles.elevAt(seg, v.fromM) + Profiles.elevAt(seg, v.toM)
        val minE = inside.min()
        // Un trozo casi llano no se estira hasta parecer un muro.
        val maxE = max(inside.max(), minE + (v.toM - v.fromM) * MIN_RISE)
        fun y(e: Double) = (bottom - (e - minE) / (maxE - minE) * (bottom - top)).toFloat()
        fun ground(m: Double) = y(Profiles.elevAt(seg, m))

        ProfileDrawing.profile(c, seg, v.fromM, v.toM, { x(v, it) }, ::y, bottom, ball)
        v.ghostM?.let {
            when {
                it < v.fromM -> ProfileDrawing.ghostArrow(c, false, ground(v.fromM), ball, w)
                it > v.toM -> ProfileDrawing.ghostArrow(c, true, ground(v.toM), ball, w)
                else -> ProfileDrawing.ghost(c, x(v, it), ground(it), ball, w)
            }
        }
        ProfileDrawing.you(c, x(v, v.youM), ground(v.youM), ball, w)
        return out
    }

    private companion object {
        const val GHOST_STEP_PX = 6f
        const val MIN_RISE = 0.06
    }
}
