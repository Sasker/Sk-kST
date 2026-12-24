package io.github.sasker.skkst.core.display

import io.github.sasker.skkst.core.model.AbortReason

/** Idioma de los textos del Karoo: español si el sistema está en español; si no, inglés. */
enum class Lang {
    ES, EN;

    companion object {
        /** Desde un código de idioma ("es", "es-ES", "en", "fr"…). */
        fun of(code: String?): Lang = if (code?.lowercase()?.startsWith("es") == true) ES else EN

        /** El idioma del sistema (en el Karoo, el que eligió el usuario). */
        fun current(): Lang = of(java.util.Locale.getDefault().language)
    }
}

/** Todos los textos que pinta el motor de presentación (campos, cabeceras, avisos en ruta). */
class UiText(
    val lang: Lang,
    private val labels: Map<FieldId, String>,
    private val shorts: Map<FieldId, String>,
    private val multiTitles: Map<MultiId, String>,
    private val choices: Map<FieldId, String>,
    /** Separador decimal de las distancias ("0,25" / "0.25"). */
    val decimalSep: Char,
    val atStart: String,
    val noPr: String,
    val before: (String) -> String,
    val noData: String,
    val passes: (Int) -> String,
    val noActivity: String,
    val nextAt: (String) -> String,
    val noSegmentsNear: String,
    val inDistance: (String) -> String,
    val backOnCourse: String,
    val voided: String,
    val newPr: (String) -> String,
    val headerSegment: String,
    val headerNext: String,
    val headerAt: (String) -> String,
    val headerProgress: (Int) -> String,
    val headerResult: String,
    val leftWithGain: (String, Int) -> String,
    val abortReason: (AbortReason?) -> String,
    // Avisos en ruta (InRideAlert).
    val firstPass: String,
    val alertInMeters: (Int, String) -> String,
    val alertStarted: (String) -> String,
    val alertNewPr: (String) -> String,
    val alertFinished: (String, String) -> String,
    val alertNewPrTitle: String,
    val alertSeveral: (Int) -> String,
    val vsAverage: (String) -> String,
    val firstPassSaved: String,
    val betterThanAverage: String,
    val likeAverage: String,
    val worseThanAverage: String,
    // Perfil y mapa.
    val noSegment: String,
    val poiStart: String,
    val poiFinish: String,
    // Parciales.
    val splitHeader: (Int, String) -> String,
    val toSplit: (Int) -> String,
    val splitIn: (Int, String) -> String,
    val finishIn: (String) -> String,
    val noSplits: String,
    val splitsCount: (Int) -> String,
    val splitName: (Int) -> String,
) {
    fun label(id: FieldId) = labels.getValue(id)
    fun short(id: FieldId) = shorts.getValue(id)
    fun title(m: MultiId) = multiTitles.getValue(m)
    fun choiceName(id: FieldId) = choices.getValue(id)
}

