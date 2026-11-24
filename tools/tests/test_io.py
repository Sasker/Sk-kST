from datetime import datetime, timezone

import gpxpy.gpx
import pytest

from sk_kst.io import UnsupportedFormat, iter_activity_files, read_track


def test_gpx_roundtrip(tmp_path, route_track):
    gpx = gpxpy.gpx.GPX()
    trk = gpxpy.gpx.GPXTrack(name="Mi ruta")
    gpx.tracks.append(trk)
    seg = gpxpy.gpx.GPXTrackSegment()
    trk.segments.append(seg)
    for p in route_track.points:
        seg.points.append(gpxpy.gpx.GPXTrackPoint(p.lat, p.lon, elevation=p.ele, time=p.time))
    f = tmp_path / "ruta.gpx"
    f.write_text(gpx.to_xml(), encoding="utf-8")

    t = read_track(f)
    assert t.name == "Mi ruta"
    assert len(t.points) == len(route_track.points)
    assert t.has_time and t.has_ele
    assert t.points[0].time.tzinfo is not None
    assert abs(t.length_m - route_track.length_m) < 1.0


def test_gpx_route_without_track(tmp_path):
    f = tmp_path / "rte.gpx"
    f.write_text(
        """<?xml version="1.0"?><gpx version="1.1" creator="t" xmlns="http://www.topografix.com/GPX/1/1">
        <rte><name>Plan</name><rtept lat="40.0" lon="-3.0"/><rtept lat="40.01" lon="-3.0"/></rte></gpx>""",
        encoding="utf-8",
    )
    t = read_track(f)
    assert t.name == "Plan" and len(t.points) == 2 and not t.has_time


def test_tcx(tmp_path):
    f = tmp_path / "act.tcx"
    f.write_text(
        """<?xml version="1.0" encoding="UTF-8"?>
<TrainingCenterDatabase xmlns="http://www.garmin.com/xmlschemas/TrainingCenterDatabase/v2">
 <Activities><Activity Sport="Biking"><Lap StartTime="2026-06-01T08:00:00Z"><Track>
  <Trackpoint><Time>2026-06-01T08:00:00Z</Time><Position><LatitudeDegrees>40.0</LatitudeDegrees>
   <LongitudeDegrees>-3.0</LongitudeDegrees></Position><AltitudeMeters>600</AltitudeMeters></Trackpoint>
  <Trackpoint><Time>2026-06-01T08:00:10Z</Time></Trackpoint>
  <Trackpoint><Time>2026-06-01T08:00:20Z</Time><Position><LatitudeDegrees>40.001</LatitudeDegrees>
   <LongitudeDegrees>-3.0</LongitudeDegrees></Position><AltitudeMeters>605</AltitudeMeters></Trackpoint>
 </Track></Lap></Activity></Activities></TrainingCenterDatabase>""",
        encoding="utf-8",
    )
    t = read_track(f)
    assert len(t.points) == 2  # el punto sin posición se ignora
    assert t.points[1].time == datetime(2026, 6, 1, 8, 0, 20, tzinfo=timezone.utc)
    assert t.points[1].ele == 605


def test_unsupported(tmp_path):
    f = tmp_path / "x.kml"
    f.write_text("", encoding="utf-8")
    with pytest.raises(UnsupportedFormat):
        read_track(f)


def test_iter_activity_files(tmp_path):
    (tmp_path / "a.gpx").write_text("", encoding="utf-8")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "b.FIT").write_bytes(b"")
    (tmp_path / "c.txt").write_text("", encoding="utf-8")
    names = sorted(p.name for p in iter_activity_files([tmp_path]))
    assert names == ["a.gpx", "b.FIT"]
