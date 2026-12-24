"""Análisis de una actividad: zonas, carga, estilo y subidas."""

from datetime import timedelta

import pytest
from conftest import ROUTE

from sk_kst.analysis import climbs, effort, find_climbs, hr_profile, style, training_load, zone_limits, zone_times
from sk_kst.athlete import hr_for_year
from sk_kst.model import Track, TrackPoint
from sk_kst.synth import DEFAULT_START

HR = {"max": 185, "threshold": 165, "rest": 53}


def test_zone_limits():
    assert zone_limits(HR) == [119, 132, 145, 159, 172]  # Karvonen
    assert zone_limits(HR, "max") == [92, 111, 130, 148, 166]
    assert zone_limits(HR, "threshold") == [0, 134, 148, 155, 165]


def test_zone_times_and_load():
    hist = {"100": 60.0, "118": 60.0, "119": 60.0, "150": 600.0, "185": 30.0}
    assert zone_times(hist, zone_limits(HR)) == [120, 60, 0, 600, 0, 30]
    assert training_load({"165": 3600.0}, HR) == pytest.approx(100)  # una hora a umbral
    assert training_load({"165": 1800.0}, HR) == pytest.approx(50)
    assert training_load({"53": 3600.0}, HR) == 0
    # Una hora suave carga mucho menos que en proporción a su pulso.
    assert training_load({"125": 3600.0}, HR) < 40
    assert effort({"150": 30.0}, HR) is None


@pytest.mark.parametrize("load,hours,expected", [
    (30, 1, "recovery"), (50, 1, "easy"), (150, 3, "endurance"), (210, 3, "tempo"), (80, 1, "hard")])
def test_style(load, hours, expected):
    assert style(load, hours) == expected


def test_find_climbs_forgives_dips_and_ignores_bumps():
    step = 25
    up = [k * step * 0.08 for k in range(41)]  # 1 km al 8 %: +80 m
    dip = [up[-1] - k * 1.0 for k in range(1, 6)]  # bajada de 5 m
    again = [dip[-1] + k * step * 0.08 for k in range(1, 41)]
    down = [again[-1] - k * 2.0 for k in range(1, 60)]
    bump = [down[-1] + k * 2.0 for k in range(1, 6)] + [down[-1]] * 40  # repecho de 10 m
    found = find_climbs([0.0] * 80 + up + dip + again + down + bump)
    assert len(found) == 1
    a, b = found[0]
    assert abs(a - 80) <= 5 and abs(b - (80 + 41 + 5 + 39)) <= 2
    assert find_climbs([0.0] * 50) == [] and find_climbs([0.0]) == []


def climb_track(stop_s=0):
    """2 km de subida al 6 % a 2,5 m/s con pulso de 160, y una parada opcional a mitad."""
    from sk_kst.synth import make_track

    flat = make_track(ROUTE, 2.5)
    out, extra = [], 0
    for i, (p, d) in enumerate(zip(flat.points, flat.distances())):
        if d > 2000:
            break
        out.append(TrackPoint(p.lat, p.lon, 100 + d * 0.06, p.time + timedelta(seconds=extra), 160.0))
        if stop_s and not extra and d > 1000:
            extra = stop_s
            out += [TrackPoint(p.lat, p.lon, 100 + d * 0.06, p.time + timedelta(seconds=s), 160.0) for s in range(1, stop_s)]
    return Track("s", "s", out)


def test_climb_pace_and_watts():
    c, = climbs(climb_track(), 80.0)
    assert c["grade"] == pytest.approx(6, abs=0.3) and c["avg_hr"] == 160
    assert c["vam"] == pytest.approx(540, rel=0.03)  # 2,5 m/s · 6 % · 3600
    assert c["w_kg"] == pytest.approx(540 / 260, abs=0.1) and c["watts"] == pytest.approx(166, abs=6)
    stopped, = climbs(climb_track(stop_s=300), None)
    assert stopped["time_s"] == pytest.approx(c["time_s"], abs=12) and stopped["watts"] is None
    assert climbs(Track("v", "v", [TrackPoint(41, 2, 5.0)])) == []


def test_hr_profile():
    prof = hr_profile(climb_track(), 50)
    assert prof[0] == [25, 160] and len(prof) in (40, 41)


def test_new_year_keeps_previous_values():
    manual = {"2026": {"max": 185, "rest": 53}}
    est = {"2026": {"max": 184, "threshold": 165, "rides": 50}}
    assert hr_for_year("2027", manual, est) == HR  # aún sin salidas suficientes
    # Con salidas ya de 2027, el umbral pasa a ser el suyo y el máximo escrito sigue pesando.
    est["2027"] = {"max": 178, "threshold": 162, "rides": 10}
    assert hr_for_year("2027", manual, est) == {"max": 184, "threshold": 162, "rest": 53}
    assert hr_for_year("2020", {"2020": {"rest": 180}}, est) is None  # valores imposibles


def test_analysis_endpoint(tmp_path):
    from fastapi.testclient import TestClient

    from sk_kst.library import Library
    from sk_kst.web.app import create_app
    from test_sports_athlete import tcx
    from test_web import run_job

    c = TestClient(create_app(Library(tmp_path / "lib")))
    pos = [(41.5 + k * 0.0002, 2.1) for k in range(400)]
    files = [("files", ("ruta.tcx", tcx("Biking", 2000, 150, positions=pos), "text/xml")),
             ("files", ("pesas.tcx", tcx("WeightTraining", 1800, 110, DEFAULT_START + timedelta(days=1)), "text/xml"))]
    run_job(c, c.post("/api/activities/import-files", files=files))
    acts = {a["sport"]: a["id"] for a in c.get("/api/activities").json()["activities"]}
    assert c.get(f"/api/activities/{acts['bike']}/analysis").json()["effort"] is None  # sin máximo ni umbral
    c.put("/api/athlete", json={"weights": [], "hr": {"2026": HR}, "zones": "karvonen"})
    ride = c.get(f"/api/activities/{acts['bike']}/analysis").json()
    assert ride["effort"]["limits"] == [119, 132, 145, 159, 172] and ride["effort"]["zones_s"][3] > 1900
    assert ride["climbs"] == [] and ride["hr_profile"][0][1] == 150
    gym = c.get(f"/api/activities/{acts['strength']}/analysis").json()
    assert gym["effort"]["style"] == "recovery" and gym["climbs"] == [] and gym["hr_profile"] == []
    assert c.put("/api/athlete", json={"weights": [], "hr": {}, "zones": "x"}).status_code == 400
    assert c.get("/api/activities/nada/analysis").status_code == 404
