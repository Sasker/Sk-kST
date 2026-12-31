"""Intercambio con el Karoo: lectura de las pasadas que escribe la extensión (sin dispositivo)."""

import json
import os
from datetime import timezone

from conftest import ROUTE

from sk_kst.karoo import effort_from_json
from sk_kst.library import Library, media6
from sk_kst.matcher import find_efforts
from sk_kst.synth import make_track
from sk_kst.validate import validate_document

# Formato exacto que escribe EffortLog en Kotlin (snake_case, segundos enteros en la fecha).
KAROO_EFFORT = {
    "format": 1, "segment_id": "0123456789ab", "segment_version": 1, "started_at": "2026-07-01T08:01:02Z",
    "status": "completed", "elapsed_s": 230.5,
    "time_profile": {"step_m": 25.0, "t": [0.0] + [230.5 * k / 80 for k in range(1, 81)]},
}


def test_karoo_effort_matches_schema():
    assert validate_document("effort", KAROO_EFFORT) == []
    aborted = {**KAROO_EFFORT, "status": "aborted", "abort_reason": "off_course"}
    del aborted["time_profile"]
    assert validate_document("effort", aborted) == []


def test_effort_from_json():
    e = effort_from_json(json.loads(json.dumps(KAROO_EFFORT)))
    assert e.started_at.tzinfo == timezone.utc and e.started_at.hour == 8 and e.started_at.second == 2
    assert e.source == "karoo" and e.status == "completed" and len(e.time_profile) == 81


def test_karoo_pass_joins_media6(tmp_path, segment):
    lib = Library(tmp_path / "lib")
    lib.save_segment(segment, {"source": "test"})
    by_id = {segment["id"]: segment}
    lib.apply_efforts(find_efforts(make_track(ROUTE, 8.0), segment), by_id)  # PR 250 s (PC)
    res = lib.apply_efforts([effort_from_json(KAROO_EFFORT)], by_id)
    assert res.added == 1 and len(res.new_records) == 1
    rec = lib.records()[segment["id"]]
    assert rec["source"] == "karoo" and media6(rec)["count"] == 2


class FakeKaroo:
    """Karoo de mentira para `sync`: responde a los comandos adb que usa karoo.py."""

    def __init__(self, root):
        from pathlib import Path

        self.root = Path(root)
        self.files = {}  # ruta remota -> bytes
        self.mtimes = {}
        self.pushed = None

    def adb(self, *args, check=True):
        import shlex

        if args[0] == "devices":
            return "List of devices attached\nFAKE123\tdevice\n"
        if args[0] == "pull":
            src, dest = args[1], args[2]
            from pathlib import Path

            matches = {k: v for k, v in self.files.items() if k == src or k.startswith(src + "/")}
            for k, v in matches.items():
                target = Path(dest) if k == src else Path(dest) / Path(src).name / k[len(src) + 1:]
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(v)
            return ""
        if args[0] == "push":
            from pathlib import Path

            self.pushed = {p.relative_to(args[1]).as_posix(): p.read_bytes()
                           for p in Path(args[1]).rglob("*") if p.is_file()}
            return ""
        assert args[0] == "shell"
        cmd = " ".join(args[1:])
        if cmd.startswith("pm list packages"):
            return "package:io.github.sasker.skkst\n"
        if cmd.startswith("stat -c"):
            return "".join(f"{self.mtimes[k]} {len(v)} {k}\n" for k, v in self.files.items()
                           if k.startswith("/sdcard/FitFiles/") and k.endswith(".fit"))
        if cmd.startswith("ls "):
            path = shlex.split(cmd)[1]
            names = sorted({k[len(path) + 1:].split("/")[0] for k in self.files if k.startswith(path + "/")})
            return path if path in self.files else "\n".join(names)
        if cmd.startswith("cat "):
            return self.files.get(shlex.split(cmd)[1], b"").decode()
        if cmd.startswith("rm ") or cmd.startswith("mkdir"):
            for target in args[2:]:
                self.files.pop(target, None)
            return ""
        return ""


