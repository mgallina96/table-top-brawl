"""Sliding, dark and soft ground (terrain-slide-dark-soft): the engine's rules, the narration and the AI's view.

The maps are tests/fixtures/data/maps/: slide_floor.json (a polished court that slides, ropes with a `shoved`
effect), dark_room.json (a dark map lit by one hanging bulb, a chimney in its way) and soft_mat.json (a mat with
`soft: 2`, padded ring ropes with `soft: 1` and a `shoved` 1d4). The dice are scripted by name (ScriptedDice).
"""

from __future__ import annotations

import copy
import json
import re

import pytest

from conftest import use_grid, ScriptedDice, common, Ground, rec, clinch
from fights.engine import ai as AI
from fights.engine import paths
from fights.engine import resolve as R
from fights.ui import mapview as MV

MAPS = paths.DATA / "maps"
BOTTLE = {"name": "beer bottle", "tags": ["light", "throwable", "breakable"]}


@pytest.fixture(autouse=True)
def ground(fight):
    return Ground(fight)


def grid(name: str) -> dict:
    return R.load_map(str(MAPS / f"{name}.json"))


def variant(tmp_path, name: str, **changes) -> dict:
    """The fixture map `name` with top-level keys changed (None removes one), as another file."""
    data = json.loads((MAPS / f"{name}.json").read_text(encoding="utf-8"))
    for k, v in changes.items():
        if v is None:
            data.pop(k, None)
        else:
            data[k] = v
    path = tmp_path / f"{name}_variant.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return R.load_map(str(path))


def put(g, *placements):
    chars = [c for c, _ in placements]
    for c, cell in placements:
        R.place_scene(c, cell, chars, g)
    return chars


def parts_of(ev: dict) -> list:
    return [list(p) for p in ev["defense_parts"]]


# =========================================================================== sliding ground


class TestSlide:
    def test_across_the_court(self, make_char):
        g = grid("slide_floor")
        a, b = make_char("A"), make_char("Bo")
        scene = put(g, (a, (2, 2)), (b, (3, 2)))  # the polished court on 4..6,2, plain floor on 7,2
        use_grid(a.session, g)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("shove"), target=b, others=scene),
                ScriptedDice({"attack": 6, "defense": 5}),
            )
        )
        assert ev["result"] in ("hit", "crit")
        assert R.position(b) == (7, 2)  # pushed onto 4,2, then three cells further
        assert ev["slid"] == [[5, 2], [6, 2], [7, 2]] and ev["slid_on"] == "the polished court"
        assert ev["pushed"] == 1 and "push_blocked" not in ev
        assert "Bo skids across the polished court" in ev["summary"]
        assert not re.search(r"\d", ev["summary"])
        assert "slides 3 more cells" in ev["beat"]

    def test_into_the_ropes(self, make_char):
        g = grid("slide_floor")
        a, b = make_char("A"), make_char("Bo")
        scene = put(g, (a, (2, 4)), (b, (3, 4)))  # the court on 4..5,4, the ropes on 6,4
        rng = ScriptedDice(
            {"attack": 6, "defense": 5, "cell_damage": 3}
        )  # the shove's attack and defense, then the ropes' 1d4
        use_grid(a.session, g)
        ev = rec(a.session.resolve(R.Command(actor=a, action=common("shove"), target=b, others=scene), rng))
        assert R.position(b) == (5, 4)  # stopped next to the ropes
        assert [r["feature"] for r in ev["terrain"]] == ["the ropes"] and ev["terrain"][0]["damage"] == 3
        assert R.st(b)["hp"] == R.st(b)["max_hp"] - 3
        assert ev["against"] == "the ropes" and R.has(b, "cornered")

    def test_the_cap(self, make_char):
        g = grid("slide_floor")
        a, b = make_char("A"), make_char("Bo")
        scene = put(g, (a, (2, 3)), (b, (3, 3)))  # six sliding cells on 4..9,3
        use_grid(a.session, g)
        a.session.resolve(
            R.Command(actor=a, action=common("shove"), target=b, others=scene),
            ScriptedDice({"attack": 6, "defense": 5}),
        )
        assert R.position(b) == (4 + R.SLIDE_MAX, 3)

    def test_walking_is_unchanged(self, make_char, tmp_path):
        g = grid("slide_floor")
        plain = variant(
            tmp_path,
            "slide_floor",
            legend={
                **json.loads((MAPS / "slide_floor.json").read_text(encoding="utf-8"))["legend"],
                "s": {"name": "the polished court", "tags": []},
            },
        )
        a = make_char("A", speed=4)
        put(g, (a, (3, 3)))
        on_court = R.reachable(a, [a], g)
        put(plain, (a, (3, 3)))
        assert on_court == R.reachable(a, [a], plain)
        put(g, (a, (3, 3)))
        use_grid(a.session, g)
        a.session.resolve(R.Command(actor=a, action=common("wait"), others=[a], to=(5, 3)), ScriptedDice())
        assert R.position(a) == (5, 3)

    def test_everyone_sees_the_same_way(self, make_char):
        g = grid("slide_floor")
        a, b = make_char("A"), make_char("Bo")
        scene = put(g, (a, (2, 4)), (b, (3, 4)))
        way = R.push_way((2, 4), b, 1, scene, g)
        assert way == R.PushWay([(4, 4), (5, 4)], (6, 4), 1)
        assert R.shove_cells(a, b, common("shove"), scene, g) == [((4, 4), False), ((5, 4), False), ((6, 4), True)]
        assert MV.push_cells((2, 4), b, scene, g, 1) == [(4, 4), (5, 4)]

    def test_a_fighter_stops_the_slide(self, make_char):
        g = grid("slide_floor")
        a, b, c = make_char("A"), make_char("Bo"), make_char("Cy")
        scene = put(g, (a, (2, 2)), (b, (3, 2)), (c, (6, 2)))
        assert R.push_way((2, 2), b, 1, scene, g) == R.PushWay([(4, 2), (5, 2)], None, 1)


