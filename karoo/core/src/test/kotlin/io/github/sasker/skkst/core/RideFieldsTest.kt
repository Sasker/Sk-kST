package io.github.sasker.skkst.core

import io.github.sasker.skkst.core.display.Display
import io.github.sasker.skkst.core.display.DisplaySettings
import io.github.sasker.skkst.core.display.FieldId
import io.github.sasker.skkst.core.display.Fields
import io.github.sasker.skkst.core.display.GearReading
import io.github.sasker.skkst.core.display.GradeReading
import io.github.sasker.skkst.core.display.GradeTracker
import io.github.sasker.skkst.core.display.Lang
import io.github.sasker.skkst.core.display.MultiId
import io.github.sasker.skkst.core.display.Previews
import io.github.sasker.skkst.core.display.RideColors
import io.github.sasker.skkst.core.display.RideData
import io.github.sasker.skkst.core.display.RideProfile
import io.github.sasker.skkst.core.display.ShiftBattery
import io.github.sasker.skkst.core.display.Swatch
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertNotNull
import kotlin.test.assertNull
import kotlin.test.assertTrue

class RideFieldsTest {
    private val s = DisplaySettings()
    private fun view(id: FieldId, r: RideData, st: DisplaySettings = s) = Fields.render(id, Display.NotRiding, st, r)

    @Test
    fun heartRateZonesFollowTheConfiguredCount() {
        val five = listOf(120, 140, 155, 170, 190)
        val colors = listOf(100, 120, 121, 150, 165, 180, 205).map { RideColors.heartRate(it, five) }
        assertEquals(listOf(Swatch.GREEN, Swatch.GREEN, Swatch.LIME, Swatch.YELLOW, Swatch.ORANGE, Swatch.RED, Swatch.RED), colors)
        assertEquals((1..9).map { RideColors.zone(it, 9) }, Swatch.entries.filter { it != Swatch.NAVY && it != Swatch.MUTED && it != Swatch.MAROON })
        assertEquals(Swatch.PURPLE, RideColors.zone(6, 6))
        assertEquals(Swatch.RED, RideColors.zone(5, 5))
        assertNull(RideColors.heartRate(150, emptyList()))
    }

    @Test
    fun gradeBands() {
        val expected = mapOf(
            -10.1 to Swatch.NAVY, -10.0 to Swatch.BLUE, -6.0 to Swatch.AZURE, -2.0 to Swatch.GREEN, 1.9 to Swatch.GREEN,
            2.0 to Swatch.LIME, 3.9 to Swatch.LIME, 4.0 to Swatch.YELLOW, 7.0 to Swatch.ORANGE, 10.0 to Swatch.RED_ORANGE,
            13.0 to Swatch.RED, 15.9 to Swatch.RED, 16.0 to Swatch.MAROON, 18.9 to Swatch.MAROON, 19.0 to Swatch.PURPLE,
        )
        for ((g, c) in expected) assertEquals(c, RideColors.grade(g), "$g %")
    }

    @Test
    fun temperatureBandsIncludeTheirUpperLimit() {
        val limits = listOf(-5.0, 2.0, 9.0, 14.0, 20.0, 25.0, 30.0, 35.0)
        val colors = listOf(Swatch.PURPLE, Swatch.BLUE, Swatch.AZURE, Swatch.GREEN, Swatch.LIME, Swatch.YELLOW,
            Swatch.ORANGE, Swatch.RED_ORANGE, Swatch.RED)
        limits.forEachIndexed { i, t ->
            assertEquals(colors[i], RideColors.temperature(t), "$t °C")
            assertEquals(colors[i + 1], RideColors.temperature(t + 0.1), "${t + 0.1} °C")
        }
    }

    @Test
    fun gearShowsBattery() {
        fun gear(status: Double?) = view(FieldId.GEAR, RideData(gear = GearReading(1, 1, 9), battery = ShiftBattery.of(status)))
        assertEquals("9" to null, gear(2.0).let { it.value to it.swatch })
        assertEquals(Swatch.ORANGE, gear(3.0).swatch)
        assertEquals(Swatch.RED, gear(4.0).swatch)
        assertNull(gear(5.0).swatch)
        assertNull(gear(null).swatch)
        assertEquals("2-9", view(FieldId.GEAR, RideData(gear = GearReading(2, 2, 9))).value)
        assertEquals("9", view(FieldId.GEAR, RideData(gear = GearReading(null, null, 9))).value)
        assertEquals(ShiftBattery.CRITICAL, ShiftBattery.worst(listOf(1.0, 4.0, null)))
        // Sin batería en el cambio no llega la marcha, pero el aviso sigue.
        assertEquals("--" to Swatch.RED, view(FieldId.GEAR, RideData(battery = ShiftBattery.CRITICAL)).let { it.value to it.swatch })
    }

