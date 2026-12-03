"""Spills (acid-splash): the `spill` step, spills in the fight state, what triggers one, drying, the etch, the AI and
the words.

One test per Scenario of the `spills` spec's engine requirements (the browser's are in tests/test_web_mapview.py and
web/client/test/acid.test.ts). Maps are small rooms written to tmp_path; the fighters are synthetic sheets; the dice
are scripted by name (a spill's check is `cell_check`, its damage `cell_damage`, as any cell effect's).
"""

from __future__ import annotations

import json

import pytest

from conftest import ScriptedDice, action, common, put
from fights.engine import ai as AI
from fights.engine import events as EV
from fights.engine import marks as MK
from fights.engine import narration as N
from fights.engine import resolve as R
from fights.engine import schema as S
from fights.engine import session as SE

WALL = {"name": "the wall", "tags": ["wall"], "blocks": True}
OPEN = ["." * 12] * 10
CORRIDOR = ["#########", "#.......#", "#########"]  # one cell high: a walk along it can't go round anything
FAIL = 1  # a spill's check failed: 1 + END 5 < 11
MET = 9  # met: 9 + END 5 >= 11
AIM = (7, 5)  # east of the spitter at (5, 5)


def room(tmp_path, rows, **legend) -> dict:
    path = tmp_path / f"room{len(list(tmp_path.glob('room*.json')))}.json"
    path.write_text(json.dumps({"name": "Room", "rows": rows, "legend": {"#": WALL, **legend}}), encoding="utf-8")
    return R.load_map(str(path))


def on_map(fight, grid, *placed) -> None:
    """Play on `grid` (logged, so a replay plays there too), each (fighter, cell) placed."""
    fight.use_map(grid)
    for c, cell in placed:
        fight.place(c, cell)


def spill_step(turns: int = 3, **kw) -> dict:
    return {"step": "spill", "kind": "acid", "turns": turns, "damage": "1d4", **kw}


def splash(turns: int = 3, **kw) -> dict:
    """The design's acid splash, at no cost: a cone of 2, AGI against AGI, 1d6 acid on a hit, the floor coated."""
    return {
        "id": "acid_splash",
        "name": "acid splash",
        "category": "dirty",
        "target": "area",
        "area": {"shape": "cone", "size": 2},
        "cost": 0,
        "roll": {"attack": "AGI", "defense": "AGI"},
        "on_hit": [{"step": "damage", "dice": "1d6", "type": "acid"}],
        "always": [spill_step(turns, **kw)],
        "source": "common",
    }


def ghoul(make_char, name="G", **kw):
    return make_char(name, immune=["acid"], **kw)


def rec_at(cell, by="G", left=3, turns=3, damage="1d4") -> dict:
    """A spill record as a `spill` step lays it."""
    effect = {"when": "enter", "check": {"stat": "END", "dc": 11}, "damage": damage, "damage_type": "acid"}
    return {"at": tuple(cell), "kind": "acid", "by": by, "left": left, "turns": turns, "effect": effect}


def with_spills(fight, *recs) -> None:
    fight.state = fight.state.replace(spills=tuple(recs))


def spit(fight, g, dice, aim=AIM, **kw) -> EV.Outcome:
    return fight.act(R.Command(actor=g, action=splash(**kw), aim=aim), dice)


def wait(fight, c, dice=None, **kw) -> EV.Outcome:
    return fight.act(R.Command(actor=c, action=common("wait"), **kw), dice or ScriptedDice())


def cells(fight) -> dict:
    return {tuple(x["at"]): x for x in fight.state.spills}


def effects(out, **match) -> list[EV.TerrainEffect]:
    return out.of(EV.TerrainEffect, **match)


# --------------------------------------------------------------------------- the step


