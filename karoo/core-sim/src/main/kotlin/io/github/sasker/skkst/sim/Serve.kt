package io.github.sasker.skkst.sim

import io.github.sasker.skkst.core.sync.Pairing
import io.github.sasker.skkst.core.sync.SyncBackend
import io.github.sasker.skkst.core.sync.SyncServer
import io.github.sasker.skkst.core.sync.TokenStore
import java.io.File

/**
 * `core-sim serve --root <carpeta> [--app <paquete>] [--riding true]`: arranca el MISMO servidor WiFi que
 * lleva el Karoo sobre carpetas del PC, para probar la sincronización de tools/ contra el código real.
 *
 *   <root>/FitFiles (ficheros .fit)     como /sdcard/FitFiles
 *   <root>/files/{efforts,package,...}  como la carpeta de la app
 *
 * Escribe una línea JSON con el puerto y un código de emparejamiento activo, y sigue sirviendo hasta
 * que se cierre su entrada estándar.
 */
fun serve(opts: Map<String, String>) {
    val root = File(opts["root"] ?: error("falta --root"))
    val app = opts["app"] ?: "io.github.sasker.skkst"
    val riding = opts["riding"] == "true"
    val backend = object : SyncBackend {
        override val appId = app
        override val version = "sim"
        override val deviceName = "Karoo simulado"
        override fun riding() = riding
        override fun fitsAccess() = true
        override val fitsDir = File(root, "FitFiles").apply { mkdirs() }
        override val effortsDir = File(root, "files/efforts").apply { mkdirs() }
        override val testRidesFile = File(root, "files/test_rides.json")
        override val packageDir = File(root, "files/package")
    }
    val tokens = object : TokenStore {
        @Volatile var set = emptySet<String>()
        override fun load() = set
        override fun save(tokens: Set<String>) { set = tokens }
    }
    val pairing = Pairing(tokens)
    val server = SyncServer(backend, pairing, preferredPort = 0)
    val port = server.start()
    println("""{"port":$port,"code":"${pairing.start()}"}""")
    System.out.flush()
    // Hasta que el proceso que lo lanzó cierre la entrada estándar.
    while (System.`in`.read() >= 0) Unit
    server.stop()
}
