package io.github.sasker.skkst.runtime

import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.SharingCommand
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.dropWhile
import kotlinx.coroutines.flow.onStart
import kotlinx.coroutines.flow.transformLatest

enum class RideStage { IDLE, RECORDING, PAUSED }

/** Momento de la actividad; [ride] cambia en cada una, para no arrastrar valores de la anterior. */
data class RidePhase(val stage: RideStage = RideStage.IDLE, val ride: Int = 0)

/** Valor de un sensor; [stale] = es el último que hubo, no uno actual (se pinta en gris). */
data class Reading<T>(val value: T, val stale: Boolean)

/**
 * Conserva el último valor de un sensor durante la actividad, aunque se deje de escuchar al cambiar
 * de página: al volver se enseña en gris hasta que llega el nuevo, en vez de "--".
 *
 * - En pausa el gris se queda.
 * - En marcha, si en [lostMs] no llega nada, el sensor se ha perdido y ya no hay valor.
 * - Los huecos de menos de [waitMs] no se enseñan: casi siempre el dato nuevo llega antes.
 */
class HoldLast<T : Any>(private val waitMs: Long = 300, private val lostMs: Long = 10_000) {
    private class Last<T>(val value: T, val ride: Int)

    @Volatile private var last: Last<T>? = null

    @OptIn(ExperimentalCoroutinesApi::class)
    fun apply(source: Flow<T?>, phase: Flow<RidePhase>): Flow<Reading<T>?> =
        combine(source.onStart { emit(null) }, phase) { v, p -> v to p }
            .distinctUntilChanged()
            .transformLatest { (v, p) ->
                if (v != null) {
                    last = Last(v, p.ride)
                    emit(Reading(v, stale = false))
                    return@transformLatest
                }
                delay(waitMs)
                val held = last?.takeIf { p.stage != RideStage.IDLE && it.ride == p.ride }
                emit(held?.let { Reading(it.value, stale = true) })
                if (held != null && p.stage == RideStage.RECORDING) {
                    delay(lostMs)
                    last = null
                    emit(null)
                }
            }
            .distinctUntilChanged()
}

/**
 * Desde que alguien lo pide, no para hasta que acaba la actividad (aunque no quede nadie mirando).
 * Fuera de una actividad, para [keepMs] después de que se vaya el último.
 */
class UntilRideEnds(private val phase: Flow<RidePhase>, private val keepMs: Long) : SharingStarted {
    @OptIn(ExperimentalCoroutinesApi::class)
    override fun command(subscriptionCount: kotlinx.coroutines.flow.StateFlow<Int>): Flow<SharingCommand> {
        var on = false
        return combine(subscriptionCount, phase) { n, p ->
            on = n > 0 || (on && p.stage != RideStage.IDLE)
            on
        }
            .distinctUntilChanged()
            .transformLatest { run ->
                if (run) emit(SharingCommand.START) else {
                    delay(keepMs)
                    emit(SharingCommand.STOP_AND_RESET_REPLAY_CACHE)
                }
            }
            .dropWhile { it != SharingCommand.START }
            .distinctUntilChanged()
    }
}
