import io
import zipfile
from datetime import timedelta

import gpxpy.gpx
import pytest
from conftest import ROUTE, grade_6pct
from fastapi.testclient import TestClient

from sk_kst.library import Library
from sk_kst.synth import DEFAULT_START, make_track
from sk_kst.validate import validate_package
from sk_kst.web.app import create_app


def day(n: int):
    return DEFAULT_START + timedelta(days=n)


def gpx_bytes(track, with_time=True) -> bytes:
    g = gpxpy.gpx.GPX()
    trk = gpxpy.gpx.GPXTrack(name=track.name)
    g.tracks.append(trk)
    seg = gpxpy.gpx.GPXTrackSegment()
    trk.segments.append(seg)
    for p in track.points:
        seg.points.append(gpxpy.gpx.GPXTrackPoint(p.lat, p.lon, elevation=p.ele, time=p.time if with_time else None))
    return g.to_xml().encode("utf-8")


@pytest.fixture
def client(tmp_path):
    lib = Library(tmp_path / "lib")
    return TestClient(create_app(lib)), lib


def upload(c, name="ruta.gpx", data=None):
    data = data or gpx_bytes(make_track(ROUTE, 8.0, ele=grade_6pct, name="Ruta U"), with_time=False)
    r = c.post("/api/tracks", files={"file": (name, data, "application/gpx+xml")})
    assert r.status_code == 200, r.text
    return r.json()


def test_index_served(client):
    c, _ = client
    r = c.get("/")
    assert r.status_code == 200 and "Sk-kST" in r.text
    assert c.get("/static/app.js").status_code == 200


def test_upload_and_preview(client):
    c, _ = client
    t = upload(c)
    assert t["name"] == "Ruta U" and not t["has_time"] and t["has_ele"]
    assert abs(t["length_m"] - 4500) < 5 and len(t["points"][0]) == 4

    r = c.post("/api/segments/preview", json={"track_id": t["track_id"], "start_m": 500, "end_m": 2500})
    assert r.status_code == 200
    seg = r.json()["segment"]
    assert abs(seg["length_m"] - 2000) < 2
    assert abs(seg["stats"]["avg_grade"] - 6.0) < 0.3
    assert r.json()["warnings"] == []


def test_upload_and_scan_gzipped(client):
    import gzip

    from sk_kst.io.fitwrite import write_fit

    c, lib = client
    t = upload(c, "ruta.gpx.gz", gzip.compress(gpx_bytes(make_track(ROUTE, 8.0, ele=grade_6pct), with_time=False)))
    assert abs(t["length_m"] - 4500) < 5
    c.post("/api/segments", json={"track_id": t["track_id"], "start_m": 500, "end_m": 2500, "name": "Esquina"})

    import tempfile
    from pathlib import Path

    with tempfile.TemporaryDirectory() as tmp:
        fit = write_fit(make_track(ROUTE, 10.0, start_time=day(3)), Path(tmp) / "a.fit")
        data = gzip.compress(fit.read_bytes())
    r = c.post("/api/history/scan-files", files=[("files", ("987654321.fit.gz", data))]).json()
    assert r["completed"] == 1 and r["efforts"][0]["file"] == "987654321.fit.gz"


def test_reject_bad_upload(client):
    c, _ = client
    assert c.post("/api/tracks", files={"file": ("x.kml", b"<kml/>")}).status_code == 400
    assert c.post("/api/tracks", files={"file": ("x.gpx", b"no es xml")}).status_code == 400


def test_save_list_edit_delete(client):
    c, lib = client
    t = upload(c)
    body = {"track_id": t["track_id"], "start_m": 500, "end_m": 2500, "name": "Esquina"}
    assert c.post("/api/segments", json={**body, "name": ""}).status_code == 400
    r = c.post("/api/segments", json=body)
    assert r.status_code == 200
    seg = r.json()["segment"]
    assert seg["version"] == 1 and seg["record"] is None

    lst = c.get("/api/segments").json()
    assert [s["name"] for s in lst] == ["Esquina"]

    src = c.get(f"/api/segments/{seg['id']}/source").json()
    assert src["start_m"] == 500 and src["end_m"] == 2500 and src["track"]["track_id"] == t["track_id"]

    # Renombrar no cambia la versión; mover el final sí.
    r = c.post("/api/segments", json={**body, "name": "Esquina norte", "segment_id": seg["id"]})
    assert r.json()["segment"]["version"] == 1
    r = c.post("/api/segments", json={**body, "end_m": 2600, "name": "Esquina norte", "segment_id": seg["id"]})
    assert r.json()["segment"]["version"] == 2

    assert c.delete(f"/api/segments/{seg['id']}").status_code == 200
    assert c.get("/api/segments").json() == []
    assert c.delete(f"/api/segments/{seg['id']}").status_code == 404


