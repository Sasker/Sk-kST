"""Análisis deportivo de una actividad: zonas de pulso, carga, estilo y subidas.

Nada de esto se guarda: sale de las medidas de metrics.json y del perfil deportivo, así que cambiar el
peso o el pulso se nota al momento en todas las actividades.
"""

from __future__ import annotations

import math
from bisect import bisect_left, bisect_right
from datetime import timedelta

from . import geo
from .metrics import HR_MAX, HR_MIN, hr_histogram, moving_flags, stopped_time
from .model import Track

# Límite inferior de cada zona, Z1 a Z5. Karvonen: sobre la reserva (máximo - reposo); «max»: sobre el
# máximo; «threshold»: sobre el umbral (Friel, ciclismo).
ZONE_METHODS = {
    "karvonen": (0.50, 0.60, 0.70, 0.80, 0.90),
    "max": (0.50, 0.60, 0.70, 0.80, 0.90),
    "threshold": (0.0, 0.81, 0.90, 0.94, 1.0),
}
DEFAULT_METHOD = "karvonen"

CLIMB_STEP_M = 25.0
CLIMB_SMOOTH = 2  # puntos a cada lado (±50 m)
CLIMB_MIN_GAIN_M, CLIMB_MIN_LENGTH_M, CLIMB_MIN_GRADE = 30.0, 300.0, 3.0
CLIMB_DROP_M, CLIMB_DROP_SHARE = 10.0, 0.15  # bajada que se perdona dentro de una subida
CLIMB_FLAT_M = 500.0  # llano a partir del cual la subida se da por terminada
SAME_CLIMB = 0.7  # parte en común (sobre la unión) para que una subida y un segmento sean lo mismo
CLEAN_CLIMB = 0.92  # desnivel neto sobre lo subido: por debajo tiene bajadas y no se estiman vatios
MOSTLY_INSIDE = 0.8  # parte de uno dentro del otro para decir que lo incluye

# Potencia: solo en subidas limpias, donde casi todo el esfuerzo es subir. En llano dependería del firme, del
# viento y de la postura, que no se conocen: el error pasaría del 50 %.
POWER_ZONES = (0.0, 0.55, 0.75, 0.90, 1.05, 1.20)  # Z1 a Z6 de Coggan, sobre el umbral
POWER_GRADE = 4.0
POWER_WINDOW_M = 150.0
# Parte de lo que mueves en un esfuerzo de esos segundos que podrías mantener una hora.
HOUR_SHARE = ((480, 0.90), (1200, 0.95), (1800, 0.97), (3600, 1.0))

# Dificultad de una ruta en bici, en «kilómetros equivalentes»: cada 100 m de subida cuestan como 3,5 km llanos
# (sale de la física y de cientos de salidas de MTB reales), y más si la rampa pasa del 8 %.
CLIMB_KM_PER_100M = 3.5
STEEP_FROM, STEEP_SPAN, STEEP_MAX = 8.0, 10.0, 2.0  # el doble a partir del 18 %

# Series: varios esfuerzos parecidos, y todo lo demás suave. Partes de la reserva de pulso.
WORK_SHARE, EASY_SHARE = 0.74, 0.70
WORK_S = (180, 13 * 60)  # duración de cada repetición, según el pulso (que tarda en subir)
WORK_RATIO = 1.8  # la más larga frente a la más corta
WORK_GAP_S = 25  # bajón de pulso que no corta una repetición
SETTLE_S = 120  # tras cada una, lo que tarda el pulso en bajar: no cuenta como «ir fuerte»
MIN_REPS, MIN_EASY = 3, 0.85

HARD_SHARE = 0.80  # de la reserva: donde empieza la Z4 de Karvonen
HARD_MIN_S = 70 * 60.0


def zone_limits(hr: dict, method: str = DEFAULT_METHOD) -> list[int]:
    """Pulso en el que empieza cada zona (Z1 a Z5)."""
    shares = ZONE_METHODS[method]
    if method == "karvonen":
        return [round(hr["rest"] + s * (hr["max"] - hr["rest"])) for s in shares]
    return [round(s * hr["max" if method == "max" else "threshold"]) for s in shares]


def zone_times(hist: dict[str, float], limits: list[int]) -> list[float]:
    """Segundos por debajo de la Z1 y en cada zona: [<Z1, Z1, Z2, Z3, Z4, Z5]."""
    out = [0.0] * (len(limits) + 1)
    for bpm, secs in hist.items():
        out[sum(int(bpm) >= x for x in limits)] += secs
    return [round(s) for s in out]


