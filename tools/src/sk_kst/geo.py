"""Geometría básica. Las mismas fórmulas se replican en el módulo Kotlin `core`.

Para distancias cortas (un segmento, unos km) se usa una proyección equirectangular local en
metros: es exacta a efectos prácticos y mucho más barata que Haversine en cada operación.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

EARTH_RADIUS_M = 6_371_008.8
_DEG = math.pi / 180.0


def haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = lat1 * _DEG, lat2 * _DEG
    dp = p2 - p1
    dl = (lon2 - lon1) * _DEG
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(min(1.0, math.sqrt(a)))


def initial_bearing(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Rumbo inicial en grados [0, 360)."""
    p1, p2 = lat1 * _DEG, lat2 * _DEG
    dl = (lon2 - lon1) * _DEG
    x = math.sin(dl) * math.cos(p2)
    y = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return (math.degrees(math.atan2(x, y)) + 360.0) % 360.0


def cumulative_distances(latlons: Sequence[tuple[float, float]]) -> list[float]:
    out = [0.0] * len(latlons)
    for i in range(1, len(latlons)):
        a, b = latlons[i - 1], latlons[i]
        out[i] = out[i - 1] + haversine(a[0], a[1], b[0], b[1])
    return out


class LocalProjection:
    """Proyección equirectangular centrada en (lat0, lon0). x = este, y = norte, en metros."""

    __slots__ = ("lat0", "lon0", "kx", "ky")

    def __init__(self, lat0: float, lon0: float) -> None:
        self.lat0 = lat0
        self.lon0 = lon0
        self.ky = EARTH_RADIUS_M * _DEG
        self.kx = self.ky * math.cos(lat0 * _DEG)

    def to_xy(self, lat: float, lon: float) -> tuple[float, float]:
        return ((lon - self.lon0) * self.kx, (lat - self.lat0) * self.ky)

    def to_latlon(self, x: float, y: float) -> tuple[float, float]:
        return (self.lat0 + y / self.ky, self.lon0 + x / self.kx)


def bearing_unit(bearing_deg: float) -> tuple[float, float]:
    """Vector unitario (x=este, y=norte) para un rumbo."""
    r = bearing_deg * _DEG
    return (math.sin(r), math.cos(r))


def point_segment_distance(
    px: float, py: float, ax: float, ay: float, bx: float, by: float
) -> tuple[float, float]:
    """Distancia de P al segmento AB y parámetro t∈[0,1] del punto más cercano."""
    dx, dy = bx - ax, by - ay
    len2 = dx * dx + dy * dy
    if len2 == 0.0:
        return math.hypot(px - ax, py - ay), 0.0
    t = ((px - ax) * dx + (py - ay) * dy) / len2
    t = 0.0 if t < 0.0 else 1.0 if t > 1.0 else t
    cx, cy = ax + t * dx, ay + t * dy
    return math.hypot(px - cx, py - cy), t


def douglas_peucker(xy: Sequence[tuple[float, float]], epsilon: float) -> list[int]:
    """Índices de los puntos que se conservan (siempre incluye el primero y el último)."""
    n = len(xy)
    if n <= 2:
        return list(range(n))
    keep = [False] * n
    keep[0] = keep[-1] = True
    stack = [(0, n - 1)]
    while stack:
        i, j = stack.pop()
        ax, ay = xy[i]
        bx, by = xy[j]
        best, best_k = -1.0, -1
        for k in range(i + 1, j):
            d, _ = point_segment_distance(xy[k][0], xy[k][1], ax, ay, bx, by)
            if d > best:
                best, best_k = d, k
        if best > epsilon:
            keep[best_k] = True
            stack.append((i, best_k))
            stack.append((best_k, j))
    return [i for i, k in enumerate(keep) if k]


def interp(xs: Sequence[float], ys: Sequence[float], x: float) -> float:
    """Interpolación lineal de y(x) con xs no decreciente. Satura en los extremos."""
    if x <= xs[0]:
        return ys[0]
    if x >= xs[-1]:
        return ys[-1]
    lo, hi = 0, len(xs) - 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if xs[mid] <= x:
            lo = mid
        else:
            hi = mid
    span = xs[hi] - xs[lo]
    if span == 0:
        return ys[hi]
    f = (x - xs[lo]) / span
    return ys[lo] + f * (ys[hi] - ys[lo])


def point_along(
    latlons: Sequence[tuple[float, float]], cum: Sequence[float], s: float
) -> tuple[float, float]:
    """Punto (lat, lon) a una distancia s a lo largo de una polilínea con distancias acumuladas."""
    return (interp(cum, [p[0] for p in latlons], s), interp(cum, [p[1] for p in latlons], s))
