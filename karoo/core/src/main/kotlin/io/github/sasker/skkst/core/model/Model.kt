package io.github.sasker.skkst.core.model

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json

/** Modelo del contrato de datos v1 (ver shared/format/README.md y los JSON Schema). */

@Serializable
data class Anchor(val lat: Double, val lon: Double, val bearing: Double)

@Serializable
data class Checkpoint(val lat: Double, val lon: Double, @SerialName("dist_m") val distM: Double)

@Serializable
data class ElevationProfile(@SerialName("step_m") val stepM: Double, val elev: List<Double>)

@Serializable
data class Segment(
    val id: String,
    val version: Int,
    val name: String,
    @SerialName("length_m") val lengthM: Double,
    @SerialName("elev_gain_m") val elevGainM: Double,
    val polyline: List<List<Double>>,
    val start: Anchor,
    val end: Anchor,
    val checkpoints: List<Checkpoint>,
    val profile: ElevationProfile,
    val bbox: List<Double>,
    val cell: String,
)

@Serializable
data class CellFile(val format: Int, val cell: String, val segments: List<Segment>)

@Serializable
data class CellMeta(val count: Int, val sha256: String)

@Serializable
data class PackageIndex(
    val format: Int,
    @SerialName("generated_at") val generatedAt: String,
    @SerialName("geohash_precision") val geohashPrecision: Int,
    @SerialName("segment_count") val segmentCount: Int,
    val cells: Map<String, CellMeta>,
)

@Serializable
data class TimeProfile(@SerialName("step_m") val stepM: Double, val t: List<Double>)

@Serializable
data class Record(
    @SerialName("segment_version") val segmentVersion: Int,
    @SerialName("time_s") val timeS: Double,
    @SerialName("achieved_at") val achievedAt: String,
    val source: String,
    @SerialName("time_profile") val timeProfile: TimeProfile,
)

@Serializable
data class RecordsFile(val format: Int, val records: Map<String, Record>)

@Serializable
enum class EffortStatus {
    @SerialName("completed") COMPLETED,
    @SerialName("aborted") ABORTED,
}

@Serializable
enum class AbortReason {
    @SerialName("missed_checkpoint") MISSED_CHECKPOINT,
    @SerialName("off_course") OFF_COURSE,
    @SerialName("ride_stopped") RIDE_STOPPED,
    @SerialName("timeout") TIMEOUT,
}

/** Intento sobre un segmento (ficheros efforts/&lt;id&gt;.json, Karoo → PC). */
@Serializable
data class Effort(
    val format: Int = 1,
    @SerialName("segment_id") val segmentId: String,
    @SerialName("segment_version") val segmentVersion: Int,
    @SerialName("started_at") val startedAt: String,
    val status: EffortStatus,
    @SerialName("elapsed_s") val elapsedS: Double,
    @SerialName("abort_reason") val abortReason: AbortReason? = null,
    @SerialName("time_profile") val timeProfile: TimeProfile? = null,
)

/** JSON tolerante: campos nuevos del PC no rompen versiones antiguas de la extensión. */
val SkKstJson = Json {
    ignoreUnknownKeys = true
    explicitNulls = false
    encodeDefaults = true
}
