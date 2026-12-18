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
from fights.present.map import draw as PM_DRAW
from fights.engine import ai as AI
from fights.engine import paths
from fights.engine import light as LT
from fights.engine import resolve as R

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
        assert PM_DRAW.push_cells((2, 4), b, scene, g, 1) == [(4, 4), (5, 4)]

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
        assert g["dark"] and (3, 2) in lit and (1, 1) in lit and (5, 2) in lit
        assert (3, 4) not in lit  # in the bulb's reach, but the chimney is in the way
        # web-dynamic-lighting: the rays from 5,4 and from 2,3 to the bulb pass exactly through the chimney's corner;
        # the clear side lets the light through
        assert (5, 4) in lit and (2, 3) in lit and (4, 3) in lit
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


# =========================================================================== the light model (web-dynamic-lighting)

ROOM_W, ROOM_H = 21, 11  # a walled room: floor from 1,1 to 19,9


def lit_room(tmp_path, *lights: tuple[int, int], cover: dict | None = None, dark: bool = True) -> dict:
    """A dark walled room with a `light: 3` lamp on each of `lights`, and `cover` ({cell: 1 or 2}) crates."""
    rows = [list("#" * ROOM_W)] + [list("#" + "." * (ROOM_W - 2) + "#") for _ in range(ROOM_H - 2)]
    rows.append(list("#" * ROOM_W))
    for x, y in lights:
        rows[y][x] = "L"
    for (x, y), k in (cover or {}).items():
        rows[y][x] = str(k)
    data = {
        "name": "Lit Room",
        "rows": ["".join(r) for r in rows],
        "legend": {
            "#": {"name": "the wall", "tags": ["wall"], "blocks": True},
            ".": {"name": "the floor", "tags": []},
            "L": {"name": "a lamp", "tags": [], "light": 3},
            "1": {"name": "a crate", "tags": [], "blocks": True, "opaque": False, "cover": 1},
            "2": {"name": "a shelf", "tags": [], "blocks": True, "opaque": False, "cover": 2},
        },
    } | ({"dark": True} if dark else {})
    path = tmp_path / f"lit_room_{len(lights)}_{len(cover or {})}.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return R.load_map(str(path))


