"""Forma, fatiga, frescura y rendimiento en los segmentos."""

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from sk_kst.fitness import fill_missing, forecast, performance, series, state, summary
from sk_kst.library import Library

START = date(2025, 1, 1)


def act(n, load, sport="bike", hours=1.0):
    return {"day": (START + timedelta(days=n)).isoformat(), "sport": sport, "hours": hours, "load": load}


def test_constant_training_converges():
    days = series([act(n, 50) for n in range(400)], START + timedelta(days=399))
    assert len(days) == 400
    assert days[-1]["fitness"] == pytest.approx(50, abs=0.1) and days[-1]["fatigue"] == pytest.approx(50, abs=0.1)
    assert days[41]["fitness"] == pytest.approx(50 * 0.632, abs=0.5)  # a las 6 semanas, un 63 %


def test_rest_and_overload():
    rides = [act(n, 60) for n in range(200)]
    rested = series(rides, START + timedelta(days=209))[-1]  # 10 días parado
    assert rested["form"] > 10 and rested["fitness"] < 60
    hard = series(rides + [act(200 + n, 200) for n in range(5)], START + timedelta(days=204))[-1]
    assert hard["form"] < -30 and hard["fitness"] > 60
    # Dos actividades el mismo día suman, y la frescura es la de antes de salir.
    two = series([act(0, 40), act(0, 60)], START)
    assert two[0]["load"] == 100 and two[0]["form"] == 0
    assert series([], START) == []


def test_state_scales_with_fitness():
    assert [state(f, 50) for f in (-40, -15, 0, 15, 40)] == ["overloaded", "loaded", "balanced", "fresh", "idle"]
    assert state(-15, 20) == "overloaded"  # con poca forma, los mismos puntos cansan más


def test_missing_heart_rate_uses_the_usual_of_its_type():
    acts = [act(n, 60, hours=1) for n in range(6)] + [act(7, None, hours=2), act(8, None, "hike", 1.5), act(9, None, "x", 1)]
    out = fill_missing(acts)
    assert not out[0]["estimated"] and [round(a["load"]) for a in out[6:]] == [120, 30, 40] and all(a["estimated"] for a in out[6:])


def ev(*points):
    return {"points": [{"achieved_at": d, "same_hr_s": s} for d, s in points]}


def test_performance_measures_each_segment_against_itself():
    short = ev(*[(f"2025-02-{d:02d}", 300) for d in range(1, 7)], *[(f"2026-02-{d:02d}", 250) for d in range(1, 6)])
    long = ev(*[(f"2025-03-{d:02d}", 1200) for d in range(1, 7)], *[(f"2026-03-{d:02d}", 1000) for d in range(1, 6)])
    quarters, efforts, _ = performance([short, long, ev(("2025-01-01", 1))], START)  # el último tiene muy pocas pasadas
    assert [q["quarter"] for q in quarters] == ["2025-Q1", "2026-Q1"]
    assert len(efforts) == 22 and efforts[0] == ["2025-02-01", 100.0] and efforts[-1] == ["2026-03-05", 120.0]
    assert performance([ev(*[(f"2025-01-0{d}", None) for d in range(1, 8)])], START) == ([], [], None)


def test_performance_now_against_the_best_quarter():
    best = [(f"2025-05-{d:02d}", 250) for d in range(1, 9)]
    usual = [(f"2025-11-{d:02d}", 300) for d in range(1, 9)]
    now = [(f"2026-06-{d:02d}", 280) for d in range(1, 6)]
    _, _, p = performance([ev(*best, *usual, *now)], date(2026, 6, 30))
    assert p["best_quarter"] == "2025-Q2" and p["passes"] == 5 and p["pct"] == round(250 / 280 * 100)
    _, _, p = performance([ev(*usual, *now)], date(2026, 6, 30))
    assert p["pct"] == 100 and p["best_quarter"] is None  # ahora es tu mejor momento
    assert performance([ev(*best, *usual)], date(2026, 6, 30))[2] is None  # nada en los últimos tres meses


