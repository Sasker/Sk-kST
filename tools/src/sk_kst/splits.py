"""Parciales de un segmento: marcas intermedias con su tiempo de paso.

Un parcial es solo una distancia dentro del segmento (y un nombre opcional). No cambia el
cronometraje, así que no sube la versión del segmento: los tiempos de paso de cualquier pasada salen
de su perfil temporal (tiempo cada 25 m). Mismas reglas que `Splits` en el Karoo.
"""

from __future__ import annotations

from . import geo
from .i18n import tr

MAX_SPLITS = 5
MIN_GAP_M = 200.0  # entre dos parciales
MIN_EDGE_M = 100.0  # hasta la salida y hasta la meta
MAX_NAME = 40


class SplitError(ValueError):
    pass


def normalize_splits(raw: list[dict] | None, length_m: float) -> list[dict]:
    """Valida y ordena los parciales; lanza SplitError con un mensaje para el usuario."""
    out = []
    for s in raw or []:
        d = round(float(s["dist_m"]), 1)
        item = {"dist_m": d}
        name = " ".join(str(s.get("name") or "").split())[:MAX_NAME]
        if name:
            item["name"] = name
        out.append(item)
    out.sort(key=lambda s: s["dist_m"])
    if len(out) > MAX_SPLITS:
        raise SplitError(tr(f"Como mucho {MAX_SPLITS} parciales por segmento",
                            f"At most {MAX_SPLITS} splits per segment"))
    for s in out:
        if s["dist_m"] < MIN_EDGE_M or s["dist_m"] > length_m - MIN_EDGE_M:
            raise SplitError(tr(f"Cada parcial debe quedar a más de {MIN_EDGE_M:.0f} m de la salida y de la meta",
                                f"Each split must be more than {MIN_EDGE_M:.0f} m from the start and the finish"))
    for a, b in zip(out, out[1:]):
        if b["dist_m"] - a["dist_m"] < MIN_GAP_M:
            raise SplitError(tr(f"Deja al menos {MIN_GAP_M:.0f} m entre dos parciales",
                                f"Leave at least {MIN_GAP_M:.0f} m between two splits"))
    return out


def fit_splits(splits: list[dict] | None, length_m: float) -> list[dict]:
    """Los parciales que siguen siendo válidos tras cambiar la longitud del segmento (sin errores)."""
    out: list[dict] = []
    for s in sorted(splits or [], key=lambda s: s["dist_m"]):
        if MIN_EDGE_M <= s["dist_m"] <= length_m - MIN_EDGE_M and (not out or s["dist_m"] - out[-1]["dist_m"] >= MIN_GAP_M):
            out.append(s)
    return out[:MAX_SPLITS]


def time_at(profile: dict, length_m: float, d: float) -> float:
    """Tiempo de un perfil temporal ({step_m, t}) al llegar a d metros."""
    t = profile["t"]
    xs = [min(i * profile["step_m"], length_m) for i in range(len(t))]
    return geo.interp(xs, t, d)


def split_times(profile: dict | None, length_m: float, splits: list[dict]) -> list[float] | None:
    """Tiempos acumulados en cada parcial y en la meta (el último es el total), o None sin perfil."""
    if not profile or len(profile.get("t") or []) < 2:
        return None
    return [round(time_at(profile, length_m, s["dist_m"]), 1) for s in splits] + [round(profile["t"][-1], 1)]


def sectors(cumulative: list[float]) -> list[float]:
    """Tiempo de cada tramo (salida→P1, P1→P2, …, último→meta) a partir de los acumulados."""
    return [round(b - a, 1) for a, b in zip([0.0, *cumulative], cumulative)]


def _locate(poly_xy: list[tuple[float, float]], cum: list[float], x: float, y: float) -> tuple[float, float]:
    """Distancia al trazado y progreso (m) del punto más cercano."""
    best = (float("inf"), 0.0)
    for i in range(len(poly_xy) - 1):
        (ax, ay), (bx, by) = poly_xy[i], poly_xy[i + 1]
        d, t = geo.point_segment_distance(x, y, ax, ay, bx, by)
        if d < best[0]:
            best = (d, cum[i] + t * (cum[i + 1] - cum[i]))
    return best


def contained_in(seg: dict, others: list[dict], tol_m: float = 30.0) -> list[dict]:
    """Segmentos de [others] que contienen entero a [seg] por el mismo camino y en el mismo sentido.
    Para cada uno, dónde empezaría y acabaría [seg] dentro de él (m): candidatos a parciales."""
    out = []
    pts = seg["polyline"]
    k = max(1, len(pts) // 20)
    sample = pts[::k] + ([pts[-1]] if (len(pts) - 1) % k else [])
    for o in others:
        if o["id"] == seg.get("id"):
            continue
        b = o["bbox"]
        if not all(b[0] - 0.001 <= p[0] <= b[2] + 0.001 and b[1] - 0.001 <= p[1] <= b[3] + 0.001 for p in (pts[0], pts[-1])):
            continue
        proj = geo.LocalProjection(o["start"]["lat"], o["start"]["lon"])
        xy = [proj.to_xy(p[0], p[1]) for p in o["polyline"]]
        cum = [0.0]
        for (ax, ay), (bx, by) in zip(xy, xy[1:]):
            cum.append(cum[-1] + ((bx - ax) ** 2 + (by - ay) ** 2) ** 0.5)
        scale = o["length_m"] / cum[-1] if cum[-1] else 1.0
        prog = []
        for p in sample:
            d, m = _locate(xy, cum, *proj.to_xy(p[0], p[1]))
            if d > tol_m:
                break
            prog.append(m * scale)
        else:
            if all(b2 >= a2 - tol_m for a2, b2 in zip(prog, prog[1:])) and prog[-1] - prog[0] > seg["length_m"] * 0.8:
                out.append({"id": o["id"], "name": o["name"], "start_m": round(prog[0], 1), "end_m": round(prog[-1], 1)})
    return out
