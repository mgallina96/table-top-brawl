"""The AI and the hazards a shove, a drag or a throw puts the target into (ai-hazard-shoves).

R.shove_cells() against real resolve() runs on forks, the "terrain: shoved into" part, the throw's landing and the
drag's end chosen by hazard worth, a push that isn't backing off, and being shoved into a hazard as exposure. The map
is tests/fixtures/data/maps/shove_hazards.json: an open stairwell (2d6 and prone when shoved in), a tall window in
the top wall (blocking, bleeding and 1d6 when slammed into), a low glass table one can land on, and a hidden loose
board.
"""

from __future__ import annotations

import copy
import json

import pytest

from conftest import Dice, common
from fights.engine import ai as AI
from fights.engine import paths
from fights.engine import resolve as R

ENV = {"open"}
MAP = paths.DATA / "maps" / "shove_hazards.json"
STAIRS, WINDOW, GLASS, BOARD = (4, 3), (10, 0), (7, 6), (11, 6)


@pytest.fixture
def g():
    return R.load_map(str(MAP))


@pytest.fixture
def plain(tmp_path):
    """The same room with no cell effects anywhere (the hidden board is plain floor too)."""
    data = json.loads(MAP.read_text(encoding="utf-8"))
    for e in data["legend"].values():
        e.pop("effects", None)
        e.pop("hidden", None)
    path = tmp_path / "shove_hazards_plain.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return R.load_map(str(path))


@pytest.fixture(autouse=True)
def ground():
    saved, traps = list(R.POOL), copy.deepcopy(R.TRAPS)
    R.POOL[:] = []
    yield
    R.POOL[:] = saved
    R.TRAPS.clear()
    R.TRAPS.update(traps)


def put(grid, *placements):
    chars = [c for c, _ in placements]
    for c, cell in placements:
        R.place(c, cell, chars, grid)
    return chars


class Hits:
    """An rng whose first d10 is the top (the attack) and every other draw the lowest: every action hits."""

    def __init__(self):
        self.n = 0

    def randint(self, a, b):
        self.n += 1
        return b if self.n == 1 else a

    def random(self):
        return 0.5


def recorded(monkeypatch, actor, a, target, scene, grid, **kw):
    """The cells resolve() records the target was put on (R.shoved_onto()), on a fork of the scene."""
    copies = R.fork(scene)
    by = {c["name"]: c for c in copies}
    seen = []
    real = R.shoved_onto

    def spy(trail, c, cells):
        cells = [tuple(x) for x in cells]
        if c["name"] == target["name"]:
            seen.extend(cells)
        real(trail, c, cells)

    monkeypatch.setattr(R, "shoved_onto", spy)
    ev = R.resolve(by[actor["name"]], a, by[target["name"]], None, Dice(Hits()), copies, grid=grid, **kw)
    monkeypatch.setattr(R, "shoved_onto", real)
    return seen, R.position(by[target["name"]]), ev


def foreseen(actor, a, target, scene, grid, **kw):
    return [c for c, _ in R.shove_cells(actor, target, a, scene, grid, **kw)]


def value_parts(a, actor, target, scene, grid, **kw):
    parts = []
    score = AI.value(a, actor, target, None, scene, why=parts, grid=grid, **kw)
    return score, parts


def terrain(parts):
    return [(label, x) for label, x in parts if label.startswith(AI.SHOVED_INTO)]


# =========================================================================== the engine helper


