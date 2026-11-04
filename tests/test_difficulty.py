"""difficulty.py: a scenario's difficulty for a party (runs, bands, the per-fighter breakdown, encounter tables) and the
one scale ("level L for N"): party level, scenario level, pack figure, quick comparison. Specs: encounter-difficulty
and strength-rating ("Party level", "Scenario level", "Pack figure", "Quick comparison", "Progressive group
ratings")."""

from __future__ import annotations

from collections import Counter

import pytest

from fights.engine import balance as B
from fights.engine import dice as D
from fights.engine import difficulty as DF
from fights.engine import paths
from fights.engine import playout as PO
from fights.engine import rating as RT
from fights.engine import resolve as R

SCENARIOS = paths.DATA / "scenarios"
FIGHTERS = paths.DATA / "fighters"


def scenario(stem: str) -> dict:
    return R.load_scenario(SCENARIOS / f"{stem}.json")


def person(stem: str) -> dict:
    return R.load(str(FIGHTERS / f"{stem}.json"))


def rat_hunt() -> dict:
    """A quick scenario on the arena: one slot against a rat (fights that end in a few turns)."""
    return {
        "name": "Rat Hunt",
        "map_path": None,
        "tags": [],
        "objects": [],
        "objectives": [],
        "waves": [],
        "fighters": [{"creature": "rat", "at": [6, 4], "side": "rats", "auto": True}],
        "slots": [{"label": "Hunter", "side": "players", "at": [3, 4], "auto": False}],
    }


# =========================================================================== difficulty


class TestDifficulty:
    def test_a_first_answer(self):
        """The progress callback after every batch of 8; the partial after 16 is the result of 16 runs."""
        seen = []
        hunter = [B.baseline(4, "Hunter")]
        full = DF.difficulty(rat_hunt(), hunter, n=48, progress=seen.append)
        assert [p["runs"] for p in seen] == [8, 16, 24, 32, 40, 48] and seen[-1] == full
        assert seen[1] == DF.difficulty(rat_hunt(), hunter, n=16)

    def test_one_job_or_four(self):
        hunter = [B.baseline(4, "Hunter")]
        assert DF.difficulty(rat_hunt(), hunter, n=8, jobs=1) == DF.difficulty(rat_hunt(), hunter, n=8, jobs=4)

    def test_stopped(self):
        seen = []
        r = DF.difficulty(rat_hunt(), [B.baseline(4, "Hunter")], n=16, progress=seen.append, stop=lambda: bool(seen))
        assert r is None and len(seen) == 1

    def test_no_party_side(self):
        assert DF.difficulty(rat_hunt(), [B.baseline(4)], side="rats") == {"error": PO.NO_PARTY_SIDE}

    @pytest.mark.slow
    def test_strong_against_weak(self):
        sc = scenario("dogs_in_the_alley")
        strong = DF.difficulty(sc, DF.baselines(12, 2), n=16, jobs=4)
        weak = DF.difficulty(sc, DF.baselines(2, 2), n=16, jobs=4)
        assert strong["score"] > weak["score"]
        assert DF.BANDS.index(strong["band"]) <= DF.BANDS.index(weak["band"])

    def test_the_numbers(self):
        r = DF.difficulty(rat_hunt(), [B.baseline(8, "Hunter")], n=8)
        assert r["runs"] == 8 and r["won"] + r["lost"] + r["drawn"] == pytest.approx(1)
        assert r["score"] == pytest.approx(r["won"] + r["drawn"] / 2) and r["band"] in DF.BANDS
        assert 0 <= r["hp_left"] <= 1 and r["rounds"] >= 1 and r["size"] == 1 and r["side"] == "players"


