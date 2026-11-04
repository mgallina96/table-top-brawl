"""Grid features: positional requirements (`self_near`, `target_near`, scene tags from the map), objects lying on
cells (pick-up by reach, drops, throws, `far`), flanking, drag, charge, shoves into a wall, throw landing, and what
the analysis and the CLI make of them.

The default arena is 10x10: walls on the border, a door (`exit`) at 4,9; the floor is x and y 1..8."""

from __future__ import annotations

import json
import re

import pytest

from fights.engine import balance as B
from fights.engine import paths
from fights.engine import resolve as R
from fights.engine.steps import query as Q
from fights.engine import schema as S
from conftest import (
    Ground,
    ScriptedDice,
    action,
    common,
    use_grid,
    working,
    rec,
    Events,
    clinch,
    end_grapples,
    arrange,
    tweak,
)


def put(c, x, y, *others, grid=None):
    R.place_scene(c, (x, y), others, grid)


def write_map(tmp_path, rows, legend=None, tags=None, name="Room"):
    path = tmp_path / "room.json"
    data = {
        "name": name,
        "rows": rows,
        "legend": legend or {"#": {"name": "the wall", "tags": ["wall"], "blocks": True}},
    }
    if tags is not None:
        data["tags"] = tags
    path.write_text(json.dumps(data), encoding="utf-8")
    return R.load_map(path)


@pytest.fixture
def ground(monkeypatch, tmp_path, fight):
    return Ground(fight)


def digits_outside_names(ev: dict) -> str:
    text = ev["summary"]
    for word in (ev["actor"], ev.get("target") or "", ev["action_name"], ev.get("description") or ""):
        if word:
            text = text.replace(word, "")
    return text


# =========================================================================== near a feature


class TestNear:
    def test_wall_slam_needs_a_wall_behind_the_defender(self, make_char):
        a, b = make_char("A"), make_char("B")
        put(a, 4, 4)
        put(b, 5, 4, a)
        clinch(a, b)
        slam = common("wall_slam")
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=slam, target=b, others=(), env=set()))
            == "defender isn't next to a wall"
        )
        put(a, 2, 4, b)  # next to the wall: x = 0 is the wall, 1 is next to it
        R.move_to(b, (1, 4))
        clinch(a, b)
        assert R.why_not(a.session.state, R.Command(actor=a, action=slam, target=b, others=(), env=set())) is None

    def test_standing_on_the_feature_counts_and_neighbours_too(self, make_char):
        g = R.default_grid()
        a = make_char("A")
        put(a, 1, 1)
        assert R.near(a, "wall", g) and R.near(a, "wall")
        put(a, 4, 4)
        assert not R.near(a, "wall", g)
        put(a, 4, 8)  # the door at 4,9 is a neighbour
        assert R.near(a, "exit", g)
        assert not R.near(make_char("Nobody"), "wall", g)  # not placed

    def test_bark_rub_needs_a_tree(self, make_char, tmp_path):
        a, b = make_char("A"), make_char("B")
        put(a, 4, 4)
        put(b, 5, 4, a)
        clinch(a, b)
        rub = common("bark_rub")
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=rub, target=b, others=(), env=set()))
            == "not next to a tree"
        )
        grove = write_map(
            tmp_path,
            ["#####", "#.T.#", "#...#", "#####"],
            {
                "#": {"name": "the wall", "tags": ["wall"], "blocks": True},
                "T": {"name": "an oak", "tags": ["tree"], "blocks": True},
            },
        )
        put(a, 2, 2, grid=grove)
        put(b, 3, 2, a, grid=grove)
        clinch(a, b)
        use_grid(a.session, grove)
        assert R.why_not(a.session.state, R.Command(actor=a, action=rub, target=b, others=(), env=set())) is None

    def test_env_tag_is_no_longer_read_for_walls(self, make_char):
        a, b = make_char("A"), make_char("B")
        put(a, 4, 4)
        put(b, 5, 4, a)
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=common("press"), target=b, others=(), env={"wall"}))
            == "defender isn't next to a wall"
        )

    def test_map_tags_are_scene_tags(self, make_char, tmp_path):
        a, b = make_char("A"), make_char("B")
        dim = write_map(tmp_path, ["....", "...."], tags=["blinding"])
        put(a, 1, 0, grid=dim)
        put(b, 2, 0, a, grid=dim)
        dirt = common("throw_dirt")
        use_grid(a.session, dim)
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=dirt, target=b, others=(), env=set())) is None
        )  # no --env needed
        use_grid(a.session, R.default_grid())
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=dirt, target=b, others=(), env=set()))
            == "scene has no 'blinding' (pass --env)"
        )

    def test_unplaced_fighters_are_never_near_anything(self, make_char):
        a = make_char("A")
        assert R.near_problem(a, ["exit"], "actor", R.default_grid()) == "not next to an exit"

    def test_the_shipped_data_uses_the_new_keys(self):
        by_id = {a["id"]: a for a in R.common_actions()}
        assert by_id["wall_slam"]["requires"]["target_near"] == ["wall"]
        assert by_id["press"]["requires"]["target_near"] == ["wall"]
        assert by_id["bark_rub"]["requires"]["self_near"] == ["tree"]
        assert by_id["flee"]["requires"]["self_near"] == ["exit"]
        assert not any(a.get("requires", {}).get("env_tag") in ("wall", "tree", "open") for a in by_id.values())