class TestShoveCells:
    def test_a_free_push(self, make_char, g, monkeypatch):
        a, b = make_char("A"), make_char("B")
        scene = put(g, (a, (8, 2)), (b, (7, 2)))
        shove2 = dict(common("shove"), push=2)
        cells, end, _ = recorded(monkeypatch, a, shove2, b, scene, g)
        assert foreseen(a, shove2, b, scene, g) == cells == [(6, 2), (5, 2)] and end == (5, 2)
        assert R.position(b) == (7, 2)  # nothing moved

    def test_into_the_stairwell(self, make_char, g, monkeypatch):
        a, b = make_char("A"), make_char("B")
        scene = put(g, (a, (6, 3)), (b, (5, 3)))
        cells, end, ev = recorded(monkeypatch, a, common("shove"), b, scene, g)
        assert foreseen(a, common("shove"), b, scene, g) == cells == [STAIRS] and end == STAIRS
        assert any(r["when"] == "shoved" and r["feature"] == "the open stairwell" for r in ev["terrain"])

    def test_stopped_by_the_window(self, make_char, g, monkeypatch):
        a, b = make_char("A"), make_char("B")
        scene = put(g, (a, (10, 2)), (b, (10, 1)))
        shove2 = dict(common("shove"), push=2)
        cells, end, ev = recorded(monkeypatch, a, shove2, b, scene, g)
        assert R.shove_cells(a, b, shove2, scene, g) == [(WINDOW, True)]
        assert cells == [WINDOW] and end == (10, 1) and ev["against"] == "a tall window"

    def test_stopped_by_a_fighter(self, make_char, g, monkeypatch):
        a, b, c = make_char("A"), make_char("B"), make_char("C")
        scene = put(g, (a, (8, 2)), (b, (7, 2)), (c, (5, 2)))
        shove2 = dict(common("shove"), push=2)
        cells, end, _ = recorded(monkeypatch, a, shove2, b, scene, g)
        assert foreseen(a, shove2, b, scene, g) == cells == [(6, 2)] and end == (6, 2)

    def test_a_drag_default_and_given(self, make_char, plain, monkeypatch):
        a, b = make_char("A"), make_char("B")
        scene = put(plain, (a, (8, 4)), (b, (9, 4)))
        R.relate(a, b, "clinch")
        drag = common("drag")
        cells, end, _ = recorded(monkeypatch, a, drag, b, scene, plain)
        assert foreseen(a, drag, b, scene, plain) == cells and end == cells[-1]
        to = (9, 5)
        assert to in R.drag_paths(a, b, scene, plain, drag["drag"]) and to != R.default_drag(a, b, scene, plain, 2)
        cells, end, _ = recorded(monkeypatch, a, drag, b, scene, plain, to=to)
        assert foreseen(a, drag, b, scene, plain, to=to) == cells and end == cells[-1]
        assert cells[0] == (8, 4)  # the cell the actor left first

    def test_a_throw_default_and_given(self, make_char, g, monkeypatch):
        a, b = make_char("A"), make_char("B")
        scene = put(g, (a, (7, 5)), (b, (8, 5)))
        R.relate(a, b, "clinch")
        throw = common("throw")
        cells, end, _ = recorded(monkeypatch, a, throw, b, scene, g)
        assert foreseen(a, throw, b, scene, g) == cells == [(6, 5)] and end == (6, 5)
        cells, end, _ = recorded(monkeypatch, a, throw, b, scene, g, land=GLASS)
        assert foreseen(a, throw, b, scene, g, land=GLASS) == cells == [GLASS] and end == GLASS

    def test_nothing_moves_a_fixture_or_a_jab(self, make_char, g):
        a, b = make_char("A"), make_char("B")
        scene = put(g, (a, (6, 3)), (b, (5, 3)))
        assert R.shove_cells(a, b, common("jab"), scene, g) == []
        b["fixed"] = True
        assert R.shove_cells(a, b, common("shove"), scene, g) == []


# =========================================================================== the terrain part


class TestShovedInto:
    def test_the_stairwell_behind(self, make_char, g, plain):
        a, b = make_char("A"), make_char("B")
        scene = put(g, (a, (6, 3)), (b, (5, 3)))
        shove = common("shove")
        score, parts = value_parts(shove, a, b, scene, g)
        assert [label for label, _ in terrain(parts)] == ["terrain: shoved into the open stairwell"]
        assert terrain(parts)[0][1] > 0
        put(plain, (a, (6, 3)), (b, (5, 3)))
        assert score > value_parts(shove, a, b, scene, plain)[0]

    def test_not_backing_off(self, make_char):
        a, b = make_char("A"), make_char("B")
        scene = put(R.default_grid(), (a, (4, 4)), (b, (5, 4)))
        assert R.get_range(a, b) == "striking"
        _, parts = value_parts(common("shove"), a, b, scene, None)
        assert all("backing off" not in label for label, _ in parts)

    def test_a_hidden_hazard(self, make_char, g):
        a, b = make_char("A"), make_char("B")
        scene = put(g, (a, (9, 6)), (b, (10, 6)))
        assert foreseen(a, common("shove"), b, scene, g) == [BOARD]
        assert terrain(value_parts(common("shove"), a, b, scene, g)[1]) == []
        R.TRAPS["revealed"].add(BOARD)  # once set off, it is known
        assert terrain(value_parts(common("shove"), a, b, scene, g)[1])

    def test_done_with_them(self, make_char, g):
        a, b = make_char("A"), make_char("B")
        scene = put(g, (a, (6, 3)), (b, (5, 3)))
        R.st(b)["hp"] = 0
        assert AI.lethality_of(a) == "down" and AI.done_with(b, "down")
        assert terrain(value_parts(common("shove"), a, b, scene, g)[1]) == []

    def test_an_ally_is_not_shoved_in_for_gain(self, make_char, g):
        a, b = make_char("A"), make_char("B")
        scene = put(g, (a, (6, 3)), (b, (5, 3)))
        sides = {"A": "red", "B": "red"}
        _, parts = value_parts(common("shove"), a, b, scene, g, sides=sides)
        assert any(label.startswith(AI.SHOVED_INTO) and x < 0 for label, x in parts)

    def test_the_wall_and_what_it_does(self, make_char, g, plain):
        a, b = make_char("A"), make_char("B")
        put(g, (a, (10, 2)), (b, (10, 1)))
        h, slammed, name = AI.push_harm((10, 2), b, 1, [a, b], g)
        assert slammed and h > 0 and name == "a tall window"
        assert AI.push_harm((10, 2), b, 1, [a, b], plain) == (0.0, True, None)

    def test_chosen_for_a_str_5_sheet(self, make_char, g):
        a, b = make_char("A", {"STR": 5}), make_char("B")
        scene = put(g, (a, (6, 3)), (b, (5, 3)))
        ranked = AI.suggest(a, scene, ENV, grid=g, deep=True)
        top = [r["action"]["id"] for r in ranked if r.get("simulated")]
        assert "shove" in top
        assert ranked[0]["action"]["id"] == "shove" and ranked[0]["target"] is b


