"""Varias pasadas por el mismo segmento en una salida."""

from datetime import timedelta

from fastapi.testclient import TestClient

from sk_kst.library import Library
from sk_kst.repeats import compare, other_days, trend_pct


def test_trend_does_not_hang_on_one_effort():
    assert trend_pct([300, 300, 300, 300]) == 0
    assert 6 < trend_pct([306, 318, 322, 330]) < 8
    assert trend_pct([330, 320, 310]) < -5
    assert abs(trend_pct([300, 330, 330, 300])) < 0.1  # peores en medio: ni sube ni baja
    assert trend_pct([300, 315]) > 4


def test_compare():
    efforts = [{"start_s": 100, "time_s": 60.0, "profile": [0, 20, 40, 60]}, {"start_s": 400, "time_s": 66.0, "profile": [0, 25, 45, 66]}]
    hr = [(s, 160 if 100 <= s <= 160 or 400 <= s <= 466 else 110) for s in range(0, 600)] + [(130, 250)]  # y un fallo del sensor
    r = compare(efforts, hr)
    a, b = r["reps"]
    assert (a["avg_hr"], a["max_hr"], a["rest_s"], a["rest_hr"]) == (160, 160, None, None)
    assert b["rest_s"] == 240 and b["rest_hr"] == 110
    assert a["gap"] == [0, 0, 0, 0] and b["gap"] == [0, 5, 5, 6]
    assert r["mean_hr"] == 160 and r["mean_s"] == 63 and r["trend_pct"] > 9
    assert compare(efforts, [])["reps"][0]["avg_hr"] is None


def test_other_days():
    def p(day, act, s, hr=None):
        return {"achieved_at": f"2026-01-{day:02d}T10:00:00Z", "activity_id": act, "time_s": s, "avg_hr": hr}

    passes = [p(1, "a", 300, 150), p(1, "a", 310, 160), p(2, "b", 290), p(3, "c", 280), p(3, "c", 290), p(4, "yo", 1), p(4, "yo", 2), p(5, None, 1), p(5, None, 2)]
    got = other_days(passes, "yo")
    assert [d["activity_id"] for d in got] == ["c", "a"]
    assert got[1]["mean_s"] == 305 and got[1]["avg_hr"] == 155 and got[0]["avg_hr"] is None


def test_endpoint(tmp_path):
    from test_suggest import ride

    from sk_kst.activities import ActivityStore
    from sk_kst.io.fitwrite import write_fit
    from sk_kst.model import Track, TrackPoint
    from sk_kst.web.app import create_app
    from test_web import run_job

    def session(day):  # subir, volver y subir otra vez, más despacio
        up, down, again = ride(day, seed=1), ride(day, seed=2, reverse=True), ride(day, seed=3)
        pts, t0 = list(up.points), up.points[0].time
        for part, pace in ((down, 3), (again, 8)):
            t0 = pts[-1].time
            pts += [TrackPoint(q.lat, q.lon, q.ele, t0 + timedelta(seconds=pace * (n + 1))) for n, q in enumerate(part.points)]
        return Track("r", "r", pts)

    lib = Library(tmp_path / "lib")
    c = TestClient(create_app(lib))
    ActivityStore(lib).import_files([write_fit(session(d), tmp_path / f"{d}.fit") for d in (1, 2)] + [write_fit(ride(3), tmp_path / "3.fit")])
    acts = c.get("/api/activities").json()["activities"]
    act = c.post(f"/api/activities/{acts[0]['id']}/open").json()
    r = c.post("/api/segments", json={"track_id": act["track_id"], "start_m": 1000, "end_m": 2000, "name": "Cuesta"})
    if r.json().get("job"):
        run_job(c, r)
    one = c.get(f"/api/activities/{acts[1]['id']}").json()
    rep, = one["repeats"]
    assert rep["name"] == "Cuesta" and len(rep["reps"]) == 2 and rep["trend_pct"] > 20
    assert len(rep["reps"][1]["gap"]) > 30 and [len(o["times_s"]) for o in rep["others"]] == [2]
    assert c.get(f"/api/activities/{acts[0]['id']}").json()["repeats"] == []  # una sola pasada