def test_sync_downloads_skips_replays_checks_and_pushes_forced(tmp_path, segment, monkeypatch):
    from datetime import timedelta

    from sk_kst import karoo
    from sk_kst.io.fitwrite import write_fit
    from sk_kst.synth import DEFAULT_START

    lib = Library(tmp_path / "lib")
    lib.save_segment(segment, {"source": "test"})
    fake = FakeKaroo(tmp_path)
    monkeypatch.setattr(karoo, "_adb", fake.adb)

    real = make_track(ROUTE, 8.0, start_time=DEFAULT_START + timedelta(days=1))
    # Reproducción: mismas coordenadas, grabada dos días después y a 2x (tiempos a la mitad).
    from sk_kst.model import Track, TrackPoint

    t0 = real.points[0].time
    replay = Track("r", "r", [TrackPoint(p.lat, p.lon, p.ele, t0 + timedelta(days=2) + (p.time - t0) / 2)
                              for p in real.points])
    fits = tmp_path / "fits"
    fits.mkdir()
    for name, tr, mt in [("aaa.fit", real, 100), ("bbb.fit", replay, 200)]:
        fake.files[f"/sdcard/FitFiles/{name}"] = write_fit(tr, fits / name).read_bytes()
        fake.mtimes[f"/sdcard/FitFiles/{name}"] = mt
    ext = "/sdcard/Android/data/io.github.sasker.skkst/files"
    # Pasadas medidas por el Karoo: la de la salida real (igual que en el PC) y otra sin FIT.
    pc_effort = find_efforts(real, segment)[0]
    same = dict(KAROO_EFFORT, segment_id=segment["id"], started_at=pc_effort.to_json()["started_at"],
                elapsed_s=round(pc_effort.elapsed_s, 2))
    lost = dict(KAROO_EFFORT, segment_id=segment["id"], started_at="2026-07-10T08:00:00Z", elapsed_s=260.0)
    fake.files[f"{ext}/efforts/a.json"] = json.dumps(same).encode()
    fake.files[f"{ext}/efforts/b.json"] = json.dumps(lost).encode()

    r = karoo.sync(lib)
    assert r.fits_on_device == 2 and r.downloaded == 2
    assert len(r.imported.added) == 1 and [f for f, _ in r.imported.simulated] == ["bbb.fit"]
    assert r.checked == 2 and r.differ == [] and [c.started_at for c in r.only_karoo] == ["2026-07-10T08:00:00Z"]
    passes = lib.passes(segment["id"], segment["version"])
    assert len(passes) == 2  # la del FIT y la que solo tenía el Karoo; la reproducción no
    assert not any(k.startswith(f"{ext}/efforts/") for k in fake.files)  # recogidas y quitadas
    index = json.loads(fake.pushed["index.json"])
    assert index["authoritative"] is True
    assert validate_document("index", index) == []

    # Segunda vez: no baja nada (ya vistos) y no cambia nada.
    r2 = karoo.sync(lib)
    assert r2.downloaded == 0 and r2.imported.added == [] and r2.checked == 0

    # Con una actividad en curso no se toca nada.
    fake.files[f"{ext}/riding"] = b"1"
    import pytest

    with pytest.raises(karoo.KarooError, match="actividad en curso"):
        karoo.sync(lib)


def test_short_replays_are_detected_and_real_short_rides_are_not(tmp_path):
    """Una reproducción de 3 minutos deja muy pocas muestras en la huella: se comparan todos sus puntos."""
    from datetime import timedelta

    from sk_kst.activities import REPLAY_MIN_POINTS, ActivityStore, fingerprint
    from sk_kst.io.fitwrite import write_fit
    from sk_kst.model import Track, TrackPoint
    from sk_kst.synth import DEFAULT_START

    real = make_track(ROUTE, 8.0, start_time=DEFAULT_START)
    cut = next(k for k in range(10, len(real.points) - 60) if len(fingerprint(Track("x", "x", real.points[k:k + 60]))) < REPLAY_MIN_POINTS)

    def short(shift, days):
        return Track("r", "r", [TrackPoint(p.lat + shift, p.lon, p.ele, p.time + timedelta(days=days)) for p in real.points[cut:cut + 60]])

    files = [tmp_path / n for n in ("a.fit", "b.fit", "c.fit")]
    for f, t in zip(files, (real, short(0, 2), short(0.00003, 4))):
        write_fit(t, f)
    store = ActivityStore(Library(tmp_path / "lib"))
    res = store.import_files(files, detect_replays=True)
    assert [f for f, _ in res.simulated] == ["b.fit"] and len(res.added) == 2


