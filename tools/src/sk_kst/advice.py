"""Consejos para aprovechar los días que puedes salir. No es un plan cerrado ni sustituye a un entrenador.

Reglas sencillas y a la vista, a partir de lo que has hecho:

- Una salida **libre** por semana (la de siempre, con quien quieras) y las demás, **distintas**. La segunda, de
  series si descansando desde el domingo llegas fresco al jueves o antes (y dice desde qué día); si no, o si
  vuelves de un parón, suave. La otra manera queda siempre a mano: decides tú.
- Las series son flexibles: unos 20 minutos de esfuerzo en repeticiones de 4 a 8, a ser posible en uno de tus
  segmentos, y el resto de la salida suave.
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
SERIES_BY = 3  # último día de la semana (jueves) al que vale la pena esperar para llegar fresco
SERIES_TOTAL_S = 20 * 60  # esfuerzo total que se busca
CLIMB_S, CLIMB_GRADE = (210, 540), 3.5  # subidas que sirven: de 3,5 a 9 minutos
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


def _series(hr: dict, climbs: list[dict], ready: str | None) -> dict:
    return {"kind": "series", "from": _bpm(hr, SERIES[0]), "to": _bpm(hr, SERIES[1]) - 1, "easy_top": _bpm(hr, EASY_TOP) - 1,
            "long": {"reps": 3, "minutes": 10, "from": _bpm(hr, TEMPO[0]), "to": _bpm(hr, TEMPO[1])},
            "climbs": climbs, "ready": ready}


def climbs_for_series(segments: list[dict]) -> list[dict]:
    """Tus segmentos que sirven para repetir: {id, name, grade, times (tus últimas pasadas)} → repeticiones."""
    out = []
    for s in segments:
        if s["grade"] < CLIMB_GRADE or not s["times"]:
            continue
        secs = median(s["times"])
        if CLIMB_S[0] <= secs <= CLIMB_S[1]:
            out.append({"id": s["id"], "name": s["name"], "seconds": round(secs), "reps": max(3, min(6, round(SERIES_TOTAL_S / secs)))})
    return sorted(out, key=lambda c: abs(c["seconds"] - 330))[:3]


def _sessions(days: int, tired: bool, back: bool, hr: dict, climbs: list[dict], ready: str | None) -> list[dict]:
    """Lo que tocaría esta semana. `alt`: la otra manera de hacer esa salida."""
    easy = _easy(hr, back)
    if back:
        return [easy] + [{"kind": "free", "gentle": True}] * (days > 1) + [easy] * max(0, min(days, 4) - 2)
    series = _series(hr, climbs, ready)
    special = easy | {"alt": series} if tired else series | {"alt": easy}
    free = {"kind": "free", "gentle": tired}
    return [free, *([] if days == 1 else [special] if days == 2 else [easy, special]), *([easy] if days >= 4 else [])]


def _tick(sessions: list[dict], done: list[dict]) -> tuple[list[dict], list[dict]]:
    """Casa lo que ya has hecho esta semana con lo propuesto. Devuelve las sesiones y las salidas de más."""
    out, extra = [dict(s, done=None) for s in sessions], []

    def slot_for(r: dict) -> dict | None:
        kind = "series" if r.get("intervals") else "easy" if r["style"] in SOFT else "free"
        free = [s for s in out if not s["done"]]
        return next((s for s in free if s["kind"] == kind), None) or \
            next((s for s in free if s.get("alt", {}).get("kind") == kind), None) or \
            next((s for s in free if s["kind"] == "free"), None)

    for r in sorted(done, key=lambda r: (not r.get("intervals"), -r["load"])):
        slot, info = slot_for(r), {"id": r["id"], "day": r["day"], "name": r["name"], "intervals": r.get("intervals")}
        if slot:
            if r.get("intervals") and slot["kind"] == "easy" or not r.get("intervals") and slot["kind"] == "series":
                alt = slot.pop("alt")  # hiciste la otra manera: la sesión pasa a ser esa
                slot.clear()
                slot.update(alt)
            slot["done"] = info
        else:
            extra.append(info | {"strong": r["style"] in STRONG})
    return out, extra


def _fresh_from(sunday: dict, monday: date) -> date | None:
    """Primer día de la semana en que estarías fresco descansando desde el domingo; None si es tarde."""
    for n in range(SERIES_BY + 1):
        fitness = sunday["fitness"] * math.exp(-n / FITNESS_DAYS)
        if state(fitness - sunday["fatigue"] * math.exp(-n / FATIGUE_DAYS), fitness) not in ("loaded", "overloaded"):
            return monday + timedelta(days=n)
    return None


def advice(rows: list[dict], days_series: list[dict], hr: dict | None, plan: dict, today: date,
           segments: list[dict] | None = None) -> dict | None:
    """`rows`: actividades con su carga (fitness.fill_missing) y, si lo fueron, sus `intervals`; `days_series`:
    fitness.series; `plan`: ajustes; `segments`: ver climbs_for_series."""
    rides = sorted((r for r in rows if r["sport"] in RIDES and r["day"] <= today.isoformat()), key=lambda r: r["day"])
    if hr is None or not rides or not days_series:
        return None
    settings = {"improve": plan.get("improve", True), "days": plan.get("days") or usual_days(rides, today),
                "days_auto": not plan.get("days"), "place": plan.get("place", "any")}
    if not settings["improve"]:
        return {"settings": settings}
    monday, first = _monday(today), _monday(today) - timedelta(weeks=WEEKS)
    sunday = next((d for d in reversed(days_series) if d["day"] < monday.isoformat()), days_series[0])
    ready = _fresh_from(sunday, monday)
    before = [r for r in rides if r["day"] < monday.isoformat()]
    back = not before or (monday - date.fromisoformat(before[-1]["day"])).days >= BREAK_DAYS
    last = days_series[-1]
    now_state = state(last["fitness"] - last["fatigue"], last["fitness"])
    tired = ready is None

    recent = [r for r in before if r["day"] >= first.isoformat()]
    weeks = _per_week(rides, today)
    done = [r for r in rides if r["day"] >= monday.isoformat()]
    sessions, extra = _tick(_sessions(settings["days"], tired, back, hr,
                                       climbs_for_series(segments or []) if settings["place"] != "flat" else [],
                                       ready.isoformat() if ready and ready > monday else None), done)
    if now_state == "overloaded" and not back:  # lo hecho queda hecho; lo que falte, suave
        tired = True
        sessions = [s if s["done"] or s["kind"] == "easy" else dict(_easy(hr), done=None, alt={k: v for k, v in s.items() if k not in ("alt", "done")}) if s["kind"] == "series"
                    else s | {"gentle": True} for s in sessions]
    zones = [sum(r["zones_s"][i] for r in recent if r["zones_s"]) for i in range(3)]
    return {
        "settings": settings, "week": monday.isoformat(), "reason": "back" if back else "tired" if tired else "wait" if ready > monday else "fresh",
        "sessions": sessions, "extra": extra, "complete": len(done) >= settings["days"], "focus": _focus(recent, weeks, settings["days"], now_state),
        "habits": {"weeks": weeks, "last4": round(sum(weeks[-4:]) / 4, 1), "before": round(sum(weeks[:-4]) / (WEEKS - 4), 1),
                   "zones": [round(z / sum(zones) * 100) for z in zones] if sum(zones) else None},
    }
