"""Récords personales."""

from datetime import date

from sk_kst.bests import bests, streak


def ride(day, km=30, **k):
    base = {"id": day, "name": f"Salida {day}", "day": day, "km": km, "gain": km * 10, "moving_s": km * 180, "speed": 20.0,
            "difficulty": 40, "load": 80, "hr": {5: 170, 60: 150}, "climbs": []}
    return base | k


def items(b):
    return {i["key"]: i for g in b["groups"] for i in g["items"]}


def test_all_time_and_last_year():
    rides = [ride("2024-05-01", 90), ride("2026-03-01", 60), ride("2026-06-01", 60), ride("2026-06-02", 10, speed=35.0)]
    got = items(bests(rides, date(2026, 12, 31)))
    assert got["km"]["top"][0]["day"] == "2024-05-01" and got["km"]["recent"]["day"] == "2026-03-01"  # a igualdad, la primera
    assert [e["value"] for e in got["km"]["top"]] == [90, 60, 60, 10]
    assert got["speed"]["top"][0]["value"] == 20.0  # la de 10 km no cuenta para la velocidad
    assert got["hr5"]["top"][0]["value"] == 170 and "hr20" not in got  # sin datos, no sale
    assert not any(k.startswith("climb") for k in got)


def test_old_records_have_no_recent():
    got = items(bests([ride("2020-05-01")], date(2026, 12, 31)))
    assert got["km"]["recent"] is None


def test_weeks_and_months():
    rides = [ride("2026-06-01", 30), ride("2026-06-07", 30), ride("2026-06-08", 50), ride("2026-05-20", 20)]  # lunes 1 a domingo 7
    got = items(bests(rides, date(2026, 6, 30)))
    assert (got["week_km"]["top"][0]["value"], got["week_km"]["top"][0]["start"], got["week_km"]["top"][0]["rides"]) == (60, "2026-06-01", 2)
    assert (got["month_km"]["top"][0]["value"], got["month_km"]["top"][0]["start"]) == (110, "2026-06-01")


def test_climbs_by_duration():
    got = items(bests([ride("2026-06-01", climbs=[[200, 3.5], [900, 2.9], [1000, 2.7]]), ride("2026-06-02", climbs=[[1500, 2.4]])], date(2026, 6, 30)))
    assert [got[k]["top"][0]["value"] for k in ("climb3", "climb8", "climb20")] == [3.5, 2.9, 2.4]


def test_streak():
    days = ["2026-01-05", "2026-01-12", "2026-01-20", "2026-03-02", "2026-03-09"]
    s = streak([ride(d) for d in days], date(2026, 3, 18))
    assert s == {"weeks": 3, "start": "2026-01-05", "end": "2026-01-25", "current": 2}  # esta semana aún no ha salido
    assert streak([ride(d) for d in days], date(2026, 3, 25))["current"] == 0
    assert streak([], date(2026, 3, 25)) is None


def test_endpoint(tmp_path):
    from fastapi.testclient import TestClient
    from test_suggest import ride as hill

    from sk_kst.activities import ActivityStore
    from sk_kst.io.fitwrite import write_fit
    from sk_kst.library import Library
    from sk_kst.web.app import create_app

    lib = Library(tmp_path / "lib")
    c = TestClient(create_app(lib))
    assert c.get("/api/bests").json() == {"groups": [], "streak": None}
    ActivityStore(lib).import_files([write_fit(hill(d), tmp_path / f"{d}.fit") for d in (1, 2)])
    got = items(c.get("/api/bests?sport=bike").json())
    acts = {a["id"]: a for a in c.get("/api/activities").json()["activities"]}
    assert got["km"]["top"][0]["value"] == round(max(a["distance_m"] for a in acts.values()) / 1000, 2) and got["km"]["top"][0]["id"] in acts
    assert c.get("/api/bests?sport=walk").json()["groups"] == []
