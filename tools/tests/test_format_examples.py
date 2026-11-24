"""Los ejemplos de shared/format/examples deben cumplir los esquemas (contrato PC ↔ Karoo)."""

import json

import pytest

from sk_kst.validate import SCHEMAS_DIR, validate_document

EXAMPLES = sorted((SCHEMAS_DIR.parent / "examples").glob("*.json"))


@pytest.mark.parametrize("path", EXAMPLES, ids=lambda p: p.name)
def test_example_is_valid(path):
    kind = path.name.split(".")[0]
    assert validate_document(kind, json.loads(path.read_text(encoding="utf-8"))) == []


def test_there_are_examples():
    assert len(EXAMPLES) >= 5