# =========================================================================== fleeing through the door


class TestFlee:
    def test_flee_needs_an_exit(self, make_char):
        a, b = make_char("A"), make_char("B")
        put(a, 3, 3)
        put(b, 6, 3, a)
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=common("flee"), target=b, others=(), env=set()))
            == "not next to an exit"
        )
        put(a, 4, 8, b)
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=common("flee"), target=b, others=(), env=set()))
            is None
        )

    def test_someone_in_reach_still_blocks_it(self, make_char):
        a, b = make_char("A"), make_char("B")
        put(a, 4, 8)
        put(b, 5, 8, a)
        assert R.why_not(
            a.session.state, R.Command(actor=a, action=common("flee"), target=b, others=(), env=set())
        ).startswith("actor is within reach of")

    def test_run_to_the_door_then_flee(self, make_char):
        a, b = make_char("A"), make_char("B")
        put(a, 4, 5)
        put(b, 4, 2, a)
        flee = common("flee")
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=flee, target=b, others=(), env=set()))
            == "not next to an exit"
        )
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=flee, target=b, others=(), to=(4, 8), env=set()))
            is None
        )  # next to the door after the free move
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=flee, target=b, others=[a, b], to=(4, 8)),
                ScriptedDice({"attack": 10, "defense": 1}),
            )
        )
        assert ev["result"] in ("hit", "crit") and ev["fled"]
        assert R.position(a) is None
        assert "A:fled" in ev["flags"]


# =========================================================================== objects on cells


BOTTLE = {"name": "beer bottle", "tags": ["light", "swingable", "throwable", "breakable"]}


