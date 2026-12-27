"""Entrenamiento, fatiga y frescura a partir de la carga, y rendimiento en los segmentos.

El modelo clásico (CTL, ATL y TSB): el **entrenamiento** (`fitness`) es la carga media de unas 6 semanas y la
**fatiga**, la de la última. Las dos dan más peso a lo reciente. La **frescura** es la diferencia: negativa si
llevas unos días cargando más de lo habitual, positiva si has descansado. Otros programas llaman «forma» a lo
primero, pero solo mide cuánto entrenas. Lo rápido que vas lo dice el **rendimiento**, que es independiente.
"""

from __future__ import annotations

import math
from datetime import date, timedelta
from statistics import median

FITNESS_DAYS, FATIGUE_DAYS = 42, 7
WARM_UP_DAYS = 90  # al principio del historial el modelo aún no sabe lo que habías entrenado antes

# Puntos por hora de una actividad sin pulso cuando no hay otras del mismo tipo que lo tengan.
DEFAULT_PER_HOUR = {"bike": 60, "indoor": 55, "hike": 20, "run": 65, "swim": 50, "strength": 30, "workout": 35, "other": 40}

# Frescura en % de la forma: con poca forma, los mismos puntos de diferencia cansan más.
RECENT_DAYS = 90  # el rendimiento de ahora: las pasadas de los últimos tres meses
STATES = ((-60, "overloaded"), (-20, "loaded"), (15, "balanced"), (45, "fresh"))


def fill_missing(acts: list[dict]) -> list[dict]:
    """Completa la carga de las que no tienen pulso con lo normal en ese tipo de actividad.

    Cada una: {day, sport, hours, load (o None)}. Añade `estimated`."""
    per_hour: dict[tuple[str, str], list[float]] = {}
    for a in acts:
        if a["load"] is not None and a["hours"] > 0.2:
            for key in ((a["sport"], a["day"][:4]), (a["sport"], "")):
                per_hour.setdefault(key, []).append(a["load"] / a["hours"])
    out = []
    for a in acts:
        if a["load"] is not None:
            out.append(a | {"estimated": False})
            continue
        rates = next((r for r in (per_hour.get((a["sport"], a["day"][:4])), per_hour.get((a["sport"], ""))) if r and len(r) >= 5), None)
        rate = median(rates) if rates else DEFAULT_PER_HOUR.get(a["sport"], 40)
        out.append(a | {"load": rate * a["hours"], "estimated": True})
    return out


def series(acts: list[dict], today: date) -> list[dict]:
    """Un punto por día desde la primera actividad: {day, load, fitness, fatigue, form}."""
    if not acts:
        return []
    loads: dict[str, float] = {}
    for a in acts:
        loads[a["day"]] = loads.get(a["day"], 0.0) + a["load"]
    kf, kt = 1 - math.exp(-1 / FITNESS_DAYS), 1 - math.exp(-1 / FATIGUE_DAYS)
    fitness = fatigue = 0.0
    out, d = [], date.fromisoformat(min(loads))
    while d <= max(today, date.fromisoformat(max(loads))):
        day = d.isoformat()
        form = fitness - fatigue  # con la que empezabas el día, antes de salir
        load = loads.get(day, 0.0)
        fitness += (load - fitness) * kf
        fatigue += (load - fatigue) * kt
        out.append({"day": day, "load": round(load), "fitness": round(fitness, 1), "fatigue": round(fatigue, 1), "form": round(form, 1)})
        d += timedelta(days=1)
    return out


def state(form: float, fitness: float) -> str:
    pct = form / max(10.0, fitness) * 100
    return next((name for limit, name in STATES if pct < limit), "idle")


def performance(evolutions: list[dict], today: date) -> tuple[list[dict], dict[str, dict], dict | None]:
    """Rendimiento en tus segmentos: velocidad al mismo pulso, con 100 = tu mediana de siempre en cada uno.

    Junta todos los segmentos, cada uno medido contra sí mismo. Devuelve los trimestres y los años que
    tienen bastantes pasadas para decir algo, y lo de los últimos tres meses frente a tu mejor trimestre."""
    since = (today - timedelta(days=RECENT_DAYS)).isoformat()
    recent: list[float] = []
    quarters: dict[str, list[float]] = {}
    years: dict[str, list[float]] = {}
    for ev in evolutions:
        points = [p for p in ev["points"] if p["same_hr_s"]]
        if len(points) < 5:
            continue
        usual = median(p["same_hr_s"] for p in points)
        for p in points:
            index, at = usual / p["same_hr_s"] * 100, p["achieved_at"]
            years.setdefault(at[:4], []).append(index)
            if at[:10] > since:
                recent.append(index)
            quarters.setdefault(f"{at[:4]}-Q{(int(at[5:7]) + 2) // 3}", []).append(index)
    qs = [{"quarter": q, "index": round(median(v), 1), "passes": len(v)} for q, v in sorted(quarters.items()) if len(v) >= 3]
    now = None
    if len(recent) >= 4:
        top = max((q for q in qs if q["passes"] >= 5), key=lambda q: q["index"], default=None)
        index = median(recent)
        best = max(index, top["index"]) if top else index
        now = {"index": round(index), "passes": len(recent), "best": round(best), "pct": round(index / best * 100),
               "best_quarter": top["quarter"] if top and top["index"] >= index else None}
    return qs, {y: {"index": round(median(v)), "passes": len(v)} for y, v in years.items() if len(v) >= 5}, now


def summary(days: list[dict], acts: list[dict], perf_years: dict[str, dict], perf_now: dict | None = None) -> dict:
    """El estado de hoy y una fila por año."""
    now, month_ago = days[-1], days[max(0, len(days) - 29)]
    # La frescura de hoy, con todo lo hecho hasta ahora (la de `form` es la de antes de salir).
    form = now["fitness"] - now["fatigue"]
    solid = days[WARM_UP_DAYS:] or days
    peak = max(solid, key=lambda d: d["fitness"])
    years = []
    for y in sorted({d["day"][:4] for d in days}):
        ds, rides = [d for d in days if d["day"][:4] == y], [a for a in acts if a["day"][:4] == y]
        top = max(ds, key=lambda d: d["fitness"])
        years.append({"year": y, "activities": len(rides), "hours": round(sum(a["hours"] for a in rides), 1),
                      "load": round(sum(a["load"] for a in rides)), "avg_fitness": round(sum(d["fitness"] for d in ds) / len(ds)),
                      "max_fitness": round(top["fitness"]), "max_day": top["day"], "performance": perf_years.get(y)})
    return {"day": now["day"], "fitness": round(now["fitness"]), "fatigue": round(now["fatigue"]), "form": round(form),
            "state": state(form, now["fitness"]), "fitness_4w": round(now["fitness"] - month_ago["fitness"]),
            "peak": round(peak["fitness"]), "peak_day": peak["day"], "peak_pct": round(now["fitness"] / max(1.0, peak["fitness"]) * 100),
            "performance": perf_now, "years": years}