# =========================================================================== darkness


def thrower(make_char, g, at, target_at):
    a = make_char("Aida", current={"holding": dict(BOTTLE)})
    b = make_char("Bo")
    put(g, (a, at), (b, target_at))
    return a, b


class TestDark:
    def test_lit_cells(self):
        g = grid("dark_room")
        lit = R.lit_cells(g)
        assert g["dark"] and (3, 2) in lit and (1, 1) in lit and (5, 4) in lit
        assert (3, 4) not in lit  # in the bulb's reach, but the chimney is in the way
        assert (8, 5) not in lit and (6, 2) not in lit  # beyond its reach
        assert R.dark_at((8, 5), g) == R.DARK_DEFENSE == 2 and R.dark_at((3, 1), g) == 0

    def test_a_bottle_into_the_dark(self, make_char):
        g = grid("dark_room")
        a, b = thrower(make_char, g, (4, 5), (8, 5))
        use_grid(a.session, g)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("throw_object"), target=b, others=[a, b]),
                ScriptedDice({"attack": 5, "defense": 5}),
            )
        )
        assert ["in the dark", 2] in parts_of(ev) and ev["dark"] is True
        assert sum(x for _, x in ev["defense_parts"]) == ev["defense_roll"]
        if ev["result"] == "miss":
            assert "Bo is hard to make out in the dark" in ev["summary"]
        assert not re.search(r"\d", ev["summary"])

    def test_under_the_bulb(self, make_char):
        g = grid("dark_room")
        a, b = thrower(make_char, g, (8, 1), (4, 1))
        use_grid(a.session, g)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("throw_object"), target=b, others=[a, b]),
                ScriptedDice({"attack": 5, "defense": 5}),
            )
        )
        assert "dark" not in ev and all(lab != "in the dark" for lab, _ in ev["defense_parts"])

    def test_behind_the_chimney(self, make_char):
        g = grid("dark_room")
        a, b = thrower(make_char, g, (7, 4), (3, 4))
        use_grid(a.session, g)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("throw_object"), target=b, others=[a, b]),
                ScriptedDice({"attack": 5, "defense": 5}),
            )
        )
        assert ["in the dark", 2] in parts_of(ev)

    def test_close_in_the_dark(self, make_char):
        g = grid("dark_room")
        a, b = make_char("A"), make_char("Bo")
        scene = put(g, (a, (7, 5)), (b, (8, 5)))
        use_grid(a.session, g)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("jab"), target=b, others=scene),
                ScriptedDice({"attack": 1, "defense": 10}),
            )
        )
        assert "dark" not in ev and all(lab != "in the dark" for lab, _ in ev["defense_parts"])

    def test_a_lit_map(self, make_char, tmp_path):
        g = variant(tmp_path, "dark_room", dark=None)
        assert not g["dark"] and R.lit_cells(g)  # the bulb still lights cells (for the drawing)
        a, b = thrower(make_char, g, (4, 5), (8, 5))
        use_grid(a.session, g)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("throw_object"), target=b, others=[a, b]),
                ScriptedDice({"attack": 5, "defense": 5}),
            )
        )
        assert "dark" not in ev and R.dark_at((8, 5), g) == 0