class TestObjects:
    def test_spawn_puts_objects_on_cells(self, ground, fight):
        o = fight.spawn_object("beer bottle", at=(2, 1))
        assert o[0]["at"] == [2, 1] and list(fight.state.ground) == o
        first, second = fight.spawn_object("chair", 2)
        g = R.default_grid()
        assert not R.blocking(g, first["at"]) and not R.blocking(g, second["at"])
        assert first["at"] != second["at"]  # one object per free cell nearest the centre
        assert max(abs(first["at"][0] - 4.5), abs(first["at"][1] - 4.5)) <= 1

    def test_spawn_refuses_a_wall(self, ground, fight):
        with pytest.raises(SystemExit, match="not a floor cell"):
            fight.spawn_object("beer bottle", at=(0, 0))

    def test_templates_have_no_cell(self):
        assert R.check_object({"name": "x", "tags": [], "at": [1, 1]}) is None  # a ground object may
        assert S.check_object({"name": "x", "at": [1, 1]}, template=True) == "templates can't have 'at'"
        assert "at" in str(S.check_object({"name": "x", "at": [-1, 1]}))
        assert all("at" not in o for o in R.common_objects())

    def test_old_pool_files_get_cells_on_load(self, ground, tmp_path, fight):
        folder = tmp_path / "old"
        folder.mkdir()
        (folder / R.STATE).write_text(
            json.dumps({"status": {}, "ground": [dict(BOTTLE), dict(BOTTLE), dict(BOTTLE, at=[2, 2])]}),
            encoding="utf-8",
        )
        old = R.open_fight(folder)
        assert old.state.ground[2]["at"] == [2, 2]
        cells = [tuple(o["at"]) for o in old.state.ground]
        assert len(set(cells)) == 3 and all(not R.blocking(R.default_grid(), c) for c in cells)

    def test_pick_up_needs_the_object_in_reach(self, make_char, ground, fight):
        a = make_char("A")
        put(a, 2, 4)
        fight.set_ground([*fight.state.ground, dict(BOTTLE, at=[6, 4])])
        bottle = fight.state.ground[-1]
        pick = common("pick_up")
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=pick, object=bottle, others=(), env=set()))
            == "beer bottle is out of reach"
        )
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=pick, object=bottle, others=(), to=(4, 4), env=set()))
            == "beer bottle is out of reach"
        )
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=pick, object=bottle, others=(), to=(5, 4), env=set()))
            is None
        )  # walk next to it first
        ev = rec(
            a.session.resolve(R.Command(actor=a, action=pick, object=bottle, others=[a], to=(5, 4)), ScriptedDice())
        )
        assert R.st(a)["holding"]["name"] == "beer bottle" and "at" not in R.st(a)["holding"]
        assert list(fight.state.ground) == [] and ev["moved"]["to"] == [5, 4]

    def test_pick_up_from_a_neighbouring_cell(self, make_char, ground, fight):
        a = make_char("A")
        put(a, 3, 3)
        fight.set_ground([*fight.state.ground, dict(BOTTLE, at=[4, 4]), dict(BOTTLE, at=[3, 3])])
        near, same = fight.state.ground[-2:]
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=common("pick_up"), object=near, others=(), env=set()))
            is None
        )
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=common("pick_up"), object=same, others=(), env=set()))
            is None
        )

    def test_a_new_scene_object_with_a_cell_is_checked_too(self, make_char, ground):
        a = make_char("A")
        put(a, 2, 2)
        assert (
            R.why_not(
                a.session.state,
                R.Command(actor=a, action=common("pick_up"), object=dict(BOTTLE, at=[7, 7]), others=(), env=set()),
            )
            == "beer bottle is out of reach"
        )
        assert (
            R.why_not(
                a.session.state, R.Command(actor=a, action=common("pick_up"), object=dict(BOTTLE), others=(), env=set())
            )
            is None
        )  # no cell: wherever they are

    def test_dropped_objects_land_on_the_holders_cell(self, make_char, ground, fight):
        a = make_char("A")
        put(a, 3, 5)
        R.st(a)["holding"] = dict(BOTTLE)
        with working(fight) as scene:
            R.apply(scene.by_id["A"], "prone", Events())
        assert R.st(a)["holding"] is None and fight.state.ground[0]["at"] == [3, 5]

    def test_a_thrown_object_lands_on_the_targets_cell(self, make_char, ground, fight):
        a, b = make_char("A"), make_char("B")
        put(a, 2, 4)
        put(b, 6, 4, a)
        R.st(a)["holding"] = dict(BOTTLE)
        throw = common("throw_object")
        assert R.why_not(a.session.state, R.Command(actor=a, action=throw, target=b, others=(), env=set())) is None
        a.session.resolve(
            R.Command(actor=a, action=throw, target=b, others=[a, b]), ScriptedDice({"attack": 1, "defense": 10})
        )  # a miss: it lands there all the same
        assert [o["at"] for o in fight.state.ground] == [[6, 4]]

    def test_a_throw_reaches_six_cells(self, make_char, ground):
        a, b = make_char("A"), make_char("B")
        put(a, 1, 4)
        put(b, 8, 4, a)  # 7 cells
        R.st(a)["holding"] = dict(BOTTLE)
        throw = common("throw_object")
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=throw, target=b, others=(), env=set()))
            == "too far to throw"
        )
        R.move_to(b, (7, 4))  # 6 cells
        assert R.why_not(a.session.state, R.Command(actor=a, action=throw, target=b, others=(), env=set())) is None

    def test_the_far_modifier_for_a_shot_from_afar(self, make_char, ground):
        a, b = make_char("A"), make_char("B")
        put(a, 1, 4)
        put(b, 8, 4, a)  # 7 cells
        sling = {"name": "sling", "tags": ["ranged", "light"], "range_mod": {"far": -2, "apart": -1, "clinch": -5}}
        R.st(a)["holding"] = sling
        shoot = common("shoot")
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=shoot, target=b, others=[a, b]), ScriptedDice({"attack": 5, "defense": 5})
            )
        )
        assert ev["range_mod"] == -2  # far takes precedence over apart
        R.move_to(b, (4, 4))  # 3 cells: apart
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=shoot, target=b, others=[a, b]), ScriptedDice({"attack": 5, "defense": 5})
            )
        )
        assert ev["range_mod"] == -1
        assert R.range_mod(sling, a, b) == -1
        assert S.check_object({"name": "sling", "range_mod": {"far": -2}}) is None
        assert "range_mod" in S.check_object({"name": "sling", "range_mod": {"distant": -2}})

    def test_cli_spawn_at_and_listings(self, capsys, tmp_path, monkeypatch):
        fight = tmp_path / "bar"
        assert R.main(["--fight", str(fight), "spawn", "beer bottle", "--at", "2,1"]) == 0
        out = json.loads(capsys.readouterr().out)
        assert out["pool"][0]["at"] == [2, 1]
        assert R.main(["--fight", str(fight), "objects"]) == 0
        assert json.loads(capsys.readouterr().out)["ground"][0]["at"] == [2, 1]
        assert R.main(["--fight", str(fight), "pool"]) == 0
        assert json.loads(capsys.readouterr().out)["objects"][0]["at"] == [2, 1]
        assert json.loads((fight / R.STATE).read_text())["ground"][0]["at"] == [2, 1]
        with pytest.raises(SystemExit, match="not a floor cell"):
            R.main(["--fight", str(fight), "spawn", "beer bottle", "--at", "0,0"])

    def test_cli_status_lists_the_ground(self, capsys, make_char, tmp_path):
        a = make_char("A")
        fight = tmp_path / "bar"
        fight.mkdir()
        (fight / R.STATE).write_text(json.dumps({"status": {}, "ground": [dict(BOTTLE, at=[3, 3])]}), encoding="utf-8")
        assert R.main(["--fight", str(fight), "status", a["_path"]]) == 0
        assert json.loads(capsys.readouterr().out)["_ground"][0]["at"] == [3, 3]

    def test_each_fight_its_own_ground(self, tmp_path, fight):
        one = R.open_fight(tmp_path / "a")
        one.set_ground([*one.state.ground, dict(BOTTLE, at=[3, 3])])
        assert list(R.open_fight(tmp_path / "b").state.ground) == []
        assert [o["name"] for o in R.open_fight(tmp_path / "a").state.ground] == [BOTTLE["name"]]


