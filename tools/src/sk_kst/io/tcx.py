from __future__ import annotations

import xml.etree.ElementTree as ET
from datetime import datetime, timezone

from ..model import Track, TrackPoint


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _child(el: ET.Element, name: str) -> ET.Element | None:
    for c in el:
        if _local(c.tag) == name:
            return c
    return None


def read_tcx(data: bytes, source: str, default_name: str) -> Track:
    """Lee Trackpoints de actividades o cursos TCX, ignorando el namespace.

    Los TCX de Strava suelen traer espacios antes de `<?xml ...?>`, lo que rompe el parser: se quitan.
    """
    root = ET.fromstring(data.lstrip(b"\xef\xbb\xbf").lstrip())
    points: list[TrackPoint] = []
    name = ""
    sport = None
    bare: list[tuple[datetime, float | None]] = []
    for el in root.iter():
        tag = _local(el.tag)
        if tag == "Name" and not name and el.text:
            name = el.text.strip()
        if tag == "Activity":
            sport = sport or el.get("Sport")
        if tag != "Trackpoint":
            continue
        alt_el, time_el = _child(el, "AltitudeMeters"), _child(el, "Time")
        t = None
        if time_el is not None and time_el.text:
            t = datetime.fromisoformat(time_el.text.strip().replace("Z", "+00:00"))
            if t.tzinfo is None:
                t = t.replace(tzinfo=timezone.utc)
        hr = None
        hr_el = _child(el, "HeartRateBpm")
        if hr_el is not None:
            v = _child(hr_el, "Value")
            if v is not None and v.text:
                hr = float(v.text)
        pos = _child(el, "Position")
        lat_el = lon_el = None
        if pos is not None:
            lat_el, lon_el = _child(pos, "LatitudeDegrees"), _child(pos, "LongitudeDegrees")
        if lat_el is None or lon_el is None:
            if t is not None:
                bare.append((t, hr))
            continue
        points.append(
            TrackPoint(
                lat=float(lat_el.text),
                lon=float(lon_el.text),
                ele=float(alt_el.text) if alt_el is not None and alt_el.text else None,
                time=t,
                hr=hr,
            )
        )
    return Track(name=name or default_name, source=source, points=points, sport=sport, bare=bare)
