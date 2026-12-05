"""Dar tiempos a una ruta planificada (sin hora en cada punto) para simularla o exportarla a FIT."""

from __future__ import annotations

import math
import random
from datetime import datetime, timedelta, timezone

from . import geo
from .i18n import tr
from .model import Track, TrackPoint

DEFAULT_START = datetime(2026, 6, 1, 8, 0, 0, tzinfo=timezone.utc)


def retime(
    track: Track,
    speed_kmh: float = 25.0,
    dt_s: float = 1.0,
    start_time: datetime = DEFAULT_START,
    noise_m: float = 0.0,
    climb_factor: float = 0.0,
    seed: int = 1,
) -> Track:
    """Recorre la ruta a velocidad constante y devuelve un punto cada `dt_s` segundos.

    `climb_factor` > 0 frena en subida y acelera en bajada (v = v0 / (1 + factor·pendiente),
    limitado a 0,35–1,6·v0), para que el perfil temporal se parezca más a una salida real.
    """
    if speed_kmh <= 0:
        raise ValueError(tr("La velocidad debe ser positiva", "Speed must be positive"))
    pts = track.points
    cum = track.distances()
    if len(pts) < 2 or cum[-1] <= 0:
        raise ValueError(tr("La ruta no tiene recorrido", "The route has no length"))
    lats = [p.lat for p in pts]
    lons = [p.lon for p in pts]
    has_ele = track.has_ele
    eles = _filled([p.ele for p in pts]) if has_ele else None
    rng = random.Random(seed)
    proj = geo.LocalProjection(pts[0].lat, pts[0].lon)

    v0 = speed_kmh / 3.6
    out: list[TrackPoint] = []
    s, t = 0.0, 0.0
    while True:
        lat, lon = geo.interp(cum, lats, s), geo.interp(cum, lons, s)
        ele = geo.interp(cum, eles, s) if eles else None
        if noise_m:
            x, y = proj.to_xy(lat, lon)
            lat, lon = proj.to_latlon(x + rng.gauss(0, noise_m), y + rng.gauss(0, noise_m))
        out.append(TrackPoint(lat, lon, ele, start_time + timedelta(seconds=t)))
        if s >= cum[-1]:
            break
        v = v0
        if climb_factor and eles:
            ahead = min(cum[-1], s + 50.0)
            grade = (geo.interp(cum, eles, ahead) - ele) / max(1.0, ahead - s)
            v = min(1.6 * v0, max(0.35 * v0, v0 / (1.0 + climb_factor * grade)))
        s = min(cum[-1], s + v * dt_s)
        t += dt_s
    return Track(name=track.name, source=track.source, points=out)


def _filled(vals: list[float | None]) -> list[float]:
    first = next((v for v in vals if v is not None), 0.0)
    out, last = [], first
    for v in vals:
        last = v if v is not None else last
        out.append(last)
    return out


def relative_fixes(track: Track) -> list[list[float]]:
    """[[t_segundos, lat, lon], ...] para el simulador de Kotlin."""
    t0 = track.points[0].time
    return [[round((p.time - t0).total_seconds(), 3), round(p.lat, 7), round(p.lon, 7)] for p in track.points]


def duration_s(track: Track) -> float:
    return (track.points[-1].time - track.points[0].time).total_seconds() if track.has_time else math.nan
