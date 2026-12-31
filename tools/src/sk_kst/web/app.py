"""API del editor visual. Solo escucha en localhost: es una herramienta personal de escritorio."""

from __future__ import annotations

import hashlib
import threading
import time
import uuid
import io
import shutil
import tempfile
import zipfile
from collections import OrderedDict
from datetime import date, datetime, timedelta
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .. import __version__
from .. import geo
from ..analysis import POWER_ZONES, climbs, effort, find_intervals, hr_profile, power_zone, zone_limits
from ..activities import ActivityStore, ImportResult, near_start
from ..advice import MAX_DAYS, PLACES, advice
from ..athlete import Athlete, AthleteError, estimate_hr, estimate_power, hr_for_year, power_for_year
from ..bests import HR_MINUTES, bests
from ..evolution import evolution
from ..fitness import fill_missing, forecast, performance, series, summary
from ..recap import recap
from ..repeats import compare as compare_repeats, other_days
from ..history import seed_reference
from ..i18n import set_lang, tr
from ..io import SUPPORTED, is_supported, iter_activity_files, read_track
from ..library import Library, for_average, media6, now_iso, without_stops
from ..matcher import find_efforts, iso
from ..metrics import hr_samples, stopped_time
from ..model import Track
from ..package import build_package
from ..segments import SegmentError, SegmentOptions, build_segment, checkpoint_policy
from ..sports import SEGMENT_SPORTS, SPORTS, sport_of
from ..similar import ALMOST_SAME, compare
from ..suggest import against_segments, same_climb
from ..splits import SplitError, contained_in, fit_splits, normalize_splits, sectors, split_times

STATIC = Path(__file__).parent / "static"
MAX_GRADE_WINDOW_M = 100.0
SYNC_RECAPS = 5  # salidas nuevas de las que se cuenta qué cambió al sincronizar
CONTEXT_M = 250.0  # trozo de ruta antes y después del segmento, para ver el sentido


class TitleRequest(BaseModel):
    title: str = ""


class SportRequest(BaseModel):
    sport: str | None = None  # None = el detectado


class AthleteRequest(BaseModel):
    weights: list[dict] = []
    hr: dict[str, dict] = {}
    zones: str | None = None  # método para las zonas; None = no cambiarlo


class PlanRequest(BaseModel):
    improve: bool = True
    days: int | None = Field(default=None, ge=1, le=MAX_DAYS)  # None = lo que sueles salir
    place: str = "any"


class GoalRequest(BaseModel):
    year: str
    sport: str = "all"
    metric: str  # km, gain, hours o rides
    value: float | None = Field(default=None, ge=0, le=1_000_000)  # None: quitarlo


class PairRequest(BaseModel):
    # A nivel de módulo: definido dentro de create_app, FastAPI no lo resuelve (por las anotaciones
    # diferidas) y lo toma como parámetro de la URL → 422.
    code: str
    host: str = ""


class SplitIn(BaseModel):
    dist_m: float
    name: str = ""


class SplitsRequest(BaseModel):
    splits: list[SplitIn] = []


class SegmentRequest(BaseModel):
    track_id: str
    start_m: float = Field(ge=0)
    end_m: float = Field(gt=0)
    name: str = ""
    checkpoint_every_m: float | None = Field(default=None, ge=100, le=2000)  # None = automático
    segment_id: str | None = None  # para editar uno existente
    force: bool = False
    splits: list[SplitIn] | None = None  # None = conservar los del segmento que se edita


class ScanPathRequest(BaseModel):
    path: str


class HideClimbRequest(BaseModel):
    ends: list[list[float]] | None = None  # inicio y final de la descartada; None: volver a proponerlas todas


