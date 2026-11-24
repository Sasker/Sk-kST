package io.github.sasker.skkst.core

import io.github.sasker.skkst.core.model.CellFile
import io.github.sasker.skkst.core.model.Effort
import io.github.sasker.skkst.core.model.EffortStatus
import io.github.sasker.skkst.core.model.PackageIndex
import io.github.sasker.skkst.core.model.RecordsFile
import io.github.sasker.skkst.core.model.SkKstJson
import java.io.File
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertNotNull
import kotlin.test.assertTrue

/** Los ejemplos que genera la herramienta Python se leen sin errores en Kotlin (contrato v1). */
class ModelTest {
    private val examples = File(sharedDir, "examples")

    @Test
    fun readsPythonExamples() {
        val cellFile = examples.listFiles { f -> f.name.startsWith("cell.") }!!.single()
        val cell = SkKstJson.decodeFromString<CellFile>(cellFile.readText())
        val seg = cell.segments.first()
        assertEquals(cell.cell, seg.cell)
        assertTrue(seg.polyline.size >= 2 && seg.profile.elev.size >= 2)

        val index = SkKstJson.decodeFromString<PackageIndex>(File(examples, "index.json").readText())
        assertEquals(5, index.geohashPrecision)
        assertNotNull(index.cells[cell.cell])

        val records = SkKstJson.decodeFromString<RecordsFile>(File(examples, "records.json").readText())
        assertTrue(records.records.isNotEmpty())

        val done = SkKstJson.decodeFromString<Effort>(File(examples, "effort.completed.json").readText())
        assertEquals(EffortStatus.COMPLETED, done.status)
        val aborted = SkKstJson.decodeFromString<Effort>(File(examples, "effort.aborted.json").readText())
        assertNotNull(aborted.abortReason)
    }

    @Test
    fun effortRoundTripUsesSnakeCase() {
        val src = File(examples, "effort.completed.json").readText()
        val json = SkKstJson.encodeToString(Effort.serializer(), SkKstJson.decodeFromString<Effort>(src))
        assertTrue("\"segment_id\"" in json && "\"time_profile\"" in json && "\"abort_reason\"" !in json)
    }
}
