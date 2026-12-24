"""Salidas parecidas y comparación de dos de ellas.

Dos salidas casi nunca son idénticas: cambia la vuelta a casa, un rodeo, el ruido del GPS. Por eso:

1. Para encontrarlas se compara por qué cuadrículas de unos 100 m pasa cada una (rápido, sin leer ficheros).
2. Para compararlas se alinean punto a punto y solo cuentan los **tramos en común**, en el mismo sentido.
"""

from __future__ import annotations

import math
from bisect import bisect_left

from . import geo
from .metrics import HR_MAX, HR_MIN, moving_flags
from .model import Track

CELL_DEG = 0.0009  # ~100 m
_ROWS, _COLS = 100_000, 200_000  # para guardar cada cuadrícula en un solo número
_WIDTH = 2 * _COLS + 1

SIMILAR = 0.60  # parte en común (de la que menos comparte) para salir en la lista
ALMOST_SAME = 0.85

STEP_M = 25.0
NEAR_M = 40.0
SAME_WAY = 0.5  # coseno entre rumbos: menos de 60° de diferencia
GAP_M = 150.0  # hueco que se perdona dentro de un tramo común
MIN_COMMON_M = 500.0  # un tramo más corto en común no dice nada


# --- 1. encontrar --------------------------------------------------------------------------------
def route_cells(track: Track) -> list[int]:
    """Cuadrículas por las que pasa la ruta."""
    out: set[int] = set()
    for p in track.points:
        row = math.floor(p.lat / CELL_DEG)
        col = math.floor(p.lon * math.cos(math.radians(row * CELL_DEG)) / CELL_DEG)
        out.add((row + _ROWS) * _WIDTH + col + _COLS)
    return sorted(out)


_NEIGHBOURS = [dr * _WIDTH + dc for dr in (-1, 0, 1) for dc in (-1, 0, 1)]


class RouteShape:
    def __init__(self, cells: list[int]) -> None:
        self.cells = set(cells)

    def share_in(self, other: RouteShape) -> float:
        """Parte de esta ruta que pasa por la otra (por la misma cuadrícula o una vecina)."""
        cells = other.cells
        return sum(any(c + d in cells for d in _NEIGHBOURS) for c in self.cells) / len(self.cells)


def similarity(a: RouteShape, b: RouteShape) -> float:
    """Parte en común de 0 a 1, según la que menos comparte (0 si no llega a SIMILAR). El sentido no se
    mira aquí: en rutas de ida y vuelta engaña, y la comparación detallada ya lo tiene en cuenta."""
    if not a.cells or not b.cells:
        return 0.0
    share = a.share_in(b)
    share = min(share, b.share_in(a)) if share >= SIMILAR else 0.0
    return share if share >= SIMILAR else 0.0


