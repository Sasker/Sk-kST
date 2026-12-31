"""Biblioteca local del usuario en el PC: segmentos definidos y récords.

    <library>/
      segments/<id>.json   {"segment": {...formato v1...}, "meta": {...}}
      records.json         formato v1 (shared/format/schemas/records.schema.json)
      passes.json          todas las pasadas completadas de cada segmento (no va al Karoo)
"""

from __future__ import annotations

import json
import os
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from .matcher import Effort, iso


def default_library_path() -> Path:
    env = os.environ.get("SK_KST_LIBRARY")
    return Path(env) if env else Path.home() / ".sk-kst" / "library"


def default_activities_path() -> Path:
    env = os.environ.get("SK_KST_ACTIVITIES")
    return Path(env) if env else Path.home() / ".sk-kst" / "activities"


# Un solo hilo a la vez lee o escribe la biblioteca: la búsqueda de pasadas va en segundo plano y,
# en Windows, reemplazar un fichero mientras otro hilo lo lee falla con PermissionError.
LOCK = threading.RLock()


def _locked(fn):
    def wrapper(*args, **kwargs):
        with LOCK:
            return fn(*args, **kwargs)

    wrapper.__name__ = fn.__name__
    wrapper.__doc__ = fn.__doc__
    return wrapper


@_locked
def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


