import math

from sk_kst import geo, geohash


def test_haversine_one_degree_latitude():
    assert math.isclose(geo.haversine(0, 0, 1, 0), 111_195, rel_tol=1e-3)


def test_bearing_cardinals():
    assert round(geo.initial_bearing(40, -3, 41, -3)) == 0
    assert round(geo.initial_bearing(40, -3, 40, -2)) in (89, 90)


def test_local_projection_matches_haversine():
    p = geo.LocalProjection(40.4, -3.7)
    lat, lon = p.to_latlon(1000.0, 2000.0)
    assert math.isclose(geo.haversine(40.4, -3.7, lat, lon), math.hypot(1000, 2000), rel_tol=2e-3)


def test_douglas_peucker_keeps_corner():
    pts = [(float(x), 0.0) for x in range(0, 101, 10)] + [(100.0, float(y)) for y in range(10, 101, 10)]
    keep = geo.douglas_peucker(pts, 1.0)
    assert [pts[i] for i in keep] == [(0.0, 0.0), (100.0, 0.0), (100.0, 100.0)]


def test_geohash_known_value():
    assert geohash.encode(42.6, -5.6) == "ezs42"


def test_geohash_neighbors():
    cell = geohash.encode(40.4, -3.7)
    nb = geohash.neighbors(cell)
    assert len(nb) == 8 and len(set(nb)) == 8 and cell not in nb
    lat_lo, lon_lo, lat_hi, lon_hi = geohash.bounds(cell)
    assert lat_lo <= 40.4 <= lat_hi and lon_lo <= -3.7 <= lon_hi
