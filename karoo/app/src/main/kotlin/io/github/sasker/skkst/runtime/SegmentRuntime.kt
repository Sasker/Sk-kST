package io.github.sasker.skkst.runtime

import android.content.Context
import android.util.Log
import io.github.sasker.skkst.R
import io.github.sasker.skkst.core.TimeFormat
import io.github.sasker.skkst.core.display.Display
import io.github.sasker.skkst.core.display.DisplayModel
import io.github.sasker.skkst.core.display.Fields
import io.github.sasker.skkst.core.display.Tone
import io.github.sasker.skkst.core.display.Lang
import io.github.sasker.skkst.core.display.RideProfile
import io.github.sasker.skkst.core.display.Texts
import io.github.sasker.skkst.core.model.Segment
import io.github.sasker.skkst.core.pkg.EffortLog
import io.github.sasker.skkst.core.pkg.FileRecordStore
import io.github.sasker.skkst.core.pkg.MemoryRecordStore
import io.github.sasker.skkst.core.pkg.PackageDir
import io.github.sasker.skkst.core.tracker.EngineEvent
import io.github.sasker.skkst.core.tracker.EngineOptions
import io.github.sasker.skkst.core.tracker.Fix
import io.github.sasker.skkst.core.tracker.SegmentEngine
import io.github.sasker.skkst.core.tracker.isoFromEpochSeconds
import io.github.sasker.skkst.extension.TAG
import io.github.sasker.skkst.extension.consumerFlow
import io.github.sasker.skkst.extension.rideStateFlow
import io.github.sasker.skkst.settings.Settings
import io.github.sasker.skkst.settings.SettingsStore
import io.hammerhead.karooext.KarooSystemService
import io.hammerhead.karooext.models.InRideAlert
import io.hammerhead.karooext.models.OnLocationChanged
import io.hammerhead.karooext.models.PlayBeepPattern
import io.hammerhead.karooext.models.RideState
import io.hammerhead.karooext.models.UserProfile
import kotlinx.coroutines.CoroutineExceptionHandler
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import java.io.File
import org.json.JSONArray
import org.json.JSONObject

/**
 * Motor de segmentos en el Karoo. Un único ejemplar por proceso, creado por la extensión.
 *
 * Ahorro de batería: solo escucha el GPS mientras se graba (en pausa o parado no hay trabajo);
 * el paquete se lee del disco al empezar cada actividad y las celdas solo cuando hacen falta.
 *
 * Ficheros:
 *   <externos>/package/   paquete que copia el PC (`sk-kst karoo push`)
 *   <externos>/efforts/   pasadas para el PC (`sk-kst karoo pull`)
 *   <externos>/riding     existe mientras hay una actividad en curso (el PC no envía nada entonces)
 *   <externos>/test_rides.json  salidas en modo pruebas, para que el PC no las importe
 *   <internos>/records.json  PR y Media 6 del Karoo (fusionados con los del paquete)
 */
class SegmentRuntime(private val context: Context, private val karoo: KarooSystemService) {
    private val settingsStore = SettingsStore.get(context)
    private val scope = CoroutineScope(Dispatchers.Default + SupervisorJob() + CoroutineExceptionHandler { _, e ->
        Log.e(TAG, "Error en el motor de segmentos", e)
    })
    private val lock = Mutex()

    private val externalDir: File = context.getExternalFilesDir(null) ?: context.filesDir
    val packageDir = File(externalDir, "package")
    private val effortLog = EffortLog(File(externalDir, "efforts"), ::isoFromEpochSeconds)
    private val records = FileRecordStore(File(context.filesDir, "records.json"))
    private val stampFile = File(context.filesDir, "package_stamp.txt")
    private val ridingFile = File(externalDir, "riding")
    private val testRidesFile = File(externalDir, "test_rides.json")

    /** Hay una actividad (grabando o en pausa): la sincronización WiFi se para. */
    @Volatile private var rideActive = false
    /** Sincronización por WiFi con el PC: solo mientras no hay actividad. */
    val wifi = WifiSync(context) { rideActive }
    private var testStartS = 0.0