# =========================================================================== flanking


JAB = action(range=["striking"], damage="1d4", damage_stat="STR")
SIDES = {"A": "us", "F": "us", "G": "us", "D": "them"}


def jab_roll(attacker, defender, others, sides=SIDES):
    attacker.session.set_sides(sides)
    return rec(
        attacker.session.resolve(
            R.Command(actor=attacker, action=JAB, target=defender, others=[attacker, defender, *others]),
            ScriptedDice({"attack": 5, "defense": 5}, otherwise=1),
        )
    )


class TestFlanking:
    @pytest.fixture
    def trio(self, make_char):
        a, d, f = make_char("A"), make_char("D"), make_char("F")
        put(a, 2, 3)
        put(d, 3, 3, a)
        put(f, 5, 5, a, d)
        return a, d, f

    def test_pincer(self, trio):
        a, d, f = trio
        base = jab_roll(a, d, [f])
        assert "flanked_by" not in base
        R.move_to(f, (4, 3))  # opposite the attacker
        flanked = jab_roll(a, d, [f])
        assert flanked["flanked_by"] == "F"
        assert flanked["attack_roll"] == base["attack_roll"] + 1
        assert "caught between" in flanked["beat"] and "F" in flanked["beat"]

    @pytest.mark.parametrize("cell", [(4, 2), (4, 4)])
    def test_the_two_cells_beside_the_opposite_one_count(self, trio, cell):
        a, d, f = trio
        R.move_to(f, cell)
        assert jab_roll(a, d, [f])["flanked_by"] == "F"

    @pytest.mark.parametrize("cell", [(2, 4), (3, 2), (3, 4), (2, 2)])
    def test_side_by_side_is_not_flanking(self, trio, cell):
        a, d, f = trio
        R.move_to(f, cell)
        assert "flanked_by" not in jab_roll(a, d, [f])

    def test_an_ally_who_cannot_act_does_not_flank(self, trio):
        a, d, f = trio
        R.move_to(f, (4, 3))
        R.st(f)["hp"] = 0
        R.st(f)["conditions"]["down"] = None
        assert "flanked_by" not in jab_roll(a, d, [f])

    def test_an_enemy_or_a_stranger_does_not_flank(self, trio):
        a, d, f = trio
        R.move_to(f, (4, 3))
        assert "flanked_by" not in jab_roll(a, d, [f], sides={"A": "us", "F": "them", "D": "them"})
        assert "flanked_by" not in jab_roll(a, d, [f], sides={})  # nobody is anybody's ally

    def test_it_does_not_stack(self, trio, make_char):
        a, d, f = trio
        g = make_char("G")
        R.move_to(f, (4, 3))
        put(g, 4, 2, a, d, f)
        base_roll = jab_roll(a, d, [f])["attack_roll"]
        both = jab_roll(a, d, [f, g])
        assert both["attack_roll"] == base_roll  # one bonus whoever stands there
        R.leave_grid(f)
        assert jab_roll(a, d, [g])["attack_roll"] == base_roll

    def test_only_opposed_attacks_on_an_adjacent_defender(self, trio):
        a, d, f = trio
        R.move_to(f, (4, 3))
        assert R.flank_ally(a, d, [a, d, f], SIDES) is f
        R.move_to(d, (3, 5))
        assert R.flank_ally(a, d, [a, d, f], SIDES) is None  # not next to each other any more

    def test_odds_take_the_bonus(self, trio):
        a, d, f = trio
        sc = {"actor": a, "defender": d}
        plain = B.roll_bonuses(JAB, sc)
        assert B.roll_bonuses(JAB, sc, flanked=True) == (plain[0] + 1, plain[1])
        assert B.odds(plain[0] + 1, plain[1])[0] > B.odds(*plain)[0]