class TestBands:
    def test_nobody_hurt(self):
        assert DF.band(1.0, 0, 0.05) == "trivial"
        assert DF.band_range(1.0, 0, 0.05, 48) == ("easy", "trivial")

    def test_won_but_bloody(self):
        assert DF.band(0.9, 0.2, 0.7) == "hard"

    def test_someone_dies(self):
        assert DF.band(0.85, 0.6, 1.0) == "deadly"

    def test_the_text(self):
        assert DF.band_text({"band": "hard", "range": ("deadly", "easy")}) == "hard (deadly to easy)"
        assert DF.band_text({"band": "easy", "range": ("easy", "easy")}) == "easy"


def run(result: str, fighters: dict, rounds: int = 3) -> dict:
    """A playout's result made by hand."""

    def rec(name, side, party, **kw):
        base = {
            "name": name,
            "side": side,
            "party": party,
            "down": False,
            "dead": False,
            "out_cold": False,
            "fled": False,
            "hp": 10,
            "max_hp": 20,
            "knockdowns": 0,
            "dealt": 0,
            "taken": 0,
            "used": Counter(),
        }
        return base | kw

    return {
        "result": result,
        "outcome": None,
        "rounds": rounds,
        "fighters": {f: rec(*args, **kw) for f, (args, kw) in fighters.items()},
    }


class TestBreakdown:
    def test_aidas_line(self):
        """A line for Aida, Zoie and every dog; Aida's down share is the share of runs she went down in."""
        sc = scenario("dogs_in_the_alley")
        party = [person("aida_grassi"), person("zoie_ross")]
        pl = PO.setup(sc, party)
        results = [PO.play(pl, D.Dice(i)) for i in range(2)]
        lines = DF.breakdown(results, pl.party)
        names = [x["name"] for x in lines]
        assert names[:2] == ["Aida Grassi", "Zoie Ross"]
        assert {"Guard dog 1", "Guard dog 2", "Guard dog 3"} <= set(names[2:])
        aida = lines[0]
        assert aida["down"] == sum(r["fighters"]["aida_grassi"]["down"] for r in results) / 2
        assert aida["party"] and aida["runs"] == 2 and len(aida["used"]) <= DF.TOP_ACTIONS

    def test_not_in_every_run(self):
        """The fourth dog came in one run of two: its shares are over that run, and it says so."""
        one = run("win", {"a": (("A", "players", True), {}), "d4": (("Guard dog 4", "dogs", False), {"down": True})})
        two = run("lose", {"a": (("A", "players", True), {"down": True})})
        lines = DF.breakdown([one, two], ["a"])
        dog = next(x for x in lines if x["name"] == "Guard dog 4")
        assert dog["runs"] == 1 and dog["down"] == 1.0
        assert lines[0]["name"] == "A" and lines[0]["down"] == 0.5 and lines[0]["runs"] == 2

    def test_the_summary_counts_the_party(self):
        pl = PO.setup(rat_hunt(), [B.baseline(4, "Hunter")])
        hunter = pl.party[0]
        runs = [
            run("win", {hunter: (("Hunter", "players", True), {})}),
            run(
                "lose", {hunter: (("Hunter", "players", True), {"down": True, "dead": True, "hp": 0, "knockdowns": 1})}
            ),
            run("draw", {hunter: (("Hunter", "players", True), {})}),
        ]
        s = DF.summary(runs, pl)
        assert s["score"] == pytest.approx(0.5) and s["deaths"] == pytest.approx(1 / 3)
        assert s["down_share"] == pytest.approx(1 / 3) and s["knockdowns"] == pytest.approx(1 / 3)
        assert s["hp_left"] == pytest.approx((0.5 + 0 + 0.5) / 3) and s["band"] == "hard"  # S 0.5, D 1/3