    private var engine: SegmentEngine? = null
    /** La actividad en curso empezó en modo pruebas (no se guarda nada). */
    private var testSession = false
    private var model: DisplayModel? = null
    private var lastFix: Fix? = null

    private val _display = MutableStateFlow<Display>(Display.NotRiding)
    /** Lo que deben mostrar los campos. */
    val display: StateFlow<Display> = _display.asStateFlow()

    private val _metric = MutableStateFlow(true)
    val metric: StateFlow<Boolean> = _metric.asStateFlow()

    private val _rideProfile = MutableStateFlow(RideProfile())
    /** Zonas de pulso y unidades del perfil del Karoo. */
    val rideProfile: StateFlow<RideProfile> = _rideProfile.asStateFlow()

    /** Pulso, desnivel, velocidad, ascenso, temperatura y marcha (solo mientras un campo visible los pide). */
    val sensors = RideSensors(karoo, scope, rideProfile)

    private val _segmentsNearby = MutableStateFlow<List<Segment>>(emptyList())
    /** Segmentos cargados alrededor (para los POI del mapa). */
    val segmentsNearby: StateFlow<List<Segment>> = _segmentsNearby.asStateFlow()

    val settings: StateFlow<Settings> get() = settingsStore.flow

    fun start() {
        scope.launch {
            karoo.consumerFlow<UserProfile>()
                .distinctUntilChanged()
                .collect { p ->
                    val metric = UserProfile.PreferredUnit.UnitType.METRIC
                    _metric.value = p.preferredUnit.distance == metric
                    _rideProfile.value = RideProfile(
                        hrZoneMax = p.heartRateZones.map { it.max },
                        metricElevation = p.preferredUnit.elevation == metric,
                        metricTemperature = p.preferredUnit.temperature == metric,
                    )
                }
        }
        scope.launch {
            karoo.rideStateFlow().collectLatest { state ->
                when (state) {
                    is RideState.Recording -> { rideActive = true; wifi.stop(); ride() } // se cancela al pausar o parar
                    is RideState.Paused -> { rideActive = true; wifi.stop() } // se conserva el estado; sin GPS no hay trabajo
                    is RideState.Idle -> { stopRide(); rideActive = false; wifi.start() }
                }
            }
        }
    }

    fun stop() {
        wifi.stop()
        scope.cancel()
    }

    companion object {
        /** Estado de los ficheros para la pantalla de la app (no necesita el runtime en marcha). */
        fun readStatus(context: Context): RuntimeStatus {
            val ext = context.getExternalFilesDir(null) ?: context.filesDir
            val pkg = PackageDir(File(ext, "package"))
            return RuntimeStatus(
                packageSegments = pkg.index?.segmentCount ?: 0,
                packageRecords = pkg.records().all.size,
                packageGeneratedAt = pkg.index?.generatedAt,
                records = FileRecordStore(File(context.filesDir, "records.json")).all.size,
                pendingEfforts = File(ext, "efforts").listFiles { f -> f.extension == "json" }?.size ?: 0,
            )
        }
    }

    // --- actividad en curso -------------------------------------------------------------------

    private suspend fun ride() {
        lock.withLock { ensureEngine() }
        scope.launch { resultTicker() }.also { ticker ->
            try {
                karoo.consumerFlow<OnLocationChanged>().collect { loc ->
                    lock.withLock { onFix(Fix(System.currentTimeMillis() / 1000.0, loc.lat, loc.lng)) }
                }
            } finally {
                ticker.cancel()
            }
        }
    }

    private suspend fun stopRide() = lock.withLock {
        val eng = engine ?: run {
            _display.value = Display.NotRiding
            ridingFile.delete() // por si quedó de una actividad que se cortó (reinicio del Karoo)
            return@withLock
        }
        handle(eng.onRideStopped(), System.currentTimeMillis() / 1000.0)
        engine = null
        model = null
        lastFix = null
        if (testSession) markTestRide(end = System.currentTimeMillis() / 1000.0)
        ridingFile.delete()
        _segmentsNearby.value = emptyList()
        _display.value = Display.NotRiding
    }