def test_test_rides_of_both_variants_count(tmp_path, monkeypatch):
    from sk_kst import karoo

    fake = FakeKaroo(tmp_path)
    monkeypatch.setattr(karoo, "_adb", fake.adb)
    fake.files["/sdcard/Android/data/io.github.sasker.skkst.dev/files/test_rides.json"] = b'[{"start": 100, "end": 200}]'
    assert karoo.test_windows() == [(100.0, 200.0)]


def test_sync_discards_efforts_timed_during_a_replay(tmp_path, segment, monkeypatch):
    """La estable cronometra también las reproducciones: su pasada (sin FIT válido) no debe entrar."""
    from datetime import timedelta

    from sk_kst import karoo
    from sk_kst.io.fitwrite import write_fit
    from sk_kst.model import Track, TrackPoint
    from sk_kst.synth import DEFAULT_START

    lib = Library(tmp_path / "lib")
    lib.save_segment(segment, {"source": "test"})
    fake = FakeKaroo(tmp_path)
    monkeypatch.setattr(karoo, "_adb", fake.adb)
    real = make_track(ROUTE, 8.0, start_time=DEFAULT_START + timedelta(days=1))
    t0 = real.points[0].time
    replay = Track("r", "r", [TrackPoint(p.lat, p.lon, p.ele, t0 + timedelta(days=2) + (p.time - t0) / 2)
                              for p in real.points])
    for name, tr in [("aaa.fit", real), ("bbb.fit", replay)]:
        fake.files[f"/sdcard/FitFiles/{name}"] = write_fit(tr, tmp_path / name).read_bytes()
        fake.mtimes[f"/sdcard/FitFiles/{name}"] = 100
    ext = "/sdcard/Android/data/io.github.sasker.skkst/files"

    def karoo_effort(track, **kw):
        e = find_efforts(track, segment)[0]
        doc = dict(KAROO_EFFORT, segment_id=segment["id"], started_at=e.to_json()["started_at"],
                   elapsed_s=round(e.elapsed_s, 2), time_profile={"step_m": 25.0, "t": [round(x, 3) for x in e.time_profile]})
        return json.dumps(doc | kw).encode()

    # Primero se sincroniza sin la pasada (como con la Dev): el FIT simulado queda visto y descartado.
    first = karoo.sync(lib)
    assert [f for f, _ in first.imported.simulated] == ["bbb.fit"]
    before = lib.records()[segment["id"]]

    # Después llegan la pasada falsa y la de la salida real.
    lost = dict(KAROO_EFFORT, segment_id=segment["id"], started_at="2026-07-10T08:00:00Z", elapsed_s=260.0)
    fake.files[f"{ext}/efforts/a.json"] = karoo_effort(replay, started_at="2026-06-20T08:30:08Z")  # reloj cambiado
    fake.files[f"{ext}/efforts/b.json"] = karoo_effort(real)
    r = karoo.sync(lib)
    assert r.downloaded == 0 and r.checked == 2 and len(r.discarded) == 1 and r.only_karoo == [] and r.differ == []
    assert lib.records()[segment["id"]] == before and len(lib.passes(segment["id"], segment["version"])) == 1
    assert not any(k.startswith(f"{ext}/efforts/") for k in fake.files)

    # Una pasada real sin FIT, distinta de la simulada, se sigue conservando.
    fake.files[f"{ext}/efforts/c.json"] = json.dumps(lost).encode()
    r = karoo.sync(lib)
    assert r.discarded == [] and len(r.only_karoo) == 1 and len(lib.passes(segment["id"], segment["version"])) == 2


def test_dev_variant_uses_its_own_folder():
    from sk_kst import karoo

    try:
        karoo.use_app(True)
        assert karoo.APP_ID == "io.github.sasker.skkst.dev"
        assert karoo.REMOTE_ROOT == "/sdcard/Android/data/io.github.sasker.skkst.dev/files"
    finally:
        karoo.use_app(False)
    assert karoo.REMOTE_ROOT.endswith("io.github.sasker.skkst/files")