class TestTheStep:
    def test_a_cone_coats_the_floor_even_on_a_miss(self, tmp_path, make_char, fight):
        """Scenario "A cone coats the floor even on a miss": every floor cell of the cone holds an acid spill with
        `left` 3 and `by` the actor, and one `SpillLaid` names them."""
        grid = room(tmp_path, OPEN)
        g, b = ghoul(make_char), make_char("B")
        on_map(fight, grid, (g, (5, 5)), (b, (6, 5)))
        out = spit(fight, g, ScriptedDice({"attack": 1, "defense": 9}))
        assert out.result == "miss"
        cone = set(R.area_cells(fight.state.view().by_id["G"], splash(), AIM, grid))
        assert cone and set(cells(fight)) == cone
        assert all(x["left"] == 3 and x["by"] == "G" and x["kind"] == "acid" for x in fight.state.spills)
        (laid,) = out.of(EV.SpillLaid)
        assert set(laid.cells) == cone and laid.turns == 3 and laid.by == "G"

    def test_no_puddle_on_a_wall(self, tmp_path, make_char, fight):
        """Scenario "No puddle on a wall": a wall and an open-air cell in the cone hold no spill."""
        rows = [*OPEN[:4], "......#.....", *OPEN[5:]]
        grid = room(tmp_path, rows)
        grid["open_cells"] = frozenset({(7, 6)})  # open air (a level's gap: this room has one level, so set by hand)
        g = ghoul(make_char)
        on_map(fight, grid, (g, (5, 5)))
        cone = R.area_cells(fight.state.view().by_id["G"], splash(), AIM, grid)
        spit(fight, g, ScriptedDice({"attack": 1}))
        laid = set(cells(fight))
        assert (7, 6) in cone and laid and (6, 4) not in laid and (7, 6) not in laid


    def test_a_new_spill_replaces_the_old(self, tmp_path, make_char, fight):
        """Scenario "A new spill replaces the old": one spill on the cell, `left` 3, the new step's effect."""
        grid = room(tmp_path, OPEN)
        g = ghoul(make_char)
        on_map(fight, grid, (g, (5, 5)))
        with_spills(fight, rec_at((6, 5), left=1, damage="2d6"))
        spit(fight, g, ScriptedDice({"attack": 1}))
        here = [x for x in fight.state.spills if tuple(x["at"]) == (6, 5)]
        assert len(here) == 1 and here[0]["left"] == 3 and here[0]["effect"]["damage"] == "1d4"

    def test_only_in_an_areas_always(self):
        """Scenario "Only in an area's always": on an opponent action, or in an area's on_hit, it is rejected naming
        the step."""
        opp = action(always=[spill_step()])
        assert any("spill" in e for e in S.action_errors(opp)), S.action_errors(opp)
        hit = splash()
        hit["on_hit"].append(hit.pop("always")[0])
        errs = S.action_errors(hit)
        assert any("on_hit" in e and "spill" in e for e in errs), errs

    def test_defaults(self, tmp_path, make_char, fight):
        """Scenario "Defaults": with only kind, turns and damage, its spills check END against 11 and deal acid."""
        bare = {"step": "spill", "kind": "acid", "turns": 2, "damage": "1d4"}
        assert not S.action_errors({**splash(), "always": [bare]})
        grid = room(tmp_path, OPEN)
        g = ghoul(make_char)
        on_map(fight, grid, (g, (5, 5)))
        fight.act(R.Command(actor=g, action={**splash(), "always": [bare]}, aim=AIM), ScriptedDice({"attack": 1}))
        eff = fight.state.spills[0]["effect"]
        assert eff["check"] == {"stat": "END", "dc": 11} and eff["damage_type"] == "acid"

    def test_the_turns_are_bounded(self):
        for turns in (0, 21, "3"):
            assert S.action_errors({**splash(), "always": [spill_step(turns)]})


# --------------------------------------------------------------------------- the state


