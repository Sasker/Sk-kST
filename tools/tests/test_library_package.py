import json
from datetime import timedelta

from conftest import ROUTE

from sk_kst.library import RECENT_MAX, Library, media6
from sk_kst.matcher import find_efforts
from sk_kst.package import build_package, read_cell
from sk_kst.segments import build_segment
from sk_kst.synth import DEFAULT_START, make_track
from sk_kst.validate import validate_document, validate_package


def ride(speed: float, day: int):
    """Salida sintética por la ruta de los tests, cada una en un día distinto."""
    return make_track(ROUTE, speed_mps=speed, start_time=DEFAULT_START + timedelta(days=day))


def test_records_best_time_wins(tmp_path, segment):
    lib = Library(tmp_path / "lib")
    lib.save_segment(segment, {"source": "test"})
    by_id = {segment["id"]: segment}

    assert len(lib.apply_efforts(find_efforts(ride(8.0, 0), segment), by_id).new_records) == 1
    assert lib.apply_efforts(find_efforts(ride(6.0, 1), segment), by_id).new_records == []
    assert len(lib.apply_efforts(find_efforts(ride(10.0, 2), segment), by_id).new_records) == 1
    rec = lib.records()[segment["id"]]
    assert abs(rec["time_s"] - 200.0) < 1.0
    assert len(rec["recent"]) == 3  # las tres pasadas cuentan para Media 6, no solo las mejores


def test_record_ignored_for_other_version(tmp_path, segment):
    lib = Library(tmp_path / "lib")
    lib.save_segment({**segment, "version": 2}, {"source": "test"})
    efforts = find_efforts(ride(8.0, 0), segment)  # versión 1
    res = lib.apply_efforts(efforts, {segment["id"]: {**segment, "version": 2}})
    assert res.new_records == [] and res.added == 0


def test_recent_keeps_last_six_chronological_not_best(tmp_path, segment):
    lib = Library(tmp_path / "lib")
    by_id = {segment["id"]: segment}
    # 8 pasadas: las dos primeras (días 0 y 1) son las más RÁPIDAS; el resto, más lentas.
    speeds = [11.0, 10.5, 8.0, 7.5, 7.0, 8.5, 9.0, 7.8]
    efforts = [e for day, v in enumerate(speeds) for e in find_efforts(ride(v, day), segment)]
    # Llegan desordenadas (como al escanear carpetas): el resultado depende solo de las fechas.
    res = lib.apply_efforts(list(reversed(efforts)), by_id)
    assert res.added == 8
    rec = lib.records()[segment["id"]]
    assert len(rec["recent"]) == RECENT_MAX
    dates = [p["achieved_at"] for p in rec["recent"]]
    assert dates == sorted(dates) and dates[0].startswith("2026-06-03")  # salen los días 0 y 1
    assert abs(rec["time_s"] - 2000 / 11.0) < 1.0  # el PR sigue siendo el del día 0
    m = media6(rec)
    expected = sum(2000 / v for v in speeds[2:]) / 6
    assert m["count"] == 6 and abs(m["time_s"] - expected) < 1.0
    # Perfil medio punto a punto: en la mitad del segmento (1000 m) ≈ media de 1000/v.
    mid = m["time_profile"]["t"][40]
    assert abs(mid - sum(1000 / v for v in speeds[2:]) / 6) < 1.0
    assert validate_document("records", {"format": 1, "records": lib.records()}) == []


def test_rescanning_does_not_duplicate(tmp_path, segment):
    lib = Library(tmp_path / "lib")
    by_id = {segment["id"]: segment}
    efforts = find_efforts(ride(8.0, 0), segment)
    assert lib.apply_efforts(efforts, by_id).added == 1
    assert lib.apply_efforts(efforts, by_id).added == 0
    assert len(lib.records()[segment["id"]]["recent"]) == 1


def test_legacy_record_without_recent_counts_as_first_pass(tmp_path, segment):
    lib = Library(tmp_path / "lib")
    by_id = {segment["id"]: segment}
    lib.apply_efforts(find_efforts(ride(8.0, 0), segment), by_id)
    recs = lib.records()
    del recs[segment["id"]]["recent"]  # como un records.json anterior a Media 6
    lib._save_records(recs)
    lib.apply_efforts(find_efforts(ride(9.0, 1), segment), by_id)
    assert media6(lib.records()[segment["id"]])["count"] == 2


def test_new_version_restarts_history(tmp_path, segment):
    lib = Library(tmp_path / "lib")
    lib.apply_efforts(find_efforts(ride(8.0, 0), segment), {segment["id"]: segment})
    v2 = {**segment, "version": 2}
    lib.apply_efforts([e for e in find_efforts(ride(9.0, 1), v2)], {segment["id"]: v2})
    rec = lib.records()[segment["id"]]
    assert rec["segment_version"] == 2 and len(rec["recent"]) == 1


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
