"""Intercambio con el Karoo: lectura de las pasadas que escribe la extensión (sin dispositivo)."""

import json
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


def test_dev_variant_uses_its_own_folder():
    from sk_kst import karoo

    try:
        karoo.use_app(True)
        assert karoo.APP_ID == "io.github.sasker.skkst.dev"
        assert karoo.REMOTE_ROOT == "/sdcard/Android/data/io.github.sasker.skkst.dev/files"
    finally:
        karoo.use_app(False)
    assert karoo.REMOTE_ROOT.endswith("io.github.sasker.skkst/files")
