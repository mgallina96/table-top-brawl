"""An aimed area's precision (area-precision): the distance rule shared with jumps, the check before the contest, the
landing off the mark, the `precision` of actions and objects, a spread area's shells, the record and the words, the
AI's worth over the landings, the aiming line on the fight screen, the editor's forms.

Maps are open rooms written to tmp_path; fighters are synthetic sheets placed with `put()`; the dice are scripted by
name.
"""

from __future__ import annotations

import copy
import json

import pytest

from conftest import ScriptedDice, always, status, use_grid
from fights.engine import ai as AI
from fights.engine import events as EV
from fights.engine import narration as N
from fights.engine import resolve as R
from fights.engine import schema as S
from test_editor import data  # noqa: F401  (a fixture)
from test_editor_presenter import action_node, editor
from test_editor_presenter_more import object_node

WIDE = ["." * 48] * 21  # room enough for a shot 40 cells long and its spread


def room(tmp_path, rows=WIDE) -> dict:
    path = tmp_path / "wide.json"
    path.write_text(json.dumps({"name": "Wide", "rows": rows, "legend": {}}), encoding="utf-8")
    return R.load_map(str(path))


def put(fight, grid, *placed):
    """Each (fighter, cell) placed on `grid`, in order."""
    use_grid(fight, grid)
    for c, cell in placed:
        fight.place(c, cell)


def mortar(shape="burst", **kw) -> dict:
    """A burst of one thrown far: TEC against AGI, 1d6 on a hit."""
    area = {"shape": shape, "size": 1} | ({"aim_range": 45} if shape == "burst" else {})
    a = {
        "id": "mortar",
        "name": "mortar",
        "category": "strike",
        "target": "area",
        "area": area,
        "cost": 0,
        "roll": {"attack": "TEC", "defense": "AGI"},
        "on_hit": [{"step": "damage", "dice": "1d6"}],
        "source": "common",
    }
    a.update(kw)
    return a


def act(fight, actor, a, dice, **kw):
    return fight.act(R.Command(actor=actor, action=a, **kw), dice)


def square(x0, y0, x1, y1) -> set:
    return {(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)}


# =========================================================================== the distance rule


class TestTheRule:
    def test_near_and_far(self):
        assert [R.precision_dc(d) for d in (2, 12, 24, 40)] == [6, 11, 13, 16]
        assert [R.precision_spread(d) for d in (2, 12, 24, 40)] == [1, 1, 3, 5]

    def test_jumps_unchanged(self):
        assert R.jump_dcs(3)[1] == 8
        assert [R.jump_dcs(n)[1] for n in range(1, 5)] == [2 + 2 * n for n in range(1, 5)]  # as before the change


# =========================================================================== the check


class TestTheCheck:
    def test_on_the_mark(self, make_char, fight, tmp_path):
        g = room(tmp_path)
        a, b = make_char("A", {"TEC": 9}), make_char("B")
        put(fight, g, (a, (6, 10)), (b, (18, 10)))
        dice = ScriptedDice({"area_precision": 3, "attack": 1, "defense": 10})  # 12 against 11
        out = act(fight, a, mortar(), dice, aim=(18, 10))
        struck = out.first(EV.AreaStruck)
        assert struck.precision["ok"] and struck.precision["roll"] == 12 and struck.precision["need"] == 11
        assert struck.landed == struck.aim == (18, 10)
        assert struck.origin == (18, 10) and struck.caught == ("B",)

    def _wide(self, make_char, fight, tmp_path):
        g = room(tmp_path)
        a, b, c = make_char("A"), make_char("B"), make_char("C")
        put(fight, g, (a, (6, 10)), (b, (27, 7)), (c, (30, 10)))
        return a

    def test_wide_of_the_mark(self, make_char, fight, tmp_path):
        a = self._wide(make_char, fight, tmp_path)
        dice = ScriptedDice({"area_precision": 2, "area_scatter": 1, "attack": 5, "defense": 5})  # 7 against 13
        out = act(fight, a, mortar(), dice, aim=(30, 10))
        struck = out.first(EV.AreaStruck)
        assert not struck.precision["ok"] and (struck.precision["roll"], struck.precision["need"]) == (7, 13)
        scatter = next(x for x in dice.asked if x.name == "area_scatter")
        assert scatter.spec == "1d48"  # every cell within 3 of 30,10 but it: 7 x 7 - 1
        assert struck.aim == (30, 10) and struck.landed == (27, 7)  # the first of them in reading order
        assert set(struck.cells) == square(26, 6, 28, 8)
        assert struck.caught == ("B",)

    def test_the_dice_order(self, make_char, fight, tmp_path):
        a = self._wide(make_char, fight, tmp_path)
        dice = ScriptedDice({"area_precision": 2, "area_scatter": 1, "attack": 5, "defense": 5})
        act(fight, a, mortar(), dice, aim=(30, 10))
        assert [x.name for x in dice.asked] == ["area_precision", "area_scatter", "attack", "defense"]

    def test_a_cone_doesnt_drift(self, make_char, fight, tmp_path):
        g = room(tmp_path)
        a, b = make_char("A"), make_char("B")
        put(fight, g, (a, (6, 10)), (b, (7, 10)))
        dice = ScriptedDice({"attack": 5, "defense": 5})
        out = act(fight, a, mortar("cone"), dice, aim=(8, 10))
        assert "area_precision" not in [x.name for x in dice.asked]
        assert out.first(EV.AreaStruck).precision is None


