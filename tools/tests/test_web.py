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


def run_job(c, r):
    """Las importaciones van en segundo plano: espera a que termine y devuelve su resultado."""
    import time

    assert r.status_code == 200, r.text
    job = r.json()["job"]
    for _ in range(400):
        st = c.get(f"/api/jobs/{job}").json()
        if st["state"] != "running":
            assert st["state"] == "done", st["error"]
            assert st["done"] == st["files"], st
            return st["result"]
        time.sleep(0.02)
    raise AssertionError("la importación no terminó")


class FakeResp:
    """Respuesta ya leída que lleva un trabajo en segundo plano (p. ej. al guardar un segmento)."""

    status_code = 200

    def __init__(self, data):
        self.data = data
        self.text = str(data)

    def json(self):
        return self.data


def wait_save(c, r):
    """Guardar un segmento lanza la búsqueda de sus pasadas: esperar a que acabe."""
    data = r.json()
    if r.status_code == 200 and data.get("job"):
        run_job(c, FakeResp(data))
    return data


def upload(c, name="ruta.gpx", data=None):
    data = data or gpx_bytes(make_track(ROUTE, 8.0, ele=grade_6pct, name="Ruta U"), with_time=False)
    r = c.post("/api/tracks", files={"file": (name, data, "application/gpx+xml")})
    assert r.status_code == 200, r.text
    return r.json()


def test_index_served(client):
    c, _ = client
    r = c.get("/")
    assert r.status_code == 200 and "Sk-kST" in r.text
    for js in ("common", "create", "segments", "activities", "route", "export", "track", "athlete", "fitness", "compare", "home", "year", "climbs", "repeats", "bests"):
        assert c.get(f"/static/{js}.js").status_code == 200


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
    r = run_job(c, c.post("/api/activities/import-files", files=[("files", ("987654321.fit.gz", data))]))
    assert r["completed"] == 1 and len(r["added"]) == 1
    # Un nombre de fichero sin sentido (id de Strava) se cambia por "Salida"; se conserva la extensión.
    act = r["added"][0]
    assert act["name"] == "Salida" and act["file"].endswith(".fit.gz") and act["passes"] == 1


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


def test_import_activities_and_package(client):
    c, lib = client
    t = upload(c)
    c.post("/api/segments", json={"track_id": t["track_id"], "start_m": 500, "end_m": 2500, "name": "Esquina"})

    acts = [
        ("lenta.gpx", gpx_bytes(make_track(ROUTE, 7.0, ele=grade_6pct, start_time=day(1), name="Lenta"))),
        ("rapida.gpx", gpx_bytes(make_track(ROUTE, 10.0, ele=grade_6pct, start_time=day(2), name="Rápida"))),
        ("plan.gpx", gpx_bytes(make_track(ROUTE, 8.0), with_time=False)),
        ("roto.fit", b"basura"),
    ]
    res = run_job(c, c.post("/api/activities/import-files", files=[("files", (n, d)) for n, d in acts]))
    assert res["completed"] == 2 and res["no_time"] == ["plan.gpx"] and len(res["added"]) == 2
    assert [e["file"] for e in res["errors"]] == ["roto.fit"]
    prs = [e for e in res["efforts"] if e["new_record"]]
    assert len(prs) == 1 and abs(prs[0]["elapsed_s"] - 200) < 1

    assert res["passes_added"] == 2
    seg = c.get("/api/segments").json()[0]
    assert abs(seg["record"]["time_s"] - 200) < 1 and seg["record"]["source"] == "rapida.gpx"
    assert seg["average"]["count"] == 2 and abs(seg["average"]["time_s"] - (2000 / 7 + 200) / 2) < 1.5

    # Las copias quedan en la carpeta de actividades, por año y con fecha en el nombre.
    listing = c.get("/api/activities").json()
    assert [a["name"] for a in listing["activities"]] == ["Rápida", "Lenta"]  # la más reciente primero
    assert all((lib.activities_dir / a["file"]).is_file() for a in listing["activities"])
    assert all(a["passes"] == 1 for a in listing["activities"])

    # Nombre propio: se guarda, se ve en la lista y vacío lo quita. La ruta simplificada, para el mapa.
    act_id = listing["activities"][0]["id"]
    assert c.post(f"/api/activities/{act_id}/title", json={"title": "  Vuelta   al pantano "}).json() == {"title": "Vuelta al pantano"}
    assert c.get("/api/activities").json()["activities"][0]["title"] == "Vuelta al pantano"
    assert c.get(f"/api/activities/{act_id}").json()["activity"]["title"] == "Vuelta al pantano"
    assert c.post(f"/api/activities/{act_id}/title", json={"title": ""}).json() == {"title": None}
    assert c.post("/api/activities/nope/title", json={"title": "x"}).status_code == 404
    pts = c.get(f"/api/activities/{act_id}/track").json()["points"]
    assert len(pts) >= 2 and all(len(p) == 2 for p in pts)

    # Volver a importar lo mismo (o con otro nombre) no duplica nada.
    again = run_job(c, c.post("/api/activities/import-files",
                   files=[("files", ("otro_nombre.gpx", acts[0][1])), ("files", acts[1])]))
    assert again["added"] == [] and again["known"] == 2 and again["passes_added"] == 0

    p = c.post("/api/package").json()
    assert p["segment_count"] == 1
    assert validate_package(lib.root / "package") == []
    z = zipfile.ZipFile(io.BytesIO(c.get("/api/package.zip").content))
    assert {"index.json", "records.json"} <= set(z.namelist())


