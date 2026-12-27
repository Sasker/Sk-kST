from __future__ import annotations

import re
from datetime import datetime, timezone

import gpxpy

from ..model import Track, TrackPoint


def read_gpx(data: bytes, source: str, default_name: str) -> Track:
    # Algunos exportadores dejan espacios o BOM antes de la cabecera XML.
    text = data.decode("utf-8-sig", errors="replace").lstrip()
    text, bare = _take_bare(text)
    doc = gpxpy.parse(text)

    points: list[TrackPoint] = []
    name = doc.name or ""
    sport = next((trk.type for trk in doc.tracks if trk.type), None)
    if not sport:  # algunos relojes (Amazfit) ponen <type> en otro sitio, donde gpxpy no lo lee
        m = re.search(r"<type>\s*(?:<!\[CDATA\[)?\s*([^<\]]+)", text)
        sport = m.group(1).strip() if m else None
    for trk in doc.tracks:
        name = name or (trk.name or "")
        for seg in trk.segments:
            for p in seg.points:
                points.append(_pt(p))
    if not points:  # rutas (rte) en lugar de tracks
        for rte in doc.routes:
            name = name or (rte.name or "")
            for p in rte.points:
                points.append(_pt(p))
    return Track(name=name or default_name, source=source, points=points, sport=sport, bare=bare)


_BARE_POINT = re.compile(r"<trkpt(?![^>]*\blat=)[^>]*?(?:/>|>.*?</trkpt>)", re.S)


def _take_bare(text: str) -> tuple[str, list[tuple[datetime, float | None]]]:
    """Aparta los puntos sin posición (rodillo, o el rato sin señal de un reloj): gpxpy rechaza el
    fichero entero por uno solo. De ellos quedan la hora y el pulso."""
    bare: list[tuple[datetime, float | None]] = []

    def take(m: re.Match) -> str:
        when = re.search(r"<time>\s*([^<\s]+)", m.group(0))
        hr = re.search(r"<(?:\w+:)?hr>\s*([\d.]+)", m.group(0))
        if when:
            at = datetime.fromisoformat(when.group(1).replace("Z", "+00:00"))
            bare.append((at if at.tzinfo else at.replace(tzinfo=timezone.utc), float(hr.group(1)) if hr else None))
        return ""

    text = _BARE_POINT.sub(take, text)
    return text, sorted(bare, key=lambda b: b[0])


def _pt(p) -> TrackPoint:
    t = p.time
    if t is not None and t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    return TrackPoint(lat=p.latitude, lon=p.longitude, ele=p.elevation, time=t, hr=_hr(p))


def _hr(p) -> float | None:
    """Pulso de las extensiones de Garmin (<gpxtpx:hr>) que usan Strava y la mayoría de apps."""
    for ext in p.extensions or []:
        for el in ext.iter():
            if el.tag.rsplit("}", 1)[-1] == "hr" and el.text:
                try:
                    return float(el.text)
                except ValueError:
                    return None
    return None