# --- WiFi contra el servidor real del Karoo (core-sim serve: el mismo SyncServer de la extensión) ------

def _start_karoo_server(root, riding=False):
    import subprocess

    import pytest

    from sk_kst.sim import SIM_LIB, MAIN_CLASS, SimError, java_exe

    if not any(SIM_LIB.glob("core.jar")):
        pytest.skip("core-sim sin compilar: gradlew :core-sim:installDist")
    try:
        java = java_exe()
    except SimError:
        pytest.skip("Java no disponible")
    cp = os.pathsep.join(str(p) for p in SIM_LIB.glob("*.jar"))
    args = [java, "-cp", cp, MAIN_CLASS, "serve", "--root", str(root)]
    if riding:
        args += ["--riding", "true"]
    proc = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    first = json.loads(proc.stdout.readline())
    return proc, first["port"], first["code"]


def test_wifi_pair_and_sync_against_real_karoo_server(tmp_path, segment, monkeypatch):
    from datetime import timedelta

    import pytest

    from sk_kst import karoo
    from sk_kst.io.fitwrite import write_fit
    from sk_kst.synth import DEFAULT_START

    monkeypatch.setenv("SK_KST_KAROO_FILE", str(tmp_path / "karoo.json"))
    root = tmp_path / "karoo"
    proc, port, code = _start_karoo_server(root)
    try:
        # Emparejar: código equivocado, y después el bueno.
        with pytest.raises(karoo.KarooError, match="incorrecto"):
            karoo.pair("000001" if code != "000001" else "000002", host="127.0.0.1", port=port)
        info = karoo.pair(code, host="127.0.0.1", port=port)
        assert info["token"] and karoo.paired_devices()[karoo.APP_ID]["port"] == port

        # Una salida en el "Karoo" y una pasada medida por él.
        lib = Library(tmp_path / "lib")
        lib.save_segment(segment, {"source": "test"})
        real = make_track(ROUTE, 8.0, start_time=DEFAULT_START + timedelta(days=1))
        (root / "FitFiles").mkdir(parents=True, exist_ok=True)
        write_fit(real, root / "FitFiles" / "ride.fit")
        pc_effort = find_efforts(real, segment)[0]
        effort = dict(KAROO_EFFORT, segment_id=segment["id"], started_at=pc_effort.to_json()["started_at"],
                      elapsed_s=round(pc_effort.elapsed_s, 2))
        (root / "files" / "efforts").mkdir(parents=True, exist_ok=True)
        (root / "files" / "efforts" / "e1.json").write_text(json.dumps(effort))

        t = karoo.wifi_transport()  # desde lo guardado al emparejar
        r = karoo.sync(lib, transport=t)
        assert r.downloaded == 1 and len(r.imported.added) == 1
        assert r.checked == 1 and r.differ == [] and r.only_karoo == []
        assert not list((root / "files" / "efforts").glob("*.json"))  # recogidas y quitadas
        index = json.loads((root / "files" / "package" / "index.json").read_text())
        assert index["authoritative"] is True and index["segment_count"] == 1
        assert (root / "files" / "package" / "records.json").exists()

        # Segunda vez: nada nuevo que bajar.
        r2 = karoo.sync(lib, transport=karoo.wifi_transport())
        assert r2.downloaded == 0

        # Con un token que el Karoo no conoce, error claro.
        bad = karoo.WifiTransport("127.0.0.1", port, "deadbeef")
        with pytest.raises(karoo.KarooError, match="empareja"):
            bad.check_ready()
    finally:
        proc.stdin.close()
        proc.wait(timeout=10)


def test_wifi_refuses_while_riding(tmp_path, monkeypatch):
    import pytest

    from sk_kst import karoo

    monkeypatch.setenv("SK_KST_KAROO_FILE", str(tmp_path / "karoo.json"))
    proc, port, code = _start_karoo_server(tmp_path / "karoo", riding=True)
    try:
        karoo.pair(code, host="127.0.0.1", port=port)
        with pytest.raises(karoo.KarooError, match="actividad en curso"):
            karoo.sync(Library(tmp_path / "lib"), transport=karoo.wifi_transport())
    finally:
        proc.stdin.close()
        proc.wait(timeout=10)