# =========================================================================== soft ground


class TestSoft:
    def test_thrown_onto_the_mat(self, make_char):
        g = grid("soft_mat")
        a, b = make_char("A"), make_char("Bo")
        scene = put(g, (a, (2, 3)), (b, (1, 3)))
        clinch(a, b)
        assert R.land_cells(a, b, scene, g)[0] == (3, 3)  # behind the thrower: the mat
        use_grid(a.session, g)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("throw"), target=b, others=scene),
                ScriptedDice({"attack": 6, "defense": 4, "damage": 5}),
            )
        )
        assert ev["result"] == "hit" and ev["landed"] == [3, 3]
        assert ev["damage"] == 3 and ev["cushioned"] == "the mat"
        assert R.st(b)["hp"] == R.st(b)["max_hp"] - 3
        assert re.search(r"the mat takes the sting out of it for Bo\b", ev["summary"], re.IGNORECASE)
        assert not re.search(r"\d", ev["summary"])

    def test_thrown_onto_the_floor(self, make_char):
        g = grid("soft_mat")
        a, b = make_char("A"), make_char("Bo")
        scene = put(g, (a, (2, 3)), (b, (1, 3)))
        clinch(a, b)
        use_grid(a.session, g)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("throw"), target=b, others=scene, land=(2, 4)),
                ScriptedDice({"attack": 6, "defense": 4, "damage": 5}),
            )
        )
        assert ev["landed"] == [2, 4] and ev["damage"] == 5 and "cushioned" not in ev

    @pytest.mark.parametrize(("die", "dealt"), [(3, 2), (1, 0)])
    def test_padded_ropes(self, make_char, die, dealt):
        g = grid("soft_mat")
        a, b = make_char("A"), make_char("Bo")
        scene = put(g, (a, (6, 3)), (b, (7, 3)))  # the ropes on 8,3 behind Bo
        rng = ScriptedDice({"attack": 6, "defense": 5, "cell_damage": die})
        use_grid(a.session, g)
        ev = rec(a.session.resolve(R.Command(actor=a, action=common("shove"), target=b, others=scene), rng))
        [fx] = ev["terrain"]
        assert fx["feature"] == "the ring ropes" and fx["damage"] == dealt and fx["cushioned"]
        assert R.st(b)["hp"] == R.st(b)["max_hp"] - dealt

    def test_struck_while_standing_on_it(self, make_char):
        g = grid("soft_mat")
        a, b = make_char("A"), make_char("Bo")
        scene = put(g, (a, (6, 2)), (b, (5, 2)))  # Bo on the mat
        use_grid(a.session, g)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("jab"), target=b, others=scene),
                ScriptedDice({"attack": 6, "defense": 4, "damage": 3}),
            )
        )
        assert ev["damage"] == 3 and "cushioned" not in ev

    def test_soft_and_slide_fields(self):
        from fights.engine import schema

        bad = {"name": "R", "rows": ["m."], "legend": {"m": {"name": "a mat", "soft": 3}}}
        assert "soft" in schema.map_error(bad)
        hidden = {
            "name": "a plate",
            "tags": [],
            "hidden": True,
            "effects": [{"when": "enter", "conditions": ["prone"]}],
        }
        for extra in ({"slide": True}, {"soft": 1}):
            bad = {"name": "R", "rows": ["p."], "legend": {"p": {**hidden, **extra}}}
            assert "a hidden entry must look like floor" in schema.map_error(bad)
        assert (
            schema.map_error(
                {
                    "name": "R",
                    "rows": ["m."],
                    "dark": True,
                    "legend": {"m": {"name": "a mat", "soft": 2, "slide": True}},
                }
            )
            is None
        )


# =========================================================================== the AI


def value_parts(a, actor, target, scene, g, **kw):
    parts = []
    score = AI.value(a, actor, target, None, scene, why=parts, grid=g, **kw)
    return score, parts