# =========================================================================== drag


class TestDrag:
    @pytest.fixture
    def clinched(self, make_char):
        a, b = make_char("A"), make_char("B")
        put(a, 3, 4)
        put(b, 4, 4, a)
        clinch(a, b)
        return a, b

    def test_the_common_action(self):
        drag = common("drag")
        assert (drag["range"], Q.drag(drag), drag["cost"], Q.attack(drag), Q.defense(drag)) == (
            ["clinch"],
            2,
            2,
            "STR",
            "STR|AGI",
        )
        assert "self_type" not in drag.get("requires", {})  # humanoids and beasts both
        assert S.action_errors({k: v for k, v in drag.items() if k != "source"}) == []

    def test_a_hit_carries_the_defender_along_and_keeps_the_clinch(self, clinched):
        a, b = clinched
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("drag"), target=b, others=[a, b], to=(1, 4)),
                ScriptedDice({"attack": 10, "defense": 1}),
            )
        )
        assert R.position(a) == (1, 4) and R.position(b) == (2, 4)  # the cell A left last
        assert R.band_between(a, b) == "clinch" and R.band_between(b, a) == "clinch"
        assert ev["dragged"]["to"] == [1, 4] and ev["moved"]["dragging"] == "B"
        assert ev["dragged"]["place"] == {"rel": "by", "name": "the wall", "at": [0, 0]}
        assert "A hauls B toward the wall" in ev["summary"]  # A ends by the wall

    def test_pins_and_holds_survive_the_drag(self, clinched):
        a, b = clinched
        arrange(b, pinned_by="A")
        R.st(b)["conditions"]["prone"] = None
        arrange(b, submission_hold={"by": "A", "action": "choke", "name": "choke", "escape_penalty": 1, "hold": {}})
        a.session.resolve(
            R.Command(actor=a, action=common("drag"), target=b, others=[a, b], to=(3, 2)),
            ScriptedDice({"attack": 10, "defense": 1}),
        )
        assert R.pinned_by(b) == "A" and R.has(b, "pinned")
        assert R.hold_on(b)["holder"] == "A"
        assert R.dist(a, b) == 1

    def test_a_miss_moves_nobody(self, clinched):
        a, b = clinched
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("drag"), target=b, others=[a, b], to=(1, 4)),
                ScriptedDice({"attack": 1, "defense": 10}),
            )
        )
        assert ev["result"] == "miss" and "dragged" not in ev
        assert (R.position(a), R.position(b)) == ((3, 4), (4, 4))

    def test_where_to(self, clinched, make_char):
        a, b = clinched
        drag = common("drag")
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=drag, target=b, others=(), to=(1, 4), env=set()))
            is None
        )
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=drag, target=b, others=(), to=(6, 4), env=set()))
            == "can't drag to 6,4: too far"
        )
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=drag, target=b, others=(), to=(0, 4), env=set()))
            == "can't drag to 0,4: blocked"
        )
        c = make_char("C")
        put(c, 2, 4, a, b)
        assert (
            R.why_not(
                a.session.state, R.Command(actor=a, action=drag, target=b, others=[a, b, c], to=(2, 4), env=set())
            )
            == "can't drag to 2,4: taken by C"
        )
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=drag, target=b, others=(), env=set())) is None
        )  # no cell given: the engine picks

    def test_the_default_cell_is_far_and_by_a_wall(self, clinched):
        a, b = clinched
        cell = R.default_drag(a, b, [a, b], R.default_grid(), 2)
        assert R.drag_steps(R.drag_paths(a, b, [a, b], R.default_grid(), 2), cell) == 2
        assert R.near_cell(cell, "wall", R.default_grid())
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("drag"), target=b, others=[a, b]),
                ScriptedDice({"attack": 10, "defense": 1}),
            )
        )
        assert ev["dragged"]["to"] == list(cell)

    def test_not_while_pinned_and_a_drag_needs_a_clinch(self, clinched, make_char):
        a, b = clinched
        arrange(a, pinned_by="B")
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=common("drag"), target=b, others=(), env=set()))
            == "actor is pinned"
        )
        end_grapples(a, b)
        assert R.why_not(
            a.session.state, R.Command(actor=a, action=common("drag"), target=b, others=(), env=set())
        ).startswith("wrong range")

    def test_schema(self):
        base = {k: v for k, v in common("drag").items() if k != "source"}
        assert S.action_errors(tweak(base, "drag", cells=0)) == ["on_hit[0] drag: cells must be an integer >= 1"]
        assert S.action_errors(dict(base, range=["striking"]))  # needs a clinch
        assert S.action_errors(tweak(base, "push", cells=1))  # a drag and a push don't combine
        assert S.action_errors(tweak(base, roll={"charge": "yes"})) == ["roll.charge must be true or false"]


