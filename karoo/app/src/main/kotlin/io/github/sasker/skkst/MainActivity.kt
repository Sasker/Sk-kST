package io.github.sasker.skkst

import android.app.Activity
import android.graphics.Typeface
import android.os.Bundle
import android.view.View
import android.view.ViewGroup
import android.widget.LinearLayout
import android.widget.RadioButton
import android.widget.RadioGroup
import android.widget.ScrollView
import android.widget.Switch
import android.widget.TextView
import io.github.sasker.skkst.core.tracker.Reference
import io.github.sasker.skkst.runtime.SegmentRuntime
import io.github.sasker.skkst.settings.Settings
import io.github.sasker.skkst.settings.SettingsStore
import io.hammerhead.karooext.KarooSystemService

/**
 * Pantalla de la app en el Karoo (hay que abrirla una vez tras instalar): estado del paquete de
 * segmentos y ajustes de los campos (docs/CAMPOS.md → Ajustes).
 */
class MainActivity : Activity() {

    private lateinit var karooSystem: KarooSystemService
    private lateinit var store: SettingsStore
    private lateinit var status: TextView
    private var connected = false
    private val dp get() = resources.displayMetrics.density

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        store = SettingsStore.get(this)
        val s = store.current
        val pad = (14 * dp).toInt()

        val col = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(pad, pad, pad, pad * 2)
        }
        col.addView(text(getString(R.string.main_title), 20f, bold = true))
        col.addView(text("Versión ${BuildConfig.VERSION_NAME} (${BuildConfig.VERSION_CODE})", 13f))
        status = text("", 14f).also { it.setPadding(0, pad / 2, 0, 0) }
        col.addView(status)

        col.addView(section("Refresco de los campos"))
        col.addView(choices(Settings.REFRESH.map { "$it s" }, Settings.REFRESH.indexOf(s.refreshS)) { i ->
            store.update { it.copy(refreshS = Settings.REFRESH[i]) }
        })
        col.addView(section("Umbral de color (gris si la diferencia es menor)"))
        col.addView(choices(Settings.THRESHOLD.map { "$it s" }, Settings.THRESHOLD.indexOf(s.colorThresholdS)) { i ->
            store.update { it.copy(colorThresholdS = Settings.THRESHOLD[i]) }
        })
        col.addView(section("Referencia de proyección y fantasma"))
        col.addView(choices(listOf("PR", "Media 6"), if (s.reference == Reference.PR) 0 else 1) { i ->
            store.update { it.copy(reference = if (i == 0) Reference.PR else Reference.AVERAGE) }
        })
        col.addView(note("Se aplica a partir de la siguiente actividad."))
        col.addView(section("Mostrar el resultado tras terminar"))
        col.addView(choices(Settings.RESULT_HOLD.map { "$it s" }, Settings.RESULT_HOLD.indexOf(s.resultHoldS)) { i ->
            store.update { it.copy(resultHoldS = Settings.RESULT_HOLD[i]) }
        })
        col.addView(section("Radio de aproximación"))
        col.addView(choices(listOf("0,5 km", "1 km", "2 km"), Settings.APPROACH.indexOf(s.approachRadiusM)) { i ->
            store.update { it.copy(approachRadiusM = Settings.APPROACH[i]) }
        })

        col.addView(section("Avisos"))
        col.addView(toggle("Pitidos (empezar, PR, anulado)", s.beeps) { v -> store.update { it.copy(beeps = v) } })
        col.addView(toggle("Avisos en pantalla", s.alerts) { v -> store.update { it.copy(alerts = v) } })
        col.addView(toggle("Inicios de segmento en el mapa", s.mapPois) { v -> store.update { it.copy(mapPois = v) } })

        col.addView(section("Segmentos"))
        col.addView(note("Desde el PC: «sk-kst karoo push» copia tus segmentos y récords; «sk-kst karoo pull» " +
            "recoge las pasadas registradas aquí. Más detalles en el MANUAL."))

        setContentView(ScrollView(this).apply { addView(col) })

        karooSystem = KarooSystemService(applicationContext)
        karooSystem.connect { ok -> connected = ok; runOnUiThread { refreshStatus() } }
    }

    override fun onResume() {
        super.onResume()
        refreshStatus()
    }

    override fun onDestroy() {
        karooSystem.disconnect()
        super.onDestroy()
    }

    private fun refreshStatus() {
        val st = SegmentRuntime.readStatus(this)
        val pkg = if (st.packageSegments > 0) {
            "${st.packageSegments} segmentos (paquete del ${st.packageGeneratedAt?.take(16)?.replace('T', ' ')} UTC)"
        } else "sin segmentos: cópialos con «sk-kst karoo push»"
        status.text = buildString {
            appendLine(if (connected) "Conectado con el Karoo" else "Conectando con el Karoo…")
            appendLine("Paquete: $pkg")
            appendLine("Récords guardados: ${st.records}")
            append("Pasadas pendientes de recoger: ${st.pendingEfforts}")
        }
    }

    // --- piezas de interfaz -----------------------------------------------------------------

    private fun text(t: String, size: Float, bold: Boolean = false) = TextView(this).apply {
        text = t
        textSize = size
        if (bold) typeface = Typeface.DEFAULT_BOLD
    }

    private fun section(t: String) = text(t, 15f, bold = true).apply { setPadding(0, (18 * dp).toInt(), 0, (4 * dp).toInt()) }

    private fun note(t: String) = text(t, 13f).apply { alpha = 0.75f }

    private fun choices(labels: List<String>, selected: Int, onPick: (Int) -> Unit): View {
        val group = RadioGroup(this).apply { orientation = RadioGroup.HORIZONTAL }
        labels.forEachIndexed { i, label ->
            group.addView(RadioButton(this).apply {
                id = View.generateViewId()
                text = label
                textSize = 15f
                isChecked = i == selected
                setOnClickListener { onPick(i) }
            }, RadioGroup.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        }
        return group
    }

    @Suppress("UseSwitchCompatOrMaterialCode")
    private fun toggle(label: String, value: Boolean, onChange: (Boolean) -> Unit) = Switch(this).apply {
        text = label
        textSize = 15f
        isChecked = value
        setPadding(0, (6 * dp).toInt(), 0, (6 * dp).toInt())
        setOnCheckedChangeListener { _, v -> onChange(v) }
    }
}
