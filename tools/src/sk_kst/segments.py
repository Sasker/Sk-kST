"""Creación de segmentos a partir de una traza: recorte, simplificación, checkpoints, perfil y celda."""

from __future__ import annotations

import math
import secrets
from dataclasses import dataclass

from . import geo, geohash
from .i18n import tr
from .model import Track, TrackPoint


CHECKPOINT_CHOICES_M = (100.0, 200.0, 300.0, 500.0, 1000.0)


@dataclass(frozen=True)
class CheckpointPolicy:
    min_m: float
    default_m: float

    def allowed(self) -> list[float]:
        return [c for c in CHECKPOINT_CHOICES_M if c >= self.min_m]


def checkpoint_policy(length_m: float) -> CheckpointPolicy:
    """Intervalo de checkpoints mínimo y por defecto según la longitud del segmento.

    Los segmentos cortos necesitan checkpoints más densos para que un atajo no quepa entre dos.
    """
    if length_m < 1400.0:
        return CheckpointPolicy(min_m=100.0, default_m=100.0)
    if length_m < 3000.0:
        return CheckpointPolicy(min_m=100.0, default_m=200.0)
    return CheckpointPolicy(min_m=300.0, default_m=300.0)


@dataclass(frozen=True)
class SegmentOptions:
    checkpoint_every_m: float | None = None  # None = automático según la longitud
    profile_step_m: float = 25.0
    simplify_epsilon_m: float = 3.0
    min_length_m: float = 300.0
    bearing_window_m: float = 20.0


class SegmentError(ValueError):
    pass


def new_segment_id() -> str:
    return secrets.token_hex(6)


def snap_to_track(track: Track, lat: float, lon: float, after_m: float = 0.0) -> tuple[float, float]:
    """Distancia a lo largo de la traza del punto más cercano a (lat, lon), buscando desde `after_m`.

    Devuelve (distancia_a_lo_largo_m, separación_m).
    """
    pts = track.points
    cum = track.distances()
    proj = geo.LocalProjection(lat, lon)
    best = (math.inf, 0.0)
    for i in range(len(pts) - 1):
        if cum[i + 1] < after_m:
            continue
        ax, ay = proj.to_xy(pts[i].lat, pts[i].lon)
        bx, by = proj.to_xy(pts[i + 1].lat, pts[i + 1].lon)
        d, t = geo.point_segment_distance(0.0, 0.0, ax, ay, bx, by)
        along = cum[i] + t * (cum[i + 1] - cum[i])
        if along < after_m:
            continue
        if d < best[0]:
            best = (d, along)
    if best[0] is math.inf:
        raise SegmentError(tr("No se encontró ningún punto de la traza cerca de esa coordenada", "No track point found near that coordinate"))
    return best[1], best[0]


def _slice(track: Track, start_m: float, end_m: float) -> list[TrackPoint]:
    """Sub-traza entre dos distancias, con extremos interpolados."""
    pts = track.points
    cum = track.distances()

    def at(s: float) -> TrackPoint:
        for i in range(len(pts) - 1):
            if cum[i] <= s <= cum[i + 1]:
                span = cum[i + 1] - cum[i]
                f = 0.0 if span == 0 else (s - cum[i]) / span
                a, b = pts[i], pts[i + 1]
                ele = None
                if a.ele is not None and b.ele is not None:
                    ele = a.ele + f * (b.ele - a.ele)
                else:
                    ele = a.ele if a.ele is not None else b.ele
                return TrackPoint(a.lat + f * (b.lat - a.lat), a.lon + f * (b.lon - a.lon), ele)
        return pts[-1]

    inner = [p for p, d in zip(pts, cum) if start_m < d < end_m]
    return [at(start_m), *inner, at(end_m)]


def _fill_elevation(points: list[TrackPoint]) -> list[float] | None:
    vals = [p.ele for p in points]
    if all(v is None for v in vals):
        return None
    out: list[float] = []
    last = next(v for v in vals if v is not None)
    for v in vals:
        if v is not None:
            last = v
        out.append(last)
    return out


def _smooth(values: list[float], radius: int = 2) -> list[float]:
    n = len(values)
    out = []
    for i in range(n):
        lo, hi = max(0, i - radius), min(n, i + radius + 1)
        out.append(sum(values[lo:hi]) / (hi - lo))
    return out