# --- 2. comparar ---------------------------------------------------------------------------------
class _Ride:
    """Una salida cada 25 m: posición, rumbo, tiempo en movimiento y pulso."""

    def __init__(self, t: Track, proj: geo.LocalProjection) -> None:
        dist, t0 = t.distances(), t.points[0].time
        secs = [(p.time - t0).total_seconds() for p in t.points]
        moving = [0.0]
        for i, on in enumerate(moving_flags(secs, dist), start=1):
            moving.append(moving[-1] + (secs[i] - secs[i - 1] if on else 0.0))
        xy = [proj.to_xy(p.lat, p.lon) for p in t.points]
        # Pulso acumulado (ppm · s y s) para sacar la media de cualquier tramo sin recorrerlo.
        beats, timed = [0.0], [0.0]
        for i in range(1, len(t.points)):
            hr, dt = t.points[i].hr, secs[i] - secs[i - 1]
            ok = hr is not None and HR_MIN <= hr <= HR_MAX and 0 < dt <= 15
            beats.append(beats[-1] + (hr * dt if ok else 0.0))
            timed.append(timed[-1] + (dt if ok else 0.0))
        self.n = max(2, int(t.length_m // STEP_M) + 1)
        self.length_m = t.length_m
        self.x, self.y, self.time, self.beats, self.timed = [], [], [], [], []
        k = 0
        for i in range(self.n):
            m = i * STEP_M
            while k < len(dist) - 2 and dist[k + 1] <= m:
                k += 1
            span = dist[k + 1] - dist[k]
            f = min(1.0, max(0.0, (m - dist[k]) / span)) if span else 0.0
            for out, src in ((self.time, moving), (self.beats, beats), (self.timed, timed)):
                out.append(src[k] + f * (src[k + 1] - src[k]))
            self.x.append(xy[k][0] + f * (xy[k + 1][0] - xy[k][0]))
            self.y.append(xy[k][1] + f * (xy[k + 1][1] - xy[k][1]))
        self.heading = []
        for i in range(self.n):
            a, b = max(0, i - 1), min(self.n - 1, i + 1)
            dx, dy = self.x[b] - self.x[a], self.y[b] - self.y[a]
            h = math.hypot(dx, dy) or 1.0
            self.heading.append((dx / h, dy / h))

    def avg_hr(self, i: int, j: int) -> float | None:
        t = self.timed[j] - self.timed[i]
        return (self.beats[j] - self.beats[i]) / t if t > 0 else None


def _align(a: _Ride, b: _Ride) -> list[tuple[int, int]]:
    """Parejas (punto de A, punto de B) del mismo sitio y sentido, siempre avanzando en las dos.

    Es la subsecuencia común más larga: aunque la ruta pase dos veces por el mismo sitio, o tenga un
    rodeo, elige las parejas que encajan con el orden de las dos salidas."""
    grid: dict[tuple[int, int], list[int]] = {}
    for j in range(b.n):
        grid.setdefault((int(b.x[j] // NEAR_M), int(b.y[j] // NEAR_M)), []).append(j)
    tails: list[int] = []  # menor j con el que acaba una cadena de cada longitud
    nodes: list[tuple[int, int, int]] = []  # (i, j, nodo anterior)
    last: list[int] = []
    for i in range(a.n):
        cx, cy, (hx, hy) = int(a.x[i] // NEAR_M), int(a.y[i] // NEAR_M), a.heading[i]
        near = []
        for gx in (cx - 1, cx, cx + 1):
            for gy in (cy - 1, cy, cy + 1):
                for j in grid.get((gx, gy), ()):
                    if math.hypot(a.x[i] - b.x[j], a.y[i] - b.y[j]) <= NEAR_M and \
                            hx * b.heading[j][0] + hy * b.heading[j][1] >= SAME_WAY:
                        near.append(j)
        for j in sorted(near, reverse=True):  # de mayor a menor: cada punto de A se usa una sola vez
            k = bisect_left(tails, j)
            nodes.append((i, j, last[k - 1] if k else -1))
            if k == len(tails):
                tails.append(j)
                last.append(len(nodes) - 1)
            else:
                tails[k], last[k] = j, len(nodes) - 1
    out, at = [], last[-1] if last else -1
    while at >= 0:
        i, j, at = nodes[at]
        out.append((i, j))
    return out[::-1]


def _runs(pairs: list[tuple[int, int]]) -> list[list[tuple[int, int]]]:
    """Tramos comunes seguidos. Un rodeo (en una avanzas mucho más que en la otra) los separa."""
    gap = GAP_M / STEP_M
    runs: list[list[tuple[int, int]]] = []
    for i, j in pairs:
        if runs and i - runs[-1][-1][0] <= gap and j - runs[-1][-1][1] <= gap:
            runs[-1].append((i, j))
        else:
            runs.append([(i, j)])
    return [r for r in runs if (r[-1][0] - r[0][0]) * STEP_M >= MIN_COMMON_M]


def compare(ta: Track, tb: Track, climbs: list[dict] | None = None) -> dict | None:
    """A frente a B en lo que tienen en común, sin contar paradas. Diferencias negativas: A más rápida.

    `climbs`: subidas y segmentos de A (analysis.climbs), para comparar cada una."""
    proj = geo.LocalProjection(ta.points[0].lat, ta.points[0].lon)
    a, b = _Ride(ta, proj), _Ride(tb, proj)
    runs = _runs(_align(a, b))
    if not runs:
        return None
    # Diferencia acumulada a lo largo de A; fuera de los tramos comunes se queda como estaba.
    delta, total, time_a, common, sections = [], 0.0, 0.0, 0.0, []
    beats = {"a": [0.0, 0.0], "b": [0.0, 0.0]}
    for r in runs:
        (i0, j0), (i1, j1) = r[0], r[-1]
        for i, j in r:
            delta.append([round(i * STEP_M), round(total + (a.time[i] - a.time[i0]) - (b.time[j] - b.time[j0]), 1)])
        spent = a.time[i1] - a.time[i0]
        total += spent - (b.time[j1] - b.time[j0])
        time_a += spent
        common += (i1 - i0) * STEP_M
        sections.append([round(i0 * STEP_M), round(i1 * STEP_M)])
        for key, ride, p, q in (("a", a, i0, i1), ("b", b, j0, j1)):
            beats[key][0] += ride.beats[q] - ride.beats[p]
            beats[key][1] += ride.timed[q] - ride.timed[p]
    hr = {k: round(s / t) if t > 0.5 * time_a else None for k, (s, t) in beats.items()}

    parts = []
    for n, c in enumerate(climbs or []):
        i0, i1 = round(c["start_m"] / STEP_M), round(c["end_m"] / STEP_M)
        inside = next((r for r in runs if r[0][0] <= i0 + 2 and r[-1][0] >= i1 - 2), None)
        if inside is None or i1 <= i0:
            continue
        p = min(inside, key=lambda q: abs(q[0] - i0))
        q = min(inside, key=lambda q: abs(q[0] - i1))
        ha, hb = a.avg_hr(p[0], q[0]), b.avg_hr(p[1], q[1])
        parts.append({"climb": n, "a_s": round(a.time[q[0]] - a.time[p[0]]), "b_s": round(b.time[q[1]] - b.time[p[1]]),
                      "a_hr": round(ha) if ha else None, "b_hr": round(hb) if hb else None})
    return {"common_m": round(common), "share_a": round(common / a.length_m, 3), "share_b": round(min(1.0, common / b.length_m), 3),
            "a_s": round(time_a), "b_s": round(time_a - total), "a_hr": hr["a"], "b_hr": hr["b"],
            "delta": delta, "sections": sections, "climbs": parts}
