"""Lectura de rutas y actividades: GPX, FIT y TCX, también comprimidos con gzip (.gpx.gz, .fit.gz,
.tcx.gz, como los del archivo de Strava)."""

from __future__ import annotations

import gzip
import zlib
from pathlib import Path

from ..model import Track
from ..i18n import tr

FORMATS = (".gpx", ".fit", ".tcx")
SUPPORTED = FORMATS + tuple(f + ".gz" for f in FORMATS)

# Valor para el atributo `accept` de los selectores de ficheros del editor.
ACCEPT = ",".join(SUPPORTED + (".gz",))


class UnsupportedFormat(ValueError):
    pass


def track_format(path: str | Path) -> str | None:
    """Formato real de un fichero: '.gpx', '.fit' o '.tcx' (también si va comprimido), o None."""
    name = Path(path).name.lower()
    if name.endswith(".gz"):
        name = name[:-3]
    ext = Path(name).suffix
    return ext if ext in FORMATS else None


def is_supported(path: str | Path) -> bool:
    return track_format(path) is not None


def base_name(path: str | Path) -> str:
    """Nombre sin extensiones de formato: 'salida.fit.gz' → 'salida'."""
    name = Path(path).name
    if name.lower().endswith(".gz"):
        name = name[:-3]
    if Path(name).suffix.lower() in FORMATS:
        name = name[: -len(Path(name).suffix)]
    return name


def read_bytes(path: str | Path) -> bytes:
    """Contenido del fichero, descomprimido si es .gz."""
    p = Path(path)
    data = p.read_bytes()
    if p.name.lower().endswith(".gz") or data[:2] == b"\x1f\x8b":
        try:
            data = gzip.decompress(data)
        except (OSError, EOFError, zlib.error) as exc:
            raise UnsupportedFormat(f"{p.name}: " + tr("fichero .gz dañado", "damaged .gz file") + f" ({exc})") from exc
    return data


def read_track(path: str | Path) -> Track:
    p = Path(path)
    fmt = track_format(p)
    if fmt is None:
        raise UnsupportedFormat(tr(f"Formato no soportado: {p.name} (se admite {', '.join(SUPPORTED)})",
                                  f"Unsupported format: {p.name} (supported: {', '.join(SUPPORTED)})"))
    data = read_bytes(p)
    name = base_name(p)
    if fmt == ".gpx":
        from .gpx import read_gpx

        return read_gpx(data, source=str(p), default_name=name)
    if fmt == ".fit":
        from .fit import read_fit

        return read_fit(data, source=str(p), default_name=name)
    from .tcx import read_tcx

    return read_tcx(data, source=str(p), default_name=name)


def iter_activity_files(paths: list[str | Path], recursive: bool = True) -> list[Path]:
    out: list[Path] = []
    for raw in paths:
        p = Path(raw)
        if p.is_dir():
            it = p.rglob("*") if recursive else p.glob("*")
            out.extend(sorted(f for f in it if f.is_file() and is_supported(f)))
        elif p.is_file():
            out.append(p)
    return out
