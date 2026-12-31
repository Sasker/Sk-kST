package io.github.sasker.skkst.runtime

import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.awaitCancellation
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.flow
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeoutOrNull
import kotlin.test.Test
import kotlin.test.assertEquals

class HoldLastTest {
    private val phase = MutableStateFlow(RidePhase(RideStage.RECORDING))
    private val hold = HoldLast<Int>(waitMs = 60, lostMs = 400)
    private fun fresh(v: Int) = Reading(v, stale = false)
    private fun old(v: Int) = Reading(v, stale = true)

    /** Lo que enseña el campo si se mira durante [ms]. */
    private suspend fun look(source: Flow<Int?>, ms: Long): List<Reading<Int>?> {
        val seen = mutableListOf<Reading<Int>?>()
        withTimeoutOrNull(ms) { hold.apply(source, phase).collect { seen += it } }
        return seen
    }

    @Test
    fun backOnThePageTheLastValueShowsUntilTheNewOne() = runBlocking {
        assertEquals(listOf<Reading<Int>?>(fresh(150)), look(flow { emit(150); awaitCancellation() }, 150))
        // Vuelve a la página: el dato nuevo tarda y mientras se ve el último, en gris. Nunca "--".
        assertEquals(listOf<Reading<Int>?>(old(150), fresh(142)), look(flow { delay(200); emit(142); awaitCancellation() }, 300))
        // Si llega enseguida, ni siquiera sale el gris.
        assertEquals(listOf<Reading<Int>?>(fresh(140)), look(flow { delay(10); emit(140); awaitCancellation() }, 200))
    }

    @Test
    fun aLostSensorEndsWithoutValueButAPauseKeepsIt() = runBlocking {
        val lost = flow { emit(150); emit(null); delay(100); emit(null); awaitCancellation() }
        assertEquals(listOf(fresh(150), old(150), null), look(lost, 700))
        phase.value = RidePhase(RideStage.PAUSED)
        assertEquals(listOf<Reading<Int>?>(fresh(150), old(150)), look(lost, 700))
    }

    @Test
    fun nothingIsCarriedToTheNextRide() = runBlocking {
        look(flow { emit(150); awaitCancellation() }, 100)
        phase.value = RidePhase(RideStage.IDLE, ride = 1)
        assertEquals(listOf<Reading<Int>?>(null), look(flow { awaitCancellation() }, 150))
        phase.value = RidePhase(RideStage.RECORDING, ride = 1)
        assertEquals(listOf<Reading<Int>?>(null), look(flow { awaitCancellation() }, 150))
    }

    /** El desnivel: nadie mirando, pero sigue hasta que acaba la actividad. */
    @Test
    fun keepsRunningUntilTheRideEnds() = runBlocking {
        val scope = CoroutineScope(Dispatchers.Default + Job())
        var running = false
        val shared = flow { running = true; try { emit(1); awaitCancellation() } finally { running = false } }
            .stateIn(scope, UntilRideEnds(phase, keepMs = 50), null)
        delay(150)
        assertEquals(false, running, "sin pedirlo no arranca")
        launch { shared.first { it == 1 } }.join()
        delay(200)
        assertEquals(true, running, "fuera de la página, sigue")
        phase.value = RidePhase(RideStage.PAUSED); delay(150)
        assertEquals(true, running, "en pausa, sigue")
        phase.value = RidePhase(RideStage.IDLE, ride = 1); delay(200)
        assertEquals(false, running, "al terminar, para")
        assertEquals(null, shared.value)
        scope.cancel()
    }
}