    /** Crea el motor al empezar una actividad, incorporando los récords de un paquete nuevo. */
    private fun ensureEngine() {
        if (engine != null) return
        val pkg = PackageDir(packageDir)
        val stamp = pkg.index?.generatedAt
        if (stamp != null && stamp != stampFile.takeIf { it.isFile }?.readText()) {
            // Paquete de `karoo sync`: el PC es la fuente de verdad y sus récords sustituyen a los del Karoo.
            val forced = pkg.index?.authoritative == true
            val changed = if (forced) records.replaceAll(pkg.records().all) else records.mergeFrom(pkg.records().all)
            stampFile.writeText(stamp)
            Log.i(TAG, "Paquete nuevo $stamp${if (forced) " (forzado)" else ""}: ${pkg.index?.segmentCount} segmentos, $changed récords actualizados")
        }
        runCatching { ridingFile.writeText(System.currentTimeMillis().toString()) }
        val s = settingsStore.current
        // Modo pruebas: los récords se actualizan solo en memoria durante la actividad (los campos
        // se comportan igual) y no se escriben pasadas para el PC. Se fija al empezar la actividad.
        testSession = s.testMode
        val store = if (s.testMode) MemoryRecordStore(records.all) else records
        if (s.testMode) {
            Log.i(TAG, "Modo pruebas: esta actividad no guardará pasadas ni PR")
            testStartS = System.currentTimeMillis() / 1000.0
            markTestRide(end = null)
        }
        val eng = SegmentEngine(pkg, store, EngineOptions(reference = s.reference, overlap = s.overlap))
        recentStarts.clear(); recentFinishes.clear()
        engine = eng
        model = DisplayModel(eng, s.display(_metric.value))
        _display.value = Display.Far(null, null)
    }

    /**
     * Apunta la salida en modo pruebas (inicio y, al terminar, fin) para que el PC no importe su FIT:
     * karoo-ride-replay graba un FIT con coordenadas de otra salida y tiempos falsos.
     */
    private fun markTestRide(end: Double?) = runCatching {
        val rides = runCatching { JSONArray(testRidesFile.readText()) }.getOrDefault(JSONArray())
        // Se reescribe la entrada de esta salida (la última, si es la misma) o se añade una nueva.
        val last = if (rides.length() > 0) rides.getJSONObject(rides.length() - 1) else null
        val entry = if (last != null && last.optDouble("start") == testStartS) last
        else JSONObject().put("start", testStartS).also { rides.put(it) }
        if (end != null) entry.put("end", end)
        testRidesFile.writeText(rides.toString())
    }.onFailure { Log.w(TAG, "No se pudo apuntar la salida de pruebas", it) }

    private fun onFix(fix: Fix) {
        val eng = engine ?: return
        val m = model ?: return
        lastFix = fix
        val before = eng.loadedSegments
        val events = eng.onFix(fix)
        if (eng.loadedSegments != before || _segmentsNearby.value.isEmpty()) {
            _segmentsNearby.value = eng.segmentsLoaded()
        }
        handle(events, fix.timeS)
        m.settings = settingsStore.current.display(_metric.value)
        _display.value = m.current(fix, fix.timeS)
        preAlert(_display.value)
    }

    /** Segmento ya avisado a 100 m (o ya empezado): no se repite hasta alejarse. */
    private var preAlerted: String? = null

