from __future__ import annotations

import io
import warnings
from datetime import datetime, timezone

import fitdecode

from ..model import Track, TrackPoint

_SEMICIRCLE = 180.0 / 2**31

# Muchos FIT (Karoo, Garmin) traen campos de desarrollador sin descripción: fitdecode avisa de cada uno
# por consola. Son inofensivos para lo que leemos (posición, altitud, hora y pulso).
warnings.filterwarnings("ignore", category=UserWarning, module="fitdecode")


def read_fit(data: bytes, source: str, default_name: str) -> Track:
    """Lee mensajes `record` de una actividad o curso FIT (los puntos sin posición se ignoran)."""
    points: list[TrackPoint] = []
    name = ""
    with fitdecode.FitReader(io.BytesIO(data), check_crc=fitdecode.CrcCheck.WARN) as reader:
        for frame in reader:
            if not isinstance(frame, fitdecode.FitDataMessage):
                continue
            if frame.name == "course" and frame.has_field("name"):
                name = str(frame.get_value("name") or "")
            if frame.name != "record":
                continue
            lat = _get(frame, "position_lat")
            lon = _get(frame, "position_long")
            if lat is None or lon is None:
                continue
            ele = _get(frame, "enhanced_altitude")
            if ele is None:
                ele = _get(frame, "altitude")
            hr = _get(frame, "heart_rate")
            t = _get(frame, "timestamp")
            if isinstance(t, datetime) and t.tzinfo is None:
                t = t.replace(tzinfo=timezone.utc)
            points.append(
                TrackPoint(
                    lat=float(lat) * _SEMICIRCLE,
                    lon=float(lon) * _SEMICIRCLE,
                    ele=float(ele) if ele is not None else None,
                    time=t if isinstance(t, datetime) else None,
                    hr=float(hr) if isinstance(hr, (int, float)) and hr > 0 else None,
                )
            )
    return Track(name=name or default_name, source=source, points=points)


def _get(frame, field: str):
    if not frame.has_field(field):
        return None
    return frame.get_value(field)
