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
import kotlinx.coroutines.flow.stateIn
import kotlin.math.roundToInt

/**
 * Datos de la salida (pulso, desnivel, velocidad…) leídos de los tipos nativos del Karoo.
 *
 * Ahorro de batería: cada dato solo se escucha mientras algún campo **visible** lo pide, y se
 * comparte entre todos los campos (una sola suscripción por dato).
 */
class RideSensors(
    private val karoo: KarooSystemService,
    scope: CoroutineScope,
    private val profile: StateFlow<RideProfile>,
) {
    private fun values(type: String): Flow<Map<String, Double>?> =
        karoo.streamDataFlow(type).map { (it as? StreamState.Streaming)?.dataPoint?.values }

    private fun value(type: String, field: String): Flow<Double?> = values(type).map { it?.get(field) }

    /** Al caducar se olvida el último valor: al volver a la página nunca se ve un dato viejo. */
    private fun sharing(keepMs: Long) = SharingStarted.WhileSubscribed(keepMs, replayExpirationMillis = 0)

    private val heartRate = value(DataType.Type.HEART_RATE, DataType.Field.HEART_RATE)
        .map { it?.roundToInt() }
        .stateIn(scope, sharing(KEEP_MS), null)

    /** Velocidad suavizada: media de 3 s del propio Karoo, como la opción «3s» de Barberfish. */
    private val speed = value(DataType.Type.SMOOTHED_3S_AVERAGE_SPEED, DataType.Field.SMOOTHED_3S_AVERAGE_SPEED)
        .stateIn(scope, sharing(KEEP_MS), null)

    private val ascent = value(DataType.Type.ELEVATION_GAIN, DataType.Field.ELEVATION_GAIN)
        .stateIn(scope, sharing(KEEP_MS), null)

    private val temperature = value(DataType.Type.TEMPERATURE, DataType.Field.TEMPERATURE)
        .stateIn(scope, sharing(KEEP_MS), null)

    /** El suavizado necesita 30 m para dar un valor: se conserva un minuto al cambiar de página. */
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
    }.stateIn(scope, sharing(GRADE_KEEP_MS), null)

    private val gear = values(DataType.Type.SHIFTING_GEARS).map { v ->
        v?.let {
            GearReading(
                front = it[DataType.Field.SHIFTING_FRONT_GEAR]?.toInt(),
                frontMax = it[DataType.Field.SHIFTING_FRONT_GEAR_MAX]?.toInt(),
                rear = it[DataType.Field.SHIFTING_REAR_GEAR]?.toInt(),
            )
        }
    }.stateIn(scope, sharing(KEEP_MS), null)

    private val battery = values(DataType.Type.SHIFTING_BATTERY)
        .distinctUntilChanged()
        .onEach { Log.i(TAG, "Batería del cambio: $it") } // para comprobar los valores reales de cada grupo
        .map { v ->
            ShiftBattery.worst(listOf(
                v?.get(DataType.Field.SHIFTING_BATTERY_STATUS),
                v?.get(DataType.Field.SHIFTING_BATTERY_STATUS_FRONT_DERAILLEUR),
                v?.get(DataType.Field.SHIFTING_BATTERY_STATUS_REAR_DERAILLEUR),
            ))
        }.stateIn(scope, sharing(KEEP_MS), ShiftBattery.UNKNOWN)

    private fun part(id: FieldId): Flow<(RideData) -> RideData>? = when (id) {
        FieldId.HEART_RATE -> heartRate.map { v -> { d -> d.copy(heartRate = v) } }
        FieldId.GRADE -> grade.map { v -> { d -> d.copy(grade = v) } }
        FieldId.SPEED -> speed.map { v -> { d -> d.copy(speedMs = v) } }
        FieldId.ASCENT -> ascent.map { v -> { d -> d.copy(ascentM = v) } }
        FieldId.TEMPERATURE -> temperature.map { v -> { d -> d.copy(temperatureC = v) } }
        FieldId.GEAR -> combine(gear, battery) { g, b -> { d -> d.copy(gear = g, battery = b) } }
        else -> null
    }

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
        const val GRADE_KEEP_MS = 60_000L
    }
}
