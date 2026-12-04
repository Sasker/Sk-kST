"""¿Hay una versión nueva de Sk-kST? Consulta la última release de GitHub (sin datos personales)."""

from __future__ import annotations

import json
import time
import urllib.request

from . import __version__

RELEASES_API = "https://api.github.com/repos/Sasker/Sk-kST/releases/latest"
RELEASES_PAGE = "https://github.com/Sasker/Sk-kST/releases/latest"
CACHE_S = 6 * 3600
_cache: dict = {"at": 0.0, "latest": None}


def _parse(v: str) -> tuple[int, ...]:
    try:
        return tuple(int(x) for x in v.lstrip("v").split("-")[0].split("."))
    except ValueError:
        return ()


def fetch_latest(timeout: float = 3.0) -> str | None:
    """Etiqueta de la última release ("v0.5.0"), o None si no hay conexión."""
    req = urllib.request.Request(RELEASES_API, headers={"Accept": "application/vnd.github+json",
                                                        "User-Agent": "sk-kst"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8")).get("tag_name")
    except Exception:  # sin internet o GitHub no responde: simplemente no se avisa
        return None


def check(current: str = __version__, fetch=fetch_latest) -> dict:
    """{"current", "latest", "newer", "url"}. Se consulta como mucho cada 6 horas."""
    now = time.time()
    if _cache["latest"] is None or now - _cache["at"] > CACHE_S:
        latest = fetch()
        if latest:
            _cache.update(at=now, latest=latest)
    latest = _cache["latest"]
    newer = bool(latest) and _parse(latest) > _parse(current)
    return {"current": current, "latest": (latest or "").lstrip("v") or None, "newer": newer, "url": RELEASES_PAGE}
