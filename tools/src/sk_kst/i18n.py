"""Idioma de los mensajes: español o inglés.

Un solo idioma para todo el proceso (es una herramienta de un usuario): la línea de comandos usa el
del sistema y la web el que elige la página (cabecera X-Lang en cada petición). En el código,
``tr("español", "English")``.
"""

from __future__ import annotations

import locale
import os

_lang: str | None = None


def normalize(code: str | None) -> str:
    """"es", "es_ES.UTF-8", "es-ES" → "es"; cualquier otro idioma → "en"."""
    return "es" if (code or "").strip().lower().startswith("es") else "en"


def detect() -> str:
    """El idioma del sistema (variables LANGUAGE / LC_ALL / LC_MESSAGES / LANG; si no, el de Windows)."""
    for var in ("SK_KST_LANG", "LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
        value = os.environ.get(var)
        if value and value not in ("C", "POSIX"):
            return normalize(value)
    try:
        code = locale.getlocale()[0] or ""
    except ValueError:
        code = ""
    # En Windows getlocale() da nombres como "Spanish_Spain".
    return "es" if normalize(code) == "es" or code.lower().startswith("spanish") else "en"


def lang() -> str:
    global _lang
    if _lang is None:
        _lang = detect()
    return _lang


def set_lang(code: str | None) -> None:
    global _lang
    _lang = normalize(code)


def tr(es: str, en: str) -> str:
    return en if lang() == "en" else es