class TestTheState:
    def test_saved_and_loaded(self, tmp_path, make_char, fight):
        """Scenario "Saved and loaded": the folder opened again has the played state's spills."""
        grid = room(tmp_path, OPEN)
        g = ghoul(make_char)
        on_map(fight, grid, (g, (5, 5)))
        spit(fight, g, ScriptedDice({"attack": 1}))
        again = R.open_fight(tmp_path / "fight", sheets=[str(tmp_path / "G.json")])
        assert again.state.spills == fight.state.spills
        assert json.loads((tmp_path / "fight" / R.STATE).read_text(encoding="utf-8"))["spills"]

    def test_undo_takes_the_puddle_away(self, tmp_path, make_char, fight):
        """Scenario "Undo takes the puddle away"."""
        grid = room(tmp_path, OPEN)
        g = ghoul(make_char)
        on_map(fight, grid, (g, (5, 5)))
        spit(fight, g, ScriptedDice({"attack": 1}))
        assert fight.state.spills
        fight.undo()
        assert fight.state.spills == ()

    def test_an_older_save(self, tmp_path, make_char, fight):
        """Scenario "An older save": a record without `spills` reads as none."""
        make_char("B")
        record = SE.state_record(fight.state)
        record.pop("spills", None)
        assert SE.state_from_record(record, fight.state.defs).spills == ()

    def test_the_input_state_is_unchanged(self, tmp_path, make_char, fight):
        grid = room(tmp_path, CORRIDOR)
        b = make_char("B")
        on_map(fight, grid, (b, (1, 1)))
        with_spills(fight, rec_at((2, 1), left=2))
        before = fight.state
        snap = before.snapshot()
        R.step(before, R.Command(actor=b, action=common("wait"), to=(3, 1)), ScriptedDice({"cell_check": FAIL, "cell_damage": 1}))
        assert before.snapshot() == snap


# --------------------------------------------------------------------------- the triggers