# =========================================================================== charge


class TestCharge:
    def tackle(self, make_char, start, target, to=None):
        a, b = make_char("A"), make_char("B")
        put(a, *start)
        put(b, *target, a)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("tackle"), target=b, others=[a, b], to=to),
                ScriptedDice({"attack": 9, "defense": 5, "damage": 2}),
            )
        )
        return ev

    def test_a_straight_run_up_adds_one_to_attack_and_damage(self, make_char):
        plain = self.tackle(make_char, (3, 4), (5, 4))  # one step to close in: no run
        run = self.tackle(make_char, (2, 4), (5, 4), to=(3, 4))  # two steps, straight, next to B
        assert "charged" not in plain and run["charged"] is True
        assert run["attack_roll"] == plain["attack_roll"] + 1
        assert run["damage"] == plain["damage"] + 1
        assert "charges" in run["beat"]

    def test_a_diagonal_run_counts(self, make_char):
        assert self.tackle(make_char, (2, 2), (5, 5), to=(3, 3))["charged"] is True

    def test_no_run_up_no_charge(self, make_char):
        assert "charged" not in self.tackle(make_char, (3, 4), (4, 4))  # starts next to them

    def test_a_bent_run_is_no_charge(self, make_char):
        assert "charged" not in self.tackle(make_char, (2, 2), (5, 4), to=(3, 3))

    def test_the_actions_that_charge(self):
        assert Q.charge(common("tackle"))
        lunge = [a for t in R.common_creatures() for a in t["actions"] if a["id"] == "lunge"]
        assert lunge and all(Q.charge(a) for a in lunge)
        ram = next(
            a
            for a in json.loads((paths.FIGHTERS / "pete_rammer.json").read_text(encoding="utf-8"))["actions"]
            if a["id"] == "ram"
        )
        assert Q.charge(ram)

    def test_odds_count_the_run_up_of_the_scenario(self):
        sc = B.scenario(common("tackle"), B.baseline(5), B.baseline(5))
        assert sc["to"] is not None and "a straight run-up of 2 cells" in sc["notes"]
        assert B.roll_bonuses(common("tackle"), sc)[0] == 5 - 1 + 1  # STR 5, to_hit -1, charge +1
        assert B.analyze(common("tackle"), n=20)["blocked"] is None


# =========================================================================== shoved into a wall, thrown to the ground


BAR = {
    "#": {"name": "the wall", "tags": ["wall"], "blocks": True},
    "B": {"name": "the bar", "tags": ["wall", "bar"], "blocks": True},
    "x": {"name": "a pillar", "tags": ["pillar"], "blocks": True},
}


class TestDrivenBack:
    def duel(self, make_char, tmp_path, rows, a_at, b_at):
        g = write_map(tmp_path, rows, BAR)
        a, b = make_char("A"), make_char("B")
        put(a, *a_at, grid=g)
        put(b, *b_at, a, grid=g)
        return g, a, b

    def test_shoved_into_the_bar(self, make_char, tmp_path):
        g, a, b = self.duel(make_char, tmp_path, ["#####", "#..B#", "#####"], (1, 1), (2, 1))
        use_grid(a.session, g)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("shove"), target=b, others=[a, b]),
                ScriptedDice({"attack": 10, "defense": 1}),
            )
        )
        assert R.position(b) == (2, 1) and ev["push_blocked"] == 1
        assert ev["against"] == "the bar" and R.has(b, "cornered")
        assert "B:driven_back" in ev["flags"] and "cornered" in ev["target_conditions"]
        assert "A drives B back against the bar" in ev["summary"]
        assert "is driven back" not in ev["summary"] and "backed against the wall" not in ev["summary"]
        assert not re.search(r"\d", ev["summary"])

    def test_pushed_part_of_the_way_still_counts(self, make_char, tmp_path):
        g, a, b = self.duel(make_char, tmp_path, ["######", "#..B.#", "######"], (1, 1), (2, 1))
        shove2 = tweak(common("shove"), "push", cells=2)
        use_grid(a.session, g)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=shove2, target=b, others=[a, b]), ScriptedDice({"attack": 10, "defense": 1})
            )
        )
        assert R.position(b) == (2, 1) and ev["against"] == "the bar"

    def test_a_blocking_cell_that_is_no_wall_only_stops_them(self, make_char, tmp_path):
        g, a, b = self.duel(make_char, tmp_path, ["#####", "#..x#", "#####"], (1, 1), (2, 1))
        use_grid(a.session, g)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("shove"), target=b, others=[a, b]),
                ScriptedDice({"attack": 10, "defense": 1}),
            )
        )
        assert ev["push_blocked"] == 1 and "against" not in ev and not R.has(b, "cornered")
        assert not any("driven_back" in f for f in ev["flags"])

    def test_stopped_by_a_fighter_is_not_driven_back(self, make_char, tmp_path):
        g, a, b = self.duel(make_char, tmp_path, ["#####", "#...#", "#####"], (1, 1), (2, 1))
        c = make_char("C")
        put(c, 3, 1, a, b, grid=g)
        use_grid(a.session, g)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("shove"), target=b, others=[a, b, c]),
                ScriptedDice({"attack": 10, "defense": 1}),
            )
        )
        assert ev["push_blocked"] == 1 and "against" not in ev

    def test_a_push_into_the_arena_wall(self, make_char):
        a, b = make_char("A"), make_char("B")
        put(a, 3, 1)
        put(b, 2, 1, a)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("shove"), target=b, others=[a, b]),
                ScriptedDice({"attack": 10, "defense": 1}),
            )
        )
        assert R.position(b) == (1, 1)
        assert "against" not in ev  # it moved the whole cell
        put(a, 2, 1, b)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("shove"), target=b, others=[a, b]),
                ScriptedDice({"attack": 10, "defense": 1}),
            )
        )
        assert ev["against"] == "the wall"