class Library:
    def __init__(self, root: Path | None = None) -> None:
        self.root = Path(root) if root else default_library_path()
        self.segments_dir = self.root / "segments"
        self.records_path = self.root / "records.json"
        self.passes_path = self.root / "passes.json"
        # Copias de las actividades analizadas. Con la biblioteca por defecto, ~/.sk-kst/activities.
        self.activities_dir = default_activities_path() if root is None else self.root / "activities"

    # --- segmentos -------------------------------------------------------------------------
    @_locked
    def save_segment(self, segment: dict, meta: dict) -> Path:
        path = self.segments_dir / f"{segment['id']}.json"
        _write_json(path, {"segment": segment, "meta": meta})
        return path

    @_locked
    def load_segment(self, seg_id: str) -> dict:
        path = self.segments_dir / f"{seg_id}.json"
        if not path.exists():
            raise KeyError(seg_id)
        return json.loads(path.read_text(encoding="utf-8"))

    @_locked
    def segments(self) -> list[dict]:
        if not self.segments_dir.exists():
            return []
        out = []
        for p in sorted(self.segments_dir.glob("*.json")):
            out.append(json.loads(p.read_text(encoding="utf-8"))["segment"])
        return sorted(out, key=lambda s: s["name"].lower())

    def find(self, ref: str) -> dict:
        """Busca por id o por prefijo de id."""
        matches = [s for s in self.segments() if s["id"].startswith(ref.lower())]
        if len(matches) != 1:
            raise KeyError(ref)
        return matches[0]

    @_locked
    def remove_segment(self, seg_id: str) -> None:
        (self.segments_dir / f"{seg_id}.json").unlink()
        recs = self.records()
        if recs.pop(seg_id, None) is not None:
            self._save_records(recs)
        passes = self._load_passes()
        if passes.pop(seg_id, None) is not None:
            self._save_passes(passes)

    # --- historial completo de pasadas -------------------------------------------------------
    @_locked
    def _load_passes(self) -> dict[str, list[dict]]:
        if not self.passes_path.exists():
            return {}
        return json.loads(self.passes_path.read_text(encoding="utf-8")).get("passes", {})

    def _save_passes(self, passes: dict[str, list[dict]]) -> None:
        _write_json(self.passes_path, {"format": 1, "passes": passes})

    @_locked
    def passes(self, seg_id: str, version: int) -> list[dict]:
        """Pasadas completadas de esa versión del segmento, en orden cronológico.
        Las de antes de existir este historial se recuperan de records.json (PR y Media 6)."""
        own = [p for p in self._load_passes().get(seg_id, []) if p["segment_version"] == version]
        rec = self.records().get(seg_id)
        if rec and rec["segment_version"] == version:
            known = {p["achieved_at"] for p in own}
            for p in [rec, *(rec.get("recent") or [])]:
                if p["achieved_at"] not in known:
                    known.add(p["achieved_at"])
                    own.append({"segment_version": version, "time_s": p["time_s"], "achieved_at": p["achieved_at"],
                                "source": p.get("source", ""), "activity_id": None, "time_profile": p.get("time_profile")})
            # Perfiles que solo están en records.json (PR y Media 6), para los tiempos de paso de los parciales.
            profiles = {p["achieved_at"]: p.get("time_profile") for p in [rec, *(rec.get("recent") or [])]}
            for p in own:
                if not p.get("time_profile") and profiles.get(p["achieved_at"]):
                    p["time_profile"] = profiles[p["achieved_at"]]
        return sorted(own, key=lambda p: p["achieved_at"])

    def _add_passes(self, efforts: list[Effort], segments_by_id: dict[str, dict]) -> None:
        passes = self._load_passes()
        changed = False
        for e in efforts:
            seg = segments_by_id.get(e.segment_id)
            if e.status != "completed" or seg is None or e.segment_version != seg["version"]:
                continue
            lst = passes.setdefault(e.segment_id, [])
            at = iso(e.started_at)
            old = next((p for p in lst if p["achieved_at"] == at and p["segment_version"] == e.segment_version), None)
            if old is not None:
                if e.activity_id and not old.get("activity_id"):
                    old["activity_id"] = e.activity_id  # la misma pasada, ahora con su actividad guardada
                    changed = True
                if "avg_hr" not in old and e.activity_id:
                    old["avg_hr"] = e.avg_hr
                    changed = True
                if e.stop_s is not None and "stop_s" not in old:
                    old["stop_s"] = e.stop_s
                    changed = True
                if e.time_profile and not old.get("time_profile"):
                    old["time_profile"] = _profile(e)  # pasadas de antes de los parciales: se completan al buscar
                    changed = True
                continue
            lst.append({"segment_version": e.segment_version, "time_s": round(e.elapsed_s, 2), "achieved_at": at,
                        "source": Path(e.source).name if e.source else "karoo", "activity_id": e.activity_id,
                        **({"avg_hr": e.avg_hr} if e.activity_id else {}),
                        **({"stop_s": e.stop_s} if e.stop_s is not None else {}),
                        **({"time_profile": _profile(e)} if e.time_profile else {})})
            lst.sort(key=lambda p: p["achieved_at"])
            changed = True
        if changed:
            self._save_passes(passes)

    @_locked
    def relink_activity(self, old_id: str, new_id: str) -> None:
        """Una actividad se ha sustituido por otra copia mejor (p. ej. el FIT original)."""
        passes = self._load_passes()
        changed = False
        for lst in passes.values():
            for p in lst:
                if p.get("activity_id") == old_id:
                    p["activity_id"] = new_id
                    changed = True
        if changed:
            self._save_passes(passes)

    @_locked
    def incomplete_passes(self) -> dict[str, list[tuple[str, dict]]]:
        """{actividad: [(segmento, pasada), ...]} de las guardadas antes de anotar su pulso o sus paradas."""
        out: dict[str, list[tuple[str, dict]]] = {}
        for sid, lst in self._load_passes().items():
            for p in lst:
                if p.get("activity_id") and ("avg_hr" not in p or "stop_s" not in p):
                    out.setdefault(p["activity_id"], []).append((sid, p))
        return out

    @_locked
    def complete_passes(self, values: dict[tuple[str, int, str], dict]) -> None:
        """Añade lo que faltaba a las pasadas: {(segmento, versión, hora): {avg_hr, stop_s, …}}, y rehace la Media 6."""
        if not values:
            return
        passes = self._load_passes()
        for sid, lst in passes.items():
            for p in lst:
                p.update(values.get((sid, p["segment_version"], p["achieved_at"]), {}))
        self._save_passes(passes)
        self._refresh_recent({sid for sid, _, _ in values})

    def _refresh_recent(self, seg_ids: set[str]) -> None:
        """Rehace la Media 6 de records.json con el historial (sin las pasadas con parada: [for_average])."""
        records = self.records()
        changed = False
        for sid in seg_ids & set(records):
            rec = records[sid]
            pool = [p for p in self.passes(sid, rec["segment_version"]) if p.get("time_profile")]
            recent = [_only(p) for p in for_average(pool)]
            if recent and recent != rec.get("recent"):
                rec["recent"] = recent
                changed = True
        if changed:
            self._save_records(records)

    @_locked
    def drop_activity_passes(self, act_id: str) -> int:
        """Quita las pasadas de una actividad (p. ej. al marcarla como caminata) y rehace el PR y la
        Media 6 de los segmentos afectados con las demás. Devuelve cuántas ha quitado."""
        passes, records = self._load_passes(), self.records()
        dropped = 0
        for sid, lst in passes.items():
            gone = {p["achieved_at"] for p in lst if p.get("activity_id") == act_id}
            if not gone:
                continue
            dropped += len(gone)
            passes[sid] = [p for p in lst if p["achieved_at"] not in gone]
            rec = records.get(sid)
            if rec is None or not gone & {p["achieved_at"] for p in [rec, *(rec.get("recent") or [])]}:
                continue
            own = [p for p in passes[sid] if p["segment_version"] == rec["segment_version"]]
            # Las del historial al final: son las que saben si hubo parada.
            pool = {p["achieved_at"]: p for p in [rec, *(rec.get("recent") or []), *own]
                    if p["achieved_at"] not in gone and p.get("time_profile")}
            if not pool:
                del records[sid]
                continue
            left = [pool[at] for at in sorted(pool)]
            records[sid] = {"segment_version": rec["segment_version"], **_only(min(left, key=lambda p: p["time_s"])),
                            "recent": [_only(p) for p in for_average(left)]}
        if dropped:
            self._save_passes(passes)
            self._save_records(records)
        return dropped

    @_locked
    def activity_pass_counts(self) -> dict[str, int]:
        """Pasadas de cada actividad, contando solo la versión actual de cada segmento (al editar un
        segmento, las pasadas de la versión anterior se conservan en el historial pero no cuentan)."""
        versions = {s["id"]: s["version"] for s in self.segments()}
        out: dict[str, int] = {}
        for sid, lst in self._load_passes().items():
            for p in lst:
                if p.get("activity_id") and p["segment_version"] == versions.get(sid):
                    out[p["activity_id"]] = out.get(p["activity_id"], 0) + 1
        return out

    # --- récords ---------------------------------------------------------------------------
    @_locked
    def records(self) -> dict[str, dict]:
        if not self.records_path.exists():
            return {}
        return json.loads(self.records_path.read_text(encoding="utf-8")).get("records", {})

    def _save_records(self, records: dict[str, dict]) -> None:
        _write_json(self.records_path, {"format": 1, "records": records})

    @_locked
    def apply_efforts(self, efforts: list[Effort], segments_by_id: dict[str, dict]) -> ApplyResult:
        """Incorpora pasadas completadas: el PR se queda con el mejor tiempo y `recent` con las
        RECENT_MAX más recientes por fecha (no las mejores), sin las que tienen parada ([for_average]). Ignora duplicados y otras versiones."""
        # Pasadas ya conocidas, también las que salieron de la Media 6 (no se vuelven a contar).
        seen = {(sid, p["segment_version"], p["achieved_at"]) for sid, lst in self._load_passes().items() for p in lst}
        self._add_passes(efforts, segments_by_id)
        records = self.records()
        res = ApplyResult()
        best_new: dict[str, Effort] = {}
        changed = False
        for e in sorted(efforts, key=lambda x: x.started_at):
            seg = segments_by_id.get(e.segment_id)
            if e.status != "completed" or seg is None or e.segment_version != seg["version"]:
                continue
            pas = _pass(e)
            cur = records.get(e.segment_id)
            if cur is None or cur["segment_version"] != seg["version"]:
                # Primera pasada de esta versión: es a la vez PR y comienzo del historial.
                records[e.segment_id] = {"segment_version": seg["version"], **pas, "recent": [pas]}
                best_new[e.segment_id] = e
                res.added += 1
                changed = True
                continue
            recent = cur.get("recent")
            if recent is None:
                # Entrada anterior a Media 6: su PR fue una pasada real y es la primera del historial.
                recent = cur["recent"] = [_only(cur)]
                changed = True
            if (e.segment_id, e.segment_version, pas["achieved_at"]) in seen or any(p["achieved_at"] == pas["achieved_at"] for p in recent):
                continue  # la misma pasada ya estaba (p. ej. al volver a escanear la misma carpeta)
            recent.append(pas)
            recent.sort(key=lambda p: p["achieved_at"])
            del recent[:-RECENT_MAX]
            res.added += 1
            changed = True
            if pas["time_s"] < cur["time_s"]:
                cur.update(pas)
                best_new[e.segment_id] = e
        res.new_records = list(best_new.values())
        if changed:
            self._save_records(records)
        self._refresh_recent({e.segment_id for e in efforts})
        return res


