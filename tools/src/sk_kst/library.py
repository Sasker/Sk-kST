"""Biblioteca local del usuario en el PC: segmentos definidos y récords.

    <library>/
      segments/<id>.json   {"segment": {...formato v1...}, "meta": {...}}
      records.json         formato v1 (shared/format/schemas/records.schema.json)
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from .matcher import Effort, iso


def default_library_path() -> Path:
    env = os.environ.get("SK_KST_LIBRARY")
    return Path(env) if env else Path.home() / ".sk-kst" / "library"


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

    # --- segmentos -------------------------------------------------------------------------
    def save_segment(self, segment: dict, meta: dict) -> Path:
        path = self.segments_dir / f"{segment['id']}.json"
        _write_json(path, {"segment": segment, "meta": meta})
        return path

    def load_segment(self, seg_id: str) -> dict:
        path = self.segments_dir / f"{seg_id}.json"
        if not path.exists():
            raise KeyError(seg_id)
        return json.loads(path.read_text(encoding="utf-8"))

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

    def remove_segment(self, seg_id: str) -> None:
        (self.segments_dir / f"{seg_id}.json").unlink()
        recs = self.records()
        if recs.pop(seg_id, None) is not None:
            self._save_records(recs)

    # --- récords ---------------------------------------------------------------------------
    def records(self) -> dict[str, dict]:
        if not self.records_path.exists():
            return {}
        return json.loads(self.records_path.read_text(encoding="utf-8")).get("records", {})

    def _save_records(self, records: dict[str, dict]) -> None:
        _write_json(self.records_path, {"format": 1, "records": records})

    def apply_efforts(self, efforts: list[Effort], segments_by_id: dict[str, dict]) -> ApplyResult:
        """Incorpora pasadas completadas: el PR se queda con el mejor tiempo y `recent` con las
        RECENT_MAX más recientes por fecha (no las mejores). Ignora duplicados y otras versiones."""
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
                recent = cur["recent"] = [{k: cur[k] for k in ("time_s", "achieved_at", "source", "time_profile")}]
                changed = True
            if any(p["achieved_at"] == pas["achieved_at"] for p in recent):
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
        return res


RECENT_MAX = 6


@dataclass
class ApplyResult:
    new_records: list[Effort] = field(default_factory=list)  # pasadas que son nuevo PR (la mejor por segmento)
    added: int = 0  # pasadas nuevas incorporadas al historial


def _pass(e: Effort) -> dict:
    return {
        "time_s": round(e.elapsed_s, 2),
        "achieved_at": iso(e.started_at),
        "source": Path(e.source).name if e.source else "karoo",
        "time_profile": {"step_m": e.profile_step_m, "t": [round(t, 2) for t in e.time_profile or []]},
    }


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
