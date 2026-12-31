"""Medidas de una actividad que no dependen del ciclista: tiempo en movimiento y pulso.

Del pulso se guarda cuánto tiempo pasaste en cada pulsación (histograma). Con eso, las zonas o la carga
se recalculan al momento si cambias tu pulso máximo o tu umbral, sin volver a leer los ficheros.
"""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from datetime import datetime, timedelta

from .model import Track

# Súbelo al cambiar un cálculo: las actividades guardadas se recalculan solas al abrir la web.
STATS_VERSION = 5

MOVING_WINDOW_S = 10.0
MOVING_MIN_MPS = 0.8  # 2,9 km/h: por debajo se considera parado (una caminata lenta no lo es)
HR_GAP_S = 15.0  # un hueco mayor entre muestras (pausa, corte) no cuenta como tiempo con ese pulso
HR_MIN, HR_MAX = 35, 230  # fuera de aquí es un fallo del sensor
STOP_MIN_MPS = 0.5  # en un segmento: subir a 2 km/h es ir despacio, no estar parado
STOP_WINDOW_S = 5.0  # corta: una ventana ancha se come los bordes de la parada
STOP_MIN_S = 20.0  # paradas más cortas no cuentan: un pie a tierra, un cruce
PEAK_S = 5.0  # el pulso máximo tiene que durar algo: un pico de un segundo suele ser ruido


def moving_flags(t: list[float], dist: list[float], min_mps: float = MOVING_MIN_MPS,
                 window_s: float = MOVING_WINDOW_S) -> list[bool]:
    """¿En movimiento en cada tramo entre puntos? Según lo que avanzas en una ventana (10 s) alrededor.

    Punto a punto no vale: el Polar graba cada segundo pero solo cambia la posición cada dos, y la mitad
    de los tramos parecían paradas. Comparado con Strava, difiere menos de un 2 % (mediana)."""
    n, half = len(t), window_s / 2
    out, lo, hi = [], 0, 0
    for i in range(1, n):
        if t[i] <= t[i - 1]:
            out.append(False)
            continue
        mid = (t[i] + t[i - 1]) / 2
        while lo < i - 1 and t[lo + 1] <= mid - half:
            lo += 1
        hi = max(hi, i)
        while hi < n - 1 and t[hi] < mid + half:
            hi += 1
        out.append((dist[hi] - dist[lo]) / (t[hi] - t[lo]) >= min_mps)
    return out


def moving_time(track: Track) -> float:
    """Segundos en movimiento de una actividad."""
    if len(track.points) < 2 or not track.has_time:
        return 0.0
    t0 = track.points[0].time
    t = [(p.time - t0).total_seconds() for p in track.points]
    return sum(b - a for a, b, on in zip(t, t[1:], moving_flags(t, track.distances())) if on)


def stopped_time(track: Track, start: datetime, seconds: float) -> float:
    """Segundos parado entre dos momentos, sumando solo las paradas de STOP_MIN_S o más seguidos.
    Un hueco sin puntos y casi sin avanzar (la pausa automática) también es una parada."""
    t0, cum = track.points[0].time, track.distances()
    a = (start - t0).total_seconds()
    b = a + seconds
    t = [(p.time - t0).total_seconds() for p in track.points]
    lo, hi = max(0, bisect_left(t, a - MOVING_WINDOW_S) - 1), min(len(t), bisect_right(t, b + MOVING_WINDOW_S) + 1)
    t, cum = t[lo:hi], cum[lo:hi]
    total = run = 0.0
    for x, y, moving in zip(t, t[1:], moving_flags(t, cum, STOP_MIN_MPS, STOP_WINDOW_S)):
        if y <= x:
            continue  # dos puntos con la misma hora: ni para ni sigue
        if moving:
            total, run = total + (run if run >= STOP_MIN_S else 0.0), 0.0
        else:
            run += max(0.0, min(y, b) - max(x, a))
    return round(total + (run if run >= STOP_MIN_S else 0.0), 1)


def hr_samples(track: Track) -> list[tuple[float, float]]:
    """(segundos, ppm) de todas las muestras con pulso, también las que no tienen posición."""
    raw = [(p.time, p.hr) for p in track.points if p.time is not None and p.hr]
    raw += [(t, hr) for t, hr in track.bare if hr]
    if not raw:
        return []
    raw.sort(key=lambda s: s[0])
    t0 = raw[0][0]
    return [((t - t0).total_seconds(), hr) for t, hr in raw if HR_MIN <= hr <= HR_MAX]


def hr_histogram(samples: list[tuple[float, float]]) -> dict[str, float]:
    """{ppm: segundos}. Las claves son texto porque se guarda en JSON."""
    out: dict[int, float] = {}
    for (t, hr), (t2, _) in zip(samples, samples[1:]):
        if 0 < t2 - t <= HR_GAP_S:
            out[round(hr)] = out.get(round(hr), 0.0) + t2 - t
    return {str(b): round(s, 1) for b, s in sorted(out.items())}


def best_average(samples: list[tuple[float, float]], window_s: float) -> float | None:
    """Mejor pulso medio sostenido durante `window_s` seguidos (los huecos cuentan como cero)."""
    if len(samples) < 2 or samples[-1][0] < window_s:
        return None
    step = 5
    n = int(samples[-1][0] // step) + 1
    grid = [0.0] * n
    for (t, hr), (t2, _) in zip(samples, samples[1:]):
        if t2 - t <= HR_GAP_S:
            for k in range(int(-(-t // step)), min(n, int(t2 // step) + 1)):
                grid[k] = hr
    w = int(window_s // step)
    if n < w:
        return None
    total = best = sum(grid[:w])
    for i in range(w, n):
        total += grid[i] - grid[i - w]
        best = max(best, total)
    return round(best / w, 1)


def average_hr(track: Track, start: datetime, seconds: float) -> float | None:
    """Pulso medio entre dos momentos, o None si falta en más de un 20 % del rato."""
    end = start + timedelta(seconds=seconds)
    pts = [(p.time, p.hr) for p in track.points if p.time is not None and start <= p.time <= end
           and p.hr and HR_MIN <= p.hr <= HR_MAX]
    total = covered = 0.0
    for (t, hr), (t2, _) in zip(pts, pts[1:]):
        dt = (t2 - t).total_seconds()
        if 0 < dt <= HR_GAP_S:
            total += hr * dt
            covered += dt
    return round(total / covered, 1) if covered >= 0.8 * seconds else None


def hr_peak(hist: dict[str, float]) -> int | None:
    """Pulso más alto mantenido al menos unos segundos."""
    acc = 0.0
    for bpm in sorted((int(b) for b in hist), reverse=True):
        acc += hist[str(bpm)]
        if acc >= PEAK_S:
            return bpm
    return None


def hr_metrics(track: Track) -> dict | None:
    """Lo que se guarda en metrics.json, o None si la actividad no tiene pulso."""
    samples = hr_samples(track)
    hist = hr_histogram(samples)
    if not hist:
        return None
    return {"hr_hist": hist, "hr_peak": hr_peak(hist),
            "hr_best20": best_average(samples, 1200), "hr_best60": best_average(samples, 3600)}


def ride_stats(track: Track) -> dict:
    """Lo que se guarda en index.json: tiempo en movimiento y pulso medio y máximo."""
    hrs = [p.hr for p in track.points if p.hr] or [hr for _, hr in track.bare if hr]
    return {
        "moving_s": round(moving_time(track)),
        "avg_hr": round(sum(hrs) / len(hrs)) if hrs else None,
        "max_hr": round(max(hrs)) if hrs else None,
        "stats_v": STATS_VERSION,
    }