class TestLanding:
    @pytest.fixture
    def clinched(self, make_char):
        a, b = make_char("A"), make_char("B")
        put(a, 3, 3)
        put(b, 4, 3, a)
        clinch(a, b)
        return a, b

    def test_lands_behind_the_thrower(self, clinched):
        a, b = clinched
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("throw"), target=b, others=[a, b]),
                ScriptedDice({"attack": 10, "defense": 1, "damage": 3}),
            )
        )
        assert R.position(b) == (2, 3) and R.has(b, "prone") and ev["landed"] == [2, 3]
        assert R.band_between(a, b) == "striking" and R.dist(a, b) == 1

    def test_the_first_free_cell_clockwise(self, clinched, make_char):
        a, b = clinched
        c = make_char("C")
        put(c, 2, 3, a, b)  # behind is taken: next clockwise from west is northwest
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("throw"), target=b, others=[a, b, c]),
                ScriptedDice({"attack": 10, "defense": 1, "damage": 3}),
            )
        )
        assert R.position(b) == (2, 2) and ev["landed"] == [2, 2]

    def test_a_chosen_cell(self, clinched):
        a, b = clinched
        assert (3, 2) in R.land_cells(a, b, [a, b])
        a.session.resolve(
            R.Command(actor=a, action=common("throw"), target=b, others=[a, b], land=(3, 2)),
            ScriptedDice({"attack": 10, "defense": 1, "damage": 3}),
        )
        assert R.position(b) == (3, 2)

    def test_a_cell_that_is_not_free_is_ignored(self, clinched):
        a, b = clinched
        a.session.resolve(
            R.Command(actor=a, action=common("throw"), target=b, others=[a, b], land=(0, 0)),
            ScriptedDice({"attack": 10, "defense": 1, "damage": 3}),
        )
        assert R.position(b) == (2, 3)

    def test_nowhere_to_land_they_stay(self, make_char, tmp_path):
        g = write_map(tmp_path, ["#####", "#..##", "#####"])
        a, b = make_char("A"), make_char("B")
        put(a, 1, 1, grid=g)
        put(b, 2, 1, a, grid=g)
        clinch(a, b)
        use_grid(a.session, g)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("throw"), target=b, others=[a, b]),
                ScriptedDice({"attack": 10, "defense": 1, "damage": 3}),
            )
        )
        assert R.position(b) == (2, 1) and R.has(b, "prone")
        assert R.land_cells(a, b, [a, b], g) == [(2, 1)]
        assert ev["landed"] == [2, 1]

    def test_a_miss_throws_nobody(self, clinched):
        a, b = clinched
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("throw"), target=b, others=[a, b]),
                ScriptedDice({"attack": 1, "defense": 10}),
            )
        )
        assert "landed" not in ev and R.position(b) == (4, 3)

    def test_the_cli_takes_land(self, capsys, make_char):
        a, b = make_char("A"), make_char("B")
        put(a, 3, 3)
        put(b, 4, 3, a)
        clinch(a, b)
        a.session.save()
        b.session.save()
        code = R.main(["act", a["_path"], "throw", b["_path"], "--land", "3,2", "--seed", "1", "--dry-run"])
        out = json.loads(capsys.readouterr().out)
        assert code == 0
        if out["result"] != "miss":
            assert out["landed"] == [3, 2]


