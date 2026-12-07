package io.github.sasker.skkst.runtime

import android.content.Context
import android.net.ConnectivityManager
import android.net.LinkProperties
import android.net.Network
import android.net.nsd.NsdManager
import android.net.nsd.NsdServiceInfo
import android.os.Build
import android.os.Environment
import android.util.Log
import io.github.sasker.skkst.BuildConfig
import io.github.sasker.skkst.core.sync.Pairing
import io.github.sasker.skkst.core.sync.SyncBackend
import io.github.sasker.skkst.core.sync.SyncServer
import io.github.sasker.skkst.core.sync.TokenStore
import java.io.File
import java.net.Inet4Address

/**
 * Sincronización por WiFi (shared/format/SYNC.md): mientras no hay actividad, el Karoo ofrece sus ficheros
 * en la red local y se anuncia como `_skkst._tcp`; el PC (`sk-kst karoo sync`) lo encuentra y sincroniza.
 * Al empezar a grabar se para todo (cero coste en ruta).
 */
class WifiSync(private val context: Context, private val riding: () -> Boolean) {
    private val prefs = context.getSharedPreferences("wifi_sync", Context.MODE_PRIVATE)
    private val ext: File = context.getExternalFilesDir(null) ?: context.filesDir

    private val tokens = object : TokenStore {
        override fun load(): Set<String> = prefs.getStringSet("tokens", emptySet())!!.toSet()
        override fun save(tokens: Set<String>) { prefs.edit().putStringSet("tokens", tokens).apply() }
    }
    val pairing = Pairing(tokens)

    private val backend = object : SyncBackend {
        override val appId: String = context.packageName
        override val version: String = BuildConfig.VERSION_NAME
        override val deviceName: String = "Karoo ${Build.MODEL}"
        override fun riding() = this@WifiSync.riding()
        override fun fitsAccess() = hasFitsAccess()
        override val fitsDir = File(Environment.getExternalStorageDirectory(), "FitFiles")
        override val effortsDir = File(ext, "efforts")
        override val testRidesFile = File(ext, "test_rides.json")
        override val packageDir = File(ext, "package")
    }
    // La Dev, en otro puerto fijo: si las dos están instaladas no se pisan (y el puerto no cambia al reiniciar).
    private val server = SyncServer(backend, pairing, preferredPort = if (BuildConfig.TEST_TOOLS) 8768 else 8767)
    private val nsd = context.getSystemService(Context.NSD_SERVICE) as NsdManager
    private val connectivity = context.getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager
    private var registration: NsdManager.RegistrationListener? = null
    private var networkCallback: ConnectivityManager.NetworkCallback? = null

    val running: Boolean get() = server.running
    val port: Int get() = server.port

    /** ¿Puede leer /sdcard/FitFiles? En Android 11+ hace falta «Acceso a todos los archivos». */
    fun hasFitsAccess(): Boolean =
        if (Build.VERSION.SDK_INT >= 30) Environment.isExternalStorageManager() else backend.fitsDir.canRead()

    @Synchronized
    fun start() {
        if (server.running) return
        val port = try { server.start() } catch (e: Exception) {
            Log.w(TAG, "No se pudo abrir el servidor WiFi", e); return
        }
        Log.i(TAG, "Sincronización WiFi disponible en el puerto $port")
        register(port)
        // Al conectarse a una WiFi (o cambiar de red) se vuelve a anunciar.
        if (networkCallback == null) {
            networkCallback = object : ConnectivityManager.NetworkCallback() {
                override fun onAvailable(network: Network) {
                    synchronized(this@WifiSync) { if (server.running) { unregister(); register(server.port) } }
                }
            }.also { runCatching { connectivity.registerDefaultNetworkCallback(it) } }
        }
    }

    @Synchronized
    fun stop() {
        networkCallback?.let { runCatching { connectivity.unregisterNetworkCallback(it) } }
        networkCallback = null
        unregister()
        if (server.running) Log.i(TAG, "Sincronización WiFi parada")
        server.stop()
    }

    private fun register(port: Int) {
        val info = NsdServiceInfo().apply {
            serviceName = if (BuildConfig.TEST_TOOLS) "Sk-kST Dev" else "Sk-kST"
            serviceType = SyncServer.SERVICE_TYPE
            this.port = port
            setAttribute("app", context.packageName)
        }
        val listener = object : NsdManager.RegistrationListener {
            override fun onServiceRegistered(info: NsdServiceInfo) { Log.i(TAG, "Anunciado como ${info.serviceName}") }
            override fun onRegistrationFailed(info: NsdServiceInfo, code: Int) { Log.w(TAG, "Anuncio fallido ($code)") }
            override fun onServiceUnregistered(info: NsdServiceInfo) = Unit
            override fun onUnregistrationFailed(info: NsdServiceInfo, code: Int) = Unit
        }
        runCatching { nsd.registerService(info, NsdManager.PROTOCOL_DNS_SD, listener) }
            .onSuccess { registration = listener }
            .onFailure { Log.w(TAG, "No se pudo anunciar el servicio", it) }
    }

    private fun unregister() {
        registration?.let { runCatching { nsd.unregisterService(it) } }
        registration = null
    }

    /** IP del Karoo en la red local (para mostrarla y poder escribirla en el PC si hiciera falta). */
    fun ipAddress(): String? {
        val net = connectivity.activeNetwork ?: return null
        val props: LinkProperties = connectivity.getLinkProperties(net) ?: return null
        return props.linkAddresses.map { it.address }.firstOrNull { it is Inet4Address && !it.isLoopbackAddress }?.hostAddress
    }

    companion object {
        private const val TAG = "SkKst"
    }
}