def test_checkpoint_modes(client):
    c, _ = client
    t = upload(c)
    base = {"track_id": t["track_id"], "start_m": 500}

    r = c.post("/api/segments/preview", json={**base, "end_m": 1500}).json()
    assert r["checkpoints"] == {"mode": "auto", "used_m": 100, "min_m": 100, "default_m": 100,
                                "allowed_m": [100, 200, 300, 500, 1000]}

    r = c.post("/api/segments/preview", json={**base, "end_m": 2500, "checkpoint_every_m": 500}).json()
    assert r["checkpoints"]["mode"] == "manual" and len(r["segment"]["checkpoints"]) == 3

    # 4 km con 100 m manual: no permitido → se usa el automático (300 m) con aviso.
    r = c.post("/api/segments/preview", json={"track_id": t["track_id"], "start_m": 0, "end_m": 4000,
                                              "checkpoint_every_m": 100}).json()
    assert r["checkpoints"]["mode"] == "auto" and r["checkpoints"]["used_m"] == 300
    assert any("mínimo" in w for w in r["warnings"])

    # Cambiar solo el intervalo de checkpoints también es un cambio de geometría.
    s = c.post("/api/segments", json={**base, "end_m": 2500, "name": "X"}).json()["segment"]
    s2 = c.post("/api/segments", json={**base, "end_m": 2500, "name": "X", "segment_id": s["id"],
                                       "checkpoint_every_m": 100}).json()["segment"]
    assert s2["version"] == 2
    assert c.get(f"/api/segments/{s['id']}/source").json()["checkpoint_every_m"] == 100


def test_reference_pass_from_recorded_activity(client):
    c, lib = client
    # Ruta con tiempos (actividad grabada a 8 m/s): al guardar, su pasada es PR y primera de Media 6.
    t = upload(c, "salida.gpx", gpx_bytes(make_track(ROUTE, 8.0, ele=grade_6pct, start_time=day(0))))
    r = c.post("/api/segments", json={"track_id": t["track_id"], "start_m": 500, "end_m": 2500,
                                      "name": "Con referencia"}).json()
    assert r["seeded"] == 1
    assert abs(r["segment"]["record"]["time_s"] - 250) < 1
    assert r["segment"]["average"] == {"time_s": r["segment"]["record"]["time_s"], "count": 1}

    # Renombrar no duplica la pasada de referencia.
    r2 = c.post("/api/segments", json={"track_id": t["track_id"], "start_m": 500, "end_m": 2500,
                                       "name": "Renombrado", "segment_id": r["segment"]["id"]}).json()
    assert r2["seeded"] == 0 and r2["segment"]["average"]["count"] == 1


def test_planned_route_has_no_reference_pass(client):
    c, _ = client
    t = upload(c)  # ruta planificada sin tiempos
    r = c.post("/api/segments", json={"track_id": t["track_id"], "start_m": 500, "end_m": 2500,
                                      "name": "Sin tiempos"}).json()
    assert r["seeded"] == 0 and r["segment"]["record"] is None and r["segment"]["average"] is None


def test_short_segment_needs_force(client):
    c, _ = client
    t = upload(c)
    body = {"track_id": t["track_id"], "start_m": 500, "end_m": 700, "name": "Corto"}
    assert c.post("/api/segments", json=body).status_code == 400
    assert c.post("/api/segments", json={**body, "force": True}).status_code == 200


def test_scan_files_and_package(client):
    c, lib = client
    t = upload(c)
    c.post("/api/segments", json={"track_id": t["track_id"], "start_m": 500, "end_m": 2500, "name": "Esquina"})

    acts = [
        ("lenta.gpx", gpx_bytes(make_track(ROUTE, 7.0, ele=grade_6pct, start_time=day(1)))),
        ("rapida.gpx", gpx_bytes(make_track(ROUTE, 10.0, ele=grade_6pct, start_time=day(2)))),
        ("plan.gpx", gpx_bytes(make_track(ROUTE, 8.0), with_time=False)),
        ("roto.fit", b"basura"),
    ]
    r = c.post("/api/history/scan-files", files=[("files", (n, d)) for n, d in acts])
    assert r.status_code == 200, r.text
    res = r.json()
    assert res["completed"] == 2 and res["skipped_no_time"] == ["plan.gpx"]
    assert [e["file"] for e in res["errors"]] == ["roto.fit"]
    prs = [e for e in res["efforts"] if e["new_record"]]
    assert len(prs) == 1 and prs[0]["file"] == "rapida.gpx" and abs(prs[0]["elapsed_s"] - 200) < 1

    assert res["added"] == 2
    seg = c.get("/api/segments").json()[0]
    assert abs(seg["record"]["time_s"] - 200) < 1 and seg["record"]["source"] == "rapida.gpx"
    assert seg["average"]["count"] == 2 and abs(seg["average"]["time_s"] - (2000 / 7 + 200) / 2) < 1.5

    p = c.post("/api/package").json()
    assert p["segment_count"] == 1
    assert validate_package(lib.root / "package") == []
    z = zipfile.ZipFile(io.BytesIO(c.get("/api/package.zip").content))
    assert {"index.json", "records.json"} <= set(z.namelist())


def test_scan_path(client, tmp_path):
    c, _ = client
    t = upload(c)
    c.post("/api/segments", json={"track_id": t["track_id"], "start_m": 500, "end_m": 2500, "name": "Esquina"})
    d = tmp_path / "acts"
    d.mkdir()
    (d / "a.gpx").write_bytes(gpx_bytes(make_track(ROUTE, 8.0)))
    r = c.post("/api/history/scan-path", json={"path": str(d)})
    assert r.json()["completed"] == 1
    assert c.post("/api/history/scan-path", json={"path": str(d / "nope")}).status_code == 400
