"""Carpeta personal de actividades: una copia de cada salida analizada, sin duplicados.

    <activities>/
      2026/2026-11-22_0807_Vuelta corta.fit
      index.json   {"format": 1, "activities": [{id, file, name, started_at, ...}]}

Una misma salida puede llegar dos veces (de Strava y del Karoo, o con otro nombre): se reconoce por la
hora de inicio (±60 s) y la distancia, y se guarda una sola copia, con preferencia por el FIT.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from .io import base_name, read_track, track_format
from .i18n import tr
from .library import Library, _locked, now_iso
from .matcher import Effort, find_efforts, iso
from .metrics import STATS_VERSION, average_hr, hr_metrics, ride_stats, stopped_time
from .model import Track
from .analysis import climb_efforts, difficulty
from .similar import RouteShape, route_cells, similarity
from .suggest import find, measure_files
from .sports import SEGMENT_SPORTS, SPORTS, detect, sport_of

SAME_START_S = 60.0
# Huella de una actividad: una muestra fija de sus coordenadas exactas (al millonésimo de grado).
# karoo-ride-replay graba un FIT nuevo con las MISMAS coordenadas de otra salida (comprobado: 100 %
# iguales), mientras que repetir una ruta de verdad no coincide casi nunca (0 %, por el ruido del GPS).
FP_EVERY = 32  # se guarda ~1 de cada 32 puntos (elegidos por su valor, así se eligen los mismos)
REPLAY_MATCH = 0.8
REPLAY_MIN_POINTS = 5  # con menos muestras (salida corta) se comparan todos sus puntos, leyendo la otra salida
REPLAY_MIN_FULL = 20  # puntos distintos que hacen falta para esa comparación completa
REPLAY_READS = 40  # salidas que se leen como mucho para ella, de la más reciente a la más antigua
SIM_TOLERANCE_S = 2.0  # la misma pasada medida por el Karoo y calculada desde el FIT
MIN_BARE_S = 300.0  # una actividad sin GPS (pesas, rodillo) tiene que durar al menos esto
MIN_DISTANCE_M = 200.0  # menos que esto no es una salida (actividad empezada y parada al momento)
SAME_DISTANCE = 0.10  # ±10 %
_UNNAMED = re.compile(r"^[0-9a-f-]{16,}$|^\d+$", re.I)  # nombres de fichero sin sentido (uuid del Karoo, id de Strava)


@dataclass
class ImportResult:
    files: int = 0
    added: list[dict] = field(default_factory=list)
    replaced: list[dict] = field(default_factory=list)  # duplicados que sustituyen a una copia peor
    duplicates: list[tuple[str, dict]] = field(default_factory=list)  # (fichero, actividad que ya estaba)
    no_time: list[str] = field(default_factory=list)
    errors: list[tuple[str, str]] = field(default_factory=list)
    efforts: list[Effort] = field(default_factory=list)
    new_records: list[Effort] = field(default_factory=list)
    passes_added: int = 0
    known: int = 0  # ya guardadas o ya descartadas antes: se reconocen por su huella sin leerlas
    simulated: list[tuple[str, str]] = field(default_factory=list)  # (fichero, motivo): salidas de prueba
    too_short: list[str] = field(default_factory=list)  # actividades de menos de 200 m
    done: int = 0  # ficheros procesados (para el progreso)
    current: str = ""


Progress = Callable[[ImportResult], None]


def fingerprint(track: Track) -> list[int]:
    out = set()
    for p in track.points:
        la, lo = round(p.lat * 1e6), round(p.lon * 1e6)
        if (la * 7 + lo) % FP_EVERY == 0:
            out.add((la * 1_000_003 + lo) & 0xFFFFFFFF)
    return sorted(out)


def _coords(track: Track) -> set[tuple[int, int]]:
    return {(round(p.lat * 1e6), round(p.lon * 1e6)) for p in track.points}


def _parse(ts: str) -> datetime:
    return datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def _safe(name: str) -> str:
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", name).strip(" .")
    return name[:60] or "Salida"


def display_name(track: Track, original: str) -> str:
    name = (track.name or "").strip()
    if not name or _UNNAMED.match(name):
        name = base_name(original)
    return "Salida" if _UNNAMED.match(name) else name


def _bbox(track: Track) -> list[float] | None:
    if not track.points:
        return None  # sin GPS
    lats = [p.lat for p in track.points]
    lons = [p.lon for p in track.points]
    return [round(min(lats), 5), round(min(lons), 5), round(max(lats), 5), round(max(lons), 5)]


class ActivityStore:
    def __init__(self, library: Library) -> None:
        self.library = library
        self.root = library.activities_dir
        self.index_path = self.root / "index.json"
        self.metrics_path = self.root / "metrics.json"
        self.cells_path = self.root / "route_cells.json"
        self.climbs_path = self.root / "climb_efforts.json"
        self.paths_path = self.root / "climb_paths.json.gz"
        self.suggestions_path = self.root / "climb_suggestions.json"

    # --- índice ------------------------------------------------------------------------------
    # index.json: {"format": 1, "activities": [...], "skipped": {huella: motivo}, "folders": [...],
    #              "simulated": [{segment_id, segment_version, elapsed_s, t}]}  (pasadas de salidas simuladas)
    @_locked
    def _load(self) -> dict:
        if not self.index_path.exists():
            return {"format": 1, "activities": [], "skipped": {}, "folders": []}
        doc = json.loads(self.index_path.read_text(encoding="utf-8"))
        doc.setdefault("skipped", {})
        doc.setdefault("folders", [])
        return doc

    @_locked
    def _write(self, doc: dict) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        if self.index_path.exists():  # las carpetas se pueden cambiar mientras dura una importación
            doc["folders"] = json.loads(self.index_path.read_text(encoding="utf-8")).get("folders", doc["folders"])
        # Copia ordenada para escribir: no se cambia la lista de `doc`, que el importador sigue usando.
        out = doc | {"activities": sorted(doc["activities"], key=lambda a: a["started_at"])}
        tmp = self.index_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self.index_path)

    def all(self) -> list[dict]:
        return sorted(self._load()["activities"], key=lambda a: a["started_at"], reverse=True)

    def _save(self, acts: list[dict]) -> None:
        doc = self._load()
        doc["activities"] = acts
        self._write(doc)

    # Aparte, para no hacer pesado el índice, y por actividad: metrics.json {id: {"hr_hist": …}} y
    # route_cells.json {id: [cuadrículas de ~100 m por las que pasa]}, para encontrar salidas parecidas, y
    # climb_efforts.json {id: [[segundos, W/kg], ...]}, para estimar el umbral de potencia.
    @staticmethod
    @_locked
    def _read_side(path: Path) -> dict:
        return json.loads(path.read_text(encoding="utf-8")).get("activities", {}) if path.exists() else {}

    def metrics(self) -> dict[str, dict]:
        return self._read_side(self.metrics_path)

    def climb_efforts(self) -> dict[str, list[list[float]]]:
        return self._read_side(self.climbs_path)

    @_locked
    def _save_measures(self, changed: dict[str, dict]) -> None:
        """Guarda lo medido de esas actividades ({"hr", "cells", "climbs"}) y olvida las borradas."""
        if not changed:
            return
        known = {a["id"] for a in self._load()["activities"]}
        self.root.mkdir(parents=True, exist_ok=True)
        for path, key in ((self.metrics_path, "hr"), (self.cells_path, "cells"), (self.climbs_path, "climbs")):
            merged = self._read_side(path) | {k: v[key] for k, v in changed.items()}
            out = {k: v for k, v in merged.items() if v and k in known}
            tmp = path.with_suffix(".json.tmp")
            tmp.write_text(json.dumps({"format": 1, "activities": out}, separators=(",", ":")), encoding="utf-8")
            tmp.replace(path)

    # --- subidas que repites (suggest.py) ------------------------------------------------------
    # climb_paths.json.gz guarda el recorrido de cada salida: leerlas todas lleva minutos y solo se hace una vez.
    @_locked
    def _climb_paths(self) -> dict[str, dict | None]:
        if not self.paths_path.exists():
            return {}
        return json.loads(gzip.decompress(self.paths_path.read_bytes()))["activities"]

    @_locked
    def _save_climb_paths(self, paths: dict[str, dict | None]) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        tmp = self.paths_path.with_suffix(".tmp")
        tmp.write_bytes(gzip.compress(json.dumps({"format": 1, "activities": paths}, separators=(",", ":")).encode(), 6))
        tmp.replace(self.paths_path)

    def _bike_rides(self) -> list[dict]:
        return [a for a in self.all() if a["bbox"] is not None and sport_of(a) in SEGMENT_SPORTS]

    @_locked
    def climb_suggestions(self) -> dict:
        """{"climbs": [...] o None si nunca se ha buscado, "hidden": extremos de las descartadas, "seen": actividades}."""
        if not self.suggestions_path.exists():
            return {"climbs": None, "hidden": [], "seen": []}
        return json.loads(self.suggestions_path.read_text(encoding="utf-8"))

    @_locked
    def _write_suggestions(self, doc: dict) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        tmp = self.suggestions_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(doc, separators=(",", ":")), encoding="utf-8")
        tmp.replace(self.suggestions_path)

    def hide_climb(self, ends: list[list[float]] | None) -> None:
        """Deja de proponer esa subida; None: vuelve a proponerlas todas."""
        doc = self.climb_suggestions()
        self._write_suggestions(doc | {"hidden": [] if ends is None else [*doc["hidden"], ends]})

    def pending_climbs(self) -> int:
        """Salidas que no entraron en la última búsqueda."""
        seen = set(self.climb_suggestions()["seen"])
        return sum(a["id"] not in seen for a in self._bike_rides())

    def search_climbs(self, res: ImportResult | None = None) -> ImportResult:
        """Busca las subidas repetidas. Lee solo las salidas que no conocía; progreso en `res`."""
        res = res or ImportResult()
        rides = self._bike_rides()
        known = {a["id"] for a in rides}
        paths = {i: p for i, p in self._climb_paths().items() if i in known}
        todo = [a for a in rides if a["id"] not in paths]
        res.files = len(todo)
        for n, (a, measured) in enumerate(zip(todo, measure_files([str(self.path(a)) for a in todo])), start=1):
            res.current, res.done = a.get("title") or a["name"], n
            paths[a["id"]] = measured
            if n % 100 == 0:  # si se cierra el programa, no se empieza de cero
                self._save_climb_paths(paths)
        self._save_climb_paths(paths)

        def tick(done: int, total: int) -> None:
            res.done, res.files = done, total

        res.current = tr("Comparando las subidas…", "Comparing the climbs…")
        found = find({i: p for i, p in paths.items() if p}, {a["id"]: a["started_at"][:10] for a in rides}, tick)
        res.done = res.files
        self._write_suggestions(self.climb_suggestions() | {"climbs": found, "seen": sorted(known)})
        return res

    def similar(self, act_id: str) -> list[tuple[dict, float]]:
        """Actividades del mismo tipo que pasan casi por el mismo sitio, de más a menos parecida."""
        act, cells = self.get(act_id), self._read_side(self.cells_path)
        if act_id not in cells:
            return []
        mine, out = RouteShape(cells[act_id]), []
        for a in self.all():
            if a["id"] == act_id or a["id"] not in cells or sport_of(a) != sport_of(act):
                continue
            if not 0.55 <= a["distance_m"] / max(1.0, act["distance_m"]) <= 1.8:
                continue
            share = similarity(mine, RouteShape(cells[a["id"]]))
            if share:
                out.append((a, share))
        return sorted(out, key=lambda x: (-round(x[1], 2), x[0]["started_at"]))

    def outdated(self) -> list[dict]:
        """Actividades calculadas con una versión anterior, o con pasadas sin su pulso o sus paradas anotadas."""
        todo = self.library.incomplete_passes()
        return [a for a in self.all() if a.get("stats_v") != STATS_VERSION or a["id"] in todo]

    def complete_stats(self, res: ImportResult | None = None) -> ImportResult:
        """Recalcula las actividades de `outdated` leyendo su fichero una vez. Progreso en `res`."""
        res = res or ImportResult()
        todo = self.outdated()
        res.files = len(todo)
        pending: dict[str, dict] = {}
        measures: dict[str, dict] = {}
        incomplete = self.library.incomplete_passes()
        segments = {s["id"]: s for s in self.library.segments()}
        completed: dict[tuple[str, int, str], dict] = {}

        def flush() -> None:
            if not pending:
                return
            doc = self._load()
            for a in doc["activities"]:
                if a["id"] in pending:
                    a.update(pending[a["id"]])
            self._write(doc)
            self._save_measures(measures)
            self.library.complete_passes(completed)
            completed.clear()
            pending.clear()
            measures.clear()

        for n, a in enumerate(todo, start=1):
            res.current = f"{a['name']} · {a['started_at'][:10]}"
            try:
                t = read_track(self.path(a))
                pending[a["id"]] = _computed(t, a["distance_m"])
                measures[a["id"]] = _measured(t)
                for sid, p in incomplete.get(a["id"], []):
                    at, ver = _parse(p["achieved_at"]), p["segment_version"]
                    new = {"avg_hr": average_hr(t, at, p["time_s"]), "stop_s": stopped_time(t, at, p["time_s"])}
                    seg = segments.get(sid)
                    if not p.get("time_profile") and seg and seg["version"] == ver:  # de antes de guardarlo: la Media 6 lo necesita
                        same = next((e for e in find_efforts(t, seg) if e.status == "completed" and iso(e.started_at) == p["achieved_at"]), None)
                        if same and same.time_profile:
                            new["time_profile"] = {"step_m": same.profile_step_m, "t": [round(x, 2) for x in same.time_profile]}
                    completed[sid, ver, p["achieved_at"]] = new
            except Exception as exc:  # fichero desaparecido o dañado: seguir con el resto
                res.errors.append((a["file"], str(exc)))
            res.done = n
            if len(pending) >= 50:
                flush()
        flush()
        res.current = ""
        return res

    def set_sport(self, act_id: str, sport: str | None) -> dict:
        """Tipo elegido a mano (None: volver al detectado). Si deja de ser de bici, sus pasadas por los
        segmentos se quitan; si pasa a serlo, se buscan. Devuelve la actividad."""
        if sport is not None and sport not in SPORTS:
            raise ValueError(sport)
        doc = self._load()
        act = next((a for a in doc["activities"] if a["id"] == act_id), None)
        if act is None:
            raise KeyError(act_id)
        before = sport_of(act) in SEGMENT_SPORTS
        if sport is None or sport == act.get("sport_auto"):
            act.pop("sport", None)
        else:
            act["sport"] = sport
        self._write(doc)
        after = sport_of(act) in SEGMENT_SPORTS
        if before and not after:
            self.library.drop_activity_passes(act_id)
        elif after and not before and act["bbox"]:
            self._scan([(act, read_track(self.path(act)))], self.library.segments(), ImportResult())
        return act

    def update(self, act_id: str, fields: dict) -> None:
        """Completa datos de una actividad (p. ej. pulso y tiempo en movimiento de las antiguas)."""
        doc = self._load()
        for a in doc["activities"]:
            if a["id"] == act_id:
                a.update(fields)
                self._write(doc)
                return

    def set_title(self, act_id: str, title: str) -> dict:
        """Nombre o descripción propios de una actividad (vacío = quitarlo). Devuelve la actividad."""
        doc = self._load()
        for a in doc["activities"]:
            if a["id"] == act_id:
                title = " ".join(title.split())[:120]
                if title:
                    a["title"] = title
                else:
                    a.pop("title", None)
                self._write(doc)
                return a
        raise KeyError(act_id)

    # --- FIT ya vistos en el Karoo (para no bajarlos otra vez) ---------------------------------
    def karoo_seen(self) -> dict[str, int]:
        return self._load().get("karoo_seen", {})

    def mark_karoo_seen(self, seen: dict[str, int]) -> None:
        doc = self._load()
        doc["karoo_seen"] = seen
        self._write(doc)

    # --- carpetas recordadas (para «Actualizar») ----------------------------------------------
    def folders(self) -> list[str]:
        return self._load()["folders"]

    def remember_folder(self, folder: Path) -> None:
        doc = self._load()
        f = str(Path(folder).resolve())
        if f not in doc["folders"]:
            doc["folders"].append(f)
            self._write_folders(doc["folders"])

    def forget_folder(self, folder: str) -> None:
        doc = self._load()
        if folder in doc["folders"]:
            doc["folders"].remove(folder)
            self._write_folders(doc["folders"])

    @_locked
    def _write_folders(self, folders: list[str]) -> None:
        doc = self._load()
        self.index_path.parent.mkdir(parents=True, exist_ok=True)
        doc["folders"] = folders
        tmp = self.index_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self.index_path)

    def get(self, act_id: str) -> dict:
        for a in self.all():
            if a["id"] == act_id:
                return a
        raise KeyError(act_id)

    def path(self, act: dict) -> Path:
        return self.root / act["file"]

    def track(self, act_id: str) -> Track:
        return read_track(self.path(self.get(act_id)))

    # --- importar ----------------------------------------------------------------------------
    def _find_duplicate(self, acts: list[dict], started: datetime, distance: float, gps: bool = True) -> dict | None:
        for a in acts:
            if not gps and a["bbox"] and -SAME_START_S <= (started - _parse(a["started_at"])).total_seconds() < a["elapsed_s"]:
                return a  # el reloj grabó sin GPS una salida que ya está con GPS
            if abs((_parse(a["started_at"]) - started).total_seconds()) > SAME_START_S:
                continue
            ref = max(a["distance_m"], distance, 1.0)
            if abs(a["distance_m"] - distance) / ref <= SAME_DISTANCE:
                return a
        return None

    def import_files(self, files: list[Path], scan: bool = True, progress: Progress | None = None,
                     res: ImportResult | None = None, test_windows: list[tuple[float, float]] | None = None,
                     detect_replays: bool = False) -> ImportResult:
        """Copia las actividades nuevas y busca en ellas pasadas por todos los segmentos.

        Los ficheros ya vistos (guardados, sin tiempos o repetidos) se reconocen por su huella sin
        volver a leerlos, así que añadir otra vez la misma carpeta solo procesa lo nuevo.

        Con salidas del Karoo: `test_windows` son las salidas en modo pruebas que apuntó la extensión
        (epoch inicio, fin) y `detect_replays` descarta además las reproducciones de otra salida."""
        res = res or ImportResult()
        res.files = len(files)
        doc = self._load()
        acts: list[dict] = doc["activities"]
        skipped: dict[str, str] = doc["skipped"]
        by_id = {a["id"]: a for a in acts}
        segments = self.library.segments() if scan else []
        dirty = False
        measures: dict[str, dict] = {}
        if doc.get("skipped_v") != 2:  # antes se descartaban las actividades sin GPS: se vuelven a mirar
            for k in [k for k, why in skipped.items() if why == "no_time"]:
                del skipped[k]
            doc["skipped_v"] = 2
        for n, f in enumerate(files, start=1):
            res.current = f.name
            try:
                data = f.read_bytes()
            except OSError as exc:
                res.errors.append((f.name, str(exc)))
                res.done = n
                continue
            act_id = hashlib.sha1(data).hexdigest()[:12]
            if act_id in by_id or act_id in skipped:
                res.known += 1
                res.done = n
                if progress:
                    progress(res)
                continue
            try:
                t = read_track(f)
            except Exception as exc:  # fichero dañado o no soportado: seguir con el resto
                res.errors.append((f.name, str(exc)))
                res.done = n
                continue
            gps = t.has_time and len(t.points) >= 2
            if not gps and _bare_seconds(t) >= MIN_BARE_S:
                t.points = []  # pesas, rodillo…: hora y pulso, sin ruta
            elif not gps:
                res.no_time.append(f.name)
                skipped[act_id] = "no_time"
                dirty = True
                res.done = n
                continue
            if gps and t.length_m < MIN_DISTANCE_M:
                res.too_short.append(f.name)
                skipped[act_id] = "too_short"
                dirty = True
                res.done = n
                continue
            why = self._simulated(t, acts, test_windows, detect_replays) if gps else None
            if why:
                res.simulated.append((f.name, why))
                skipped[act_id] = "simulated"
                doc.setdefault("simulated", []).extend(
                    {"segment_id": e.segment_id, "segment_version": e.segment_version, "elapsed_s": round(e.elapsed_s, 2),
                     "t": [round(x, 1) for x in e.time_profile]}
                    for seg in segments for e in find_efforts(t, seg) if e.status == "completed" and e.time_profile)
                dirty = True
                res.done = n
                continue
            dup = self._find_duplicate(acts, _start(t), t.length_m, gps)
            if dup is not None:
                better = gps and track_format(f) == ".fit" and track_format(dup["file"]) != ".fit"
                if not better:
                    res.duplicates.append((f.name, dup))
                    skipped[act_id] = "duplicate"
                    dirty = True
                    res.done = n
                    continue
                acts.remove(dup)
                by_id.pop(dup["id"], None)
                self.path(dup).unlink(missing_ok=True)
                skipped[dup["id"]] = "duplicate"  # si vuelve a aparecer la copia peor, se ignora
            entry = self._store(f, data, act_id, t)
            for k in ("title", "sport"):  # el FIT que sustituye a otra copia conserva lo que escribiste
                if dup is not None and dup.get(k):
                    entry[k] = dup[k]
            measures[act_id] = _measured(t)
            self._fingerprints()[act_id] = fingerprint(t)
            acts.append(entry)
            by_id[act_id] = entry
            dirty = True
            if dup is not None:
                self.library.relink_activity(dup["id"], act_id)
                res.replaced.append(entry)
            else:
                res.added.append(entry)
            # Se busca ya, para no tener cientos de rutas en memoria a la vez.
            self._find_in(entry, t, segments, res)
            res.done = n
            if progress:
                progress(res)
            if dirty and n % 50 == 0:  # guardar de vez en cuando: si se corta, no se pierde todo
                self._write(doc)
                dirty = False
        res.current = ""
        self._write(doc)
        self._save_measures(measures)
        self._save_fingerprints()
        if segments:
            self._apply(segments, res)
        return res

    # --- salidas simuladas -----------------------------------------------------------------------
    _fp_cache: dict[str, list[int]] | None = None

    def _fingerprints(self) -> dict[str, list[int]]:
        if self._fp_cache is None:
            p = self.root / "fingerprints.json"
            self._fp_cache = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
        return self._fp_cache

    def _save_fingerprints(self) -> None:
        if self._fp_cache is None:
            return
        self.root.mkdir(parents=True, exist_ok=True)
        tmp = self.root / "fingerprints.json.tmp"
        tmp.write_text(json.dumps(self._fp_cache, separators=(",", ":")), encoding="utf-8")
        tmp.replace(self.root / "fingerprints.json")

    def is_simulated_effort(self, e: Effort) -> bool:
        """¿Es una pasada de una salida simulada ya descartada, en esta sincronización o en otra?

        Se reconoce por el segmento y los tiempos de paso cada 25 m, no por la hora: karoo-ride-replay
        cambia el reloj del Karoo mientras reproduce, pero el FIT se graba con la hora de verdad."""
        def same(s: dict) -> bool:
            return (s["segment_id"] == e.segment_id and s["segment_version"] == e.segment_version
                    and abs(s["elapsed_s"] - e.elapsed_s) <= SIM_TOLERANCE_S and len(s["t"]) == len(e.time_profile or [])
                    and all(abs(a - b) <= SIM_TOLERANCE_S for a, b in zip(s["t"], e.time_profile)))

        return any(same(s) for s in self._load().get("simulated", []))

    def _simulated(self, t: Track, acts: list[dict], windows, detect_replays: bool) -> str | None:
        start = t.points[0].time.timestamp()
        for a, b in windows or []:
            if a - 120 <= start <= b + 120:
                return tr("salida en modo pruebas", "ride in test mode")
        if not detect_replays:
            return None
        mine = fingerprint(t)
        short = _coords(t) if len(mine) < REPLAY_MIN_POINTS else None
        if short is not None and len(short) < REPLAY_MIN_FULL:
            return None
        reads = 0
        lat, lon = t.points[0].lat, t.points[0].lon
        fps = self._fingerprints()
        for a in sorted(acts, key=lambda a: a["started_at"], reverse=True):
            bb = a["bbox"]
            if bb is None:
                continue
            if _parse(a["started_at"]).timestamp() >= start - SAME_START_S:
                continue  # la misma salida (duplicado) o una posterior: una reproducción va siempre después
            if not (bb[0] - 0.001 <= lat <= bb[2] + 0.001 and bb[1] - 0.001 <= lon <= bb[3] + 0.001):
                continue
            fp = fps.get(a["id"])
            if fp is None:  # actividad anterior a las huellas: se calcula una vez y se guarda
                try:
                    fp = fps[a["id"]] = fingerprint(read_track(self.path(a)))
                except Exception:
                    continue
            other = set(fp)
            same = sum(h in other for h in mine) >= REPLAY_MATCH * len(mine)
            if same and short is not None:  # con tan pocas muestras (o ninguna) no basta: se miran todos los puntos
                if reads >= REPLAY_READS:
                    break
                reads += 1
                try:
                    whole = _coords(read_track(self.path(a)))
                except Exception:
                    continue
                same = len(short & whole) >= REPLAY_MATCH * len(short)
            if same:
                return tr(f"reproducción de la salida del {a['started_at'][:10]} (mismas coordenadas)",
                          f"replay of the ride on {a['started_at'][:10]} (same coordinates)")
        return None

    def _store(self, src: Path, data: bytes, act_id: str, t: Track) -> dict:
        started, ended = _start(t), t.points[-1].time if t.points else t.bare[-1][0]
        local = started.astimezone()  # nombre con la hora local, como la ves en el Karoo o Strava
        name = display_name(t, src.name)
        ext = src.name[len(base_name(src.name)):]  # conserva .fit, .gpx.gz…
        rel = Path(f"{local:%Y}") / f"{local:%Y-%m-%d_%H%M}_{_safe(name)}{ext.lower()}"
        dest = self.root / rel
        if dest.exists():
            rel = rel.with_name(f"{rel.name[: -len(ext)]}_{act_id[:6]}{ext.lower()}")
            dest = self.root / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        return {
            "id": act_id,
            "file": rel.as_posix(),
            "name": name,
            "original_name": src.name,
            "started_at": iso(started),
            "elapsed_s": round((ended - started).total_seconds()),
            "distance_m": round(t.length_m, 1),
            "elev_gain_m": _gain(t),
            "bbox": _bbox(t),
            "imported_at": now_iso(),
            **_computed(t, t.length_m),
        }

    @staticmethod
    def _find_in(act: dict, t: Track, segments: list[dict], res: ImportResult) -> None:
        if sport_of(act) not in SEGMENT_SPORTS:
            return
        for s in segments:
            if not near_start(act["bbox"], s):
                continue
            for e in find_efforts(t, s):
                e.activity_id = act["id"]
                e.avg_hr = average_hr(t, e.started_at, e.elapsed_s)
                e.stop_s = stopped_time(t, e.started_at, e.elapsed_s) if e.status == "completed" else None
                res.efforts.append(e)

    def _scan(self, items: list[tuple[dict, Track]], segments: list[dict], res: ImportResult) -> None:
        for act, t in items:
            self._find_in(act, t, segments, res)
        self._apply(segments, res)

    def _apply(self, segments: list[dict], res: ImportResult) -> None:
        applied = self.library.apply_efforts(res.efforts, {s["id"]: s for s in segments})
        res.new_records = applied.new_records
        res.passes_added = applied.added

    def scan_segment(self, segment: dict, res: ImportResult | None = None) -> ImportResult:
        """Busca pasadas por un segmento (nuevo o modificado) en todas las actividades guardadas.
        Solo se leen las que pasan cerca de su inicio, de una en una (con progreso en `res`)."""
        res = res or ImportResult()
        acts = [a for a in self.all() if sport_of(a) in SEGMENT_SPORTS and near_start(a["bbox"], segment)]
        res.files = len(acts)
        for n, a in enumerate(acts, start=1):
            res.current = a["name"] + " · " + a["started_at"][:10]
            try:
                self._find_in(a, read_track(self.path(a)), [segment], res)
            except Exception as exc:
                res.errors.append((a["file"], str(exc)))
            res.done = n
        res.current = ""
        self._apply([segment], res)
        return res

    def rescan_all(self, res: ImportResult | None = None) -> ImportResult:
        """Busca pasadas de todos los segmentos en todas las actividades guardadas, leyendo cada
        actividad una sola vez (y solo las que pasan cerca del inicio de algún segmento)."""
        res = res or ImportResult()
        segments = self.library.segments()
        acts = [a for a in self.all() if sport_of(a) in SEGMENT_SPORTS and any(near_start(a["bbox"], s) for s in segments)]
        res.files = len(acts)
        for n, a in enumerate(acts, start=1):
            res.current = a["name"] + " · " + a["started_at"][:10]
            try:
                self._find_in(a, read_track(self.path(a)), segments, res)
            except Exception as exc:
                res.errors.append((a["file"], str(exc)))
            res.done = n
        res.current = ""
        self._apply(segments, res)
        return res

    def remove(self, act_id: str) -> int:
        """Quita una actividad que no debería contar (una prueba, o una que descartaste en el Karoo, que deja allí el
        fichero): fuera sus pasadas, rehace PR y Media 6 y no se vuelve a importar. El fichero se aparta en
        `quitadas/`, por si hiciera falta. Devuelve las pasadas quitadas."""
        act = self.get(act_id)
        src = self.path(act)
        if src.exists():
            kept = self.root / "quitadas" / f"{act_id}_{src.name}"
            kept.parent.mkdir(parents=True, exist_ok=True)
            src.replace(kept)
        self.remove_copy(act_id, "removed")
        return self.library.drop_activity_passes(act_id)

    def remove_copy(self, act_id: str, reason: str | None = None) -> None:
        """Quita una actividad de la carpeta. Con `reason`, se recuerda para no volver a importarla."""
        doc = self._load()
        act = next(a for a in doc["activities"] if a["id"] == act_id)
        self.path(act).unlink(missing_ok=True)
        doc["activities"].remove(act)
        if reason:
            doc["skipped"][act_id] = reason
        self._write(doc)


def _start(t: Track) -> datetime:
    return t.points[0].time if t.points else t.bare[0][0]


def _bare_seconds(t: Track) -> float:
    return (t.bare[-1][0] - t.bare[0][0]).total_seconds() if len(t.bare) > 1 else 0.0


def _measured(t: Track) -> dict:
    """Lo que se guarda aparte del índice (ver _save_measures)."""
    return {"hr": hr_metrics(t), "cells": route_cells(t), "climbs": climb_efforts(t)}


def _computed(t: Track, distance_m: float) -> dict:
    """Datos de index.json que se recalculan al cambiar STATS_VERSION."""
    stats = ride_stats(t)
    if not t.points:
        stats["moving_s"] = round(_bare_seconds(t))  # sin GPS no se sabe cuándo paras
    return stats | {"difficulty": difficulty(t) if t.points else None} | {"sport_auto": detect(t.sport, bool(t.points), distance_m, stats["moving_s"])}


def _gain(t: Track) -> float:
    eles = [p.ele for p in t.points if p.ele is not None]
    if len(eles) < 2:
        return 0.0
    # Umbral de 2 m para no sumar el ruido de la altitud.
    gain, ref = 0.0, eles[0]
    for e in eles[1:]:
        if e > ref + 2:
            gain += e - ref
            ref = e
        elif e < ref - 2:
            ref = e
    return round(gain)


def near_start(bbox: list[float] | None, segment: dict, margin_deg: float = 0.003) -> bool:
    """¿Puede la actividad pasar por el inicio del segmento? (margen ~300 m)."""
    if bbox is None:
        return False
    lat, lon = segment["start"]["lat"], segment["start"]["lon"]
    return (bbox[0] - margin_deg <= lat <= bbox[2] + margin_deg) and (bbox[1] - margin_deg <= lon <= bbox[3] + margin_deg)
