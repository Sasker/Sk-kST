"""Tus récords: lo mejor de siempre y de los últimos 12 meses, por salida, por semana y mes, de pulso y en subidas.

Los últimos 12 meses y no el año en curso: en enero todo sería un récord del año."""

from __future__ import annotations

from datetime import date, timedelta

TOP = 5
MIN_SPEED_KM = 20  # la velocidad media de una vuelta corta no dice nada
HR_MINUTES = (5, 10, 20, 30, 60)
CLIMB_MINUTES = ((3, 8), (8, 20), (20, None))  # la potencia que aguantas depende de cuánto dura la subida


def _item(key: str, entries: list[dict], since: str) -> dict | None:
    """Los mejores, de mayor a menor (a igualdad, el primero que lo hizo), y el mejor desde `since`."""
    ranked = sorted((e for e in entries if e["value"]), key=lambda e: (-e["value"], e["day"]))
    if not ranked:
        return None
    return {"key": key, "top": ranked[:TOP], "recent": next((e for e in ranked if e["day"] > since), None)}


def _ride_entries(rides: list[dict], value) -> list[dict]:
    return [{"value": v, "id": r["id"], "name": r["name"], "day": r["day"]} for r in rides if (v := value(r))]


def _period_entries(rides: list[dict], start_of, field: str) -> list[dict]:
    totals: dict[str, dict] = {}
    for r in rides:
        start = start_of(date.fromisoformat(r["day"])).isoformat()
        e = totals.setdefault(start, {"value": 0, "start": start, "day": r["day"], "rides": 0})
        e["value"] += r[field] or 0
        e["rides"] += 1
        e["day"] = max(e["day"], r["day"])
    return [e | {"value": round(e["value"], 1)} for e in totals.values()]


def monday(d: date) -> date:
    return d - timedelta(days=d.weekday())


def streak(rides: list[dict], today: date) -> dict | None:
    """Semanas seguidas saliendo: la racha más larga y la actual (la semana en curso no la rompe si aún no has salido)."""
    weeks = sorted({monday(date.fromisoformat(r["day"])) for r in rides})
    if not weeks:
        return None
    best, run = (0, weeks[0]), 0
    for i, w in enumerate(weeks):
        run = run + 1 if i and w - weeks[i - 1] == timedelta(days=7) else 1
        if run > best[0]:
            best = (run, w)
    current = run if monday(today) - weeks[-1] <= timedelta(days=7) else 0
    return {"weeks": best[0], "start": (best[1] - timedelta(days=7 * (best[0] - 1))).isoformat(),
            "end": (best[1] + timedelta(days=6)).isoformat(), "current": current}


def bests(rides: list[dict], today: date) -> dict:
    """`rides`: {id, name, day, km, gain, moving_s, speed, difficulty, load, hr: {minutos: ppm}, climbs: [[s, W/kg]]};
    None en lo que no se sepa."""
    since = (today - timedelta(days=365)).isoformat()
    month = lambda d: d.replace(day=1)  # noqa: E731
    groups = [
        ("ride", [(k, _ride_entries(rides, lambda r, k=k: r[k])) for k in ("km", "gain", "moving_s")]
         + [("speed", _ride_entries(rides, lambda r: r["speed"] if (r["km"] or 0) >= MIN_SPEED_KM else None))]
         + [(k, _ride_entries(rides, lambda r, k=k: r[k])) for k in ("difficulty", "load")]),
        ("period", [("week_km", _period_entries(rides, monday, "km")), ("week_gain", _period_entries(rides, monday, "gain")),
                    ("month_km", _period_entries(rides, month, "km")), ("month_gain", _period_entries(rides, month, "gain"))]),
        ("hr", [(f"hr{m}", _ride_entries(rides, lambda r, m=m: r["hr"].get(m))) for m in HR_MINUTES]),
        ("climb", [(f"climb{lo}", _ride_entries(rides, lambda r, lo=lo, hi=hi: max(
            (w for s, w in r["climbs"] if s >= lo * 60 and (hi is None or s < hi * 60)), default=None))) for lo, hi in CLIMB_MINUTES]),
    ]
    out = [{"key": g, "items": [i for k, e in items if (i := _item(k, e, since))]} for g, items in groups]
    return {"groups": [g for g in out if g["items"]], "streak": streak(rides, today)}
