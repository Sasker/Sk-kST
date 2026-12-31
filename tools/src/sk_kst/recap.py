"""Qué cambió una salida en cada segmento: PR, Media 6 y su puesto entre todas tus pasadas.

Sale del historial de pasadas comparando lo que había justo antes con lo que hay después, así que vale para
cualquier salida, no solo para la última."""

from __future__ import annotations

from .library import for_average


def _average(passes: list[dict]) -> float | None:
    last = for_average(passes)
    return round(sum(p["time_s"] for p in last) / len(last), 1) if last else None


def recap(passes: list[dict], activity_id: str) -> dict | None:
    """`passes`: las de un segmento, por fecha. None si la salida no pasó por él."""
    mine = [p for p in passes if p.get("activity_id") == activity_id]
    if not mine:
        return None
    before = [p for p in passes if p["achieved_at"] < mine[0]["achieved_at"]]
    after = [p for p in passes if p["achieved_at"] <= mine[-1]["achieved_at"]]
    best = min(p["time_s"] for p in mine)
    pr_before = min((p["time_s"] for p in before), default=None)
    is_pr = pr_before is None or best < pr_before
    return {
        "times_s": [p["time_s"] for p in mine], "stops_s": [p.get("stop_s") or 0 for p in mine],
        "best_stop_s": min(mine, key=lambda p: p["time_s"]).get("stop_s") or 0,
        # Con parada, no entra en la Media 6 (salvo que no haya bastantes sin ella).
        "in_average": any(p.get("activity_id") == activity_id for p in for_average(after)),
        "best_s": best, "first": not before, "is_pr": is_pr, "pr_before_s": pr_before,
        "average_before_s": _average(before), "average_s": _average(after),
        "rank": 1 + sum(p["time_s"] < best for p in before), "total": len(after),
        # La última vez que fuiste igual de rápido o más: «tu mejor tiempo desde…».
        "better_at": None if is_pr else max(p["achieved_at"] for p in before if p["time_s"] <= best),
    }