class TestEntering:
    def test_three_cells_three_checks(self, tmp_path, make_char, fight):
        """Scenario "Three cells, three checks": a `TerrainEffect` per spill cell crossed, each with an acid hurt."""
        grid = room(tmp_path, CORRIDOR)
        g, b = ghoul(make_char), make_char("B")
        on_map(fight, grid, (b, (1, 1)), (g, (7, 1)))
        with_spills(fight, *(rec_at((x, 1)) for x in (2, 3, 4)))
        dice = ScriptedDice({"cell_check": [FAIL] * 3, "cell_damage": [1, 2, 1]})
        out = wait(fight, b, dice, to=(4, 1))
        got = effects(out, who="B")
        assert [e.at for e in got] == [(2, 1), (3, 1), (4, 1)]
        assert all(e.when == "enter" and e.feature == "acid" and e.damage for e in got)
        assert [d.parts for d in out.of(EV.Damaged, who="B")] == [(("acid", 1),), (("acid", 2),), (("acid", 1),)]

    def test_spat_on_then_starting_the_turn_in_it(self, tmp_path, make_char, fight):
        """Scenario "Spat on, then starting the turn in it": a "start" effect on their cell before their action."""
        grid = room(tmp_path, OPEN)
        g, b = ghoul(make_char), make_char("B")
        on_map(fight, grid, (g, (5, 5)), (b, (6, 5)))
        spit(fight, g, ScriptedDice({"attack": 1, "defense": 9}))
        assert (6, 5) in cells(fight)
        out = fight.act(R.Command(actor=b, action=common("guard")), ScriptedDice({"cell_check": FAIL, "cell_damage": 2}))
        (e,) = effects(out, who="B")
        assert e.when == "start" and e.at == (6, 5)
        first, burn = out.events[:2]  # the burn (its Damaged, then the effect), before anything of the action
        assert burn is e and isinstance(first, EV.Damaged) and first.parts == (("acid", 2),)

    def test_out_cold_in_acid(self, tmp_path, make_char, fight):
        """Scenario "Out cold in acid": a skipped turn on a spill is checked with `when` "start"."""
        grid = room(tmp_path, OPEN)
        g, b = ghoul(make_char), make_char("B", current={"conditions": {"unconscious": 3}})
        on_map(fight, grid, (g, (1, 1)), (b, (6, 5)))
        with_spills(fight, rec_at((6, 5)))
        out = fight.upkeep(b, ScriptedDice({"cell_check": FAIL, "cell_damage": 2}))
        (e,) = effects(out, who="B")
        assert e.when == "start" and e.damage == 2

    def test_once_per_cell_per_turn(self, tmp_path, make_char, fight):
        """Scenario "Once per cell per turn": started on it, off it and back onto it: one check of that cell."""
        grid = room(tmp_path, CORRIDOR)
        g, b = ghoul(make_char), make_char("B")
        on_map(fight, grid, (b, (2, 1)), (g, (7, 1)))
        with_spills(fight, rec_at((2, 1)))
        out = wait(fight, b, ScriptedDice({"cell_check": FAIL, "cell_damage": 1}), to=(3, 1), then=(2, 1))
        assert R.position(fight.state.view().by_id["B"]) == (2, 1)
        assert [e.when for e in effects(out, who="B")] == ["start"]

    def test_shoved_into_acid(self, tmp_path, make_char, fight):
        """Scenario "Shoved into acid": a `TerrainEffect` "shoved" and an acid `Damaged` follow the push."""
        grid = room(tmp_path, CORRIDOR)
        a, b = make_char("A"), make_char("B")
        on_map(fight, grid, (a, (1, 1)), (b, (2, 1)))
        with_spills(fight, rec_at((3, 1), by="A"))
        shove = action(on_hit=[{"step": "push", "cells": 1}])
        dice = ScriptedDice({"attack": 6, "defense": 5, "cell_check": FAIL, "cell_damage": 3})
        out = fight.act(R.Command(actor=a, action=shove, target=b), dice)
        (e,) = effects(out, who="B")
        assert e.when == "shoved" and e.at == (3, 1)
        push = out.events.index(out.first(EV.Pushed))
        assert push < out.events.index(e) and push < out.events.index(out.first(EV.Damaged, who="B"))
        assert out.first(EV.Damaged, who="B").parts == (("acid", 3),)

    def test_a_met_check(self, tmp_path, make_char, fight):
        """Scenario "A met check": the effect carries the met check and no damage is rolled."""
        grid = room(tmp_path, CORRIDOR)
        g, b = ghoul(make_char), make_char("B")
        on_map(fight, grid, (b, (1, 1)), (g, (7, 1)))
        with_spills(fight, rec_at((2, 1)))
        out = wait(fight, b, ScriptedDice({"cell_check": MET}), to=(3, 1))
        (e,) = effects(out, who="B")
        assert e.check["ok"] and not e.damage and not out.has(EV.Damaged)

    def test_the_ghoul_in_its_own_acid(self, tmp_path, make_char, fight):
        """Scenario "The ghoul in its own acid": the check is rolled and no `Damaged`."""
        grid = room(tmp_path, CORRIDOR)
        g, b = ghoul(make_char), make_char("B")
        on_map(fight, grid, (g, (1, 1)), (b, (7, 1)))
        with_spills(fight, rec_at((2, 1)))
        out = wait(fight, g, ScriptedDice({"cell_check": FAIL, "cell_damage": 3}), to=(3, 1))
        (e,) = effects(out, who="G")
        assert not e.check["ok"] and not out.has(EV.Damaged)

    def test_nothing_new_without_spills(self, tmp_path, make_char, fight):
        """Scenario "Nothing new without spills": no `cell_check` rolled, no `TerrainEffect`."""
        grid = room(tmp_path, OPEN)
        a, b = make_char("A"), make_char("B")
        on_map(fight, grid, (a, (1, 1)), (b, (8, 8)))
        out = wait(fight, a, ScriptedDice(), to=(4, 4))  # a cell_check would be an unscripted roll
        assert not out.has(EV.TerrainEffect)
        assert not grid.get("hazards")

    def test_a_spill_doesnt_stop_a_move(self, tmp_path, make_char, fight):
        grid = room(tmp_path, CORRIDOR)
        g, b = ghoul(make_char), make_char("B")
        on_map(fight, grid, (b, (1, 1)), (g, (7, 1)))
        with_spills(fight, rec_at((2, 1)))
        out = wait(fight, b, ScriptedDice({"cell_check": FAIL, "cell_damage": 1}), to=(4, 1))
        assert not out.has(EV.Interrupted) and R.position(fight.state.view().by_id["B"]) == (4, 1)


# --------------------------------------------------------------------------- drying


