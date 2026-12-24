"""Salidas parecidas y comparación de dos por lo que tienen en común."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from sk_kst.activities import ActivityStore
from sk_kst.library import Library
from sk_kst.model import Track, TrackPoint
from sk_kst.similar import RouteShape, compare, route_cells, similarity
from sk_kst.synth import DEFAULT_START, make_track


def path(*xy):
    """Ruta por puntos en metros."""
    return [(float(x), float(y)) for x, y in xy]


LOOP = path((0, 0), (3000, 0), (3000, 2000), (0, 2000), (0, 300))
DETOUR = path((0, 0), (1200, 0), (1200, -900), (1800, -900), (1800, 0), (3000, 0), (3000, 2000), (0, 2000), (0, 300))


def ride(route, speed, day=0, hr=150.0, noise=0.5, seed=1):
    t = make_track(route, speed, start_time=DEFAULT_START + timedelta(days=day), noise_m=noise, seed=seed)
    return Track(t.name, t.source, [TrackPoint(p.lat, p.lon, 100.0, p.time, hr) for p in t.points])


def shape(t):
    return RouteShape(route_cells(t))


def test_similarity():
    a = shape(ride(LOOP, 5))
    assert similarity(a, shape(ride(LOOP, 7, seed=9))) > 0.97  # el ruido del GPS no importa
    assert 0.75 < similarity(a, shape(ride(DETOUR, 5))) < 0.95
    assert similarity(a, shape(ride(path((8000, 0), (9000, 4000)), 5))) == 0
    assert similarity(a, RouteShape([])) == 0


def test_compare_same_route():
    r = compare(ride(LOOP, 5, hr=150), ride(LOOP, 4, hr=160, seed=4))
    length = ride(LOOP, 5, noise=0).length_m
    assert r["common_m"] == pytest.approx(length, rel=0.02) and r["share_a"] > 0.97 and len(r["sections"]) == 1
    assert r["a_s"] == pytest.approx(length / 5, rel=0.03) and r["b_s"] == pytest.approx(length / 4, rel=0.03)
    assert (r["a_hr"], r["b_hr"]) == (150, 160)
    assert r["delta"][-1][1] == pytest.approx(length / 5 - length / 4, rel=0.05)  # negativo: A, más rápida


def test_detour_and_stops_do_not_count():
    a, b = ride(LOOP, 5), ride(DETOUR, 5, seed=3)
    r = compare(a, b)
    assert r["share_a"] > 0.8 and len(r["sections"]) == 2
    assert abs(r["a_s"] - r["b_s"]) < 15  # al mismo ritmo: el rodeo de B no la hace más lenta
    p = a.points[600]
    stop = [TrackPoint(p.lat, p.lon, p.ele, p.time + timedelta(seconds=s), p.hr) for s in range(1, 600)]
    late = [TrackPoint(q.lat, q.lon, q.ele, q.time + timedelta(seconds=600), q.hr) for q in a.points[601:]]
    stopped = Track("s", "s", a.points[:601] + stop + late)
    r = compare(stopped, ride(LOOP, 5, seed=5))
    assert abs(r["a_s"] - r["b_s"]) < 25


def test_out_and_back_and_opposite_direction():
    there = path((0, 0), (4000, 0))
    back = path((0, 0), (4000, 0), (4000, 15), (0, 15))  # ida y vuelta por el mismo camino
    r = compare(ride(back, 5), ride(back, 6, seed=2))
    assert r["share_a"] > 0.95  # la ida se empareja con la ida y la vuelta con la vuelta
    assert compare(ride(there, 5), ride(there[::-1], 5)) is None


def test_compare_climbs():
    climbs = [{"start_m": 500, "end_m": 1500}, {"start_m": 1000, "end_m": 2500}]
    r = compare(ride(LOOP, 5), ride(DETOUR, 4, seed=3), climbs)
    assert r["climbs"] == []  # en las dos cae el rodeo de B
    r = compare(ride(LOOP, 5, hr=150), ride(LOOP, 4, hr=140, seed=3), climbs)
    assert [c["climb"] for c in r["climbs"]] == [0, 1]
    c = r["climbs"][0]
    assert c["a_s"] == pytest.approx(200, abs=8) and c["b_s"] == pytest.approx(250, abs=8) and (c["a_hr"], c["b_hr"]) == (150, 140)


def test_store_and_endpoints(tmp_path):
    from test_sports_athlete import tcx

    from sk_kst.io.fitwrite import write_fit
    from sk_kst.web.app import create_app

    lib = Library(tmp_path / "lib")
    store = ActivityStore(lib)
    far = ride(path((20000, 0), (23000, 3000)), 5, day=3)
    files = [write_fit(t, tmp_path / f"{n}.fit") for n, t in
             (("a", ride(LOOP, 5)), ("b", ride(LOOP, 6, day=1, seed=2)), ("c", ride(DETOUR, 5, day=2)), ("d", far))]
    (tmp_path / "gym.tcx").write_bytes(tcx("WeightTraining", 1800, start=DEFAULT_START + timedelta(days=4)))
    store.import_files([*files, tmp_path / "gym.tcx"])
    ids = {a["original_name"][0]: a["id"] for a in store.all()}
    assert [a["id"] for a, _ in store.similar(ids["a"])] == [ids["b"], ids["c"]]
    store.set_sport(ids["b"], "hike")  # solo se compara con las del mismo tipo
    assert [a["id"] for a, _ in store.similar(ids["a"])] == [ids["c"]]
    store.set_sport(ids["b"], None)

    c = TestClient(create_app(lib))
    s = c.get(f"/api/activities/{ids['a']}/similar").json()
    assert s["activity"]["id"] == ids["a"] and s["similar"][0]["share"] > 0.95
    r = c.get(f"/api/activities/{ids['a']}/compare/{ids['b']}").json()
    assert r["result"]["a_s"] > r["result"]["b_s"] and len(r["other"]) > 3 and r["track"]["points"]
    assert c.get(f"/api/activities/{ids['a']}/compare/{ids['d']}").json()["result"] is None
    assert c.get(f"/api/activities/{ids['a']}/compare/{ids['g']}").status_code == 400
    assert c.get(f"/api/activities/{ids['g']}/similar").json()["similar"] == []
    assert c.get("/api/activities/nada/similar").status_code == 404
