"""Subidas que repites y aún no son segmento.

De cada salida se guarda su recorrido cada 25 m y dónde sube (`measure`). Con todas juntas, para cada subida se
cuentan las salidas que recorren **ese mismo camino, entero y en el mismo sentido**, aunque ese día empezaran antes
o siguieran más arriba (`find`). Tus segmentos se descuentan al enseñarlas (`against_segments`): si has
hecho un segmento con el principio de una, se propone el resto."""

from __future__ import annotations

import math
import os
from collections import Counter, defaultdict
from collections.abc import Callable, Iterator
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool

from . import geo
from .analysis import CLIMB_STEP_M, elevation_grid, find_climbs
from .io import read_track
from .model import Track

CELL_M = 30.0  # tolerancia: el GPS de dos salidas por el mismo camino no coincide al metro
_M_PER_DEG = math.pi / 180 * geo.EARTH_RADIUS_M
_AROUND = [(a, b) for a in (-1, 0, 1) for b in (-1, 0, 1)]

MIN_LENGTH_M, MIN_GAIN_M, MIN_GRADE = 400.0, 30.0, 3.2
SHORT_GAIN_M, SHORT_GRADE = 40.0, 6.0  # con menos desnivel que esto, solo si es empinada
MIN_RIDES = 3
SAME_WAY = 0.92  # parte del camino que hay que recorrer para que cuente
SAME_PLACE = 0.5  # parte en común a partir de la cual dos subidas son la misma con otro corte
VARIANTS = 8  # con más, el resultado es el mismo (medido con 640 salidas) y tarda más
KEEP = 150  # las que se guardan, como mucho

SAME_SEGMENT = 0.7  # en los dos sentidos: ya es un segmento
INSIDE = 0.8
REST_LENGTH_M, REST_GAIN_M = 300.0, 30.0  # lo que queda de una subida partida, para proponerlo

Path = list[tuple[float, float]]
Cell = tuple[int, int]


def measure(track: Track) -> dict | None:
    """Lo que se guarda de una salida: {"p": recorrido, "c": [[punto inicial, altitudes cada 25 m], ...]}.

    El recorrido va en cienmilésimas de grado (~1 m) y cada punto, como diferencia con el anterior: ocupa poco."""
    elev = elevation_grid(track) if track.points else None
    if elev is None:
        return None
    dist, flat, i, last = track.distances(), [], 0, (0, 0)
    for k in range(len(elev)):
        m = k * CLIMB_STEP_M
        while i < len(dist) - 2 and dist[i + 1] < m:
            i += 1
        p, q, step = track.points[i], track.points[i + 1], dist[i + 1] - dist[i]
        f = min(1.0, max(0.0, (m - dist[i]) / step)) if step > 0 else 0.0
        at = round((p.lat + f * (q.lat - p.lat)) * 1e5), round((p.lon + f * (q.lon - p.lon)) * 1e5)
        flat += [at[0] - last[0], at[1] - last[1]]
        last = at
    return {"p": flat, "c": [[a, [round(e, 1) for e in elev[a:b + 1]]] for a, b in find_climbs(elev)]}


def measure_file(path: str) -> dict | None:
    try:
        return measure(read_track(path))
    except Exception:  # fichero dañado: no aporta nada y no se vuelve a intentar
        return None