RECENT_MAX = 6
MIN_CLEAN = 3  # con menos pasadas sin parada, la Media 6 las usa todas: mejor eso que quedarse sin referencia
PASS_KEYS = ("time_s", "achieved_at", "source", "time_profile")


def _only(p: dict) -> dict:
    """Los campos de una pasada en records.json (los que entiende el Karoo)."""
    return {k: p[k] for k in PASS_KEYS}


def without_stops(passes: list[dict]) -> list[dict]:
    """Las pasadas que sirven para comparar: sin ninguna parada. Si quedan menos de MIN_CLEAN, todas."""
    clean = [p for p in passes if not p.get("stop_s")]
    return clean if len(clean) >= MIN_CLEAN else passes


def for_average(passes: list[dict]) -> list[dict]:
    """Las que forman la Media 6: las últimas RECENT_MAX sin parada. `passes`, por fecha."""
    return without_stops(passes)[-RECENT_MAX:]


@dataclass
class ApplyResult:
    new_records: list[Effort] = field(default_factory=list)  # pasadas que son nuevo PR (la mejor por segmento)
    added: int = 0  # pasadas nuevas incorporadas al historial


def _pass(e: Effort) -> dict:
    return {
        "time_s": round(e.elapsed_s, 2),
        "achieved_at": iso(e.started_at),
        "source": Path(e.source).name if e.source else "karoo",
        "time_profile": _profile(e),
    }


def _profile(e: Effort) -> dict:
    return {"step_m": e.profile_step_m, "t": [round(t, 2) for t in e.time_profile or []]}


def media6(entry: dict | None) -> dict | None:
    """Media 6 de una entrada de records.json: tiempo medio, nº de pasadas y perfil medio punto a punto."""
    recent = (entry or {}).get("recent") or []
    if not recent:
        return None
    n = min(len(p["time_profile"]["t"]) for p in recent)
    profile = [round(sum(p["time_profile"]["t"][i] for p in recent) / len(recent), 2) for i in range(n)]
    return {
        "time_s": round(sum(p["time_s"] for p in recent) / len(recent), 2),
        "count": len(recent),
        "time_profile": {"step_m": recent[-1]["time_profile"]["step_m"], "t": profile},
    }


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