class TestAI:
    def test_a_slide_into_the_ropes(self, make_char):
        g = grid("slide_floor")
        a, b = make_char("A"), make_char("B")
        scene = put(g, (a, (2, 4)), (b, (3, 4)))
        _, parts = value_parts(common("shove"), a, b, scene, g)
        terrain = [(label, x) for label, x in parts if label.startswith(AI.SHOVED_INTO)]
        assert [label for label, _ in terrain] == [f"{AI.SHOVED_INTO} the ropes"] and terrain[0][1] > 0
        h, slammed, name = AI.push_harm((2, 4), b, 1, scene, g)
        assert h > 0 and slammed and name == "the ropes"

    def test_out_of_the_light(self, make_char):
        g = grid("dark_room")
        shooter = make_char(
            "S", speed=1, current={"holding": {"name": "crossbow", "tags": ["ranged"], "damage": "1d8"}}
        )
        R.place_scene(shooter, (8, 3), [], g)
        foes, threats = [shooter], {id(shooter): AI.threat(shooter)}
        lit, unlit = (3, 1), (3, 5)  # both 5 from the shooter, in their sight, no cover
        assert R.cell_dist((8, 3), lit) == R.cell_dist((8, 3), unlit)
        assert R.sees((8, 3), lit, g) and R.sees((8, 3), unlit, g)
        assert R.dark_at(lit, g) == 0 and R.dark_at(unlit, g) == R.DARK_DEFENSE
        assert AI.exposure(unlit, foes, threats, grid=g) < AI.exposure(lit, foes, threats, grid=g)

    def test_aiming_into_the_dark(self, make_char):
        g = grid("dark_room")
        a = make_char("A", current={"holding": dict(BOTTLE)})
        b, c = make_char("B"), make_char("C")
        scene = put(g, (a, (6, 3)), (b, (2, 1)), (c, (2, 5)))  # both 4 away; B under the bulb, C in the dark
        throw = common("throw_object")
        assert R.shot_dark(throw, a, c, g) == 2 and R.shot_dark(throw, a, b, g) == 0
        assert AI.value(throw, a, c, None, scene, grid=g) < AI.value(throw, a, b, None, scene, grid=g)

    def test_not_onto_the_mat(self, make_char):
        g = grid("soft_mat")
        a, b = make_char("A"), make_char("B")
        scene = put(g, (a, (2, 3)), (b, (1, 3)))
        clinch(a, b)
        throw = next(x for x in R.all_actions(a) if x["id"] == "throw")
        mat, floor = (3, 3), (2, 4)
        assert {mat, floor} <= set(R.land_cells(a, b, scene, g))
        assert value_parts(throw, a, b, scene, g, land=floor)[0] > value_parts(throw, a, b, scene, g, land=mat)[0]
        [m] = [m for m in AI.moves(a, scene, [throw], {"open"}, scene, grid=g) if m.action is throw]
        assert m.land is not None and R.soft_at(m.land, g) == 0


# =========================================================================== the drawing


def cell_style(text, g, cell) -> str:
    x, y = cell
    at = y * (2 * g["w"] + 1) + 2 * x
    return str(next(s.style for s in text.spans if s.start == at))


class TestDrawing:
    def test_unlit_cells_are_dimmer(self, tmp_path):
        dark, lit = grid("dark_room"), variant(tmp_path, "dark_room", dark=None)
        on_dark, on_lit = MV.map_text(dark, [], tileset="dark"), MV.map_text(lit, [], tileset="dark")
        assert cell_style(on_dark, dark, (8, 5)) != cell_style(on_lit, lit, (8, 5))  # no light reaches it
        assert cell_style(on_dark, dark, (3, 1)) == cell_style(on_lit, lit, (3, 1))  # under the bulb
        assert "unlit" in MV.legend_text(dark, [], None, {}, 80, tileset="dark").plain
        assert "unlit" not in MV.legend_text(lit, [], None, {}, 80, tileset="dark").plain

    def test_terrain_marks(self):
        slide, soft = grid("slide_floor"), grid("soft_mat")
        assert MV.terrain_mark(slide["cells"][(4, 2)]) == " (slides)"
        assert MV.terrain_mark(soft["cells"][(3, 2)]) == " (soft 2)"
        assert "the mat (soft 2)" in MV.legend_text(soft, [], None, {}, 80).plain

    def test_the_push_preview_slides(self, make_char):
        g = grid("slide_floor")
        a, b = make_char("A"), make_char("Bo")
        scene = put(g, (a, (2, 2)), (b, (3, 2)))
        assert MV.push_cells((2, 2), b, scene, g, 1) == [(4, 2), (5, 2), (6, 2), (7, 2)]