object Texts {
    val ES = UiText(
        lang = Lang.ES,
        labels = mapOf(
            FieldId.SEGMENT to "SEGMENTO", FieldId.TIME to "TIEMPO", FieldId.PR to "PR", FieldId.DELTA_PR to "Δ PR",
            FieldId.PROJECTION to "PROYECCIÓN", FieldId.REMAINING to "RESTANTE", FieldId.AVERAGE to "MEDIA 6",
            FieldId.DELTA_AVERAGE to "Δ MEDIA 6", FieldId.SPLIT to "PARCIAL",
            FieldId.HEART_RATE to "PULSO", FieldId.GRADE to "DESNIVEL", FieldId.SPEED to "VELOCIDAD", FieldId.ASCENT to "ASCENSO", FieldId.TEMPERATURE to "TEMPERATURA", FieldId.GEAR to "MARCHA",
        ),
        shorts = mapOf(
            FieldId.SEGMENT to "SEGMENTO", FieldId.TIME to "TIEMPO", FieldId.PR to "PR", FieldId.DELTA_PR to "Δ PR",
            FieldId.PROJECTION to "PROY.", FieldId.REMAINING to "RESTA", FieldId.AVERAGE to "AVG",
            FieldId.DELTA_AVERAGE to "Δ AVG", FieldId.SPLIT to "PARC.",
            FieldId.HEART_RATE to "PULSO", FieldId.GRADE to "DESN.", FieldId.SPEED to "VEL.", FieldId.ASCENT to "ASC.", FieldId.TEMPERATURE to "TEMP.", FieldId.GEAR to "MARCHA",
        ),
        multiTitles = mapOf(
            MultiId.PR_AVERAGE to "PR | AVG", MultiId.DELTAS to "Δ PR | Δ AVG", MultiId.TRIPLE to "Triple",
            MultiId.HUD to "HUD", MultiId.HUD_REFS to "HUD referencias", MultiId.PANEL to "Panel",
            MultiId.FREE3 to "Libre 3", MultiId.FREE4 to "Libre 4", MultiId.FREE6 to "Libre 6",
            MultiId.SEGMENT_HUD3 to "Segmento + HUD3", MultiId.SEGMENT_HUD4 to "Segmento + HUD4", MultiId.SEGMENT_PANEL to "Segmento + HUD6",
        ),
        choices = mapOf(
            FieldId.TIME to "Tiempo", FieldId.REMAINING to "Restante", FieldId.PROJECTION to "Proyección",
            FieldId.PR to "PR", FieldId.AVERAGE to "AVG", FieldId.DELTA_PR to "Δ PR", FieldId.DELTA_AVERAGE to "Δ AVG",
            FieldId.SEGMENT to "Segmento", FieldId.SPLIT to "Parcial",
            FieldId.HEART_RATE to "Pulso", FieldId.GRADE to "Desnivel", FieldId.SPEED to "Velocidad", FieldId.ASCENT to "Ascenso", FieldId.TEMPERATURE to "Temp.", FieldId.GEAR to "Marcha",
        ),
        decimalSep = ',',
        atStart = "AL INICIO",
        noPr = "sin PR",
        before = { "antes $it" },
        noData = "sin datos",
        passes = { n -> if (n == 1) "1 pasada" else "$n pasadas" },
        noActivity = "sin actividad",
        nextAt = { "próximo · $it" },
        noSegmentsNear = "Sin segmentos cerca",
        inDistance = { "en $it" },
        backOnCourse = "⚠ Vuelve al trazado",
        voided = "✖ Anulado",
        newPr = { "✔ ¡NUEVO PR! $it" },
        headerSegment = "SEGMENTO",
        headerNext = "PRÓXIMO",
        headerAt = { "EN $it" },
        headerProgress = { "SEGMENTO · $it %" },
        headerResult = "RESULTADO",
        leftWithGain = { d, g -> "quedan $d · +$g m" },
        abortReason = {
            when (it) {
                AbortReason.OFF_COURSE -> "fuera del trazado"
                AbortReason.MISSED_CHECKPOINT -> "checkpoint saltado"
                AbortReason.TIMEOUT -> "tiempo máximo"
                AbortReason.RIDE_STOPPED, null -> "actividad detenida"
            }
        },
        firstPass = "Primera pasada",
        alertInMeters = { m, name -> "En $m m: $name" },
        alertStarted = { "▶ $it" },
        alertNewPr = { "★ ¡NUEVO PR! $it" },
        alertFinished = { name, t -> "$name: $t" },
        alertNewPrTitle = "★ ¡NUEVO PR!",
        alertSeveral = { "$it segmentos" },
        vsAverage = { "$it Media" },
        firstPassSaved = "Primera pasada guardada",
        betterThanAverage = "Mejor",
        likeAverage = "Igual",
        worseThanAverage = "Peor",
        noSegment = "Sin segmento",
        poiStart = "inicio",
        poiFinish = "meta",
        splitHeader = { k, ref -> "P$k · Δ $ref" },
        toSplit = { "hasta P$it" },
        splitIn = { k, d -> "P$k en $d" },
        finishIn = { "meta en $it" },
        noSplits = "sin parciales",
        splitsCount = { n -> if (n == 1) "1 parcial" else "$n parciales" },
        splitName = { "P$it" },
    )

