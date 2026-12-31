"""Análisis de una actividad: zonas, carga, estilo y subidas."""

from datetime import timedelta

import pytest
from conftest import ROUTE

from sk_kst.analysis import (climb_efforts, climbs, difficulty, effort, find_climbs, find_intervals, hour_power, hr_profile, power_zone, style, training_load,
                             zone_limits, zone_times)
from sk_kst.athlete import estimate_power, hr_for_year, power_for_year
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


def test_long_time_near_the_top_is_hard():
    """Muchas subidas fuertes con bajadas entre medias: la media por hora sola diría «ritmo»."""
    assert style(243, 3.4) == "tempo" and style(243, 3.4, hard_s=77 * 60) == "hard"
    hist = {"165": 77 * 60.0, "130": 125 * 60.0}
    assert effort(hist, HR)["style"] == "hard"
    assert effort({"165": 30 * 60.0, "140": 170 * 60.0}, HR)["style"] != "hard"


def pulse(*blocks):
    """Pulso con su retardo: bloques (minutos, ppm objetivo), una muestra por segundo."""
    out, bpm, t = [], 100.0, 0
    for minutes, target in blocks:
        for _ in range(int(minutes * 60)):
            bpm += (target - bpm) / 35
            out.append((float(t), bpm + (t % 7 - 3) * 0.6))
            t += 1
    return out


def test_find_intervals():
    reps = [b for _ in range(4) for b in ((5.5, 167), (4, 125))]
    found = find_intervals(pulse((35, 135), *reps, (30, 132)), HR)  # llegar suave, 4 × 5:30, volver suave
    assert found["reps"] == 4 and all(270 <= s <= 360 for s in found["seconds"]) and 158 <= found["avg_hr"] <= 168
    assert found["easy_pct"] >= 95
    assert find_intervals(pulse((15, 130), (10, 158), (5, 125), (10, 158), (5, 125), (10, 158), (10, 125)), HR)["reps"] == 3
    # Las mismas series, pero yendo y volviendo fuerte: no es esa sesión.
    assert find_intervals(pulse((35, 150), *reps, (30, 148)), HR) is None
    assert find_intervals(pulse((20, 130), (20, 165), (10, 130), (4, 165), (10, 130), (8, 165), (20, 130)), HR) is None  # subidas dispares
    assert find_intervals(pulse((30, 130), (6, 165), (4, 125), (6, 165), (30, 130)), HR) is None  # dos no son series
    assert find_intervals(pulse((90, 135)), HR) is None and find_intervals([], HR) is None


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


def test_climb_has_its_own_heart_rate_and_power():
    c, = climbs(climb_track(), 80.0)
    assert set(c["hr_hist"]) == {"160"} and c["hr_hist"]["160"] == pytest.approx(c["time_s"], abs=15)
    assert sum(s for s, _ in c["power"]) == pytest.approx(c["time_s"], rel=0.05)
    assert all(w == pytest.approx(c["w_kg"], abs=0.35) for _, w in c["power"])
    assert climb_efforts(climb_track()) == [[c["time_s"], c["w_kg"]]]
    # Con una parada dentro se ve la subida, pero no vale como esfuerzo (ni para los récords ni para el umbral).
    stopped, = climbs(climb_track(stop_s=300))
    assert c["stop_s"] == 0 and stopped["stop_s"] == pytest.approx(300, abs=10) and climb_efforts(climb_track(stop_s=300)) == []


def test_power_threshold_and_zones():
    assert hour_power(3.0, 300) is None  # corta: no dice nada de una hora
    assert hour_power(3.0, 480) == pytest.approx(2.7) and hour_power(3.0, 1200) == pytest.approx(2.85)
    assert hour_power(3.0, 7200) == pytest.approx(3.0)
    assert [power_zone(3 * x, 3) for x in (0.3, 0.6, 0.8, 1.0, 1.1, 1.5)] == [1, 2, 3, 4, 5, 6]
    acts = [{"id": str(i), "started_at": f"2026-0{i + 1}-01"} for i in range(5)] + [{"id": "x", "started_at": "2020-01-01"}]
    eff = {"0": [[3600, 4.0]], "1": [[3600, 2.5], [200, 9.0]], "2": [[3600, 2.45]], "3": [[3600, 2.0]], "4": [[3600, 1.9]], "x": [[3600, 5.0]]}
    est = estimate_power(acts, eff)
    assert est == {"2026": 2.5}  # el 4,0 suelto se descarta, y con una sola salida un año no se estima
    assert power_for_year("2021", est) == 2.5 and power_for_year("2021", {}) is None


