from __future__ import annotations

import pytest

from sk_kst.segments import build_segment
from sk_kst.synth import make_track

# Ruta en forma de "U" invertida: 1,5 km al este, 1,5 km al norte, 1,5 km al oeste (4,5 km).
ROUTE = [(0.0, 0.0), (1500.0, 0.0), (1500.0, 1500.0), (0.0, 1500.0)]
SEG_START_M, SEG_END_M = 500.0, 2500.0  # 2 km que incluyen la esquina en x=1500


def grade_6pct(d: float) -> float:
    return 600.0 + 0.06 * d


@pytest.fixture
def route_track():
    return make_track(ROUTE, speed_mps=8.0, ele=grade_6pct, name="ruta")


@pytest.fixture
def segment(route_track):
    return build_segment(route_track, SEG_START_M, SEG_END_M, "Esquina de prueba", segment_id="0123456789ab")
