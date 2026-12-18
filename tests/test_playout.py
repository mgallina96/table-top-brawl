"""playout.py: a scenario set up on a state value and played out by the AI with no screen and no files, and the
ratings' group fights (skirmish()). Specs: encounter-difficulty ("A scenario set up without a fight folder", "Playing
a scenario out") and strength-rating ("Group fights")."""

from __future__ import annotations

import copy
from pathlib import Path

import pytest

from conftest import ScriptedDice
from fights.present.fight import setup as PF_SETUP
from fights import fight as F
from fights.engine import balance as B
from fights.engine import dice as D
from fights.engine import paths
from fights.engine import playout as PO
from fights.engine import resolve as R

SCENARIOS = paths.DATA / "scenarios"
FIGHTERS = paths.DATA / "fighters"


def scenario(stem: str) -> dict:
    return R.load_scenario(SCENARIOS / f"{stem}.json")


def person(stem: str) -> dict:
    return R.load(str(FIGHTERS / f"{stem}.json"))


def by_name(state) -> dict:
    return {c["name"]: c for c in state.view().fighters}


def arena_scenario(fighters, slots, objectives=(), waves=()) -> dict:
    """A scenario as R.load_scenario() makes it, on the default arena (no file)."""
    return {
        "name": "Test",
        "map_path": None,
        "tags": [],
        "fighters": list(fighters),
        "objects": [],
        "slots": list(slots),
        "objectives": list(objectives),
        "waves": list(waves),
    }


# =========================================================================== setup


class TestSetup:
    def test_two_in_the_alley(self, tmp_path):
        """Two in the alley: Aida and Zoie on `players` inside the zone, three dogs on their cells, no file."""
        before = sorted(tmp_path.rglob("*"))
        pl = PO.setup(scenario("dogs_in_the_alley"), [person("aida_grassi"), person("zoie_ross")])
        assert sorted(tmp_path.rglob("*")) == before
        who = by_name(pl.state)
        for n in ("Aida Grassi", "Zoie Ross"):
            assert pl.state.sides[R.fid(who[n])] == "players" and PO.in_zone(R.position(who[n]), (1, 3, 3, 5))
        dogs = {n: R.position(c) for n, c in who.items() if n.startswith("Guard dog")}
        assert dogs == {"Guard dog 1": (29, 4), "Guard dog 2": (28, 5), "Guard dog 3": (29, 6)}
        assert all(pl.state.sides[R.fid(who[n])] == "dogs" for n in dogs)
        assert pl.party == ["aida_grassi", "zoie_ross"] and pl.side == "players" and pl.notes == []

    def test_a_party_of_one(self):
        pl = PO.setup(scenario("wolves_in_the_park"), [person("aida_grassi")])
        assert PO.in_zone(R.position(by_name(pl.state)["Aida Grassi"]), (16, 1, 21, 3))
        assert pl.empty == {"players": 2} and "2 slots of the side players left empty" in pl.notes

    def test_hurt_going_in(self):
        aida, zoie = person("aida_grassi"), person("zoie_ross")
        hurt = copy.deepcopy(aida["starting_status"])
        hurt.update(hp=9, knockdowns=1, conditions={"wounded": None})
        pl = PO.setup(scenario("dogs_in_the_alley"), [aida, zoie], statuses={0: hurt})
        a, z = pl.state.fighters["aida_grassi"], pl.state.fighters["zoie_ross"]
        assert a["hp"] == 9 and a["knockdowns"] == 1 and "wounded" in a["conditions"]
        assert z["hp"] == zoie["starting_status"]["hp"]

    def test_dead_stays_out(self):
        zoie = person("zoie_ross")
        dead = copy.deepcopy(zoie["starting_status"])
        dead["hp"] = -dead["max_hp"]
        pl = PO.setup(
            scenario("wolves_in_the_park"), [person("aida_grassi"), zoie, person("pete_rammer")], statuses={1: dead}
        )
        assert pl.party == ["aida_grassi", "pete_rammer"] and pl.left_out == ["Zoie Ross"]
        assert "zoie_ross" not in pl.state.fighters and any("Zoie Ross" in n for n in pl.notes)

    def test_a_bigger_party_leaves_its_last_out(self):
        pl = PO.setup(
            scenario("dogs_in_the_alley"), [person("aida_grassi"), person("zoie_ross"), person("pete_rammer")]
        )
        assert pl.party == ["aida_grassi", "zoie_ross"] and pl.left_out == ["Pete Rammer"]

    def test_the_same_placement_as_the_screen(self, fight):
        """The engine's setup and the fight screen's scenario_setup() put everyone on the same cells."""
        sc = scenario("wolves_in_the_park")
        files = [str(FIGHTERS / f"{s}.json") for s in ("aida_grassi", "zoie_ross", "pete_rammer")]
        pl = PO.setup(sc, [R.load(f) for f in files])
        grid = R.load_map(sc["map_path"])
        chars, *_ = PF_SETUP.scenario_setup(fight, sc, files, fight.folder, grid)
        screen = {c["name"]: R.position(c) for c in chars}
        engine = {c["name"]: R.position(c) for c in pl.state.view().fighters}
        assert screen == engine

    def test_no_party_side(self):
        with pytest.raises(ValueError, match=PO.NO_PARTY_SIDE):
            PO.setup(scenario("dogs_in_the_alley"), [person("aida_grassi")], side="dogs")

    def test_a_named_side(self):
        pl = PO.setup(scenario("tournament_duel"), [person("aida_grassi")], side="blue")
        assert pl.side == "blue" and R.position(by_name(pl.state)["Aida Grassi"]) == (7, 7)
        assert pl.empty == {"red": 1}


