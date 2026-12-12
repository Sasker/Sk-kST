import math

import fitdecode
import pytest
from conftest import ROUTE, grade_6pct

from sk_kst.io import read_track
from sk_kst.io.fitwrite import fit_crc, write_fit
from sk_kst.library import Library
from sk_kst.model import Track, TrackPoint
from sk_kst.segments import build_segment
from sk_kst.synth import make_track
from sk_kst.timing import relative_fixes, retime


def planned(track: Track) -> Track:
    return Track("plan", "plan", [TrackPoint(p.lat, p.lon, p.ele) for p in track.points])


def test_retime_constant_speed(route_track):
    t = retime(planned(route_track), speed_kmh=36.0, climb_factor=0)
    dur = (t.points[-1].time - t.points[0].time).total_seconds()
    assert math.isclose(dur, route_track.length_m / 10.0, abs_tol=1.5)
    assert math.isclose(t.length_m, route_track.length_m, rel_tol=1e-3)
    assert t.has_time and t.has_ele


def test_retime_slower_uphill(route_track):
    flat = retime(planned(route_track), speed_kmh=30, climb_factor=0)
    hilly = retime(planned(route_track), speed_kmh=30, climb_factor=8)  # 6 % de subida constante
    assert len(hilly.points) > len(flat.points) * 1.3


def test_retime_rejects_bad_input(route_track):
    with pytest.raises(ValueError):
        retime(planned(route_track), speed_kmh=0)


def test_fit_roundtrip_strict_crc(tmp_path, route_track):
    out = write_fit(route_track, tmp_path / "a.fit")
    kinds: dict[str, int] = {}
    with fitdecode.FitReader(str(out), check_crc=fitdecode.CrcCheck.RAISE) as r:
        for frame in r:
            if isinstance(frame, fitdecode.FitDataMessage):
                kinds[frame.name] = kinds.get(frame.name, 0) + 1
    assert kinds == {"file_id": 1, "event": 2, "record": len(route_track.points), "lap": 1,
                     "session": 1, "activity": 1}
    back = read_track(out)
    assert len(back.points) == len(route_track.points)
    assert back.points[0].time == route_track.points[0].time
    assert abs(back.points[-1].lat - route_track.points[-1].lat) < 1e-6
    assert abs(back.points[50].ele - route_track.points[50].ele) < 0.3
    assert abs(back.length_m - route_track.length_m) < 1.0


def test_fit_requires_times(tmp_path, route_track):
    with pytest.raises(ValueError):
        write_fit(planned(route_track), tmp_path / "x.fit")


def test_fit_crc_known_vector():
    assert fit_crc(b"") == 0
    assert fit_crc(b"123456789") == 0xBB3D  # CRC-16/ARC, la variante que usa FIT


def test_relative_fixes(route_track):
    fx = relative_fixes(route_track)
    assert fx[0][0] == 0.0 and fx[1][0] == 1.0 and len(fx[0]) == 3


# --- simulador (usa el motor Kotlin real; se salta si no está compilado) ----------------------

def _runner_or_skip():
    from sk_kst.sim import SIM_LIB, SimError, java_exe

    if not any(SIM_LIB.glob("core.jar")):
        pytest.skip("core-sim sin compilar: gradlew :core-sim:installDist")
    try:
        java_exe()
    except SimError:
        pytest.skip("Java no disponible")


def test_sim_matches_python_and_updates_pr_in_memory(tmp_path):
    _runner_or_skip()
    from sk_kst.sim import run

    lib = Library(tmp_path / "lib")
    seg = build_segment(make_track(ROUTE, 8.0, ele=grade_6pct), 500, 2500, "Esquina")
    lib.save_segment(seg, {"source": "test"})
    ride = make_track(ROUTE, 10.0, start_time=_day(0))
    res = run(lib, ride, every_s=20, log=lambda m: None)

    started, done = res.of("started"), res.of("completed")
    assert len(started) == 1 and len(done) == 1
    assert math.isclose(done[0]["elapsed"], 200.0, abs_tol=1.0)
    assert done[0]["new_pr"] and "previous_pr" not in done[0]
    assert res.of("live") and all("delta" not in e for e in res.of("live"))  # sin PR previo
    assert res.stats["fixes"] == len(ride.points)
    assert lib.records() == {}  # la simulación no toca la biblioteca


