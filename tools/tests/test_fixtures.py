"""Las fixtures de paridad deben estar al día con matcher.py (el módulo Kotlin las usa como referencia)."""

import json

from sk_kst.fixtures import FIXTURES_DIR, build_fixture, scenarios


def test_fixtures_up_to_date():
    for name, desc, seg, track in scenarios():
        path = FIXTURES_DIR / f"{name}.json"
        assert path.exists(), f"Falta {path.name}: ejecuta `python -m sk_kst.fixtures`"
        stored = json.loads(path.read_text(encoding="utf-8"))
        fresh = json.loads(json.dumps(build_fixture(name, desc, seg, track)))
        assert stored == fresh, f"{path.name} desactualizada: ejecuta `python -m sk_kst.fixtures`"
