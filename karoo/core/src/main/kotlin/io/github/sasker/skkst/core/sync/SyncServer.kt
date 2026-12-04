package io.github.sasker.skkst.core.sync

import io.github.sasker.skkst.core.model.PackageIndex
import io.github.sasker.skkst.core.model.SkKstJson
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonArray
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.put
import java.io.BufferedInputStream
import java.io.ByteArrayInputStream
import java.io.File
import java.io.InputStream
import java.io.OutputStream
import java.net.InetSocketAddress
import java.net.ServerSocket
import java.net.Socket
import java.net.SocketException
import java.security.SecureRandom
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors
import java.util.zip.ZipInputStream

/**
 * Lo que el servidor necesita del Karoo (en el móvil lo da la app; en los tests, carpetas temporales).
 * Protocolo: shared/format/SYNC.md.
 */
interface SyncBackend {
    val appId: String
    val version: String
    val deviceName: String
    fun riding(): Boolean
    /** ¿Puede leer /sdcard/FitFiles? (en Android 12, permiso «Acceso a todos los archivos»). */
    fun fitsAccess(): Boolean
    val fitsDir: File
    val effortsDir: File
    val testRidesFile: File
    val packageDir: File
}

/** Tokens de los PC emparejados (en el Karoo, en las preferencias de la app). */
interface TokenStore {
    fun load(): Set<String>
    fun save(tokens: Set<String>)
}

/**
 * Emparejamiento: la app muestra un código de 6 dígitos (válido [validMs]); el PC lo envía y recibe un
 * token. Cinco intentos fallidos anulan el código.
 */
class Pairing(private val store: TokenStore, private val now: () -> Long = System::currentTimeMillis,
              private val validMs: Long = 5 * 60_000L) {
    private val random = SecureRandom()
    private var code: String? = null
    private var expires = 0L
    private var failures = 0

    @Synchronized
    fun start(): String {
        code = (0 until 6).joinToString("") { random.nextInt(10).toString() }
        expires = now() + validMs
        failures = 0
        return code!!
    }

    @Synchronized
    fun cancel() { code = null }

    /** Código activo (para mostrarlo en la app), o null. */
    @Synchronized
    fun activeCode(): String? = code?.takeIf { now() < expires }

    sealed interface Result {
        data class Ok(val token: String) : Result
        data object Wrong : Result
        data object TooMany : Result
    }

    @Synchronized
    fun pair(candidate: String): Result {
        val c = activeCode() ?: return Result.Wrong
        if (candidate != c) {
            failures++
            if (failures >= 5) { code = null; return Result.TooMany }
            return Result.Wrong
        }
        code = null
        val bytes = ByteArray(24).also(random::nextBytes)
        val token = bytes.joinToString("") { "%02x".format(it) }
        store.save(store.load() + token)
        return Result.Ok(token)
    }

    fun isValid(token: String?) = token != null && token in store.load()

    fun forgetAll() = store.save(emptySet())

    fun pairedCount() = store.load().size
}

/**
 * Servidor HTTP mínimo de la red local (sin dependencias). Se arranca cuando no hay actividad y se
 * para al empezar a grabar. Atiende una petición por conexión.
 */
