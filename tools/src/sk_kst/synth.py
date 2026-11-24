"""Generación de trazas sintéticas (tests y, en la fase 2, el simulador)."""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Sequence
from datetime import datetime, timedelta, timezone

from . import geo
from .model import Track, TrackPoint

DEFAULT_ORIGIN = (40.40, -3.70)
DEFAULT_START = datetime(2026, 6, 1, 8, 0, 0, tzinfo=timezone.utc)


def polyline_xy(waypoints: Sequence[tuple[float, float]], step_m: float) -> list[tuple[float, float]]:
    """Densifica una polilínea en metros locales con puntos cada `step_m`."""
    out = [waypoints[0]]
    carry = 0.0
    for (ax, ay), (bx, by) in zip(waypoints, waypoints[1:]):
        seg = math.hypot(bx - ax, by - ay)
        if seg == 0:
            continue
        d = step_m - carry
        while d <= seg + 1e-9:
            f = d / seg
            out.append((ax + f * (bx - ax), ay + f * (by - ay)))
            d += step_m
        carry = seg - (d - step_m)
    if out[-1] != waypoints[-1]:
        out.append(waypoints[-1])
    return out


def make_track(
    waypoints_xy: Sequence[tuple[float, float]],
    speed_mps: float = 8.0,
    dt_s: float = 1.0,
    origin: tuple[float, float] = DEFAULT_ORIGIN,
    start_time: datetime = DEFAULT_START,
    ele: Callable[[float], float] | None = None,
    noise_m: float = 0.0,
    seed: int = 1,
    name: str = "synthetic",
) -> Track:
    """Recorre los waypoints (metros locales respecto a `origin`) a velocidad constante.

    `ele(distancia_recorrida_m)` da la elevación. `noise_m` añade ruido gaussiano de GPS.
    """
    rng = random.Random(seed)
    proj = geo.LocalProjection(*origin)
    pts_xy = polyline_xy(waypoints_xy, speed_mps * dt_s)
    points: list[TrackPoint] = []
    for k, (x, y) in enumerate(pts_xy):
        dist = k * speed_mps * dt_s
        if noise_m:
            x += rng.gauss(0.0, noise_m)
            y += rng.gauss(0.0, noise_m)
        lat, lon = proj.to_latlon(x, y)
        points.append(
            TrackPoint(lat, lon, ele(dist) if ele else None, start_time + timedelta(seconds=k * dt_s))
        )
    # El último punto puede estar a menos de un paso: ajustar su tiempo a la distancia real.
    if len(pts_xy) >= 2:
        (ax, ay), (bx, by) = pts_xy[-2], pts_xy[-1]
        last = math.hypot(bx - ax, by - ay)
        p = points[-1]
        points[-1] = TrackPoint(
            p.lat, p.lon, p.ele, points[-2].time + timedelta(seconds=last / speed_mps)
        )
    return Track(name=name, source=f"{name}.synthetic", points=points)


def concat(*tracks: Track, name: str = "synthetic") -> Track:
    """Une trazas consecutivas reajustando los tiempos para que sean continuos."""
    pts: list[TrackPoint] = []
    for t in tracks:
        if not pts:
            pts.extend(t.points)
            continue
        shift = pts[-1].time - t.points[0].time + timedelta(seconds=1)
        pts.extend(TrackPoint(p.lat, p.lon, p.ele, p.time + shift) for p in t.points)
    return Track(name=name, source=f"{name}.synthetic", points=pts)
