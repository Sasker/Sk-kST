"""Fixtures de paridad Python ↔ Kotlin.

Genera escenarios (segmento + fixes GPS + resultado esperado según `matcher.py`) en
`shared/format/fixtures/tracker/*.json`. El módulo Kotlin `core` los reproduce y debe obtener
exactamente los mismos intentos. Regenerar con:

    python -m sk_kst.fixtures
"""

from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path

from .matcher import MatchOptions, find_efforts
from .model import Track, TrackPoint
from .segments import build_segment
from .synth import concat, make_track

FIXTURES_DIR = Path(__file__).resolve().parents[3] / "shared" / "format" / "fixtures" / "tracker"

# Ruta en "U" de los tests: 1,5 km este, 1,5 km norte, 1,5 km oeste. Segmento: 500–2500 m.
ROUTE = [(0.0, 0.0), (1500.0, 0.0), (1500.0, 1500.0), (0.0, 1500.0)]
# Subida en zigzag (curvas cerradas) como la del editor visual. Segmento corto con checkpoints cada 100 m.
ZIGZAG = [(0.0, 0.0), (1200.0, 0.0), (1600.0, 690.0), (2200.0, 340.0), (2400.0, 900.0),
          (2720.0, 520.0), (3170.0, 1060.0), (4070.0, 1060.0)]


def grade(pct: float):
    return lambda d: 600.0 + pct / 100.0 * d


def _rounded(track: Track) -> Track:
    """Redondea como en el fichero, para que Python y Kotlin procesen exactamente la misma entrada."""
    pts = [TrackPoint(round(p.lat, 7), round(p.lon, 7), p.ele, p.time) for p in track.points]
    t0 = pts[0].time
    pts = [TrackPoint(p.lat, p.lon, p.ele, t0 + timedelta(seconds=round((p.time - t0).total_seconds(), 3)))
           for p in pts]
    return Track(track.name, track.source, pts)


def scenarios() -> list[tuple[str, str, dict, Track]]:
    route = make_track(ROUTE, 8.0, ele=grade(6), name="ruta")
    seg_u = build_segment(route, 500, 2500, "Esquina U", segment_id="0123456789ab")
    zz_route = make_track(ZIGZAG, 8.0, ele=grade(7), name="zigzag")
    seg_zz = build_segment(zz_route, 300, 1500, "Zigzag corto", segment_id="abcdef012345")

    out = [
        ("perfect", "Recorrido perfecto a 8 m/s", seg_u, make_track(ROUTE, 8.0)),
        ("noisy", "Ruido GPS de 4 m", seg_u, make_track(ROUTE, 8.0, noise_m=4.0, seed=7)),
        ("sparse", "Un fix cada 5 s", seg_u, make_track(ROUTE, 8.0, dt_s=5.0)),
        ("shortcut", "Corta la esquina en diagonal", seg_u,
         make_track([(0, 0), (1000, 0), (1500, 500), (1500, 1500), (0, 1500)], 8.0)),
        ("detour", "Se desvía 200 m y vuelve", seg_u,
         make_track([(0, 0), (800, 0), (800, -200), (1000, -200), (1000, 0), (1500, 0),
                     (1500, 1500), (0, 1500)], 8.0)),
        ("wrong_direction", "Sentido contrario", seg_u, make_track(list(reversed(ROUTE)), 8.0)),
        ("two_laps", "Dos vueltas (8 y 10 m/s)", seg_u,
         concat(make_track(ROUTE, 8.0), make_track(list(reversed(ROUTE)), 10.0), make_track(ROUTE, 10.0))),
        ("ride_stops", "La actividad termina dentro del segmento", seg_u,
         make_track([(0, 0), (1500, 0), (1500, 300)], 8.0)),
        ("zigzag_noisy", "Subida en zigzag, checkpoints cada 100 m, ruido 3 m", seg_zz,
         make_track(ZIGZAG, 5.0, noise_m=3.0, seed=11)),
    ]
    return [(n, d, s, _rounded(t)) for n, d, s, t in out]


def build_fixture(name: str, description: str, segment: dict, track: Track) -> dict:
    t0 = track.points[0].time
    efforts = find_efforts(track, segment, MatchOptions())
    return {
        "name": name,
        "description": description,
        "segment": segment,
        "track": [[round((p.time - t0).total_seconds(), 3), p.lat, p.lon] for p in track.points],
        "expected": [
            {
                "status": e.status,
                "abort_reason": e.abort_reason,
                "start_s": round((e.started_at - t0).total_seconds(), 6),
                "elapsed_s": round(e.elapsed_s, 6),
                "time_profile": None if e.time_profile is None else [round(v, 6) for v in e.time_profile],
            }
            for e in efforts
        ],
    }


def write_all(out_dir: Path = FIXTURES_DIR) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for name, desc, seg, track in scenarios():
        p = out_dir / f"{name}.json"
        p.write_text(json.dumps(build_fixture(name, desc, seg, track), ensure_ascii=False, separators=(",", ":")),
                     encoding="utf-8")
        paths.append(p)
    return paths


if __name__ == "__main__":
    for p in write_all():
        data = json.loads(p.read_text(encoding="utf-8"))
        summary = ", ".join(
            f"{e['status']}{'/' + e['abort_reason'] if e['abort_reason'] else ''} {e['elapsed_s']:.1f}s"
            for e in data["expected"]
        ) or "sin intentos"
        print(f"{p.name:24} {len(data['track']):5} fixes  →  {summary}")
