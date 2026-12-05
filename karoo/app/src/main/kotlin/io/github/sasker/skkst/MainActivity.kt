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
    private lateinit var wifiStatus: TextView
    private lateinit var pairCode: TextView
    private val handler = android.os.Handler(android.os.Looper.getMainLooper())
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
        col.addView(choices(listOf("PR", "AVG (Media 6)"), if (s.reference == Reference.PR) 0 else 1) { i ->
            store.update { it.copy(reference = if (i == 0) Reference.PR else Reference.AVERAGE) }
        })
        col.addView(note("Se aplica a partir de la siguiente actividad."))
        col.addView(section("Mostrar el resultado tras terminar"))
        col.addView(choices(listOf("15 s", "30 s", "1 min", "2 min"), Settings.RESULT_HOLD.indexOf(s.resultHoldS)) { i ->
            store.update { it.copy(resultHoldS = Settings.RESULT_HOLD[i]) }
        })
        col.addView(section("Radio de aproximación"))
        col.addView(choices(Settings.APPROACH.map { "$it m" }, Settings.APPROACH.indexOf(s.approachRadiusM)) { i ->
            store.update { it.copy(approachRadiusM = Settings.APPROACH[i]) }
        })

        col.addView(section("Avisos"))
        col.addView(toggle("Pitidos (empezar, PR, anulado)", s.beeps) { v -> store.update { it.copy(beeps = v) } })
        col.addView(toggle("Avisos en pantalla", s.alerts) { v -> store.update { it.copy(alerts = v) } })
        col.addView(toggle("Inicio y meta de los segmentos en el mapa", s.mapPois) { v -> store.update { it.copy(mapPois = v) } })

        if (BuildConfig.TEST_TOOLS) { // solo en la variante Dev
            col.addView(section("Pruebas"))
            col.addView(toggle("Modo pruebas (no guarda pasadas ni PR)", s.testMode) { v ->
                store.update { it.copy(testMode = v) }
                refreshStatus()
            })
            col.addView(note("Actívalo al reproducir rutas con karoo-ride-replay: a 2× los tiempos salen a la mitad. " +
                "Se aplica a partir de la siguiente actividad."))
        }

        col.addView(section("Campos compuestos"))
        col.addView(note("Elige qué dato va en cada casilla. Las posiciones son las de una fila completa; en media fila " +
            "la rejilla se reorganiza sola."))
        for (m in MultiId.entries.filter { it.configurable }) col.addView(compoundCard(m))

        col.addView(section("Sincronizar con el PC por WiFi"))
        col.addView(note("Con el Karoo y el PC en la misma WiFi, y sin actividad en curso, el PC sincroniza sin cable " +
            "(botón «Sincronizar con el Karoo» o «sk-kst karoo sync»). Hay que emparejarlos una vez."))
        wifiStatus = text("", 14f)
        col.addView(wifiStatus)
        col.addView(button("Permitir acceso a los archivos (FIT)") {
            // Android 12: el permiso «Acceso a todos los archivos» se concede en su propia pantalla.
            val pkgUri = android.net.Uri.parse("package:$packageName")
            val intent = android.content.Intent(android.provider.Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION, pkgUri)
            runCatching { startActivity(intent) }.onFailure {
                android.widget.Toast.makeText(this, "Este Karoo no muestra ese ajuste: concédelo por cable (ver el manual en github.com/Sasker/Sk-kST)",
                    android.widget.Toast.LENGTH_LONG).show()
            }
        })
        col.addView(button("Emparejar con un PC") {
            val w = io.github.sasker.skkst.extension.RuntimeHolder.runtime?.wifi
            if (w == null) {
                android.widget.Toast.makeText(this, "La extensión aún no está en marcha: reinicia el Karoo",
                    android.widget.Toast.LENGTH_LONG).show()
            } else {
                w.pairing.start()
                refreshWifi()
            }
        })
        pairCode = text("", 34f, bold = true).apply { gravity = android.view.Gravity.CENTER; visibility = View.GONE }
        col.addView(pairCode)
        col.addView(button("Olvidar los PC emparejados") {
            io.github.sasker.skkst.extension.RuntimeHolder.runtime?.wifi?.pairing?.forgetAll()
            refreshWifi()
        })

        col.addView(section("Segmentos"))
        col.addView(note("Desde el PC: «sk-kst karoo sync» (por WiFi o por cable) baja tus salidas, calcula PR y " +
            "Media 6 y deja aquí los mismos récords que en el PC. Manual: github.com/Sasker/Sk-kST"))

        setContentView(ScrollView(this).apply { addView(col) })

        karooSystem = KarooSystemService(applicationContext)
        karooSystem.connect { ok -> connected = ok; runOnUiThread { refreshStatus() } }
    }

    override fun onResume() {
        super.onResume()
        refreshStatus()
        handler.post(wifiTicker)
    }

    override fun onPause() {
        handler.removeCallbacks(wifiTicker)
        super.onPause()
    }

    // El código de emparejamiento caduca y el estado de la WiFi cambia: se repinta cada segundo.
    private val wifiTicker = object : Runnable {
        override fun run() { refreshWifi(); handler.postDelayed(this, 1000) }
    }

    private fun refreshWifi() {
        val w = io.github.sasker.skkst.extension.RuntimeHolder.runtime?.wifi
        if (w == null) {
            wifiStatus.text = "La extensión aún no está en marcha (se arranca sola; si no, reinicia el Karoo)."
            pairCode.visibility = View.GONE
            return
        }
        val ip = w.ipAddress()
        val n = w.pairing.pairedCount()
        wifiStatus.text = buildString {
            appendLine(when {
                !w.running -> "Parada: hay una actividad en curso"
                ip == null -> "Sin WiFi"
                else -> "Disponible en $ip:${w.port}"
            })
            appendLine("PC emparejados: $n")
            append("Acceso a los archivos (FIT): ${if (w.hasFitsAccess()) "permitido" else "NO permitido"}")
        }
        val code = w.pairing.activeCode()
        pairCode.visibility = if (code != null) View.VISIBLE else View.GONE
        pairCode.text = code?.let { "${it.take(3)} ${it.drop(3)}" } ?: ""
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

    private fun button(label: String, onClick: () -> Unit) = android.widget.Button(this).apply {
        text = label
        isAllCaps = false
        setOnClickListener { onClick() }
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

    /** Recuadro de un campo compuesto: título, disposición y sus casillas separadas por líneas. */
    private fun compoundCard(m: MultiId): View {
        val pad = (10 * dp).toInt()
        val card = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(pad, pad, pad, pad / 2)
            background = GradientDrawable().apply {
                cornerRadius = 10 * dp
                setColor(0x14FFFFFF)
                setStroke((1 * dp).toInt(), 0xFF777777.toInt())
            }
        }
        val rows = m.slots / m.wideCols
        card.addView(text("kST ${m.title}", 16f, bold = true))
        card.addView(note(if (m.withProgress) "Progreso del segmento arriba y ${m.slots} casillas debajo (${rows}×${m.wideCols})"
            else "${m.slots} casillas · ${rows}×${m.wideCols} en fila completa"))
        val names = slotNames(rows, m.wideCols)
        store.current.slotsFor(m).forEachIndexed { i, current ->
            card.addView(divider())
            card.addView(slotPicker(names[i], current) { picked ->
                store.update { s ->
                    val slots = s.slotsFor(m).toMutableList().also { it[i] = picked }
                    s.copy(slots = s.slots + (m.typeId to slots))
                }
            })
        }
        return LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(0, (12 * dp).toInt(), 0, 0)
            addView(card)
        }
    }

    /** Nombre de cada casilla según su posición en la rejilla de fila completa. */
    private fun slotNames(rows: Int, cols: Int): List<String> {
        val col = when (cols) {
            2 -> listOf("izquierda", "derecha")
            3 -> listOf("izquierda", "centro", "derecha")
            4 -> listOf("1.ª izquierda", "2.ª", "3.ª", "4.ª derecha")
            else -> (1..cols).map { "columna $it" }
        }
        val row = when (rows) {
            1 -> listOf("")
            2 -> listOf("Arriba", "Abajo")
            else -> (1..rows).map { "Fila $it" }
        }
        return row.flatMap { r -> col.map { c -> if (r.isEmpty()) c.replaceFirstChar { it.uppercase() } else "$r · $c" } }
    }

    private fun divider() = View(this).apply {
        setBackgroundColor(0x33FFFFFF)
        layoutParams = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, (1 * dp).toInt().coerceAtLeast(1))
            .apply { topMargin = (4 * dp).toInt(); bottomMargin = (4 * dp).toInt() }
    }

    /** Selector del dato de una casilla de un campo compuesto. */
    private fun slotPicker(label: String, current: FieldId, onPick: (FieldId) -> Unit): View {
        val row = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
        }
        row.addView(text(label, 14f).apply { alpha = 0.8f }, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        val choices = MultiId.SLOT_CHOICES
        val spinner = Spinner(this).apply {
            // Vista compacta para el valor elegido (cabe entero) y lista desplegable normal.
            adapter = object : ArrayAdapter<String>(this@MainActivity, android.R.layout.simple_spinner_item,
                choices.map(MultiId::choiceName)) {
                // El valor elegido a 14 sp y sin márgenes extra: "Proyección" cabe entero en 480 px.
                override fun getView(position: Int, convertView: View?, parent: ViewGroup): View =
                    (super.getView(position, convertView, parent) as TextView).apply {
                        textSize = 14f
                        setPadding(0, paddingTop, 0, paddingBottom)
                    }
            }.apply { setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item) }
            setSelection(choices.indexOf(current).coerceAtLeast(0))
            onItemSelectedListener = object : AdapterView.OnItemSelectedListener {
                override fun onItemSelected(parent: AdapterView<*>?, view: View?, pos: Int, id: Long) {
                    onPick(choices[pos]) // guardar el mismo valor no tiene efecto
                }
                override fun onNothingSelected(parent: AdapterView<*>?) = Unit
            }
        }
        row.addView(spinner, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1.5f))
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
