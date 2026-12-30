"""Subidas que se repiten y aún no son segmento."""

import math
import random
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from sk_kst.library import Library
from sk_kst.model import Track, TrackPoint
from sk_kst.suggest import against_segments, find, measure, measure_files, path_of, same_climb

DEG = 111_195.0  # metros por grado de latitud


def ride(day=1, start=0, end=3000, seed=0, lon=2.0, lat=41.5, reverse=False):
    """Hacia el norte: 1 km llano, 1 km al 7 % y otro llano; con el ruido normal del GPS."""
    rnd, t0 = random.Random(seed), datetime(2026, 1, day, 9, tzinfo=timezone.utc)
    pts = []
    for n, m in enumerate(range(start, end + 1, 20)):
        ele = 100 + 0.07 * min(max(m - 1000, 0), 1000)
        pts.append((lat + (m + rnd.gauss(0, 1)) / DEG, lon + rnd.gauss(0, 2) / (DEG * math.cos(math.radians(lat))), ele))
    if reverse:
        pts.reverse()
    return Track("r", "r", [TrackPoint(a, o, e, t0 + timedelta(seconds=6 * n)) for n, (a, o, e) in enumerate(pts)])


def search(*tracks):
    rides = {str(n): measure(t) for n, t in enumerate(tracks)}
    return find(rides, {str(n): t.points[0].time.date().isoformat() for n, t in enumerate(tracks)})


