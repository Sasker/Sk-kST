package io.github.sasker.skkst.extension.fields

import io.github.sasker.skkst.extension.rideStateFlow
import io.github.sasker.skkst.extension.safeNext
import io.hammerhead.karooext.KarooSystemService
import io.hammerhead.karooext.extension.DataTypeImpl
import io.hammerhead.karooext.internal.Emitter
import io.hammerhead.karooext.models.DataPoint
import io.hammerhead.karooext.models.DataType
import io.hammerhead.karooext.models.RideState
import io.hammerhead.karooext.models.StreamState
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.launch

/**
 * Campo de prueba NUMÉRICO (graphical=false): el Karoo lo dibuja de forma nativa.
 * Cuenta segundos solo mientras se graba; en pausa o parado no hace trabajo periódico.
 */
class TestElapsedField(
    private val karooSystem: KarooSystemService,
    extension: String,
) : DataTypeImpl(extension, "test-elapsed") {

    override fun startStream(emitter: Emitter<StreamState>) {
        val scope = CoroutineScope(Dispatchers.Default + SupervisorJob())
        var seconds = 0.0
        fun emit() = emitter.safeNext(
            StreamState.Streaming(DataPoint(dataTypeId, mapOf(DataType.Field.SINGLE to seconds)))
        )
        scope.launch {
            emit()
            karooSystem.rideStateFlow().collectLatest { state ->
                if (state is RideState.Recording) {
                    while (true) { // collectLatest cancela este bucle al pausar o parar
                        delay(1000)
                        seconds += 1
                        emit()
                    }
                } else {
                    if (state is RideState.Idle) seconds = 0.0
                    emit()
                }
            }
        }
        emitter.setCancellable { scope.cancel() }
    }
}
