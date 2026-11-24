package io.github.sasker.skkst.core

import io.github.sasker.skkst.core.model.CellFile
import io.github.sasker.skkst.core.model.SkKstJson
import io.github.sasker.skkst.core.pkg.PackageDir
import java.io.File
import java.nio.file.Files
import java.util.zip.GZIPOutputStream
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertTrue

/** Lectura del paquete tal y como lo genera la herramienta del PC (celdas comprimidas). */
class PackageDirTest {
    private fun samplePackage(): Pair<File, String> {
        val examples = File(sharedDir, "examples")
        val dir = Files.createTempDirectory("skkst-pkg").toFile()
        File(examples, "index.json").copyTo(File(dir, "index.json"))
        File(examples, "records.json").copyTo(File(dir, "records.json"))
        val cellJson = examples.listFiles { f -> f.name.startsWith("cell.") }!!.single()
        val cell = SkKstJson.decodeFromString<CellFile>(cellJson.readText()).cell
        File(dir, "cells").mkdirs()
        GZIPOutputStream(File(dir, "cells/$cell.json.gz").outputStream()).use { it.write(cellJson.readBytes()) }
        return dir to cell
    }

    @Test
    fun loadsCellsLazilyAndCaches() {
        val (dir, cell) = samplePackage()
        val pkg = PackageDir(dir)
        assertEquals(cell, pkg.load(cell).single().cell)
        pkg.load(cell)
        assertEquals(1, pkg.diskReads, "la segunda lectura sale de la caché")
        assertTrue(pkg.load("zzzzz").isEmpty())
        assertEquals(1, pkg.diskReads, "una celda que no está en el índice no toca el disco")
    }

    @Test
    fun readsRecords() {
        val (dir, _) = samplePackage()
        val records = PackageDir(dir).records()
        assertTrue(records.all.isNotEmpty())
        val (id, rec) = records.all.entries.first()
        assertEquals(rec, records.get(id))
    }

    @Test
    fun missingPackageIsEmpty() {
        val pkg = PackageDir(Files.createTempDirectory("skkst-empty").toFile())
        assertTrue(pkg.load("ezjmg").isEmpty())
        assertTrue(pkg.records().all.isEmpty())
    }
}
