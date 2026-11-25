package io.github.sasker.skkst

import android.app.Activity
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.os.Bundle
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.widget.AdapterView
import android.widget.ArrayAdapter
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.Spinner
import android.widget.Switch
import android.widget.TextView
import io.github.sasker.skkst.core.display.FieldId
import io.github.sasker.skkst.core.display.MultiId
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
        col.addView(section("Umbral de color, en segundos"))
        col.addView(note("Gris si la diferencia es menor; verde o rojo si es mayor."))
        col.addView(choices(Settings.THRESHOLD.map { "$it" }, Settings.THRESHOLD.indexOf(s.colorThresholdS)) { i ->
            store.update { it.copy(colorThresholdS = Settings.THRESHOLD[i]) }
        })
        col.addView(section("Referencia de proyección y fantasma"))
        col.addView(choices(listOf("PR", "Media 6"), if (s.reference == Reference.PR) 0 else 1) { i ->
            store.update { it.copy(reference = if (i == 0) Reference.PR else Reference.AVERAGE) }
        })
        col.addView(note("Se aplica a partir de la siguiente actividad."))
        col.addView(section("Mostrar el resultado tras terminar"))
        col.addView(choices(listOf("15 s", "30 s", "1 min", "2 min"), Settings.RESULT_HOLD.indexOf(s.resultHoldS)) { i ->
            store.update { it.copy(resultHoldS = Settings.RESULT_HOLD[i]) }
        })
        col.addView(section("Radio de aproximación"))
        col.addView(choices(listOf("500 m", "1 km", "2 km"), Settings.APPROACH.indexOf(s.approachRadiusM)) { i ->
            store.update { it.copy(approachRadiusM = Settings.APPROACH[i]) }
        })

        col.addView(section("Avisos"))
        col.addView(toggle("Pitidos (empezar, PR, anulado)", s.beeps) { v -> store.update { it.copy(beeps = v) } })
        col.addView(toggle("Avisos en pantalla", s.alerts) { v -> store.update { it.copy(alerts = v) } })
        col.addView(toggle("Inicios de segmento en el mapa", s.mapPois) { v -> store.update { it.copy(mapPois = v) } })

        col.addView(section("Pruebas"))
        col.addView(toggle("Modo pruebas (no guarda pasadas ni PR)", s.testMode) { v ->
            store.update { it.copy(testMode = v) }
            refreshStatus()
        })
        col.addView(note("Actívalo al reproducir rutas con karoo-ride-replay: a 2× los tiempos salen a la mitad. " +
            "Se aplica a partir de la siguiente actividad."))

        col.addView(section("Campos compuestos"))
        col.addView(note("Qué dato muestra cada casilla. La disposición (fila, columna, 2×2…) se adapta sola al hueco de la página."))
        for (m in MultiId.entries.filter { it.configurable }) {
            col.addView(text("kST ${m.title}", 14f, bold = true).apply { setPadding(0, (10 * dp).toInt(), 0, (2 * dp).toInt()) })
            store.current.slotsFor(m).forEachIndexed { i, current ->
                col.addView(slotPicker("Casilla ${i + 1}", current) { picked ->
                    store.update { s ->
                        val slots = s.slotsFor(m).toMutableList().also { it[i] = picked }
                        s.copy(slots = s.slots + (m.typeId to slots))
                    }
                })
            }
        }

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
        fun n(count: Int, one: String, many: String) = "$count ${if (count == 1) one else many}"
        val pkg = if (st.packageSegments > 0) {
            "${n(st.packageSegments, "segmento", "segmentos")} y ${n(st.packageRecords, "récord", "récords")} " +
                "(copiado el ${st.packageGeneratedAt?.take(16)?.replace('T', ' ')} UTC)"
        } else "sin segmentos: cópialos con «sk-kst karoo push»"
        status.text = buildString {
            appendLine(if (connected) "Conectado con el Karoo" else "Conectando con el Karoo…")
            if (store.current.testMode) appendLine("⚠ MODO PRUEBAS: las actividades no guardan pasadas ni PR")
            appendLine("Paquete del PC: $pkg")
            appendLine("Récords en el Karoo: ${st.records} (los del paquete se incorporan al empezar una actividad)")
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

    /** Fila de opciones como botones (sin círculo de radio: en 480 px de ancho no caben 6). */
    private fun choices(labels: List<String>, selected: Int, onPick: (Int) -> Unit): View {
        val row = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
        val buttons = ArrayList<TextView>()
        val normalText = TextView(this).textColors.defaultColor // color de texto del tema
        fun paint(sel: Int) = buttons.forEachIndexed { i, b ->
            val on = i == sel
            b.background = GradientDrawable().apply {
                cornerRadius = 8 * dp
                setColor(if (on) getColor(R.color.kst_accent) else 0x00000000)
                setStroke((1.5f * dp).toInt(), if (on) getColor(R.color.kst_accent) else 0xFF777777.toInt())
            }
            b.setTextColor(if (on) 0xFFFFFFFF.toInt() else normalText)
            b.typeface = if (on) Typeface.DEFAULT_BOLD else Typeface.DEFAULT
        }
        labels.forEachIndexed { i, label ->
            val b = TextView(this).apply {
                text = label
                textSize = 15f
                gravity = Gravity.CENTER
                maxLines = 1
                setPadding(0, (9 * dp).toInt(), 0, (9 * dp).toInt())
                setOnClickListener { paint(i); onPick(i) }
            }
            buttons += b
            row.addView(b, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f).apply {
                marginEnd = if (i < labels.size - 1) (6 * dp).toInt() else 0
            })
        }
        paint(selected)
        return row
    }

    /** Selector del dato de una casilla de un campo compuesto. */
    private fun slotPicker(label: String, current: FieldId, onPick: (FieldId) -> Unit): View {
        val row = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
        }
        row.addView(text(label, 14f), LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        val choices = MultiId.SLOT_CHOICES
        val spinner = Spinner(this).apply {
            adapter = ArrayAdapter(this@MainActivity, android.R.layout.simple_spinner_dropdown_item, choices.map(MultiId::choiceName))
            setSelection(choices.indexOf(current).coerceAtLeast(0))
            onItemSelectedListener = object : AdapterView.OnItemSelectedListener {
                override fun onItemSelected(parent: AdapterView<*>?, view: View?, pos: Int, id: Long) {
                    onPick(choices[pos]) // guardar el mismo valor no tiene efecto
                }
                override fun onNothingSelected(parent: AdapterView<*>?) = Unit
            }
        }
        row.addView(spinner, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1.4f))
        return row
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
