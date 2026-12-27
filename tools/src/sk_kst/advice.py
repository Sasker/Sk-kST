"""Consejos para aprovechar los días que puedes salir. No es un plan cerrado ni sustituye a un entrenador.

Reglas sencillas y a la vista, a partir de lo que has hecho:

- Una salida **libre** por semana (la de siempre, con quien quieras) y las demás, **distintas**: suave si
  empiezas la semana cargado o vuelves de un parón; de series si estás descansado.
- **Una sola cosa** que mejorar cada vez, la primera que falle en este orden: descansar, constancia, que la
  segunda salida no sea otra vez fuerte, algo de intensidad y, si todo va bien, un poco más de tiempo.

Devuelve códigos y números; las frases las pone la web en su idioma.
"""

from __future__ import annotations

import math
from datetime import date, timedelta
from statistics import median

from .fitness import FATIGUE_DAYS, FITNESS_DAYS, state

RIDES = {"bike", "indoor"}
SOFT, STRONG = {"recovery", "easy", "endurance"}, {"tempo", "hard"}
PLACES = ("any", "flat", "hills")  # dónde sueles salir los días que no son la salida libre
MAX_DAYS = 5
WEEKS = 12  # semanas completas que se miran
MIDWEEK_DAYS = 2
SERIES_MAX_H = 1.5
BREAK_DAYS = 14  # tantos días sin salir es un parón: se vuelve suave
EASY_TOP, SERIES, TEMPO = 0.70, (0.80, 0.90), (0.75, 0.82)  # partes de la reserva de pulso (Karvonen)


def _monday(d: date) -> date:
    return d - timedelta(days=d.weekday())


def _bpm(hr: dict, share: float) -> int:
    return round(hr["rest"] + share * (hr["max"] - hr["rest"]))


def usual_days(rides: list[dict], today: date) -> int:
    """Días que sueles salir en las semanas en que sales: el valor inicial del ajuste."""
    counts = [n for n in _per_week(rides, today) if n]
    return max(1, min(MAX_DAYS, round(median(counts)))) if counts else 1


def _per_week(rides: list[dict], today: date) -> list[int]:
    """Salidas de cada una de las últimas semanas completas, de la más antigua a la más reciente."""
    first = _monday(today) - timedelta(weeks=WEEKS)
    out = [0] * WEEKS
    for r in rides:
        n = (_monday(date.fromisoformat(r["day"])) - first).days // 7
        if 0 <= n < WEEKS:
            out[n] += 1
    return out


def _others(rides: list[dict]) -> list[dict]:
    """Las salidas que no son la más exigente de su semana: las que podrían ser distintas."""
    weeks: dict[date, list[dict]] = {}
    for r in rides:
        weeks.setdefault(_monday(date.fromisoformat(r["day"])), []).append(r)
    return [r for w in weeks.values() for r in sorted(w, key=lambda r: -r["load"])[1:]]


def _focus(rides: list[dict], weeks: list[int], days: int, now_state: str) -> dict:
    """Lo único que merece la pena cambiar ahora, con el dato que lo dice."""
    if now_state == "overloaded":
        return {"key": "rest"}
    empty, per_week = weeks.count(0), sum(weeks) / WEEKS
    if empty >= 3:
        return {"key": "blank_weeks", "empty": empty, "weeks": WEEKS}
    if per_week < days - 0.4:
        return {"key": "consistency", "per_week": round(per_week, 1), "days": days}
    others = [r for r in _others(rides) if r["style"]]
    strong = sum(r["style"] in STRONG for r in others)
    if len(others) >= 3 and strong / len(others) >= 0.6:
        return {"key": "second_too_hard", "strong": strong, "others": len(others)}
    zones = [sum(r["zones_s"][i] for r in rides if r["zones_s"]) for i in range(3)]
    if sum(zones) and zones[2] / sum(zones) < 0.10:
        return {"key": "add_intensity", "hard_pct": round(zones[2] / sum(zones) * 100)}
    return {"key": "more_time", "hours": round(median(r["hours"] for r in rides), 1)} if rides else {"key": "start"}


def _easy(hr: dict, back: bool = False) -> dict:
    return {"kind": "easy", "top": _bpm(hr, EASY_TOP) - 1, "minutes": [45, 60] if back else [60, 90]}