class TestDrying:
    def test_three_turns_of_the_spitter(self, tmp_path, make_char, fight):
        """Scenario "Three turns of the spitter": gone after its third later turn, not before; a `SpillDried`."""
        grid = room(tmp_path, OPEN)
        g, b = ghoul(make_char), make_char("B")
        on_map(fight, grid, (g, (5, 5)), (b, (1, 1)))
        spit(fight, g, ScriptedDice({"attack": 1}))
        laid = set(cells(fight))
        assert laid and all(x["left"] == 3 for x in fight.state.spills)  # not counted down the turn it was laid
        for turn in range(3):
            assert set(cells(fight)) == laid
            wait(fight, b)
            out = wait(fight, g)
            if turn < 2:
                assert all(x["left"] == 2 - turn for x in fight.state.spills)
        assert fight.state.spills == ()
        (dried,) = out.of(EV.SpillDried)
        assert set(dried.cells) == laid and dried.kind == "acid" and dried.by == "G"

    def test_the_spitter_dies(self, tmp_path, make_char, fight):
        """Scenario "The spitter dies": left 2, the ghoul dead, two turns of others end: gone."""
        grid = room(tmp_path, OPEN)
        g, b = ghoul(make_char), make_char("B")
        on_map(fight, grid, (g, (5, 5)), (b, (1, 1)))
        put(g, hp=-15)
        assert R.dead(fight.state.view().by_id["G"])
        with_spills(fight, rec_at((6, 5), left=2))
        wait(fight, b)
        assert fight.state.spills[0]["left"] == 1
        out = wait(fight, b)
        assert fight.state.spills == () and out.has(EV.SpillDried)

    def test_someone_elses_turn_leaves_it(self, tmp_path, make_char, fight):
        grid = room(tmp_path, OPEN)
        g, b = ghoul(make_char), make_char("B")
        on_map(fight, grid, (g, (5, 5)), (b, (1, 1)))
        with_spills(fight, rec_at((6, 5), left=2))
        wait(fight, b)
        assert fight.state.spills[0]["left"] == 2


# --------------------------------------------------------------------------- the etch


class TestEtch:
    def test_the_etch_after_drying(self, tmp_path, make_char, fight):
        """Scenario "The etch after drying": an `etch` on (6,5) and one on (7,5)."""
        grid = room(tmp_path, OPEN)
        g = ghoul(make_char)
        on_map(fight, grid, (g, (5, 5)))
        with_spills(fight, rec_at((6, 5), left=1), rec_at((7, 5), left=1))
        wait(fight, g)
        etched = [m for m in fight.state.marks if m["kind"] == "etch"]
        assert sorted(m["at"] for m in etched) == [(6, 5), (7, 5)]
        assert all("dir" not in m and "seed" in m and "round" in m for m in etched)
        assert "etch" in MK.KINDS

    def test_replayed(self, tmp_path, make_char, fight):
        """Scenario "Replayed": the replayed state has the same etch marks."""
        grid = room(tmp_path, OPEN)
        g = ghoul(make_char)
        on_map(fight, grid, (g, (5, 5)))
        spit(fight, g, ScriptedDice({"attack": 1}), turns=1)
        wait(fight, g)
        etched = [m for m in fight.state.marks if m["kind"] == "etch"]
        assert etched and fight.state.spills == ()
        again = R.replay(tmp_path / "fight")
        assert [m for m in again.state.marks if m["kind"] == "etch"] == etched


# --------------------------------------------------------------------------- the AI