def test_summary():
    acts = [a | {"estimated": False} for a in [act(n, 50) for n in range(200)]]
    s = summary(series(acts, START + timedelta(days=380)))
    assert s["state"] == "idle" or s["fitness"] <= 1  # medio año parado
    assert s["peak_pct"] <= 2 and s["performance"] is None
    assert s["peak"] == 50 and s["peak_day"].startswith("2025-07")


def test_forecast_uses_your_own_rides():
    few = fill_missing([act(0, 50), act(3, 80)])
    f = forecast(few, series(few, START + timedelta(days=5)))
    assert f["loads"] == [55, 90, 150] and not f["own"] and f["today_free"]
    many = fill_missing([act(n * 3, 10 * (n + 1)) for n in range(11)] + [act(1, 999, "run"), act(2, 1, hours=0.2)])
    days = series(many, START + timedelta(days=30))
    f = forecast(many, days)
    assert f["loads"] == [55, 60, 90] and f["own"] and not f["today_free"]
    assert (f["fitness"], f["fatigue"], f["day"]) == (days[-1]["fitness"], days[-1]["fatigue"], days[-1]["day"])


def test_endpoint(tmp_path):
    from test_analysis import HR
    from test_sports_athlete import tcx
    from test_web import run_job

    from sk_kst.synth import DEFAULT_START
    from sk_kst.web.app import create_app

    c = TestClient(create_app(Library(tmp_path / "lib")))
    assert c.get("/api/fitness").json()["today"] is None
    files = [("files", (f"{n}.tcx", tcx("WeightTraining", 3600, 165, DEFAULT_START + timedelta(days=n)), "text/xml")) for n in range(3)]
    run_job(c, c.post("/api/activities/import-files", files=files))
    assert c.get("/api/fitness").json()["today"] is None  # sin perfil ni salidas de bici no hay umbral
    c.put("/api/athlete", json={"weights": [], "hr": {"2026": HR}})
    f = c.get("/api/fitness").json()
    # La lista de Actividades enseña la misma carga y el mismo reparto de esfuerzo.
    rows = {r["id"]: r for r in f["activities"] if r["load"] is not None and not r["estimated"]}
    listed = {a["id"]: a for a in c.get("/api/activities").json()["activities"]}
    assert rows and all((listed[i]["load"], listed[i]["zones_s"]) == (r["load"], r["zones_s"]) for i, r in rows.items())
    assert [round(a["load"]) for a in f["activities"]] == [100, 100, 100] and f["activities"][0]["zones_s"][2] > 3500
    assert f["days"][2][1] == 100 and f["quarters"] == [] and f["efforts"] == []


def test_intervals_of_a_month(tmp_path, monkeypatch):
    from test_analysis import HR
    from test_sports_athlete import tcx
    from test_web import run_job

    import sk_kst.web.app as web
    from sk_kst.synth import DEFAULT_START

    monkeypatch.setattr(web, "find_intervals", lambda samples, hr: {"reps": 4, "max": hr["max"]})
    c = TestClient(web.create_app(Library(tmp_path / "lib")))
    run_job(c, c.post("/api/activities/import-files", files=[("files", ("a.tcx", tcx("Biking", 3600, 150, DEFAULT_START), "text/xml"))]))
    month = c.get("/api/activities").json()["activities"][0]["started_at"][:7]
    assert c.get(f"/api/intervals/{month}").json() == {}  # sin pulso máximo no se puede saber
    c.put("/api/athlete", json={"weights": [], "hr": {month[:4]: HR}})
    assert [v["reps"] for v in c.get(f"/api/intervals/{month}").json().values()] == [4]
    assert c.get("/api/intervals/1999-01").json() == {}
    assert c.get(f"/api/intervals/{month}?ride=otra").json() == {}
