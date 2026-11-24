"""Lectura de rutas y actividades: GPX, FIT y TCX."""

from __future__ import annotations

from pathlib import Path

from ..model import Track

SUPPORTED = (".gpx", ".fit", ".tcx")


class UnsupportedFormat(ValueError):
    pass


def read_track(path: str | Path) -> Track:
    p = Path(path)
    ext = p.suffix.lower()
    if ext == ".gpx":
        from .gpx import read_gpx

        return read_gpx(p)
    if ext == ".fit":
        from .fit import read_fit

        return read_fit(p)
    if ext == ".tcx":
        from .tcx import read_tcx

        return read_tcx(p)
    raise UnsupportedFormat(f"Formato no soportado: {p.name} (se admite {', '.join(SUPPORTED)})")


def iter_activity_files(paths: list[str | Path], recursive: bool = True) -> list[Path]:
    out: list[Path] = []
    for raw in paths:
        p = Path(raw)
        if p.is_dir():
            it = p.rglob("*") if recursive else p.glob("*")
            out.extend(sorted(f for f in it if f.is_file() and f.suffix.lower() in SUPPORTED))
        elif p.is_file():
            out.append(p)
    return out
