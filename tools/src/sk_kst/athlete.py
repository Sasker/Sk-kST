"""Perfil deportivo: peso por periodos y pulso (máximo, umbral y reposo) por años.

    <library>/athlete.json
      {"format": 1, "weights": [{"from": "2017-08", "kg": 80.0}], "hr": {"2021": {"max": 188, "threshold": 168}},
       "zones": "karvonen", "plan": {"improve": true, "days": 2, "place": "any"},
       "goals": {"2027": {"all": {"km": 2500, "gain": 35000}, "bike": {"hours": 150}}}}

Cada peso vale desde su mes hasta el siguiente (el primero, también para lo anterior). El pulso que no se
escribe se estima con las salidas de ese año, así que el perfil funciona sin rellenar nada.
"""

from __future__ import annotations

import json
import re

from .analysis import DEFAULT_METHOD, ZONE_METHODS, hour_power
from .i18n import tr
from .library import Library, _locked, _write_json
from .sports import SPORTS

HR_KEYS = ("max", "threshold", "rest")
GOAL_METRICS = ("km", "gain", "hours", "rides")
DEFAULT_REST = 60
MIN_CLIMBING_RIDES = 4  # salidas con alguna subida larga para estimar el umbral de potencia de un año
MIN_RIDES = 8  # con menos salidas con pulso en un año no se estima: se toma el año más cercano
SUPPORT_BPM = 5  # un máximo vale si otra salida del año llega a menos de esto
LOOK_BACK_YEARS = 2  # el pulso máximo casi no cambia: también vale el de los dos años anteriores
AGE_DROP_BPM = 0.7  # lo que baja de media cada año
_MONTH = re.compile(r"^(19|20)\d\d-(0[1-9]|1[0-2])$")


class AthleteError(ValueError):
    pass


def _top(values: list[float]) -> float | None:
    """El valor más alto que otra salida respalde de cerca. Uno muy por encima de todos los demás
    (204 cuando ninguna otra pasa de 186) es un fallo del sensor."""
    v = sorted(values, reverse=True)
    return next((a for a, b in zip(v, v[1:]) if a - b <= SUPPORT_BPM), None)


class Athlete:
    def __init__(self, library: Library) -> None:
        self.path = library.root / "athlete.json"

    @_locked
    def load(self) -> dict:
        doc = json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else {}
        return {"format": 1, "weights": doc.get("weights", []), "hr": doc.get("hr", {}),
                "zones": doc.get("zones", DEFAULT_METHOD), "plan": doc.get("plan", {}), "goals": doc.get("goals", {})}

    @_locked
    def save(self, weights: list[dict], hr: dict[str, dict], zones: str | None = None) -> dict:
        zones = zones or self.load()["zones"]
        if zones not in ZONE_METHODS:
            raise AthleteError(tr(f"Método de zonas desconocido: {zones}", f"Unknown zone method: {zones}"))
        doc = self.load() | {"weights": _check_weights(weights), "hr": _check_hr(hr), "zones": zones}  # lo demás no se toca
        _write_json(self.path, doc)
        return doc

    @_locked
    def save_plan(self, plan: dict) -> None:
        """Ajustes de los consejos: {improve, days (None: lo que sueles hacer), place}."""
        _write_json(self.path, self.load() | {"plan": plan})

    @_locked
    def save_goal(self, year: str, sport: str, metric: str, value: float | None) -> dict:
        """Objetivo de un año para un tipo de actividad («all»: todos). None o 0 lo quita. Devuelve todos."""
        if not re.match(r"^20\d\d$", year) or metric not in GOAL_METRICS or (sport != "all" and sport not in SPORTS):
            raise AthleteError(tr("Objetivo no válido", "Invalid goal"))
        doc = self.load()
        goals = doc["goals"]
        mine = goals.setdefault(year, {}).setdefault(sport, {})
        if value:
            mine[metric] = value
        else:
            mine.pop(metric, None)
        doc["goals"] = {y: kept for y, s in sorted(goals.items()) if (kept := {k: m for k, m in s.items() if m})}
        _write_json(self.path, doc)
        return doc["goals"]

    def weight_at(self, day: str) -> float | None:
        """Peso en una fecha ISO («2021-05-30…»)."""
        weights = self.load()["weights"]
        if not weights:
            return None
        valid = [w for w in weights if w["from"] <= day[:7]]
        return (valid[-1] if valid else weights[0])["kg"]


