"""Traps that push (hard-course, the `grid-movement` spec): a cell effect's `push`, a fixed direction, the fall it
can end in, the move it interrupts, and the schema's rules for it.

Maps: open rooms written to tmp_path (`room()`) for the plates on the ground, and the gauntlet bits
(tests/fixtures/data/maps/gauntlet_bits.json): "the walkway" (level 1) over "the pit" (level 0); a plate P on 10,5,1
and a plate Q on 14,5,1, both AGI against 7 or pushed 2 south; open air on 13,5,1 and on x 9..16 of row 6, level 1;
spikes on 14,6 and 15,6 of the pit (`shoved` 1d6 piercing). The dice are scripted by name.
"""

from __future__ import annotations

import json

import pytest

from conftest import ScriptedDice, common, use_grid
from fights.engine import events as EV
from fights.engine import narration as N
from fights.engine import paths
from fights.engine import resolve as R
from fights.engine import schema as S

WALL = {"name": "the wall", "tags": ["wall"], "blocks": True}


def plate(dirn: str = "s", cells: int = 2, **extra) -> dict:
    """A spring plate: enter, AGI against 7, pushed `cells` towards `dirn`."""
    eff = {"when": "enter", "check": {"stat": "AGI", "dc": 7}, "push": {"cells": cells, "dir": dirn}, **extra}
    return {"name": "a spring plate", "tags": [], "effects": [eff]}


def room(tmp_path, rows, **legend) -> dict:
    path = tmp_path / f"room{len(list(tmp_path.glob('room*.json')))}.json"
    path.write_text(json.dumps({"name": "Room", "rows": rows, "legend": {"#": WALL, **legend}}), encoding="utf-8")
    return R.load_map(str(path))


OPEN = ["." * 10] * 9
LANE = ["." * 10] * 3 + ["#" * 10] + ["." * 10, "....m.....", ".........."] + ["." * 10] * 2  # a lane on row 4
MUD = {"name": "the mud", "tags": [], "cost": 2}  # under the plate: the way round it costs more than over it


def with_plate(rows: list[str], x: int, y: int, ch: str = "P") -> list[str]:
    rows = list(rows)
    rows[y] = rows[y][:x] + ch + rows[y][x + 1 :]
    return rows


def put(fight, grid, *placed):
    use_grid(fight, grid)
    for c, cell in placed:
        fight.place(c, cell)


def pos(fight, c):
    return R.position(fight.state.view().by_id[R.fid(c)])


def hp(fight, c):
    return R.st(fight.state.view().by_id[R.fid(c)])["hp"]


def move(actor, to, **kw) -> R.Command:
    return R.Command(actor=actor, action=common("wait"), to=to, **kw)


@pytest.fixture
def bits(fight):
    g = R.load_map(str(paths.DATA / "maps" / "gauntlet_bits.json"))
    use_grid(fight, g)
    return g


def up(g, x, y):
    return R.to_cell([x, y, 1], g)


