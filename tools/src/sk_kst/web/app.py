"""API del editor visual. Solo escucha en localhost: es una herramienta personal de escritorio."""

from __future__ import annotations

import hashlib
import io
import shutil
import tempfile
import zipfile
from collections import OrderedDict
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .. import __version__
from ..history import scan_files, seed_reference
from ..io import SUPPORTED, is_supported, iter_activity_files, read_track
from ..library import Library, media6, now_iso
from ..matcher import iso
from ..model import Track
from ..package import build_package
from ..segments import SegmentError, SegmentOptions, build_segment, checkpoint_policy

STATIC = Path(__file__).parent / "static"
MAX_GRADE_WINDOW_M = 100.0


class SegmentRequest(BaseModel):
    track_id: str
    start_m: float = Field(ge=0)
    end_m: float = Field(gt=0)
    name: str = ""
    checkpoint_every_m: float | None = Field(default=None, ge=100, le=2000)  # None = automático
    segment_id: str | None = None  # para editar uno existente
    force: bool = False


class ScanPathRequest(BaseModel):
    path: str


def create_app(library: Library) -> FastAPI:
    app = FastAPI(title="Sk-kST", version=__version__)
    sources_dir = library.root / "sources"
    tracks: OrderedDict[str, Track] = OrderedDict()  # caché de rutas cargadas (id = hash)

    def remember(track_id: str, track: Track) -> None:
        tracks[track_id] = track
        tracks.move_to_end(track_id)
        while len(tracks) > 12:
            tracks.popitem(last=False)

    def get_track(track_id: str) -> Track:
        if track_id in tracks:
            return tracks[track_id]
        # Tras reiniciar el servidor, la copia guardada en sources/ sigue disponible.
        for p in sources_dir.glob(f"{track_id}_*"):
            t = read_track(p)
            remember(track_id, t)
            return t
        raise HTTPException(404, "Ruta no cargada; vuelve a abrir el fichero")

    def track_payload(track_id: str, t: Track, filename: str) -> dict:
        cum = t.distances()
        return {
            "track_id": track_id,
            "name": t.name,
            "filename": filename,
            "length_m": round(t.length_m, 1),
            "has_time": t.has_time,
            "has_ele": t.has_ele,
            "points": [
                [round(p.lat, 6), round(p.lon, 6), None if p.ele is None else round(p.ele, 1), round(d, 1)]
                for p, d in zip(t.points, cum)
            ],
        }

    def seg_stats(seg: dict) -> dict:
        elev = seg["profile"]["elev"]
        step = seg["profile"]["step_m"]
        k = max(1, round(MAX_GRADE_WINDOW_M / step))
        grades = [
            (elev[i + k] - elev[i]) / (k * step) * 100 for i in range(0, max(0, len(elev) - k))
        ]
        return {
            "avg_grade": round((elev[-1] - elev[0]) / seg["length_m"] * 100, 1) if seg["length_m"] else 0.0,
            "max_grade": round(max(grades), 1) if grades else 0.0,
        }

    def segment_view(seg: dict, records: dict) -> dict:
        rec = records.get(seg["id"])
        valid = rec if rec and rec["segment_version"] == seg["version"] else None
        return {
            **seg,
            "stats": seg_stats(seg),
            "record": None if valid is None else {
                "time_s": valid["time_s"], "achieved_at": valid["achieved_at"], "source": valid["source"],
            },
            "average": average_view(valid),
        }

    def average_view(entry: dict | None) -> dict | None:
        m = media6(entry)
        return None if m is None else {"time_s": m["time_s"], "count": m["count"]}

    # --- rutas ---------------------------------------------------------------------------------
    @app.post("/api/tracks")
    async def upload_track(file: UploadFile = File(...)):
        name = Path(file.filename or "ruta").name
        if not is_supported(name):
            raise HTTPException(400, f"Formato no soportado: {name} (se admite {', '.join(SUPPORTED)})")
        data = await file.read()
        track_id = hashlib.sha1(data).hexdigest()[:12]
        sources_dir.mkdir(parents=True, exist_ok=True)
        path = sources_dir / f"{track_id}_{name}"
        if not path.exists():
            path.write_bytes(data)
        try:
            t = read_track(path)
        except Exception as exc:
            path.unlink(missing_ok=True)
            raise HTTPException(400, f"No se pudo leer {name}: {exc}") from exc
        if len(t.points) < 2:
            path.unlink(missing_ok=True)
            raise HTTPException(400, f"{name} no contiene puntos con posición")
        remember(track_id, t)
        return track_payload(track_id, t, name)

    # --- segmentos -----------------------------------------------------------------------------
    def _build(req: SegmentRequest) -> tuple[dict, list[str], Track, dict]:
        """Construye el segmento. Devuelve también la información de checkpoints aplicada."""
        t = get_track(req.track_id)
        warnings: list[str] = []

        def build(every: float | None) -> dict:
            try:
                return build_segment(t, req.start_m, req.end_m, req.name or "Nuevo segmento",
                                     SegmentOptions(checkpoint_every_m=every),
                                     segment_id=req.segment_id, allow_short=True)
            except SegmentError as exc:
                raise HTTPException(400, str(exc)) from exc

        seg = build(None)  # automático: la longitud decide el intervalo
        policy = checkpoint_policy(seg["length_m"])
        manual = req.checkpoint_every_m
        if manual is not None and manual < policy.min_m:
            warnings.append(f"Con esta longitud el mínimo es un checkpoint cada {policy.min_m:.0f} m: "
                            f"se usa el automático ({policy.default_m:.0f} m)")
            manual = None
        if manual is not None and manual != policy.default_m:
            seg = build(manual)
        if seg["length_m"] < SegmentOptions().min_length_m:
            warnings.append(f"Segmento corto ({seg['length_m']:.0f} m): el error del GPS pesa mucho en el tiempo")
        if not t.has_ele:
            warnings.append("La ruta no tiene elevación: el perfil será plano")
        cp = {"mode": "manual" if manual is not None else "auto",
              "used_m": manual if manual is not None else policy.default_m,
              "min_m": policy.min_m, "default_m": policy.default_m, "allowed_m": policy.allowed()}
        return seg, warnings, t, cp

    @app.post("/api/segments/preview")
    def preview_segment(req: SegmentRequest):
        seg, warnings, _, cp = _build(req)
        return {"segment": {**seg, "stats": seg_stats(seg)}, "warnings": warnings, "checkpoints": cp}

    @app.post("/api/segments")
    def save_segment(req: SegmentRequest):
        if not req.name.strip():
            raise HTTPException(400, "Ponle un nombre al segmento")
        old = None
        if req.segment_id:
            try:
                old = library.load_segment(req.segment_id)
            except KeyError as exc:
                raise HTTPException(404, "Segmento no encontrado") from exc
        seg, warnings, t, cp = _build(req)
        if seg["length_m"] < SegmentOptions().min_length_m and not req.force:
            raise HTTPException(400, "Segmento de menos de 300 m: marca «forzar» si lo quieres igualmente")

        meta = {
            "source": str(next(sources_dir.glob(f"{req.track_id}_*"), "")),
            "track_id": req.track_id,
            "start_m": round(req.start_m, 1),
            "end_m": round(req.end_m, 1),
            "checkpoint_every_m": req.checkpoint_every_m if cp["mode"] == "manual" else None,
            "checkpoint_used_m": cp["used_m"],
            "created_at": now_iso(),
        }
        if old is not None:
            o_seg, o_meta = old["segment"], old["meta"]
            meta["created_at"] = o_meta.get("created_at", meta["created_at"])
            meta["updated_at"] = now_iso()
            geometry = ("polyline", "start", "end", "checkpoints")
            same_geometry = all(o_seg[k] == seg[k] for k in geometry)
            # Si cambia la geometría, sube la versión: el PR anterior deja de ser comparable.
            seg["version"] = o_seg["version"] if same_geometry else o_seg["version"] + 1
        library.save_segment(seg, meta)
        # Pasada de referencia (si la ruta es una actividad grabada): PR inicial y primera de Media 6.
        # En un segmento ya existente con la misma versión no añade nada (se ignoran duplicados).
        seeded = seed_reference(library, seg, t)
        if t.has_time and not seeded.added and old is None:
            warnings.append("No se detectó una pasada completa en esta actividad (¿empieza justo en el inicio?)")
        return {"segment": segment_view(seg, library.records()), "warnings": warnings, "checkpoints": cp,
                "seeded": seeded.added}

    @app.get("/api/segments")
    def list_segments():
        records = library.records()
        return [segment_view(s, records) for s in library.segments()]

    @app.get("/api/segments/{seg_id}/source")
    def segment_source(seg_id: str):
        try:
            doc = library.load_segment(seg_id)
        except KeyError as exc:
            raise HTTPException(404, "Segmento no encontrado") from exc
        meta = doc["meta"]
        track_id = meta.get("track_id")
        src = Path(meta.get("source", ""))
        if not track_id or not src.is_file():
            raise HTTPException(404, "No se conserva la ruta original de este segmento")
        t = get_track(track_id)
        return {
            "track": track_payload(track_id, t, src.name.split("_", 1)[-1]),
            "start_m": meta["start_m"],
            "end_m": meta["end_m"],
            "checkpoint_every_m": meta.get("checkpoint_every_m"),  # None = automático
        }

    @app.delete("/api/segments/{seg_id}")
    def delete_segment(seg_id: str):
        try:
            library.remove_segment(seg_id)
        except FileNotFoundError as exc:
            raise HTTPException(404, "Segmento no encontrado") from exc
        return {"ok": True}

    # --- histórico -----------------------------------------------------------------------------
    def scan_payload(files: list[Path]) -> dict:
        segs = {s["id"]: s for s in library.segments()}
        res = scan_files(library, files)
        new_ids = {(e.segment_id, e.started_at) for e in res.new_records}

        def label(src: str) -> str:
            return Path(src).name

        return {
            "files": res.files,
            "completed": res.completed,
            "aborted": res.aborted,
            "added": res.added,
            "skipped_no_time": [label(n) for n in res.skipped_no_time],
            "errors": [{"file": label(n), "error": e} for n, e in res.errors],
            "efforts": [
                {
                    "file": label(e.source),
                    "segment_id": e.segment_id,
                    "segment": segs[e.segment_id]["name"] if e.segment_id in segs else e.segment_id,
                    "started_at": iso(e.started_at),
                    "status": e.status,
                    "elapsed_s": round(e.elapsed_s, 1),
                    "abort_reason": e.abort_reason,
                    "new_record": (e.segment_id, e.started_at) in new_ids,
                }
                for e in sorted(res.efforts, key=lambda e: e.started_at)
            ],
        }

    @app.post("/api/history/scan-path")
    def scan_path(req: ScanPathRequest):
        p = Path(req.path.strip().strip('"'))
        if not p.exists():
            raise HTTPException(400, f"No existe: {p}")
        return scan_payload(iter_activity_files([p]))

    @app.post("/api/history/scan-files")
    async def scan_uploaded(files: list[UploadFile] = File(...)):
        tmp = Path(tempfile.mkdtemp(prefix="skkst-scan-"))
        try:
            paths = []
            for i, f in enumerate(files):
                name = Path(f.filename or f"f{i}").name
                if not is_supported(name):
                    continue
                d = tmp / f"{i:05d}"  # una subcarpeta por fichero: evita colisiones de nombres
                d.mkdir()
                (d / name).write_bytes(await f.read())
                paths.append(d / name)
            return scan_payload(paths)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    # --- paquete -------------------------------------------------------------------------------
    package_dir = library.root / "package"

    @app.post("/api/package")
    def make_package():
        index = build_package(library, package_dir)
        return {"path": str(package_dir.resolve()), "segment_count": index["segment_count"],
                "cells": len(index["cells"]), "generated_at": index["generated_at"]}

    @app.get("/api/package.zip")
    def package_zip():
        if not (package_dir / "index.json").exists():
            build_package(library, package_dir)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for f in sorted(package_dir.rglob("*")):
                if f.is_file():
                    z.write(f, f.relative_to(package_dir).as_posix())
        buf.seek(0)
        return StreamingResponse(buf, media_type="application/zip",
                                 headers={"Content-Disposition": 'attachment; filename="sk-kst-package.zip"'})

    @app.get("/api/info")
    def info():
        return {"version": __version__, "library": str(library.root.resolve())}

    @app.get("/")
    def index():
        return FileResponse(STATIC / "index.html")

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app


def run(library: Library, host: str = "127.0.0.1", port: int = 8765, open_browser: bool = True) -> None:
    import threading
    import webbrowser

    import uvicorn

    url = f"http://{host}:{port}/"
    print(f"Sk-kST editor en {url}  (biblioteca: {library.root})  · Ctrl+C para salir")
    if open_browser:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    uvicorn.run(create_app(library), host=host, port=port, log_level="warning")