def test_duplicate_by_start_time_prefers_fit(client, tmp_path):
    from sk_kst.io.fitwrite import write_fit

    c, lib = client
    t = upload(c)
    seg = c.post("/api/segments", json={"track_id": t["track_id"], "start_m": 500, "end_m": 2500,
                                        "name": "Esquina"}).json()["segment"]
    track = make_track(ROUTE, 8.0, ele=grade_6pct, start_time=day(1), name="Misma")
    r1 = run_job(c, c.post("/api/activities/import-files", files=[("files", ("de_strava.gpx", gpx_bytes(track)))]))
    gpx_id = r1["added"][0]["id"]
    fit = write_fit(track, tmp_path / "karoo.fit")
    r2 = run_job(c, c.post("/api/activities/import-files", files=[("files", ("karoo.fit", fit.read_bytes()))]))
    assert r2["added"] == [] and len(r2["replaced"]) == 1
    acts = c.get("/api/activities").json()["activities"]
    assert len(acts) == 1 and acts[0]["file"].endswith(".fit") and acts[0]["id"] != gpx_id
    # La pasada sigue enlazada a la actividad, ahora la copia FIT.
    passes = c.get(f"/api/segments/{seg['id']}/detail").json()["passes"]
    assert len(passes) == 1 and passes[0]["activity_id"] == acts[0]["id"]