def create_app(library: Library) -> FastAPI:
    app = FastAPI(title="Sk-kST", version=__version__)

    @app.middleware("http")
    async def page_language(request, call_next):
        # La página manda su idioma en cada petición; los mensajes (y el progreso de los trabajos) lo siguen.
        if "x-lang" in request.headers:
            set_lang(request.headers["x-lang"])
        return await call_next(request)
    sources_dir = library.root / "sources"
    store = ActivityStore(library)
    athlete = Athlete(library)
    import_lock = threading.Lock()  # una sola importación de actividades a la vez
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
        raise HTTPException(404, tr("Ruta no cargada; vuelve a abrir el fichero", "Route not loaded; open the file again"))

    def track_payload(track_id: str, t: Track, filename: str) -> dict:
        cum = t.distances()
        return {
            "track_id": track_id,
            "name": t.name.removeprefix(f"{track_id}_"),  # sin la huella de la copia en sources/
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
            raise HTTPException(400, tr(f"Formato no soportado: {name} (se admite {', '.join(SUPPORTED)})",
                                        f"Unsupported format: {name} (supported: {', '.join(SUPPORTED)})"))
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
            raise HTTPException(400, tr(f"No se pudo leer {name}: {exc}", f"Could not read {name}: {exc}")) from exc
        if len(t.points) < 2:
            path.unlink(missing_ok=True)
            raise HTTPException(400, tr(f"{name} no contiene puntos con posición", f"{name} has no points with a position"))
        remember(track_id, t)
        return track_payload(track_id, t, name)

    # --- segmentos -----------------------------------------------------------------------------
    def _build(req: SegmentRequest) -> tuple[dict, list[str], Track, dict]:
        """Construye el segmento. Devuelve también la información de checkpoints aplicada."""
        t = get_track(req.track_id)
        warnings: list[str] = []

        def build(every: float | None) -> dict:
            try:
                return build_segment(t, req.start_m, req.end_m, req.name or tr("Nuevo segmento", "New segment"),
                                     SegmentOptions(checkpoint_every_m=every),
                                     segment_id=req.segment_id, allow_short=True)
            except SegmentError as exc:
                raise HTTPException(400, str(exc)) from exc

        seg = build(None)  # automático: la longitud decide el intervalo
        policy = checkpoint_policy(seg["length_m"])
        manual = req.checkpoint_every_m
        if manual is not None and manual < policy.min_m:
            warnings.append(tr(f"Con esta longitud el mínimo es un checkpoint cada {policy.min_m:.0f} m: "
                               f"se usa el automático ({policy.default_m:.0f} m)",
                               f"With this length the minimum is a checkpoint every {policy.min_m:.0f} m: "
                               f"the automatic one is used ({policy.default_m:.0f} m)"))
            manual = None
        if manual is not None and manual != policy.default_m:
            seg = build(manual)
        if seg["length_m"] < SegmentOptions().min_length_m:
            warnings.append(tr(f"Segmento corto ({seg['length_m']:.0f} m): el error del GPS pesa mucho en el tiempo",
                               f"Short segment ({seg['length_m']:.0f} m): GPS error weighs heavily on the time"))
        if not t.has_ele:
            warnings.append(tr("La ruta no tiene elevación: el perfil será plano", "The route has no elevation: the profile will be flat"))
        cp = {"mode": "manual" if manual is not None else "auto",
              "used_m": manual if manual is not None else policy.default_m,
              "min_m": policy.min_m, "default_m": policy.default_m, "allowed_m": policy.allowed()}
        return seg, warnings, t, cp

    @app.post("/api/segments/preview")
    def preview_segment(req: SegmentRequest):
        seg, warnings, _, cp = _build(req)
        # ¿Cabe entero dentro de otro segmento? Entonces quizá sirva mejor como parciales de ese.
        inside = [c for c in contained_in(seg, library.segments()) if c["id"] != req.segment_id]
        return {"segment": {**seg, "stats": seg_stats(seg)}, "warnings": warnings, "checkpoints": cp,
                "contained_in": inside}

    @app.post("/api/segments")
    def save_segment(req: SegmentRequest):
        if not req.name.strip():
            raise HTTPException(400, tr("Ponle un nombre al segmento", "Give the segment a name"))
        old = None
        if req.segment_id:
            try:
                old = library.load_segment(req.segment_id)
            except KeyError as exc:
                raise HTTPException(404, tr("Segmento no encontrado", "Segment not found")) from exc
        seg, warnings, t, cp = _build(req)
        if seg["length_m"] < SegmentOptions().min_length_m and not req.force:
            raise HTTPException(400, tr("Segmento de menos de 300 m: marca «forzar» si lo quieres igualmente", "Segment shorter than 300 m: tick “force” if you want it anyway"))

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
        kept = (old or {}).get("segment", {}).get("splits") if req.splits is None else req.splits
        if req.splits is None and kept and not same_geometry:
            # Los parciales son metros desde la salida: si la salida se mueve, se desplazan con ella para
            # seguir en el mismo punto de la carretera. Con otra ruta de origen no hay forma de saberlo.
            if o_meta.get("track_id") == req.track_id:
                shift = float(o_meta.get("start_m") or 0.0) - req.start_m
                kept = [{**s, "dist_m": s["dist_m"] + shift} for s in kept]
            else:
                kept = None
            n_before = len(old["segment"]["splits"])
            n_after = len(fit_splits(kept, seg["length_m"]))
            if n_after < n_before:
                warnings.append(tr(f"Se han quitado {n_before - n_after} parciales que ya no caben en el segmento",
                                   f"{n_before - n_after} splits no longer fit the segment and were removed"))
        set_splits(seg, kept, strict=req.splits is not None)
        library.save_segment(seg, meta)
        # Si la ruta es una actividad grabada, se guarda también en la carpeta de actividades.
        act_id = None
        src = Path(meta["source"]) if meta["source"] else None
        # (Durante una importación no: se guardará la próxima vez que actualices tus actividades.)
        if t.has_time and src is not None and src.is_file() and not import_lock.locked():
            act_id = activity_id_of(store.import_files([src], scan=False))
        # Pasada de referencia (si la ruta es una actividad grabada): PR inicial y primera de Media 6.
        # En un segmento ya existente con la misma versión no añade nada (se ignoran duplicados).
        seeded = seed_reference(library, seg, t, act_id)
        no_pass = busy = None
        if t.has_time and not seeded.added and old is None:
            no_pass = tr("No se detectó una pasada completa en esta actividad (¿empieza justo en el inicio?)",
                         "No complete effort detected in this activity (does it start right at the start?)")
            warnings.append(no_pass)
        # El resto de pasadas, en las actividades ya guardadas: en segundo plano y con progreso,
        # porque con cientos de actividades tarda (la página lo sigue con /api/jobs/<id>).
        job = None
        try:
            job = start_job([], label=seg["name"], kind="segment",
                            run=lambda r: store.scan_segment(seg, r))["job"]
        except HTTPException:
            busy = tr("Hay otra búsqueda en marcha: busca sus pasadas luego con «Buscar pasadas»",
                      "Another search is running: find its efforts later with “Find efforts”")
            warnings.append(busy)
        return {"segment": segment_view(seg, library.records()), "warnings": warnings, "checkpoints": cp,
                "seeded": seeded.added, "job": job, "no_pass": no_pass, "busy": busy}

    def set_splits(seg: dict, raw, strict: bool) -> None:
        """Pone los parciales al segmento. Los de una versión anterior que ya no caben se descartan."""
        items = [s.model_dump() if isinstance(s, BaseModel) else s for s in raw or []]
        try:
            splits = normalize_splits(items, seg["length_m"]) if strict else fit_splits(items, seg["length_m"])
        except SplitError as exc:
            raise HTTPException(400, str(exc)) from exc
        if splits:
            seg["splits"] = splits
        else:
            seg.pop("splits", None)

    @app.put("/api/segments/{seg_id}/splits")
    def save_splits(seg_id: str, req: SplitsRequest):
        """Solo cambian los parciales: misma versión, mismo PR y mismas pasadas."""
        doc = load_doc(seg_id)
        seg = doc["segment"]
        set_splits(seg, req.splits, strict=True)
        doc["meta"]["updated_at"] = now_iso()
        library.save_segment(seg, doc["meta"])
        return segment_detail(seg_id)

    @app.get("/api/segments")
    def list_segments():
        records = library.records()
        return [segment_view(s, records) for s in library.segments()]

    @app.get("/api/segments/{seg_id}/source")
    def segment_source(seg_id: str):
        try:
            doc = library.load_segment(seg_id)
        except KeyError as exc:
            raise HTTPException(404, tr("Segmento no encontrado", "Segment not found")) from exc
        meta = doc["meta"]
        track_id = meta.get("track_id")
        src = Path(meta.get("source", ""))
        if not track_id or not src.is_file():
            raise HTTPException(404, tr("No se conserva la ruta original de este segmento", "The original route of this segment is not kept"))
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
            raise HTTPException(404, tr("Segmento no encontrado", "Segment not found")) from exc
        return {"ok": True}

    # --- detalle de un segmento ----------------------------------------------------------------
    def load_doc(seg_id: str) -> dict:
        try:
            return library.load_segment(seg_id)
        except KeyError as exc:
            raise HTTPException(404, tr("Segmento no encontrado", "Segment not found")) from exc

    def context(meta: dict) -> dict:
        """Hasta 250 m de la ruta original antes y después del segmento, para ver el sentido."""
        empty: dict = {"before": [], "after": []}
        track_id = meta.get("track_id")
        if not track_id or not Path(meta.get("source", "")).is_file():
            return empty
        try:
            t = get_track(track_id)
        except HTTPException:
            return empty
        cum = t.distances()
        latlons = [(p.lat, p.lon) for p in t.points]

        def piece(a: float, b: float) -> list[list[float]]:
            a, b = max(0.0, a), min(t.length_m, b)
            if b - a < 1:
                return []
            inner = [latlons[i] for i, d in enumerate(cum) if a < d < b]
            pts = [geo.point_along(latlons, cum, a), *inner, geo.point_along(latlons, cum, b)]
            return [[round(x, 6), round(y, 6)] for x, y in pts]

        return {"before": piece(meta["start_m"] - CONTEXT_M, meta["start_m"]),
                "after": piece(meta["end_m"], meta["end_m"] + CONTEXT_M)}

    @app.get("/api/segments/{seg_id}/detail")
    def segment_detail(seg_id: str):
        doc = load_doc(seg_id)
        seg = doc["segment"]
        view = segment_view(seg, library.records())
        known = {a["id"] for a in store.all()}
        passes = library.passes(seg_id, seg["version"])
        recent = {p["achieved_at"] for p in for_average(passes)}  # las que forman la Media 6
        pr = view["record"]
        splits = seg.get("splits") or []
        cum = {p["achieved_at"]: split_times(p.get("time_profile"), seg["length_m"], splits) if splits else None
               for p in passes}
        out = [{
            "achieved_at": p["achieved_at"],
            "time_s": p["time_s"],
            "source": p.get("source", ""),
            "activity_id": p.get("activity_id") if p.get("activity_id") in known else None,
            "is_pr": pr is not None and p["achieved_at"] == pr["achieved_at"],
            "in_average": p["achieved_at"] in recent,
            "stop_s": p.get("stop_s") or 0,
            "delta_pr_s": None if pr is None else round(p["time_s"] - pr["time_s"], 1),
            "splits_s": cum[p["achieved_at"]],  # acumulados en cada parcial y en la meta
        } for p in passes]
        return {"segment": view, "passes": out, "context": context(doc["meta"]), "trend": trend(passes),
                "sectors": sector_summary(splits, passes, cum, pr, library.records().get(seg_id), seg)}

    @app.get("/api/segments/{seg_id}/evolution")
    def segment_evolution(seg_id: str):
        """Tiempos al mismo pulso, por pasada y por año (se calcula al desplegar «Evolución»)."""
        seg = load_doc(seg_id)["segment"]
        manual, est = athlete.load()["hr"], estimated_hr()
        years: dict[str, dict | None] = {}

        def hr_of_year(y: str) -> dict | None:
            if y not in years:
                years[y] = hr_for_year(y, manual, est)
            return years[y]

        known = {a["id"] for a in store.all()}
        passes = [p | {"activity_id": p.get("activity_id") if p.get("activity_id") in known else None}
                  for p in library.passes(seg_id, seg["version"])]
        return {"evolution": evolution(passes, seg, hr_of_year, athlete.weight_at)}

    def sector_summary(splits, passes, cum, pr, rec, seg) -> dict | None:
        """Por tramo: el del PR, el mejor de todas las pasadas, el medio de la Media 6, y el ideal."""
        if not splits:
            return None
        n = len(splits) + 1
        secs = {at: sectors(c) for at, c in cum.items() if c}
        best: list[dict | None] = [None] * n
        for p in passes:
            for i, v in enumerate(secs.get(p["achieved_at"]) or []):
                if best[i] is None or v < best[i]["time_s"]:
                    best[i] = {"time_s": v, "achieved_at": p["achieved_at"]}
        pr_secs = secs.get(pr["achieved_at"]) if pr else None
        m = media6(rec if rec and rec["segment_version"] == seg["version"] else None)
        avg = split_times(m["time_profile"], seg["length_m"], splits) if m else None
        ideal = round(sum(b["time_s"] for b in best), 1) if all(best) else None
        # Pasadas sin perfil temporal que «Buscar pasadas» puede completar (las que tienen su actividad).
        done = {p.get("activity_id") for p in passes if secs.get(p["achieved_at"])}
        fillable = sum(1 for p in passes if not secs.get(p["achieved_at"]) and p.get("activity_id") not in done | {None})
        return {"pr": pr_secs, "best": best, "average": sectors(avg) if avg else None, "ideal_s": ideal,
                "fillable": fillable}

    def trend(passes: list[dict]) -> dict | None:
        """Tendencia: media de las 6 últimas pasadas frente a la de las 10 últimas. Si las 6 recientes
        son más rápidas que el conjunto de 10, estás mejorando. Hacen falta al menos 7 pasadas (sin parada)."""
        passes = without_stops(passes)
        if len(passes) < 7:
            return None
        last6 = [p["time_s"] for p in passes[-6:]]
        last10 = [p["time_s"] for p in passes[-10:]]
        a6, a10 = sum(last6) / len(last6), sum(last10) / len(last10)
        return {"avg6_s": round(a6, 1), "avg10_s": round(a10, 1), "n10": len(last10),
                "delta_s": round(a6 - a10, 1), "pct": round((a6 - a10) / a10 * 100, 1)}

    @app.post("/api/segments/{seg_id}/rescan")
    def segment_rescan(seg_id: str):
        seg = load_doc(seg_id)["segment"]
        return start_job([], label=seg["name"], kind="segment", run=lambda r: store.scan_segment(seg, r))

    # --- actividades ---------------------------------------------------------------------------
    def activity_view(a: dict, counts: dict[str, int]) -> dict:
        keys = ("id", "name", "original_name", "started_at", "elapsed_s", "distance_m", "elev_gain_m", "file")
        extra = {k: a.get(k) for k in ("moving_s", "avg_hr", "max_hr", "title")}
        extra["difficulty"] = a.get("difficulty") if sport_of(a) in SEGMENT_SPORTS else None  # pensado para bici
        extra |= {"sport": sport_of(a), "sport_auto": a.get("sport_auto"), "sport_manual": "sport" in a, "gps": a["bbox"] is not None}
        return {k: a[k] for k in keys} | extra | {"passes": counts.get(a["id"], 0)}

    def import_payload(res: ImportResult) -> dict:
        segs = {s["id"]: s for s in library.segments()}
        new_ids = {(e.segment_id, e.started_at) for e in res.new_records}
        counts = library.activity_pass_counts()
        return {
            "files": res.files,
            "known": res.known,
            "added": [activity_view(a, counts) for a in res.added],
            "replaced": [activity_view(a, counts) for a in res.replaced],
            "duplicates": [{"file": f, "same_as": a["name"], "started_at": a["started_at"]}
                           for f, a in res.duplicates],
            "no_time": res.no_time,
            "errors": [{"file": f, "error": e} for f, e in res.errors],
            "completed": sum(1 for e in res.efforts if e.status == "completed"),
            "passes_added": res.passes_added,
            "efforts": [
                {"segment": segs[e.segment_id]["name"] if e.segment_id in segs else e.segment_id,
                 "started_at": iso(e.started_at), "elapsed_s": round(e.elapsed_s, 1),
                 "new_record": (e.segment_id, e.started_at) in new_ids, "activity_id": e.activity_id}
                for e in sorted(res.efforts, key=lambda e: e.started_at) if e.status == "completed"
            ],
        }

    def recap_of(act_id: str) -> list[dict]:
        out = [(s, recap(library.passes(s["id"], s["version"]), act_id)) for s in library.segments()]
        return [{"id": s["id"], "name": s["name"], **r} for s, r in out if r]

    @app.get("/api/activities/{act_id}/recap")
    def activity_recap(act_id: str):
        """Lo que cambió esa salida en tus segmentos: PR, Media 6 y puesto."""
        return {"segments": recap_of(act_id)}

    @app.get("/api/activities")
    def list_activities():
        counts, acts = library.activity_pass_counts(), store.all()
        done = efforts_of(acts, hr_by_year(acts))
        rows = []
        for a in acts:
            e = done.get(a["id"])
            rows.append(activity_view(a, counts) | {"load": e["load"] if e else None, "zones_s": three_zones(e)})
        return {"folder": str(store.root.resolve()), "folders": store.folders(), "activities": rows}

    # Las importaciones van en segundo plano: la página consulta el progreso cada medio segundo.
    jobs: dict[str, dict] = {}
    sync_holders: dict[str, dict] = {}

    def start_job(files: list[Path], cleanup: Path | None = None, label: str = "", kind: str = "import",
                  run=None) -> dict:
        if not import_lock.acquire(blocking=False):
            if cleanup:
                shutil.rmtree(cleanup, ignore_errors=True)
            raise HTTPException(409, tr("Ya hay una importación o búsqueda en marcha: espera a que termine", "An import or search is already running: wait for it to finish"))
        job_id = uuid.uuid4().hex[:12]
        res = ImportResult(files=len(files))
        job = {"id": job_id, "state": "running", "label": label, "kind": kind, "res": res, "result": None, "error": None,
               "t0": time.monotonic(), "t1": None}
        jobs.clear()  # solo interesa la última
        jobs[job_id] = job

        def work() -> None:
            try:
                (run or (lambda r: store.import_files(files, res=r)))(res)
                job["result"] = import_payload(res)
                job["state"] = "done"
            except Exception as exc:  # se muestra en la página en vez de quedarse colgada
                job["error"] = str(exc)
                job["state"] = "error"
            finally:
                job["t1"] = time.monotonic()
                import_lock.release()
                if cleanup:
                    shutil.rmtree(cleanup, ignore_errors=True)

        threading.Thread(target=work, daemon=True, name=f"import-{job_id}").start()
        return {"job": job_id, "files": len(files)}

    def start_stats() -> None:
        """Recalcula lo guardado con una versión anterior del programa (una vez, en segundo plano)."""
        if store.outdated():
            start_job([], label="stats", kind="stats", run=store.complete_stats)

    app.state.start_stats = start_stats

    @app.get("/api/jobs/current")
    def job_current():
        """La importación en marcha, si la hay (para que la página la siga tras recargarse)."""
        running = [j for j in jobs.values() if j["state"] == "running"]
        return {"job": running[0]["id"] if running else None, "kind": running[0]["kind"] if running else None}

    @app.get("/api/jobs/{job_id}")
    def job_status(job_id: str):
        job = jobs.get(job_id)
        if job is None:
            raise HTTPException(404, tr("Importación no encontrada (¿se reinició el servidor?)", "Import not found (was the server restarted?)"))
        res: ImportResult = job["res"]
        return {
            "state": job["state"], "label": job["label"], "kind": job["kind"], "error": job["error"], "result": job["result"],
            "elapsed_s": round((job["t1"] or time.monotonic()) - job["t0"], 1),
            "files": res.files, "done": res.done, "current": res.current, "added": len(res.added),
            "replaced": len(res.replaced), "known": res.known, "duplicates": len(res.duplicates),
            "no_time": len(res.no_time), "errors": len(res.errors),
        }

    @app.post("/api/segments/rescan-all")
    def rescan_all():
        """Busca otra vez las pasadas de todos los segmentos en todas las actividades guardadas."""
        return start_job([], label="todos los segmentos", kind="rescan", run=lambda r: store.rescan_all(r))

    # --- subidas que repites y aún no son segmento ---------------------------------------------
    @app.get("/api/climbs")
    def climb_list():
        """`climbs`: None si nunca se ha buscado. `pending`: salidas nuevas desde la última búsqueda."""
        doc = store.climb_suggestions()
        found = doc["climbs"]
        if found is not None:
            # Las descartadas se miran al final: también se puede descartar lo que queda de una subida partida.
            found = [c for c in against_segments(found, library.segments()) if not any(same_climb(c, h) for h in doc["hidden"])]
        return {"climbs": found, "hidden": len(doc["hidden"]), "pending": store.pending_climbs()}

    @app.post("/api/climbs/search")
    def climb_search():
        return start_job([], label="climbs", kind="climbs", run=store.search_climbs)

    @app.post("/api/climbs/hide")
    def climb_hide(req: HideClimbRequest):
        store.hide_climb(req.ends)
        return climb_list()

    @app.post("/api/activities/{act_id}/open")
    def open_activity_as_track(act_id: str):
        """Abre una actividad guardada en «Crear segmentos», como si se hubiera subido el fichero."""
        try:
            act = store.get(act_id)
        except KeyError as exc:
            raise HTTPException(404, tr("Actividad no encontrada", "Activity not found")) from exc
        if act["bbox"] is None:
            raise HTTPException(400, tr("Esta actividad no tiene GPS", "This activity has no GPS"))
        src = store.path(act)
        data = src.read_bytes()
        track_id = hashlib.sha1(data).hexdigest()[:12]
        sources_dir.mkdir(parents=True, exist_ok=True)
        dest = sources_dir / f"{track_id}_{act['original_name']}"
        if not dest.exists():
            dest.write_bytes(data)
        t = read_track(dest)
        remember(track_id, t)
        out = track_payload(track_id, t, act["original_name"])
        out["name"] = f"{act['name']} · {act['started_at'][:10]}"
        return out

    @app.post("/api/activities/import-path")
    def import_path(req: ScanPathRequest):
        p = Path(req.path.strip().strip('"'))
        if not p.exists():
            raise HTTPException(400, tr(f"No existe: {p}", f"Does not exist: {p}"))
        files = iter_activity_files([p])
        if p.is_dir():
            store.remember_folder(p)  # para poder pulsar «Actualizar» más adelante
        return start_job(files, label=str(p))

    @app.post("/api/activities/refresh")
    def refresh_folders():
        folders = [Path(f) for f in store.folders()]
        missing = [str(f) for f in folders if not f.is_dir()]
        files = iter_activity_files([f for f in folders if f.is_dir()])
        if not folders:
            raise HTTPException(400, tr("No hay carpetas recordadas: añade una escribiendo su ruta", "No remembered folders: add one by typing its path"))
        out = start_job(files, label=" · ".join(str(f) for f in folders))
        return out | {"missing": missing}

    @app.post("/api/activities/folders/forget")
    def forget_folder(req: ScanPathRequest):
        store.forget_folder(req.path)
        return {"folders": store.folders()}

    @app.post("/api/activities/import-files")
    async def import_uploaded(files: list[UploadFile] = File(...)):
        tmp = Path(tempfile.mkdtemp(prefix="skkst-import-"))
        paths = []
        for i, f in enumerate(files):
            name = Path(f.filename or f"f{i}").name
            if not is_supported(name):
                continue
            d = tmp / f"{i:05d}"  # una subcarpeta por fichero: evita colisiones de nombres
            d.mkdir()
            (d / name).write_bytes(await f.read())
            paths.append(d / name)
        return start_job(paths, cleanup=tmp, label=f"{len(paths)} ficheros")

    @app.post("/api/activities/{act_id}/title")
    def activity_title(act_id: str, req: TitleRequest):
        """Nombre o descripción propios (los de los ficheros suelen ser «Salida» o el del aparato)."""
        try:
            a = store.set_title(act_id, req.title)
        except KeyError as exc:
            raise HTTPException(404, tr("Actividad no encontrada", "Activity not found")) from exc
        return {"title": a.get("title")}

    @app.delete("/api/activities/{act_id}")
    def remove_activity(act_id: str):
        """Quita una actividad de prueba o descartada, con sus pasadas, y no la vuelve a importar."""
        if not import_lock.acquire(blocking=False):
            raise HTTPException(409, tr("Hay una importación o búsqueda en marcha: espera a que termine", "An import or search is running: wait for it to finish"))
        try:
            return {"passes": store.remove(act_id)}
        except KeyError as exc:
            raise HTTPException(404, tr("Actividad no encontrada", "Activity not found")) from exc
        finally:
            import_lock.release()

    @app.post("/api/activities/{act_id}/sport")
    def activity_sport(act_id: str, req: SportRequest):
        """Tipo de actividad elegido a mano, o None para volver al detectado."""
        if req.sport is not None and req.sport not in SPORTS:
            raise HTTPException(400, tr(f"Tipo desconocido: {req.sport}", f"Unknown type: {req.sport}"))
        if not import_lock.acquire(blocking=False):  # la importación reescribe el índice al acabar
            raise HTTPException(409, tr("Hay una importación o búsqueda en marcha: espera a que termine", "An import or search is running: wait for it to finish"))
        try:
            return activity_view(store.set_sport(act_id, req.sport), library.activity_pass_counts())
        except KeyError as exc:
            raise HTTPException(404, tr("Actividad no encontrada", "Activity not found")) from exc
        finally:
            import_lock.release()

    # --- perfil deportivo ----------------------------------------------------------------------
    def estimated_hr() -> dict[str, dict]:
        return estimate_hr([a for a in store.all() if sport_of(a) in SEGMENT_SPORTS], store.metrics())

    def hr_by_year(acts: list[dict]) -> dict[str, dict | None]:
        manual, est = athlete.load()["hr"], estimated_hr()
        return {y: hr_for_year(y, manual, est) for y in {a["started_at"][:4] for a in acts}}

    def efforts_of(acts: list[dict], hr: dict[str, dict | None]) -> dict[str, dict]:
        """Carga, zonas y estilo de cada actividad con pulso, por su id."""
        measured, method = store.metrics(), athlete.load()["zones"]
        return {a["id"]: effort(measured[a["id"]]["hr_hist"], hr[a["started_at"][:4]], method)
                for a in acts if a["id"] in measured and hr[a["started_at"][:4]]}

    def three_zones(e: dict | None) -> list[float] | None:
        """Segundos suaves (hasta Z2), medios (Z3) y fuertes (Z4 y Z5)."""
        z = e["zones_s"] if e else None
        return [z[0] + z[1] + z[2], z[3], z[4] + z[5]] if z else None

    def estimated_power() -> dict[str, float]:
        return estimate_power([a for a in store.all() if sport_of(a) in SEGMENT_SPORTS], store.climb_efforts())

    def athlete_view() -> dict:
        doc, est = athlete.load(), estimated_hr()
        years = sorted({a["started_at"][:4] for a in store.all()} | set(doc["hr"]))
        used = {y: hr_for_year(y, doc["hr"], est) for y in years}
        return {"weights": doc["weights"], "hr": doc["hr"], "zones": doc["zones"], "estimated": est, "used": used,
                "limits": {y: zone_limits(h, doc["zones"]) for y, h in used.items() if h}, "pending": len(store.outdated())}

    interval_cache: dict[tuple, dict | None] = {}

    def intervals_of(act_id: str, hr: dict | None, track: Track | None = None) -> dict | None:
        """¿Fue una sesión de series? Se recuerda: la pestaña Seguimiento lo pregunta cada vez que se abre."""
        if hr is None:
            return None
        key = (act_id, hr["max"], hr["rest"])
        if key not in interval_cache:
            try:
                interval_cache[key] = find_intervals(hr_samples(track or store.track(act_id)), hr)
            except Exception:  # fichero dañado: no es motivo para dejar la página sin consejos
                return None
        return interval_cache[key]

    @app.get("/api/intervals/{month}")
    def month_intervals(month: str, ride: str | None = None):
        """Las series detectadas en las salidas de un mes (aaaa-mm). Aparte de /api/fitness porque hay que leer
        cada fichero: se pide solo al desplegar el mes, o solo para una salida (`ride`)."""
        doc, est, out = athlete.load(), estimated_hr(), {}
        for a in store.all():
            if local_day(a["started_at"])[:7] != month or ride not in (None, a["id"]) or not a.get("avg_hr"):
                continue
            hr = hr_for_year(a["started_at"][:4], doc["hr"], est)
            if hr and (iv := intervals_of(a["id"], hr)):
                out[a["id"]] = iv
        return out

    @app.get("/api/fitness")
    def fitness():
        """Forma, fatiga y frescura día a día, la carga de cada actividad y el rendimiento en los segmentos."""
        acts, doc, est = store.all(), athlete.load(), estimated_hr()
        hr = hr_by_year(acts)
        done = efforts_of(acts, hr)
        rows = []
        for a in acts:
            e = done.get(a["id"])
            rows.append({"id": a["id"], "day": local_day(a["started_at"]), "name": a.get("title") or a["name"], "sport": sport_of(a),
                         "hours": round((a.get("moving_s") or a["elapsed_s"]) / 3600, 2), "load": e["load"] if e else None,
                         "style": e["style"] if e else None, "zones_s": three_zones(e)})
        if not any(r["load"] is not None for r in rows):
            return {"today": None, "days": [], "activities": [], "quarters": [], "efforts": [], "advice": None, "goals": doc["goals"]}  # sin pulso no hay nada que medir
        rows = fill_missing(rows)
        days = series(rows, date.today())
        evs = [evolution(library.passes(s["id"], s["version"]), s, lambda y: hr.get(y) or hr_for_year(y, doc["hr"], est), lambda d: None)
               for s in library.segments()]
        quarters, efforts, perf_now = performance([e for e in evs if e], date.today())
        now = date.today()
        now_hr = hr_for_year(str(now.year), doc["hr"], est)
        monday = (now - timedelta(days=now.weekday())).isoformat()
        for r in rows:  # solo las de esta semana: hay que leer su fichero
            if r["day"] >= monday and r["load"] and not r["estimated"]:
                r["intervals"] = intervals_of(r["id"], now_hr)
        repeat = [{"id": s["id"], "name": s["name"], "grade": seg_stats(s)["avg_grade"],
                   "times": [p["time_s"] for p in for_average(library.passes(s["id"], s["version"]))]} for s in library.segments()]
        tips = advice(rows, days, now_hr, doc["plan"], now, repeat)
        return {"advice": tips, "today": summary(days, perf_now), "forecast": forecast(rows, days), "activities": rows, "quarters": quarters, "efforts": efforts, "goals": doc["goals"],
                "days": [[d["day"], d["load"], d["fitness"], d["fatigue"], d["form"]] for d in days]}

    @app.get("/api/bests")
    def personal_bests(sport: str | None = None):
        """Tus récords, de todas las actividades o de un tipo."""
        acts = [a for a in store.all() if not sport or sport_of(a) == sport]
        done, measured, hills = efforts_of(acts, hr_by_year(acts)), store.metrics(), store.climb_efforts()
        rides = []
        for a in acts:
            m, gps, bike = measured.get(a["id"]) or {}, a["bbox"] is not None, sport_of(a) in SEGMENT_SPORTS
            secs = a.get("moving_s") or a["elapsed_s"]
            rides.append({
                "id": a["id"], "name": a.get("title") or a["name"], "day": local_day(a["started_at"]), "moving_s": secs,
                "km": round(a["distance_m"] / 1000, 2) if gps else None, "gain": a["elev_gain_m"] if gps else None,
                "speed": round(a["distance_m"] / secs * 3.6, 1) if gps and bike and secs else None,
                "difficulty": a.get("difficulty") if bike else None, "load": (done.get(a["id"]) or {}).get("load"),
                "hr": {n: round(m[f"hr_best{n}"]) for n in HR_MINUTES if m.get(f"hr_best{n}")},
                "climbs": hills.get(a["id"], []) if bike else []})
        return bests(rides, date.today())

    @app.put("/api/plan")
    def put_plan(req: PlanRequest):
        """Ajustes de los consejos de la pestaña Seguimiento."""
        if req.place not in PLACES:
            raise HTTPException(400, tr(f"Sitio desconocido: {req.place}", f"Unknown place: {req.place}"))
        athlete.save_plan(req.model_dump())
        return {"ok": True}

    @app.put("/api/goals")
    def put_goal(req: GoalRequest):
        try:
            return athlete.save_goal(req.year, req.sport, req.metric, req.value)
        except AthleteError as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.get("/api/athlete")
    def get_athlete():
        return athlete_view()

    @app.put("/api/athlete")
    def put_athlete(req: AthleteRequest):
        try:
            athlete.save(req.weights, req.hr, req.zones)
        except (AthleteError, TypeError, ValueError) as exc:
            raise HTTPException(400, str(exc)) from exc
        return athlete_view()

    def repeats_of(act: dict, t: Track) -> list[dict]:
        """Los segmentos por los que esta salida pasa dos veces o más, con sus pasadas comparadas."""
        t0, out = t.points[0].time, []
        hr = [((p.time - t0).total_seconds(), p.hr) for p in t.points if p.hr]
        for s in library.segments() if sport_of(act) in SEGMENT_SPORTS else []:
            if not near_start(act["bbox"], s):
                continue
            done = [e for e in find_efforts(t, s) if e.status == "completed"]
            if len(done) > 1:
                mine = [{"start_s": (e.started_at - t0).total_seconds(), "time_s": round(e.elapsed_s, 1), "profile": e.time_profile,
                         "stop_s": stopped_time(t, e.started_at, e.elapsed_s)} for e in done]
                out.append({"segment_id": s["id"], "name": s["name"], "length_m": s["length_m"], **compare_repeats(mine, hr),
                            "others": other_days(library.passes(s["id"], s["version"]), act["id"])})
        return sorted(out, key=lambda r: len(r["reps"]), reverse=True)

    def activity_efforts(act: dict, t: Track) -> list[dict]:
        """Pasadas completas de la salida por tus segmentos, en orden, con su sitio en la ruta."""
        cum, t0 = t.distances(), t.points[0].time
        secs = [(p.time - t0).total_seconds() for p in t.points]
        records = library.records()

        def dist_at(when: datetime) -> float:
            return round(geo.interp(secs, cum, (when - t0).total_seconds()), 1)

        efforts = []
        for s in library.segments() if sport_of(act) in SEGMENT_SPORTS else []:
            if not near_start(act["bbox"], s):
                continue
            rec = records.get(s["id"])
            rec = rec if rec and rec["segment_version"] == s["version"] else None
            for e in find_efforts(t, s):
                if e.status != "completed":
                    continue
                efforts.append({
                    "segment_id": s["id"], "name": s["name"], "time_s": round(e.elapsed_s, 1),
                    "started_at": iso(e.started_at), "stop_s": stopped_time(t, e.started_at, e.elapsed_s),
                    "start_m": dist_at(e.started_at),
                    "end_m": dist_at(e.started_at + timedelta(seconds=e.elapsed_s)),
                    "is_pr": bool(rec and rec["achieved_at"] == iso(e.started_at)),
                    "delta_pr_s": round(e.elapsed_s - rec["time_s"], 1) if rec else None,
                })
        return sorted(efforts, key=lambda e: e["start_m"])

    @app.get("/api/activities/{act_id}/similar")
    def similar_activities(act_id: str):
        try:
            found = store.similar(act_id)
        except KeyError as exc:
            raise HTTPException(404, tr("Actividad no encontrada", "Activity not found")) from exc
        counts = library.activity_pass_counts()
        return {"activity": activity_view(store.get(act_id), counts), "almost_same": ALMOST_SAME,
                "similar": [activity_view(a, counts) | {"share": round(s, 2)} for a, s in found]}

    @app.get("/api/activities/{act_id}/compare/{other_id}")
    def compare_activities(act_id: str, other_id: str):
        """Una salida frente a otra, solo en los tramos que tienen en común."""
        try:
            a, b = store.get(act_id), store.get(other_id)
        except KeyError as exc:
            raise HTTPException(404, tr("Actividad no encontrada", "Activity not found")) from exc
        if a["bbox"] is None or b["bbox"] is None:
            raise HTTPException(400, tr("Esta actividad no tiene GPS", "This activity has no GPS"))
        try:
            ta, tb = store.track(act_id), store.track(other_id)
        except Exception as exc:
            raise HTTPException(400, tr(f"No se pudo leer la actividad: {exc}", f"Could not read the activity: {exc}")) from exc
        efforts = activity_efforts(a, ta)
        hills = climbs(ta, None, efforts)
        for c in hills:
            del c["hr_hist"], c["power"]
            c["name"] = efforts[c["segment"]]["name"] if c["segment"] is not None else None
        counts = library.activity_pass_counts()
        return {"a": activity_view(a, counts), "b": activity_view(b, counts), "climbs": hills, "result": compare(ta, tb, hills),
                "track": track_payload(act_id, ta, a["original_name"]), "other": simplified(tb)}

    @app.get("/api/activities/{act_id}/analysis")
    def activity_analysis(act_id: str):
        """Zonas, carga, estilo y subidas (se calcula al desplegar «Análisis» en la ruta)."""
        try:
            act = store.get(act_id)
        except KeyError as exc:
            raise HTTPException(404, tr("Actividad no encontrada", "Activity not found")) from exc
        doc, year = athlete.load(), act["started_at"][:4]
        hr = hr_for_year(year, doc["hr"], estimated_hr())
        measured = store.metrics().get(act_id)
        out = {"effort": effort(measured["hr_hist"], hr, doc["zones"]) if measured and hr else None,
               "method": doc["zones"], "hr": hr, "climbs": [], "hr_profile": [], "power": None, "intervals": None}
        if act["bbox"] is not None:
            try:
                t = store.track(act_id)
            except Exception as exc:
                raise HTTPException(400, tr(f"No se pudo leer la actividad: {exc}", f"Could not read the activity: {exc}")) from exc
            bike = sport_of(act) in SEGMENT_SPORTS
            out["climbs"] = climbs(t, athlete.weight_at(act["started_at"]), activity_efforts(act, t))
            threshold = power_for_year(year, estimated_power()) if bike else None
            kg = athlete.weight_at(act["started_at"])
            if threshold:
                out["power"] = {"w_kg": threshold, "watts": round(threshold * kg) if kg else None,
                                "limits": [round(x * threshold * (kg or 1), 0 if kg else 1) for x in POWER_ZONES]}
            for c in out["climbs"]:
                hist, windows = c.pop("hr_hist"), c.pop("power")
                c["effort"] = effort(hist, hr, doc["zones"]) if hr else None  # zonas y carga solo de ese tramo
                c["power_zone"] = c["power_zones_s"] = None
                if not bike:  # la fórmula de los vatios solo vale en bici
                    c["w_kg"] = c["watts"] = None
                elif threshold and c["w_kg"]:
                    c["power_zone"] = power_zone(c["w_kg"], threshold)
                    zones = [0.0] * len(POWER_ZONES)
                    for secs, w in windows:
                        zones[power_zone(w, threshold) - 1] += secs
                    c["power_zones_s"] = [round(z) for z in zones]
            out["hr_profile"] = hr_profile(t)
            out["intervals"] = intervals_of(act_id, hr, t)
        return out

    @app.get("/api/activities/{act_id}/track")
    def activity_track(act_id: str):
        """La ruta simplificada (para el mapa de la lista de actividades: rápido, sin buscar segmentos)."""
        try:
            store.get(act_id)
            t = store.track(act_id)
        except KeyError as exc:
            raise HTTPException(404, tr("Actividad no encontrada", "Activity not found")) from exc
        except Exception as exc:
            raise HTTPException(400, tr(f"No se pudo leer la actividad: {exc}", f"Could not read the activity: {exc}")) from exc
        if not t.points:
            return {"points": []}
        return {"points": simplified(t)}

    def simplified(t: Track) -> list[list[float]]:
        proj = geo.LocalProjection(t.points[0].lat, t.points[0].lon)
        keep = geo.douglas_peucker([proj.to_xy(p.lat, p.lon) for p in t.points], 8.0)
        return [[round(t.points[i].lat, 6), round(t.points[i].lon, 6)] for i in keep]

    @app.get("/api/activities/{act_id}")
    def activity_detail(act_id: str):
        try:
            act = store.get(act_id)
        except KeyError as exc:
            raise HTTPException(404, tr("Actividad no encontrada", "Activity not found")) from exc
        try:
            t = store.track(act_id)
        except Exception as exc:
            raise HTTPException(400, tr(f"No se pudo leer la actividad: {exc}", f"Could not read the activity: {exc}")) from exc
        if act["bbox"] is None:  # sin GPS: ni mapa ni segmentos
            return {"activity": activity_view(act, {}), "track": None, "efforts": [], "repeats": []}
        efforts = activity_efforts(act, t)
        return {"activity": activity_view(act, library.activity_pass_counts()),
                "track": track_payload(act_id, t, act["original_name"]), "efforts": efforts,
                "repeats": repeats_of(act, t) if len({e["segment_id"] for e in efforts}) < len(efforts) else []}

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

    @app.get("/api/karoo/status")
    def karoo_status():
        """¿Por dónde se llega al Karoo? Cable (adb) y/o WiFi (el emparejado, si responde)."""
        from .. import karoo as k

        out: dict = {"app": k.APP_ID, "cable": None, "wifi": None, "paired": None}
        try:
            out["cable"] = k.device()
        except k.KarooError:
            pass
        info = k.paired_devices().get(k.APP_ID)
        if info:
            out["paired"] = {"name": info.get("name"), "host": info["host"], "port": info["port"]}
            t = k.WifiTransport(info["host"], info["port"], info["token"], timeout=2.0)
            try:
                h = t.hello()
            except k.KarooError:
                # Quizá cambió de dirección (otra IP o, en versiones antiguas, otro puerto): se busca en la red
                # y, si aparece, se guarda la nueva.
                try:
                    t = k.wifi_transport(discover_timeout=2.0)
                    h = t.hello()
                except k.KarooError:
                    h = None
            if h is not None:
                out["paired"].update(host=t.host, port=t.port)
                out["wifi"] = {"name": h.get("name"), "host": t.host, "ok": bool(h.get("paired"))}
        return out

    @app.post("/api/karoo/pair")
    def karoo_pair(req: PairRequest):
        from .. import karoo as k

        host, _, port = req.host.strip().partition(":")
        try:
            info = k.pair(req.code, host=host or None, port=int(port) if port else None)
        except k.KarooError as exc:
            raise HTTPException(400, str(exc)) from exc
        return {"name": info["name"], "host": info["host"], "port": info["port"]}

    @app.post("/api/karoo/sync")
    def karoo_sync():
        """Bajar salidas nuevas del Karoo, calcular en el PC y enviar el paquete forzado (en segundo plano)."""
        from ..cli import sync_summary
        from ..karoo import sync

        holder: dict = {}

        def run(res):
            holder["r"] = sync(library, res=res)

        out = start_job([], label="Karoo", kind="sync", run=run)
        sync_holders[out["job"]] = holder
        return out

    @app.get("/api/karoo/sync/{job_id}")
    def karoo_sync_result(job_id: str):
        from ..cli import sync_summary

        r = sync_holders.get(job_id, {}).get("r")
        if r is None:
            raise HTTPException(404, tr("Sin resultado todavía", "No result yet"))
        imp = r.imported
        counts = library.activity_pass_counts()
        fresh = sorted(imp.added if imp else [], key=lambda a: a["started_at"], reverse=True)[:SYNC_RECAPS]
        return {
            "rides": [{"activity": activity_view(a, counts), "segments": recap_of(a["id"])} for a in fresh],
            "text": sync_summary(r), "fits_on_device": r.fits_on_device, "downloaded": r.downloaded,
            "added": len(imp.added) if imp else 0, "simulated": [{"file": f, "why": w} for f, w in (imp.simulated if imp else [])],
            "passes_added": imp.passes_added if imp else 0, "checked": r.checked,
            "differ": [c.__dict__ for c in r.differ], "only_karoo": [c.__dict__ for c in r.only_karoo],
            "discarded": [c.__dict__ for c in r.discarded],
            "pushed": r.push is not None, "segment_count": r.push.segment_count if r.push else 0,
        }

    @app.post("/api/karoo/push")
    def karoo_push():
        from ..karoo import KarooError, push

        try:
            r = push(library)
        except KarooError as exc:
            raise HTTPException(400, str(exc)) from exc
        return {"serial": r.serial, "segment_count": r.segment_count, "cells": r.cells}

    @app.get("/api/update")
    def update_check():
        from .. import updates

        return updates.check()

    @app.post("/api/quit")
    def quit_app():
        """Botón «Salir»: termina el programa (cuando se arranca con run())."""
        server = getattr(app.state, "server", None)
        if server is None:
            raise HTTPException(409, tr("Este servidor no se puede cerrar desde la web", "This server cannot be closed from the web"))
        server.should_exit = True
        return {"ok": True}

    @app.get("/api/info")
    def info():
        return {"version": __version__, "library": str(library.root.resolve())}

    @app.get("/api/setup")
    def setup():
        """Lo que falta para empezar (la guía de primera vez de la web)."""
        from .. import karoo as k

        return {"activities": len(store.all()), "folders": len(store.folders()),
                "segments": len(library.segments()), "paired": k.APP_ID in k.paired_devices()}

    # El navegador debe comprobar siempre si la página o los scripts han cambiado (con una
    # actualización de Sk-kST, si no, seguiría usando la versión anterior de su caché).
    @app.middleware("http")
    async def no_stale_cache(request, call_next):
        response = await call_next(request)
        if request.url.path == "/" or request.url.path.startswith("/static/"):
            response.headers["Cache-Control"] = "no-cache"
        return response

    @app.get("/")
    def index():
        return FileResponse(STATIC / "index.html")

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app


def local_day(ts: str) -> str:
    """Día local de una hora UTC: una salida nocturna cuenta en el día en que la hiciste."""
    return datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone().date().isoformat()


def activity_id_of(res: ImportResult) -> str | None:
    """Id con el que queda guardada la actividad al importar un solo fichero."""
    if res.added or res.replaced:
        return (res.added or res.replaced)[0]["id"]
    if res.duplicates:
        return res.duplicates[0][1]["id"]
    return None


def _already_running(url: str) -> bool:
    """¿Hay ya un Sk-kST respondiendo en esa dirección? (p. ej. doble clic con el programa ya abierto)."""
    import json
    import urllib.request

    try:
        with urllib.request.urlopen(url + "api/info", timeout=1.5) as r:
            return "version" in json.loads(r.read().decode("utf-8"))
    except Exception:
        return False


def _port_free(host: str, port: int) -> bool:
    """¿Se puede escuchar ahí? Es inmediato; en Windows, llamar a un puerto cerrado tarda unos 2 s en fallar."""
    import socket

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):  # Windows
            s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            s.bind((host, port))
            return True
        except OSError:
            return False


