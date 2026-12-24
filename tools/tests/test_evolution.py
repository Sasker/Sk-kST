"""Evolución de un segmento: tiempos al mismo pulso, por año."""

from datetime import timedelta

import pytest
from conftest import ROUTE

from sk_kst.activities import ActivityStore
from sk_kst.evolution import evolution
from sk_kst.io.fitwrite import write_fit
from sk_kst.library import Library
from sk_kst.metrics import average_hr
from sk_kst.model import Track, TrackPoint
from sk_kst.synth import DEFAULT_START, make_track

HR = {"max": 185, "threshold": 165, "rest": 55}
CLIMB = {"length_m": 1000.0, "elev_gain_m": 60.0, "profile": {"step_m": 25.0, "elev": [k * 1.5 for k in range(41)]}}


def passes(year: int, times_hr, month=6):
    return [{"achieved_at": f"{year}-{month:02d}-{i + 1:02d}T08:00:00Z", "time_s": t, "avg_hr": h, "activity_id": "a"}
            for i, (t, h) in enumerate(times_hr)]


def run(ps, seg=CLIMB, hr=HR, kg=80.0):
    return evolution(ps, seg, lambda y: hr, lambda d: kg)


def test_same_time_with_lower_heart_rate_is_better():
    ev = run(passes(2025, [(300, 165)] * 5) + passes(2026, [(300, 155)] * 5))
    assert ev["ref_hr"] == 155  # el pulso habitual del último año
    y25, y26 = ev["years"]
    assert y26["same_hr_s"] == 300 and y25["same_hr_s"] == pytest.approx(300 * 110 / 100)
    c = ev["change"]
    assert c["trend"] == "better" and c["pct"] == pytest.approx(9.1, abs=0.1) and c["best_year"] == "2026"


def test_watts_only_on_clean_climbs():
    ev = run(passes(2026, [(360, 160)] * 3))
    assert ev["years"][0]["w_kg"] == pytest.approx(600 / 260, abs=0.1) and ev["years"][0]["watts"] == pytest.approx(185, abs=2)
    rolling = CLIMB | {"elev_gain_m": 90.0}
    assert run(passes(2026, [(360, 160)] * 3), rolling)["years"][0]["w_kg"] is None
    assert run(passes(2026, [(360, 160)] * 3), kg=None)["years"][0]["watts"] is None


def test_few_or_missing_data():
    assert run(passes(2026, [(300, None)] * 5)) is None
    few = run(passes(2025, [(300, 160)] * 3) + passes(2026, [(280, 160)] * 5))
    assert few["change"]["trend"] is None and few["change"]["before_s"] is None  # con 3 pasadas no se juzga
    assert run(passes(2026, [(300, 160)] * 2))["change"] is None
    easy = run(passes(2026, [(300, 160)] * 4 + [(600, 100)]))  # un paseo no cuenta
    assert easy["points"][-1]["same_hr_s"] is None and easy["years"][0]["with_hr"] == 4
    assert run(passes(2026, [(300, 160)] * 4), hr=None)["change"] is None  # sin pulso máximo ni umbral
    same = run(passes(2025, [(300, 160)] * 5) + passes(2026, [(295, 160)] * 5))
    assert same["change"]["trend"] == "same"


def with_hr(track, bpm):
    return Track(track.name, track.source, [TrackPoint(p.lat, p.lon, p.ele, p.time, bpm) for p in track.points])


def test_average_hr_needs_coverage():
    t = with_hr(make_track(ROUTE, 8.0), 150.0)
    assert average_hr(t, t.points[10].time, 60) == 150
    holes = Track("h", "h", [p if i % 60 < 20 else TrackPoint(p.lat, p.lon, p.ele, p.time) for i, p in enumerate(t.points)])
    assert average_hr(holes, holes.points[0].time, 120) is None


def test_passes_keep_their_heart_rate(tmp_path, segment, monkeypatch):
    lib = Library(tmp_path / "lib")
    lib.save_segment(segment, {"source": "test"})
    store = ActivityStore(lib)
    f = write_fit(make_track(ROUTE, 8.0, start_time=DEFAULT_START + timedelta(days=1)), tmp_path / "a.fit")
    # El escritor de FIT no guarda pulso: se lo ponemos al leer.
    import sk_kst.activities as act

    read = act.read_track
    monkeypatch.setattr(act, "read_track", lambda p: with_hr(read(p), 152.0))
    store.import_files([f])
    sid, ver = segment["id"], segment["version"]
    assert lib.passes(sid, ver)[0]["avg_hr"] == 152 and store.outdated() == []

    # Una pasada guardada por una versión anterior, sin pulso: se completa sola.
    ps = lib._load_passes()
    ps[sid][0].pop("avg_hr")
    lib._save_passes(ps)
    assert len(store.outdated()) == 1
    store.complete_stats()
    assert lib.passes(sid, ver)[0]["avg_hr"] == 152 and store.outdated() == []

    # Sin pulso en el fichero queda anotado como «no tiene», para no volver a leerlo.
    ps = lib._load_passes()
    ps[sid][0].pop("avg_hr")
    lib._save_passes(ps)
    monkeypatch.setattr(act, "read_track", read)
    store.complete_stats()
    assert lib.passes(sid, ver)[0]["avg_hr"] is None and store.outdated() == []
    assert "avg_hr" not in lib.records()[sid]  # al Karoo no va