def _strain(bpm: float, hr: dict) -> float:
    """Exigencia de un pulso (TRIMP de Banister): crece mucho más deprisa cerca del máximo."""
    r = max(0.0, (bpm - hr["rest"]) / (hr["max"] - hr["rest"]))
    return r * math.exp(1.92 * r)


def training_load(hist: dict[str, float], hr: dict) -> float:
    """Carga de la actividad: 100 puntos equivalen a una hora a tu umbral."""
    total = sum(secs * _strain(int(bpm), hr) for bpm, secs in hist.items())
    return total / 3600 / _strain(hr["threshold"], hr) * 100


def style(load: float, hours: float, hard_s: float = 0.0) -> str:
    """Tipo de esfuerzo según los puntos por hora (y las horas, si fue suave).

    `hard_s`: segundos por encima del 80 % de la reserva. Con más de 70 minutos es intensa aunque las
    bajadas rebajen la media: subir varias veces a tope no es ir a ritmo."""
    per_hour = load / hours
    if hard_s >= HARD_MIN_S:
        return "hard"
    if per_hour < 40:
        return "recovery"
    if per_hour < 60:
        return "endurance" if hours >= 2 else "easy"
    return "tempo" if per_hour < 75 else "hard"


def find_intervals(samples: list[tuple[float, float]], hr: dict) -> dict | None:
    """¿Fue una sesión de series? {reps, seconds, avg_hr, easy_pct} o None.

    Tres o más esfuerzos de duración parecida por encima del 74 % de la reserva, y el resto del tiempo (llegar,
    recuperar y volver) suave casi siempre. En una salida normal con subidas falla lo segundo o lo parecido."""
    if len(samples) < 2:
        return None
    step, reserve = 5, hr["max"] - hr["rest"]
    work, easy = hr["rest"] + WORK_SHARE * reserve, hr["rest"] + EASY_SHARE * reserve
    grid: list[float | None] = [None] * (int(samples[-1][0] // step) + 1)
    for t, bpm in samples:
        grid[int(t // step)] = bpm
    for i in range(1, len(grid)):
        grid[i] = grid[i - 1] if grid[i] is None else grid[i]
    n = len(grid)
    smooth = [sum(w) / len(w) for w in (grid[max(0, i - 3):i + 4] for i in range(n))]
    bouts, start, last = [], None, 0
    for i, bpm in enumerate([*smooth, 0.0]):
        if bpm >= work:
            start = i if start is None else start
            last = i
        elif start is not None and ((i - last) * step > WORK_GAP_S or i == n):
            bouts.append((start, last + 1))
            start = None
    reps = [b for b in bouts if (b[1] - b[0]) * step >= WORK_S[0]]
    secs = [(b - a) * step for a, b in reps]
    if len(reps) < MIN_REPS or max(secs) > WORK_S[1] or max(secs) > WORK_RATIO * min(secs):
        return None
    settle = SETTLE_S // step
    rest = [bpm for i, bpm in enumerate(smooth) if not any(a - 12 <= i < b + settle for a, b in reps)]
    share = sum(bpm <= easy for bpm in rest) / len(rest) if rest else 0.0
    if share < MIN_EASY:
        return None
    beats = [bpm for a, b in reps for bpm in smooth[a:b]]
    return {"reps": len(reps), "seconds": secs, "avg_hr": round(sum(beats) / len(beats)), "easy_pct": round(share * 100)}


def effort(hist: dict[str, float], hr: dict, method: str = DEFAULT_METHOD) -> dict | None:
    """Zonas, carga y estilo de una actividad con pulso."""
    secs = sum(hist.values())
    if secs < 60:
        return None
    limits, load = zone_limits(hr, method), training_load(hist, hr)
    start = hr["rest"] + HARD_SHARE * (hr["max"] - hr["rest"])
    hard = sum(s for bpm, s in hist.items() if int(bpm) >= start)
    return {"limits": limits, "max": hr["max"], "zones_s": zone_times(hist, limits), "hr_s": round(secs),
            "load": round(load), "load_per_hour": round(load / secs * 3600), "style": style(load, secs / 3600, hard)}


# --- subidas ------------------------------------------------------------------------------------
def elevation_grid(track: Track) -> list[float] | None:
    """Altitud suavizada cada 25 m."""
    dist = track.distances()
    known = [(d, p.ele) for d, p in zip(dist, track.points) if p.ele is not None]
    if len(known) < 2:
        return None
    xs, ys = [d for d, _ in known], [e for _, e in known]
    raw = [geo.interp(xs, ys, k * CLIMB_STEP_M) for k in range(int(track.length_m // CLIMB_STEP_M) + 1)]
    return [sum(w) / len(w) for w in (raw[max(0, k - CLIMB_SMOOTH):k + CLIMB_SMOOTH + 1] for k in range(len(raw)))]


def difficulty(track: Track) -> int | None:
    """Índice de dificultad: distancia más lo que pesan las subidas. No sabe nada de lo técnico del terreno."""
    elev = elevation_grid(track)
    if elev is None:
        return None
    climbing = 0.0
    for k in range(len(elev) - 1):
        up = elev[k + 1] - elev[k]
        if up > 0:
            a, b = max(0, k - 1), min(len(elev) - 1, k + 2)
            grade = (elev[b] - elev[a]) / ((b - a) * CLIMB_STEP_M) * 100
            climbing += up * min(STEEP_MAX, 1 + max(0.0, grade - STEEP_FROM) / STEEP_SPAN)
    return round(track.length_m / 1000 + climbing / 100 * CLIMB_KM_PER_100M)


def find_climbs(elev: list[float]) -> list[tuple[int, int]]:
    """Subidas como (inicio, final) en puntos de la rejilla de 25 m."""
    out = []
    start = top = 0
    flat = int(CLIMB_FLAT_M / CLIMB_STEP_M)

    def close() -> None:
        a, b = _trim(elev, start, top)
        gain, length = elev[b] - elev[a], (b - a) * CLIMB_STEP_M
        if length >= CLIMB_MIN_LENGTH_M and gain >= CLIMB_MIN_GAIN_M and gain / length * 100 >= CLIMB_MIN_GRADE:
            out.append((a, b))

    for k in range(1, len(elev)):
        if elev[k] > elev[top]:
            top = k
        gain = elev[top] - elev[start]
        ended = elev[top] - elev[k] > max(CLIMB_DROP_M, CLIMB_DROP_SHARE * gain) or k - top > flat
        if top > start and ended:
            close()
            start = top = min(range(top, k + 1), key=lambda i: elev[i])
            start = top = max(start, top)
        elif elev[k] <= elev[start]:
            start = top = k
    close()
    return out


def _trim(elev: list[float], a: int, b: int) -> tuple[int, int]:
    """Quita el falso llano del principio y del final: la subida empieza donde de verdad se empina."""
    w = 8  # 200 m
    rise = CLIMB_MIN_GRADE / 100 * w * CLIMB_STEP_M * 0.7
    while b - a > w and elev[a + w] - elev[a] < rise:
        a += 1
    while b - a > w and elev[b] - elev[b - w] < rise:
        b -= 1
    return a, b


def _w_kg(gain: float, seconds: float, grade: float) -> float:
    """W/kg por la velocidad de ascenso (fórmula de Ferrari)."""
    return gain / seconds * 3600 / (200 + 10 * grade)


def hour_power(w_kg: float, seconds: float) -> float | None:
    """W/kg que podrías mantener una hora, según una subida de esa duración. Las cortas no sirven."""
    if seconds < HOUR_SHARE[0][0]:
        return None
    return w_kg * geo.interp([s for s, _ in HOUR_SHARE], [f for _, f in HOUR_SHARE], seconds)


def climb_efforts(track: Track) -> list[list[float]]:
    """[[segundos, W/kg], ...] de las subidas limpias: lo que se guarda para estimar tu umbral de potencia y
    los récords. Sin las que tienen una parada: descansar a mitad no es aguantar ese ritmo."""
    return [[c["time_s"], c["w_kg"]] for c in climbs(track) if c["w_kg"] and not c["stop_s"]]


def power_zone(w_kg: float, threshold: float) -> int:
    return sum(w_kg / threshold >= x for x in POWER_ZONES)


CLIMB_EDGE_M = 50.0  # los extremos de una subida se conocen con ese margen (CLIMB_SMOOTH)


def climbs(track: Track, weight_kg: float | None = None, segments: list[dict] | None = None) -> list[dict]:
    """Subidas de la ruta con su ritmo, su pulso y, en las que son claras, los W/kg estimados.

    `segments`: las pasadas por tus segmentos en esta salida ({name, start_m, end_m, time_s…}). Salen en la
    misma lista: si una subida es prácticamente el segmento, queda solo el segmento, con su tiempo oficial;
    si es bastante más amplia o más corta, salen los dos y la subida dice con cuál coincide."""
    if not track.points or not track.has_time:
        return []
    elev = elevation_grid(track)
    if elev is None:
        return []
    dist, t0 = track.distances(), track.points[0].time
    secs = [(p.time - t0).total_seconds() for p in track.points]
    moving = [0.0]  # segundos en movimiento acumulados: las paradas a mitad no bajan el ritmo
    for i, on in enumerate(moving_flags(secs, dist), start=1):
        moving.append(moving[-1] + (secs[i] - secs[i - 1] if on else 0.0))
    grid = [k * CLIMB_STEP_M for k in range(len(elev))]

    def measure(m0: float, m1: float, time_s: float | None = None) -> dict | None:
        time_s = time_s or geo.interp(dist, moving, m1) - geo.interp(dist, moving, m0)
        if time_s <= 0 or m1 <= m0:
            return None
        ends = geo.interp(grid, elev, m0), geo.interp(grid, elev, m1)
        line = [ends[0], *(e for g, e in zip(grid, elev) if m0 < g < m1), ends[1]]
        net = ends[1] - ends[0]
        up = sum(max(0.0, b - a) for a, b in zip(line, line[1:]))  # lo que subes, con los toboganes
        gain = up if net > 0 else net
        grade = net / (m1 - m0) * 100
        i0, i1 = bisect_left(dist, m0), bisect_right(dist, m1)
        beats = [(secs[i], track.points[i].hr) for i in range(i0, i1)
                 if track.points[i].hr and HR_MIN <= track.points[i].hr <= HR_MAX]
        hrs = [h for _, h in beats]
        vam = gain / time_s * 3600
        # Fórmula de Ferrari (velocidad de ascenso → W/kg). Por debajo del 4 % o en repechos cortos pesan
        # demasiado el aire y la inercia, y el número engañaría; con toboganes, el tiempo de las bajadas.
        clean = grade >= 4 and time_s >= 180 and net >= CLEAN_CLIMB * up
        wkg = _w_kg(gain, time_s, grade) if clean else None
        windows = []  # W/kg por trozos, para repartir el tiempo de una subida limpia entre las zonas
        n = max(1, round((m1 - m0) / POWER_WINDOW_M)) if clean else 0
        for k in range(n):
            a, b = m0 + (m1 - m0) * k / n, m0 + (m1 - m0) * (k + 1) / n
            secs_w = geo.interp(dist, moving, b) - geo.interp(dist, moving, a)
            up_w = geo.interp(grid, elev, b) - geo.interp(grid, elev, a)
            if secs_w > 0 and up_w / (b - a) * 100 >= POWER_GRADE:
                windows.append([round(secs_w, 1), round(_w_kg(up_w, secs_w, up_w / (b - a) * 100), 2)])
        # Paradas dentro, no en los extremos: esperar arriba o antes de empezar no es parar a mitad.
        s0, s1 = secs[max(0, bisect_right(dist, m0 + CLIMB_EDGE_M) - 1)], secs[min(len(secs) - 1, bisect_left(dist, m1 - CLIMB_EDGE_M))]
        return {
            "stop_s": stopped_time(track, t0 + timedelta(seconds=s0), s1 - s0) if s1 > s0 else 0,
            "start_m": round(m0), "end_m": round(m1), "gain_m": round(gain), "grade": round(grade, 1),
            "time_s": round(time_s), "vam": round(vam) if gain > 0 else None,
            "avg_hr": round(sum(hrs) / len(hrs)) if hrs else None,
            "w_kg": round(wkg, 2) if wkg else None, "watts": round(wkg * weight_kg) if wkg and weight_kg else None,
            "hr_hist": hr_histogram(beats), "power": windows,
            "segment": None, "contains": [], "inside": [],
        }

    out = []
    for n, s in enumerate(segments or []):
        c = measure(s["start_m"], s["end_m"], s["time_s"])
        if c:
            out.append(c | {"segment": n})
    for a, b in find_climbs(elev):
        c = measure(a * CLIMB_STEP_M, b * CLIMB_STEP_M)
        if c is None:
            continue
        replaced = False
        for n, s in enumerate(segments or []):
            both = max(0.0, min(c["end_m"], s["end_m"]) - max(c["start_m"], s["start_m"]))
            climb_m, seg_m = c["end_m"] - c["start_m"], s["end_m"] - s["start_m"]
            if both / (climb_m + seg_m - both) >= SAME_CLIMB:
                replaced = True
            elif both >= MOSTLY_INSIDE * seg_m:
                c["contains"].append(n)
            elif both >= MOSTLY_INSIDE * climb_m:
                c["inside"].append(n)
        if not replaced:
            out.append(c)
    return sorted(out, key=lambda c: (c["start_m"], -c["end_m"]))


def hr_profile(track: Track, step_m: float = 50.0) -> list[list[float]]:
    """[[metros, ppm], ...]: pulso medio de cada tramo, para dibujarlo sobre el perfil."""
    acc: dict[int, list[float]] = {}
    for d, p in zip(track.distances(), track.points):
        if p.hr and HR_MIN <= p.hr <= HR_MAX:
            acc.setdefault(int(d // step_m), []).append(p.hr)
    return [[round((k + 0.5) * step_m), round(sum(v) / len(v))] for k, v in sorted(acc.items())]