def test_difficulty():
    from sk_kst.synth import make_track

    route = [(0.0, 0.0), (20000.0, 0.0)]

    def hilly(grade):  # 1 km de subida, llano y vuelta a bajar, cada 4 km: +500·grade/10 m en total
        def ele(d):
            x = d % 4000
            return min(x, 1000) * grade / 100 if x < 2000 else max(0.0, 3000 - x) * grade / 100
        return difficulty(make_track(route, 5.0, ele=ele))

    assert difficulty(make_track(route, 5.0, ele=lambda d: 100.0)) == 20  # llana: sus kilómetros
    assert hilly(6) == pytest.approx(20 + 3 * 3.5, abs=1)  # 5 subidas de 60 m
    assert hilly(16) == pytest.approx(20 + 8 * 3.5 * 1.8, abs=3)  # en rampas duras, cada metro pesa más
    assert difficulty(make_track(route, 5.0)) is None  # sin altitud


def test_segments_join_the_climbs():
    t = climb_track()  # una sola subida de 0 a 2 km
    whole, = climbs(t)

    def seg(a, b, time_s=300):
        return {"start_m": a, "end_m": b, "time_s": time_s}

    same = climbs(t, 80, [seg(whole["start_m"] + 50, whole["end_m"] - 50, 700)])
    assert len(same) == 1 and same[0]["segment"] == 0 and same[0]["time_s"] == 700  # manda el segmento
    part = climbs(t, 80, [seg(800, 1200)])
    assert [c["segment"] for c in part] == [None, 0] and part[0]["contains"] == [0]
    apart = climbs(t, 80, [seg(0, 200, 80), seg(1900, 2000, 40)])
    assert sum(c["segment"] is not None for c in apart) == 2 and len(apart) == 3


def test_no_watts_on_a_rolling_segment():
    flat = climb_track()

    def ele(d):  # sube al 10 % 350 m y baja al 6 % 150 m, una y otra vez: +26 m netos cada 500 m
        return (d // 500) * 26 + min(d % 500, 350) * 0.10 - max(0, d % 500 - 350) * 0.06

    t = Track("t", "t", [TrackPoint(p.lat, p.lon, ele(d), p.time) for p, d in zip(flat.points, flat.distances())])
    s = next(c for c in climbs(t, 80, [{"start_m": 0, "end_m": 2000, "time_s": 900}]) if c["segment"] == 0)
    assert s["grade"] > 4 and s["w_kg"] is None and 120 < s["gain_m"] < 142  # 104 m netos, 140 subidos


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
    assert ride["climbs"] == [] and ride["hr_profile"][0][1] == 150 and ride["power"] is None
    gym = c.get(f"/api/activities/{acts['strength']}/analysis").json()
    assert gym["effort"]["style"] == "recovery" and gym["climbs"] == [] and gym["hr_profile"] == []
    assert c.put("/api/athlete", json={"weights": [], "hr": {}, "zones": "x"}).status_code == 400
    assert c.get("/api/activities/nada/analysis").status_code == 404


def test_endpoint_gives_zones_of_each_climb(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    import sk_kst.activities as act
    from sk_kst.io.fitwrite import write_fit
    from sk_kst.library import Library
    from sk_kst.web.app import create_app

    base, lib = climb_track(), Library(tmp_path / "lib")
    read = act.read_track  # el escritor de FIT no guarda pulso: se pone al leer
    monkeypatch.setattr(act, "read_track", lambda p: Track("s", "s", [TrackPoint(q.lat, q.lon, q.ele, q.time, 160.0) for q in read(p).points]))
    store = act.ActivityStore(lib)
    files = [write_fit(Track("s", "s", [TrackPoint(p.lat, p.lon, p.ele, p.time + timedelta(days=n)) for p in base.points]), tmp_path / f"{n}.fit")
             for n in range(4)]
    store.import_files(files)
    c = TestClient(create_app(lib))
    c.put("/api/athlete", json={"weights": [{"from": "2020-01", "kg": 80}], "hr": {"2026": HR}})
    r = c.get(f"/api/activities/{store.all()[0]['id']}/analysis").json()
    hill, = r["climbs"]
    assert hill["effort"]["zones_s"][4] > 700 and "hr_hist" not in hill and "power" not in hill
    assert r["power"]["watts"] == pytest.approx(80 * r["power"]["w_kg"], abs=1) and len(r["power"]["limits"]) == 6
    # El umbral sale de esta misma subida (13 minutos): va algo por encima, en la zona 5.
    assert hill["power_zone"] == 5 and sum(hill["power_zones_s"]) == pytest.approx(hill["time_s"], rel=0.05)
    store.set_sport(store.all()[0]["id"], "hike")
    walk = c.get(f"/api/activities/{store.all()[0]['id']}/analysis").json()
    assert walk["power"] is None and walk["climbs"][0]["power_zones_s"] is None and walk["climbs"][0]["effort"]