# =========================================================================== the narrator and the analysis


class TestSummaries:
    def test_new_flags_carry_no_numbers(self, make_char, tmp_path):
        g = write_map(tmp_path, ["#####", "#..B#", "#####"], BAR)
        a, b = make_char("A"), make_char("B")
        put(a, 1, 1, grid=g)
        put(b, 2, 1, a, grid=g)
        use_grid(a.session, g)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("shove"), target=b, others=[a, b]),
                ScriptedDice({"attack": 10, "defense": 1}),
            )
        )
        assert not re.search(r"\d", digits_outside_names(ev))
        a, b = make_char("A2"), make_char("B2")
        put(a, 3, 4)
        put(b, 4, 4, a)
        clinch(a, b)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("drag"), target=b, others=[a, b], to=(1, 4)),
                ScriptedDice({"attack": 10, "defense": 1}),
            )
        )
        assert not re.search(r"\d", ev["summary"].replace("A2", "").replace("B2", ""))
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("throw"), target=b, others=[a, b]),
                ScriptedDice({"attack": 10, "defense": 1, "damage": 3}),
            )
        )
        assert not re.search(r"\d", ev["summary"].replace("A2", "").replace("B2", ""))


class TestScenarios:
    def test_wall_slam_puts_the_defender_by_the_wall(self):
        sc = B.scenario(common("wall_slam"), B.baseline(5), B.baseline(5))
        assert "defender next to the wall" in sc["notes"]
        assert R.near(sc["defender"], "wall", sc["grid"])
        assert B.analyze(common("wall_slam"), n=10)["blocked"] is None

    def test_bark_rub_adds_a_tree(self):
        sc = B.scenario(common("bark_rub"), B.baseline(5), B.baseline(5))
        assert not any("tree" in c["tags"] for c in R.default_grid()["cells"].values())  # the arena has none
        assert any("tree" in c["tags"] for c in sc["grid"]["cells"].values())
        assert "attacker next to the tree" in sc["notes"]
        assert B.analyze(common("bark_rub"), n=10)["blocked"] is None

    def test_flee_stands_by_the_door(self):
        sc = B.scenario(common("flee"), B.baseline(5), B.baseline(5))
        assert R.near(sc["actor"], "exit", sc["grid"]) and "attacker next to the door" in sc["notes"]
        assert B.analyze(common("flee"), n=10)["blocked"] is None

    def test_pick_up_has_an_object_next_to_the_attacker(self):
        sc = B.scenario(common("pick_up"), B.baseline(5), B.baseline(5))
        assert R.cell_dist(R.position(sc["actor"]), sc["obj"]["at"]) == 1
        assert any("next to the attacker" in n for n in sc["notes"])
        assert B.analyze(common("pick_up"), n=10)["blocked"] is None

    def test_drag_is_analysed(self):
        out = B.analyze(common("drag"), n=10)
        assert out["blocked"] is None and out["rolled"]

    def test_the_arena_is_never_changed(self):
        before = dict(R.default_grid()["cells"])
        B.scenario(common("bark_rub"), B.baseline(5), B.baseline(5))
        assert R.default_grid()["cells"] == before


class TestLint:
    def test_a_feature_nobody_has_is_warned(self):
        a = {k: v for k, v in common("wall_slam").items() if k != "source"}
        a["requires"] = dict(a["requires"], target_near=["wal"])
        errors, warnings = B.lint(a)
        assert errors == [] and "no map has a feature tagged wal" in warnings
        a["requires"]["target_near"] = ["wall"]
        assert not any("feature" in w for w in B.lint(a)[1])

    def test_shipped_tags(self):
        assert {"wall", "exit"} <= B.feature_tags()
        assert not any("feature" in w for w in B.lint(common("bark_rub"), features={"tree"})[1])
        rub = {k: v for k, v in common("bark_rub").items() if k != "source"}
        assert "tree" in B.feature_tags()  # the park has trees, so the shipped bark_rub has a map to use it on
        assert not any("tree" in w for w in B.lint(rub)[1])
        assert any("tree" in w for w in B.lint(rub, features={"wall", "exit"})[1])

    def test_schema_messages(self):
        base = {k: v for k, v in common("press").items() if k != "source"}
        bad = dict(base, requires=dict(base["requires"], target_near="wall"))
        assert "requires.target_near must be a list of tags" in S.action_errors(bad)
        bad = dict(base, requires=dict(base["requires"], self_near=[]))
        assert "requires.self_near must be a list of tags" in S.action_errors(bad)
        assert S.action_errors(base) == []
        assert S.map_error({"name": "m", "rows": ["."], "legend": {}, "tags": ["Dim"]})
        assert S.map_error({"name": "m", "rows": ["."], "legend": {}, "tags": ["dim"]}) is None
