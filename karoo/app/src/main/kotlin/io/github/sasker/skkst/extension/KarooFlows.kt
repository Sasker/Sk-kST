package io.github.sasker.skkst.extension

import android.os.RemoteException
import android.util.Log
import android.widget.RemoteViews
import io.hammerhead.karooext.KarooSystemService
import io.hammerhead.karooext.internal.Emitter
import io.hammerhead.karooext.internal.ViewEmitter
import io.hammerhead.karooext.models.ActiveRidePage
import io.hammerhead.karooext.models.KarooEvent
import io.hammerhead.karooext.models.OnStreamState
import io.hammerhead.karooext.models.RideState
import io.hammerhead.karooext.models.StreamState
import kotlinx.coroutines.channels.awaitClose
import kotlinx.coroutines.channels.trySendBlocking
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.callbackFlow
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.map

internal const val TAG = "SkKst"

/** Mínimo entre `updateView`: el SDK descarta en silencio lo que llegue antes de 900 ms. */
internal const val MIN_VIEW_INTERVAL_MS = 950L

/** Eventos del sistema como Flow. El consumidor se elimina siempre al cancelar (awaitClose). */
inline fun <reified T : KarooEvent> KarooSystemService.consumerFlow(): Flow<T> = callbackFlow {
    val id = addConsumer<T> { trySend(it) }
    awaitClose { removeConsumer(id) }
}

fun KarooSystemService.streamDataFlow(dataTypeId: String): Flow<StreamState> = callbackFlow {
    val id = addConsumer(OnStreamState.StartStreaming(dataTypeId)) { e: OnStreamState ->
        trySendBlocking(e.state)
    }
    awaitClose { removeConsumer(id) }
}

fun KarooSystemService.rideStateFlow(): Flow<RideState> = consumerFlow<RideState>().distinctUntilChanged()

/** true si el campo está en la página que se ve ahora (patrón de Headwind): fuera de pantalla no se dibuja. */
fun KarooSystemService.isVisibleFlow(dataTypeId: String): Flow<Boolean> =
    consumerFlow<ActiveRidePage>()
        .map { page -> page.page.elements.any { it.dataTypeId == dataTypeId } }
        .distinctUntilChanged()

/**
 * Envío protegido al Karoo. Si el sistema ha cerrado la conexión, `onNext`/`updateView` lanzan
 * DeadObjectException (una RemoteException): se registra y se ignora para no tumbar el proceso.
 */
fun <T> Emitter<T>.safeNext(value: T): Boolean = try {
    onNext(value); true
} catch (e: RemoteException) {
    Log.w(TAG, "onNext descartado: conexión cerrada", e); false
} catch (e: RuntimeException) {
    Log.w(TAG, "onNext descartado", e); false
}

/** Ritmo de refresco de una vista: respeta el mínimo del SDK y el intervalo configurado. */
class ViewPacer(private val defaultIntervalMs: Long = 1000L) {
    private var last = 0L

    suspend fun awaitTurn(intervalMs: Long = defaultIntervalMs) {
        val wait = last + intervalMs.coerceAtLeast(MIN_VIEW_INTERVAL_MS) - System.currentTimeMillis()
        if (wait > 0) delay(wait)
        last = System.currentTimeMillis()
    }
}

fun ViewEmitter.safeUpdate(views: RemoteViews): Boolean = try {
    updateView(views); true
} catch (e: RemoteException) {
    Log.w(TAG, "updateView descartado: conexión cerrada", e); false
} catch (e: RuntimeException) {
    Log.w(TAG, "updateView descartado", e); false
}
