"""Validación de un paquete contra los JSON Schema de shared/format (requiere `jsonschema`)."""

from __future__ import annotations

import json
from pathlib import Path

from .package import read_cell

SCHEMAS_DIR = Path(__file__).resolve().parents[3] / "shared" / "format" / "schemas"


def _validators():
    from jsonschema import Draft202012Validator
    from referencing import Registry, Resource

    schemas = {p.name: json.loads(p.read_text(encoding="utf-8")) for p in SCHEMAS_DIR.glob("*.schema.json")}
    registry = Registry().with_resources(
        (s["$id"], Resource.from_contents(s)) for s in schemas.values()
    )
    return {
        name.split(".")[0]: Draft202012Validator(schema, registry=registry)
        for name, schema in schemas.items()
    }


def validate_document(kind: str, data: dict) -> list[str]:
    """kind ∈ {index, cell, records, effort}. Devuelve la lista de errores (vacía si es válido)."""
    v = _validators()[kind]
    return [f"{'/'.join(map(str, e.absolute_path)) or '<raíz>'}: {e.message}" for e in v.iter_errors(data)]


def validate_package(pkg: Path) -> list[str]:
    errors: list[str] = []
    index = json.loads((pkg / "index.json").read_text(encoding="utf-8"))
    errors += [f"index.json · {e}" for e in validate_document("index", index)]
    records = json.loads((pkg / "records.json").read_text(encoding="utf-8"))
    errors += [f"records.json · {e}" for e in validate_document("records", records)]

    import hashlib

    for cell, meta in index.get("cells", {}).items():
        path = pkg / "cells" / f"{cell}.json.gz"
        if not path.exists():
            errors.append(f"falta {path.name}")
            continue
        if hashlib.sha256(path.read_bytes()).hexdigest() != meta["sha256"]:
            errors.append(f"{path.name}: sha256 no coincide con index.json")
        data = read_cell(path)
        errors += [f"{path.name} · {e}" for e in validate_document("cell", data)]
        if len(data.get("segments", [])) != meta["count"]:
            errors.append(f"{path.name}: count no coincide con index.json")
        for s in data.get("segments", []):
            if s.get("cell") != cell:
                errors.append(f"{path.name}: el segmento {s.get('id')} declara la celda {s.get('cell')}")
    return errors