def build_segment(
    track: Track,
    start_m: float,
    end_m: float,
    name: str,
    options: SegmentOptions = SegmentOptions(),
    segment_id: str | None = None,
    version: int = 1,
    allow_short: bool = False,
) -> dict:
    """Construye un segmento en el formato v1 (ver shared/format)."""
    if not name.strip():
        raise SegmentError(tr("El segmento necesita un nombre", "The segment needs a name"))
    total = track.length_m
    if not (0.0 <= start_m < end_m <= total + 1e-6):
        raise SegmentError(
            tr(f"Rango inválido {start_m:.0f}–{end_m:.0f} m (la traza mide {total:.0f} m)", f"Invalid range {start_m:.0f}–{end_m:.0f} m (the track is {total:.0f} m long)")
        )
    raw = _slice(track, start_m, end_m)
    raw_cum = geo.cumulative_distances([(p.lat, p.lon) for p in raw])
    raw_len = raw_cum[-1]

    proj = geo.LocalProjection(raw[0].lat, raw[0].lon)
    xy = [proj.to_xy(p.lat, p.lon) for p in raw]
    keep = geo.douglas_peucker(xy, options.simplify_epsilon_m)
    poly = [(raw[i].lat, raw[i].lon) for i in keep]
    poly_cum = geo.cumulative_distances(poly)
    length = poly_cum[-1]
    if length < options.min_length_m and not allow_short:
        raise SegmentError(
            tr(f"Segmento demasiado corto ({length:.0f} m < {options.min_length_m:.0f} m): "
               "el error del GPS sería grande respecto al tiempo",
               f"Segment too short ({length:.0f} m < {options.min_length_m:.0f} m): "
               "GPS error would be large compared with the time")
        )

    # Perfil de elevación muestreado cada step_m a lo largo del segmento simplificado.
    step = options.profile_step_m
    n_steps = max(1, math.ceil(length / step))
    samples = [min(k * step, length) for k in range(n_steps + 1)]
    elev_raw = _fill_elevation(raw)
    if elev_raw is None:
        profile = [0.0] * len(samples)
    else:
        scale = raw_len / length if length else 1.0
        profile = _smooth([geo.interp(raw_cum, elev_raw, s * scale) for s in samples])
    gain = sum(max(0.0, b - a) for a, b in zip(profile, profile[1:]))

    # Rumbos en los extremos, medidos sobre una ventana corta para evitar ruido.
    w = min(options.bearing_window_m, length / 2)
    s0 = poly[0]
    s1 = geo.point_along(poly, poly_cum, w)
    e0 = geo.point_along(poly, poly_cum, length - w)
    e1 = poly[-1]
    start_bearing = geo.initial_bearing(s0[0], s0[1], s1[0], s1[1])
    end_bearing = geo.initial_bearing(e0[0], e0[1], e1[0], e1[1])

    policy = checkpoint_policy(length)
    every = options.checkpoint_every_m or policy.default_m
    if every < policy.min_m:
        raise SegmentError(
            tr(f"Con {length / 1000:.2f} km el checkpoint mínimo es cada {policy.min_m:.0f} m", f"With {length / 1000:.2f} km the minimum checkpoint spacing is {policy.min_m:.0f} m")
        )
    checkpoints = []
    k = 1
    while k * every < length - every / 2:
        lat, lon = geo.point_along(poly, poly_cum, k * every)
        checkpoints.append({"lat": _r6(lat), "lon": _r6(lon), "dist_m": round(k * every, 1)})
        k += 1

    lats = [p[0] for p in poly]
    lons = [p[1] for p in poly]
    return {
        "id": segment_id or new_segment_id(),
        "version": version,
        "name": name.strip()[:80],
        "length_m": round(length, 1),
        "elev_gain_m": round(gain, 1),
        "polyline": [[_r6(a), _r6(b)] for a, b in poly],
        "start": {"lat": _r6(s0[0]), "lon": _r6(s0[1]), "bearing": round(start_bearing, 1) % 360},
        "end": {"lat": _r6(e1[0]), "lon": _r6(e1[1]), "bearing": round(end_bearing, 1) % 360},
        "checkpoints": checkpoints,
        "profile": {"step_m": step, "elev": [round(v, 1) for v in profile]},
        "bbox": [_r6(min(lats)), _r6(min(lons)), _r6(max(lats)), _r6(max(lons))],
        "cell": geohash.encode(s0[0], s0[1]),
    }


def _r6(v: float) -> float:
    return round(v, 6)
