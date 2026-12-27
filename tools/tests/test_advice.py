"""Consejos: qué hacer esta semana y qué mejorar, según el historial."""

from datetime import date, timedelta

from fastapi.testclient import TestClient

from sk_kst.advice import advice, usual_days
from sk_kst.fitness import series
from sk_kst.library import Library

HR = {"max": 185, "threshold": 165, "rest": 53}
MONDAY = date(2026, 9, 28)
TODAY = MONDAY + timedelta(days=3)  # jueves
LOAD = {"easy": 45, "endurance": 100, "tempo": 130, "hard": 160}
ZONES = {"easy": [3600, 0, 0], "endurance": [7000, 1000, 0], "tempo": [3000, 3000, 2000], "hard": [2000, 2500, 3500]}


def ride(day, style="tempo", sport="bike", hours=2.0):
    return {"id": day.isoformat(), "day": day.isoformat(), "name": "x", "sport": sport, "hours": hours, "load": LOAD[style],
            "style": style, "zones_s": ZONES[style], "estimated": False}


def history(*per_week, weeks=range(1, 13)):
    """Las mismas salidas (día de la semana, estilo) en cada una de esas semanas anteriores."""
    return [ride(MONDAY - timedelta(weeks=w) + timedelta(days=d), s) for w in weeks for d, s in per_week]


def run(rides, days=2, today=TODAY, **plan):
    return advice(rides, series(rides, today), HR, {"days": days, **plan}, today)


def kinds(a):
    return [(s["kind"], bool(s["done"])) for s in a["sessions"]]


def test_rested_week_gets_intervals_with_heart_rates():
    a = run(history((5, "tempo")))  # sábado, una por semana
    assert a["reason"] == "fresh" and kinds(a) == [("free", False), ("series", False)]
    four, tempo = a["sessions"][1]["options"]
    assert (four["reps"], four["from"], four["to"]) == (4, 159, 171) and (tempo["from"], tempo["to"]) == (152, 161)
    assert a["focus"] == {"key": "consistency", "per_week": 1.0, "days": 2}


def test_loaded_week_and_break_are_easy():
    loaded = run(history((5, "tempo")) + [ride(MONDAY - timedelta(days=d), "hard") for d in (1, 3, 4)])
    assert loaded["reason"] == "tired" and kinds(loaded)[1][0] == "easy" and loaded["sessions"][0]["gentle"]
    assert loaded["sessions"][1]["top"] == 144
    back = run(history((5, "tempo"), weeks=range(4, 13)))
    assert back["reason"] == "back" and back["sessions"][0]["kind"] == "easy" and back["sessions"][0]["minutes"] == [45, 60]
    assert back["focus"] == {"key": "blank_weeks", "empty": 3, "weeks": 12}


def test_number_of_sessions():
    h = history((5, "tempo"))
    assert [[s["kind"] for s in run(h, d)["sessions"]] for d in (1, 2, 3, 4)] == \
        [["free"], ["free", "series"], ["free", "easy", "series"], ["free", "easy", "series", "easy"]]


def test_rides_of_the_week_are_ticked():
    h = history((5, "tempo"))
    a = run(h + [ride(MONDAY + timedelta(days=1), "easy")], days=3)
    assert kinds(a) == [("free", False), ("easy", True), ("series", False)]
    assert not a["complete"]
    short, long = (ride(MONDAY + timedelta(days=2), "tempo", hours=x) for x in (1.2, 2.5))
    a = run(h + [ride(MONDAY, "hard"), short])
    assert kinds(a) == [("free", True), ("series", True)] and a["extra"] == [] and a["complete"]
    more = history((1, "tempo"), (3, "tempo"), (5, "endurance"))
    a = run(more + [ride(MONDAY, "endurance"), long])
    assert kinds(a) == [("free", True), ("series", False)] and len(a["extra"]) == 1 and a["complete"]  # larga: no son series
    assert run(h + [ride(MONDAY, "hard"), short], days=1)["extra"][0]["strong"]
    # Si acabas muy cargado, lo que falte pasa a ser suave, pero lo hecho sigue hecho.
    a = run(h + [ride(MONDAY + timedelta(days=d), "hard", hours=3) for d in range(3)], days=3)
    assert a["reason"] == "tired" and kinds(a) == [("free", True), ("easy", False), ("easy", False)]
    # Lo que no es bici no cuenta como salida.
    assert kinds(run(h + [ride(MONDAY, "easy", sport="strength")], days=1)) == [("free", False)]


def test_focus_one_thing_at_a_time():
    assert run(history((2, "tempo"), (5, "hard")))["focus"] == {"key": "second_too_hard", "strong": 12, "others": 12}
    assert run(history((2, "easy"), (5, "endurance")))["focus"] == {"key": "add_intensity", "hard_pct": 0}
    assert run(history((2, "easy"), (5, "hard")))["focus"]["key"] == "more_time"
    over = run(history((5, "tempo")) + [ride(TODAY - timedelta(days=d), "hard") for d in range(4)])
    assert over["focus"]["key"] == "rest" and over["reason"] == "tired"


def test_settings():
    h = history((2, "easy"), (5, "hard"))
    assert usual_days(h, TODAY) == 2 and usual_days([], TODAY) == 1
    a = advice(h, series(h, TODAY), HR, {}, TODAY)
    assert a["settings"] == {"improve": True, "days": 2, "days_auto": True, "place": "any"}
    assert run(h, improve=False).keys() == {"settings"}
    assert advice(h, series(h, TODAY), None, {}, TODAY) is None and advice([], [], HR, {}, TODAY) is None


def test_endpoint_keeps_the_profile(tmp_path):
    from sk_kst.web.app import create_app

    c = TestClient(create_app(Library(tmp_path / "lib")))
    c.put("/api/athlete", json={"weights": [{"from": "2020-01", "kg": 80}], "hr": {"2026": HR}})
    assert c.put("/api/plan", json={"improve": True, "days": 2, "place": "hills"}).json() == {"ok": True}
    assert c.get("/api/athlete").json()["weights"][0]["kg"] == 80
    c.put("/api/athlete", json={"weights": [], "hr": {"2026": HR}})  # guardar el perfil no borra estos ajustes
    from sk_kst.athlete import Athlete

    assert Athlete(Library(tmp_path / "lib")).load()["plan"] == {"improve": True, "days": 2, "place": "hills"}
    for bad in ({"days": 9}, {"place": "luna"}):
        assert c.put("/api/plan", json=bad).status_code in (400, 422)
    assert c.get("/api/fitness").json()["advice"] is None