class SyncServer(
    private val backend: SyncBackend,
    private val pairing: Pairing,
    private val preferredPort: Int = 8767,
) {
    private var server: ServerSocket? = null
    private var pool: ExecutorService? = null

    val port: Int get() = server?.localPort ?: -1
    val running: Boolean get() = server?.isClosed == false

    /** Arranca (si no lo estaba) y devuelve el puerto. Si el preferido está ocupado, usa otro libre. */
    @Synchronized
    fun start(): Int {
        server?.takeIf { !it.isClosed }?.let { return it.localPort }
        val s = ServerSocket().apply {
            reuseAddress = true
            try { bind(InetSocketAddress(preferredPort)) } catch (e: Exception) { bind(InetSocketAddress(0)) }
        }
        server = s
        val p = Executors.newFixedThreadPool(2) { r -> Thread(r, "skkst-sync").apply { isDaemon = true } }
        pool = p
        Thread({ acceptLoop(s, p) }, "skkst-sync-accept").apply { isDaemon = true }.start()
        return s.localPort
    }

    @Synchronized
    fun stop() {
        server?.close()
        server = null
        pool?.shutdownNow()
        pool = null
    }

    private fun acceptLoop(s: ServerSocket, p: ExecutorService) {
        while (!s.isClosed) {
            val c = try { s.accept() } catch (e: SocketException) { return }
            p.execute { handle(c) }
        }
    }

    // --- HTTP ------------------------------------------------------------------------------------
    private class Request(val method: String, val path: String, val headers: Map<String, String>, val body: ByteArray)
    private class Response(val status: Int, val type: String, val body: ByteArray? = null, val file: File? = null)

    private fun handle(c: Socket) = c.use { sock ->
        sock.soTimeout = 30_000
        val out = sock.getOutputStream()
        val res = try {
            val req = read(BufferedInputStream(sock.getInputStream())) ?: return@use
            route(req)
        } catch (e: TooLarge) {
            json(413, error("too_large"))
        } catch (e: Exception) {
            json(400, error("bad_request"))
        }
        write(out, res)
    }

    private class TooLarge : Exception()

    private fun read(input: InputStream): Request? {
        val head = StringBuilder()
        var prev = -1
        var crlf = 0
        while (true) {
            val b = input.read()
            if (b < 0) return null
            head.append(b.toChar())
            crlf = if ((b == '\n'.code && prev == '\r'.code)) crlf + 1 else if (b == '\r'.code) crlf else 0
            prev = b
            if (crlf == 2) break
            if (head.length > 16_384) throw TooLarge()
        }
        val lines = head.toString().split("\r\n").filter { it.isNotEmpty() }
        val (method, target) = lines.first().split(" ").let { it[0] to it[1] }
        val headers = lines.drop(1).mapNotNull { l ->
            val i = l.indexOf(':'); if (i < 0) null else l.substring(0, i).trim().lowercase() to l.substring(i + 1).trim()
        }.toMap()
        val len = headers["content-length"]?.toLongOrNull() ?: 0L
        if (len > MAX_BODY) throw TooLarge()
        val body = ByteArray(len.toInt())
        var off = 0
        while (off < body.size) {
            val n = input.read(body, off, body.size - off)
            if (n < 0) break
            off += n
        }
        return Request(method.uppercase(), target.substringBefore('?'), headers, body)
    }

    private fun write(out: OutputStream, r: Response) {
        val len = r.file?.length() ?: r.body?.size?.toLong() ?: 0L
        val reason = REASONS[r.status] ?: "OK"
        out.write(("HTTP/1.1 ${r.status} $reason\r\nContent-Type: ${r.type}\r\nContent-Length: $len\r\n" +
            "Connection: close\r\n\r\n").toByteArray())
        if (r.file != null) r.file.inputStream().use { it.copyTo(out) } else r.body?.let(out::write)
        out.flush()
    }

    private fun json(status: Int, body: Any) = Response(status, "application/json; charset=utf-8",
        (if (body is String) body else body.toString()).toByteArray(Charsets.UTF_8))

    private fun error(code: String) = buildJsonObject { put("error", code) }

    // --- rutas -----------------------------------------------------------------------------------
    private fun route(r: Request): Response {
        val parts = r.path.trim('/').split('/')
        if (parts.firstOrNull() != "v1") return json(404, error("not_found"))
        val p = parts.drop(1)
        val token = r.headers["x-skkst-token"]
        when {
            r.method == "GET" && p == listOf("hello") -> return json(200, buildJsonObject {
                put("app", backend.appId); put("version", backend.version); put("name", backend.deviceName)
                put("paired", pairing.isValid(token))
            })
            r.method == "POST" && p == listOf("pair") -> {
                val o = SkKstJson.parseToJsonElement(r.body.toString(Charsets.UTF_8)).jsonObject
                return when (val res = pairing.pair(o["code"]?.jsonPrimitive?.content.orEmpty())) {
                    is Pairing.Result.Ok -> json(200, buildJsonObject { put("token", res.token) })
                    Pairing.Result.Wrong -> json(403, error("wrong_code"))
                    Pairing.Result.TooMany -> json(429, error("too_many_attempts"))
                }
            }
        }
        if (!pairing.isValid(token)) return json(401, error("unauthorized"))
        return when {
            r.method == "GET" && p == listOf("status") -> json(200, buildJsonObject {
                put("riding", backend.riding())
                put("fits_access", backend.fitsAccess())
                put("package_generated_at", packageStamp())
                put("pending_efforts", efforts().size)
            })
            r.method == "GET" && p == listOf("fits") -> {
                if (!backend.fitsAccess()) return json(403, error("no_access"))
                val files = backend.fitsDir.listFiles { f -> f.isFile && f.name.endsWith(".fit") }.orEmpty()
                json(200, buildJsonArray {
                    for (f in files.sortedBy { it.lastModified() }) add(buildJsonObject {
                        put("name", f.name); put("size", f.length()); put("mtime", f.lastModified() / 1000)
                    })
                })
            }
            r.method == "GET" && p.size == 2 && p[0] == "fits" -> {
                if (!backend.fitsAccess()) return json(403, error("no_access"))
                fileOr404(backend.fitsDir, p[1], "application/octet-stream")
            }
            r.method == "GET" && p == listOf("efforts") ->
                json(200, JsonArray(efforts().map { JsonPrimitive(it.name) }))
            r.method == "GET" && p.size == 2 && p[0] == "efforts" ->
                fileOr404(backend.effortsDir, p[1], "application/json; charset=utf-8")
            r.method == "DELETE" && p.size == 2 && p[0] == "efforts" -> {
                val f = safeFile(backend.effortsDir, p[1]) ?: return json(400, error("bad_name"))
                f.delete()
                json(200, buildJsonObject { put("ok", true) })
            }
            r.method == "GET" && p == listOf("test-rides") -> {
                val f = backend.testRidesFile
                json(200, if (f.isFile) f.readText() else "[]")
            }
            r.method == "PUT" && p == listOf("package") -> putPackage(r.body)
            else -> json(404, error("not_found"))
        }
    }

    private fun efforts(): List<File> =
        backend.effortsDir.listFiles { f -> f.isFile && f.name.endsWith(".json") }.orEmpty().sortedBy { it.name }

    private fun packageStamp(): String? = File(backend.packageDir, "index.json").takeIf { it.isFile }
        ?.let { runCatching { SkKstJson.decodeFromString<PackageIndex>(it.readText()).generatedAt }.getOrNull() }

    private fun safeFile(dir: File, name: String): File? =
        if (NAME.matches(name)) File(dir, name) else null

    private fun fileOr404(dir: File, name: String, type: String): Response {
        val f = safeFile(dir, name) ?: return json(400, error("bad_name"))
        return if (f.isFile) Response(200, type, file = f) else json(404, error("not_found"))
    }

    /** Paquete nuevo del PC: se descomprime aparte, se comprueba y se cambia por el anterior de golpe. */
    @Synchronized
    private fun putPackage(zip: ByteArray): Response {
        if (backend.riding()) return json(409, error("riding"))
        val target = backend.packageDir
        val parent = target.absoluteFile.parentFile.apply { mkdirs() }
        val incoming = File(parent, "package.incoming").apply { deleteRecursively(); mkdirs() }
        ZipInputStream(ByteArrayInputStream(zip)).use { z ->
            while (true) {
                val e = z.nextEntry ?: break
                val out = File(incoming, e.name).canonicalFile
                if (!out.path.startsWith(incoming.canonicalPath + File.separator)) {
                    incoming.deleteRecursively(); return json(400, error("bad_package"))
                }
                if (e.isDirectory) out.mkdirs() else { out.parentFile.mkdirs(); out.outputStream().use { z.copyTo(it) } }
            }
        }
        val index = runCatching { SkKstJson.decodeFromString<PackageIndex>(File(incoming, "index.json").readText()) }
            .getOrNull() ?: run { incoming.deleteRecursively(); return json(400, error("bad_package")) }
        val old = File(parent, "package.old").apply { deleteRecursively() }
        if (target.exists() && !target.renameTo(old)) { incoming.deleteRecursively(); return json(500, error("io")) }
        if (!incoming.renameTo(target)) { old.renameTo(target); return json(500, error("io")) }
        old.deleteRecursively()
        return json(200, buildJsonObject { put("ok", true); put("segment_count", index.segmentCount) })
    }

    companion object {
        const val SERVICE_TYPE = "_skkst._tcp"
        private const val MAX_BODY = 64L * 1024 * 1024
        // Sin rutas ni "." / ".." (el primer carácter no puede ser un punto).
        private val NAME = Regex("^[A-Za-z0-9_-][A-Za-z0-9._-]{0,127}$")
        private val REASONS = mapOf(200 to "OK", 400 to "Bad Request", 401 to "Unauthorized", 403 to "Forbidden",
            404 to "Not Found", 409 to "Conflict", 413 to "Payload Too Large", 429 to "Too Many Requests",
            500 to "Internal Server Error")

    }
}