    /**
     * Aviso flotante a 100 m del inicio. Usa el mismo hueco de aviso que el de inicio, así que si
     * se va muy rápido el de inicio lo sustituye y nunca queda tapado. A menos de 40 m no se lanza
     * (el inicio llega en segundos).
     */
    private fun preAlert(d: Display) {
        when (d) {
            is Display.Approach -> {
                if (d.distanceM > Limits.PRE_ALERT_M || d.distanceM < Limits.PRE_ALERT_MIN_M || preAlerted == d.segment.id) return
                preAlerted = d.segment.id
                val s = settingsStore.current
                if (!s.alerts) return
                val t = Texts.of(Lang.current())
                val refs = listOfNotNull(
                    d.refs.prS?.let { "PR ${TimeFormat.elapsed(it)}" },
                    d.refs.averageS?.let { "AVG ${TimeFormat.elapsed(it)}" },
                ).joinToString(" · ").ifEmpty { t.firstPass }
                alert("segment", t.alertInMeters((d.distanceM / 10).toInt() * 10, d.segment.name), refs, R.color.kst_alert_bg, 5_000)
            }
            is Display.Far -> preAlerted = null
            else -> Unit
        }
    }

    /** Sin fixes nuevos (parado en un semáforo) el resultado también debe caducar. */
    private suspend fun resultTicker() {
        while (true) {
            delay(1000)
            if (_display.value !is Display.Result) continue
            lock.withLock {
                val m = model ?: return@withLock
                _display.value = m.current(lastFix, System.currentTimeMillis() / 1000.0)
            }
        }
    }

    /** Inicios y finales recientes: si coinciden varios segmentos (solapados), un solo aviso con todos. */
    private val recentStarts = ArrayList<Pair<Double, String>>()
    private val recentFinishes = ArrayList<Pair<Double, FinishLine>>()

    private class FinishLine(val name: String, val time: String, val vsPr: String?, val vsAvg: String?, val newPr: Boolean)

