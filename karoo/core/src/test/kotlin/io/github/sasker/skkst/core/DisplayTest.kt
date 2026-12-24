package io.github.sasker.skkst.core

import io.github.sasker.skkst.core.display.Display
import io.github.sasker.skkst.core.display.DisplayModel
import io.github.sasker.skkst.core.display.DisplaySettings
import io.github.sasker.skkst.core.display.FieldId
import io.github.sasker.skkst.core.display.Lang
import io.github.sasker.skkst.core.display.Texts
import io.github.sasker.skkst.core.display.forCell
import io.github.sasker.skkst.core.display.Fields
import io.github.sasker.skkst.core.display.MultiId
import io.github.sasker.skkst.core.display.Previews
import io.github.sasker.skkst.core.display.Progress
import io.github.sasker.skkst.core.display.Profiles
import io.github.sasker.skkst.core.display.Tone
import io.github.sasker.skkst.core.model.Segment
import io.github.sasker.skkst.core.model.SkKstJson
import io.github.sasker.skkst.core.pkg.MemoryRecordStore
import io.github.sasker.skkst.core.tracker.CellSource
import io.github.sasker.skkst.core.tracker.EngineEvent
import io.github.sasker.skkst.core.tracker.Fix
import io.github.sasker.skkst.core.tracker.SegmentEngine
import kotlinx.serialization.json.double
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import java.io.File
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertIs
import kotlin.test.assertTrue

class DisplayTest {
    private val s = DisplaySettings()

    @Test
    fun formatting() {
        // Valor de campo: km con 2 decimales y sin unidad (250 m → "0,25").
        assertEquals("0,25", Fields.km(250.0, true))
        assertEquals("0,85", Fields.km(853.0, true))
        assertEquals("1,26", Fields.km(1262.0, true))
        assertEquals("0,00", Fields.km(0.0, true))
        // Dentro de un texto: con unidad.
        assertEquals("1,26 km", Fields.distance(1262.0, true))
        assertEquals("0,78 mi", Fields.distance(1255.0, false))
        assertEquals(Tone.NEUTRAL, Fields.tone(-5.0, 5.0))
        assertEquals(Tone.BETTER, Fields.tone(-5.1, 5.0))
        assertEquals(Tone.WORSE, Fields.tone(6.0, 5.0))
        assertEquals(Tone.NONE, Fields.tone(null, 5.0))
    }

    @Test
    fun everyFieldRendersEveryPreviewState() {
        for (id in FieldId.entries) for (d in Previews.SEGMENT_SEQUENCE + Display.NotRiding + Display.Far(null, null)) {
            val v = Fields.render(id, d, s)
            assertTrue(v.value.isNotBlank(), "$id en $d")
        }
        // Colores esperados en los ejemplos: verde (−12 s), gris (+3 s), rojo (+14 s).
        val tones = Previews.SEQUENCE.drop(1).take(3).map { Fields.render(FieldId.DELTA_PR, it, s).tone }
        assertEquals(listOf(Tone.BETTER, Tone.NEUTRAL, Tone.WORSE), tones)
    }

    @Test
    fun multiFieldsReuseSingleFields() {
        val d = Previews.SEQUENCE[1] // por delante: −12 s del PR, −31 s de la media
        val (l, r) = MultiId.DELTAS.defaults.map { Fields.render(it, d, s) }
        assertEquals("-0:12" to Tone.BETTER, l.value to l.tone)
        assertEquals("-0:31" to Tone.BETTER, r.value to r.tone)
        assertEquals(listOf(FieldId.TIME, FieldId.REMAINING, FieldId.PROJECTION), MultiId.TRIPLE.defaults)
        assertEquals(6, MultiId.PANEL.slots)
    }

    @Test
    fun multiConfigParsing() {
        assertEquals(MultiId.HUD.defaults, MultiId.parse(MultiId.HUD, null))
        assertEquals(MultiId.HUD.defaults, MultiId.parse(MultiId.HUD, "time,basura"))
        assertEquals(MultiId.HUD.defaults, MultiId.parse(MultiId.HUD, "segment,time,pr,average")) // segmento no vale
        val custom = listOf(FieldId.PR, FieldId.TIME, FieldId.AVERAGE)
        assertEquals(custom, MultiId.parse(MultiId.TRIPLE, MultiId.format(custom)))
    }

    @Test
    fun progressStates() {
        val approach = Progress.render(Previews.SEQUENCE[0], s)
        assertEquals("EN 0,18 KM", approach.header)
        assertEquals(0.0, approach.fraction)
        val active = Progress.render(Previews.SEQUENCE[1], s) // 1150 de 3200 m
        assertEquals("SEGMENTO · 36 %", active.header)
        assertEquals(1150.0 / 3200, active.fraction!!, 1e-9)
        assertTrue(active.right!!.startsWith("quedan 2,05 km"))
        val result = Progress.render(Previews.SEQUENCE.last(), s)
        assertEquals("✔ ¡NUEVO PR! 6:45", result.name)
        assertEquals(Tone.HIGHLIGHT, result.tone)
        assertEquals("Sin segmentos cerca", Progress.render(Display.Far(null, null), s).name)
    }

    @Test
    fun approachShowsTargets() {
        val d = Previews.SEQUENCE[0]
        assertEquals("7:00", Fields.render(FieldId.PR, d, s).value)
        assertEquals("7:25", Fields.render(FieldId.AVERAGE, d, s).value)
        assertEquals("6 pasadas", Fields.render(FieldId.AVERAGE, d, s).sub)
        assertEquals("AL INICIO", Fields.render(FieldId.REMAINING, d, s).label)
        assertEquals("0,18", Fields.render(FieldId.REMAINING, d, s).value)
        assertEquals("--", Fields.render(FieldId.TIME, d, s).value)
    }