def test_segment_detail_and_activity(client):
    c, lib = client
    # Primero las actividades, después el segmento: al guardarlo se buscan sus pasadas en ellas.
    files = [(f"s{i}.gpx", gpx_bytes(make_track(ROUTE, v, ele=grade_6pct, start_time=day(i), name=f"S{i}")))
             for i, v in enumerate([7.0, 9.0, 8.0, 7.5, 8.5, 6.5, 10.0], start=1)]
    run_job(c, c.post("/api/activities/import-files", files=[("files", f) for f in files]))
    t = upload(c)
    r = c.post("/api/segments", json={"track_id": t["track_id"], "start_m": 500, "end_m": 2500,
                                      "name": "Esquina"}).json()
    assert run_job(c, FakeResp(r))["passes_added"] == 7
    d = c.get(f"/api/segments/{r['segment']['id']}/detail").json()
    passes = d["passes"]
    assert len(passes) == 7  # todas, no solo las 6 de la Media 6
    assert [p["achieved_at"] for p in passes] == sorted(p["achieved_at"] for p in passes)
    assert [p["in_average"] for p in passes] == [False] + [True] * 6
    assert [p["is_pr"] for p in passes] == [False] * 6 + [True] and passes[-1]["delta_pr_s"] == 0
    # Tendencia: 6 últimas frente a las 7 (hasta 10) últimas; la última es la más rápida -> mejorando.
    tr = d["trend"]
    assert tr["n10"] == 7 and tr["delta_s"] < 0 and tr["pct"] < 0
    assert all(p["activity_id"] for p in passes)
    # Contexto: hasta 250 m de la ruta original antes y después del segmento.
    ctx = d["context"]
    assert ctx["before"] and ctx["after"]

    # La ruta completa de una pasada, con sus segmentos situados en ella.
    a = c.get(f"/api/activities/{passes[-1]['activity_id']}").json()
    assert a["activity"]["name"] == "S7" and len(a["track"]["points"]) > 10
    # 10 m/s constantes: todo el tiempo en movimiento (sin pulso en este GPX).
    assert a["activity"]["moving_s"] == a["activity"]["elapsed_s"] and a["activity"]["avg_hr"] is None
    (e,) = a["efforts"]
    assert e["is_pr"] and abs(e["start_m"] - 500) < 15 and abs(e["end_m"] - 2500) < 15
    assert c.get("/api/activities/nope").status_code == 404

    # Buscar de nuevo no añade nada.
    assert run_job(c, c.post(f"/api/segments/{r['segment']['id']}/rescan"))["passes_added"] == 0


def test_import_path(client, tmp_path):
    c, _ = client
    t = upload(c)
    c.post("/api/segments", json={"track_id": t["track_id"], "start_m": 500, "end_m": 2500, "name": "Esquina"})
    d = tmp_path / "acts"
    d.mkdir()
    (d / "a.gpx").write_bytes(gpx_bytes(make_track(ROUTE, 8.0)))
    r = run_job(c, c.post("/api/activities/import-path", json={"path": str(d)}))
    assert r["completed"] == 1
    # La carpeta queda recordada: «Actualizar» solo procesa lo nuevo.
    assert c.get("/api/activities").json()["folders"] == [str(d.resolve())]
    (d / "b.gpx").write_bytes(gpx_bytes(make_track(ROUTE, 9.0, start_time=day(5))))
    r2 = run_job(c, c.post("/api/activities/refresh"))
    assert r2["known"] == 1 and len(r2["added"]) == 1 and r2["completed"] == 1
    c.post("/api/activities/folders/forget", json={"path": str(d.resolve())})
    assert c.get("/api/activities").json()["folders"] == []
    assert c.post("/api/activities/refresh").status_code == 400
    assert c.get("/api/jobs/current").json()["job"] is None
    assert c.post("/api/activities/import-path", json={"path": str(d / "nope")}).status_code == 400


def test_page_and_scripts_are_revalidated(client):
    c, _ = client
    assert c.get("/").headers["cache-control"] == "no-cache"
    assert c.get("/static/common.js").headers["cache-control"] == "no-cache"


def test_large_import_keeps_every_activity(tmp_path):
    """El índice se guarda cada 50 ficheros: no se debe perder nada de lo añadido después."""
    from sk_kst.activities import ActivityStore

    lib = Library(tmp_path / "lib")
    d = tmp_path / "acts"
    d.mkdir()
    for i in range(120):
        (d / f"a{i:03d}.gpx").write_bytes(gpx_bytes(make_track(ROUTE, 8.0, start_time=day(i))))
    store = ActivityStore(lib)
    r = store.import_files(sorted(d.iterdir()))
    assert len(r.added) == 120 and len(store.all()) == 120
    again = store.import_files(sorted(d.iterdir()))
    assert again.known == 120 and again.added == []


