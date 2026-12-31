package io.github.sasker.skkst.runtime

import android.util.Log
import io.github.sasker.skkst.core.display.FieldId
import io.github.sasker.skkst.core.display.GearReading
import io.github.sasker.skkst.core.display.GradeReading
import io.github.sasker.skkst.core.display.GradeTracker
import io.github.sasker.skkst.core.display.RideData
import io.github.sasker.skkst.core.display.RideProfile
import io.github.sasker.skkst.core.display.ShiftBattery
import io.github.sasker.skkst.extension.TAG
import io.github.sasker.skkst.extension.streamDataFlow
import io.hammerhead.karooext.KarooSystemService
import io.hammerhead.karooext.models.DataType
import io.hammerhead.karooext.models.StreamState
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.flow
import kotlinx.coroutines.flow.flowOf
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.onEach
import kotlinx.coroutines.flow.shareIn
import kotlinx.coroutines.flow.stateIn
import kotlin.math.roundToInt

/**
 * Datos de la salida (pulso, desnivel, velocidad…) leídos de los tipos nativos del Karoo.
 *
 * Ahorro de batería: cada dato solo se escucha mientras algún campo **visible** lo pide, y se
 * comparte entre todos los campos (una sola suscripción por dato). La excepción es el desnivel, que
 * necesita 30 m para dar un valor: una vez pedido, se sigue calculando (sin dibujar) toda la salida.
 */
class RideSensors(
    private val karoo: KarooSystemService,
    private val scope: CoroutineScope,
    private val profile: StateFlow<RideProfile>,
    private val phase: StateFlow<RidePhase>,
) {
    private fun values(type: String): Flow<Map<String, Double>?> = flow {
        var before: String? = null
        karoo.streamDataFlow(type).collect { state ->
            // Solo al cambiar (datos ↔ buscando, parado…): sirve para ver qué corta el Karoo en pausa.
            val now = state::class.java.simpleName
            if (now != before) Log.i(TAG, "Sensor $type: ${if (state is StreamState.Streaming) "con datos" else "$state"} (${phase.value.stage})")
            before = now
            emit((state as? StreamState.Streaming)?.dataPoint?.values)
        }
    }

    private fun value(type: String, field: String): Flow<Double?> = values(type).map { it?.get(field) }

    /** Compartido y con memoria del último valor. Lo recordado lo guarda [HoldLast], no la repetición del flujo. */
    private fun <T : Any> Flow<T?>.held(): Flow<Reading<T>?> =
        HoldLast<T>().apply(this, phase)
            .shareIn(scope, SharingStarted.WhileSubscribed(KEEP_MS, replayExpirationMillis = 0), replay = 1)

    private val heartRate = value(DataType.Type.HEART_RATE, DataType.Field.HEART_RATE).map { it?.roundToInt() }.held()

    /** Velocidad suavizada: media de 3 s del propio Karoo, como la opción «3s» de Barberfish. */
    private val speed = value(DataType.Type.SMOOTHED_3S_AVERAGE_SPEED, DataType.Field.SMOOTHED_3S_AVERAGE_SPEED).held()

    private val ascent = value(DataType.Type.ELEVATION_GAIN, DataType.Field.ELEVATION_GAIN).held()

    private val temperature = value(DataType.Type.TEMPERATURE, DataType.Field.TEMPERATURE).held()

    /** Guarda su propio último valor ([GradeTracker]): en gris si estás parado o sin datos. */
    private val grade = flow {
        val tracker = GradeTracker()
        combine(
            value(DataType.Type.PRESSURE_ELEVATION_CORRECTION, DataType.Field.PRESSURE_ELEVATION),
            value(DataType.Type.DISTANCE, DataType.Field.DISTANCE),
            value(DataType.Type.SPEED, DataType.Field.SPEED),
        ) { elev, dist, speed -> tracker.update(elev, dist, speed) }
            // El campo enseña un decimal: los cambios más pequeños no merecen redibujar.
            .map { r -> r?.let { GradeReading((it.percent * 10).roundToInt() / 10.0, it.stale) } }
            .collect { emit(it) }
    }.stateIn(scope, UntilRideEnds(phase, KEEP_MS), null)

    private val gear = values(DataType.Type.SHIFTING_GEARS).map { v ->
        v?.let {
            GearReading(
                front = it[DataType.Field.SHIFTING_FRONT_GEAR]?.toInt(),
                frontMax = it[DataType.Field.SHIFTING_FRONT_GEAR_MAX]?.toInt(),
                rear = it[DataType.Field.SHIFTING_REAR_GEAR]?.toInt(),
            )
        }
    }.held()

    private val battery = values(DataType.Type.SHIFTING_BATTERY)
        .distinctUntilChanged()
        .onEach { Log.i(TAG, "Batería del cambio: $it") } // para comprobar los valores reales de cada grupo
        .map { v ->
            v?.let {
                ShiftBattery.worst(listOf(
                    it[DataType.Field.SHIFTING_BATTERY_STATUS],
                    it[DataType.Field.SHIFTING_BATTERY_STATUS_FRONT_DERAILLEUR],
                    it[DataType.Field.SHIFTING_BATTERY_STATUS_REAR_DERAILLEUR],
                ))
            }
        }.held()

    private fun part(id: FieldId): Flow<(RideData) -> RideData>? = when (id) {
        FieldId.HEART_RATE -> heartRate.part(id) { copy(heartRate = it) }
        FieldId.GRADE -> grade.map { v -> { d -> d.copy(grade = v) } }
        FieldId.SPEED -> speed.part(id) { copy(speedMs = it) }
        FieldId.ASCENT -> ascent.part(id) { copy(ascentM = it) }
        FieldId.TEMPERATURE -> temperature.part(id) { copy(temperatureC = it) }
        FieldId.GEAR -> combine(gear.part(id) { copy(gear = it) }, battery) { g, b ->
            { d -> g(d).copy(battery = b?.value ?: ShiftBattery.UNKNOWN) }
        }
        else -> null
    }

    private fun <T : Any> Flow<Reading<T>?>.part(id: FieldId, set: RideData.(T?) -> RideData): Flow<(RideData) -> RideData> =
        map { r -> { d -> d.set(r?.value).let { if (r?.stale == true) it.copy(stale = it.stale + id) else it } } }

    /** Solo los datos de [ids]; los demás quedan vacíos. Sin datos de la salida, no escucha nada. */
    fun flow(ids: Set<FieldId>): Flow<RideData> {
        val parts = ids.mapNotNull(::part)
        if (parts.isEmpty()) return flowOf(RideData())
        return combine(profile, combine(parts) { it.toList() }) { p, changes ->
            changes.fold(RideData(profile = p)) { d, change -> change(d) }
        }
    }

    private companion object {
        const val KEEP_MS = 5_000L
    }
}