    val EN = UiText(
        lang = Lang.EN,
        labels = mapOf(
            FieldId.SEGMENT to "SEGMENT", FieldId.TIME to "TIME", FieldId.PR to "PR", FieldId.DELTA_PR to "Δ PR",
            FieldId.PROJECTION to "PROJECTION", FieldId.REMAINING to "REMAINING", FieldId.AVERAGE to "AVG 6",
            FieldId.DELTA_AVERAGE to "Δ AVG 6", FieldId.SPLIT to "SPLIT",
            FieldId.HEART_RATE to "HEART RATE", FieldId.GRADE to "GRADE", FieldId.SPEED to "SPEED", FieldId.ASCENT to "ASCENT", FieldId.TEMPERATURE to "TEMPERATURE", FieldId.GEAR to "GEAR",
        ),
        shorts = mapOf(
            FieldId.SEGMENT to "SEGMENT", FieldId.TIME to "TIME", FieldId.PR to "PR", FieldId.DELTA_PR to "Δ PR",
            FieldId.PROJECTION to "PROJ.", FieldId.REMAINING to "LEFT", FieldId.AVERAGE to "AVG",
            FieldId.DELTA_AVERAGE to "Δ AVG", FieldId.SPLIT to "SPLIT",
            FieldId.HEART_RATE to "HR", FieldId.GRADE to "GRADE", FieldId.SPEED to "SPEED", FieldId.ASCENT to "ASC.", FieldId.TEMPERATURE to "TEMP.", FieldId.GEAR to "GEAR",
        ),
        multiTitles = mapOf(
            MultiId.PR_AVERAGE to "PR | AVG", MultiId.DELTAS to "Δ PR | Δ AVG", MultiId.TRIPLE to "Triple",
            MultiId.HUD to "HUD", MultiId.HUD_REFS to "HUD references", MultiId.PANEL to "Panel",
            MultiId.FREE3 to "Free 3", MultiId.FREE4 to "Free 4", MultiId.FREE6 to "Free 6",
            MultiId.SEGMENT_HUD3 to "Segment + HUD3", MultiId.SEGMENT_HUD4 to "Segment + HUD4", MultiId.SEGMENT_PANEL to "Segment + HUD6",
        ),
        choices = mapOf(
            FieldId.TIME to "Time", FieldId.REMAINING to "Remaining", FieldId.PROJECTION to "Projection",
            FieldId.PR to "PR", FieldId.AVERAGE to "AVG", FieldId.DELTA_PR to "Δ PR", FieldId.DELTA_AVERAGE to "Δ AVG",
            FieldId.SEGMENT to "Segment", FieldId.SPLIT to "Split",
            FieldId.HEART_RATE to "Heart rate", FieldId.GRADE to "Grade", FieldId.SPEED to "Speed", FieldId.ASCENT to "Ascent", FieldId.TEMPERATURE to "Temp.", FieldId.GEAR to "Gear",
        ),
        decimalSep = '.',
        atStart = "TO START",
        noPr = "no PR",
        before = { "was $it" },
        noData = "no data",
        passes = { n -> if (n == 1) "1 effort" else "$n efforts" },
        noActivity = "no activity",
        nextAt = { "next · $it" },
        noSegmentsNear = "No segments nearby",
        inDistance = { "in $it" },
        backOnCourse = "⚠ Back on course",
        voided = "✖ Voided",
        newPr = { "✔ NEW PR! $it" },
        headerSegment = "SEGMENT",
        headerNext = "NEXT",
        headerAt = { "IN $it" },
        headerProgress = { "SEGMENT · $it %" },
        headerResult = "RESULT",
        leftWithGain = { d, g -> "$d left · +$g m" },
        abortReason = {
            when (it) {
                AbortReason.OFF_COURSE -> "off course"
                AbortReason.MISSED_CHECKPOINT -> "missed checkpoint"
                AbortReason.TIMEOUT -> "time limit"
                AbortReason.RIDE_STOPPED, null -> "ride stopped"
            }
        },
        firstPass = "First effort",
        alertInMeters = { m, name -> "In $m m: $name" },
        alertStarted = { "▶ $it" },
        alertNewPr = { "★ NEW PR! $it" },
        alertFinished = { name, t -> "$name: $t" },
        alertNewPrTitle = "★ NEW PR!",
        alertSeveral = { "$it segments" },
        vsAverage = { "$it AVG" },
        firstPassSaved = "First effort saved",
        betterThanAverage = "Better",
        likeAverage = "Same",
        worseThanAverage = "Worse",
        noSegment = "No segment",
        poiStart = "start",
        poiFinish = "finish",
        splitHeader = { k, ref -> "S$k · Δ $ref" },
        toSplit = { "to S$it" },
        splitIn = { k, d -> "S$k in $d" },
        finishIn = { "finish in $it" },
        noSplits = "no splits",
        splitsCount = { n -> if (n == 1) "1 split" else "$n splits" },
        splitName = { "S$it" },
    )

    fun of(lang: Lang) = if (lang == Lang.ES) ES else EN
}
