package io.github.sasker.skkst

import android.app.Activity
import android.os.Bundle
import android.view.Gravity
import android.widget.LinearLayout
import android.widget.TextView
import io.hammerhead.karooext.KarooSystemService

/**
 * Pantalla de la app (hay que abrirla una vez tras instalar). De momento solo informa del estado;
 * en la fase 3 será la pantalla de ajustes (frecuencia de refresco, umbral de colores, etc.).
 */
class MainActivity : Activity() {

    private lateinit var karooSystem: KarooSystemService
    private lateinit var status: TextView

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val pad = (16 * resources.displayMetrics.density).toInt()
        status = TextView(this).apply { textSize = 15f }
        setContentView(LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER_HORIZONTAL
            setPadding(pad, pad, pad, pad)
            addView(TextView(context).apply {
                text = getString(R.string.main_title)
                textSize = 20f
            })
            addView(TextView(context).apply {
                text = "Versión ${BuildConfig.VERSION_NAME} (${BuildConfig.VERSION_CODE})"
                textSize = 14f
            })
            addView(status)
        })
        status.text = "Conectando con el Karoo…"
        karooSystem = KarooSystemService(applicationContext)
        karooSystem.connect { connected ->
            runOnUiThread {
                status.text = if (connected) {
                    "Conectado (karoo-ext ${karooSystem.libVersion}).\n\n" +
                        "Añade los campos «kST prueba tiempo» y «kST prueba delta» a una página de datos " +
                        "y empieza a grabar para verlos funcionar."
                } else {
                    "Sin conexión con el sistema del Karoo."
                }
            }
        }
    }

    override fun onDestroy() {
        karooSystem.disconnect()
        super.onDestroy()
    }
}
