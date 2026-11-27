"""Escaneo de actividades para encontrar esfuerzos y actualizar los PR (lo usan la CLI y la app)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .io import read_track
from .library import ApplyResult, Library
from .matcher import Effort, MatchOptions, find_efforts
from .model import Track


@dataclass
class ScanResult:
    files: int = 0
    skipped_no_time: list[str] = field(default_factory=list)
    errors: list[tuple[str, str]] = field(default_factory=list)
    efforts: list[Effort] = field(default_factory=list)
    new_records: list[Effort] = field(default_factory=list)
    added: int = 0  # pasadas nuevas incorporadas a Media 6

    @property
    def completed(self) -> int:
        return sum(1 for e in self.efforts if e.status == "completed")

    @property
    def aborted(self) -> int:
        return sum(1 for e in self.efforts if e.status == "aborted")


def scan_files(lib: Library, files: list[Path], options: MatchOptions = MatchOptions()) -> ScanResult:
    segs = lib.segments()
    by_id = {s["id"]: s for s in segs}
    res = ScanResult(files=len(files))
    for f in files:
        try:
            t = read_track(f)
        except Exception as exc:  # fichero corrupto o no soportado: seguir con el resto
            res.errors.append((f.name, str(exc)))
            continue
        if not t.has_time:
            res.skipped_no_time.append(f.name)
            continue
        for s in segs:
            res.efforts.extend(find_efforts(t, s, options))
    applied = lib.apply_efforts(res.efforts, by_id)
    res.new_records = applied.new_records
    res.added = applied.added
    return res


def seed_reference(lib: Library, segment: dict, track: Track, activity_id: str | None = None) -> ApplyResult:
    """Pasada de referencia: si la ruta con la que se crea el segmento es una actividad grabada,
    sus pasadas por el segmento son el PR inicial y el comienzo de Media 6."""
    if not track.has_time:
        return ApplyResult()
    efforts = find_efforts(track, segment)
    for e in efforts:
        e.activity_id = activity_id
    return lib.apply_efforts(efforts, {segment["id"]: segment})
