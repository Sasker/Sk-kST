import json

from conftest import ROUTE

from sk_kst.library import Library
from sk_kst.matcher import find_efforts
from sk_kst.package import build_package, read_cell
from sk_kst.segments import build_segment
from sk_kst.synth import make_track
from sk_kst.validate import validate_package


def test_records_best_time_wins(tmp_path, segment):
    lib = Library(tmp_path / "lib")
    lib.save_segment(segment, {"source": "test"})
    by_id = {segment["id"]: segment}

    slow = find_efforts(make_track(ROUTE, speed_mps=8.0), segment)
    assert len(lib.apply_efforts(slow, by_id)) == 1
    slower = find_efforts(make_track(ROUTE, speed_mps=6.0), segment)
    assert lib.apply_efforts(slower, by_id) == []
    faster = find_efforts(make_track(ROUTE, speed_mps=10.0), segment)
    assert len(lib.apply_efforts(faster, by_id)) == 1
    assert abs(lib.records()[segment["id"]]["time_s"] - 200.0) < 1.0


def test_record_ignored_for_other_version(tmp_path, segment):
    lib = Library(tmp_path / "lib")
    lib.save_segment({**segment, "version": 2}, {"source": "test"})
    efforts = find_efforts(make_track(ROUTE, speed_mps=8.0), segment)  # versión 1
    assert lib.apply_efforts(efforts, {segment["id"]: {**segment, "version": 2}}) == []


def test_package_build_and_validate(tmp_path, route_track, segment):
    lib = Library(tmp_path / "lib")
    lib.save_segment(segment, {"source": "test"})
    # Un segundo segmento lejos (otra celda).
    far = make_track([(0, 0), (2000, 0)], origin=(43.0, -8.0))
    lib.save_segment(build_segment(far, 100, 1500, "Lejano"), {"source": "test"})
    lib.apply_efforts(find_efforts(route_track, segment), {segment["id"]: segment})

    out = tmp_path / "pkg"
    index = build_package(lib, out)
    assert index["segment_count"] == 2 and len(index["cells"]) == 2
    assert validate_package(out) == []

    cell = read_cell(out / "cells" / f"{segment['cell']}.json.gz")
    assert cell["segments"][0]["id"] == segment["id"]
    records = json.loads((out / "records.json").read_text(encoding="utf-8"))
    assert segment["id"] in records["records"]

    # Paquete determinista: regenerar sin cambios produce las mismas celdas.
    again = build_package(lib, out)
    assert again["cells"] == index["cells"]
