"""Paradas dentro de un segmento: el tiempo es el que es, pero no sirven para comparar."""

import json
from datetime import datetime, timedelta, timezone

from sk_kst.evolution import evolution
from sk_kst.library import for_average, without_stops
from sk_kst.metrics import stopped_time
from sk_kst.model import Track, TrackPoint
from sk_kst.recap import recap
from sk_kst.repeats import compare

T0 = datetime(2026, 1, 1, 10, tzinfo=timezone.utc)
STEP = 5 / 111_195  # 5 m hacia el norte


def ride(plan):
    """plan: [(segundos, ¿se mueve?, ¿graba?)]: 5 m/s cuando se mueve."""
    pts, t, lat = [], 0, 41.0
    for secs, moves, records in plan:
        for _ in range(secs):
            t += 1
            lat += STEP if moves else 0
            if records:
                pts.append(TrackPoint(lat, 2.0, 100, T0 + timedelta(seconds=t)))
    return Track("r", "r", pts)


def test_stopped_time():
    go, stay, pause = (100, True, True), lambda s: (s, False, True), lambda s: (s, False, False)
    at = lambda tr, a=0, b=1000: stopped_time(tr, T0 + timedelta(seconds=a), b)  # noqa: E731
    assert at(ride([go, go])) == 0
    assert 55 <= at(ride([go, stay(60), go])) <= 65
    assert 55 <= at(ride([go, pause(60), go])) <= 65  # con pausa automática no hay puntos
    assert at(ride([go, stay(12), go])) == 0  # un pie a tierra
    assert at(ride([go, stay(60), go]), 200, 60) == 0  # la parada fue antes de la pasada
    assert 25 <= at(ride([go, stay(60), go]), 130, 100) <= 35  # y aquí, solo la parte de dentro


def p(day, secs, stop=0, **k):
    return {"achieved_at": f"2026-01-{day:02d}T10:00:00Z", "time_s": secs, "stop_s": stop, "activity_id": f"a{day}", **k}


def test_average_skips_stops():
    days = [p(d, 300 + d) for d in range(1, 8)] + [p(8, 400, 60)]
    assert [x["achieved_at"][8:10] for x in for_average(days)] == ["02", "03", "04", "05", "06", "07"]
    # Si casi todas tienen parada, se usan todas: mejor eso que quedarse sin media.
    few = [p(1, 300), p(2, 310), p(3, 400, 60), p(4, 420, 80)]
    assert without_stops(few) == for_average(few) == few
    assert len(for_average([{"achieved_at": "x", "time_s": 1}])) == 1  # sin saberlo, cuenta


def test_recap_keeps_the_time_and_says_it_does_not_count():
    days = [p(d, 300) for d in range(1, 7)] + [p(7, 380, 68)]
    r = recap(days, "a7")
    assert r["best_s"] == 380 and r["rank"] == 7 and r["best_stop_s"] == 68
    assert r["in_average"] is False and r["average_s"] == r["average_before_s"] == 300
    assert recap([*days[:-1], p(7, 290, 25)], "a7")["is_pr"] is True  # un PR es un PR


def test_evolution_and_repeats_ignore_stops():
    seg = {"profile": {"elev": [0, 100]}, "length_m": 1500, "elev_gain_m": 100}
    days = [p(d, 300, 60 if d == 5 else 0, avg_hr=160) for d in range(1, 7)]
    ev = evolution(days, seg, lambda y: {"max": 185, "rest": 55}, lambda d: None)
    assert [q["same_hr_s"] is None for q in ev["points"]] == [False, False, False, False, True, False]
    assert ev["years"][0]["passes"] == 6 and ev["years"][0]["with_hr"] == 5
    reps = [{"start_s": i * 600, "time_s": s, "stop_s": st, "profile": None} for i, (s, st) in enumerate([(300, 0), (300, 0), (420, 100)])]
    r = compare(reps, [])
    assert r["mean_s"] == 300 and r["trend_pct"] == 0 and [x["stop_s"] for x in r["reps"]] == [0, 0, 100]


def test_old_passes_are_completed(tmp_path):
    """Las guardadas antes de esta versión se completan solas, y la Media 6 se rehace."""
    from fastapi.testclient import TestClient
    from test_suggest import ride as hill
    from test_web import run_job

    from sk_kst.activities import ActivityStore
    from sk_kst.io.fitwrite import write_fit
    from sk_kst.library import Library
    from sk_kst.web.app import create_app

    def with_stop(day):  # la misma subida, parado un minuto a mitad
        tr = hill(day)
        mid = len(tr.points) // 2
        return Track("r", "r", [TrackPoint(q.lat, q.lon, q.ele, q.time + timedelta(seconds=60 if i >= mid else 0)) for i, q in enumerate(tr.points)])

    lib = Library(tmp_path / "lib")
    c, store = TestClient(create_app(lib)), ActivityStore(lib)
    files = [write_fit(hill(d) if d < 5 else with_stop(d), tmp_path / f"{d}.fit") for d in range(1, 6)]
    store.import_files(files)
    first = min(store.all(), key=lambda a: a["started_at"])
    act = c.post(f"/api/activities/{first['id']}/open").json()
    mid = act["length_m"] / 2 if "length_m" in act else 1500
    r = c.post("/api/segments", json={"track_id": act["track_id"], "start_m": mid - 700, "end_m": mid + 700, "name": "Cuesta"})
    run_job(c, r)
    sid = r.json()["segment"]["id"]
    doc = json.loads(lib.passes_path.read_text(encoding="utf-8"))
    mine = doc["passes"][sid]
    assert [bool(x["stop_s"]) for x in mine] == [False] * 4 + [True] and 50 <= mine[-1]["stop_s"] <= 70
    good = lib.records()[sid]["recent"]
    assert len(good) == 4 and all(set(x) == {"time_s", "achieved_at", "source", "time_profile"} for x in good)

    for x in mine:  # como lo dejaba la versión anterior
        x.pop("stop_s"), x.pop("time_profile")
    lib.passes_path.write_text(json.dumps(doc), encoding="utf-8")
    recs = lib.records()
    recs[sid]["recent"] = good[-1:]
    lib._save_records(recs)
    assert len(store.outdated()) == 5
    store.complete_stats()
    assert store.outdated() == [] and lib.records()[sid]["recent"] == good
    detail = c.get(f"/api/segments/{sid}/detail").json()["passes"]
    assert [x["in_average"] for x in detail] == [True] * 4 + [False] and detail[-1]["stop_s"] > 50