    private fun handle(events: List<EngineEvent>, nowS: Double) {
        if (events.isEmpty()) return
        model?.onEvents(events, nowS)
        val s = settingsStore.current
        val tx = Texts.of(Lang.current())
        for (e in events) {
            when (e) {
                is EngineEvent.Started -> {
                    Log.i(TAG, "Empieza «${e.segment.name}»")
                    preAlerted = e.segment.id // ya no tiene sentido el aviso de los 100 m
                    recentStarts.removeAll { nowS - it.first > Limits.MERGE_S }
                    val together = recentStarts.isNotEmpty()
                    recentStarts += nowS to e.segment.name
                    if (s.beeps && !together) beep(Tones.START_TONES)
                    if (s.alerts) {
                        val refs = model?.refs(e.segment)
                        val detail = listOfNotNull(
                            refs?.prS?.let { "PR ${TimeFormat.elapsed(it)}" },
                            refs?.averageS?.let { "AVG ${TimeFormat.elapsed(it)}" },
                        ).joinToString(" · ").ifEmpty { tx.firstPass }
                        // Mismo hueco ("segment") que el aviso de los 100 m: lo sustituye si sigue en pantalla.
                        // Varios a la vez: «▶ Puerto + Rampa» en lugar de que el segundo tape al primero.
                        val title = tx.alertStarted(recentStarts.joinToString(" + ") { it.second })
                        alert("segment", title, if (together) e.segment.name + " · " + detail else detail, R.color.kst_alert_bg, 6_000)
                    }
                }
                is EngineEvent.Split -> {
                    val label = tx.splitName(e.index + 1) + (e.segment.splits.getOrNull(e.index)?.name?.let { " $it" } ?: "")
                    Log.i(TAG, "Parcial $label de «${e.segment.name}» en ${TimeFormat.elapsed(e.elapsedS)}")
                    if (s.beeps) beep(Tones.SPLIT_TONES)
                    if (s.alerts) {
                        val detail = listOfNotNull(
                            e.deltaPrS?.let { "${TimeFormat.delta(it)} PR" },
                            e.deltaAverageS?.let { tx.vsAverage(TimeFormat.delta(it)) },
                        ).joinToString(" · ").ifEmpty { e.segment.name }
                        val color = when (Fields.tone(e.deltaPrS ?: e.deltaAverageS, s.colorThresholdS.toDouble())) {
                            Tone.BETTER -> R.color.kst_better
                            Tone.WORSE -> R.color.kst_worse
                            else -> R.color.kst_alert_bg
                        }
                        alert("split", "$label · ${TimeFormat.elapsed(e.elapsedS)}", detail, color, 6_000)
                    }
                }
                is EngineEvent.Completed -> {
                    if (!testSession) effortLog.write(e.effort)
                    val t = TimeFormat.elapsed(e.effort.elapsedS)
                    Log.i(TAG, "Completado «${e.segment.name}» en $t (PR nuevo=${e.isNewRecord})")
                    val vsPr = e.previousRecord?.let { "${TimeFormat.delta(e.effort.elapsedS - it.timeS)} PR" }
                    val vsAvg = e.previousAverageS?.let { tx.vsAverage(TimeFormat.delta(e.effort.elapsedS - it)) }
                    val newPr = e.isNewRecord && e.previousRecord != null
                    recentFinishes.removeAll { nowS - it.first > Limits.MERGE_S }
                    recentFinishes += nowS to FinishLine(e.segment.name, t, vsPr, vsAvg, newPr)
                    if (newPr && s.beeps) beep(Tones.PR_TONES)
                    if (!s.alerts) continue
                    if (recentFinishes.size > 1) {
                        // Varios terminan juntos: un aviso con todos los tiempos (★ = nuevo PR).
                        val all = recentFinishes.map { it.second }
                        alert("finish", all.joinToString(" · ") { "${if (it.newPr) "★ " else ""}${it.name} ${it.time}" },
                            all.mapNotNull { f -> f.vsPr?.let { "${f.name} $it" } }.joinToString(" · "),
                            if (all.any { it.newPr }) R.color.kst_better else R.color.kst_alert_bg, 10_000)
                    } else if (newPr) {
                        alert("finish", tx.alertNewPr(t), "${e.segment.name} · $vsPr", R.color.kst_better, 10_000)
                    } else {
                        alert("finish", tx.alertFinished(e.segment.name, t), listOfNotNull(vsPr, vsAvg).joinToString(" · "),
                            R.color.kst_alert_bg, 10_000)
                    }
                }
                is EngineEvent.Aborted -> {
                    if (!testSession) effortLog.write(e.effort)
                    Log.i(TAG, "Anulado «${e.segment.name}»: ${e.effort.abortReason}")
                    if (s.beeps) beep(Tones.ABORT_TONES)
                    if (s.alerts) {
                        alert("abort", tx.alertVoided(e.segment.name), tx.abortReason(e.effort.abortReason),
                            R.color.kst_worse, 8_000)
                    }
                }
            }
        }
    }

    private fun beep(tones: List<PlayBeepPattern.Tone>) {
        karoo.dispatch(PlayBeepPattern(tones))
    }

    private fun alert(kind: String, title: String, detail: String, bgColor: Int, dismissMs: Long) {
        karoo.dispatch(InRideAlert("skkst-$kind", R.drawable.ic_kst_alert, title, detail, dismissMs, bgColor, R.color.kst_text_on_color))
    }

    private object Limits {
        const val PRE_ALERT_M = 100.0
        const val PRE_ALERT_MIN_M = 40.0
        /** Inicios o finales con menos de esto entre ellos se avisan juntos. */
        const val MERGE_S = 8.0
    }

    private object Tones {
        val START_TONES = listOf(PlayBeepPattern.Tone(1760, 150))
        val PR_TONES = listOf(
            PlayBeepPattern.Tone(1319, 120), PlayBeepPattern.Tone(null, 40),
            PlayBeepPattern.Tone(1568, 120), PlayBeepPattern.Tone(null, 40),
            PlayBeepPattern.Tone(2093, 300),
        )
        val ABORT_TONES = listOf(PlayBeepPattern.Tone(440, 400))
        val SPLIT_TONES = listOf(PlayBeepPattern.Tone(1319, 90))
    }
}

data class RuntimeStatus(
    val packageSegments: Int,
    val packageRecords: Int,
    val packageGeneratedAt: String?,
    val records: Int,
    val pendingEfforts: Int,
)
