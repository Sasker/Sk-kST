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
import io.github.sasker.skkst.core.display.Lang
import io.github.sasker.skkst.core.display.Texts
import io.github.sasker.skkst.core.display.FieldId
import io.github.sasker.skkst.core.display.MultiId
import io.github.sasker.skkst.core.display.ZoomMode
import io.github.sasker.skkst.core.tracker.OverlapPriority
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
    private lateinit var setupCard: LinearLayout
    private lateinit var setupText: TextView
    private lateinit var setupGo: android.widget.Button
    private lateinit var scroll: ScrollView
    private var wifiSection: View? = null
    /** Segmentos del paquete del PC (de la última lectura del estado). */
    private var packageSegments = 0
    private val handler = android.os.Handler(android.os.Looper.getMainLooper())
    private var connected = false
    private val dp get() = resources.displayMetrics.density

    /** Textos de la pantalla en el idioma del Karoo (español o inglés). */
    private val isEn = Lang.current() == Lang.EN
    private fun tr(es: String, en: String) = if (isEn) en else es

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
        col.addView(text(tr("Versión ${BuildConfig.VERSION_NAME} (${BuildConfig.VERSION_CODE})", "Version ${BuildConfig.VERSION_NAME} (${BuildConfig.VERSION_CODE})"), 13f))
        // «Para empezar»: lo que falta (permiso, emparejar, segmentos). Desaparece cuando está todo.
        setupText = text("", 14f)
        setupGo = button(tr("Hacerlo ahora ↓", "Do it now ↓")) {
            wifiSection?.let { v -> scroll.smoothScrollTo(0, v.top) }
        }
        setupCard = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(pad, pad / 2, pad, pad / 2)
            background = GradientDrawable().apply {
                cornerRadius = 10 * dp
                setColor(0x22E8542F)
                setStroke((1 * dp).toInt(), 0xFFE8542F.toInt())
            }
            addView(text(tr("Para empezar", "Getting started"), 16f, bold = true))
            addView(setupText)
            addView(setupGo)
            visibility = View.GONE
        }
        col.addView(LinearLayout(this).apply {
            setPadding(0, pad / 2, 0, 0)
            addView(setupCard, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT))
        })
        status = text("", 14f).also { it.setPadding(0, pad / 2, 0, 0) }
        col.addView(status)

        col.addView(section(tr("Refresco de los campos", "Field refresh")))
        col.addView(choices(Settings.REFRESH.map { "$it s" }, Settings.REFRESH.indexOf(s.refreshS)) { i ->
            store.update { it.copy(refreshS = Settings.REFRESH[i]) }
        })
        col.addView(section(tr("Umbral de color, en segundos", "Colour threshold, in seconds")))
        col.addView(note(tr("Gris si la diferencia es menor; verde o rojo si es mayor.", "Grey if the gap is smaller; green or red if it is larger.")))
        col.addView(choices(Settings.THRESHOLD.map { "$it" }, Settings.THRESHOLD.indexOf(s.colorThresholdS)) { i ->
            store.update { it.copy(colorThresholdS = Settings.THRESHOLD[i]) }
        })
        col.addView(section(tr("Referencia de proyección y fantasma", "Projection and ghost reference")))
        col.addView(choices(listOf("PR", tr("AVG (Media 6)", "AVG (last 6)")), if (s.reference == Reference.PR) 0 else 1) { i ->
            store.update { it.copy(reference = if (i == 0) Reference.PR else Reference.AVERAGE) }
        })
        col.addView(note(tr("Se aplica a partir de la siguiente actividad.", "Applies from the next ride.")))
        col.addView(section(tr("Segmentos solapados", "Overlapping segments")))
        col.addView(note(tr("Dentro de dos a la vez, cuál muestran los campos (se cronometran los dos):\n" +
            "· Meta: el que antes termina\n· Largo: el más largo\n· Inicio: el que empezó antes",
            "Inside two at once, which one the fields show (both are timed):\n" +
            "· Finish: the first to finish\n· Longest: the longest one\n· Start: the first started")))
        col.addView(choices(listOf(tr("Meta", "Finish"), tr("Largo", "Longest"), tr("Inicio", "Start")),
            OverlapPriority.entries.indexOf(s.overlap)) { i ->
            store.update { it.copy(overlap = OverlapPriority.entries[i]) }
        })
        col.addView(note(tr("Se aplica a partir de la siguiente actividad.", "Applies from the next ride.")))
        col.addView(section(tr("Campo Perfil zoom", "Profile zoom field")))
        col.addView(note(tr("Segundos de zoom y de perfil entero. «Siempre»: solo zoom.",
            "Seconds of zoom and of whole profile. “Always”: zoom only.")))
        col.addView(choices(ZoomMode.entries.map { if (it.fullS == 0) tr("Siempre", "Always") else "${it.zoomS} / ${it.fullS} s" },
            ZoomMode.entries.indexOf(s.zoomMode)) { i ->
            store.update { it.copy(zoomMode = ZoomMode.entries[i]) }
        })
        col.addView(section(tr("Mostrar el resultado tras terminar", "Show the result after finishing")))
        col.addView(choices(listOf("15 s", "30 s", "1 min", "2 min"), Settings.RESULT_HOLD.indexOf(s.resultHoldS)) { i ->
            store.update { it.copy(resultHoldS = Settings.RESULT_HOLD[i]) }
        })
        col.addView(section(tr("Radio de aproximación", "Approach radius")))
        col.addView(choices(Settings.APPROACH.map { "$it m" }, Settings.APPROACH.indexOf(s.approachRadiusM)) { i ->
            store.update { it.copy(approachRadiusM = Settings.APPROACH[i]) }
        })

        col.addView(section(tr("Avisos", "Alerts")))
        col.addView(toggle(tr("Pitidos (empezar, parcial, final, PR, anulado)", "Beeps (start, split, finish, PR, voided)"), s.beeps) { v -> store.update { it.copy(beeps = v) } })
        col.addView(toggle(tr("Avisos en pantalla", "On-screen alerts"), s.alerts) { v -> store.update { it.copy(alerts = v) } })
        col.addView(toggle(tr("Inicio y meta de los segmentos en el mapa", "Segment start and finish on the map"), s.mapPois) { v -> store.update { it.copy(mapPois = v) } })

        if (BuildConfig.TEST_TOOLS) { // solo en la variante Dev
            col.addView(section(tr("Pruebas", "Testing")))
            col.addView(toggle(tr("Modo pruebas (no guarda pasadas ni PR)", "Test mode (does not save efforts or PRs)"), s.testMode) { v ->
                store.update { it.copy(testMode = v) }
                refreshStatus()
            })
            col.addView(note(tr("Viene activado en la Dev, para reproducir rutas con karoo-ride-replay. El PC no importa las salidas " +
                "hechas así: desactívalo si vas a guardar una salida real con la Dev. " +
                "Se aplica a partir de la siguiente actividad.",
                "On by default in the Dev variant, for replaying rides with karoo-ride-replay. The PC does not import " +
                "rides made this way: turn it off to keep a real ride made with Dev. Applies from the next ride.")))
            col.addView(button(tr("Ver los avisos de ejemplo", "Show sample alerts")) {
                io.github.sasker.skkst.extension.RuntimeHolder.runtime?.showSampleAlerts()
            })
            col.addView(note(tr("Pulsa y vuelve a la pantalla de la salida: en 8 s empiezan a salir, uno tras otro.",
                "Press it and go back to the ride screen: they start in 8 s, one after another.")))
        }

        col.addView(section(tr("Campos compuestos", "Composite fields")))
        col.addView(note(tr("Elige qué dato va en cada casilla. Las posiciones son las de una fila completa; en media fila " +
            "la rejilla se reorganiza sola.",
            "Choose the value for each cell. Positions are those of a full row; on half a row " +
            "the grid rearranges itself.")))
        col.addView(note(tr("Puedes mezclar datos del segmento (tiempo, Δ PR…) con los de la salida (pulso, desnivel, " +
            "velocidad, ascenso, temperatura y marcha).",
            "You can mix segment values (time, Δ PR…) with ride values (heart rate, grade, speed, ascent, " +
            "temperature and gear).")))
        for (m in MultiId.entries.filter { it.configurable }) col.addView(compoundCard(m))

        col.addView(section(tr("Sincronizar con el PC por WiFi", "Sync with the PC over WiFi")).also { wifiSection = it })
        col.addView(note(tr("Con el Karoo y el PC en la misma WiFi, y sin actividad en curso, el PC sincroniza sin cable " +
            "(botón «Sincronizar con el Karoo» o «sk-kst karoo sync»). Hay que emparejarlos una vez.",
            "With the Karoo and the PC on the same WiFi and no ride in progress, the PC syncs without a cable " +
            "(“Sync with the Karoo” button or “sk-kst karoo sync”). Pair them once.")))
        wifiStatus = text("", 14f)
        col.addView(wifiStatus)
        col.addView(button(tr("Permitir acceso a los archivos (FIT)", "Allow file access (FIT)")) {
            // Android 12: el permiso «Acceso a todos los archivos» se concede en su propia pantalla.
            val pkgUri = android.net.Uri.parse("package:$packageName")
            val intent = android.content.Intent(android.provider.Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION, pkgUri)
            runCatching { startActivity(intent) }.onFailure {
                android.widget.Toast.makeText(this, tr("Este Karoo no muestra ese ajuste: concédelo por cable (ver el manual en github.com/Sasker/Sk-kST)", "This Karoo does not show that setting: grant it over USB (see the manual at github.com/Sasker/Sk-kST)"),
                    android.widget.Toast.LENGTH_LONG).show()
            }
        })
        col.addView(button(tr("Emparejar con un PC", "Pair with a PC")) {
            val w = io.github.sasker.skkst.extension.RuntimeHolder.runtime?.wifi
            if (w == null) {
                android.widget.Toast.makeText(this, tr("La extensión aún no está en marcha: reinicia el Karoo", "The extension is not running yet: restart the Karoo"),
                    android.widget.Toast.LENGTH_LONG).show()
            } else {
                w.pairing.start()
                refreshWifi()
            }
        })
        pairCode = text("", 34f, bold = true).apply { gravity = android.view.Gravity.CENTER; visibility = View.GONE }
        col.addView(pairCode)
        col.addView(button(tr("Olvidar los PC emparejados", "Forget paired PCs")) {
            io.github.sasker.skkst.extension.RuntimeHolder.runtime?.wifi?.pairing?.forgetAll()
            refreshWifi()
        })

        col.addView(section(tr("Segmentos", "Segments")))
        col.addView(note(tr("Desde el PC: «sk-kst karoo sync» (por WiFi o por cable) baja tus salidas, calcula PR y " +
            "Media 6 y deja aquí los mismos récords que en el PC. Manual: github.com/Sasker/Sk-kST",
            "From the PC: “sk-kst karoo sync” (over WiFi or USB) downloads your rides, computes PRs and " +
            "averages and leaves the same records here as on the PC. Manual: github.com/Sasker/Sk-kST")))

        scroll = ScrollView(this).apply { addView(col) }
        setContentView(scroll)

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
            wifiStatus.text = tr("La extensión aún no está en marcha (se arranca sola; si no, reinicia el Karoo).", "The extension is not running yet (it starts by itself; if not, restart the Karoo).")
            pairCode.visibility = View.GONE
            return
        }
        val ip = w.ipAddress()
        val n = w.pairing.pairedCount()
        wifiStatus.text = buildString {
            appendLine(when {
                !w.running -> tr("Parada: hay una actividad en curso", "Stopped: a ride is in progress")
                ip == null -> tr("Sin WiFi", "No WiFi")
                else -> tr("Disponible en $ip:${w.port}", "Available at $ip:${w.port}")
            })
            appendLine(tr("PC emparejados: $n", "Paired PCs: $n"))
            append(tr("Acceso a los archivos (FIT): ", "File access (FIT): ") + if (w.hasFitsAccess()) tr("permitido", "allowed") else tr("NO permitido", "NOT allowed"))
        }
        val code = w.pairing.activeCode()
        pairCode.visibility = if (code != null) View.VISIBLE else View.GONE
        pairCode.text = code?.let { "${it.take(3)} ${it.drop(3)}" } ?: ""
        refreshSetup(w.hasFitsAccess(), n > 0)
    }

    /** La lista «Para empezar»: cada paso con ✔ o con lo que hay que hacer; oculta si no falta nada. */
    private fun refreshSetup(files: Boolean, paired: Boolean) {
        val segments = packageSegments > 0
        if (files && paired && segments) {
            setupCard.visibility = View.GONE
            return
        }
        setupText.text = buildString {
            appendLine(if (files) tr("✔ Acceso a los archivos permitido", "✔ File access allowed")
                else tr("1. Permite el acceso a los archivos: así el PC lee tus salidas por WiFi",
                    "1. Allow file access: so the PC can read your rides over WiFi"))
            appendLine(if (paired) tr("✔ Emparejado con un PC", "✔ Paired with a PC")
                else tr("2. Empareja con el PC: «Emparejar con un PC» y escribe el código en el programa del PC (pestaña «Exportar al Karoo»)",
                    "2. Pair with the PC: “Pair with a PC” and type the code in the PC program (“Export to Karoo” tab)"))
            append(if (segments) tr("✔ Segmentos del PC: $packageSegments", "✔ Segments from the PC: $packageSegments")
                else tr("3. Crea segmentos en el programa del PC y pulsa «⇅ Sincronizar con el Karoo»",
                    "3. Create segments in the PC program and press “⇅ Sync with the Karoo”"))
        }
        setupGo.visibility = if (files && paired) View.GONE else View.VISIBLE
        setupCard.visibility = View.VISIBLE
    }

    override fun onDestroy() {
        karooSystem.disconnect()
        super.onDestroy()
    }

    private fun refreshStatus() {
        val st = SegmentRuntime.readStatus(this)
        packageSegments = st.packageSegments
        fun n(count: Int, one: String, many: String) = "$count ${if (count == 1) one else many}"
        val pkg = if (st.packageSegments > 0) {
            val at = st.packageGeneratedAt?.take(16)?.replace('T', ' ')
            tr("${n(st.packageSegments, "segmento", "segmentos")} y ${n(st.packageRecords, "récord", "récords")} (copiado el $at UTC)",
                "${n(st.packageSegments, "segment", "segments")} and ${n(st.packageRecords, "record", "records")} (copied $at UTC)")
        } else tr("sin segmentos todavía: sincroniza desde el PC", "no segments yet: sync from the PC")
        status.text = buildString {
            appendLine(if (connected) tr("Conectado con el Karoo", "Connected to the Karoo") else tr("Conectando con el Karoo…", "Connecting to the Karoo…"))
            if (store.current.testMode) appendLine(tr("⚠ MODO PRUEBAS: las actividades no guardan pasadas ni PR", "⚠ TEST MODE: rides do not save efforts or PRs"))
            appendLine(tr("Paquete del PC: $pkg", "PC package: $pkg"))
            appendLine(tr("Récords en el Karoo: ${st.records} (los del paquete se incorporan al empezar una actividad)", "Records on the Karoo: ${st.records} (package records are merged when a ride starts)"))
            append(tr("Pasadas pendientes de recoger: ${st.pendingEfforts}", "Efforts waiting to be collected: ${st.pendingEfforts}"))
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
        card.addView(text("kST ${Texts.of(Lang.current()).title(m)}", 16f, bold = true))
        card.addView(note(if (m.withProgress) tr("Progreso del segmento arriba y ${m.slots} casillas debajo (${rows}×${m.wideCols})", "Segment progress on top and ${m.slots} cells below (${rows}×${m.wideCols})")
            else tr("${m.slots} casillas · ${rows}×${m.wideCols} en fila completa", "${m.slots} cells · ${rows}×${m.wideCols} on a full row")))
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
            2 -> listOf(tr("izquierda", "left"), tr("derecha", "right"))
            3 -> listOf(tr("izquierda", "left"), tr("centro", "centre"), tr("derecha", "right"))
            4 -> listOf(tr("1.ª izquierda", "1st left"), tr("2.ª", "2nd"), tr("3.ª", "3rd"), tr("4.ª derecha", "4th right"))
            else -> (1..cols).map { tr("columna $it", "column $it") }
        }
        val row = when (rows) {
            1 -> listOf("")
            2 -> listOf(tr("Arriba", "Top"), tr("Abajo", "Bottom"))
            else -> (1..rows).map { tr("Fila $it", "Row $it") }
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
                choices.map { MultiId.choiceName(it, Lang.current()) }) {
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
