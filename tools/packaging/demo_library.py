"""Biblioteca de demostración para las capturas de la documentación (sin datos de nadie).

Rutas por carreteras reales del Puerto de Navacerrada (Sierra de Guadarrama, zona pública de
puertos), sacadas del servicio público de rutas OSRM; la altitud, los tiempos y el pulso son
inventados. Crea varias salidas en fechas y ritmos distintos y dos segmentos.

    python tools/packaging/demo_library.py <carpeta>
    sk-kst --library <carpeta>/library ui        (con SK_KST_ACTIVITIES=<carpeta>/activities)
"""

from __future__ import annotations

import json
import math
import random
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

PASS = (40.7860, -4.0120)  # Puerto de Navacerrada
LOOP = [(40.7406, -4.0570), PASS, (40.7290, -4.0130), (40.7406, -4.0570)]  # Cercedilla → puerto → Navacerrada → Cercedilla
OUT_BACK = [(40.7406, -4.0570), PASS, (40.7406, -4.0570)]  # subir y volver


def osrm(waypoints) -> list[tuple[float, float]]:
    coords = ";".join(f"{lon},{lat}" for lat, lon in waypoints)
    url = f"https://router.project-osrm.org/route/v1/driving/{coords}?overview=full&geometries=geojson"
    req = urllib.request.Request(url, headers={"User-Agent": "sk-kst-demo"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.loads(r.read().decode("utf-8"))
    return [(lat, lon) for lon, lat in data["routes"][0]["geometry"]["coordinates"]]


def hav(a, b) -> float:
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371008.8 * math.asin(math.sqrt(h))


def elevation(p) -> float:
    """Altitud inventada: sube hacia el puerto (1860 m), con algo de ondulación."""
    d = hav(p, PASS) / 1000
    return max(980.0, 1860 - 72 * d) + 14 * math.sin(p[0] * 160) + 9 * math.cos(p[1] * 120)


def densify(pts, step=10.0):
    out = [pts[0]]
    for a, b in zip(pts, pts[1:]):
        n = max(1, int(hav(a, b) // step))
        for k in range(1, n + 1):
            out.append((a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n))
    return out


def ride_gpx(pts, start: datetime, form: float, seed: int, name: str) -> str:
    """GPX de una salida: más lento en subida, más rápido en bajada; `form` escala el ritmo."""
    rng = random.Random(seed)
    t = start
    rows = []
    prev = None
    for p in pts:
        e = elevation(p)
        if prev is not None:
            d = hav(prev[0], p)
            grade = (e - prev[1]) / d if d else 0
            v = max(2.8, min(15.0, (8.2 - 95 * grade) * form))
            t += timedelta(seconds=d / v)
        hr = int(128 + 24 * form + rng.gauss(0, 3) + (12 if prev and e > prev[1] else 0))
        rows.append(f'<trkpt lat="{p[0]:.6f}" lon="{p[1]:.6f}"><ele>{e:.1f}</ele>'
                    f'<time>{t.strftime("%Y-%m-%dT%H:%M:%SZ")}</time><extensions><gpxtpx:TrackPointExtension>'
                    f'<gpxtpx:hr>{hr}</gpxtpx:hr></gpxtpx:TrackPointExtension></extensions></trkpt>')
        prev = (p, e)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<gpx version="1.1" creator="sk-kst-demo" '
            'xmlns="http://www.topografix.com/GPX/1/1" '
            'xmlns:gpxtpx="http://www.garmin.com/xmlschemas/TrackPointExtension/v1">'
            f'<trk><name>{name}</name><trkseg>{"".join(rows)}</trkseg></trk></gpx>')


def main(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    rides = out / "salidas"
    rides.mkdir(exist_ok=True)
    loop = densify(osrm(LOOP))
    back = densify(osrm(OUT_BACK))
    base = datetime(2025, 4, 6, 7, 30, tzinfo=timezone.utc)
    plan = [(0, 0.86, loop, "Vuelta por el puerto"), (21, 0.88, back, "Subida al puerto"),
            (49, 0.87, loop, "Vuelta por el puerto"), (84, 0.91, loop, "Vuelta por el puerto"),
            (119, 0.9, back, "Subida al puerto"), (161, 0.93, loop, "Vuelta por el puerto"),
            (203, 0.92, back, "Subida al puerto"), (245, 0.96, loop, "Vuelta por el puerto"),
            (301, 0.95, loop, "Vuelta por el puerto"), (357, 0.99, back, "Subida al puerto"),
            (392, 1.0, loop, "Vuelta por el puerto"), (420, 1.03, loop, "Vuelta por el puerto")]
    for i, (days, form, pts, name) in enumerate(plan):
        start = base + timedelta(days=days, minutes=13 * i)
        (rides / f"{start:%Y-%m-%d}_{name}.gpx").write_text(ride_gpx(pts, start, form, i, name), encoding="utf-8")
    # La ruta con la que se crean los segmentos (planificada, sin tiempos).
    (out / "ruta_puerto.gpx").write_text(ride_gpx(loop, base, 1.0, 99, "Vuelta por el puerto"), encoding="utf-8")
    print(f"{len(plan)} salidas en {rides} y la ruta en {out / 'ruta_puerto.gpx'}")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