class TestTables:
    def test_a_weighted_table(self, monkeypatch):
        stub = {
            "safe": {"runs": 48, "score": 1.0, "deaths": 0.0, "down_share": 0.0},
            "rough": {"runs": 48, "score": 0.4, "deaths": 0.5, "down_share": 1.0},
        }
        monkeypatch.setattr(DF, "difficulty", lambda sc, party, **kw: stub[sc])
        t = DF.table_difficulty([{"scenario": "safe", "weight": 3}, {"scenario": "rough", "weight": 1}], [])
        assert t["score"] == pytest.approx(0.85) and t["deaths"] == pytest.approx(0.125)
        assert t["down_share"] == pytest.approx(0.25) and t["band"] == "hard"
        assert t["entries"] == [stub["safe"], stub["rough"]]


# =========================================================================== the scale


class TestScale:
    def test_a_party_of_one(self):
        aida = person("aida_grassi")
        p, r = DF.party_level([aida], n=2), RT.rate(aida, n=2)
        assert (p["level"], p["low"], p["high"]) == (r["level"], r["low"], r["high"]) and p["size"] == 1

    @pytest.mark.slow
    @pytest.mark.timeout(600)  # 3-on-3 skirmishes, 20 a rung over four rungs
    def test_baselines_rate_themselves(self):
        r = DF.party_level(DF.baselines(6, 3), n=20, jobs=4)
        assert abs(r["level"] - 6) <= 1 and r["size"] == 3

    @pytest.mark.slow
    @pytest.mark.timeout(600)  # several rungs of playouts on the park
    def test_wolves_for_three(self):
        r = DF.scenario_level(scenario("wolves_in_the_park"), n=8, jobs=4)
        assert r["size"] == 3 and r["low"] <= r["level"] <= r["high"]

    def test_no_party_side(self):
        assert DF.scenario_level(scenario("dogs_in_the_alley"), side="dogs") == {"error": PO.NO_PARTY_SIDE}

    def test_strong_alone(self):
        assert DF.pack(B.baseline(8), n=20)["figure"] == 1

    @pytest.mark.slow
    def test_weak_alone(self):
        r = DF.pack(B.baseline(2), n=10)
        assert r["figure"] is None and r["text"] == "more than 6" or r["figure"] >= 2

    def test_comfortably_stronger(self):
        assert DF.quick({"level": 7.5, "size": 3}, {"level": 5.2, "size": 3})["estimate"] == "trivial"
        assert DF.quick({"level": 5, "size": 3}, {"level": 5.2, "size": 3})["estimate"] == "hard"
        assert DF.quick({"level": 3, "size": 3}, {"level": 5.2, "size": 3})["estimate"] == "deadly"
        assert DF.quick({"level": 6, "size": 3}, {"level": 5.2, "size": 3})["estimate"] == "easy"

    def test_different_sizes(self):
        assert DF.quick({"level": 7, "size": 2}, {"level": 5, "size": 3}) == {
            "error": "simulate: the party has 2, the scenario rates for 3"
        }

    def test_a_scenario_level_stopped(self):
        """The stop turns true during the second rung: nothing is returned."""
        rungs = []
        calls = []

        def stop():
            calls.append(1)
            return len(rungs) == 1 and len(calls) > 3

        r = DF.scenario_level(rat_hunt(), n=2, progress=rungs.append, stop=stop)
        assert r is None and len(rungs) == 1

    def test_a_scenario_level(self):
        r = DF.scenario_level(rat_hunt(), n=2)
        assert r["size"] == 1 and r["runs"] == 2 and RT.REFERENCE in r["rungs"]
        # a rat is easy: a level-5 party wins it, so its level is below 5 (the ladder climbs on the scenario's score)
        assert r["rungs"][RT.REFERENCE] > 0.5 and r["level"] < RT.REFERENCE

    def test_a_pack_reports_each_group(self):
        seen = []
        r = DF.pack(R.creature_sheet(R.creature_template("rat"), "Rat"), n=2, progress=seen.append)
        assert len(seen) == len(r["groups"]) and list(r["groups"]) == list(range(1, len(r["groups"]) + 1))
        assert DF.pack(B.baseline(5), n=2, stop=lambda: True) is None
