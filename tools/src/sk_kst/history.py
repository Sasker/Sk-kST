"""Escaneo de actividades para encontrar esfuerzos y actualizar los PR (lo usan la CLI y la app)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .io import read_track
from .library import Library
from .matcher import Effort, MatchOptions, find_efforts


@dataclass
class ScanResult:
    files: int = 0
    skipped_no_time: list[str] = field(default_factory=list)
    errors: list[tuple[str, str]] = field(default_factory=list)
    efforts: list[Effort] = field(default_factory=list)
    new_records: list[Effort] = field(default_factory=list)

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
    res.new_records = lib.apply_efforts(res.efforts, by_id)
    return res
