"""Detección de esfuerzos sobre segmentos — implementación de referencia.

Es la misma máquina de estados que ejecutará el Karoo (módulo Kotlin `core`), de modo que los PR
calculados en el PC a partir del histórico sean coherentes con los que medirá el dispositivo:

    IDLE ──cruza línea de salida (en sentido del segmento, cerca del inicio)──► ACTIVE
    ACTIVE ──pasa checkpoints en orden + cruza línea de meta──► COMPLETED
    ACTIVE ──checkpoint saltado / fuera del pasillo > gracia / timeout──► ABORTED

Las líneas de salida y meta son perpendiculares al rumbo del segmento en ese punto, y el instante
de cruce se interpola entre los dos fixes GPS que lo rodean.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from . import geo
from .model import Track


@dataclass(frozen=True)
class MatchOptions:
    gate_half_width_m: float = 30.0  # semiancho de las líneas de salida/meta
    corridor_m: float = 35.0  # distancia máx. al trazado y a cada checkpoint
    off_course_grace_s: float = 15.0
    max_fix_gap_m: float = 250.0  # no interpolar un cruce entre fixes tan separados
    search_window_m: float = 400.0  # ventana hacia delante para proyectar sobre el trazado
    profile_step_m: float = 25.0
    min_timeout_s: float = 1800.0  # timeout = min_timeout_s + length / 1 m/s
    # Una salida solo se confirma tras avanzar esto por el segmento. Si el intento se anula antes,
    # no era una salida (p. ej. cruzar la línea de lado al girar en un cruce, o ir en sentido
    # contrario) y se descarta sin dejar rastro. El tiempo cuenta igualmente desde la línea.
    start_confirm_m: float = 20.0


@dataclass
class Effort:
    segment_id: str
    segment_version: int
    started_at: datetime
    status: str  # completed | aborted
    elapsed_s: float
    abort_reason: str | None = None
    time_profile: list[float] | None = None
    profile_step_m: float = 25.0
    source: str = ""
    activity_id: str | None = None  # actividad guardada en el PC de la que sale (si la hay)
    stop_s: float | None = None  # segundos parado (ídem). None: no se sabe
    avg_hr: float | None = None  # pulso medio de la pasada (lo pone ActivityStore; no va al Karoo)

    def to_json(self) -> dict:
        out: dict = {
            "format": 1,
            "segment_id": self.segment_id,
            "segment_version": self.segment_version,
            "started_at": iso(self.started_at),
            "status": self.status,
            "elapsed_s": round(self.elapsed_s, 2),
        }
        if self.abort_reason:
            out["abort_reason"] = self.abort_reason
        if self.time_profile is not None:
            out["time_profile"] = {
                "step_m": self.profile_step_m,
                "t": [round(t, 2) for t in self.time_profile],
            }
        return out


def iso(t: datetime) -> str:
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@dataclass
class SegmentGeometry:
    """Geometría del segmento precalculada en coordenadas locales (origen = inicio)."""

    seg: dict
    proj: geo.LocalProjection = field(init=False)
    xy: list[tuple[float, float]] = field(init=False)
    cum: list[float] = field(init=False)
    length: float = field(init=False)
    start_u: tuple[float, float] = field(init=False)
    end_xy: tuple[float, float] = field(init=False)
    end_u: tuple[float, float] = field(init=False)
    cps: list[tuple[float, float, float]] = field(init=False)

    def __post_init__(self) -> None:
        s = self.seg
        self.proj = geo.LocalProjection(s["start"]["lat"], s["start"]["lon"])
        self.xy = [self.proj.to_xy(lat, lon) for lat, lon in s["polyline"]]
        cum = [0.0]
        for (ax, ay), (bx, by) in zip(self.xy, self.xy[1:]):
            cum.append(cum[-1] + math.hypot(bx - ax, by - ay))
        self.cum = cum
        self.length = cum[-1]
        self.start_u = geo.bearing_unit(s["start"]["bearing"])
        self.end_xy = self.proj.to_xy(s["end"]["lat"], s["end"]["lon"])
        self.end_u = geo.bearing_unit(s["end"]["bearing"])
        self.cps = [
            (*self.proj.to_xy(c["lat"], c["lon"]), c["dist_m"]) for c in s["checkpoints"]
        ]

    def project(
        self, x: float, y: float, from_idx: int, from_progress: float, window_m: float
    ) -> tuple[float, float, int]:
        """Proyecta P sobre el trazado buscando hacia delante desde el tramo `from_idx`.

        Solo se consideran tramos que empiezan antes de `from_progress + window_m`, para que un
        trazado que vuelve sobre sí mismo no haga saltar el progreso. Devuelve
        (progreso_m, separación_m, índice_de_tramo).
        """
        best = (math.inf, 0.0, from_idx)
        lo = max(0, from_idx - 1)
        limit = from_progress + window_m
        k = lo
        while k < len(self.xy) - 1 and self.cum[k] <= limit:
            (ax, ay), (bx, by) = self.xy[k], self.xy[k + 1]
            d, t = geo.point_segment_distance(x, y, ax, ay, bx, by)
            if d < best[0]:
                best = (d, self.cum[k] + t * (self.cum[k + 1] - self.cum[k]), k)
            k += 1
        return best[1], best[0], best[2]


def _gate(px: float, py: float, ox: float, oy: float, u: tuple[float, float]) -> tuple[float, float]:
    """Coordenadas (a lo largo, lateral) de P respecto a una línea de paso con origen O y rumbo u."""
    dx, dy = px - ox, py - oy
    return dx * u[0] + dy * u[1], -dx * u[1] + dy * u[0]


def _crossing(
    p0: tuple[float, float], p1: tuple[float, float], origin: tuple[float, float], u, half_width: float
) -> float | None:
    """Fracción f∈(0,1] del tramo p0→p1 en la que se cruza la línea (en sentido u), o None."""
    a0, l0 = _gate(*p0, *origin, u)
    a1, l1 = _gate(*p1, *origin, u)
    if not (a0 < 0.0 <= a1):
        return None
    f = -a0 / (a1 - a0)
    lateral = l0 + f * (l1 - l0)
    if abs(lateral) > half_width:
        return None
    return f


def find_efforts(track: Track, segment: dict, options: MatchOptions = MatchOptions()) -> list[Effort]:
    """Todos los esfuerzos (completados y abortados) de una traza sobre un segmento."""
    if not track.has_time or len(track.points) < 2:
        return []
    g = SegmentGeometry(segment)
    # Descarte rápido: ¿pasa la traza cerca del inicio?
    reach = options.gate_half_width_m + options.max_fix_gap_m
    xy = [g.proj.to_xy(p.lat, p.lon) for p in track.points]
    if min(math.hypot(x, y) for x, y in xy) > reach:
        return []

    times = [p.time for p in track.points]
    t0 = times[0]
    secs = [(t - t0).total_seconds() for t in times]
    timeout = options.min_timeout_s + g.length / 1.0
    efforts: list[Effort] = []

    i = 0
    n = len(xy)
    while i < n - 1:
        p0, p1 = xy[i], xy[i + 1]
        if math.hypot(p1[0] - p0[0], p1[1] - p0[1]) > options.max_fix_gap_m:
            i += 1
            continue
        f = _crossing(p0, p1, (0.0, 0.0), g.start_u, options.gate_half_width_m)
        if f is None:
            i += 1
            continue
        start_s = secs[i] + f * (secs[i + 1] - secs[i])
        effort, i = _run_active(g, xy, secs, i, start_s, timeout, options)
        if effort is None:
            continue  # cruce de la línea sin llegar a recorrer el segmento: no era una salida
        effort.started_at = t0 + timedelta(seconds=start_s)
        effort.source = track.source
        efforts.append(effort)
    return efforts


def _run_active(g: SegmentGeometry, xy, secs, i: int, start_s: float, timeout: float, o: MatchOptions):
    samples: list[tuple[float, float]] = [(0.0, 0.0)]  # (progreso_m, tiempo_s)
    progress_max = 0.0
    seg_idx = 0
    next_cp = 0
    off_since: float | None = None
    seg_id, ver = g.seg["id"], g.seg["version"]

    def aborted(reason: str, at_s: float, idx: int):
        if progress_max < o.start_confirm_m:
            return None, idx + 1
        e = Effort(seg_id, ver, None, "aborted", max(0.0, at_s - start_s), reason,  # type: ignore[arg-type]
                   profile_step_m=o.profile_step_m)
        return e, idx + 1

    n = len(xy)
    j = i
    while j < n - 1:
        p0, p1 = xy[j], xy[j + 1]
        t1 = secs[j + 1]

        # Checkpoints atravesados en este tramo (pueden ser varios con fixes espaciados).
        while next_cp < len(g.cps):
            cx, cy, _ = g.cps[next_cp]
            d, _ = geo.point_segment_distance(cx, cy, *p0, *p1)
            if d > o.corridor_m:
                break
            next_cp += 1

        # Meta: exige todos los checkpoints y haber avanzado casi hasta el final.
        if next_cp == len(g.cps):
            f = _crossing(p0, p1, g.end_xy, g.end_u, o.gate_half_width_m)
            if f is not None and progress_max >= g.length - max(100.0, o.corridor_m * 2):
                end_s = secs[j] + f * (t1 - secs[j])
                samples.append((g.length, end_s - start_s))
                elapsed = end_s - start_s
                return (
                    Effort(seg_id, ver, None, "completed", elapsed,  # type: ignore[arg-type]
                           time_profile=_resample(samples, g.length, o.profile_step_m, elapsed),
                           profile_step_m=o.profile_step_m),
                    j + 1,
                )

        progress, off, seg_idx = g.project(*p1, seg_idx, progress_max, o.search_window_m)
        if off > o.corridor_m:
            off_since = t1 if off_since is None else off_since
            if t1 - off_since > o.off_course_grace_s:
                return aborted("off_course", t1, j)
        else:
            off_since = None
            if progress > progress_max:
                progress_max = progress
                samples.append((progress_max, t1 - start_s))

        if next_cp < len(g.cps) and progress_max > g.cps[next_cp][2] + max(2 * o.corridor_m, 75.0):
            return aborted("missed_checkpoint", t1, j)
        if t1 - start_s > timeout:
            return aborted("timeout", t1, j)
        j += 1

    return aborted("ride_stopped", secs[-1], n - 1)


def _resample(samples: list[tuple[float, float]], length: float, step: float, elapsed: float) -> list[float]:
    """Tiempo transcurrido en cada múltiplo de `step` (y en `length`), monótono no decreciente."""
    n = max(1, math.ceil(length / step))
    xs = [s for s, _ in samples]
    ts = [t for _, t in samples]
    out = [geo.interp(xs, ts, min(k * step, length)) for k in range(n + 1)]
    out[0] = 0.0
    out[-1] = elapsed
    for k in range(1, len(out)):
        out[k] = max(out[k], out[k - 1])
    return out
