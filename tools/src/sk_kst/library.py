"""Biblioteca local del usuario en el PC: segmentos definidos y récords.

    <library>/
      segments/<id>.json   {"segment": {...formato v1...}, "meta": {...}}
      records.json         formato v1 (shared/format/schemas/records.schema.json)
"""

from __future__ import annotations

import json
import os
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

    def apply_efforts(self, efforts: list[Effort], segments_by_id: dict[str, dict]) -> list[Effort]:
        """Aplica la regla "el mejor tiempo gana". Devuelve los esfuerzos que son nuevo PR."""
        records = self.records()
        improved: dict[str, Effort] = {}  # solo el mejor por segmento
        for e in efforts:
            seg = segments_by_id.get(e.segment_id)
            if e.status != "completed" or seg is None or e.segment_version != seg["version"]:
                continue
            cur = records.get(e.segment_id)
            if cur and cur["segment_version"] == seg["version"] and cur["time_s"] <= e.elapsed_s:
                continue
            records[e.segment_id] = {
                "segment_version": e.segment_version,
                "time_s": round(e.elapsed_s, 2),
                "achieved_at": iso(e.started_at),
                "source": Path(e.source).name if e.source else "karoo",
                "time_profile": {"step_m": e.profile_step_m, "t": [round(t, 2) for t in e.time_profile or []]},
            }
            improved[e.segment_id] = e
        if improved:
            self._save_records(records)
        return list(improved.values())


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