# =========================================================================== the modifiers


class TestModifiers:
    def test_a_scoped_weapon(self, make_char, fight, tmp_path):
        g = room(tmp_path)
        rifle = {"name": "rifle", "tags": ["ranged"], "damage": "1d8", "precision": 2}
        a = make_char("A", starting_status=status(holding=copy.deepcopy(rifle)))
        b = make_char("B")
        put(fight, g, (a, (6, 10)), (b, (10, 10)))
        dice = ScriptedDice({"area_precision": 10, "attack": 5, "defense": 5})
        out = act(fight, a, mortar(precision=-1), dice, aim=(10, 10))
        parts = out.first(EV.AreaStruck).precision["parts"]
        assert ["rifle precision", 2] in parts and ["precision", -1] in parts
        assert out.first(EV.AreaStruck).precision["roll"] == 10 + 5 + 2 - 1

    def test_out_of_range(self):
        assert any("precision" in e for e in S.action_errors(mortar(precision=9)))
        assert not S.action_errors(mortar(precision=5))


# =========================================================================== every shell rolls


class TestShells:
    def test_two_shells_one_wide(self, make_char, fight, tmp_path):
        g = room(tmp_path)
        a, b, c = make_char("A"), make_char("B"), make_char("C")
        put(fight, g, (a, (6, 10)), (b, (18, 10)), (c, (18, 4)))
        shells = mortar(hits=2, spread=True)
        dice = ScriptedDice(
            {"area_precision": [10, 1], "area_scatter": 1, "attack": [1, 1], "defense": always(10)}
        )  # 15 against 11, then 6 against 13 (18,4 is 12 cells off too)
        out = act(fight, a, shells, dice, aim=(18, 10), aims=((18, 10), (18, 4)))
        first, second = out.of(EV.AreaStruck)
        assert first.precision["ok"] and first.landed == (18, 10)
        assert not second.precision["ok"] and second.aim == (18, 4) and second.landed == (17, 3)
        assert [x.name for x in dice.asked if x.name.startswith("area_")] == [
            "area_precision",
            "area_precision",
            "area_scatter",
        ]


# =========================================================================== the record and the words


class TestWords:
    def test_off_the_mark_in_words(self, make_char, fight, tmp_path):
        g = room(tmp_path)
        a, b = make_char("Aida"), make_char("Bruno")
        put(fight, g, (a, (2, 10)), (b, (26, 10)))
        # within 3 of 26,10 in reading order: three rows of 7, then 23,10 and 24,10 (the 23rd), two cells off
        dice = ScriptedDice({"area_precision": 1, "area_scatter": 23, "attack": 5})
        out = act(fight, a, mortar(), dice, aim=(26, 10))
        struck = out.first(EV.AreaStruck)
        assert struck.landed == (24, 10) and struck.landed != struck.aim
        summary = N.summary(out)
        assert "Aida's mortar lands wide" in summary
        assert not any(ch.isdigit() for ch in summary)
        record = N.record(out)
        assert record["area"]["aim"] == [26, 10] and record["area"]["landed"] == [24, 10]
        assert "precision 6 vs 13" in N.beat(out)


# =========================================================================== the AI


