"""Lo que cambia una salida en un segmento."""

from sk_kst.recap import recap


def passes(*items):
    return [{"achieved_at": f"2026-01-{d:02d}T10:{m:02d}:00Z", "time_s": s, "activity_id": a} for d, m, s, a in items]


OLD = passes(*[(d, 0, 300 + d, f"a{d}") for d in range(1, 8)])  # 301 a 307 s


def test_new_record_and_average():
    r = recap(OLD + passes((20, 0, 290, "x")), "x")
    assert r["is_pr"] and not r["first"] and r["pr_before_s"] == 301 and r["rank"] == 1 and r["total"] == 8 and r["better_at"] is None
    assert r["average_before_s"] == 304.5  # las 6 últimas de antes: 302 a 307
    assert r["average_s"] == 302.5


def test_repeated_efforts_and_rank():
    r = recap(OLD + passes((20, 0, 303.5, "x"), (20, 20, 310, "x")), "x")
    assert r["times_s"] == [303.5, 310] and r["best_s"] == 303.5
    assert not r["is_pr"] and r["rank"] == 4 and r["total"] == 9
    assert r["better_at"].startswith("2026-01-03")  # la última vez que fue igual de rápido o más


def test_old_ride_does_not_know_the_future():
    r = recap(OLD, "a1")
    assert r["first"] and r["is_pr"] and r["average_before_s"] is None and r["average_s"] == 301 and r["total"] == 1
    assert recap(OLD, "otra") is None and recap([], "x") is None
