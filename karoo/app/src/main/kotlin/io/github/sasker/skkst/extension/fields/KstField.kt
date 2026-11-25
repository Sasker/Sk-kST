package io.github.sasker.skkst.extension.fields

import android.content.Context
import android.util.TypedValue
import android.view.View
import android.widget.RemoteViews
import io.github.sasker.skkst.R
import io.github.sasker.skkst.core.display.FieldId
import io.github.sasker.skkst.core.display.FieldView
import io.github.sasker.skkst.core.display.Fields
import io.github.sasker.skkst.core.display.Previews
import io.github.sasker.skkst.core.display.Tone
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
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.conflate
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.filterNotNull
import kotlinx.coroutines.flow.onStart
import kotlinx.coroutines.launch

/**
 * Uno de los 8 campos de texto de Sk-kST (el perfil va aparte). Todos comparten el mismo estado
 * ([SegmentRuntime.display]); cada uno lo formatea con [Fields.render].
 *
 * Ahorro: solo redibuja si el texto o el color cambian, si el campo está en la página visible y
 * como mucho al ritmo del ajuste de refresco (nunca a menos de 950 ms).
 */
class KstField(
    private val runtime: SegmentRuntime,
    private val karoo: KarooSystemService,
    extension: String,
    private val id: FieldId,
) : DataTypeImpl(extension, id.typeId) {

    override fun startView(context: Context, config: ViewConfig, emitter: ViewEmitter) {
        emitter.safeNext(UpdateGraphicConfig(showHeader = false))
        val scope = CoroutineScope(Dispatchers.Default + SupervisorJob())
        emitter.setCancellable { scope.cancel() }

        if (config.preview) {
            // Editor de páginas: rota ejemplos para ver todos los estados y colores.
            val samples = if (id == FieldId.SEGMENT) Previews.SEGMENT_SEQUENCE else Previews.SEQUENCE
            scope.launch {
                var i = 0
                while (true) {
                    val v = Fields.render(id, samples[i++ % samples.size], runtime.settings.value.display(runtime.metric.value))
                    emitter.safeUpdate(FieldRenderer.render(context, id, v, config))
                    delay(Previews.STEP_MS)
                }
            }
            return
        }

        val pacer = ViewPacer()
        scope.launch {
            combine(
                runtime.display, runtime.settings, runtime.metric,
                karoo.isVisibleFlow(dataTypeId).onStart { emit(true) },
            ) { d, s, metric, visible -> if (visible) Pair(Fields.render(id, d, s.display(metric)), s) else null }
                .filterNotNull()
                .distinctUntilChanged { a, b -> a.first == b.first }
                .conflate()
                .collect { (view, s: Settings) ->
                    pacer.awaitTurn(s.refreshS * 1000L)
                    emitter.safeUpdate(FieldRenderer.render(context, id, view, config))
                }
        }
    }
}

/** RemoteViews de un campo de texto con el aspecto de los campos nativos del Karoo. */
object FieldRenderer {
    fun icon(id: FieldId) = when (id) {
        FieldId.SEGMENT -> R.drawable.ic_kst_segment
        FieldId.TIME -> R.drawable.ic_kst_time
        FieldId.PR -> R.drawable.ic_kst_pr
        FieldId.DELTA_PR, FieldId.DELTA_AVERAGE -> R.drawable.ic_kst_delta
        FieldId.PROJECTION -> R.drawable.ic_kst_projection
        FieldId.REMAINING -> R.drawable.ic_kst_remaining
        FieldId.AVERAGE -> R.drawable.ic_kst_average
    }

    fun render(context: Context, id: FieldId, v: FieldView, config: ViewConfig): RemoteViews {
        val rv = RemoteViews(context.packageName, R.layout.field_kst)
        rv.setImageViewResource(R.id.field_icon, icon(id))
        rv.setTextViewText(R.id.field_label, v.label)
        rv.setTextViewText(R.id.field_value, v.value)
        // Mismo tamaño que el número de un campo nativo de este tamaño; el nombre, más pequeño.
        val base = config.textSize.toFloat().coerceAtLeast(18f)
        val size = if (id == FieldId.SEGMENT) (base * 0.5f).coerceIn(16f, 30f) else base
        rv.setTextViewTextSize(R.id.field_value, TypedValue.COMPLEX_UNIT_SP, size)
        if (v.sub != null) {
            rv.setViewVisibility(R.id.field_sub, View.VISIBLE)
            rv.setTextViewText(R.id.field_sub, v.sub)
        }
        val bg = when (v.tone) {
            Tone.NONE -> null
            Tone.BETTER -> R.color.kst_better
            Tone.NEUTRAL -> R.color.kst_neutral
            Tone.WORSE -> R.color.kst_worse
            Tone.HIGHLIGHT -> R.color.kst_highlight
        }
        if (bg != null) {
            rv.setInt(R.id.field_root, "setBackgroundColor", context.getColor(bg))
            val text = context.getColor(R.color.kst_text_on_color)
            val label = context.getColor(R.color.kst_label_on_color)
            rv.setTextColor(R.id.field_value, text)
            rv.setTextColor(R.id.field_label, label)
            rv.setTextColor(R.id.field_sub, label)
        }
        return rv
    }
}
