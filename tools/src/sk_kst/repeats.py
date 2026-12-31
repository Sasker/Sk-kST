"""Repeticiones: varias pasadas por el mismo segmento en una salida, comparadas entre sí y con otros días."""

from __future__ import annotations

from .metrics import HR_MAX, HR_MIN


def trend_pct(times: list[float]) -> float:
    """Cuánto cambia el tiempo de la primera a la última, en % de la media, por la recta que mejor las ajusta:
    una suelta mala no decide. Positivo: te fuiste apagando."""
    n, mean = len(times), sum(times) / len(times)
    mid = (n - 1) / 2
    slope = sum((i - mid) * (t - mean) for i, t in enumerate(times)) / sum((i - mid) ** 2 for i in range(n))
    return round(slope * (n - 1) / mean * 100, 1)


def _clean(items: list[dict]) -> list[dict]:
    """Sin las que tienen una parada; si quedan menos de dos, no hay nada que comparar y van todas."""
    ok = [x for x in items if not x.get("stop_s")]
    return ok if len(ok) >= 2 else items


def compare(efforts: list[dict], hr: list[tuple[float, float]]) -> dict:
    """`efforts`: las pasadas, en orden, {start_s, time_s, stop_s, profile (segundos cada 25 m)}. `hr`: [(segundo, pulso), …] de
    toda la salida."""
    beats = [(s, h) for s, h in hr if h and HR_MIN <= h <= HR_MAX]

    def between(a: float, b: float) -> list[float]:
        return [h for s, h in beats if a <= s <= b]

    reps, means, end = [], [], None
    for e in efforts:
        mine = between(e["start_s"], e["start_s"] + e["time_s"])
        rest = between(end, e["start_s"]) if end is not None else []
        if mine and e in _clean(efforts):
            means.append(sum(mine) / len(mine))
        reps.append({
            "time_s": e["time_s"], "avg_hr": round(sum(mine) / len(mine)) if mine else None, "max_hr": round(max(mine)) if mine else None,
            "stop_s": e.get("stop_s") or 0,
            "rest_s": round(e["start_s"] - end) if end is not None else None,  # lo que tardaste en volver a empezar
            "rest_hr": round(min(rest)) if rest else None,  # hasta dónde bajó el pulso
        })
        end = e["start_s"] + e["time_s"]
    times = [e["time_s"] for e in _clean(efforts)]  # la media y la tendencia, sin las que tienen parada
    best = min(efforts, key=lambda e: e["time_s"])["profile"]
    for r, e in zip(reps, efforts):  # lo que llevas perdido frente a la mejor, cada 25 m
        r["gap"] = [round(a - b, 1) for a, b in zip(e["profile"], best)] if e["profile"] and best else None
    return {"reps": reps, "mean_s": round(sum(times) / len(times), 1), "trend_pct": trend_pct(times),
            "mean_hr": round(sum(means) / len(means)) if means else None}


def other_days(passes: list[dict], activity_id: str) -> list[dict]:
    """Otras salidas en las que repetiste ese segmento, de la más reciente a la más antigua."""
    days: dict[str, list[dict]] = {}
    for p in passes:
        if p.get("activity_id") and p["activity_id"] != activity_id:
            days.setdefault(p["activity_id"], []).append(p)
    out = []
    for act, ps in days.items():
        if len(ps) < 2:
            continue
        good = _clean(ps)
        times, hrs = [p["time_s"] for p in good], [p["avg_hr"] for p in good if p.get("avg_hr")]
        out.append({"activity_id": act, "achieved_at": ps[0]["achieved_at"], "times_s": times, "mean_s": round(sum(times) / len(times), 1),
                    "avg_hr": round(sum(hrs) / len(hrs)) if hrs else None})
    return sorted(out, key=lambda d: d["achieved_at"], reverse=True)