def test_sim_uses_existing_pr_for_delta(tmp_path):
    _runner_or_skip()
    from sk_kst.matcher import find_efforts
    from sk_kst.sim import run

    lib = Library(tmp_path / "lib")
    seg = build_segment(make_track(ROUTE, 8.0, ele=grade_6pct), 500, 2500, "Esquina")
    lib.save_segment(seg, {"source": "test"})
    lib.apply_efforts(find_efforts(make_track(ROUTE, 8.0, start_time=_day(0)), seg), {seg["id"]: seg})  # PR 250 s

    res = run(lib, make_track(ROUTE, 10.0, start_time=_day(1)), every_s=20, log=lambda m: None)
    live = res.of("live")
    assert live and all(e["delta"] <= 0.5 for e in live)  # siempre por delante del PR
    done = res.of("completed")[0]
    assert done["new_pr"] and math.isclose(done["previous_pr"], 250.0, abs_tol=1.0)


def test_sim_media6_matches_python(tmp_path):
    """Kotlin (Karoo) y Python (PC) calculan la misma Media 6 y el mismo delta frente a ella."""
    _runner_or_skip()
    from sk_kst.library import media6
    from sk_kst.matcher import find_efforts
    from sk_kst.sim import run

    lib = Library(tmp_path / "lib")
    seg = build_segment(make_track(ROUTE, 8.0, ele=grade_6pct), 500, 2500, "Esquina")
    lib.save_segment(seg, {"source": "test"})
    by_id = {seg["id"]: seg}
    for d, v in enumerate([7.0, 8.0, 9.0, 7.5, 8.5, 6.5, 9.5]):  # 7 pasadas: la del día 0 ya no cuenta
        lib.apply_efforts(find_efforts(make_track(ROUTE, v, start_time=_day(d)), seg), by_id)
    before = media6(lib.records()[seg["id"]])
    assert before["count"] == 6

    ride = make_track(ROUTE, 10.0, start_time=_day(10))
    res = run(lib, ride, every_s=20, log=lambda m: None)
    live = res.of("live")
    assert all(math.isclose(e["average"], before["time_s"], abs_tol=0.05) for e in live)
    assert all(e["average_count"] == 6 for e in live)
    done = res.of("completed")[0]
    assert math.isclose(done["previous_average"], before["time_s"], abs_tol=0.05)

    # Python con la misma pasada nueva: misma media resultante que la que calculó el Karoo.
    lib.apply_efforts(find_efforts(ride, seg), by_id)
    after = media6(lib.records()[seg["id"]])
    assert done["average_count"] == after["count"] == 6
    assert math.isclose(done["average"], after["time_s"], abs_tol=0.05)

    # Con la referencia Media 6: al principio la proyección va de «media + diferencia de ahora» hacia tu
    # ritmo; a partir de 300 m, a tu ritmo (10 m/s constantes) ≈ el tiempo con que acabas.
    res_avg = run(lib, make_track(ROUTE, 10.0, start_time=_day(11)), every_s=20, reference="average",
                  log=lambda m: None)
    live_avg = res_avg.of("live")
    final = res_avg.of("completed")[0]["elapsed"]
    first = live_avg[0]  # antes de 300 m: entre «ritmo de la media» y «tu ritmo»
    old_style = first["average"] + first["delta_average"]
    assert final - 1 <= first["projected"] <= old_style + 1
    later = [e for e in live_avg if e["progress"] >= 300]
    assert later and all(math.isclose(e["projected"], final, abs_tol=3.0) for e in later)


def _day(n: int):
    from datetime import timedelta

    from sk_kst.synth import DEFAULT_START

    return DEFAULT_START + timedelta(days=n)