class TestLightModel:
    def test_past_the_old_square(self, tmp_path):
        """Scenario "Past the old square": a `light: 3` at 5,5: 9,5 lit (about 0.123), 10,5 unlit (about 0.069)."""
        g = lit_room(tmp_path, (5, 5))
        levels = LT.light_levels(g)
        assert levels[(9, 5)] == pytest.approx(0.123, abs=5e-4)
        assert levels[(10, 5)] == pytest.approx(0.069, abs=5e-4)
        assert (9, 5) in R.lit_cells(g) and (10, 5) not in R.lit_cells(g)

    def test_the_squares_corner(self, tmp_path):
        """Scenario "The square's corner": 8,8 is lit (about 0.107)."""
        g = lit_room(tmp_path, (5, 5))
        assert LT.light_levels(g)[(8, 8)] == pytest.approx(0.107, abs=5e-4)
        assert (8, 8) in R.lit_cells(g)

    def test_two_lights_add_up(self, tmp_path):
        """Scenario "Two lights add up": lights at 5,5 and 15,5 light 10,5 together (about 0.137)."""
        alone = LT.light_levels(lit_room(tmp_path, (5, 5)))[(10, 5)]
        assert alone < LT.LIT_LEVEL
        g = lit_room(tmp_path, (5, 5), (15, 5))
        assert LT.light_levels(g)[(10, 5)] == pytest.approx(0.137, abs=5e-4)
        assert (10, 5) in R.lit_cells(g)

    @pytest.mark.parametrize(("cover", "level", "lit"), [(1, 0.145, True), (2, 0.067, False)])
    def test_cover_dims_the_light(self, tmp_path, cover, level, lit):
        """Scenarios "Low cover lets light through" (cover 1: 8,5 lit at about 0.145) and "High cover keeps it out"
        (cover 2: unlit at about 0.067)."""
        g = lit_room(tmp_path, (5, 5), cover={(6, 5): cover})
        assert LT.light_levels(g)[(8, 5)] == pytest.approx(level, abs=5e-4)
        assert ((8, 5) in R.lit_cells(g)) is lit

    def test_an_object_doesnt_shade_itself(self, tmp_path):
        """Scenario "An object doesn't shade itself": a row of shelves (cover 2) on row 4 from 4,4 to 11,4 and a light
        on 12,5: the far shelf sees the light whole (its ray runs along the row), a floor cell behind the row doesn't,
        and a crate against the row's end is an object of its own, which the shelves shade."""
        g = lit_room(tmp_path, (12, 5), cover={(3, 4): 1, **{(x, 4): 2 for x in range(4, 12)}})
        groups = g["cover_groups"]
        assert len({groups[(x, 4)] for x in range(4, 12)}) == 1 and groups[(3, 4)] != groups[(4, 4)]
        assert LT.visibility(g, (4, 4), (12, 5)) == 1.0
        assert LT.visibility(g, (8, 3), (12, 5)) == pytest.approx(LT.COVER_PASS[2] ** 3)  # through three shelves
        assert LT.visibility(g, (3, 4), (12, 5)) < LT.COVER_PASS[2]

    def test_fighters_cast_no_shadow(self, tmp_path, make_char):
        """Scenario "Fighters cast no shadow for the rules": a fighter on 6,5 between the light and B on 8,5: B's
        cell is lit, and a bottle thrown at B from 4 cells away has no darkness part."""
        g = lit_room(tmp_path, (5, 5))
        a = make_char("Aida", current={"holding": dict(BOTTLE)})
        b, c = make_char("Bo"), make_char("Cy")
        put(g, (a, (12, 5)), (b, (8, 5)), (c, (6, 5)))
        assert (8, 5) in R.lit_cells(g) and R.dark_at((8, 5), g) == 0
        assert R.shot_dark(common("throw_object"), a, b, g) == 0

    def test_the_traversal(self):
        """A ray's cells in order; exactly through a corner, the corner's two sides as one group, then the diagonal
        cell (the shader's traversal)."""
        assert list(LT.between((0, 0), (2, 2))) == [((1, 0), (0, 1)), ((1, 1),), ((2, 1), (1, 2))]
        assert list(LT.between((0, 0), (3, 0))) == [((1, 0),), ((2, 0),)]
        assert list(LT.between((0, 0), (1, 2))) == [((0, 1),), ((1, 1),)]
        assert list(LT.between((0, 0), (1, 1))) == [((1, 0), (0, 1))]
        assert list(LT.between((4, 4), (4, 4))) == []

    def test_through_a_corner(self, tmp_path):
        """Scenario "Through a corner": a wall on one side of the corner lets the light by, walls on both stop it."""
        one = lit_room(tmp_path, (5, 5), cover={})
        one["opaque"] = one["opaque"] | {(6, 5)}
        assert LT.visibility(one, (6, 6), (5, 5)) == 1.0  # the diagonal neighbour: 6,5 walled, 5,6 clear
        both = dict(one, opaque=one["opaque"] | {(5, 6)})
        assert LT.visibility(both, (6, 6), (5, 5)) == 0.0
        assert LT.visibility(both, (7, 7), (5, 5)) == 0.0

    def test_the_model_sent(self):
        """The numbers the web client is told are the engine's."""
        assert LT.MODEL == {"reach": 3.5, "core": 0.6, "cover_pass": {"1": 0.65, "2": 0.3}, "lit_level": 0.1}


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
        on_dark, on_lit = PM_DRAW.map_text(dark, [], tileset="dark"), PM_DRAW.map_text(lit, [], tileset="dark")
        assert cell_style(on_dark, dark, (8, 5)) != cell_style(on_lit, lit, (8, 5))  # no light reaches it
        assert cell_style(on_dark, dark, (3, 1)) == cell_style(on_lit, lit, (3, 1))  # under the bulb
        assert "unlit" in PM_DRAW.legend_text(dark, [], None, {}, 80, tileset="dark").plain
        assert "unlit" not in PM_DRAW.legend_text(lit, [], None, {}, 80, tileset="dark").plain

    def test_terrain_marks(self):
        slide, soft = grid("slide_floor"), grid("soft_mat")
        assert PM_DRAW.terrain_mark(slide["cells"][(4, 2)]) == " (slides)"
        assert PM_DRAW.terrain_mark(soft["cells"][(3, 2)]) == " (soft 2)"
        assert "the mat (soft 2)" in PM_DRAW.legend_text(soft, [], None, {}, 80).plain

    def test_the_push_preview_slides(self, make_char):
        g = grid("slide_floor")
        a, b = make_char("A"), make_char("Bo")
        scene = put(g, (a, (2, 2)), (b, (3, 2)))
        assert PM_DRAW.push_cells((2, 2), b, scene, g, 1) == [(4, 2), (5, 2), (6, 2), (7, 2)]


def test_a_faint_share_left_out(tmp_path):
    """Scenario "A faint share left out": a `light: 20` on an open 80 x 3 map: a cell whose falloff alone is under
    LIT_LEVEL / 50 gets no share, though the light reaches it; a nearer one gets its falloff."""
    rows = ["L" + "." * 79, "." * 80, "." * 80]
    data = {"name": "Hall", "rows": rows, "legend": {".": {"name": "the floor", "tags": []},
            "L": {"name": "a beacon", "tags": [], "light": 20}}, "dark": True}  # fmt: skip
    path = tmp_path / "hall.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    g = R.load_map(str(path))
    levels = LT.light_levels(g)
    far = next(x for x in range(1, 80) if 0 < LT.falloff(x, 20) < LT.FALLOFF_FLOOR)
    assert far < LT.LIGHT_REACH * 20
    assert (far, 0) not in levels
    assert levels[(far - 5, 0)] == pytest.approx(LT.falloff(far - 5, 20))
    assert LT.FALLOFF_FLOOR == pytest.approx(LT.LIT_LEVEL / 50)
