"""Intercambio con el Karoo: lectura de las pasadas que escribe la extensión (sin dispositivo)."""

import json
from datetime import timezone

from conftest import ROUTE

from sk_kst.karoo import effort_from_json
from sk_kst.library import Library, media6
from sk_kst.matcher import find_efforts
from sk_kst.synth import make_track
from sk_kst.validate import validate_document

# Formato exacto que escribe EffortLog en Kotlin (snake_case, segundos enteros en la fecha).
KAROO_EFFORT = {
    "format": 1, "segment_id": "0123456789ab", "segment_version": 1, "started_at": "2026-07-01T08:01:02Z",
    "status": "completed", "elapsed_s": 230.5,
    "time_profile": {"step_m": 25.0, "t": [0.0] + [230.5 * k / 80 for k in range(1, 81)]},
}


def test_karoo_effort_matches_schema():
    assert validate_document("effort", KAROO_EFFORT) == []
    aborted = {**KAROO_EFFORT, "status": "aborted", "abort_reason": "off_course"}
    del aborted["time_profile"]
    assert validate_document("effort", aborted) == []


def test_effort_from_json():
    e = effort_from_json(json.loads(json.dumps(KAROO_EFFORT)))
    assert e.started_at.tzinfo == timezone.utc and e.started_at.hour == 8 and e.started_at.second == 2
    assert e.source == "karoo" and e.status == "completed" and len(e.time_profile) == 81


def test_karoo_pass_joins_media6(tmp_path, segment):
    lib = Library(tmp_path / "lib")
    lib.save_segment(segment, {"source": "test"})
    by_id = {segment["id"]: segment}
    lib.apply_efforts(find_efforts(make_track(ROUTE, 8.0), segment), by_id)  # PR 250 s (PC)
    res = lib.apply_efforts([effort_from_json(KAROO_EFFORT)], by_id)
    assert res.added == 1 and len(res.new_records) == 1
    rec = lib.records()[segment["id"]]
    assert rec["source"] == "karoo" and media6(rec)["count"] == 2
