package io.github.sasker.skkst.extension.fields

import android.content.Context
import android.widget.RemoteViews
import io.github.sasker.skkst.R
import io.github.sasker.skkst.core.TimeFormat
import io.github.sasker.skkst.extension.ViewPacer
import io.github.sasker.skkst.extension.isVisibleFlow
import io.github.sasker.skkst.extension.rideStateFlow
import io.github.sasker.skkst.extension.safeNext
import io.github.sasker.skkst.extension.safeUpdate
import io.hammerhead.karooext.KarooSystemService
import io.hammerhead.karooext.extension.DataTypeImpl
import io.hammerhead.karooext.internal.ViewEmitter
import io.hammerhead.karooext.models.RideState
import io.hammerhead.karooext.models.UpdateGraphicConfig
import io.hammerhead.karooext.models.ViewConfig
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.launch
import kotlin.math.abs
import kotlin.math.sin

/**
 * Campo de prueba GRÁFICO (graphical=true): RemoteViews propios con fondo de color, como serán
 * delta y proyección. Simula un delta que oscila ±8 s para ver los tres colores.
 * Solo trabaja grabando y con el campo visible; en el editor de páginas muestra un valor fijo.
 */
class TestDeltaField(
    private val karooSystem: KarooSystemService,
    extension: String,
) : DataTypeImpl(extension, "test-delta") {

    override fun startView(context: Context, config: ViewConfig, emitter: ViewEmitter) {
        emitter.safeNext(UpdateGraphicConfig(showHeader = false))

        val scope = CoroutineScope(Dispatchers.Default + SupervisorJob())
        emitter.setCancellable { scope.cancel() }

        if (config.preview) {
            // Editor de páginas: rota ejemplos para ver los tres colores (mejor, neutro, peor).
            scope.launch {
                var i = 0
                while (true) {
                    emitter.safeUpdate(render(context, PREVIEW_DELTAS[i++ % PREVIEW_DELTAS.size]))
                    delay(PREVIEW_STEP_MS)
                }
            }
            return
        }

        val pacer = ViewPacer(intervalMs = 1000)
        scope.launch {
            emitter.safeUpdate(render(context, null))
            combine(karooSystem.rideStateFlow(), karooSystem.isVisibleFlow(dataTypeId)) { ride, visible ->
                ride is RideState.Recording && visible
            }.collectLatest { active ->
                if (!active) return@collectLatest // sin trabajo periódico fuera de pantalla o sin grabar
                val t0 = System.currentTimeMillis()
                while (true) {
                    pacer.awaitTurn()
                    val t = (System.currentTimeMillis() - t0) / 1000.0
                    emitter.safeUpdate(render(context, 8.0 * sin(t / 6.0)))
                }
            }
        }
    }

    private fun render(context: Context, delta: Double?): RemoteViews {
        val color = when {
            delta == null || abs(delta) <= THRESHOLD_S -> R.color.kst_neutral
            delta < 0 -> R.color.kst_better
            else -> R.color.kst_worse
        }
        return RemoteViews(context.packageName, R.layout.field_colored).apply {
            setTextViewText(R.id.field_label, "kST Δ prueba")
            setTextViewText(R.id.field_value, delta?.let(TimeFormat::delta) ?: "--")
            setInt(R.id.field_root, "setBackgroundColor", context.getColor(color))
        }
    }

    private companion object {
        const val THRESHOLD_S = 5.0
        const val PREVIEW_STEP_MS = 2000L
        val PREVIEW_DELTAS = listOf(-12.0, -3.0, 2.0, 9.0)
    }
}
