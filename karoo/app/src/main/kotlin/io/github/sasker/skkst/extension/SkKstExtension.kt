package io.github.sasker.skkst.extension

import io.github.sasker.skkst.core.display.Lang
import io.github.sasker.skkst.core.display.Texts
import android.util.Log
import io.github.sasker.skkst.BuildConfig
import io.github.sasker.skkst.core.display.FieldId
import io.github.sasker.skkst.core.display.MultiId
import io.github.sasker.skkst.extension.fields.ProgressField
import io.github.sasker.skkst.extension.fields.KstField
import io.github.sasker.skkst.extension.fields.ProfileField
import io.github.sasker.skkst.extension.fields.ProfileZoomField
import io.github.sasker.skkst.runtime.SegmentRuntime
import io.hammerhead.karooext.KarooSystemService
import io.hammerhead.karooext.extension.KarooExtension
import io.hammerhead.karooext.internal.Emitter
import io.hammerhead.karooext.models.HideSymbols
import io.hammerhead.karooext.models.MapEffect
import io.hammerhead.karooext.models.ShowSymbols
import io.hammerhead.karooext.models.Symbol
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.launch

/**
 * Servicio de la extensión. El Karoo lo enlaza por sí mismo (no es un servicio en primer plano).
 * El id ("skkst", o "skkstdev" en la variante Dev) y los typeId deben coincidir con res/xml/extension_info.xml.
 */
class SkKstExtension : KarooExtension(EXTENSION_ID, BuildConfig.VERSION_NAME) {

    private val karooSystem by lazy { KarooSystemService(applicationContext) }
    private val runtime by lazy { SegmentRuntime(applicationContext, karooSystem).also { RuntimeHolder.runtime = it } }

    override val types by lazy {
        FieldId.entries.map { KstField.single(runtime, karooSystem, EXTENSION_ID, it) } +
            MultiId.entries.map { KstField.multi(runtime, karooSystem, EXTENSION_ID, it) } +
            ProgressField(runtime, karooSystem, EXTENSION_ID) +
            ProfileField(runtime, karooSystem, EXTENSION_ID) +
            ProfileZoomField(runtime, karooSystem, EXTENSION_ID)
    }

    override fun onCreate() {
        super.onCreate()
        // El callback se repite en cada reconexión: no se lanzan suscripciones aquí (los Flows de
        // karoo-ext persisten entre reconexiones y se cancelan con su ámbito).
        karooSystem.connect { connected -> Log.i(TAG, "KarooSystem conectado=$connected v${BuildConfig.VERSION_NAME}") }
        runtime.start()
    }

    /** POI en el mapa: inicio y meta de cada segmento cargado alrededor (celda actual y vecinas). */
    override fun startMap(emitter: Emitter<MapEffect>) {
        val scope = CoroutineScope(Dispatchers.Default + SupervisorJob())
        emitter.setCancellable { scope.cancel() }
        scope.launch {
            var shown = emptyList<String>()
            combine(runtime.segmentsNearby, runtime.settings) { segs, s -> if (s.mapPois) segs else emptyList() }
                .distinctUntilChanged()
                .collect { segs ->
                    if (shown.isNotEmpty()) emitter.safeNext(HideSymbols(shown))
                    val symbols = segs.flatMap { seg ->
                        listOf(
                            Symbol.POI(
                                id = "skkst-${seg.id}",
                                lat = seg.start.lat,
                                lng = seg.start.lon,
                                type = Symbol.POI.Types.CONTROL,
                                name = "kST ${Texts.of(Lang.current()).poiStart} · ${seg.name}",
                            ),
                            Symbol.POI(
                                id = "skkst-${seg.id}-end",
                                lat = seg.end.lat,
                                lng = seg.end.lon,
                                type = Symbol.POI.Types.GENERIC,
                                name = "kST ${Texts.of(Lang.current()).poiFinish} · ${seg.name}",
                            ),
                        )
                    }
                    if (symbols.isNotEmpty()) emitter.safeNext(ShowSymbols(symbols))
                    shown = symbols.map { it.id }
                }
        }
    }

    override fun onDestroy() {
        runtime.stop()
        karooSystem.disconnect()
        super.onDestroy()
    }

    companion object {
        val EXTENSION_ID: String = BuildConfig.EXTENSION_ID
    }
}

/** Acceso al runtime desde la pantalla de la app (mismo proceso). */
object RuntimeHolder {
    @Volatile var runtime: SegmentRuntime? = null
}
