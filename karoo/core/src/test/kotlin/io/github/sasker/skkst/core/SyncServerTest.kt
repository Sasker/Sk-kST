package io.github.sasker.skkst.core

import io.github.sasker.skkst.core.sync.Pairing
import io.github.sasker.skkst.core.sync.SyncBackend
import io.github.sasker.skkst.core.sync.SyncServer
import io.github.sasker.skkst.core.sync.TokenStore
import java.io.ByteArrayOutputStream
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.nio.file.Files
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream
import kotlin.test.AfterTest
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertTrue

/** Servidor WiFi del Karoo (shared/format/SYNC.md), probado de verdad por HTTP en el PC. */
class SyncServerTest {
    private val root: File = Files.createTempDirectory("skkst-sync").toFile()
    private var riding = false
    private var access = true

    private val backend = object : SyncBackend {
        override val appId = "io.github.sasker.skkst"
        override val version = "0.5.0"
        override val deviceName = "Karoo test"
        override fun riding() = riding
        override fun fitsAccess() = access
        override val fitsDir = File(root, "FitFiles").apply { mkdirs() }
        override val effortsDir = File(root, "files/efforts").apply { mkdirs() }
        override val testRidesFile = File(root, "files/test_rides.json")
        override val packageDir = File(root, "files/package")
    }
    private val tokens = object : TokenStore {
        var set = emptySet<String>()
        override fun load() = set
        override fun save(tokens: Set<String>) { set = tokens }
    }
    private val pairing = Pairing(tokens)
    private val server = SyncServer(backend, pairing, preferredPort = 0)
    private val port = server.start()

    @AfterTest
    fun tearDown() { server.stop(); root.deleteRecursively() }

    private class Resp(val code: Int, val body: ByteArray) { val text get() = body.toString(Charsets.UTF_8) }

    private fun call(method: String, path: String, token: String? = null, body: ByteArray? = null): Resp {
        val c = URL("http://127.0.0.1:$port/v1$path").openConnection() as HttpURLConnection
        c.requestMethod = method
        token?.let { c.setRequestProperty("X-SkKst-Token", it) }
        if (body != null) { c.doOutput = true; c.outputStream.use { it.write(body) } }
        val code = c.responseCode
        val bytes = (if (code < 400) c.inputStream else c.errorStream)?.use { it.readBytes() } ?: ByteArray(0)
        return Resp(code, bytes)
    }

    private fun pair(): String {
        val code = pairing.start()
        val r = call("POST", "/pair", body = """{"code":"$code","pc":"test"}""".toByteArray())
        assertEquals(200, r.code, r.text)
        return Regex("\"token\":\"([0-9a-f]+)\"").find(r.text)!!.groupValues[1]
    }

    @Test
    fun helloWithoutTokenAndPairing() {
        val h = call("GET", "/hello")
        assertEquals(200, h.code)
        assertTrue(h.text.contains("\"app\":\"io.github.sasker.skkst\"") && h.text.contains("\"paired\":false"))
        assertEquals(401, call("GET", "/status").code) // sin token
        assertEquals(403, call("POST", "/pair", body = """{"code":"000000"}""".toByteArray()).code) // sin código activo
        val token = pair()
        assertTrue(call("GET", "/hello", token).text.contains("\"paired\":true"))
        assertEquals(200, call("GET", "/status", token).code)
        assertEquals(401, call("GET", "/status", "otro").code)
        // El código solo sirve una vez.
        assertEquals(1, pairing.pairedCount())
    }

    @Test
    fun wrongCodesCancelPairing() {
        val code = pairing.start()
        val wrong = if (code == "111111") "222222" else "111111"
        repeat(4) { assertEquals(403, call("POST", "/pair", body = """{"code":"$wrong"}""".toByteArray()).code) }
        assertEquals(429, call("POST", "/pair", body = """{"code":"$wrong"}""".toByteArray()).code)
        assertEquals(403, call("POST", "/pair", body = """{"code":"$code"}""".toByteArray()).code) // anulado
    }

    @Test
    fun fitsEffortsAndTestRides() {
        val token = pair()
        File(backend.fitsDir, "a.fit").writeBytes(ByteArray(1000) { it.toByte() })
        File(backend.fitsDir, "nota.txt").writeText("x")
        val list = call("GET", "/fits", token)
        assertTrue(list.text.contains("\"name\":\"a.fit\"") && list.text.contains("\"size\":1000") && !list.text.contains("nota"))
        assertTrue(call("GET", "/fits/a.fit", token).body.contentEquals(ByteArray(1000) { it.toByte() }))
        assertEquals(404, call("GET", "/fits/b.fit", token).code)
        assertEquals(400, call("GET", "/fits/..", token).code)
        assertEquals(400, call("GET", "/fits/.hidden", token).code)
        access = false
        assertEquals(403, call("GET", "/fits", token).code)

        File(backend.effortsDir, "s_1.json").writeText("""{"x":1}""")
        assertEquals("[\"s_1.json\"]", call("GET", "/efforts", token).text)
        assertEquals("""{"x":1}""", call("GET", "/efforts/s_1.json", token).text)
        assertEquals(200, call("DELETE", "/efforts/s_1.json", token).code)
        assertEquals("[]", call("GET", "/efforts", token).text)

        assertEquals("[]", call("GET", "/test-rides", token).text)
        backend.testRidesFile.writeText("""[{"start":1.0,"end":2.0}]""")
        assertEquals("""[{"start":1.0,"end":2.0}]""", call("GET", "/test-rides", token).text)
    }

    private fun zip(vararg entries: Pair<String, String>): ByteArray {
        val bos = ByteArrayOutputStream()
        ZipOutputStream(bos).use { z -> for ((n, t) in entries) { z.putNextEntry(ZipEntry(n)); z.write(t.toByteArray()); z.closeEntry() } }
        return bos.toByteArray()
    }

    @Test
    fun packageUploadReplacesAtomically() {
        val token = pair()
        val index = """{"format":1,"generated_at":"2026-12-04T10:00:00Z","geohash_precision":5,"segment_count":2,"cells":{}}"""
        val r = call("PUT", "/package", token, zip("index.json" to index, "records.json" to """{"format":1,"records":{}}"""))
        assertEquals(200, r.code, r.text)
        assertTrue(r.text.contains("\"segment_count\":2"))
        assertEquals(index, File(backend.packageDir, "index.json").readText())
        assertTrue(call("GET", "/status", token).text.contains("2026-12-04T10:00:00Z"))

        // Un paquete roto no toca el que hay.
        assertEquals(400, call("PUT", "/package", token, zip("records.json" to "{}")).code)
        assertEquals(400, call("PUT", "/package", token, zip("../fuera.json" to "{}", "index.json" to index)).code)
        assertFalse(File(root, "files/fuera.json").exists())
        assertEquals(index, File(backend.packageDir, "index.json").readText())

        // Con una actividad en curso no se cambia nada.
        riding = true
        assertEquals(409, call("PUT", "/package", token, zip("index.json" to index)).code)
    }
}