class TestAI:
    def _scene(self, fight, me_id="A"):
        scene = fight.state.view().fighters
        return scene, next(x for x in scene if R.fid(x) == me_id)

    def _worth(self, parts) -> float:
        return sum(x for _, x in parts)

    def test_a_sure_throw(self, make_char, fight, tmp_path):
        g = room(tmp_path)
        a, b = make_char("A", {"TEC": 9}, side="red"), make_char("B", side="blue")
        put(fight, g, (a, (2, 10)), (b, (6, 10)))
        scene, me = self._scene(fight)
        burst = mortar()
        assert AI.landing_odds(burst, me, None, (6, 10), g) == (1.0, [])  # d10 + 9 against 10: always
        kw = {"aim": (6, 10), "sides": None, "lethal": None, "grid": g, "weights": None}
        assert self._worth(AI.area_parts(burst, me, None, scene, **kw)) == pytest.approx(
            self._worth(AI.area_parts_at(burst, me, None, scene, **kw))
        )

    def test_a_wild_shot_near_friends(self, make_char, fight, tmp_path):
        g = room(tmp_path)
        a = make_char("A", {"TEC": 1}, side="red")
        b, ally = make_char("B", side="blue"), make_char("C", side="red")
        put(fight, g, (a, (2, 10)), (b, (42, 10)), (ally, (45, 10)))
        scene, me = self._scene(fight)
        burst = mortar(precision=-5)
        p, wide = AI.landing_odds(burst, me, None, (42, 10), g)
        assert p == 0 and 0 < len(wide) <= AI.PRECISION_SAMPLE
        assert wide == AI.landing_odds(burst, me, None, (42, 10), g)[1]  # the same sample for the same aim
        kw = {"aim": (42, 10), "sides": None, "lethal": None, "grid": g, "weights": None}
        wild = self._worth(AI.area_parts(burst, me, None, scene, **kw))
        sure = self._worth(AI.area_parts_at(burst, me, None, scene, **kw))  # as if it landed on the aim for sure
        assert wild < sure


# =========================================================================== the fight screen


@pytest.mark.tui_fight
class TestAiming:
    def test_a_long_shot(self, make_char, tmp_path):
        import asyncio  # noqa: PLC0415

        from conftest import initiative  # noqa: PLC0415
        from fight_harness import fight_app, settled, start  # noqa: PLC0415
        from test_fight import choose, on_map_in  # noqa: PLC0415
        from test_jumping import details  # noqa: PLC0415

        path = tmp_path / "wide.json"
        path.write_text(json.dumps({"name": "Wide", "rows": ["." * 48] * 7, "legend": {}}), encoding="utf-8")
        shot = mortar(description="lobs a shell")
        a = make_char("A", {"TEC": 9}, actions=[shot])
        b = make_char("B")
        chars = on_map_in(str(path), (a, 2, 3), (b, 42, 3))
        app = fight_app(chars, map_path=str(path))
        app.dice = initiative(chars, (9, 1))

        async def go():
            async with app.run_test(size=(180, 60)) as pilot:
                await start(app, pilot)
                await choose(app, pilot, "mortar")
                app.board.map_pick((42, 3))
                await settled(pilot)
                assert app.aim == (42, 3)
                assert "precision 40%, spread 5" in details(app)  # d10 + 9 against 16, 40 cells off

        asyncio.run(go())


# =========================================================================== the editor


class TestEditor:
    def test_a_precise_rifle(self, data):
        h = editor(data)
        h.tree_to("tree", object_node(h, "pistol"))  # the fixtures' gun stands in for the sniper rifle
        h.set_field("f-precision", "2")
        h.press("ctrl+s")
        saved = json.loads((data / "objects" / "objects.json").read_text(encoding="utf-8"))
        assert next(o for o in saved["objects"] if o["name"] == "pistol")["precision"] == 2

    def test_back_to_zero(self, data):
        h = editor(data)
        h.tree_to("tree", action_node(h, "lob_firebomb"))
        h.set_field("f-precision", "2")
        assert h.presenter.model.action["precision"] == 2
        h.set_field("f-precision", "0")
        h.press("ctrl+s")
        saved = json.loads((data / "common_actions" / "actions.json").read_text(encoding="utf-8"))
        lob = next(a for a in saved["actions"] if a["id"] == "lob_firebomb")
        assert "precision" not in lob
