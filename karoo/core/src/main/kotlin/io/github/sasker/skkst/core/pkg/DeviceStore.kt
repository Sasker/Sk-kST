package io.github.sasker.skkst.core.pkg

import io.github.sasker.skkst.core.model.AbortReason
import io.github.sasker.skkst.core.model.Effort
import io.github.sasker.skkst.core.model.EffortStatus
import io.github.sasker.skkst.core.model.Record
import io.github.sasker.skkst.core.model.RecordsFile
import io.github.sasker.skkst.core.model.SkKstJson
import io.github.sasker.skkst.core.model.TimeProfile
import io.github.sasker.skkst.core.tracker.EffortResult
import io.github.sasker.skkst.core.tracker.RecordStore
import java.io.File

/**
 * Fusión de récords (PR + últimas pasadas). La usan el Karoo al recibir un paquete nuevo del PC y,
 * con las mismas reglas, la herramienta Python al recoger las pasadas del Karoo.
 *  - Versión distinta: gana la más alta (la geometría actual del segmento).
 *  - Misma versión: PR = el mejor; recent = las RECENT_MAX pasadas más recientes de ambos, sin duplicar.
 */
object RecordsMerge {
    fun merge(a: Record?, b: Record?): Record? {
        if (a == null) return b
        if (b == null) return a
        if (a.segmentVersion != b.segmentVersion) return if (a.segmentVersion > b.segmentVersion) a else b
        return b.passes().fold(a) { acc, p -> acc.withPass(p) }.let { merged ->
            if (b.timeS < merged.timeS) merged.copy(
                timeS = b.timeS, achievedAt = b.achievedAt, source = b.source, timeProfile = b.timeProfile,
            ) else merged
        }
    }

    fun merge(a: Map<String, Record>, b: Map<String, Record>): Map<String, Record> =
        (a.keys + b.keys).associateWith { merge(a[it], b[it])!! }
}

/**
 * Récords del dispositivo en un fichero JSON (formato records.json). Solo se escribe al completar
 * una pasada; la escritura es atómica (fichero temporal + renombrado) para no corromperlo si se
 * apaga el Karoo a mitad.
 */
class FileRecordStore(private val file: File) : RecordStore {
    private val map: MutableMap<String, Record> = load()

    val all: Map<String, Record> get() = map

    override fun get(segmentId: String) = map[segmentId]

    override fun put(segmentId: String, record: Record) {
        map[segmentId] = record
        save()
    }

    /** Paquete forzado del PC: sus récords sustituyen a todos los del Karoo. Devuelve cuántos cambiaron. */
    fun replaceAll(incoming: Map<String, Record>): Int {
        val changed = (map.keys + incoming.keys).count { map[it] != incoming[it] }
        if (changed > 0) {
            map.clear()
            map.putAll(incoming)
            save()
        }
        return changed
    }

    /** Incorpora los récords que trae un paquete nuevo del PC. Devuelve cuántas entradas cambiaron. */
    fun mergeFrom(incoming: Map<String, Record>): Int {
        var changed = 0
        for ((id, rec) in incoming) {
            val merged = RecordsMerge.merge(map[id], rec)!!
            if (merged != map[id]) { map[id] = merged; changed++ }
        }
        if (changed > 0) save()
        return changed
    }

    private fun load(): MutableMap<String, Record> = try {
        if (file.isFile) SkKstJson.decodeFromString<RecordsFile>(file.readText()).records.toMutableMap() else HashMap()
    } catch (e: Exception) {
        // Fichero dañado: se aparta y se empieza de cero (el PC conserva el historial completo).
        file.renameTo(File(file.parentFile, file.name + ".corrupt"))
        HashMap()
    }

    private fun save() {
        file.parentFile?.mkdirs()
        val tmp = File(file.parentFile, file.name + ".tmp")
        tmp.writeText(SkKstJson.encodeToString(RecordsFile.serializer(), RecordsFile(1, map.toSortedMap())))
        if (!tmp.renameTo(file)) {
            file.delete()
            tmp.renameTo(file)
        }
    }
}

/** Pasadas del Karoo para el PC: un fichero por intento en efforts/ (formato effort.schema.json). */
class EffortLog(private val dir: File, private val isoTime: (Double) -> String) {
    fun write(e: EffortResult): File {
        dir.mkdirs()
        val effort = Effort(
            segmentId = e.segmentId,
            segmentVersion = e.segmentVersion,
            startedAt = isoTime(e.startS),
            status = if (e.completed) EffortStatus.COMPLETED else EffortStatus.ABORTED,
            elapsedS = e.elapsedS,
            abortReason = if (e.completed) null else e.abortReason ?: AbortReason.RIDE_STOPPED,
            timeProfile = e.timeProfile?.let { TimeProfile(e.profileStepM, it) },
        )
        val name = "${e.segmentId}_${effort.startedAt.filter { it.isDigit() }}.json"
        val f = File(dir, name)
        f.writeText(SkKstJson.encodeToString(Effort.serializer(), effort))
        return f
    }

    fun pending(): List<File> = dir.listFiles { f -> f.extension == "json" }?.toList().orEmpty()
}
