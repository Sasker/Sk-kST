"""Tipo de actividad, tiempo en movimiento, pulso y perfil deportivo."""

from datetime import timedelta

import pytest
from conftest import ROUTE

from sk_kst.activities import ActivityStore
from sk_kst.athlete import Athlete, AthleteError, estimate_hr, hr_for_year
from sk_kst.io.fitwrite import write_fit
from sk_kst.library import Library
from sk_kst.metrics import best_average, hr_histogram, hr_metrics, hr_peak, moving_time
from sk_kst.model import Track, TrackPoint
from sk_kst.sports import detect
from sk_kst.synth import DEFAULT_START, make_track


def tcx(sport: str, seconds: int, hr: int = 110, start=DEFAULT_START, positions=None) -> bytes:
    pts = []
    for s in range(0, seconds, 5):
        pos = ""
        if positions:
            lat, lon = positions[s // 5]
            pos = f"<Position><LatitudeDegrees>{lat}</LatitudeDegrees><LongitudeDegrees>{lon}</LongitudeDegrees></Position>"
        at = (start + timedelta(seconds=s)).strftime("%Y-%m-%dT%H:%M:%SZ")
        pts.append(f"<Trackpoint><Time>{at}</Time>{pos}<HeartRateBpm><Value>{hr}</Value></HeartRateBpm></Trackpoint>")
    return (f'<TrainingCenterDatabase><Activities><Activity Sport="{sport}"><Lap><Track>{"".join(pts)}</Track></Lap>'
            "</Activity></Activities></TrainingCenterDatabase>").encode()


@pytest.mark.parametrize("declared,gps,expected", [
    ("Biking", True, "bike"), ("cycling/generic", True, "bike"), ("Ride", False, "indoor"),
    ("cycling/indoor_cycling", True, "indoor"), ("walking/casual_walking", True, "hike"), ("Walk", True, "hike"),
    ("training/strength_training", False, "strength"), ("training/flexibility_training", False, "workout"),
    ("Workout", False, "workout"), ("run", True, "run"), (None, False, "workout"), (None, True, "bike"),
])
def test_detect_declared(declared, gps, expected):
    assert detect(declared, gps, 20000, 3600) == expected


def test_detect_by_speed_when_undeclared():
    assert detect("generic/generic", True, 4000, 3600) == "hike"
    assert detect("Other", True, 15000, 3600) == "bike"
    assert detect("Biking", True, 4000, 3600) == "bike"  # lo que dice el fichero manda: paseo con niños


def test_moving_time_with_positions_every_two_seconds():
    """El Polar graba cada segundo pero cambia la posición cada dos: no son paradas."""
    ride = make_track(ROUTE, 5.0)
    polar = Track("p", "p", [TrackPoint(*(lambda q: (q.lat, q.lon))(ride.points[i - i % 2]), None, p.time) for i, p in enumerate(ride.points)])
    total = (ride.points[-1].time - ride.points[0].time).total_seconds()
    assert moving_time(polar) == pytest.approx(total, rel=0.02)
    # Y una parada de verdad de 5 minutos sí se descuenta.
    k = len(ride.points) // 2
    p = ride.points[k]
    stop = [TrackPoint(p.lat, p.lon, None, p.time + timedelta(seconds=s)) for s in range(1, 301)]
    rest = [TrackPoint(q.lat, q.lon, None, q.time + timedelta(seconds=300)) for q in ride.points[k + 1:]]
    assert moving_time(Track("s", "s", ride.points[:k + 1] + stop + rest)) == pytest.approx(total, abs=12)


def test_heart_rate_metrics():
    samples = [(float(s), 150.0 if s < 1800 else 170.0) for s in range(3601)] + [(5000.0, 120.0), (5001.0, 120.0)]
    hist = hr_histogram(samples)
    assert hist["150"] == 1800 and hist["170"] == 1800 and hist["120"] == 1  # el hueco no cuenta
    assert hr_peak({"150": 100.0, "199": 1.0}) == 150  # un pico de un segundo es ruido
    assert best_average(samples, 1200) == 170 and best_average(samples, 3600) == pytest.approx(160, abs=0.2)
    assert hr_metrics(make_track(ROUTE, 8.0)) is None


def test_import_without_gps_and_manual_type(tmp_path):
    lib = Library(tmp_path / "lib")
    store = ActivityStore(lib)
    (tmp_path / "pesas.tcx").write_bytes(tcx("WeightTraining", 1800))
    (tmp_path / "corta.tcx").write_bytes(tcx("Workout", 60, start=DEFAULT_START + timedelta(days=1)))
    r = store.import_files([tmp_path / "pesas.tcx", tmp_path / "corta.tcx"])
    assert len(r.added) == 1 and r.no_time == ["corta.tcx"] and r.errors == []
    a = store.all()[0]
    assert a["bbox"] is None and a["distance_m"] == 0 and a["sport_auto"] == "strength" and a["avg_hr"] == 110
    assert store.metrics()[a["id"]]["hr_hist"] == {"110": 1795.0}
    assert store.set_sport(a["id"], "workout")["sport"] == "workout"
    store.complete_stats()
    assert store.all()[0]["sport"] == "workout"
    assert "sport" not in store.set_sport(a["id"], None)
    with pytest.raises(ValueError):
        store.set_sport(a["id"], "ajedrez")


def test_watch_copy_without_gps_of_a_recorded_ride_is_a_duplicate(tmp_path):
    store = ActivityStore(Library(tmp_path / "lib"))
    ride = write_fit(make_track(ROUTE, 3.0), tmp_path / "salida.fit")
    (tmp_path / "reloj.tcx").write_bytes(tcx("Workout", 400, start=DEFAULT_START + timedelta(seconds=90)))
    r = store.import_files([ride, tmp_path / "reloj.tcx"])
    assert len(r.added) == 1 and [f for f, _ in r.duplicates] == ["reloj.tcx"]


def test_gpx_with_points_without_position(tmp_path):
    """Relojes que graban pulso sin señal, o rodillo exportado a GPX: un punto sin posición no lo invalida."""
    from sk_kst.io import read_track

    def pt(s, pos="", hr=120):
        at = (DEFAULT_START + timedelta(seconds=s)).strftime("%Y-%m-%dT%H:%M:%SZ")
        return f"<trkpt{pos}><time>{at}</time><extensions><gpxtpx:hr>{hr}</gpxtpx:hr></extensions></trkpt>"

    def gpx(points, kind):
        return ('<gpx version="1.1" creator="x" xmlns="http://www.topografix.com/GPX/1/1" xmlns:gpxtpx="http://g/x"><trk>'
                f"<type>{kind}</type><trkseg>{points}</trkseg></trk></gpx>")

    mixed = tmp_path / "paseo.gpx"
    mixed.write_text(gpx("".join(pt(s, f' lat="{41 + s * 1e-5}" lon="2"') for s in range(0, 600, 10)) + pt(5) + pt(3), "walk"), encoding="utf-8")
    t = read_track(mixed)
    assert len(t.points) == 60 and [hr for _, hr in t.bare] == [120, 120] and t.bare[0][0] < t.bare[1][0]
    indoor = tmp_path / "rodillo.gpx"
    indoor.write_text(gpx("".join(pt(s) for s in range(0, 1800, 5)), "virtualride"), encoding="utf-8")
    store = ActivityStore(Library(tmp_path / "lib"))
    r = store.import_files([indoor, mixed])
    assert r.errors == [] and {a["sport_auto"] for a in r.added} == {"indoor", "hike"}


def test_previously_discarded_files_are_read_again(tmp_path):
    store = ActivityStore(Library(tmp_path / "lib"))
    f = tmp_path / "pesas.tcx"
    f.write_bytes(tcx("Workout", 1800))
    r = store.import_files([f])
    act = r.added[0]
    store.remove_copy(act["id"], "no_time")  # como lo dejaba la versión anterior
    doc = store._load()
    doc.pop("skipped_v")
    store._write(doc)
    assert len(store.import_files([f]).added) == 1
    assert store.import_files([f]).known == 1


def test_type_change_removes_and_restores_segment_passes(tmp_path, segment):
    lib = Library(tmp_path / "lib")
    lib.save_segment(segment, {"source": "test"})
    store = ActivityStore(lib)
    files = [write_fit(make_track(ROUTE, v, start_time=DEFAULT_START + timedelta(days=d)), tmp_path / f"{d}.fit")
             for d, v in enumerate((8.0, 10.0, 9.0))]
    store.import_files(files)
    sid, ver = segment["id"], segment["version"]
    before = lib.records()[sid]
    fast = next(a for a in store.all() if a["original_name"] == "1.fit")
    store.set_sport(fast["id"], "hike")
    rec = lib.records()[sid]
    assert len(lib.passes(sid, ver)) == 2 and len(rec["recent"]) == 2
    assert rec["time_s"] == min(p["time_s"] for p in lib.passes(sid, ver)) > before["time_s"]
    assert store.scan_segment(segment).passes_added == 0  # marcada como caminata, no vuelve a entrar
    store.set_sport(fast["id"], None)
    after = lib.records()[sid]
    assert (after["time_s"], after["achieved_at"]) == (before["time_s"], before["achieved_at"])
    assert [p["time_s"] for p in after["recent"]] == [p["time_s"] for p in before["recent"]]
    assert len(lib.passes(sid, ver)) == 3


def test_athlete_periods_and_estimates(tmp_path):
    at = Athlete(Library(tmp_path / "lib"))
    assert at.weight_at("2020-01-01") is None
    at.save([{"from": "2018-02", "kg": 82}, {"from": "2017-08", "kg": 80}], {"2020": {"max": 185, "rest": 50}})
    assert [at.weight_at(d) for d in ("2016-01-01", "2017-08-31", "2018-01-31", "2018-02-01", "2026-05-05")] == [80, 80, 80, 82, 82]
    for bad in ([{"from": "2018", "kg": 80}], [{"from": "2018-01", "kg": 5}], [{"from": "2018-01", "kg": 80}] * 2):
        with pytest.raises(AthleteError):
            at.save(bad, {})
    with pytest.raises(AthleteError):
        at.save([], {"2020": {"max": 160, "threshold": 170}})
    acts = [{"id": str(i), "started_at": f"2021-01-{i + 1:02d}"} for i in range(20)]
    m = {str(i): {"hr_peak": 180 if i else 220, "hr_best20": 170.0, "hr_best60": 158.0} for i in range(20)}
    est = estimate_hr(acts, m)
    # El máximo del año cuenta aunque sea de una sola salida, si otra se le acerca; y vale dos años más.
    m2 = {str(i): m[str(i)] | {"hr_peak": {0: 183, 1: 181}.get(i, 176)} for i in range(20)}
    m2 |= {f"b{i}": {"hr_peak": 170} for i in range(10)}
    later = acts + [{"id": f"b{i}", "started_at": f"2023-01-{i + 1:02d}"} for i in range(10)]
    assert {y: v["max"] for y, v in estimate_hr(later, m2).items()} == {"2021": 183, "2023": 182}
    assert est == {"2021": {"max": 180, "threshold": 162, "rides": 20}}  # el 220 suelto se descarta
    manual = at.load()["hr"]
    assert hr_for_year("2020", manual, est) == {"max": 185, "threshold": 162, "rest": 50}
    assert hr_for_year("2021", manual, est) == {"max": 184, "threshold": 162, "rest": 50}  # el 185 escrito en 2020
    assert hr_for_year("2024", {}, {}) is None


def test_gpx_type_outside_the_standard_place(tmp_path):
    from sk_kst.io import read_track

    f = tmp_path / "reloj.gpx"
    f.write_text('<gpx version="1.1" creator="x" xmlns="http://www.topografix.com/GPX/1/1"><trk><trkseg>'
                 '<trkpt lat="41" lon="2"><time>2022-01-01T10:00:00Z</time></trkpt></trkseg></trk>'
                 "<type><![CDATA[walk]]></type></gpx>", encoding="utf-8")
    assert read_track(f).sport == "walk"


def test_goals(tmp_path):
    from fastapi.testclient import TestClient

    from sk_kst.web.app import create_app

    c = TestClient(create_app(Library(tmp_path / "lib")))
    put = lambda **k: c.put("/api/goals", json={"year": "2027", "metric": "km", **k})  # noqa: E731
    assert c.get("/api/fitness").json()["goals"] == {}  # también sin pulso ni actividades
    assert put(value=2500).json() == {"2027": {"all": {"km": 2500}}}
    assert put(sport="bike", metric="hours", value=150).json() == {"2027": {"all": {"km": 2500}, "bike": {"hours": 150}}}
    # Guardar el perfil o los consejos no los borra, ni al revés.
    c.put("/api/plan", json={"improve": True, "days": 3, "place": "any"})
    c.put("/api/athlete", json={"weights": [{"from": "2020-01", "kg": 80}], "hr": {}})
    goals = put(metric="gain", value=30000).json()
    assert goals["2027"]["all"] == {"km": 2500, "gain": 30000}
    assert c.get("/api/athlete").json()["weights"] == [{"from": "2020-01", "kg": 80}]
    # Sin valor o con cero se quita, sin dejar huecos vacíos.
    put(value=None), put(metric="gain", value=0)
    assert put(sport="bike", metric="hours").json() == {} == c.get("/api/fitness").json()["goals"]
    for bad in ({"year": "27", "value": 1}, {"metric": "x", "value": 1}, {"sport": "x", "value": 1}):
        assert put(**bad).status_code == 400
    assert put(value=-5).status_code == 422