    @Test
    fun formats() {
        val r = RideData(speedMs = 10.0, ascentM = 1234.4, temperatureC = -0.3, grade = GradeReading(-0.04, false))
        assertEquals("36,0", view(FieldId.SPEED, r).value)
        assertEquals("1234", view(FieldId.ASCENT, r).value)
        assertEquals("0°", view(FieldId.TEMPERATURE, r).value)
        assertEquals("0,0%", view(FieldId.GRADE, r).value)
        assertEquals("-7,1%", view(FieldId.GRADE, RideData(grade = GradeReading(-7.1, true))).value)
        assertEquals(Swatch.MUTED, view(FieldId.GRADE, RideData(grade = GradeReading(-7.1, true))).swatch)
        val imperial = r.copy(profile = RideProfile(metricElevation = false, metricTemperature = false), temperatureC = 20.0)
        val en = DisplaySettings(metric = false, lang = Lang.EN)
        assertEquals("22.4", view(FieldId.SPEED, imperial, en).value)
        assertEquals("4050", view(FieldId.ASCENT, imperial, en).value)
        assertEquals("68°", view(FieldId.TEMPERATURE, imperial, en).value)
        for (id in FieldId.entries.filter { it.ride }) assertEquals("--", view(id, RideData()).value)
    }

    @Test
    fun oldValuesAreGrey() {
        val r = RideData(heartRate = 150, speedMs = 5.0, gear = GearReading(1, 1, 9), profile = RideProfile(hrZoneMax = listOf(120, 160, 190)))
        val old = r.copy(stale = setOf(FieldId.HEART_RATE, FieldId.GEAR, FieldId.TEMPERATURE))
        assertEquals("150" to Swatch.MUTED, view(FieldId.HEART_RATE, old).let { it.value to it.swatch })
        assertNull(view(FieldId.SPEED, old).swatch, "la velocidad sí es de ahora")
        assertNull(view(FieldId.TEMPERATURE, old).swatch, "sin valor no hay gris")
        assertEquals(Swatch.MUTED, view(FieldId.GEAR, old).swatch)
        assertEquals(Swatch.RED, view(FieldId.GEAR, old.copy(battery = ShiftBattery.CRITICAL)).swatch, "el aviso de batería manda")
    }

    @Test
    fun gradeIsSmoothedOver30Metres() {
        val t = GradeTracker()
        var r: GradeReading? = null
        // 8 % constante con ±10 cm de ruido del barómetro, a 5 m/s.
        for (i in 0..5) r = t.update(100 + i * 0.4, i * 5.0, 5.0)
        assertNull(r, "a 25 m aún no hay ventana")
        for (i in 6..200) {
            r = t.update(100 + i * 0.4 + if (i % 2 == 0) 0.1 else -0.1, i * 5.0, 5.0)
            assertEquals(8.0, assertNotNull(r).percent, 1.0)
        }
        assertEquals(true, t.update(180.0, 1000.0, 0.0)?.stale)
        // Actividad nueva: la distancia vuelve a cero y no arrastra el valor anterior.
        assertNull(t.update(50.0, 0.0, 5.0))
        for (i in 1..10) r = t.update(50 - i * 0.2, i * 5.0, 5.0)
        assertEquals(-4.0, r!!.percent, 0.01)
    }

    @Test
    fun compositesMixSegmentAndRide() {
        val mix = listOf(FieldId.DELTA_PR, FieldId.HEART_RATE, FieldId.GEAR)
        assertEquals(mix, MultiId.parse(MultiId.SEGMENT_HUD3, MultiId.format(mix)))
        // El antiguo «Segmento + panel» no se pierde de las páginas ya montadas.
        assertEquals("segment-panel", MultiId.SEGMENT_PANEL.typeId)
        assertEquals(listOf(3, 4, 6), MultiId.entries.filter { it.withProgress }.map { it.slots })
        // Los libres, siempre en horizontal.
        for ((m, cols) in listOf(MultiId.FREE3 to 3, MultiId.FREE4 to 4, MultiId.FREE6 to 3)) {
            assertEquals(cols, m.cols(480f, 100f)); assertEquals(cols, m.cols(200f, 200f))
        }
        for (m in MultiId.entries) assertTrue(m.defaults.all { it in MultiId.SLOT_CHOICES })
    }

    @Test
    fun previewsShowEveryColor() {
        val nine = RideProfile(hrZoneMax = (1..9).map { 100 + it * 10 })
        val samples = Previews.ride(nine)
        // Todos sus colores, más el gris de la pausa.
        assertEquals(9 + 1, samples.map { view(FieldId.HEART_RATE, it).swatch }.toSet().size)
        assertEquals(9 + 1, samples.map { view(FieldId.TEMPERATURE, it).swatch }.toSet().size)
        assertEquals(11 + 1, samples.map { view(FieldId.GRADE, it).swatch }.toSet().size)
        assertEquals(setOf(null, Swatch.ORANGE, Swatch.RED, Swatch.MUTED), samples.map { view(FieldId.GEAR, it).swatch }.toSet())
        assertTrue(Previews.ride(RideProfile()).all { view(FieldId.HEART_RATE, it).swatch != null })
    }
}
