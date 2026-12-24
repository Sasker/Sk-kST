"""Tipo de cada actividad: lo que dice el fichero o, si no dice nada útil, lo que se deduce de él.

El usuario puede cambiarlo a mano (`sport` en index.json); el detectado se guarda aparte (`sport_auto`),
así que una detección mejor no pisa nunca lo que haya elegido.
"""

from __future__ import annotations

import re

BIKE, INDOOR, HIKE, RUN, SWIM, STRENGTH, WORKOUT, OTHER = SPORTS = (
    "bike", "indoor", "hike", "run", "swim", "strength", "workout", "other")

# Solo se buscan pasadas por los segmentos en estas: una caminata por una subida no es una pasada.
SEGMENT_SPORTS = {BIKE, OTHER}

WALK_KMH = 6.5  # media en movimiento por debajo de la cual una actividad sin tipo se toma por caminata

# Lo más concreto primero: un FIT «training/strength_training» son pesas, no un entrenamiento cualquiera.
_RULES: list[tuple[str, str]] = [
    (r"strength|weight|pesas|gimnasio|musculaci", STRENGTH),
    (r"virtual|indoor|spin|rodillo|trainer", INDOOR),
    (r"walk|hik|trek|mountaineer|caminata|senderis|paseo a pie", HIKE),
    (r"run|carrera|jog", RUN),
    (r"swim|natac", SWIM),
    (r"cycl|bik|ride|ciclismo|bici|mtb|btt", BIKE),
    (r"workout|training|fitness|yoga|pilates|tennis|tenis|padel|elliptical|rowing|entrenamiento", WORKOUT),
]


def _match(text: str | None) -> str | None:
    text = (text or "").lower()
    return next((sport for pattern, sport in _RULES if re.search(pattern, text)), None)


def detect(declared: str | None, gps: bool, distance_m: float = 0.0, moving_s: float = 0.0) -> str:
    """`declared`: el deporte que trae el fichero («Biking», «cycling/generic», «walk»…)."""
    sport = _match(declared)
    if sport == BIKE and not gps:
        return INDOOR  # bici sin GPS: rodillo o spinning
    if sport:
        return sport
    if not gps:
        return WORKOUT
    if moving_s > 0 and distance_m / moving_s * 3.6 < WALK_KMH:
        return HIKE
    return BIKE  # la herramienta es de bici: un GPX sin tipo casi siempre lo es


def sport_of(act: dict) -> str:
    """El tipo que vale: el elegido a mano o, si no hay, el detectado."""
    return act.get("sport") or act.get("sport_auto") or BIKE
