"""Evolución en un segmento: ¿subes más rápido con el mismo pulso?

El tiempo solo dice lo fuerte que fuiste ese día. Para comparar tu forma, cada tiempo se pasa a un pulso
de referencia, suponiendo que lo que rindes crece en proporción a lo que el pulso pasa del de reposo:

    tiempo a 160 ppm = tiempo · (pulso medio - reposo) / (160 - reposo)

Una pasada suelta engaña (calor, cansancio): lo que vale es la mediana de muchas. Las que tienen una parada no
cuentan: ni restándola serían comparables, porque se sale descansado y con el pulso bajo.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from statistics import median
from typing import Callable

from .analysis import CLEAN_CLIMB

MIN_RESERVE = 0.55  # por debajo de este esfuerzo (paseo) la proporción deja de valer
RECENT_DAYS = 365
MIN_PASSES = 4  # en cada periodo, para comparar: con menos, un mal día decide
MIN_YEAR = 3  # para que un año pueda ser el mejor
SAME_PCT = 3.0  # menos diferencia que esto es «igual»


def _day(p: dict) -> datetime:
    return datetime.strptime(p["achieved_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def _med(values: list[float]) -> float | None:
    return median(values) if values else None


def _round(values: list[float], digits: int | None = None) -> float | None:
    return round(median(values), digits) if values else None


def evolution(passes: list[dict], segment: dict, hr_of_year: Callable[[str], dict | None],
              weight_at: Callable[[str], float | None]) -> dict | None:
    """Por pasada y por año. None si ninguna pasada tiene pulso."""
    with_hr = [p for p in passes if p.get("avg_hr")]
    if not with_hr:
        return None
    last = _day(passes[-1])
    recent = [p["avg_hr"] for p in with_hr if last - _day(p) <= timedelta(days=RECENT_DAYS)]
    ref = round(median(recent or [p["avg_hr"] for p in with_hr]) / 5) * 5  # tu pulso habitual aquí

    elev, length = segment["profile"]["elev"], segment["length_m"]
    net, gain = elev[-1] - elev[0], segment["elev_gain_m"]
    grade = net / length * 100 if length else 0
    climb = grade >= 4 and net >= CLEAN_CLIMB * gain  # solo en subidas limpias se estiman vatios

    points = []
    for p in passes:
        year = p["achieved_at"][:4]
        hr, bpm = hr_of_year(year), p.get("avg_hr")
        same = None
        stop = p.get("stop_s") or 0
        if hr and bpm and not stop and (bpm - hr["rest"]) / (hr["max"] - hr["rest"]) >= MIN_RESERVE:
            same = p["time_s"] * (bpm - hr["rest"]) / (ref - hr["rest"])
        wkg = gain / p["time_s"] * 3600 / (200 + 10 * grade) if climb and not stop and p["time_s"] >= 180 else None
        kg = weight_at(p["achieved_at"])
        points.append({"achieved_at": p["achieved_at"], "time_s": p["time_s"], "avg_hr": bpm, "stop_s": stop,
                       "same_hr_s": round(same, 1) if same else None, "activity_id": p.get("activity_id"),
                       "w_kg": round(wkg, 2) if wkg else None, "watts": round(wkg * kg) if wkg and kg else None})

    years = []
    for y in sorted({q["achieved_at"][:4] for q in points}):
        qs = [q for q in points if q["achieved_at"][:4] == y]
        same = [q["same_hr_s"] for q in qs if q["same_hr_s"]]
        years.append({
            "year": y, "passes": len(qs), "best_s": min(q["time_s"] for q in qs), "median_s": median(q["time_s"] for q in qs),
            "avg_hr": _round([q["avg_hr"] for q in qs if q["avg_hr"]]), "same_hr_s": _med(same), "with_hr": len(same),
            "w_kg": _round([q["w_kg"] for q in qs if q["w_kg"]], 1), "watts": _round([q["watts"] for q in qs if q["watts"]]),
        })
    return {"ref_hr": ref, "points": points, "years": years, "change": _change(points, years, last)}


def _change(points: list[dict], years: list[dict], last: datetime) -> dict | None:
    """Los últimos 12 meses frente a los 12 anteriores, y tu mejor año. Con pocas pasadas, None."""
    def between(a: int, b: int) -> list[float]:
        return [q["same_hr_s"] for q in points if q["same_hr_s"] and a <= (last - _day(q)).days < b]

    now, before = between(0, RECENT_DAYS), between(RECENT_DAYS, 2 * RECENT_DAYS)
    if len(now) < MIN_YEAR:
        return None
    now_s = median(now)
    out: dict = {"now_s": now_s, "now_passes": len(now), "before_s": None, "pct": None, "trend": None}
    if min(len(now), len(before)) >= MIN_PASSES:
        pct = (median(before) - now_s) / median(before) * 100  # positivo: ahora más rápido
        out |= {"before_s": median(before), "before_passes": len(before), "pct": round(pct, 1),
                "trend": "same" if abs(pct) < SAME_PCT else "better" if pct > 0 else "worse"}
    solid = [y for y in years if y["same_hr_s"] and y["with_hr"] >= MIN_YEAR]
    if solid:
        top = min(solid, key=lambda y: y["same_hr_s"])
        out |= {"best_year": top["year"], "best_s": top["same_hr_s"]}
    return out