def test_rescan_all_and_open_activity_for_segment(client):
    c, lib = client
    files = [(f"s{i}.gpx", gpx_bytes(make_track(ROUTE, v, ele=grade_6pct, start_time=day(i), name=f"S{i}")))
             for i, v in enumerate([7.0, 9.0], start=1)]
    run_job(c, c.post("/api/activities/import-files", files=[("files", f) for f in files]))
    act = c.get("/api/activities").json()["activities"][0]

    # Abrir una actividad guardada como ruta para crear un segmento sobre ella.
    t = c.post(f"/api/activities/{act['id']}/open").json()
    assert t["has_time"] and len(t["points"]) > 10
    r = c.post("/api/segments", json={"track_id": t["track_id"], "start_m": 500, "end_m": 2500,
                                      "name": "Desde actividad"}).json()
    assert r["segment"]["record"] is not None and r["job"]
    run_job(c, FakeResp(r))
    seg_id = r["segment"]["id"]
    assert len(c.get(f"/api/segments/{seg_id}/detail").json()["passes"]) == 2
    # El segmento se puede volver a editar con la misma ruta.
    assert c.get(f"/api/segments/{seg_id}/source").status_code == 200

    # Buscar en todo: nada nuevo, pero recorre las actividades que pasan cerca.
    res = run_job(c, c.post("/api/segments/rescan-all"))
    assert res["completed"] == 2 and res["passes_added"] == 0
    assert c.post("/api/activities/nope/open").status_code == 404


def test_karoo_sync_endpoint(client, monkeypatch):
    """El botón «Sincronizar con el Karoo» lanza el sync en segundo plano y muestra su resumen."""
    from sk_kst import karoo

    c, lib = client
    calls = {}

    def fake_sync(library, res=None, push_after=True):
        calls["push_after"] = push_after
        r = karoo.SyncResult(serial="FAKE", fits_on_device=3, downloaded=1, imported=res)
        r.push = karoo.PushResult("FAKE", 0, 0)
        return r

    monkeypatch.setattr(karoo, "sync", fake_sync)
    r = c.post("/api/karoo/sync")
    run_job(c, r)
    out = c.get(f"/api/karoo/sync/{r.json()['job']}").json()
    assert out["fits_on_device"] == 3 and out["pushed"] and calls["push_after"] is True
    assert "Paquete forzado enviado" in out["text"]
    assert out["rides"] == []  # ninguna salida nueva guardada


def test_tiny_activities_are_not_saved(tmp_path):
    from sk_kst.activities import ActivityStore
    from sk_kst.model import Track, TrackPoint

    lib = Library(tmp_path / "lib")
    t0 = day(1)
    tiny = Track("x", "x", [TrackPoint(40.0, -3.0, None, t0), TrackPoint(40.0001, -3.0, None, t0 + timedelta(seconds=9))])
    d = tmp_path / "a"
    d.mkdir()
    (d / "tiny.gpx").write_bytes(gpx_bytes(tiny))
    store = ActivityStore(lib)
    r = store.import_files([d / "tiny.gpx"])
    assert r.too_short == ["tiny.gpx"] and store.all() == []
    assert store.import_files([d / "tiny.gpx"]).known == 1  # recordada: no se vuelve a leer


def test_activity_pass_count_ignores_old_segment_versions(client):
    """Al editar la geometría de un segmento, sus pasadas antiguas no cuentan en la actividad."""
    c, lib = client
    run_job(c, c.post("/api/activities/import-files",
                      files=[("files", ("a.gpx", gpx_bytes(make_track(ROUTE, 8.0, ele=grade_6pct, start_time=day(1)))))]))
    t = upload(c)
    seg = wait_save(c, c.post("/api/segments", json={"track_id": t["track_id"], "start_m": 500, "end_m": 2500,
                                                    "name": "E"}))["segment"]
    assert c.get("/api/activities").json()["activities"][0]["passes"] == 1
    wait_save(c, c.post("/api/segments", json={"track_id": t["track_id"], "start_m": 600, "end_m": 2500,
                                              "name": "E", "segment_id": seg["id"]}))
    assert c.get("/api/activities").json()["activities"][0]["passes"] == 1  # no 2