class TestAI:
    def test_around_the_puddle(self, tmp_path, make_char, fight):
        """Scenario "Around the puddle": as cheap through it or round it, the way goes round; the cell costs."""
        grid = room(tmp_path, OPEN)
        g, b = ghoul(make_char), make_char("B")
        on_map(fight, grid, (b, (2, 5)), (g, (9, 5)))
        with_spills(fight, rec_at((4, 5)))
        scene = fight.state.view()
        me = scene.by_id["B"]
        way = R.move_path(me, (5, 5), scene.fighters, grid)
        assert len(way) == 3 and (4, 5) not in way
        assert AI.hazard(me, (4, 5), grid) > 0

    def test_ghouls_dont_care(self, tmp_path, make_char, fight):
        """Scenario "Ghouls don't care": the spill cell adds no cost to an acid-immune fighter's way."""
        grid = room(tmp_path, OPEN)
        g, b = ghoul(make_char), make_char("B")
        on_map(fight, grid, (g, (2, 5)), (b, (9, 9)))
        with_spills(fight, rec_at((4, 5)))
        scene = fight.state.view()
        me = scene.by_id["G"]
        assert R.move_path(me, (5, 5), scene.fighters, grid) == [(3, 5), (4, 5), (5, 5)]

        assert AI.hazard(me, (4, 5), grid) == 0

    def test_spit_under_them(self, tmp_path, make_char, fight):
        """Scenario "Spit under them": the acid splash's worth counts the spill's harm to both foes."""
        grid = room(tmp_path, OPEN)
        g, b, c = ghoul(make_char), make_char("B"), make_char("C")
        on_map(fight, grid, (g, (5, 5)), (b, (6, 5)), (c, (6, 4)))
        scene = fight.state.view()
        me = scene.by_id["G"]
        dry = {**splash(), "always": []}
        why_wet, why_dry = [], []
        wet = AI.value(splash(), me, None, None, scene.fighters, aim=AIM, grid=grid, why=why_wet)
        bare = AI.value(dry, me, None, None, scene.fighters, aim=AIM, grid=grid, why=why_dry)
        assert wet > bare
        for name in ("B", "C"):
            assert sum(x for k, x in why_wet if k.startswith(f"{name}:")) > sum(
                x for k, x in why_dry if k.startswith(f"{name}:")
            )


# --------------------------------------------------------------------------- the words


class TestWords:
    def test_a_burn_in_words(self, tmp_path, make_char, fight):
        """Scenario "A burn in words": the summary names the fighter and the acid, no digits."""
        grid = room(tmp_path, CORRIDOR)
        g, b = ghoul(make_char), make_char("Bruno")
        on_map(fight, grid, (b, (1, 1)), (g, (7, 1)))
        with_spills(fight, rec_at((2, 1)))
        out = wait(fight, b, ScriptedDice({"cell_check": FAIL, "cell_damage": 2}), to=(3, 1))
        text = N.summary(out)
        assert "Bruno" in text and "acid" in text
        assert not any(ch.isdigit() for ch in text) and "turn" not in text.lower()

    def test_dried_in_words(self, tmp_path, make_char, fight):
        """Scenario "Dried in words": the log has a beat that the acid fizzles away."""
        grid = room(tmp_path, OPEN)
        g = ghoul(make_char)
        on_map(fight, grid, (g, (5, 5)))
        with_spills(fight, rec_at((6, 5), left=1))
        out = wait(fight, g)
        assert "the acid fizzles away" in N.beat(out, grid)
        assert "the acid fizzles away" in N.summary(out).lower()

    def test_the_splash_hisses(self, tmp_path, make_char, fight):
        grid = room(tmp_path, OPEN)
        g, b = ghoul(make_char), make_char("B")
        on_map(fight, grid, (g, (5, 5)), (b, (6, 5)))
        out = spit(fight, g, ScriptedDice({"attack": 9, "defense": 1, "damage": 3}))
        assert "the floor hisses with it" in N.summary(out)

    @pytest.mark.parametrize(
        ("to", "check", "words"),
        [
            (None, FAIL, "Bruno burns in the acid under them"),
            ((3, 1), FAIL, "Bruno splashes through the acid, and it eats at them"),
            ((3, 1), MET, "Bruno picks a way through the acid"),
        ],
    )
    def test_the_burns_words(self, tmp_path, make_char, fight, to, check, words):
        grid = room(tmp_path, CORRIDOR)
        g, b = ghoul(make_char), make_char("Bruno")
        on_map(fight, grid, (b, (2, 1)), (g, (7, 1)))
        with_spills(fight, rec_at((2, 1)), rec_at((3, 1)))
        n = 1 if to is None else 2  # the start's check, and the cell entered
        dice = {"cell_check": [check] * n} | ({"cell_damage": [2] * n} if check == FAIL else {})

        out = wait(fight, b, ScriptedDice(dice), to=to or (2, 1))
        text = N.summary(out)
        assert words in text and not any(ch.isdigit() for ch in text), text