def measure_files(paths: list[str]) -> Iterator[dict | None]:
    """`measure` de muchos ficheros, en orden. Con más de unos pocos, en varios procesos: leer un FIT es casi todo
    cálculo, y en uno solo tardaría minutos y dejaría la web sin responder."""
    workers = min(6, (os.cpu_count() or 1) // 2)
    done = 0
    if len(paths) >= 12 and workers > 1:
        try:
            with ProcessPoolExecutor(workers) as pool:
                for m in pool.map(measure_file, paths, chunksize=4):
                    done += 1
                    yield m
        except (BrokenProcessPool, OSError):  # el sistema no deja abrir procesos: se sigue aquí
            pass
    yield from map(measure_file, paths[done:])


def path_of(ride: dict) -> Path:
    out, lat, lon = [], 0, 0
    for k in range(0, len(ride["p"]), 2):
        lat += ride["p"][k]
        lon += ride["p"][k + 1]
        out.append((lat / 1e5, lon / 1e5))
    return out


def _cell(p: tuple[float, float]) -> Cell:
    # El ancho de un grado de longitud se toma cada medio grado de latitud, para que las celdas vecinas encajen.
    return (math.floor(p[0] * _M_PER_DEG / CELL_M),
            math.floor(p[1] * _M_PER_DEG * math.cos(math.radians(round(p[0] * 2) / 2)) / CELL_M))


def _spread(path: Path) -> set[Cell]:
    return {(r + a, c + b) for r, c in map(_cell, path) for a, b in _AROUND}


def _share(path: Path, cells: set[Cell]) -> float:
    return sum(_cell(p) in cells for p in path) / len(path)


class _Ride:
    def __init__(self, path: Path) -> None:
        self.at: dict[Cell, list[int]] = defaultdict(list)
        for k, p in enumerate(path):
            self.at[_cell(p)].append(k)

    def near(self, cell: Cell) -> list[int]:
        return sorted(k for a, b in _AROUND for k in self.at.get((cell[0] + a, cell[1] + b), ()))

    def efforts(self, cells: list[Cell]) -> list[tuple[int, int]]:
        """Veces que recorre ese camino entero y en su sentido: (punto inicial, punto final)."""
        n, out, busy = len(cells) - 1, [], -1
        ends = self.near(cells[-1])
        for a in self.near(cells[0]):
            if a <= busy:
                continue
            b = min((e for e in ends if n * 0.85 <= e - a <= n * 1.18), key=lambda e: abs(e - a - n), default=None)
            if b is None:
                continue
            some = cells[::2]
            hits = sum(any(a - 4 <= k <= b + 4 for k in self.near(c)) for c in some)
            if hits >= SAME_WAY * len(some):
                out.append((a, b))
                busy = b
        return out


def find(rides: dict[str, dict], days: dict[str, str], tick: Callable[[int, int], None] | None = None) -> list[dict]:
    """Las subidas repetidas, de más a menos interesante: muchas veces y con desnivel.

    `rides`: lo que da `measure`, por actividad. `days`: el día de cada una (aaaa-mm-dd)."""
    paths = {i: path_of(r) for i, r in rides.items()}
    index = {i: _Ride(p) for i, p in paths.items()}
    who: dict[Cell, set[str]] = defaultdict(set)
    for i, r in index.items():
        for c in r.at:
            who[c].add(i)

    def around(cell: Cell) -> set[str]:
        return set().union(*(who.get((cell[0] + a, cell[1] + b), ()) for a, b in _AROUND))

    # Una subida popular sale casi igual en cada salida: de cada inicio y final parecidos bastan unas pocas.
    buckets: dict[tuple, list] = defaultdict(list)
    for i in sorted(rides, key=lambda i: days[i], reverse=True):
        for a, elev in rides[i]["c"]:
            length, gain = (len(elev) - 1) * CLIMB_STEP_M, elev[-1] - elev[0]
            grade = gain / length * 100 if length else 0
            if length < MIN_LENGTH_M or gain < MIN_GAIN_M or grade < MIN_GRADE or (gain < SHORT_GAIN_M and grade < SHORT_GRADE):
                continue
            path = paths[i][a:a + len(elev)]
            s, e = _cell(path[0]), _cell(path[-1])
            same = buckets[s[0] // 4, s[1] // 4, e[0] // 4, e[1] // 4]
            if len(same) < VARIANTS:
                same.append((path, elev, length, gain, i, a))

    found, todo = [], [x for same in buckets.values() for x in same]
    for n, (path, elev, length, gain, ride, a) in enumerate(todo):
        if tick and n % 20 == 0:
            tick(n, len(todo))
        cells = [_cell(p) for p in path]
        maybe = around(cells[0]) & around(cells[-1])
        if len(maybe) < MIN_RIDES:
            continue
        hits = {i: x for i in maybe if (x := index[i].efforts(cells))}
        if len({days[i] for i in hits}) >= MIN_RIDES:
            found.append((len(hits) * math.sqrt(gain), path, elev, length, gain, ride, a, hits))

    out: list[dict] = []
    taken: list[tuple[Path, set[Cell]]] = []
    for _, path, elev, length, gain, ride, a, hits in sorted(found, key=lambda x: -x[0]):
        cells = _spread(path)
        if any(_share(path, c) > SAME_PLACE or _share(p, cells) > SAME_PLACE for p, c in taken):
            continue
        taken.append((path, cells))
        out.append({
            "length_m": round(length), "gain_m": round(gain), "grade": round(gain / length * 100, 1),
            "rides": len(hits), "efforts": sum(map(len, hits.values())),
            "years": dict(sorted(Counter(days[i][:4] for i in hits).items())), "last": max(days[i] for i in hits),
            # La salida de la que sale: al abrirla, el inicio, el final y el desnivel son exactamente estos.
            "activity_id": ride, "start_m": a * CLIMB_STEP_M, "end_m": (a + len(elev) - 1) * CLIMB_STEP_M,
            "path": [list(p) for p in path], "elev": [round(e - elev[0]) for e in elev],
        })
        if len(out) >= KEEP:
            break
    return out


def _dense(line: list[list[float]]) -> Path:
    """La polilínea de un segmento está simplificada: puntos cada 20 m como mucho."""
    out: Path = []
    for p, q in zip(line, line[1:]):
        n = max(1, math.ceil(geo.haversine(p[0], p[1], q[0], q[1]) / 20))
        out += [(p[0] + (q[0] - p[0]) * k / n, p[1] + (q[1] - p[1]) * k / n) for k in range(n)]
    return [*out, (line[-1][0], line[-1][1])]


def _covered(path: Path, cells: set[Cell], line: Path) -> tuple[int, int] | None:
    """Trozo de la subida, en puntos, por el que va el segmento; None si no la comparte o va al revés."""
    def closest(p: tuple[float, float]) -> int:
        return min(range(len(path)), key=lambda k: geo.haversine(*path[k], *p))

    if _share(path, _spread(line)) < 0.1 and _share(line, cells) < 0.1:
        return None
    a, b = closest(line[0]), closest(line[-1])
    return (a, b) if b > a and _share(path[a:b + 1], _spread(line)) > INSIDE else None


def _rest(climb: dict, a: int, b: int) -> dict | None:
    """La parte de la subida entre los puntos a y b, como una propuesta más; None si no llega a subida."""
    elev = climb["elev"][a:b + 1]
    length, gain = (b - a) * CLIMB_STEP_M, (elev[-1] - elev[0]) if elev else 0
    if length < REST_LENGTH_M or gain < REST_GAIN_M or gain / length * 100 < MIN_GRADE:
        return None
    return climb | {
        "length_m": round(length), "gain_m": round(gain), "grade": round(gain / length * 100, 1),
        "start_m": climb["start_m"] + a * CLIMB_STEP_M, "end_m": climb["start_m"] + b * CLIMB_STEP_M,
        "path": climb["path"][a:b + 1], "elev": [e - elev[0] for e in elev],
    }


def against_segments(climbs: list[dict], segments: list[dict]) -> list[dict]:
    """Quita las que ya son un segmento. `near` dice qué relación tiene con uno tuyo ({name, how}):

    - rest: has hecho segmentos con el principio o el final, y esto es lo que queda. Sale en su sitio de la lista.
    - contains / inside: contiene uno por en medio, o va dentro de uno más largo. Salen al final."""
    known = [(s["name"], _dense(s["polyline"])) for s in segments]
    out = []
    for c in climbs:
        path = [(p[0], p[1]) for p in c["path"]]
        cells, last = _spread(path), len(path) - 1
        parts = sorted((*span, name) for name, line in known if (span := _covered(path, cells, line)))
        if not parts:
            out.append(c | {"near": None})
            continue
        free, at = [], 0  # lo que no cubre ninguno
        for a, b, _ in parts:
            free.append((at, a))
            at = max(at, b)
        free.append((at, last))
        rests = [r for a, b in free if (r := _rest(c, a, b))]
        left = sum(max(0, b - a) for a, b in free) / last
        if left < 1 - SAME_SEGMENT and not rests:
            whole = next((n for a, b, n in parts if a <= 2 and b >= last - 2), None)
            line = next((x for n, x in known if n == whole), None)
            if line and _share(line, cells) < SAME_SEGMENT:  # dentro de un segmento bastante más largo
                out.append(c | {"near": {"name": whole, "how": "inside"}})
        elif len(rests) == 1:
            out.append(rests[0] | {"near": {"name": parts[0][2], "how": "rest"}})
        else:
            out.append(c | {"near": {"name": parts[0][2], "how": "contains"}})
    return sorted(out, key=lambda c: c["near"] is not None and c["near"]["how"] != "rest")  # se conserva el orden de antes


def same_climb(c: dict, ends: list[list[float]]) -> bool:
    """¿Es la misma que una descartada? Se recuerdan sus extremos: los cortes cambian algo en cada búsqueda."""
    return all(geo.haversine(*p, *q) < 100 for p, q in zip((c["path"][0], c["path"][-1]), ends))
