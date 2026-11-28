package io.github.sasker.skkst.core

import io.github.sasker.skkst.core.model.Effort
import io.github.sasker.skkst.core.model.EffortStatus
import io.github.sasker.skkst.core.model.Pass
import io.github.sasker.skkst.core.model.Record
import io.github.sasker.skkst.core.model.SkKstJson
import io.github.sasker.skkst.core.model.TimeProfile
import io.github.sasker.skkst.core.pkg.EffortLog
import io.github.sasker.skkst.core.pkg.FileRecordStore
import io.github.sasker.skkst.core.pkg.RecordsMerge
import io.github.sasker.skkst.core.tracker.EffortResult
import io.github.sasker.skkst.core.tracker.isoFromEpochSeconds
import java.io.File
import java.nio.file.Files
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertTrue

/** Lado del dispositivo: récords persistentes, fusión con el paquete del PC y pasadas para el PC. */
class DeviceStoreTest {
    private fun pass(day: Int, t: Double) =
        Pass(t, "2026-06-%02dT08:00:00Z".format(day), "x", TimeProfile(25.0, listOf(0.0, t)))

    @Test
    fun mergeKeepsBestPrAndLatestSix() {
        // Karoo: días 1–4. PC: días 3–8 (6 pasadas, con PR del día 6).
        var karoo = Record.first(1, pass(1, 300.0))
        for (d in 2..4) karoo = karoo.withPass(pass(d, 300.0 + d))
        var pc = Record.first(1, pass(3, 303.0))
        // El día 4 es la misma pasada en ambos lados (mismo tiempo); el 6 es el PR.
        for (d in 4..8) pc = pc.withPass(pass(d, when (d) { 4 -> 304.0; 6 -> 280.0; else -> 310.0 }))
        val m = RecordsMerge.merge(karoo, pc)!!
        assertEquals(280.0, m.timeS)
        assertEquals((3..8).map { "2026-06-%02dT08:00:00Z".format(it) }, m.passes().map { it.achievedAt })
        // Simétrica en el resultado.
        assertEquals(m.timeS, RecordsMerge.merge(pc, karoo)!!.timeS)
        assertEquals(m.passes(), RecordsMerge.merge(pc, karoo)!!.passes())
    }

    @Test
    fun mergeHigherVersionWins() {
        val v1 = Record.first(1, pass(1, 200.0))
        val v2 = Record.first(2, pass(2, 400.0))
        assertEquals(2, RecordsMerge.merge(v1, v2)!!.segmentVersion)
        assertEquals(2, RecordsMerge.merge(v2, v1)!!.segmentVersion)
    }

    @Test
    fun fileStorePersistsAndSurvivesCorruption() {
        val dir = Files.createTempDirectory("skkst-dev").toFile()
        val f = File(dir, "records.json")
        FileRecordStore(f).put("abc", Record.first(1, pass(1, 250.0)))
        assertEquals(250.0, FileRecordStore(f).get("abc")!!.timeS)
        assertEquals(1, FileRecordStore(f).mergeFrom(mapOf("abc" to Record.first(1, pass(2, 240.0)))))
        assertEquals(240.0, FileRecordStore(f).get("abc")!!.timeS)

        f.writeText("{esto no es json")
        val recovered = FileRecordStore(f)
        assertTrue(recovered.all.isEmpty())
        assertTrue(File(dir, "records.json.corrupt").isFile)
    }

    @Test
    fun replaceAllDropsKarooOnlyPasses() {
        // Un PR falso que solo está en el Karoo (p. ej. de una reproducción a 2x) desaparece con el
        // paquete forzado de `karoo sync`; con la fusión normal se quedaría.
        val dir = Files.createTempDirectory("skkst-rep").toFile()
        val store = FileRecordStore(File(dir, "records.json"))
        store.put("a", Record.first(1, pass(1, 120.0))) // falso
        store.put("b", Record.first(1, pass(2, 300.0)))
        val pc = mapOf("a" to Record.first(1, pass(3, 330.0)))
        assertEquals(2, store.replaceAll(pc))
        assertEquals(330.0, store.get("a")!!.timeS, 0.0)
        assertEquals(null, store.get("b"))
        assertEquals(330.0, FileRecordStore(File(dir, "records.json")).get("a")!!.timeS, 0.0)
        assertEquals(0, store.replaceAll(pc)) // igual que lo que había: no reescribe
    }

    @Test
    fun effortLogWritesContractFormat() {
        val dir = Files.createTempDirectory("skkst-eff").toFile()
        val log = EffortLog(dir, ::isoFromEpochSeconds)
        val start = 1_780_300_000.0
        log.write(EffortResult("0123456789ab", 1, start, 250.3, completed = true,
            timeProfile = listOf(0.0, 125.0, 250.3), profileStepM = 25.0))
        val files = log.pending()
        assertEquals(1, files.size)
        val e = SkKstJson.decodeFromString<Effort>(files[0].readText())
        assertEquals(EffortStatus.COMPLETED, e.status)
        assertEquals(isoFromEpochSeconds(start), e.startedAt)
        assertTrue("\"started_at\"" in files[0].readText() && "\"time_profile\"" in files[0].readText())
    }
}