def test_complete_stats_for_old_activities(tmp_path):
    """Actividades importadas antes de guardar pulso y tiempo en movimiento: se completan una vez."""
    from sk_kst.activities import ActivityStore

    lib = Library(tmp_path / "lib")
    d = tmp_path / "a"
    d.mkdir()
    (d / "a.gpx").write_bytes(gpx_bytes(make_track(ROUTE, 8.0, start_time=day(1))))
    store = ActivityStore(lib)
    store.import_files([d / "a.gpx"])
    doc = store._load()
    for a in doc["activities"]:
        for k in ("moving_s", "avg_hr", "max_hr", "stats_v"):
            a.pop(k)
    store._write(doc)
    r = store.complete_stats()
    assert r.files == 1 and r.errors == []
    a = store.all()[0]
    assert a["moving_s"] == a["elapsed_s"] and a["avg_hr"] is None
    assert store.complete_stats().files == 0  # ya completas


def test_quit_only_when_started_by_run(client):
    c, _ = client
    assert c.post("/api/quit").status_code == 409  # en los tests no hay servidor que cerrar


def test_no_arguments_opens_the_web(monkeypatch):
    from sk_kst.cli import default_argv

    assert default_argv([]) == ["ui"]
    assert default_argv(["karoo", "sync"]) == ["karoo", "sync"]
    assert default_argv(["--dev"]) == ["--dev", "ui"]
    assert default_argv(["--dev", "karoo", "sync"]) == ["--dev", "karoo", "sync"]
    assert default_argv(["--version"]) == ["--version"]
    monkeypatch.setattr("sys.argv", ["Sk-kST.exe"])
    assert default_argv(None) == ["ui"]


def test_messages_follow_page_language(client):
    c, _ = client
    r = c.post("/api/segments", json={"track_id": "nope", "start_m": 0, "end_m": 1, "name": " "},
               headers={"X-Lang": "en"})
    assert r.json()["detail"] == "Give the segment a name"
    r = c.post("/api/segments", json={"track_id": "nope", "start_m": 0, "end_m": 1, "name": " "},
               headers={"X-Lang": "es-ES"})
    assert r.json()["detail"] == "Ponle un nombre al segmento"


def test_language_detection(monkeypatch):
    from sk_kst import i18n
    assert i18n.normalize("es_ES.UTF-8") == "es" and i18n.normalize("en-GB") == "en" and i18n.normalize(None) == "en"
    monkeypatch.setenv("SK_KST_LANG", "en")
    assert i18n.detect() == "en"
    monkeypatch.setenv("SK_KST_LANG", "es")
    assert i18n.detect() == "es"


def test_setup_guide_status(client, tmp_path, monkeypatch):
    monkeypatch.setenv("SK_KST_KAROO_FILE", str(tmp_path / "karoo.json"))
    c, _ = client
    st = c.get("/api/setup").json()
    assert st == {"activities": 0, "folders": 0, "segments": 0, "paired": False}


def test_pair_endpoint_reads_json_body(client, monkeypatch):
    """La web manda {code, host} en el cuerpo: antes FastAPI lo buscaba en la URL y respondía 422."""
    from sk_kst import karoo

    seen = {}

    def fake_pair(code, host=None, port=None):
        seen.update(code=code, host=host, port=port)
        return {"name": "Karoo", "host": host, "port": port, "token": "x"}

    monkeypatch.setattr(karoo, "pair", fake_pair)
    c, _ = client
    r = c.post("/api/karoo/pair", json={"code": "123456", "host": "192.168.1.20:8770"})
    assert r.status_code == 200, r.text
    assert seen == {"code": "123456", "host": "192.168.1.20", "port": 8770}
    assert c.post("/api/karoo/pair", json={"code": "123456"}).status_code == 200  # sin IP: lo busca en la red