class TestThePush:
    def test_the_spring_plate(self, make_char, fight, tmp_path):
        g = room(tmp_path, with_plate(LANE, 4, 4), P=plate(), m=MUD)
        a, b = make_char("A", {"AGI": 3}), make_char("B")
        put(fight, g, (a, (3, 4)), (b, (8, 4)))
        out = fight.act(R.Command(actor=a, action=common("jab"), target=b, to=(6, 4)), ScriptedDice({"cell_check": 1}))
        assert pos(fight, a) == (4, 6)
        assert out.result == "interrupted"
        assert out.first(EV.Interrupted).during == "move"
        rec = out.first(EV.TerrainEffect)
        assert (rec.push, rec.pushed, rec.push_blocked) == ("s", 2, 0)

    def test_against_the_wall(self, make_char, fight, tmp_path):
        rows = with_plate(with_plate(OPEN, 4, 4), 5, 4, "#")
        g = room(tmp_path, rows, P=plate("e"))
        a = make_char("A", {"AGI": 3})
        put(fight, g, (a, (3, 4)))
        out = fight.act(move(a, (4, 4)), ScriptedDice({"cell_check": 1}))
        assert pos(fight, a) == (4, 4)
        assert N.record(out)["terrain"][0]["push"] == {"dir": "e", "cells": 0, "blocked": 2, "fell": False}

    def test_kept_their_feet(self, make_char, fight, tmp_path):
        g = room(tmp_path, with_plate(LANE, 4, 4), P=plate(), m=MUD)
        a, b = make_char("A", {"AGI": 3}), make_char("B")
        put(fight, g, (a, (3, 4)), (b, (7, 4)))
        dice = ScriptedDice({"cell_check": 9}, otherwise=5, spare=True)
        out = fight.act(R.Command(actor=a, action=common("jab"), target=b, to=(6, 4)), dice)
        assert pos(fight, a) == (6, 4)
        assert out.result != "interrupted"
        assert not out.has(EV.Interrupted)

    def test_a_stay_push(self, make_char, fight, tmp_path):
        g = room(tmp_path, with_plate(OPEN, 4, 4), P=plate("w", 1, when="stay"))
        a = make_char("A", {"AGI": 3})
        put(fight, g, (a, (3, 4)))
        fight.act(move(a, (4, 4)), ScriptedDice({"cell_check": 1}))
        assert pos(fight, a) == (3, 4)  # at the end of the turn, one cell west

    def test_off_the_walkway(self, make_char, fight, bits):
        a = make_char("A", {"AGI": 3})
        put(fight, bits, (a, up(bits, 9, 5)))
        before = hp(fight, a)
        dice = ScriptedDice({"cell_check": 1, "fall_check": 1, "fall_damage": 4})
        out = fight.act(move(a, up(bits, 10, 5)), dice)
        fell = out.first(EV.Fell)
        assert fell is not None and fell.frm == up(bits, 10, 6) and fell.levels == 1
        assert pos(fight, a) == (10, 6)  # the pit below
        assert hp(fight, a) == before - 4
        assert "prone" in R.st(fight.state.view().by_id["A"])["conditions"]

    def test_spikes_below(self, make_char, fight, bits):
        a = make_char("A", {"AGI": 3})
        put(fight, bits, (a, up(bits, 15, 5)))
        before = hp(fight, a)
        dice = ScriptedDice({"cell_check": 1, "fall_check": 10, "fall_damage": 2, "cell_damage": 5})
        out = fight.act(move(a, up(bits, 14, 5)), dice)
        assert pos(fight, a) == (14, 6)
        assert hp(fight, a) == before - 2 - 5
        assert any(r.feature == "the spikes" and r.when == "shoved" for r in out.of(EV.TerrainEffect))

    def test_told(self, make_char, fight, bits):
        a = make_char("Aida", {"AGI": 3})
        put(fight, bits, (a, up(bits, 9, 5)))
        dice = ScriptedDice({"cell_check": 1, "fall_check": 1, "fall_damage": 2})
        words = N.summary(fight.act(move(a, up(bits, 10, 5)), dice))
        assert "Aida is flung off by a spring plate" in words
        assert "Aida is thrown south over the edge" in words
        assert "crashes down to the pit" in words
        assert words.count("crashes down") == 1
        assert not any(ch.isdigit() for ch in words)


class TestTheSchema:
    def test_push_only(self, tmp_path):
        g = room(tmp_path, with_plate(OPEN, 4, 4), P={"name": "a plate", "tags": [], "effects": [
            {"when": "enter", "push": {"cells": 1, "dir": "w"}}]})  # fmt: skip
        assert g["cells"][4, 4]["effects"][0]["push"] == {"cells": 1, "dir": "w"}

    def test_no_chained_pushes(self):
        e = {"name": "a plate", "tags": [], "effects": [{"when": "shoved", "push": {"cells": 1, "dir": "w"}}]}
        assert S.errors(S.LegendEntry, e) == [f"effects: {S.NO_CHAINED_PUSH}"]