def _open_when_ready(server, url: str) -> None:
    """Abre el navegador en cuanto el servidor atiende."""
    import webbrowser

    until = time.monotonic() + 30
    while not server.started and time.monotonic() < until:
        time.sleep(0.05)
    if server.started:
        webbrowser.open(url)


def run(library: Library, host: str = "127.0.0.1", port: int = 8765, open_browser: bool = True) -> None:
    """Arranca la web local. Si ya está abierta, solo abre el navegador (una sola instancia).
    Se cierra con el botón «Salir» de la web o con Ctrl+C."""
    import threading
    import webbrowser

    import uvicorn

    url = f"http://{host}:{port}/"
    if not _port_free(host, port) and _already_running(url):
        print(tr(f"Sk-kST ya está abierto en {url}: abro el navegador.", f"Sk-kST is already open at {url}: opening the browser."))
        if open_browser:
            webbrowser.open(url)
        return
    app = create_app(library)
    server = uvicorn.Server(uvicorn.Config(app, host=host, port=port, log_level="warning"))
    app.state.server = server  # para el botón «Salir»
    app.state.start_stats()
    print(tr(f"Sk-kST {__version__} abierto en {url}  (biblioteca: {library.root})", f"Sk-kST {__version__} open at {url}  (library: {library.root})"))
    print(tr("Para cerrarlo: botón «Salir» de la web, o Ctrl+C aquí.", "To close it: the “Quit” button on the web page, or Ctrl+C here."))
    if open_browser:
        threading.Thread(target=_open_when_ready, args=(server, url), daemon=True).start()
    try:
        server.run()
    except KeyboardInterrupt:  # Ctrl+C: uvicorn ya ha parado el servidor, solo relanza la interrupción
        pass
    print(tr("Sk-kST cerrado.", "Sk-kST closed."))