def test_path_is_kept():
    t = ride()
    path = path_of(measure(t))
    assert abs(path[40][0] - (41.5 + 1000 / DEG)) * DEG < 15 and len(path) == int(t.length_m // 25) + 1
    assert measure(Track("x", "x", [TrackPoint(41, 2, None, None), TrackPoint(41.01, 2, None, None)])) is None  # sin altitud


def test_counts_rides_over_the_same_climb():
    found = search(ride(1, seed=1), ride(2, seed=2), ride(3, start=600, seed=3), ride(4, end=2600, seed=4),
                   ride(5, seed=5, reverse=True), ride(6, seed=6, lon=2.01))  # bajando, y por otro camino a 800 m
    c, = found
    assert c["rides"] == 4 and c["efforts"] == 4 and c["years"] == {"2026": 4} and c["last"] == "2026-01-04"
    assert abs(c["length_m"] - 1000) <= 250 and abs(c["gain_m"] - 70) <= 5
    # Al abrirla, los extremos caen donde los de la subida, no «por ahí cerca».
    opened = path_of(measure({"0": ride(1, seed=1), "1": ride(2, seed=2), "2": ride(3, start=600, seed=3), "3": ride(4, end=2600, seed=4)}[c["activity_id"]]))
    for m, p in ((c["start_m"], c["path"][0]), (c["end_m"], c["path"][-1])):
        assert abs(opened[int(m / 25)][0] - p[0]) * DEG <= 1


def test_needs_three_different_days():
    assert search(ride(1, seed=1), ride(2, seed=2)) == []
    assert search(ride(1, seed=1), ride(1, seed=2), ride(1, seed=3)) == []
    assert find({}, {}) == []


def test_works_anywhere_on_earth():
    for lat, lon in ((-33.4, -70.6), (64.1, 179.95), (1.3, 103.8), (41.26, 2.0)):
        assert [c["rides"] for c in search(*[ride(d, seed=d, lat=lat, lon=lon) for d in (1, 2, 3)])] == [3], (lat, lon)


def line(a, b, back=False):
    pts = [[41.5 + m / DEG, 2.0] for m in (a, b)]  # solo los extremos: las polilíneas están simplificadas
    return {"name": "S", "polyline": pts[::-1] if back else pts}


def test_against_segments():
    found = search(*[ride(d, seed=d) for d in (1, 2, 3)])  # sube del metro 1000 al 2000
    assert against_segments(found, [line(1000, 2000)]) == []
    assert against_segments(found, [line(0, 3000)])[0]["near"] == {"name": "S", "how": "inside"}
    assert against_segments(found, [line(1000, 2000, back=True)])[0]["near"] is None  # la bajada no es la subida
    middle, other = against_segments([found[0], found[0] | {"path": [[p[0], p[1] + 0.1] for p in found[0]["path"]]}], [line(1400, 1600)])[::-1]
    assert middle["near"] == {"name": "S", "how": "contains"} and other["near"] is None  # las que contienen uno, al final


def test_split_climb_offers_what_is_left():
    whole, = search(*[ride(d, seed=d) for d in (1, 2, 3)])
    rest, = against_segments([whole], [line(900, 1450)])
    assert rest["near"] == {"name": "S", "how": "rest"} and rest["rides"] == 3
    assert abs(rest["path"][0][0] - (41.5 + 1450 / DEG)) * DEG < 30 and rest["path"][-1] == whole["path"][-1]
    assert rest["end_m"] == whole["end_m"] and rest["start_m"] - whole["start_m"] == whole["length_m"] - rest["length_m"]
    assert rest["elev"][0] == 0 and rest["gain_m"] < whole["gain_m"]
    first, = against_segments([whole], [line(1550, 2100)])  # también si se ha hecho el final
    assert first["start_m"] == whole["start_m"] and first["end_m"] < whole["end_m"]
    assert against_segments([whole], [line(900, 1450), line(1450, 2100)]) == []  # las dos mitades: ya no queda nada


def test_dismissed_ones_are_recognised():
    c, = search(*[ride(d, seed=d) for d in (1, 2, 3)])
    a, b = c["path"][0], c["path"][-1]
    assert same_climb(c, [[a[0] + 40 / DEG, a[1]], b]) and not same_climb(c, [[a[0] + 300 / DEG, a[1]], b])


def test_many_files_are_read_in_order(tmp_path):
    from sk_kst.io.fitwrite import write_fit

    files = [str(write_fit(ride(d, end=1500 + 100 * d, seed=d), tmp_path / f"{d}.fit")) for d in range(1, 15)]
    bad = tmp_path / "mal.fit"
    bad.write_bytes(b"nada")
    many = list(measure_files([*files, str(bad)]))  # en varios procesos si hay núcleos
    assert many[-1] is None and [len(m["p"]) for m in many[:-1]] == sorted(len(m["p"]) for m in many[:-1])
    assert many[:2] == list(measure_files(files[:2]))


def test_endpoints(tmp_path):
    from test_web import run_job

    from sk_kst.activities import ActivityStore
    from sk_kst.io.fitwrite import write_fit
    from sk_kst.web.app import create_app

    lib = Library(tmp_path / "lib")
    c = TestClient(create_app(lib))
    assert c.get("/api/climbs").json() == {"climbs": None, "hidden": 0, "pending": 0}
    ActivityStore(lib).import_files([write_fit(ride(d, seed=d), tmp_path / f"{d}.fit") for d in (1, 2, 3)])
    assert c.get("/api/climbs").json()["pending"] == 3
    run_job(c, c.post("/api/climbs/search"))
    out = c.get("/api/climbs").json()
    climb, = out["climbs"]
    assert out["pending"] == 0 and climb["rides"] == 3 and climb["near"] is None
    ends = [climb["path"][0], climb["path"][-1]]
    assert c.post("/api/climbs/hide", json={"ends": ends}).json() == {"climbs": [], "hidden": 1, "pending": 0}
    run_job(c, c.post("/api/climbs/search"))  # otra búsqueda no la resucita
    assert c.get("/api/climbs").json()["climbs"] == []
    whole, = c.post("/api/climbs/hide", json={"ends": None}).json()["climbs"]

    # Un segmento con la primera mitad: se propone el resto, y también se puede descartar.
    act = c.post(f"/api/activities/{whole['activity_id']}/open").json()
    seg = {"track_id": act["track_id"], "start_m": whole["start_m"], "end_m": whole["start_m"] + 500, "name": "Primera"}
    r = c.post("/api/segments", json=seg)
    run_job(c, r) if r.json().get("job") else None
    rest, = c.get("/api/climbs").json()["climbs"]
    assert rest["near"] == {"name": "Primera", "how": "rest"} and rest["length_m"] < whole["length_m"] - 400
    assert c.post("/api/climbs/hide", json={"ends": [rest["path"][0], rest["path"][-1]]}).json()["climbs"] == []