def estimate_hr(activities: list[dict], metrics: dict[str, dict]) -> dict[str, dict]:
    """{año: {max, threshold, rides}} a partir de las salidas con pulso.

    Máximo: el más alto que has mantenido ese año o los dos anteriores (con un pequeño descuento por
    edad). Es un mínimo probado: sin una prueba a tope, el real puede ser algo mayor.
    Umbral: lo mayor entre el mejor pulso sostenido una hora y el 95 % del mejor sostenido 20 minutos."""
    years: dict[str, list[dict]] = {}
    for a in activities:
        m = metrics.get(a["id"])
        if m and m.get("hr_peak"):
            years.setdefault(a["started_at"][:4], []).append(m)
    years = {y: ms for y, ms in years.items() if len(ms) >= MIN_RIDES}
    peaks = {int(y): _top([m["hr_peak"] for m in ms]) for y, ms in years.items()}
    out = {}
    for y, ms in years.items():
        seen = [peaks[int(y) - n] - AGE_DROP_BPM * n for n in range(LOOK_BACK_YEARS + 1) if peaks.get(int(y) - n)]
        b20 = [m["hr_best20"] for m in ms if m.get("hr_best20")]
        b60 = [m["hr_best60"] for m in ms if m.get("hr_best60")]
        thr = max(_top(b60) or 0, 0.95 * (_top(b20) or 0))
        out[y] = {"max": round(max(seen)) if seen else None, "threshold": round(thr) or None, "rides": len(ms)}
    return out


def hr_for_year(year: str, manual: dict[str, dict], estimated: dict[str, dict]) -> dict | None:
    """Pulso que vale en un año: lo escrito a mano y, en lo que falte, lo estimado.

    Un año sin datos suficientes (el que acaba de empezar) usa los del más cercano. El máximo escrito para
    los años anteriores sigue contando, con su descuento por edad: es mejor que lo visto en pocas salidas."""
    def value(y: str, key: str) -> int | None:
        return manual.get(y, {}).get(key) or estimated.get(y, {}).get(key)

    def nearest(key: str) -> int | None:
        ys = [y for y in {*manual, *estimated} if value(y, key)]
        return value(min(ys, key=lambda y: (abs(int(y) - int(year)), y)), key) if ys else None

    out = {k: value(year, k) or nearest(k) for k in ("max", "threshold")}
    if not manual.get(year, {}).get("max") and out["max"]:
        typed = [manual[y]["max"] - AGE_DROP_BPM * (int(year) - int(y)) for y in manual
                 if manual[y].get("max") and 0 < int(year) - int(y) <= LOOK_BACK_YEARS]
        out["max"] = round(max([out["max"], *typed]))
    out["rest"] = nearest("rest") or DEFAULT_REST
    return out if out["max"] and out["threshold"] and out["rest"] < out["threshold"] < out["max"] else None


def estimate_power(activities: list[dict], efforts: dict[str, list[list[float]]]) -> dict[str, float]:
    """{año: W/kg que podrías mantener una hora}, por tus mejores subidas de 8 minutos o más.

    Como en el pulso, el mejor vale si otra salida se le acerca (un 5 %): un error de altitud no decide."""
    years: dict[str, list[float]] = {}
    for a in activities:
        best = max((h for s, w in efforts.get(a["id"], []) if (h := hour_power(w, s))), default=None)
        if best:
            years.setdefault(a["started_at"][:4], []).append(best)
    out = {}
    for y, values in years.items():
        v = sorted(values, reverse=True)
        top = next((a for a, b in zip(v, v[1:]) if b >= 0.95 * a), None)
        if top and len(v) >= MIN_CLIMBING_RIDES:
            out[y] = round(top, 2)
    return out


def power_for_year(year: str, estimated: dict[str, float]) -> float | None:
    return estimated[min(estimated, key=lambda y: (abs(int(y) - int(year)), y))] if estimated else None


def _check_weights(weights: list[dict]) -> list[dict]:
    out: dict[str, float] = {}
    for w in weights:
        month, kg = str(w.get("from", "")), w.get("kg")
        if not _MONTH.match(month):
            raise AthleteError(tr(f"Mes no válido: «{month}» (escribe año y mes, 2021-05)", f"Invalid month: “{month}” (type year and month, 2021-05)"))
        if not isinstance(kg, (int, float)) or not 20 <= kg <= 250:
            raise AthleteError(tr(f"Peso no válido en {month}: entre 20 y 250 kg", f"Invalid weight in {month}: between 20 and 250 kg"))
        if month in out:
            raise AthleteError(tr(f"Hay dos pesos para {month}", f"There are two weights for {month}"))
        out[month] = round(float(kg), 1)
    return [{"from": m, "kg": out[m]} for m in sorted(out)]


def _check_hr(hr: dict[str, dict]) -> dict[str, dict]:
    out = {}
    for year, v in hr.items():
        if not re.match(r"^(19|20)\d\d$", str(year)):
            raise AthleteError(tr(f"Año no válido: {year}", f"Invalid year: {year}"))
        row = {k: int(v[k]) for k in HR_KEYS if v.get(k)}
        if any(not 30 <= n <= 230 for n in row.values()):
            raise AthleteError(tr(f"Pulso no válido en {year}: entre 30 y 230", f"Invalid heart rate in {year}: between 30 and 230"))
        ordered = [row[k] for k in ("rest", "threshold", "max") if k in row]
        if ordered != sorted(set(ordered)):
            raise AthleteError(tr(f"En {year}, el reposo debe ser menor que el umbral, y el umbral menor que el máximo",
                                  f"In {year}, resting must be below threshold, and threshold below maximum"))
        if row:
            out[str(year)] = row
    return dict(sorted(out.items()))