# =========================================================================== landing and drag cells


class TestLandAndDrag:
    def throws(self, a, scene, g):
        throw = next(x for x in R.all_actions(a) if x["id"] == "throw")
        return [m for m in AI.moves(a, scene, [throw], ENV, scene, grid=g) if m.action is throw]

    def test_thrown_into_the_glass(self, make_char, g):
        a, b = make_char("A"), make_char("B")
        scene = put(g, (a, (7, 5)), (b, (8, 5)))
        R.relate(a, b, "clinch")
        assert GLASS in R.land_cells(a, b, scene, g) and R.land_cells(a, b, scene, g)[0] != GLASS
        [m] = self.throws(a, scene, g)
        assert m.land == GLASS
        ranked = AI.suggest(a, scene, ENV, grid=g, deep=False)
        throw = next(r for r in ranked if r["action"]["id"] == "throw")
        assert throw["land"] == GLASS
        assert any(label == "terrain: shoved into a low glass table" for label, _ in throw["parts"])

    def test_plain_floor_all_round(self, make_char, g):
        a, b = make_char("A"), make_char("B")
        scene = put(g, (a, (3, 6)), (b, (4, 6)))
        R.relate(a, b, "clinch")
        [m] = self.throws(a, scene, g)
        assert m.land is None
        ranked = AI.suggest(a, scene, ENV, grid=g, deep=False)
        assert next(r for r in ranked if r["action"]["id"] == "throw")["land"] is None

    def test_a_drag_to_the_stairwell(self, make_char, g):
        a, b = make_char("A"), make_char("B")
        scene = put(g, (a, (5, 3)), (b, (6, 3)))
        R.relate(a, b, "clinch")
        drag = next(x for x in R.all_actions(a) if x["id"] == "drag")
        [m] = [m for m in AI.moves(a, scene, [drag], ENV, scene, grid=g) if m.action is drag]
        assert m.to is not None
        assert any(g["cells"][c]["name"] == "the open stairwell" for c in foreseen(a, drag, b, scene, g, to=m.to))
        assert R.why_not(drag, a, b, ENV, None, scene, to=m.to, grid=g) is None


# =========================================================================== exposure


class TestShovedIntoExposure:
    def test_back_to_the_window(self, make_char, g):
        a, e = make_char("A"), make_char("E")
        scene = put(g, (a, (7, 2)), (e, (10, 2)))
        rows = AI.pushers([e], scene, g)
        assert rows and rows[0][0] is e
        risk, name = AI.shove_exposure(a, (10, 1), rows, scene, g)
        assert risk > 0 and name == "a tall window"
        assert AI.shove_exposure(a, (10, 3), rows, scene, g) == (0.0, None)
        jab = common("jab")
        foes, threats = [e], {id(e): AI.threat(e)}
        kw = dict(grid=g, run_from=(7, 2), foes=foes, threats=threats)
        with AI.at(a, (10, 1), scene):
            by_window = AI.place_score(jab, a, e, scene, None, **kw)
        with AI.at(a, (10, 3), scene):
            by_floor = AI.place_score(jab, a, e, scene, None, **kw)
        assert by_window < by_floor
        best = AI.suggest(a, scene, ENV, grid=g, deep=False)[0]
        assert best["to"] is None or tuple(best["to"]) != (10, 1)

    def test_the_part_names_the_hazard(self, make_char, g):
        a, e = make_char("A"), make_char("E")
        scene = put(g, (a, (10, 1)), (e, (10, 2)))  # standing with their back to the window
        jab = next(x for x in R.all_actions(a) if x["id"] == "jab")
        moved = [m for m in AI.moves(a, scene, [jab], ENV, scene, grid=g) if m.action is jab and m.to is not None]
        assert moved
        parts = dict(p for m in moved for p in m.extra)
        assert parts.get(AI.SHOVE_RISK + " a tall window", 0) > 0  # stepping away from the window is a gain

    def test_nothing_on_a_map_without_effects(self, make_char, plain):
        a, e = make_char("A"), make_char("E")
        scene = put(plain, (a, (7, 2)), (e, (10, 2)))
        assert AI.shove_exposure(a, (10, 1), AI.pushers([e], scene, plain), scene, plain) == (0.0, None)
