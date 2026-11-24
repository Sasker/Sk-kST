import math

import pytest

from sk_kst.segments import SegmentError, build_segment, snap_to_track
from sk_kst.validate import validate_document


def test_segment_geometry(segment):
    assert math.isclose(segment["length_m"], 2000.0, abs_tol=2.0)
    # La esquina se conserva (con 1–2 vértices según el muestreo) y los tramos rectos se reducen.
    assert 3 <= len(segment["polyline"]) <= 4
    assert [c["dist_m"] for c in segment["checkpoints"]] == [300, 600, 900, 1200, 1500, 1800]
    assert round(segment["start"]["bearing"]) in (89, 90)  # hacia el este
    assert round(segment["end"]["bearing"]) in (0, 360)  # hacia el norte


def test_segment_profile(segment):
    prof = segment["profile"]
    assert prof["step_m"] == 25
    assert len(prof["elev"]) == math.ceil(segment["length_m"] / 25) + 1
    assert math.isclose(segment["elev_gain_m"], 120.0, abs_tol=4.0)  # 6 % de 2 km
    assert prof["elev"][0] < prof["elev"][-1]


def test_segment_matches_schema(segment):
    cell = {"format": 1, "cell": segment["cell"], "segments": [segment]}
    assert validate_document("cell", cell) == []


def test_too_short(route_track):
    with pytest.raises(SegmentError):
        build_segment(route_track, 100, 250, "corto")
    seg = build_segment(route_track, 100, 250, "corto", allow_short=True)
    assert seg["checkpoints"] == []


def test_invalid_range(route_track):
    with pytest.raises(SegmentError):
        build_segment(route_track, 3000, 1000, "al revés")


def test_snap_to_track(route_track):
    # Un punto 10 m al norte del km 1 de la ruta (tramo este).
    from sk_kst import geo
    from sk_kst.synth import DEFAULT_ORIGIN

    lat, lon = geo.LocalProjection(*DEFAULT_ORIGIN).to_latlon(1000.0, 10.0)
    along, gap = snap_to_track(route_track, lat, lon)
    assert math.isclose(along, 1000.0, abs_tol=2.0)
    assert math.isclose(gap, 10.0, abs_tol=1.0)
