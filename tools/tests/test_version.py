"""La app del Karoo y la herramienta del PC llevan la misma versión (VERSION en la raíz)."""

from pathlib import Path

import sk_kst


def test_version_matches_repository():
    root = Path(__file__).resolve().parents[2]
    assert sk_kst.__version__ == (root / "VERSION").read_text(encoding="utf-8").strip()


def test_update_check(monkeypatch):
    from sk_kst import updates

    updates._cache.update(at=0.0, latest=None)
    r = updates.check("0.5.0", fetch=lambda: "v0.6.0")
    assert r["newer"] and r["latest"] == "0.6.0"
    updates._cache.update(at=0.0, latest=None)
    assert not updates.check("0.5.0", fetch=lambda: "v0.5.0")["newer"]
    updates._cache.update(at=0.0, latest=None)
    off = updates.check("0.5.0", fetch=lambda: None)  # sin conexión
    assert not off["newer"] and off["latest"] is None
    updates._cache.update(at=0.0, latest=None)
    assert not updates.check("0.10.0", fetch=lambda: "v0.9.1")["newer"]  # compara números, no texto
