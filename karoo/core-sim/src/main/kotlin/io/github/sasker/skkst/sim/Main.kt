package io.github.sasker.skkst.sim

import io.github.sasker.skkst.core.model.SkKstJson
import io.github.sasker.skkst.core.pkg.PackageDir
import io.github.sasker.skkst.core.tracker.EngineEvent
import io.github.sasker.skkst.core.tracker.EngineOptions
import io.github.sasker.skkst.core.tracker.Fix
import io.github.sasker.skkst.core.tracker.Reference
import io.github.sasker.skkst.core.tracker.SegmentEngine
import io.github.sasker.skkst.core.tracker.isoFromEpochSeconds
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.double
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.put
import java.io.File
import kotlin.system.exitProcess

/**
 * Simulador del motor del Karoo.
 *
 *   core-sim --package <dir> --fixes <fixes.json> [--every <s>] [--t0 <epoch s>] [--reference pr|average]
 *
 * fixes.json: [[t_segundos, lat, lon], ...]. Escribe una línea JSON por evento en stdout:
 * started / completed / aborted / live (cada --every s con segmento activo) / idle / stats.
 */
fun main(args: Array<String>) {
    if (args.firstOrNull() == "serve") { // servidor WiFi del Karoo sobre carpetas del PC (ver Serve.kt)
        serve(args.drop(1).chunked(2).associate { (k, v) -> k.removePrefix("--") to v })
        return
    }
    val opts = args.toList().chunked(2).associate { (k, v) -> k.removePrefix("--") to v }
    val pkgDir = File(opts["package"] ?: usage())
    val fixesFile = File(opts["fixes"] ?: usage())
    val every = opts["every"]?.toDouble() ?: 10.0
    // Instante real del primer fix (epoch s): las pasadas simuladas se ordenan bien frente a las existentes.
    val t0 = opts["t0"]?.toDouble() ?: 0.0
    val reference = if (opts["reference"] == "average") Reference.AVERAGE else Reference.PR

    val pkg = PackageDir(pkgDir)
    val records = pkg.records()
    val engine = SegmentEngine(pkg, records, EngineOptions(reference = reference)) { s -> isoFromEpochSeconds(t0 + s) }
    val fixes = SkKstJson.parseToJsonElement(fixesFile.readText()).jsonArray.map { p ->
        val a = p.jsonArray
        Fix(a[0].jsonPrimitive.double, a[1].jsonPrimitive.double, a[2].jsonPrimitive.double)
    }

    val out = System.out.bufferedWriter()
    fun emit(o: JsonObject) { out.write(o.toString()); out.newLine() }

    var nextSnapshot = Double.NEGATIVE_INFINITY
    for (fix in fixes) {
        for (e in engine.onFix(fix)) emit(event(fix.timeS, e))
        if (fix.timeS >= nextSnapshot) {
            nextSnapshot = fix.timeS + every
            val live = engine.live()
            if (live != null) {
                emit(buildJsonObject {
                    put("type", "live"); put("t", fix.timeS)
                    put("segment", live.segment.name)
                    put("elapsed", live.elapsedS); put("progress", live.progressM)
                    put("remaining", live.remainingM); put("length", live.segment.lengthM)
                    live.prS?.let { put("pr", it) }
                    live.deltaS?.let { put("delta", it) }
                    live.averageS?.let { put("average", it); put("average_count", live.averageCount) }
                    live.deltaAverageS?.let { put("delta_average", it) }
                    live.projectedS?.let { put("projected", it) }
                    live.ghostProgressM?.let { put("ghost", it) }
                    put("off_course", live.offCourse)
                })
            } else {
                emit(buildJsonObject {
                    put("type", "idle"); put("t", fix.timeS)
                    engine.next?.let { put("next", it.segment.name); put("next_dist", it.distanceM) }
                })
            }
        }
    }
    val lastT = fixes.lastOrNull()?.timeS ?: 0.0
    for (e in engine.onRideStopped()) emit(event(lastT, e))
    val s = engine.stats
    emit(buildJsonObject {
        put("type", "stats"); put("fixes", s.fixes); put("cell_changes", s.cellChanges)
        put("cell_loads", s.cellLoads); put("disk_reads", pkg.diskReads)
        put("proximity_checks", s.proximityChecks); put("tracker_steps", s.trackerSteps)
        put("segments_in_package", pkg.index?.segmentCount ?: 0)
    })
    out.flush()
}

private fun event(t: Double, e: EngineEvent): JsonObject = when (e) {
    is EngineEvent.Started -> buildJsonObject {
        put("type", "started"); put("t", t); put("segment", e.segment.name); put("id", e.segment.id)
        put("start", e.startS)
    }
    is EngineEvent.Completed -> buildJsonObject {
        put("type", "completed"); put("t", t); put("segment", e.segment.name); put("id", e.segment.id)
        put("elapsed", e.effort.elapsedS); put("start", e.effort.startS); put("new_pr", e.isNewRecord)
        e.previousRecord?.let { put("previous_pr", it.timeS) }
        e.previousAverageS?.let { put("previous_average", it) }
        val passes = e.record.passes()
        put("average", passes.sumOf { it.timeS } / passes.size)
        put("average_count", passes.size)
    }
    is EngineEvent.Aborted -> buildJsonObject {
        put("type", "aborted"); put("t", t); put("segment", e.segment.name); put("id", e.segment.id)
        put("elapsed", e.effort.elapsedS); put("reason", e.effort.abortReason?.name?.lowercase() ?: "")
    }
    is EngineEvent.Split -> buildJsonObject {
        put("type", "split"); put("t", t); put("segment", e.segment.name); put("id", e.segment.id)
        put("index", e.index); put("elapsed", e.elapsedS); put("sector", e.sectorS)
        e.segment.splits.getOrNull(e.index)?.name?.let { put("name", it) }
        e.deltaPrS?.let { put("delta", it) }
        e.deltaAverageS?.let { put("delta_average", it) }
    }
}

private fun usage(): Nothing {
    System.err.println("uso: core-sim --package <dir> --fixes <fixes.json> [--every <s>]")
    exitProcess(2)
}
