package io.github.sasker.skkst.extension.fields

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.DashPathEffect
import android.graphics.Paint
import android.graphics.Path
import android.widget.RemoteViews
import io.github.sasker.skkst.R
import io.github.sasker.skkst.core.display.Profiles
import io.github.sasker.skkst.core.model.Segment
import kotlin.math.ceil
import kotlin.math.max
import kotlin.math.min

/** Piezas comunes de los campos Perfil y Perfil zoom: se ven igual en los dos. */
object ProfileDrawing {
    private const val WHITE = 0xFFFFFFFF.toInt()
    private const val BLACK = 0xFF000000.toInt()
    private const val GHOST = 0xFF4AA8FF.toInt()
    private const val GHOST_EDGE = 0xFF0B2A4A.toInt()

    fun view(context: Context, bitmap: Bitmap) =
        RemoteViews(context.packageName, R.layout.field_profile).apply { setImageViewBitmap(R.id.profile_image, bitmap) }

    /**
     * Perfil de [from] a [to] metros coloreado por pendiente, con el contorno blanco y los parciales.
     * [x] pasa de metros a píxeles e [y], de altitud a píxeles.
     */
    fun profile(c: Canvas, seg: Segment, from: Double, to: Double, x: (Double) -> Float, y: (Double) -> Float, bottom: Float, ball: Float) {
        val e = seg.profile.elev
        val step = seg.profile.stepM
        val first = (from / step).toInt().coerceIn(0, e.size - 2)
        val last = ceil(to / step).toInt().coerceIn(first + 1, e.size - 1)
        fun point(m: Double) = m.coerceIn(from, min(to, seg.lengthM)).let { x(it) to y(Profiles.elevAt(seg, it)) }

        val fill = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.FILL_AND_STROKE; strokeWidth = 1f }
        val outline = Path()
        for (k in first until last) {
            val a = max(0, k - 1)
            val b = min(e.size - 1, k + 2)
            fill.color = Profiles.gradeColor((e[b] - e[a]) / ((b - a) * step) * 100.0).toInt()
            val (x0, y0) = point(k * step)
            val (x1, y1) = point((k + 1) * step)
            c.drawPath(Path().apply { moveTo(x0, bottom); lineTo(x0, y0); lineTo(x1, y1); lineTo(x1, bottom); close() }, fill)
            if (k == first) outline.moveTo(x0, y0)
            outline.lineTo(x1, y1)
        }
        c.drawPath(outline, Paint(Paint.ANTI_ALIAS_FLAG).apply { color = WHITE; style = Paint.Style.STROKE; strokeWidth = 1.5f })

        // Parciales: línea vertical discontinua (blanca con borde negro, se ve sobre cualquier color).
        val dash = DashPathEffect(floatArrayOf(4f, 3f), 0f)
        val under = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = BLACK; style = Paint.Style.STROKE; strokeWidth = 3f; pathEffect = dash }
        val over = Paint(under).apply { color = WHITE; strokeWidth = 1.5f }
        for (sp in seg.splits) {
            if (sp.distM !in from..to) continue
            val (px, py) = point(sp.distM)
            c.drawLine(px, py - ball, px, bottom, under)
            c.drawLine(px, py - ball, px, bottom, over)
        }
    }

    /** Tu bolita y la del fantasma, apoyadas en el perfil ([groundY]). */
    fun you(c: Canvas, x: Float, groundY: Float, ball: Float, w: Int) = dot(c, x, groundY - ball, ball, w, WHITE, BLACK)
    fun ghost(c: Canvas, x: Float, groundY: Float, ball: Float, w: Int) = dot(c, x, groundY - ball, ball, w, GHOST, GHOST_EDGE)

    private fun dot(c: Canvas, rawX: Float, cy: Float, ball: Float, w: Int, fill: Int, stroke: Int) {
        val r = ball + 1.5f
        val cx = rawX.coerceIn(r, w - r) // al principio y al final del segmento no se corta
        val p = Paint(Paint.ANTI_ALIAS_FLAG)
        p.color = stroke; c.drawCircle(cx, cy, r, p)
        p.color = fill; c.drawCircle(cx, cy, ball, p)
    }

    /** Flecha azul en el borde: el fantasma va fuera del trozo que se ve, por delante o por detrás. */
    fun ghostArrow(c: Canvas, ahead: Boolean, groundY: Float, ball: Float, w: Int) {
        val dir = if (ahead) 1f else -1f
        val tip = if (ahead) w - 2f else 2f
        val cy = groundY - ball * 1.6f
        val path = Path().apply {
            moveTo(tip, cy); lineTo(tip - dir * ball * 1.8f, cy - ball * 1.2f); lineTo(tip - dir * ball * 1.8f, cy + ball * 1.2f); close()
        }
        c.drawPath(path, Paint(Paint.ANTI_ALIAS_FLAG).apply { color = GHOST_EDGE; style = Paint.Style.STROKE; strokeWidth = 4f; strokeJoin = Paint.Join.ROUND })
        c.drawPath(path, Paint(Paint.ANTI_ALIAS_FLAG).apply { color = GHOST })
    }
}
