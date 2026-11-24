import math

import pytest

from sk_kst.segments import SegmentError, SegmentOptions, build_segment, checkpoint_policy, snap_to_track
from sk_kst.validate import validate_document


def test_segment_geometry(segment):
    assert math.isclose(segment["length_m"], 2000.0, abs_tol=2.0)
    # La esquina se conserva (con 1–2 vértices según el muestreo) y los tramos rectos se reducen.
    assert 3 <= len(segment["polyline"]) <= 4
    # 2 km → automático cada 200 m (el último queda a más de medio intervalo del final).
    assert [c["dist_m"] for c in segment["checkpoints"]] == [200 * k for k in range(1, 10)]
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


@pytest.mark.parametrize("length, minimum, default", [
    (300, 100, 100), (1399, 100, 100), (1400, 100, 200), (2999, 100, 200), (3000, 300, 300), (12000, 300, 300),
])
def test_checkpoint_policy(length, minimum, default):
    p = checkpoint_policy(length)
    assert (p.min_m, p.default_m) == (minimum, default)
    assert min(p.allowed()) == minimum


def test_checkpoint_interval_by_length(route_track):
    short = build_segment(route_track, 500, 1500, "1 km")  # 1 km → cada 100 m
    assert [c["dist_m"] for c in short["checkpoints"]] == [100 * k for k in range(1, 10)]
    long = build_segment(route_track, 0, 4000, "4 km")  # 4 km → cada 300 m
    assert long["checkpoints"][0]["dist_m"] == 300
    manual = build_segment(route_track, 500, 2500, "2 km", SegmentOptions(checkpoint_every_m=100))
    assert len(manual["checkpoints"]) == 19
    with pytest.raises(SegmentError, match="mínimo"):
        build_segment(route_track, 0, 4000, "4 km", SegmentOptions(checkpoint_every_m=100))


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
