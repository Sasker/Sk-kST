"""Generación del paquete PC → Karoo (ver shared/format/README.md)."""

from __future__ import annotations

import gzip
import hashlib
import json
import shutil
from collections import defaultdict
from pathlib import Path

from . import FORMAT_VERSION, geohash
from .library import Library, now_iso


def _dumps(data: dict) -> bytes:
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")


def build_package(library: Library, out_dir: Path, authoritative: bool = False) -> dict:
    """Escribe index.json, cells/*.json.gz y records.json. Devuelve el índice.

    authoritative=True (lo usa `karoo sync`): el Karoo sustituirá sus récords por los del paquete."""
    segments = library.segments()
    by_cell: dict[str, list[dict]] = defaultdict(list)
    for s in segments:
        by_cell[s["cell"]].append(s)

    cells_dir = out_dir / "cells"
    if cells_dir.exists():
        shutil.rmtree(cells_dir)
    cells_dir.mkdir(parents=True)

    cells_index: dict[str, dict] = {}
    for cell, segs in sorted(by_cell.items()):
        payload = {"format": FORMAT_VERSION, "cell": cell, "segments": sorted(segs, key=lambda s: s["id"])}
        blob = gzip.compress(_dumps(payload), mtime=0)
        (cells_dir / f"{cell}.json.gz").write_bytes(blob)
        cells_index[cell] = {"count": len(segs), "sha256": hashlib.sha256(blob).hexdigest()}

    versions = {s["id"]: s["version"] for s in segments}
    records = {
        sid: r for sid, r in library.records().items() if versions.get(sid) == r["segment_version"]
    }
    (out_dir / "records.json").write_bytes(_dumps({"format": FORMAT_VERSION, "records": records}))

    index = {
        "format": FORMAT_VERSION,
        "generated_at": now_iso(),
        "geohash_precision": geohash.PRECISION,
        "segment_count": len(segments),
        "cells": cells_index,
    }
    if authoritative:
        index["authoritative"] = True
    (out_dir / "index.json").write_bytes(_dumps(index))
    return index


def read_cell(path: Path) -> dict:
    return json.loads(gzip.decompress(path.read_bytes()))