def test_ctrl_c_closes_without_traceback(monkeypatch, capsys, tmp_path):
    """Ctrl+C con la web abierta (uvicorn relanza KeyboardInterrupt) o en cualquier orden: sin traza."""
    import uvicorn

    from sk_kst.cli import main
    from sk_kst.web import app as web

    def interrupted(self):
        raise KeyboardInterrupt

    monkeypatch.setattr(uvicorn.Server, "run", interrupted)
    monkeypatch.setattr(web, "_already_running", lambda url: False)
    assert main(["--library", str(tmp_path / "lib"), "ui", "--no-browser", "--port", "8799"]) == 0
    assert "Sk-kST" in capsys.readouterr().out

    from sk_kst import cli

    monkeypatch.setattr(cli, "cmd_segment_list", lambda args, lib: (_ for _ in ()).throw(KeyboardInterrupt))
    assert main(["--library", str(tmp_path / "lib"), "segment", "list"]) == 130


def test_opens_without_waiting(monkeypatch):
    """Saber si ya está abierto es inmediato y el navegador se abre al atender el servidor, no antes."""
    import socket
    import webbrowser
    from types import SimpleNamespace

    from sk_kst.web import app as web

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        s.listen()
        port = s.getsockname()[1]
        assert not web._port_free("127.0.0.1", port)
    assert web._port_free("127.0.0.1", port)

    opened, server = [], SimpleNamespace(started=False)
    monkeypatch.setattr(webbrowser, "open", opened.append)
    monkeypatch.setattr(web.time, "sleep", lambda s: setattr(server, "started", True))
    web._open_when_ready(server, "http://x/")
    assert opened == ["http://x/"]


def test_remove_an_activity(client):
    c, _ = client
    files = lambda: [("files", ("a.gpx", gpx_bytes(make_track(ROUTE, 8.0, start_time=day(3))), "application/gpx+xml"))]
    run_job(c, c.post("/api/activities/import-files", files=files()))
    a = c.get("/api/activities").json()["activities"][0]
    assert c.delete(f"/api/activities/{a['id']}").status_code == 200
    assert c.get("/api/activities").json()["activities"] == []
    run_job(c, c.post("/api/activities/import-files", files=files()))
    assert c.get("/api/activities").json()["activities"] == []  # no vuelve
    assert c.delete(f"/api/activities/{a['id']}").status_code == 404


def test_sport_and_athlete_endpoints(client):
    c, _ = client
    data = gpx_bytes(make_track(ROUTE, 8.0, start_time=day(3)))
    run_job(c, c.post("/api/activities/import-files", files=[("files", ("a.gpx", data, "application/gpx+xml"))]))
    a = c.get("/api/activities").json()["activities"][0]
    assert a["sport"] == "bike" and a["gps"] and not a["sport_manual"]
    r = c.post(f"/api/activities/{a['id']}/sport", json={"sport": "hike"}).json()
    assert r["sport"] == "hike" and r["sport_auto"] == "bike" and r["sport_manual"]
    assert c.post(f"/api/activities/{a['id']}/sport", json={"sport": "x"}).status_code == 400
    assert not c.post(f"/api/activities/{a['id']}/sport", json={"sport": None}).json()["sport_manual"]
    assert c.get("/api/athlete").json()["weights"] == []
    ok = c.put("/api/athlete", json={"weights": [{"from": "2020-01", "kg": 80}], "hr": {"2026": {"max": 180, "threshold": 162}}}).json()
    assert ok["weights"][0]["kg"] == 80 and ok["used"]["2026"] == {"max": 180, "threshold": 162, "rest": 60}
    assert c.put("/api/athlete", json={"weights": [{"from": "", "kg": 80}], "hr": {}}).status_code == 400