def _sessions(days: int, tired: bool, back: bool, hr: dict) -> list[dict]:
    """Lo que tocaría esta semana. `options`: distintas maneras de hacer la misma sesión."""
    easy = _easy(hr, back)
    series = {"kind": "series", "options": [
        {"reps": 4, "minutes": 4, "rest": 3, "from": _bpm(hr, SERIES[0]), "to": _bpm(hr, SERIES[1]) - 1},
        {"reps": 3, "minutes": 10, "rest": 5, "from": _bpm(hr, TEMPO[0]), "to": _bpm(hr, TEMPO[1])}]}
    if back:
        return [easy] + [{"kind": "free", "gentle": True}] * (days > 1) + [easy] * max(0, min(days, 4) - 2)
    free = {"kind": "free", "gentle": tired}
    return [free, *([] if days == 1 else [easy if tired else series] if days == 2 else [easy, easy if tired else series]),
            *([easy] if days >= 4 else [])]


def _tick(sessions: list[dict], done: list[dict]) -> tuple[list[dict], list[dict]]:
    """Casa lo que ya has hecho esta semana con lo propuesto. Devuelve las sesiones y las salidas de más."""
    out, extra = [dict(s, done=None) for s in sessions], []
    for r in sorted(done, key=lambda r: -r["load"]):
        # Una salida larga y fuerte no es una sesión de series, aunque canse lo mismo.
        order = ("easy", "free") if r["style"] in SOFT else ("free", "series") if r["hours"] <= SERIES_MAX_H else ("free",)
        slot = next((s for k in order for s in out if s["kind"] == k and not s["done"]), None)
        if slot:
            slot["done"] = {"id": r["id"], "day": r["day"], "name": r["name"]}
        else:
            extra.append({"id": r["id"], "day": r["day"], "name": r["name"], "strong": r["style"] in STRONG})
    return out, extra


def advice(rows: list[dict], days_series: list[dict], hr: dict | None, plan: dict, today: date) -> dict | None:
    """`rows`: actividades con su carga (fitness.fill_missing); `days_series`: fitness.series; `plan`: ajustes."""
    rides = sorted((r for r in rows if r["sport"] in RIDES and r["day"] <= today.isoformat()), key=lambda r: r["day"])
    if hr is None or not rides or not days_series:
        return None
    settings = {"improve": plan.get("improve", True), "days": plan.get("days") or usual_days(rides, today),
                "days_auto": not plan.get("days"), "place": plan.get("place", "any")}
    if not settings["improve"]:
        return {"settings": settings}
    monday, first = _monday(today), _monday(today) - timedelta(weeks=WEEKS)
    # Cómo estarías a mitad de semana tras dos días de descanso: el lunes, la salida del fin de semana
    # siempre pesa, y la segunda salida suele ser más adelante.
    sunday = next((d for d in reversed(days_series) if d["day"] < monday.isoformat()), days_series[0])
    fitness = sunday["fitness"] * math.exp(-MIDWEEK_DAYS / FITNESS_DAYS)
    midweek = state(fitness - sunday["fatigue"] * math.exp(-MIDWEEK_DAYS / FATIGUE_DAYS), fitness)
    before = [r for r in rides if r["day"] < monday.isoformat()]
    back = not before or (monday - date.fromisoformat(before[-1]["day"])).days >= BREAK_DAYS
    last = days_series[-1]
    now_state = state(last["fitness"] - last["fatigue"], last["fitness"])
    tired = midweek in ("loaded", "overloaded")

    recent = [r for r in before if r["day"] >= first.isoformat()]
    weeks = _per_week(rides, today)
    done = [r for r in rides if r["day"] >= monday.isoformat()]
    sessions, extra = _tick(_sessions(settings["days"], tired, back, hr), done)
    if now_state == "overloaded" and not back:  # lo hecho queda hecho; lo que falte, suave
        tired = True
        sessions = [s if s["done"] or s["kind"] == "easy" else dict(_easy(hr), done=None) if s["kind"] == "series"
                    else s | {"gentle": True} for s in sessions]
    zones = [sum(r["zones_s"][i] for r in recent if r["zones_s"]) for i in range(3)]
    return {
        "settings": settings, "week": monday.isoformat(), "reason": "back" if back else "tired" if tired else "fresh",
        "sessions": sessions, "extra": extra, "complete": len(done) >= settings["days"], "focus": _focus(recent, weeks, settings["days"], now_state),
        "habits": {"weeks": weeks, "last4": round(sum(weeks[-4:]) / 4, 1), "before": round(sum(weeks[:-4]) / (WEEKS - 4), 1),
                   "zones": [round(z / sum(zones) * 100) for z in zones] if sum(zones) else None},
    }
