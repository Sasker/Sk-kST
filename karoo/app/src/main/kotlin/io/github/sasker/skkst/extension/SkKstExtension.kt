package io.github.sasker.skkst.extension

import android.util.Log
import io.github.sasker.skkst.BuildConfig
import io.github.sasker.skkst.extension.fields.TestDeltaField
import io.github.sasker.skkst.extension.fields.TestElapsedField
import io.hammerhead.karooext.KarooSystemService
import io.hammerhead.karooext.extension.KarooExtension

/**
 * Servicio de la extensión. El Karoo lo enlaza por sí mismo (no es un servicio en primer plano).
 * El id "skkst" debe coincidir con res/xml/extension_info.xml.
 */
class SkKstExtension : KarooExtension(EXTENSION_ID, BuildConfig.VERSION_NAME) {

    private val karooSystem by lazy { KarooSystemService(applicationContext) }

    override val types by lazy {
        listOf(
            TestElapsedField(karooSystem, EXTENSION_ID),
            TestDeltaField(karooSystem, EXTENSION_ID),
        )
    }

    override fun onCreate() {
        super.onCreate()
        // El callback se repite en cada reconexión del sistema: aquí no se lanzan suscripciones
        // (cada campo gestiona las suyas y se cancelan con su emitter).
        karooSystem.connect { connected ->
            Log.i(TAG, "KarooSystem conectado=$connected v${BuildConfig.VERSION_NAME}")
        }
    }

    override fun onDestroy() {
        karooSystem.disconnect()
        super.onDestroy()
    }

    companion object {
        const val EXTENSION_ID = "skkst"
    }
}
