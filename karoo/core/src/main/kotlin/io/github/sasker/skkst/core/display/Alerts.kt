package io.github.sasker.skkst.core.display

import io.github.sasker.skkst.core.TimeFormat
import io.github.sasker.skkst.core.model.AbortReason

/** Un aviso en ruta: título, segunda línea y color. */
data class AlertView(val title: String, val detail: String, val tone: Tone)

/** Un final para avisar; varios juntos si terminan a la vez (segmentos solapados). */
data class Finish(
    val name: String,
    val elapsedS: Double,
    /** Diferencia con el PR y la Media 6 de antes de esta pasada; null si no había. */
    val deltaPrS: Double?,
    val deltaAverageS: Double?,
    val newPr: Boolean,
)

/**
 * Textos y colores de los avisos en ruta. Cada color significa una sola cosa: azul información,
 * verde mejor, gris casi igual, rojo peor, dorado nuevo PR y morado anulado (ver docs/CAMPOS.md).
 *
 * El Karoo pinta el título pequeño, en una línea (unos 19 caracteres), y debajo dos líneas grandes de
 * unos 18: un dato por línea y el tiempo antes que el nombre, que se puede cortar.
 */
object Alerts {
    fun approach(name: String, distanceM: Double, prS: Double?, averageS: Double?, lang: Lang) = with(Texts.of(lang)) {
        AlertView(alertInMeters((distanceM / 10).toInt() * 10, name), refs(prS, averageS), Tone.INFO)
    }

    /** [names]: los que empiezan a la vez, el último es el de las referencias. */
    fun started(names: List<String>, prS: Double?, averageS: Double?, lang: Lang) = with(Texts.of(lang)) {
        val refs = refs(prS, averageS)
        AlertView(alertStarted(names.joinToString(" + ")), if (names.size > 1) "${names.last()}: $refs" else refs, Tone.INFO)
    }

    /** Parcial [label] ("P1"), con su [name] si tiene: el color compara con el PR (con la Media 6 si no hay PR). */
    fun split(label: String, name: String?, segment: String, elapsedS: Double, deltaPrS: Double?, deltaAverageS: Double?, thresholdS: Double, lang: Lang) =
        with(Texts.of(lang)) {
            val detail = listOfNotNull(deltaPrS?.let(::vsPr), deltaAverageS?.let { vsAverage(TimeFormat.delta(it)) })
            AlertView("$label · ${TimeFormat.elapsed(elapsedS)}" + (name?.let { " $it" } ?: ""), detail.joinToString("\n").ifEmpty { segment },
                Fields.tone(deltaPrS ?: deltaAverageS, thresholdS).orInfo())
        }

    /**
     * Final. Sin PR nuevo, el color compara con tu Media 6: frente al PR casi siempre sería "peor".
     * [saved]: la pasada se guarda (en modo pruebas, no).
     */
    fun finished(all: List<Finish>, thresholdS: Double, lang: Lang, saved: Boolean = true): AlertView = with(Texts.of(lang)) {
        val f = all.last()
        val t = TimeFormat.elapsed(f.elapsedS)
        if (all.size > 1) {
            // Varios a la vez: sin juicio conjunto (azul) salvo que haya un PR.
            return AlertView(
                if (all.any { it.newPr }) alertNewPrTitle else alertSeveral(all.size),
                all.joinToString("\n") { "${if (it.newPr) "★ " else ""}${TimeFormat.elapsed(it.elapsedS)} ${it.name}" },
                if (all.any { it.newPr }) Tone.HIGHLIGHT else Tone.INFO,
            )
        }
        if (f.newPr) return AlertView(alertNewPr(t), listOfNotNull(f.deltaPrS?.let(::vsPr), f.name).joinToString("\n"), Tone.HIGHLIGHT)
        val title = alertFinished(f.name, t)
        val avg = f.deltaAverageS
            ?: return AlertView(title, f.deltaPrS?.let(::vsPr) ?: if (saved) firstPassSaved else firstPass, Fields.tone(f.deltaPrS, thresholdS).orInfo())
        val tone = Fields.tone(avg, thresholdS)
        val verdict = when (tone) {
            Tone.BETTER -> betterThanAverage
            Tone.WORSE -> worseThanAverage
            else -> likeAverage
        }
        val detail = listOfNotNull("$verdict: ${vsAverage(TimeFormat.delta(avg))}", f.deltaPrS?.let(::vsPr))
        AlertView(title, detail.joinToString("\n"), tone)
    }

    fun voided(name: String, reason: AbortReason?, lang: Lang) = with(Texts.of(lang)) {
        AlertView(voided, "${abortReason(reason)}\n$name", Tone.VOID)
    }

    /** Un ejemplo de cada aviso, para verlos en el Karoo sin salir (variante Dev). */
    fun samples(lang: Lang): List<AlertView> {
        val n = "Alto del Pinar"
        fun split(e: Double, pr: Double, avg: Double) = split("P1", "Curvas del bosque", n, e, pr, avg, 5.0, lang)
        fun end(e: Double, pr: Double?, avg: Double?, newPr: Boolean = false) = finished(listOf(Finish(n, e, pr, avg, newPr)), 5.0, lang)
        return listOf(
            approach(n, 95.0, 811.0, 956.0, lang), started(listOf(n), 811.0, 956.0, lang),
            split(130.0, -8.0, -12.0), split(140.0, 2.0, -2.0), split(152.0, 14.0, 10.0),
            end(324.0, -7.0, -28.0, newPr = true), end(340.0, 9.0, -12.0), end(350.0, 19.0, -2.0), end(380.0, 49.0, 28.0),
            end(348.0, null, null),
            finished(listOf(Finish("Puerto", 2084.0, 46.0, 10.0, false), Finish("Rampa", 370.0, -5.0, -9.0, true)), 5.0, lang),
            voided(n, AbortReason.OFF_COURSE, lang),
        )
    }

    private fun UiText.refs(prS: Double?, averageS: Double?) = listOfNotNull(
        prS?.let { "PR ${TimeFormat.elapsed(it)}" }, averageS?.let { "AVG ${TimeFormat.elapsed(it)}" },
    ).joinToString("\n").ifEmpty { firstPass }

    private fun vsPr(s: Double) = "${TimeFormat.delta(s)} PR"
    private fun Tone.orInfo() = if (this == Tone.NONE) Tone.INFO else this
}