    @Test
    fun resultTexts() {
        val newPr = Previews.SEQUENCE.last() as Display.Result
        assertEquals("✔ ¡NUEVO PR! 6:45", Fields.render(FieldId.SEGMENT, newPr, s).value)
        assertEquals(Tone.HIGHLIGHT, Fields.render(FieldId.PR, newPr, s).tone)
        assertEquals("-0:15", Fields.render(FieldId.DELTA_PR, newPr, s).value)
        val aborted = Previews.SEGMENT_SEQUENCE.last() as Display.Result
        assertEquals("✖ Anulado", Fields.render(FieldId.SEGMENT, aborted, s).value)
        assertEquals("--", Fields.render(FieldId.DELTA_PR, aborted, s).value)
    }

    @Test
    fun previewGhostIsBehindWhenAhead() {
        for (d in Previews.SEGMENT_SEQUENCE.filterIsInstance<Display.Active>()) {
            val delta = d.live.deltaS!!
            val gap = d.live.ghostProgressM!! - d.live.progressM // > 0: el fantasma va por delante
            assertEquals(kotlin.math.sign(delta), kotlin.math.sign(gap), "delta $delta")
        }
    }

    @Test
    fun profileHelpers() {
        val seg = Previews.SEGMENT
        assertEquals(4.0, Profiles.gradeAt(seg, 100.0), 0.3)
        assertEquals(seg.elevGainM, Profiles.ascentLeft(seg, 0.0), 0.5)
        assertEquals(0xFFF5E313, Profiles.gradeColor(9.5))
        assertEquals(0xFF104F89, Profiles.gradeColor(-20.0))
    }

    @Test
    fun momentsAlongARealRide() {
        // Recorrido perfecto de la fixture: lejos/aproximación → dentro → resultado 30 s → lejos.
        val root = SkKstJson.parseToJsonElement(File(sharedDir, "fixtures/tracker/perfect.json").readText()).jsonObject
        val seg = SkKstJson.decodeFromJsonElement(Segment.serializer(), root["segment"]!!)
        val fixes = root["track"]!!.jsonArray.map { p ->
            val a = p.jsonArray; Fix(a[0].jsonPrimitive.double, a[1].jsonPrimitive.double, a[2].jsonPrimitive.double)
        }
        val engine = SegmentEngine(CellSource { c -> if (c == seg.cell) listOf(seg) else emptyList() }, MemoryRecordStore())
        val model = DisplayModel(engine, DisplaySettings(resultHoldS = 30.0, approachRadiusM = 1000.0))
        val seen = ArrayList<String>()
        var finishedAt = Double.NaN
        var farAgainAt = Double.NaN
        for (f in fixes) {
            val ev = engine.onFix(f)
            model.onEvents(ev, f.timeS)
            if (ev.any { it is EngineEvent.Completed }) finishedAt = f.timeS
            val now = model.current(f, f.timeS)
            if (now is Display.Far && !finishedAt.isNaN() && farAgainAt.isNaN()) farAgainAt = f.timeS
            val kind = now::class.simpleName!!
            if (seen.lastOrNull() != kind) seen += kind
        }
        // Sale a 500 m del inicio (dentro del radio de 1 km) y acaba a ~1,5 km de él.
        assertEquals(listOf("Approach", "Active", "Result", "Far"), seen)
        // El resultado se mantiene los 30 s configurados (fixes cada segundo).
        assertEquals(30.0, farAgainAt - finishedAt, 1.0)
    }

    @Test
    fun englishTexts() {
        val en = DisplaySettings(lang = Lang.EN)
        val approach = Previews.SEQUENCE[0]
        assertEquals("TO START", Fields.render(FieldId.REMAINING, approach, en).label)
        assertEquals("0.18", Fields.render(FieldId.REMAINING, approach, en).value)
        assertEquals("6 efforts", Fields.render(FieldId.AVERAGE, approach, en).sub)
        assertEquals("AVG 6", Fields.render(FieldId.AVERAGE, approach, en).label)
        val newPr = Previews.SEQUENCE.last() as Display.Result
        assertEquals("✔ NEW PR! 6:45", Fields.render(FieldId.SEGMENT, newPr, en).value)
        assertEquals("No segments nearby", Progress.render(Display.Far(null, null), en).name)
        assertEquals("LEFT", Fields.render(FieldId.REMAINING, Previews.SEQUENCE[1], en).forCell(FieldId.REMAINING, Texts.EN).label)
        assertEquals("Projection", MultiId.choiceName(FieldId.PROJECTION, Lang.EN))
        // Ningún texto en español se cuela en inglés.
        val spanish = Regex("SEGMENTO|TIEMPO|RESTA|PROY|MEDIA|pasada|sin |Anulado|NUEVO|INICIO|quedan|próximo")
        for (id in FieldId.entries) for (d in Previews.SEGMENT_SEQUENCE + Display.NotRiding + Display.Far(null, null)) {
            val v = Fields.render(id, d, en)
            assertTrue(!spanish.containsMatchIn("${v.label} ${v.value} ${v.sub}"), "$id en $d: $v")
        }
        for (d in Previews.SEGMENT_SEQUENCE) {
            val p = Progress.render(d, en)
            assertTrue(!spanish.containsMatchIn("${p.header} ${p.name} ${p.right}"), "$d: $p")
        }
        assertEquals(Lang.ES, Lang.of("es-ES"))
        assertEquals(Lang.EN, Lang.of("fr"))
    }
}
