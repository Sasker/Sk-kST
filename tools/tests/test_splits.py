import pytest
from conftest import ROUTE, grade_6pct
from test_web import FakeResp, client, day, gpx_bytes, run_job, upload  # noqa: F401

from sk_kst.splits import SplitError, contained_in, fit_splits, normalize_splits, sectors, split_times
from sk_kst.synth import make_track
from sk_kst.validate import validate_package


def test_normalize_rules():
    assert normalize_splits([{"dist_m": 900, "name": "  B  "}, {"dist_m": 400}], 2000) == \
        [{"dist_m": 400}, {"dist_m": 900, "name": "B"}]
    for bad in ([{"dist_m": 50}], [{"dist_m": 1950}], [{"dist_m": 400}, {"dist_m": 550}],
                [{"dist_m": 200 + 250 * i} for i in range(6)]):
        with pytest.raises(SplitError):
            normalize_splits(bad, 2000 if len(bad) < 6 else 5000)
    # Tras acortar el segmento, los que ya no caben se descartan sin error.
    assert fit_splits([{"dist_m": 400}, {"dist_m": 1500}], 1200) == [{"dist_m": 400}]


def test_split_times_from_profile():
    prof = {"step_m": 25.0, "t": [i * 2.5 for i in range(41)]}  # 1000 m a 10 m/s
    cum = split_times(prof, 1000, [{"dist_m": 300}, {"dist_m": 610}])
    assert cum == [30.0, 61.0, 100.0]
    assert sectors(cum) == [30.0, 31.0, 39.0]
    assert split_times(None, 1000, [{"dist_m": 300}]) is None


def test_splits_api_keep_version_and_records(client):
    c, lib = client
    files = [(f"s{i}.gpx", gpx_bytes(make_track(ROUTE, v, ele=grade_6pct, start_time=day(i), name=f"S{i}")))
             for i, v in enumerate([7.0, 9.0, 8.0], start=1)]
    run_job(c, c.post("/api/activities/import-files", files=[("files", f) for f in files]))
    t = upload(c)
    r = c.post("/api/segments", json={"track_id": t["track_id"], "start_m": 500, "end_m": 2500, "name": "Subida"}).json()
    run_job(c, FakeResp(r))
    sid = r["segment"]["id"]

    bad = c.put(f"/api/segments/{sid}/splits", json={"splits": [{"dist_m": 500}, {"dist_m": 600}]})
    assert bad.status_code == 400
    d = c.put(f"/api/segments/{sid}/splits", json={"splits": [{"dist_m": 1000, "name": "Curva"}, {"dist_m": 500}]}).json()
    seg = d["segment"]
    assert seg["version"] == 1 and seg["splits"] == [{"dist_m": 500.0}, {"dist_m": 1000.0, "name": "Curva"}]
    assert seg["record"] is not None and len(d["passes"]) == 3
    # Velocidad constante: tiempos de paso proporcionales a la distancia (9 m/s es el PR).
    fast = next(p for p in d["passes"] if p["is_pr"])
    assert fast["splits_s"][0] == pytest.approx(500 / 9, abs=1.5)
    sec = d["sectors"]
    assert len(sec["best"]) == 3 and sec["ideal_s"] == pytest.approx(fast["time_s"], abs=1.5)
    assert sec["pr"] and sec["average"] and sec["fillable"] == 0

    # Editar el segmento sin mandar parciales los conserva; el paquete con parciales es válido.
    r2 = c.post("/api/segments", json={"track_id": t["track_id"], "start_m": 500, "end_m": 2500,
                                       "name": "Subida 2", "segment_id": sid}).json()
    run_job(c, FakeResp(r2))
    assert lib.load_segment(sid)["segment"]["splits"][1]["name"] == "Curva"
    assert c.post("/api/package").status_code == 200
    assert validate_package(lib.root / "package") == []
    # Mover la salida 200 m antes: los parciales siguen en el mismo punto de la carretera (+200 m);
    # el de 500 m (ahora 700) cabe, y acortar el final hasta dejar fuera el de 1200 m lo quita con aviso.
    r3 = c.post("/api/segments", json={"track_id": t["track_id"], "start_m": 300, "end_m": 1400,
                                       "name": "Subida 3", "segment_id": sid}).json()
    run_job(c, FakeResp(r3))
    assert lib.load_segment(sid)["segment"]["splits"] == [{"dist_m": 700.0}]
    assert any("parciales" in w or "splits" in w for w in r3["warnings"])
    # Quitar todos.
    d = c.put(f"/api/segments/{sid}/splits", json={"splits": []}).json()
    assert "splits" not in d["segment"] and d["sectors"] is None


def test_contained_segment_is_suggested(client):
    c, lib = client
    t = upload(c)
    big = c.post("/api/segments", json={"track_id": t["track_id"], "start_m": 300, "end_m": 2800, "name": "Puerto"}).json()
    run_job(c, FakeResp(big))
    pv = c.post("/api/segments/preview", json={"track_id": t["track_id"], "start_m": 1000, "end_m": 1800, "name": "Rampa"}).json()
    (inside,) = pv["contained_in"]
    assert inside["name"] == "Puerto"
    assert inside["start_m"] == pytest.approx(700, abs=20) and inside["end_m"] == pytest.approx(1500, abs=20)
    # Otro tramo que no está dentro.
    pv2 = c.post("/api/segments/preview", json={"track_id": t["track_id"], "start_m": 100, "end_m": 1000, "name": "X"}).json()
    assert pv2["contained_in"] == []


def test_sim_prints_split_events():
    import io

    from sk_kst.sim import SimResult, render

    out = io.StringIO()
    render(SimResult([{"type": "split", "t": 100.0, "segment": "Puerto", "index": 0, "name": "Curvas",
                       "elapsed": 62.4, "sector": 62.4, "delta": -3.2}]), out=out)
    assert "P1 Curvas" in out.getvalue() and "Δ PR" in out.getvalue()
