package io.github.sasker.skkst.core.pkg

import io.github.sasker.skkst.core.model.CellFile
import io.github.sasker.skkst.core.model.PackageIndex
import io.github.sasker.skkst.core.model.Record
import io.github.sasker.skkst.core.model.RecordsFile
import io.github.sasker.skkst.core.model.Segment
import io.github.sasker.skkst.core.model.SkKstJson
import io.github.sasker.skkst.core.tracker.CellSource
import io.github.sasker.skkst.core.tracker.RecordStore
import java.io.File
import java.util.zip.GZIPInputStream

/**
 * Paquete de segmentos en disco (formato v1: index.json + cells/<geohash>.json.gz + records.json).
 * Lo usan el Karoo y el simulador del PC.
 *
 * Solo lee una celda cuando el motor la pide (al cambiar de celda) y guarda en memoria las últimas
 * [cacheCells] para no releer al ir y volver por una frontera.
 */
class PackageDir(val dir: File, private val cacheCells: Int = 18) : CellSource {

    val index: PackageIndex? = File(dir, "index.json").takeIf { it.isFile }
        ?.let { SkKstJson.decodeFromString<PackageIndex>(it.readText()) }

    private val cache = object : LinkedHashMap<String, List<Segment>>(cacheCells, 0.75f, true) {
        override fun removeEldestEntry(eldest: MutableMap.MutableEntry<String, List<Segment>>) = size > cacheCells
    }

    /** Lecturas reales de disco (para medir el coste en el dispositivo). */
    var diskReads = 0
        private set

    override fun load(cell: String): List<Segment> {
        if (index?.cells?.containsKey(cell) != true) return emptyList() // celda sin segmentos: ni se toca el disco
        return cache.getOrPut(cell) {
            diskReads++
            val f = File(dir, "cells/$cell.json.gz")
            if (!f.isFile) return@getOrPut emptyList()
            val text = GZIPInputStream(f.inputStream()).bufferedReader(Charsets.UTF_8).use { it.readText() }
            SkKstJson.decodeFromString<CellFile>(text).segments
        }
    }

    /** Récords del paquete; los nuevos PR quedan en memoria (el Karoo los persistirá aparte). */
    fun records(): MemoryRecordStore {
        val f = File(dir, "records.json")
        val initial = if (f.isFile) SkKstJson.decodeFromString<RecordsFile>(f.readText()).records else emptyMap()
        return MemoryRecordStore(initial)
    }
}

class MemoryRecordStore(initial: Map<String, Record> = emptyMap()) : RecordStore {
    private val map = HashMap(initial)
    val all: Map<String, Record> get() = map
    override fun get(segmentId: String) = map[segmentId]
    override fun put(segmentId: String, record: Record) { map[segmentId] = record }
}
