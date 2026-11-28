import math

from conftest import ROUTE, grade_6pct

from sk_kst.matcher import find_efforts
from sk_kst.synth import concat, make_track
from sk_kst.validate import validate_document

EXPECTED_S = 2000.0 / 8.0  # 2 km a 8 m/s


def only(efforts):
    assert len(efforts) == 1, efforts
    return efforts[0]


def test_perfect_ride(route_track, segment):
    e = only(find_efforts(route_track, segment))
    assert e.status == "completed"
    assert math.isclose(e.elapsed_s, EXPECTED_S, abs_tol=1.0)
    prof = e.time_profile
    assert prof[0] == 0 and prof[-1] == e.elapsed_s
    assert all(b >= a for a, b in zip(prof, prof[1:]))
    # A mitad de segmento (1000 m) llevamos ~125 s.
    assert math.isclose(prof[40], 125.0, abs_tol=1.5)
    assert validate_document("effort", e.to_json()) == []


def test_gps_noise_and_sparse_fixes(segment):
    noisy = make_track(ROUTE, speed_mps=8.0, ele=grade_6pct, noise_m=4.0, seed=7)
    e = only(find_efforts(noisy, segment))
    assert e.status == "completed" and math.isclose(e.elapsed_s, EXPECTED_S, abs_tol=2.0)

    sparse = make_track(ROUTE, speed_mps=8.0, dt_s=5.0)
    e = only(find_efforts(sparse, segment))
    assert e.status == "completed" and math.isclose(e.elapsed_s, EXPECTED_S, abs_tol=1.0)


def test_shortcut_is_aborted(segment):
    # Corta la esquina en diagonal: (1000,0) → (1500,500).
    cut = make_track([(0, 0), (1000, 0), (1500, 500), (1500, 1500), (0, 1500)], speed_mps=8.0)
    e = only(find_efforts(cut, segment))
    assert e.status == "aborted"
    assert e.abort_reason in ("off_course", "missed_checkpoint")
    assert validate_document("effort", e.to_json()) == []


def test_detour_is_aborted(segment):
    # A mitad del primer tramo se aleja 200 m al sur y vuelve.
    detour = make_track(
        [(0, 0), (800, 0), (800, -200), (1000, -200), (1000, 0), (1500, 0), (1500, 1500), (0, 1500)],
        speed_mps=8.0,
    )
    e = only(find_efforts(detour, segment))
    assert e.status == "aborted" and e.abort_reason == "off_course"


def test_wrong_direction_is_ignored(segment):
    backwards = make_track(list(reversed(ROUTE)), speed_mps=8.0)
    assert find_efforts(backwards, segment) == []


def test_two_laps(segment):
    lap = make_track(ROUTE, speed_mps=8.0)
    back = make_track(list(reversed(ROUTE)), speed_mps=10.0)
    fast = make_track(ROUTE, speed_mps=10.0)
    efforts = find_efforts(concat(lap, back, fast), segment)
    assert [e.status for e in efforts] == ["completed", "completed"]
    assert math.isclose(efforts[0].elapsed_s, 250.0, abs_tol=1.0)
    assert math.isclose(efforts[1].elapsed_s, 200.0, abs_tol=1.0)
    assert efforts[1].started_at > efforts[0].started_at


def test_ride_stops_inside_segment(segment):
    partial = make_track([(0, 0), (1500, 0), (1500, 300)], speed_mps=8.0)
    e = only(find_efforts(partial, segment))
    assert e.status == "aborted" and e.abort_reason == "ride_stopped"


def test_no_timestamps(segment, route_track):
    from sk_kst.model import Track, TrackPoint

    plain = Track("x", "x", [TrackPoint(p.lat, p.lon, p.ele) for p in route_track.points])
    assert find_efforts(plain, segment) == []


def test_crossing_the_start_sideways_is_not_an_effort(segment):
    """Salida real del 2026-11-28: a la vuelta se pasó el inicio al revés y se giró por una calle casi
    paralela a la línea de salida, que se cruzó de lado a ~21 m del centro. No es una salida."""
    from datetime import datetime, timedelta, timezone

    from sk_kst import geo
    from sk_kst.model import Track, TrackPoint

    st = segment["start"]
    proj = geo.LocalProjection(st["lat"], st["lon"])
    u = geo.bearing_unit(st["bearing"])
    n = (-u[1], u[0])  # perpendicular (a lo largo de la línea de salida)

    def at(along, across):
        return proj.to_latlon(along * u[0] + across * n[0], along * u[1] + across * n[1])

    # (a lo largo, de lado): llega al revés, pasa el inicio, gira y se aleja de lado avanzando 7 m.
    path = [(60 - 6 * k, 2.0) for k in range(11)] + [(-4.0, -3.0)] + \
        [(-4 + 0.5 * k, -3 - 3 * k) for k in range(1, 23)] + [(7 + 0.2 * k, -69 - 3 * k) for k in range(1, 40)]
    t0 = datetime(2026, 11, 28, 10, 9, tzinfo=timezone.utc)
    pts = [TrackPoint(*at(a, c), ele=None, time=t0 + timedelta(seconds=i)) for i, (a, c) in enumerate(path)]
    assert find_efforts(Track("vuelta", "test", pts), segment) == []
