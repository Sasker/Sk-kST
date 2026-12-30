package io.github.sasker.skkst.settings

import android.content.Context
import android.content.SharedPreferences
import io.github.sasker.skkst.BuildConfig
import io.github.sasker.skkst.core.display.DisplaySettings
import io.github.sasker.skkst.core.display.Lang
import io.github.sasker.skkst.core.display.FieldId
import io.github.sasker.skkst.core.display.MultiId
import io.github.sasker.skkst.core.display.ZoomMode
import io.github.sasker.skkst.core.tracker.OverlapPriority
import io.github.sasker.skkst.core.tracker.Reference
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

/** Ajustes de Sk-kST (docs/CAMPOS.md → Ajustes). */
data class Settings(
    val refreshS: Int = 1,
    val colorThresholdS: Int = 5,
    val reference: Reference = Reference.PR,
    val resultHoldS: Int = 30,
    val approachRadiusM: Int = 250,
    val beeps: Boolean = true,
    val alerts: Boolean = true,
    val mapPois: Boolean = true,
    /** Qué segmento muestran los campos si hay varios activos a la vez. */
    val overlap: OverlapPriority = OverlapPriority.FIRST_TO_END,
    /** Reparto del campo Perfil zoom entre la zona próxima y el perfil entero. */
    val zoomMode: ZoomMode = ZoomMode.EVEN,
    /**
     * Modo pruebas (p. ej. con karoo-ride-replay a 2×): los campos funcionan igual, pero las pasadas
     * no se guardan como PR ni Media 6 ni se dejan en efforts/ para el PC. En la Dev viene activado:
     * es la variante para probar.
     */
    val testMode: Boolean = BuildConfig.TEST_TOOLS,
    /** Composición de los campos compuestos configurables (typeId → datos de cada casilla). */
    val slots: Map<String, List<FieldId>> = emptyMap(),
) {
    fun slotsFor(id: MultiId): List<FieldId> =
        if (id.configurable) slots[id.typeId]?.takeIf { it.size == id.slots } ?: id.defaults else id.defaults

    fun display(metric: Boolean) = DisplaySettings(
        colorThresholdS = colorThresholdS.toDouble(),
        reference = reference,
        resultHoldS = resultHoldS.toDouble(),
        approachRadiusM = approachRadiusM.toDouble(),
        metric = metric,
        lang = Lang.current(),
    )

    companion object {
        val REFRESH = listOf(1, 2, 3, 5)
        val THRESHOLD = listOf(2, 3, 5, 8, 10, 15)
        val RESULT_HOLD = listOf(15, 30, 60, 120)
        val APPROACH = listOf(125, 250, 500)
    }
}

/**
 * Almacén de ajustes en SharedPreferences (mismo proceso para la pantalla y la extensión).
 * Los valores fuera de rango se corrigen al leer: un fichero dañado nunca bloquea la extensión.
 */
class SettingsStore private constructor(context: Context) {
    private val prefs: SharedPreferences = context.getSharedPreferences("skkst_settings", Context.MODE_PRIVATE)
    private val _flow = MutableStateFlow(read())
    val flow: StateFlow<Settings> = _flow.asStateFlow()
    val current: Settings get() = _flow.value

    private val listener = SharedPreferences.OnSharedPreferenceChangeListener { _, _ -> _flow.value = read() }

    init {
        prefs.registerOnSharedPreferenceChangeListener(listener)
    }

    fun update(change: (Settings) -> Settings) {
        val s = change(current)
        if (s == current) return
        prefs.edit()
            .putInt("refresh_s", s.refreshS)
            .putInt("threshold_s", s.colorThresholdS)
            .putString("reference", s.reference.name)
            .putInt("result_hold_s", s.resultHoldS)
            .putInt("approach_m", s.approachRadiusM)
            .putBoolean("beeps", s.beeps)
            .putBoolean("alerts", s.alerts)
            .putBoolean("map_pois", s.mapPois)
            .putString("overlap", s.overlap.name)
            .putString("zoom_mode", s.zoomMode.name)
            .putBoolean(TEST_MODE_KEY, s.testMode)
            .apply {
                for (m in MultiId.entries.filter { it.configurable }) {
                    putString("slots_${m.typeId}", MultiId.format(s.slotsFor(m)))
                }
            }
            .apply()
        _flow.value = s
    }

    private fun read(): Settings = try {
        val d = Settings()
        Settings(
            refreshS = prefs.getInt("refresh_s", d.refreshS).takeIf { it in Settings.REFRESH } ?: d.refreshS,
            colorThresholdS = prefs.getInt("threshold_s", d.colorThresholdS).coerceIn(1, 30),
            reference = runCatching { Reference.valueOf(prefs.getString("reference", null)!!) }.getOrDefault(d.reference),
            resultHoldS = prefs.getInt("result_hold_s", d.resultHoldS).takeIf { it in Settings.RESULT_HOLD } ?: d.resultHoldS,
            approachRadiusM = prefs.getInt("approach_m", d.approachRadiusM).takeIf { it in Settings.APPROACH } ?: d.approachRadiusM,
            beeps = prefs.getBoolean("beeps", d.beeps),
            alerts = prefs.getBoolean("alerts", d.alerts),
            mapPois = prefs.getBoolean("map_pois", d.mapPois),
            overlap = runCatching { OverlapPriority.valueOf(prefs.getString("overlap", null)!!) }.getOrDefault(d.overlap),
            zoomMode = runCatching { ZoomMode.valueOf(prefs.getString("zoom_mode", null)!!) }.getOrDefault(d.zoomMode),
            // El modo pruebas solo existe en la variante Dev: la publicada nunca lo activa.
            testMode = BuildConfig.TEST_TOOLS && prefs.getBoolean(TEST_MODE_KEY, d.testMode),
            slots = MultiId.entries.filter { it.configurable }
                .associate { it.typeId to MultiId.parse(it, prefs.getString("slots_${it.typeId}", null)) },
        )
    } catch (e: ClassCastException) {
        Settings()
    }

    companion object {
        /** Clave nueva desde la dev.19: la anterior guardaba «no» aunque nadie lo hubiera elegido. */
        private const val TEST_MODE_KEY = "test_mode_on"

        @Volatile private var instance: SettingsStore? = null

        fun get(context: Context): SettingsStore =
            instance ?: synchronized(this) { instance ?: SettingsStore(context.applicationContext).also { instance = it } }
    }
}