# =========================================================================== play


class TestPlay:
    def test_the_fourth_dog(self):
        """A fourth guard dog joins at round 4, with an initiative of its own, and plays."""
        pl = PO.setup(scenario("dogs_in_the_alley"), [B.baseline(5, "Baseline 1"), B.baseline(5, "Baseline 2")])
        r = PO.play(pl, D.Dice(0), max_rounds=4)
        assert r["rounds"] == 4
        dog = next(f for f, v in r["fighters"].items() if v["name"] == "Guard dog 4")
        assert dog in r["initiative"] and len(set(r["initiative"])) == 6
        assert r["arrived"][dog] == 4

    def test_scripted_to_a_win(self):
        """The party's first attack downs the preset at 1 HP: the defeat objective's win, after that turn."""
        sc = arena_scenario(
            [{"creature": "rat", "at": [5, 4], "side": "rats", "id": "rat", "auto": True}],
            [{"label": "Hero", "side": "players", "at": [4, 4], "auto": False}],
            [{"type": "defeat", "side": "players", "text": "the rat is done"}],
        )
        hero = B.baseline(8, "Hero")
        pl = PO.setup(sc, [hero])
        rat = pl.sc.refs["rat"]
        pl.state = pl.state.with_status(rat, {**pl.state.fighters[rat], "hp": 1})
        dice = ScriptedDice({"initiative:Hero": 10, "initiative:Rat 1": 1, "attack": 10, "defense": 1}, otherwise=10)
        r = PO.play(pl, dice)
        assert r["result"] == PO.WIN and "the rat is done" in r["outcome"]["text"] and r["rounds"] == 1
        assert sum(r["fighters"]["hero"]["used"].values()) == 1 and not r["fighters"][rat]["used"]

    def test_out_of_time(self):
        """Nobody moves for 40 rounds (a picker that never finds a move): a draw with 40 rounds."""
        pl = PO.setup(scenario("dogs_in_the_alley"), [person("aida_grassi"), person("zoie_ross")])
        r = PO.play(pl, D.Dice(1), picker=lambda *_: None)
        assert r["result"] == PO.DRAW and r["rounds"] == PO.MAX_ROUNDS and r["outcome"] is None

    def test_repeatable(self):
        sc = scenario("dogs_in_the_alley")
        party = [person("aida_grassi"), person("zoie_ross")]
        one = PO.play(PO.setup(sc, party), D.Dice(7))
        two = PO.play(PO.setup(sc, party), D.Dice(7))
        assert one == two

    def test_a_passive_preset_never_attacks(self):
        """ai-stances: a preset's attitude plays in a playout as on the screen: a passive rat hurts nobody."""
        sc = arena_scenario(
            [{"creature": "rat", "at": [5, 4], "side": "rats", "attitude": "passive", "auto": True}],
            [{"label": "Hero", "side": "players", "at": [3, 4], "auto": False}],
        )
        pl = PO.setup(sc, [B.baseline(1, "Hero")])
        r = PO.play(pl, D.Dice(3), max_rounds=4)
        rat = next(f for f, v in r["fighters"].items() if v["name"] == "Rat 1")
        assert r["fighters"][rat]["dealt"] == 0 and r["fighters"]["hero"]["taken"] == 0

    def test_the_records(self):
        pl = PO.setup(scenario("dogs_in_the_alley"), [person("aida_grassi"), person("zoie_ross")])
        r = PO.play(pl, D.Dice(0))
        assert r["result"] in (PO.WIN, PO.LOSE, PO.DRAW)
        aida = r["fighters"]["aida_grassi"]
        assert aida["party"] and aida["side"] == "players" and aida["max_hp"] == 30
        # what turns took off others is lost by someone (HP lost may also come from a fall, a bleed, a trap)
        assert 0 < sum(v["dealt"] for v in r["fighters"].values()) <= sum(v["taken"] for v in r["fighters"].values())


# =========================================================================== skirmish


class TestSkirmish:
    def test_a_side_is_out(self, monkeypatch):
        """The last member of a side going down ends the skirmish as the other side's win."""
        r = PO.skirmish([[B.baseline(9)], [B.baseline(2), B.baseline(2)]], 0, R.common_actions())
        assert r["winner"] == 0 and r["how"] == "out" and r["turns"] < PO.SKIRMISH_TURNS

    @pytest.mark.slow
    def test_two_against_one(self):
        pool = R.common_actions()
        rs = [PO.skirmish([[B.baseline(5), B.baseline(5)], [B.baseline(5)]], s, pool) for s in range(20)]
        score = sum(1.0 if r["winner"] == 0 else 0.5 if r["winner"] is None else 0 for r in rs) / 20
        assert score > 0.5

    def test_columns_swap(self, monkeypatch):
        """Each side on its column, 4 apart, members spread from the centre row; the columns swap every other seed."""
        seen = {}
        real = PO.AI.play_turn

        def watch(state, *a, **kw):
            for c in state.view().fighters:
                seen.setdefault(R.fid(c), R.position(c))
            return real(state, *a, **kw)

        monkeypatch.setattr(PO.AI, "play_turn", watch)
        for seed in (0, 1):
            seen.clear()
            PO.skirmish([[B.baseline(5), B.baseline(5)], [B.baseline(5)]], seed, R.common_actions(), max_turns=1)
            mine = [p for f, p in seen.items() if f.startswith("s0_")]
            theirs = [p for f, p in seen.items() if f.startswith("s1_")]
            assert len({x for x, _ in mine}) == 1 and abs(mine[0][0] - theirs[0][0]) == PO.SKIRMISH_GAP
            assert (mine[0][0] < theirs[0][0]) == (seed % 2 == 0)
