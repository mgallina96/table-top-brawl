"""The grid: maps, positions, distance derived from cells, speed, the move before the action, zone of control,
movement actions (dash, disengage, push), closing in and slipping away, the CLI and the summary's sentence.

The default arena (maps/arena.json) is 10x10: walls on the border (x or y = 0 or 9), a door at 4,9; the floor is
x and y 1..8. Fighters are placed explicitly with R.place() unless a test is about set_range()'s placement."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import pytest

import conftest
from fights.engine import paths
from fights.engine import resolve as R
from fights.engine.steps.migrate import migrate_action
from fights.engine.steps import query as Q
from conftest import use_grid, ScriptedDice, action, common, saved_status, spawn_creature, rec, clinch, arrange


def put(c, x, y, *others):
    R.place_scene(c, (x, y), others)


def write_map(tmp_path, rows, legend=None, name="Room"):
    path = tmp_path / "room.json"
    path.write_text(
        json.dumps(
            {
                "name": name,
                "rows": rows,
                "legend": legend or {"#": {"name": "the wall", "tags": ["wall"], "blocks": True}},
            }
        ),
        encoding="utf-8",
    )
    return path


# =========================================================================== maps
class TestMaps:
    def test_default_arena(self):
        g = R.default_grid()
        assert (g["name"], g["w"], g["h"]) == ("Arena", 10, 10)
        assert R.blocking(g, (0, 0)) and R.blocking(g, (9, 5)) and not R.blocking(g, (1, 1))
        assert g["cells"][(4, 9)] == {
            "name": "the door",
            "tags": ["exit"],
            "blocks": False,
            "cost": 1,
            "cross": False,
            "opaque": False,
            "effects": [],
            "hidden": False,
            "spent_name": None,
            "cover": 0,
            "slide": False,
            "soft": 0,
        }
        assert R.blocking(g, (-1, 3)) and R.blocking(g, (10, 3))  # off the map

    def test_plain_legends_are_unchanged(self):
        g = R.default_grid()
        assert not g["terrain"] and not g["hazards"]
        for cell, e in g["cells"].items():
            assert e["opaque"] == e["blocks"] and not e["effects"] and not e["cross"]
            assert e["blocks"] or R.cost(g, cell) == 1

    def test_floor_is_implied(self, tmp_path):
        g = R.load_map(write_map(tmp_path, ["#..", "#.."]))
        assert g["cells"][(1, 0)] == {
            "name": "the floor",
            "tags": [],
            "blocks": False,
            "cost": 1,
            "cross": False,
            "opaque": False,
            "effects": [],
            "hidden": False,
            "spent_name": None,
            "cover": 0,
            "slide": False,
            "soft": 0,
        }
        assert (g["w"], g["h"]) == (3, 2)

    @pytest.mark.parametrize(
        "rows, legend, msg",
        [
            (["..T", "..."], None, "rows: unknown glyph 'T'"),
            (["..........", "........."], None, "rows must all have the same length"),
            ([], None, "rows must not be empty"),
            (["#"], {"#": {"name": "w", "tags": ["Bad"]}}, "legend '#': tags must be a list of snake_case words"),
            (["#"], {"#": {"name": "w", "solid": True}}, "legend '#': unknown fields ['solid']"),
        ],
    )
    def test_bad_maps(self, tmp_path, rows, legend, msg):
        path = write_map(tmp_path, rows, legend)
        with pytest.raises(SystemExit, match=re.escape(msg)):
            R.load_map(path)


class TestMapCatalog:
    """R.map_catalog(): every map file under a folder (data_files()), each loaded or kept with its reason."""

    def test_shipped_maps(self):
        cat = R.map_catalog(R.MAPS_PATH)
        names = {c["grid"]["name"] for c in cat if c["grid"]}
        assert {"Arena", "Warehouse"} <= names and all(c["error"] is None for c in cat)
        assert all(isinstance(c["path"], str) for c in cat)
        arena = next(c for c in cat if c["grid"]["name"] == "Arena")
        assert arena["grid"] is R.load_map(arena["path"])

    def test_broken_files_are_kept_with_a_reason(self, tmp_path):
        good = write_map(tmp_path, ["#..", "#.."])
        (tmp_path / "bad.json").write_text("{not json", encoding="utf-8")
        (tmp_path / "ragged.json").write_text(
            json.dumps({"name": "R", "rows": ["...", ".."], "legend": {}}), encoding="utf-8"
        )
        cat = R.map_catalog(tmp_path)
        assert [Path(c["path"]).name for c in cat] == ["bad.json", "ragged.json", "room.json"]
        bad, ragged, room = cat
        assert bad["grid"] is None and "can't read the map" in bad["error"]
        assert ragged["grid"] is None and ragged["error"].endswith("rows must all have the same length")
        assert room["error"] is None and room["grid"]["name"] == "Room" and room["path"] == str(good)
        # nothing cached for a broken file: fixed, it loads on the next call
        (tmp_path / "ragged.json").write_text(
            json.dumps({"name": "R", "rows": ["...", "..."], "legend": {}}), encoding="utf-8"
        )
        assert R.map_catalog(tmp_path)[1]["grid"]["name"] == "R"

    def test_subfolders_and_hidden(self, tmp_path):
        (tmp_path / "bars").mkdir()
        (tmp_path / ".drafts").mkdir()
        for p in (
            tmp_path / "bars" / "dive.json",
            tmp_path / ".drafts" / "old.json",
            tmp_path / ".hidden.json",
            tmp_path / "a.json",
        ):
            p.write_text(json.dumps({"name": p.stem, "rows": ["."], "legend": {}}), encoding="utf-8")
        cat = R.map_catalog(tmp_path)
        assert [Path(c["path"]).relative_to(tmp_path).as_posix() for c in cat] == ["a.json", "bars/dive.json"]
        assert len(R.map_catalog(tmp_path / "a.json")) == 1  # a single file is a list of one

    def test_missing_folder_raises(self, tmp_path):
        with pytest.raises(SystemExit, match="no such folder"):
            R.map_catalog(tmp_path / "nowhere")


# =========================================================================== positions and distance


class TestPositions:
    def test_diagonal_is_adjacent(self, make_char):
        a, b = make_char("A"), make_char("B")
        put(a, 2, 2)
        put(b, 3, 3, a)
        assert R.dist(a, b) == 1 and R.band_between(a, b) == R.band_between(b, a) == "striking"
        R.place_scene(b, (4, 4), [a])
        assert R.band_between(a, b) == "apart"

    def test_place_refusals(self, make_char):
        a, b = make_char("Marco"), make_char("Dario")
        put(b, 3, 4)
        with pytest.raises(ValueError, match="cell 3,4 is taken by Dario"):
            R.place_scene(a, (3, 4), [b])
        with pytest.raises(ValueError, match=re.escape("cell 0,0 blocks (the wall)")):
            R.place_scene(a, (0, 0), [b])
        assert R.position(a) is None

    def test_three_fighters_stay_consistent(self, make_char):
        a, b, c = make_char("A"), make_char("B"), make_char("C")
        put(a, 2, 2)
        put(b, 3, 2, a)
        clinch(a, b)
        put(c, 5, 2, a, b)
        assert R.band_between(c, a) == R.band_between(c, b) == "apart"
        assert R.band_between(a, b) == "clinch"
        R.place_scene(c, (4, 2), [a, b])  # next to B only
        assert R.band_between(c, b) == "striking" and R.band_between(c, a) == "apart"
        assert R.band_between(a, b) == "clinch"  # still adjacent: the grip holds

    def test_a_clinch_ends_when_the_pair_is_no_longer_adjacent(self, make_char):
        a, b = make_char("A"), make_char("B")
        a.session.set_range(a, b, "clinch")
        arrange(b, pinned_by="A", submission_progress=1)
        R.st(b)["conditions"].update(prone=None)
        x, y = R.position(a)
        R.move_to(a, (x - 1, y))
        assert R.band_between(a, b) == "apart"
        assert R.pinned_by(b) is None and not R.has(b, "pinned")
        assert R.hold_progress(b) == 0

    def test_set_range_places_unplaced_fighters(self, make_char):
        a, b = make_char("A"), make_char("B")
        R.set_range_scene(a, b, "apart")
        assert R.position(a) == (3, 4) and R.position(b) == (6, 4)
        a.session.set_range(a, b, "clinch")  # a distance change moves the second one
        assert R.position(a) == (3, 4) and R.dist(a, b) == 1 and R.band_between(a, b) == "clinch"
        R.set_range_scene(a, b, "striking")  # relation only
        assert R.dist(a, b) == 1 and R.band_between(a, b) == "striking"

    def test_set_range_keeps_out_of_a_third_fighters_way(self, make_char):
        """Pinning scenes: C next to A, who holds B; C isn't put on B's cell and stays apart from B."""
        a, b, c = make_char("A"), make_char("B"), make_char("C")
        a.session.set_range(a, b, "clinch")
        R.set_range_scene(c, a, "striking", [b])
        assert len({R.position(x) for x in (a, b, c)}) == 3
        assert R.dist(c, a) == 1 and R.dist(c, b) >= 2

    def test_the_dead_leave_the_grid(self, make_char):
        a, b = make_char("Aida"), make_char("Dario")
        put(a, 2, 2)
        put(b, 3, 2, a)
        clinch(a, b)
        R.st(a)["hp"] = -30  # killed on the grid (the dead can't be placed)
        R.cleanup_scene([a, b])
        assert R.position(a) is None and R.band_between(b, a) == "apart"
        put(make_char("C"), 2, 2, a, b)  # the cell is free again

    def test_flee_leaves_the_grid(self, make_char):
        a, b = make_char("A"), make_char("B")
        R.set_range_scene(a, b, "apart")
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("flee"), target=b, others=[a, b]),
                ScriptedDice({"attack": 9, "defense": 2}),
            )
        )
        assert ev["fled"] and R.position(a) is None and R.band_between(b, a) == "apart"

    def test_the_dead_record_where_they_fell(self, make_char):
        a, b = make_char("A"), make_char("B")
        put(a, 3, 4)
        put(b, 4, 4, a)
        R.st(b)["hp"] = -30
        R.cleanup_scene([a, b])
        assert R.position(b) is None and R.st(b)["died_at"] == [4, 4]
        R.cleanup_scene([a, b])  # buried twice: still where they fell
        assert R.position(b) is None and R.st(b)["died_at"] == [4, 4]
        assert R.reachable(a, [a, b], R.default_grid()).get((4, 4)) == 1  # a body is no obstacle
        ev = rec(a.session.resolve(R.Command(actor=a, action=common("wait"), others=[a, b], to=(4, 4)), ScriptedDice()))
        assert ev["result"] == "auto" and R.position(a) == (4, 4)
        assert R.st(b)["died_at"] == [4, 4]

    def test_unplaced_dead_record_nothing(self, make_char):
        a, b = make_char("A"), make_char("B", current={"hp": -30})
        R.cleanup_scene([a, b])
        assert "died_at" not in R.st(b)

    def test_who_needs_a_cell(self, make_char):
        marco = make_char("Marco")
        lucia = make_char("Lucia", current={"hp": -2, "conditions": {"down": None}})
        dario = make_char("Dario", current={"hp": -30, "conditions": {"down": None}, "died_at": [5, 5]})
        put(marco, 3, 4)
        assert not R.needs_cell(marco) and R.needs_cell(lucia) and not R.needs_cell(dario)
        assert R.needs_cell(make_char("Fresh"))

    def test_the_dead_cant_be_placed(self, make_char):
        a = make_char("A")
        dario = make_char("Dario", current={"hp": -30, "conditions": {"down": None}, "died_at": [5, 5]})
        put(a, 3, 4)
        before = json.dumps(R.st(dario), sort_keys=True)
        assert R.place_problem(dario, (3, 3), [a]) == "Dario is dead"
        assert R.place_problem(dario, (0, 0), [a]) == "Dario is dead"  # before any cell check
        with pytest.raises(ValueError, match="^Dario is dead$"):
            R.place_scene(dario, (3, 3), [a])
        assert R.position(dario) is None and R.st(dario)["died_at"] == [5, 5]
        assert json.dumps(R.st(dario), sort_keys=True) == before

    def test_set_range_refuses_the_dead(self, make_char):
        a, b = make_char("A"), make_char("B")
        dario = make_char("Dario", current={"hp": -30, "conditions": {"down": None}, "died_at": [5, 5]})
        put(a, 3, 4)
        put(b, 6, 4, a)
        snap = [json.dumps(R.st(c), sort_keys=True) for c in (a, b, dario)]
        for x, y in ((a, dario), (dario, a)):
            with pytest.raises(ValueError, match="^Dario is dead$"):
                R.set_range_scene(x, y, "striking", [b])
        R.st(b)["hp"] = -30  # placed, then dead (not buried yet): nobody moves either
        snap[1] = json.dumps(R.st(b), sort_keys=True)
        with pytest.raises(ValueError, match="^B is dead$"):
            R.set_range_scene(a, b, "striking")
        assert [json.dumps(R.st(c), sort_keys=True) for c in (a, b, dario)] == snap

    def test_the_fled_record_nothing(self, make_char):
        a, b = make_char("A"), make_char("B")
        R.set_range_scene(a, b, "apart")
        a.session.resolve(
            R.Command(actor=a, action=common("flee"), target=b, others=[a, b]),
            ScriptedDice({"attack": 9, "defense": 2}),
        )
        R.cleanup_scene([a, b])
        assert R.position(a) is None and "died_at" not in R.st(a)

    def test_reset_clears_the_position(self, capsys, make_char, tmp_path, monkeypatch):
        a, b = make_char("A"), make_char("B")
        R.set_range_scene(a, b, "striking")
        a.session.save()
        assert R.main(["reset", a["_path"]]) == 0
        assert "position" not in saved_status((tmp_path / "A.json"))


# =========================================================================== speed and reach


class TestSpeed:
    @pytest.mark.parametrize("agi, speed", [(3, 3), (5, 3), (6, 4), (8, 4), (9, 5), (20, 8)])
    def test_formula(self, make_char, agi, speed):
        assert R.speed(make_char("A", stats={"AGI": agi})) == speed

    def test_sheet_speed_wins(self, make_char):
        assert R.speed(make_char("A", stats={"AGI": 3}, speed=6)) == 6

    def test_default_speed_covers_four(self, make_char):
        a = make_char("A", stats={"AGI": 6})
        put(a, 1, 1)
        cells = R.reachable(a, [a])
        assert (5, 1) in cells and (6, 1) not in cells and cells[(5, 5)] == 4

    def test_creatures_copy_their_speed(self, tmp_path, monkeypatch, fight):
        (tmp_path / "c.json").write_text(
            json.dumps(
                {
                    "creatures": [
                        {
                            "id": "hare",
                            "name": "Hare",
                            "creature_type": "beast",
                            "speed": 7,
                            "stats": dict.fromkeys(R.STATS, 3),
                        }
                    ]
                }
            ),
            encoding="utf-8",
        )
        monkeypatch.setattr(R, "COMMON_CREATURES_PATH", tmp_path / "c.json")
        (hare,) = spawn_creature(fight, "hare", tmp_path / "den")
        assert hare["speed"] == 7 and R.speed(hare) == 7


class TestReachable:
    def test_walls_block(self, make_char):
        a = make_char("A")  # speed 3
        put(a, 1, 1)
        cells = R.reachable(a, [a])
        assert (0, 1) not in cells and (4, 1) in cells and (1, 1) in cells

    def test_no_corner_cutting(self, make_char, tmp_path):
        grid = R.load_map(write_map(tmp_path, [".....", ".#...", "..#..", "....."]))
        a = make_char("A")
        R.place_scene(a, (1, 2), [], grid)  # 2,1 is free diagonally only between the walls at 1,1 and 2,2
        cells = R.reachable(a, [a], grid, budget=1)
        assert (2, 1) not in cells and (0, 1) in cells and (2, 3) in cells

    def test_passing_allies_and_the_down(self, make_char):
        a = make_char("A", side="bar")
        ally = make_char("Ally", side="bar")
        down = make_char("Down", current={"hp": 0, "conditions": {"down": None, "wounded": None}})
        foe = make_char("Foe")
        put(a, 1, 4)
        R.place_scene(ally, (2, 3), [a])
        R.place_scene(down, (2, 4), [a, ally])
        R.place_scene(foe, (2, 5), [a, ally, down])
        scene = [a, ally, down, foe]
        cells = R.reachable(a, scene, zoc=False)
        assert (2, 3) not in cells and (2, 4) not in cells  # passed, but not stood on
        assert (3, 4) in cells and cells[(3, 4)] == 2  # through the ally or the downed
        assert (2, 5) not in cells  # a standing enemy is in the way

    def test_down_and_unconscious_fighters_hold_nobody(self, make_char):
        a = make_char("A")
        out = make_char("Out", current={"conditions": {"unconscious": 2}})
        put(a, 3, 4)
        put(out, 4, 4, a)
        assert max(R.reachable(a, [a, out]).values()) == 3


class TestZoneOfControl:
    def test_caught_next_to_an_enemy(self, make_char):
        a, b = make_char("Marco"), make_char("Dario")
        put(a, 2, 2)
        put(b, 3, 3, a)
        cells = R.reachable(a, [a, b])
        assert max(cells.values()) == 1
        why = R.why_not(
            a.session.state, R.Command(actor=a, action=common("jab"), target=b, others=[a, b], to=(4, 2), env=set())
        )
        assert why == "can't reach 4,2: next to Dario, one step only"

    def test_stopped_on_arrival(self, make_char):
        a, b = make_char("A", stats={"AGI": 9}), make_char("B")  # speed 5
        put(a, 1, 4)
        put(b, 5, 4, a)
        cells = R.reachable(a, [a, b])
        assert cells[(4, 4)] == 3  # next to B: the move ends there
        assert (6, 4) not in cells and (7, 4) not in cells  # beyond B, only through its reach
        assert (3, 1) in cells  # around, out of reach, is fine

    def test_packmates_dont_hold_each_other(self, tmp_path, fight):
        w1, w2 = spawn_creature(fight, "wolf", tmp_path / "den", count=2)
        put(w1, 3, 4)
        put(w2, 4, 4, w1)
        assert max(R.reachable(w1, [w1, w2]).values()) == R.speed(w1)

    def test_sides_override_the_sheets(self, make_char):
        a, b = make_char("A"), make_char("B")
        put(a, 3, 4)
        put(b, 4, 4, a)
        assert max(R.reachable(a, [a, b]).values()) == 1
        assert max(R.reachable(a, [a, b], sides={"A": "x", "B": "x"}).values()) == 3

    @pytest.mark.parametrize("how", ["clinch", "pinned", "prone", "down"])
    def test_held_or_on_the_ground_dont_move(self, make_char, how):
        a, b = make_char("Marco"), make_char("Dario")
        put(a, 3, 4)
        put(b, 5, 4, a)
        if how == "clinch":
            R.move_to(b, (4, 4))
            clinch(a, b)
        elif how == "down":
            R.st(a).update(hp=0)
            R.st(a)["conditions"].update(down=None)
        elif how == "pinned":  # a pin lives in a clinch: held down by someone who can't act, only the pin holds
            R.move_to(b, (4, 4))
            arrange(a, pinned_by="Dario")
            R.st(b).update(hp=0)
            R.st(b)["conditions"].update(down=None)
        else:
            R.st(a)["conditions"][how] = None
        assert R.reachable(a, [a, b]) == {(3, 4): 0}
        why = R.reach_problem(a, (3, 3), [a, b])
        assert (
            why
            == {
                "clinch": "can't move: clinched with Dario",
                "pinned": "can't move: pinned",
                "prone": "can't move: on the ground",
                "down": "can't move: down",
            }[how]
        )


# =========================================================================== move, then act


class TestMoveThenAct:
    def test_move_and_jab(self, make_char):
        a, b = make_char("Marco"), make_char("Dario")  # speed 3
        put(a, 2, 4)
        put(b, 6, 4, a)
        jab = common("jab")
        assert R.why_not(
            a.session.state, R.Command(actor=a, action=jab, target=b, others=[a, b], env=set())
        ).startswith("wrong range")
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=jab, target=b, others=[a, b], to=(5, 4), env=set()))
            is None
        )
        assert R.position(a) == (2, 4)  # judged on copies
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=jab, target=b, others=[a, b], to=(5, 4)),
                ScriptedDice({"attack": 9, "defense": 2, "damage": 3}),
            )
        )
        assert R.position(a) == (5, 4) and R.band_between(a, b) == "striking"
        assert ev["result"] == "crit" and ev["damage"] > 0
        assert {k: ev["moved"][k] for k in ("from", "to", "toward", "how")} == {
            "from": [2, 4],
            "to": [5, 4],
            "toward": "Dario",
            "how": "close",
        }
        assert ev["summary"].startswith("Marco closes in on Dario. Marco: jab against Dario")
        assert ev["beat"].startswith("Marco moves 2,4 -> 5,4; Marco tries: jab")

    def test_too_far(self, make_char):
        a, b = make_char("A"), make_char("B")
        put(a, 2, 2)
        put(b, 2, 8, a)
        before = json.dumps(R.st(a))
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=common("guard"), others=[a, b], to=(7, 2), env=set()))
            == "can't reach 7,2: too far"
        )
        assert json.dumps(R.st(a)) == before

    def test_blocked_and_taken(self, make_char):
        a, b = make_char("A"), make_char("Dario")
        put(a, 2, 2)
        put(b, 4, 2, a)
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=common("guard"), others=[a, b], to=(0, 2), env=set()))
            == "can't reach 0,2: blocked"
        )
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=common("guard"), others=[a, b], to=(4, 2), env=set()))
            == "can't reach 4,2: taken by Dario"
        )

    def test_no_dice_for_movement(self, make_char):
        def turn(move):
            a, b = make_char("A"), make_char("B")
            put(a, 2, 4)
            put(b, 5, 4 if move else 3, a)
            if not move:
                R.move_to(a, (4, 4))
            rng = ScriptedDice({"attack": 9, "defense": 2, "damage": 3})
            ev = rec(
                a.session.resolve(
                    R.Command(actor=a, action=common("jab"), target=b, others=[a, b], to=(4, 4) if move else None), rng
                )
            )
            return rng.asked, ev["damage"], rng.exhausted()

        assert turn(True) == turn(False)

    def test_moving_is_free(self, make_char):
        a, b = make_char("A", current={"stamina": 5}), make_char("B")
        put(a, 1, 4)
        put(b, 8, 8, a)
        a.session.resolve(
            R.Command(
                actor=a, action=action(id="feint", target="self", cost=2, category="defense"), others=[a, b], to=(4, 4)
            ),
            ScriptedDice(),
        )
        assert R.position(a) == (4, 4) and R.st(a)["stamina"] == 4

    def test_standing_still_says_nothing_about_moving(self, make_char):
        a, b = make_char("A"), make_char("B")
        R.set_range_scene(a, b, "striking")
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("jab"), target=b, others=[a, b]),
                ScriptedDice({"attack": 9, "defense": 2, "damage": 3}),
            )
        )
        assert "moved" not in ev and not ev["summary"].startswith("A closes")
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("guard"), others=[a, b], to=R.position(a)), ScriptedDice()
            )
        )
        assert "moved" not in ev

    def test_backing_away_and_just_moving(self, make_char):
        a, b = make_char("A"), make_char("B")
        put(a, 3, 4)
        put(b, 6, 4, a)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("taunt"), target=b, others=[a, b], to=(1, 4)),
                ScriptedDice({"attack": 1, "defense": 10}),
            )
        )
        assert ev["summary"].startswith("A backs off toward the wall. ")  # 1,4 is by the wall
        ev = rec(
            a.session.resolve(R.Command(actor=a, action=common("guard"), others=[a, b], to=(1, 5)), ScriptedDice())
        )
        assert ev["summary"].startswith("A moves over by the wall. ")
        assert not re.search(r"\d", ev["summary"])


# =========================================================================== movement actions


class TestMovementActions:
    def test_dash_across_the_room(self, make_char):
        a, b = make_char("A"), make_char("B")  # speed 3: a dash covers 6
        put(a, 1, 1)
        put(b, 8, 8, a)
        dash = common("close_in")
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=dash, target=b, others=[a, b], to=(7, 1), env=set()))
            is None
        )
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=dash, target=b, others=[a, b], to=(8, 1), env=set()))
            == "can't reach 8,1: too far"
        )
        rng = ScriptedDice()
        ev = rec(a.session.resolve(R.Command(actor=a, action=dash, target=b, others=[a, b], to=(7, 1)), rng))
        assert R.position(a) == (7, 1) and ev["result"] == "auto" and ev["damage"] == 0 and not rng.asked

    def test_dash_goes_toward_the_target_by_default(self, make_char):
        a, b = make_char("A"), make_char("B")
        put(a, 1, 4)
        put(b, 6, 4, a)
        ev = rec(
            a.session.resolve(R.Command(actor=a, action=common("close_in"), target=b, others=[a, b]), ScriptedDice())
        )
        assert R.position(a) == (5, 4) and R.band_between(a, b) == "striking"
        assert ev["summary"].startswith("A closes in on B. ")
        assert (
            R.why_not(
                a.session.state, R.Command(actor=a, action=common("close_in"), target=b, others=[a, b], env=set())
            )
            == "nowhere to go closer to B"
        )

    def test_dash_is_held_by_the_zone_of_control(self, make_char):
        a, b, c = make_char("A"), make_char("B"), make_char("C")
        put(a, 3, 4)
        put(b, 4, 4, a)
        put(c, 8, 8, a, b)
        assert (
            R.why_not(
                a.session.state,
                R.Command(actor=a, action=common("close_in"), target=c, others=[a, b, c], to=(5, 6), env=set()),
            )
            == "can't reach 5,6: next to B, one step only"
        )

    def test_disengage_hit(self, make_char):
        a, b = make_char("A"), make_char("B")
        put(a, 3, 4)
        put(b, 4, 4, a)
        back = common("back_off")
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=back, target=b, others=[a, b], to=(1, 2), env=set()))
            is None
        )  # 2 steps: free of B's reach
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=back, target=b, others=[a, b], to=(1, 2)),
                ScriptedDice({"attack": 9, "defense": 2}),
            )
        )
        assert ev["result"] == "crit" and R.position(a) == (1, 2) and R.band_between(a, b) == "apart"
        assert ev["summary"].startswith("A backs off toward the wall. ")

    def test_disengage_miss_stays(self, make_char):
        a, b = make_char("A"), make_char("B")
        put(a, 3, 4)
        put(b, 4, 4, a)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("back_off"), target=b, others=[a, b], to=(1, 2)),
                ScriptedDice({"attack": 1, "defense": 10}),
            )
        )
        assert ev["result"] == "miss" and R.position(a) == (3, 4) and R.band_between(a, b) == "striking"
        assert "moved" not in ev

    def test_disengage_by_default_goes_far(self, make_char):
        a, b = make_char("A"), make_char("B")
        put(a, 3, 4)
        put(b, 4, 4, a)
        a.session.resolve(
            R.Command(actor=a, action=common("back_off"), target=b, others=[a, b]),
            ScriptedDice({"attack": 9, "defense": 2}),
        )
        assert R.dist(a, b) == 3 and R.position(a) == (1, 2)  # as far as it gets, in the fewest steps

    def test_shove_pushes(self, make_char):
        a, b = make_char("A"), make_char("B")
        put(a, 3, 4)
        put(b, 4, 5, a)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("shove"), target=b, others=[a, b]),
                ScriptedDice({"attack": 9, "defense": 5}),
            )
        )
        assert R.position(b) == (5, 6) and R.band_between(a, b) == "apart"
        assert ev["pushed"] == 1 and "push_blocked" not in ev

    def test_shove_into_the_wall(self, make_char):
        a, b = make_char("A"), make_char("B")
        put(a, 2, 4)
        put(b, 1, 4, a)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("shove"), target=b, others=[a, b]),
                ScriptedDice({"attack": 9, "defense": 5}),
            )
        )
        assert R.position(b) == (1, 4) and ev["push_blocked"] == 1 and ev["pushed"] == 0
        assert R.band_between(a, b) == "striking"

    def test_shoved_out_of_the_clinch(self, make_char):
        c, a, b = make_char("C"), make_char("A"), make_char("B")
        put(c, 1, 4)
        put(a, 2, 4, c)
        put(b, 1, 5, c, a)
        clinch(a, b)
        arrange(b, pinned_by="A")
        R.st(b)["conditions"].update(prone=None)
        c.session.resolve(
            R.Command(actor=c, action=common("shove"), target=a, others=[c, a, b]),
            ScriptedDice({"attack": 9, "defense": 5}),
        )
        assert R.position(a) == (3, 4) and R.band_between(a, b) == "apart"
        assert R.pinned_by(b) is None and not R.has(b, "pinned")

    def test_push_snaps_to_the_nearest_direction(self):
        assert R.snap(3, 1) == (1, 0) and R.snap(2, 1) == (1, 1) and R.snap(2, 2) == (1, 1)
        assert R.snap(-1, 3) == (0, 1) and R.snap(0, 0) == (0, 0)


class TestClosingAndSlipping:
    def test_tackle_from_two_cells(self, make_char):
        a, b = make_char("A"), make_char("B")
        put(b, 3, 4)
        put(a, 5, 4, b)
        tackle = common("tackle")
        assert R.why_not(a.session.state, R.Command(actor=a, action=tackle, target=b, others=[a, b], env=set())) is None
        a.session.resolve(
            R.Command(actor=a, action=tackle, target=b, others=[a, b]),
            ScriptedDice({"attack": 9, "defense": 2, "damage": 2}),
        )
        assert R.position(a) == (4, 4) and R.band_between(a, b) == "clinch"

    def test_missed_tackle_stays_where_it_stepped(self, make_char):
        a, b = make_char("A"), make_char("B")
        put(b, 3, 4)
        put(a, 5, 4, b)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("tackle"), target=b, others=[a, b]),
                ScriptedDice({"attack": 1, "defense": 10}),
            )
        )
        assert ev["result"] == "miss" and R.position(a) == (4, 4) and R.band_between(a, b) == "striking"

    def test_too_far_to_close_in(self, make_char):
        a, b = make_char("A"), make_char("B")
        put(b, 2, 4)
        put(a, 5, 4, b)
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=common("tackle"), target=b, others=[a, b], env=set()))
            == "too far to close in (3 cells; needs 2)"
        )
        assert (
            R.why_not(
                a.session.state,
                R.Command(actor=a, action=common("tackle"), target=b, others=[a, b], to=(4, 4), env=set()),
            )
            is None
        )  # move, then tackle

    def test_no_room_to_close_in(self, make_char):
        a, b = make_char("A"), make_char("B", side="bar")
        put(b, 3, 4)
        put(a, 5, 4, b)
        crowd = [b, a]
        for i, y in enumerate((3, 4, 5)):  # every cell next to both is taken
            c = make_char(f"C{i}", side="bar")
            put(c, 4, y, *crowd)
            crowd.append(c)
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=common("tackle"), target=b, others=crowd, env=set()))
            == "no room to close in"
        )

    def test_slipping_away(self, make_char):
        a, b = make_char("A"), make_char("B")
        put(a, 3, 4)
        put(b, 4, 4, a)
        clinch(a, b)
        spin = action(id="spin", range=["striking", "clinch"], set_range="apart", category="movement")
        a.session.resolve(
            R.Command(actor=a, action=spin, target=b, others=[a, b]), ScriptedDice({"attack": 9, "defense": 2})
        )
        assert R.position(a) == (2, 5) and R.band_between(a, b) == "apart"  # first of the best, clockwise from N

    def test_slipping_away_where_asked(self, make_char):
        a, b = make_char("A"), make_char("B")
        put(a, 3, 4)
        put(b, 4, 4, a)
        spin = action(id="spin", range=["striking", "clinch"], set_range="apart", category="movement")
        a.session.resolve(
            R.Command(actor=a, action=spin, target=b, others=[a, b], away=(2, 3)),
            ScriptedDice({"attack": 9, "defense": 2}),
        )
        assert R.position(a) == (2, 3)

    def test_back_to_the_wall(self, make_char):
        a, b = make_char("Aida"), make_char("Dario")
        put(a, 1, 1)
        put(b, 2, 2, a)
        clinch(a, b)
        spin = action(
            id="dance_floor_spin", name="spin", range=["striking", "clinch"], set_range="apart", category="movement"
        )
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=spin, target=b, others=[a, b]), ScriptedDice({"attack": 9, "defense": 2})
            )
        )
        assert R.position(a) == (1, 1) and "Aida has nowhere to go" in ev["flags"]
        assert R.band_between(a, b) == "striking"  # out of the grip, but still in reach
        assert "Aida has nowhere to go" in ev["summary"]

    def test_grab_needs_adjacency_and_moves_nobody(self, make_char):
        a, b = make_char("A"), make_char("B")
        put(a, 3, 4)
        put(b, 4, 5, a)
        a.session.resolve(
            R.Command(actor=a, action=common("grab"), target=b, others=[a, b]),
            ScriptedDice({"attack": 9, "defense": 2}),
        )
        assert R.band_between(a, b) == "clinch" and R.position(a) == (3, 4) and R.position(b) == (4, 5)


# =========================================================================== act, then move

BOTTLE = {"name": "beer bottle", "tags": ["light", "swingable", "throwable", "breakable"]}


@pytest.fixture
def no_ground(fight):
    return conftest.Ground(fight)


def aida_zoie(make_char, aida, zoie, **kw):
    a = make_char("Aida Grassi", **kw)
    z = make_char("Zoie Ross")
    put(a, *aida)
    put(z, *zoie, a)
    return a, z


class TestActThenMove:
    def test_splits(self):
        assert all(
            Q.splits(common(x))
            for x in ("jab", "shove", "grab", "pick_up", "get_up", "wait", "guard", "throw_object", "catch_breath")
        )
        assert not any(Q.splits(common(x)) for x in ("close_in", "back_off", "tackle", "drag", "flee"))
        spin = action(id="spin", range=["striking", "clinch"], set_range="apart", category="movement")
        assert not Q.splits(spin)

    def test_throw_then_walk_on(self, make_char, no_ground):
        a, z = aida_zoie(make_char, (2, 4), (6, 4), current={"holding": dict(BOTTLE)})
        throw = common("throw_object")
        assert (
            R.why_not(
                a.session.state, R.Command(actor=a, action=throw, target=z, others=[a, z], then=(2, 7), env=set())
            )
            is None
        )
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=throw, target=z, others=[a, z], then=(2, 7)),
                ScriptedDice({"attack": 1, "defense": 10}),
            )
        )
        assert ev["result"] == "miss" and ev["line"]  # thrown from 2,4
        assert R.position(a) == (2, 7) and "moved" not in ev
        assert ev["moved_after"]["from"] == [2, 4] and ev["moved_after"]["path"] == [[2, 5], [2, 6], [2, 7]]

    def test_pick_up_then_move(self, make_char, no_ground):
        a, z = aida_zoie(make_char, (2, 3), (7, 7))
        bottle = {**BOTTLE, "at": [2, 2]}
        no_ground.append(bottle)
        a.session.resolve(
            R.Command(actor=a, action=common("pick_up"), object=bottle, others=[a, z], then=(4, 3)), ScriptedDice()
        )
        assert R.st(a)["holding"]["name"] == "beer bottle" and R.position(a) == (4, 3)

    def test_the_two_moves_share_the_speed(self, make_char):
        a, z = aida_zoie(make_char, (2, 4), (7, 7))
        before = json.dumps(R.st(a))
        assert (
            R.why_not(
                a.session.state,
                R.Command(actor=a, action=common("guard"), others=[a, z], to=(3, 4), then=(3, 7), env=set()),
            )
            == "can't reach 3,7 after the action: too far"
        )
        assert (
            R.why_not(
                a.session.state,
                R.Command(actor=a, action=common("guard"), others=[a, z], to=(3, 4), then=(3, 6), env=set()),
            )
            is None
        )
        assert (
            R.why_not(
                a.session.state, R.Command(actor=a, action=common("guard"), others=[a, z], then=(0, 4), env=set())
            )
            == "can't reach 0,4 after the action: blocked"
        )
        assert json.dumps(R.st(a)) == before

    def test_shove_then_follow(self, make_char):
        a, z = aida_zoie(make_char, (3, 4), (4, 4))
        shove = common("shove")
        assert (
            R.why_not(
                a.session.state, R.Command(actor=a, action=shove, target=z, others=[a, z], then=(4, 4), env=set())
            )
            is None
        )  # free only after the shove
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=shove, target=z, others=[a, z], then=(4, 4)),
                ScriptedDice({"attack": 9, "defense": 2}),
            )
        )
        assert R.position(z) == (5, 4) and R.position(a) == (4, 4) and R.dist(a, z) == 1
        assert ev["moved_after"]["path"] == [[4, 4]] and "then_blocked" not in ev

    def test_a_missed_shove_leaves_the_cell_taken(self, make_char):
        a, z = aida_zoie(make_char, (3, 4), (4, 4))
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("shove"), target=z, others=[a, z], then=(4, 4)),
                ScriptedDice({"attack": 1, "defense": 10}),
            )
        )
        assert R.position(a) == (3, 4) and "moved_after" not in ev
        assert ev["then_blocked"] == "can't reach 4,4 after the action: taken by Zoie Ross"
        assert ev["beat"].endswith("(no move after: can't reach 4,4 after the action: taken by Zoie Ross).")
        assert "Then" not in ev["summary"]

    def test_a_grab_clinches(self, make_char):
        a, z = aida_zoie(make_char, (3, 4), (4, 4))
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("grab"), target=z, others=[a, z], then=(3, 5)),
                ScriptedDice({"attack": 9, "defense": 2}),
            )
        )
        assert R.band_between(a, z) == "clinch" and R.position(a) == (3, 4)
        assert ev["then_blocked"] == "can't move: clinched with Zoie Ross"

    def test_get_up_then_step(self, make_char):
        a, z = aida_zoie(make_char, (3, 4), (7, 7), current={"conditions": {"prone": None}})
        get_up = common("get_up")
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=get_up, others=[a, z], then=(3, 5), env=set())) is None
        )
        a.session.resolve(R.Command(actor=a, action=get_up, others=[a, z], then=(3, 5)), ScriptedDice())
        assert not R.has(a, "prone") and R.position(a) == (3, 5)

    @pytest.mark.parametrize("aid", ["close_in", "back_off", "tackle", "drag", "flee"])
    def test_actions_that_carry_the_move(self, make_char, aid):
        a, z = aida_zoie(make_char, (3, 4), (5, 4))
        assert (
            R.why_not(
                a.session.state, R.Command(actor=a, action=common(aid), target=z, others=[a, z], then=(3, 5), env=set())
            )
            == f"{aid} carries the whole move: no move after it"
        )

    def test_a_slipping_action_carries_the_move(self, make_char):
        a, z = aida_zoie(make_char, (3, 4), (4, 4))
        spin = action(id="dance_floor_spin", range=["striking", "clinch"], set_range="apart", category="movement")
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=spin, target=z, others=[a, z], then=(2, 4), env=set()))
            == "dance_floor_spin carries the whole move: no move after it"
        )

    def test_then_on_the_action_cell_is_no_move(self, make_char):
        a, z = aida_zoie(make_char, (3, 4), (4, 4))
        jab = common("jab")
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=jab, target=z, others=[a, z], then=(3, 4), env=set()))
            is None
        )
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=jab, target=z, others=[a, z], then=(3, 4)),
                ScriptedDice({"attack": 9, "defense": 2, "damage": 3}),
            )
        )
        assert "moved_after" not in ev and "then_blocked" not in ev and R.position(a) == (3, 4)
        assert (
            R.why_not(
                a.session.state,
                R.Command(actor=a, action=jab, target=z, others=[a, z], to=(3, 5), then=(3, 5), env=set()),
            )
            is None
        )  # the cell of the first


class TestZoneAfterTheAction:
    def test_circling_after_a_jab(self, make_char):
        a, z = aida_zoie(make_char, (3, 2), (4, 2))
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("jab"), target=z, others=[a, z], then=(4, 1)),
                ScriptedDice({"attack": 1, "defense": 10}),
            )
        )
        assert R.position(a) == (4, 1) and R.dist(a, z) == 1
        assert ev["moved_after"]["how"] == "circle"
        assert "Then Aida Grassi circles around Zoie Ross." in ev["summary"]
        assert "then Aida Grassi moves 3,2 -> 4,1" in ev["beat"]

    @pytest.mark.parametrize("dice", [(9, 2, 1), (1, 10)])
    def test_no_stepping_out_of_reach(self, make_char, dice):
        a, z = aida_zoie(make_char, (3, 4), (4, 4))
        assert (
            R.why_not(
                a.session.state,
                R.Command(actor=a, action=common("jab"), target=z, others=[a, z], then=(2, 4), env=set()),
            )
            is None
        )
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("jab"), target=z, others=[a, z], then=(2, 4)),
                ScriptedDice(dict(zip(("attack", "defense", "damage"), dice))),
            )
        )
        assert R.position(a) == (3, 4)
        assert ev["then_blocked"] == "can't reach 2,4 after the action: next to Zoie Ross, stay in reach"

    def test_knocked_down_free_to_go(self, make_char):
        a = make_char("Aida Grassi")
        z = make_char("Zoie Ross", current={"hp": 1})
        put(a, 3, 4)
        put(z, 4, 4, a)
        a.session.resolve(
            R.Command(actor=a, action=common("jab"), target=z, others=[a, z], then=(2, 4)),
            ScriptedDice({"attack": 9, "defense": 2, "damage": 3}),
        )
        assert R.st(z)["hp"] <= 0 and R.position(a) == (2, 4)

    def test_one_cell_in_the_whole_turn(self, make_char):
        a, z = aida_zoie(make_char, (3, 4), (4, 4))
        jab = common("jab")
        assert (
            R.why_not(
                a.session.state,
                R.Command(actor=a, action=jab, target=z, others=[a, z], to=(3, 3), then=(3, 2), env=set()),
            )
            == "can't move after the action: next to Zoie Ross, one step only"
        )
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=jab, target=z, others=[a, z], then=(3, 6), env=set()))
            == "can't reach 3,6 after the action: next to Zoie Ross, one step only"
        )
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=jab, target=z, others=[a, z], then=(4, 5), env=set()))
            is None
        )
        assert R.then_reach(jab, a, z, None, [a, z]) == {(x, y) for x in (2, 3, 4) for y in (3, 4, 5)}
        assert R.then_reach(jab, a, z, (3, 3), [a, z]) == {(3, 3)}

    def test_a_new_enemys_reach_ends_the_second_move(self, make_char):
        a = make_char("Aida Grassi", current={"holding": dict(BOTTLE)})
        z, p = make_char("Zoie Ross"), make_char("Pete Rammer")
        put(a, 1, 3)
        put(z, 7, 3, a)
        put(p, 2, 5, a, z)
        throw = common("throw_object")
        assert (
            R.why_not(
                a.session.state, R.Command(actor=a, action=throw, target=z, others=[a, z, p], then=(1, 6), env=set())
            )
            is None
        )
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=throw, target=z, others=[a, z, p], then=(1, 6)),
                ScriptedDice({"attack": 1, "defense": 10}),
            )
        )
        assert R.position(a) == (1, 3)
        assert ev["then_blocked"] == "can't reach 1,6 after the action: an enemy's reach is in the way"


class TestSecondMoveTold:
    def test_making_for_the_door_after_a_pick_up(self, make_char, no_ground):
        a, z = aida_zoie(make_char, (4, 6), (8, 1))
        bottle = {**BOTTLE, "at": [4, 6]}
        no_ground.append(bottle)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("pick_up"), object=bottle, others=[a, z], then=(4, 8)), ScriptedDice()
            )
        )
        assert "moved" not in ev and ev["moved_after"]["how"] == "exit"
        assert ev["moved_after"]["path"] == [[4, 7], [4, 8]]
        assert ev["summary"].index("Then Aida Grassi makes for the door.") > ev["summary"].index("grab an object")
        assert not re.search(r"\d", ev["summary"]) and "turn" not in ev["summary"]

    def test_both_moves_in_order(self, make_char):
        a, z = aida_zoie(make_char, (2, 4), (4, 4))
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("jab"), target=z, others=[a, z], to=(3, 4), then=(3, 5)),
                ScriptedDice({"attack": 1, "defense": 10}),
            )
        )
        assert ev["moved"]["path"] == [[3, 4]] and ev["moved_after"]["path"] == [[3, 5]]
        s = ev["summary"]
        assert s.index("Aida Grassi closes in on Zoie Ross") < s.index("Aida Grassi: jab") < s.index("Then Aida")
        b = ev["beat"]
        assert b.index("Aida Grassi moves 2,4 -> 3,4") < b.index("then Aida Grassi moves 3,4 -> 3,5")

    def test_no_dice_and_no_stamina_for_the_second_move(self, make_char):
        def turn(then):
            a, z = aida_zoie(make_char, (3, 4), (4, 4), current={"stamina": 5})
            rng = ScriptedDice({"attack": 9, "defense": 2, "damage": 3})
            a.session.resolve(R.Command(actor=a, action=common("jab"), target=z, others=[a, z], then=then), rng)
            return [(x.name, x.spec) for x in rng.asked], rng.exhausted(), R.st(a)["stamina"], R.position(a)

        moved, still = turn((4, 5)), turn(None)
        assert moved[:3] == still[:3] == ([("attack", "1d10"), ("defense", "1d10"), ("damage", "1d4")], True, 5)
        assert moved[3] == (4, 5)

    def test_bleeding_after_the_second_move(self, make_char):
        a, z = aida_zoie(make_char, (3, 4), (4, 4), current={"conditions": {"bleeding": [2]}})
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("jab"), target=z, others=[a, z], then=(4, 5)),
                ScriptedDice({"attack": 9, "defense": 2, "damage": 3}),
            )
        )
        assert R.position(a) == (4, 5)
        assert ev["flags"][-1] == "Aida Grassi loses 1 HP to bleeding"


# =========================================================================== command line


def cli(capsys, *argv):
    code = R.main([str(x) for x in argv])
    return code, json.loads(capsys.readouterr().out)


@pytest.fixture
def sheets(make_char, tmp_path, monkeypatch):
    make_char("A")
    make_char("B")
    return tmp_path / "A.json", tmp_path / "B.json"


def on_disk(p):
    return saved_status(p)


class TestCli:
    def test_place(self, capsys, sheets):
        a, b = sheets
        assert cli(capsys, "place", a, "3,5")[0] == 0
        code, out = cli(capsys, "place", b, "4,5", "--with", a)
        assert code == 0 and out["position"] == [4, 5] and out["range"] == {"A": "striking"}
        assert "range" not in on_disk(a) and on_disk(a)["position"] == [3, 5]

    def test_placing_on_a_wall(self, capsys, sheets):
        a, _ = sheets
        before = a.read_bytes()
        code, out = cli(capsys, "place", a, "0,0")
        assert code == 1 and out["reason"] == "cell 0,0 blocks (the wall)"
        assert a.read_bytes() == before

    def test_range_places(self, capsys, sheets):
        a, b = sheets
        assert cli(capsys, "range", a, b, "clinch")[0] == 0
        assert R.cell_dist(on_disk(a)["position"], on_disk(b)["position"]) == 1

    def test_act_with_a_move(self, capsys, sheets):
        a, b = sheets
        cli(capsys, "place", a, "1,5")
        cli(capsys, "place", b, "5,5", "--with", a)
        code, ev = cli(capsys, "act", a, "jab", b, "--to", "4,5", "--seed", 3)
        assert code == 0 and ev["action"] == "jab" and ev["moved"]["to"] == [4, 5]
        assert on_disk(a)["position"] == [4, 5] and R.cell_dist(on_disk(a)["position"], on_disk(b)["position"]) == 1

    def test_act_refuses_an_unreachable_cell(self, capsys, sheets):
        a, b = sheets
        cli(capsys, "place", a, "1,5")
        cli(capsys, "place", b, "8,5", "--with", a)
        before = a.read_bytes()
        code, out = cli(capsys, "act", a, "jab", b, "--to", "7,5")
        assert code == 1 and out["reason"] == "can't reach 7,5: too far" and a.read_bytes() == before

    def test_not_placed(self, capsys, sheets):
        a, b = sheets
        cli(capsys, "place", a, "1,5")
        before = a.read_bytes()
        code, out = cli(capsys, "act", a, "jab", b)
        assert code == 1 and out["error"] == "not placed" and out["names"] == ["B"]
        assert a.read_bytes() == before
        code, out = cli(capsys, "options", a, b)
        assert code == 1 and out["names"] == ["B"]

    def test_options_list_reachable_cells(self, capsys, sheets):
        a, b = sheets
        cli(capsys, "place", a, "1,1")
        cli(capsys, "place", b, "8,8", "--with", a)
        code, out = cli(capsys, "options", a, b)
        assert code == 0 and out["position"] == [1, 1]
        assert [4, 4] in out["reachable"] and [5, 1] not in out["reachable"] and [1, 1] in out["reachable"]
        assert out["blocked"]["jab"].startswith("wrong range")  # judged from where they stand

    def test_status_prints_the_position(self, capsys, sheets):
        a, _ = sheets
        cli(capsys, "place", a, "2,3")
        assert cli(capsys, "status", a)[1]["A"]["position"] == [2, 3]

    def test_map_option(self, capsys, sheets, tmp_path):
        a, _ = sheets
        room = write_map(tmp_path, ["###", "#.#", "###"])
        assert cli(capsys, "--map", room, "place", a, "1,1")[0] == 0
        assert cli(capsys, "--map", room, "place", a, "2,1")[1]["reason"] == "cell 2,1 blocks (the wall)"


# =========================================================================== schema


class TestSchema:
    def test_movement_fields(self):
        base = migrate_action({"id": "x", "name": "x", "category": "movement", "target": "opponent", "auto": True})
        dash, unclinch = {"step": "dash"}, {"step": "unclinch"}
        assert R.schema.action_errors({**base, "on_hit": [dash]}) == ["on_hit[0] dash: can't go in on_hit"]
        assert R.schema.action_errors({**base, "before": [dash], "on_hit": [unclinch]}) == [
            "dash and unclinch can't be combined"
        ]
        assert R.schema.action_errors({**base, "before": [dash], "on_hit": [{"step": "push", "cells": 1}]}) == [
            "dash and push can't be combined"
        ]
        assert R.schema.action_errors({**base, "on_hit": [{"step": "push", "cells": 0}]}) == [
            "on_hit[0] push: cells must be an integer >= 1"
        ]
        assert R.schema.action_errors({**base, "before": [dash]}) == []
        assert R.schema.action_errors({**base, "before": [{"step": "disengage"}]}) == [
            "before[0] disengage: can't go in before"
        ]

    def test_speed_and_position(self, make_char):
        sheet = {k: v for k, v in make_char("A").items() if k != "_path"}
        assert R.schema.sheet_errors({**sheet, "speed": 0}) == ["speed must be an integer >= 1"]
        assert R.schema.sheet_errors({**sheet, "speed": 4}) == []
        cur = dict(R.fresh_status(sheet))
        assert R.schema.sheet_errors({**sheet, "current_status": {**cur, "position": [1, 2]}}) == []
        assert R.schema.sheet_errors({**sheet, "current_status": {**cur, "position": [1]}}) == [
            "current_status.position must be [x, y] or [x, y, level], integers >= 0"
        ]


# =========================================================================== paths (map-overlays)
BAR_MAP = str(paths.MAPS / "bar.json")
WAREHOUSE_MAP = str(paths.MAPS / "warehouse.json")


def straightness(start, dest, way) -> int:
    """The sum of R.deviation() over the cells of a way (what move_path() keeps least, after cost and hazards)."""
    return sum(R.deviation(start, dest, x) for x in way)


class TestPaths:
    @pytest.mark.parametrize("path, cells", [(None, [(2, 4), (5, 4), (7, 7)]), (BAR_MAP, [(2, 9), (12, 7), (19, 12)])])
    def test_paths_are_cheapest_and_legal_and_change_nothing(self, make_char, path, cells):
        grid = R.load_map(path) if path else R.default_grid()
        a, b, c = make_char("A", speed=7), make_char("B", side="x"), make_char("C")
        for ch, cell in zip((a, b, c), cells):
            R.place_scene(ch, cell, [o for o in (a, b, c) if o is not ch and R.position(o)], grid)
        chars = [a, b, c]
        for kw in ({}, {"budget": 12}, {"zoc": False}):
            plain = R.reachable(a, chars, grid, **kw)
            spent, prev = R.reachable(a, chars, grid, paths=True, **kw)
            assert spent == plain and list(spent) == list(plain)  # the same cells, costs and order
            hot = R.known_enter_cells(grid)
            for cell, cost in spent.items():
                way = R.move_path(a, cell, chars, grid, **kw)
                found = R.path_to(prev, cell)  # the search's own way: as cheap, as few hazards, never straighter
                assert sum(x in hot for x in way) == sum(x in hot for x in found)
                assert straightness(R.position(a), cell, way) <= straightness(R.position(a), cell, found)
                assert (way[-1] if way else R.position(a)) == cell
                steps = [R.position(a)] + way
                assert all(R.cell_dist(p, q) == 1 for p, q in zip(steps, steps[1:]))  # one step at a time
                assert sum(grid["cells"][x]["cost"] for x in way) == cost  # the cheapest: what it says it spent
                assert not any(grid["cells"][x]["blocks"] and not grid["cells"][x]["cross"] for x in way)
        for aid in ("close_in", "back_off"):
            act = common(aid)
            assert R.move_cells(act, a, chars, grid, paths=True)[0] == R.move_cells(act, a, chars, grid)

    def test_off_the_reachable_cells_there_is_no_path(self, make_char):
        grid = R.default_grid()
        a, b = make_char("A"), make_char("B", side="x")
        R.place_scene(a, (2, 4), [], grid)
        R.place_scene(b, (6, 4), [a], grid)
        assert R.move_path(a, (2, 4), [a, b], grid) == []
        assert R.move_path(a, (6, 4), [a, b], grid) is None  # taken
        assert R.move_path(a, (0, 0), [a, b], grid) is None  # a wall
        assert R.move_path(a, (8, 8), [a, b], grid) is None  # too far
        assert R.move_path(make_char("Z"), (3, 3), [a, b], grid) is None  # not placed

    def test_path_to(self):
        prev = {(0, 0): None, (1, 0): (0, 0), (2, 1): (1, 0)}
        assert R.path_to(prev, (2, 1)) == [(1, 0), (2, 1)]
        assert R.path_to(prev, (0, 0)) == [] and R.path_to(prev, (9, 9)) == []

    def test_line_cells_walk_the_sight_line(self):
        assert R.line_cells((0, 0), (3, 0)) == [(1, 0), (2, 0)]
        assert R.line_cells((0, 0), (2, 2)) == [(1, 1)]
        assert R.line_cells((1, 1), (2, 2)) == []
        bar = R.load_map(BAR_MAP)
        for a, b in [((14, 2), (19, 2)), ((2, 2), (20, 12)), ((5, 9), (13, 5)), ((1, 14), (22, 1))]:
            clear = lambda p, q: not any(x in bar["opaque"] for x in R.line_cells(p, q))  # noqa: E731
            assert R.sees(a, b, bar) <= (clear(a, b) or clear(b, a))  # seeing needs one line with nothing opaque
        assert not R.sees((14, 2), (19, 2), bar) and R.sees((14, 2), (14, 6), bar)


# =========================================================================== straight paths (straight-paths)
MAPS_DIR = paths.MAPS
REACH_SCENES = [
    ("arena.json", [(2, 4), (6, 4), (4, 6)]),
    ("bar.json", [(2, 9), (12, 7), (19, 12)]),
    ("warehouse.json", [(25, 25), (30, 30), (22, 26)]),
]
REACH_DIGEST = "42f5d6780dd6bb2c5244213e9be9b533ea43cd411e8d1fa942280771fb013887"  # main before straight-paths


def scene_on(make_char, grid, cells, speed=7):
    a, b, c = make_char("A", speed=speed), make_char("B", side="x"), make_char("C")
    done = []
    for ch, cell in zip((a, b, c), cells):
        R.place_scene(ch, cell, done, grid)
        done.append(ch)
    return done


def all_keys(a, grid, budget) -> dict:
    """Brute force on a scene with nobody else: every way of at most `budget` steps from A's cell under the
    movement rules (blocking, crossable, corners, costs), and for each end cell the least (cost, known enter cells,
    deviation) over them."""
    cells, solid, hot = grid["cells"], grid["solid"], R.known_enter_cells(grid)
    start = R.position(a)
    out: dict = {}

    def go(cur, k, h, way):
        for dx, dy in R.DIRECTIONS.values():
            x, y = cur
            n = (x + dx, y + dy)
            e = cells.get(n)
            if e is None or (e["blocks"] and not e["cross"]) or n == start or n in way:
                continue
            if (
                dx
                and dy
                and ((x + dx, y) in solid or (x + dx, y) not in cells)
                and ((x, y + dy) in solid or (x, y + dy) not in cells)
            ):
                continue
            nk = k + e["cost"]
            if nk > budget:
                continue
            nway = way + (n,)
            nh = h + (n in hot)
            if not e["blocks"]:
                key = (nk, nh, sum(R.deviation(start, n, c) for c in nway))
                if n not in out or key < out[n]:
                    out[n] = key
            go(n, nk, nh, nway)

    go(start, 0, 0, ())
    return out


class TestStraightPaths:
    def test_along_the_row_on_the_bar(self, make_char):
        bar = R.load_map(BAR_MAP)
        a = make_char("A")
        R.place_scene(a, (4, 8), [], bar)
        assert R.move_path(a, (10, 8), [a], bar, budget=8) == [(5, 8), (6, 8), (7, 8), (8, 8), (9, 8), (10, 8)]
        spent, prev = R.reachable(a, [a], bar, budget=8, paths=True)
        assert R.path_to(prev, (10, 8)) != R.move_path(a, (10, 8), [a], bar, budget=8)  # the search's own zigzags

    def test_a_diagonal(self, make_char):
        a = make_char("A", speed=6)
        R.place_scene(a, (2, 2), [])
        assert R.move_path(a, (5, 5), [a]) == [(3, 3), (4, 4), (5, 5)]
        assert R.move_path(a, (5, 2), [a]) == [(3, 2), (4, 2), (5, 2)]
        assert R.move_path(a, (2, 7), [a]) == [(2, 3), (2, 4), (2, 5), (2, 6), (2, 7)]

    def test_an_l_shaped_move_hugs_the_line(self, make_char):
        a = make_char("A", speed=6)
        R.place_scene(a, (1, 1), [])
        way = R.move_path(a, (7, 3), [a])
        assert len(way) == 6 and way[-1] == (7, 3)
        # every cell within a cell of the straight line: the two diagonal steps spread out, not bunched at one end
        assert all(abs(6 * (y - 1) - 2 * (x - 1)) <= 6 for x, y in way)
        assert way == [(2, 1), (3, 2), (4, 2), (5, 2), (6, 3), (7, 3)]

    def test_round_an_obstacle(self, make_char, tmp_path):
        path = tmp_path / "pillar.json"
        rows = ["#########", "#.......#", "#.......#", "#...#...#", "#.......#", "#.......#", "#########"]
        path.write_text(
            json.dumps(
                {
                    "name": "Pillar",
                    "rows": rows,
                    "legend": {"#": {"name": "the wall", "tags": ["wall"], "blocks": True}},
                }
            )
        )
        grid = R.load_map(str(path))
        a = make_char("A", speed=8)
        R.place_scene(a, (1, 3), [], grid)
        way = R.move_path(a, (7, 3), [a], grid)
        assert len(way) == 6 and (4, 3) not in way and way[-1] == (7, 3)
        assert way == [(2, 3), (3, 3), (4, 2), (5, 3), (6, 3), (7, 3)]  # round the pillar by one cell, back on the line
        keys = all_keys(a, grid, 5)
        for cell, key in keys.items():  # exact: the least key over every way there
            w = R.move_path(a, cell, [a], grid, budget=5)
            assert (sum(grid["cells"][x]["cost"] for x in w), 0, straightness((1, 3), cell, w)) == key

    @pytest.mark.parametrize("start", [(3, 9), (7, 7), (13, 11)])
    def test_exact_on_the_bar(self, make_char, start):
        """Against brute force over every way of up to 4 steps: cost, then glass and chairs, then the line."""
        bar = R.load_map(BAR_MAP)
        a = make_char("A")
        R.place_scene(a, start, [], bar)
        hot = R.known_enter_cells(bar)
        keys = all_keys(a, bar, 4)
        assert keys
        for cell, key in keys.items():
            w = R.move_path(a, cell, [a], bar, budget=4)
            assert (
                sum(bar["cells"][x]["cost"] for x in w),
                sum(x in hot for x in w),
                straightness(start, cell, w),
            ) == key

    def test_deterministic(self, make_char):
        bar = R.load_map(BAR_MAP)
        chars = scene_on(make_char, bar, [(2, 9), (12, 7), (19, 12)])
        a = chars[0]
        spent = R.reachable(a, chars, bar)
        first = {cell: R.move_path(a, cell, chars, bar) for cell in spent}
        again = R.copy_fighters(chars)
        assert {cell: R.move_path(again[0], cell, again, bar) for cell in spent} == first

    def test_reachable_is_unchanged(self, make_char):
        """reachable()'s cells, costs and their order on the arena, the bar and the warehouse, as before."""
        h = hashlib.sha256()
        for name, cells in REACH_SCENES:
            grid = R.load_map(str(MAPS_DIR / name))
            for speed in (3, 7):
                a, b, c = (conftest.stub("A", speed=speed), conftest.stub("B", side="x"), conftest.stub("C"))
                done = []
                for ch, cell in zip((a, b, c), cells):
                    R.place_scene(ch, cell, done, grid)
                    done.append(ch)
                for kw in ({}, {"budget": 12}, {"zoc": False}, {"ignore": ["B"]}):
                    spent = R.reachable(a, done, grid, **kw)
                    assert (
                        spent
                        == R._search(
                            a, done, grid, None, kw.get("budget"), zoc=kw.get("zoc", True), ignore=kw.get("ignore", ())
                        )[0]
                    )
                    h.update(repr((name, speed, sorted(kw.items()), list(spent.items()))).encode())
                    for cell, cost in spent.items():  # every way there costs what reachable() says
                        way = R.move_path(a, cell, done, grid, **kw)
                        assert sum(grid["cells"][x]["cost"] for x in way) == cost
        assert h.hexdigest() == REACH_DIGEST

    def test_a_dash_records_the_straight_way(self, make_char):
        bar = R.load_map(BAR_MAP)
        a, b = make_char("A"), make_char("B")
        R.place_scene(a, (4, 8), [], bar)
        R.place_scene(b, (11, 8), [a], bar)
        use_grid(a.session, bar)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("close_in"), target=b, others=[a, b], to=(10, 8)), ScriptedDice()
            )
        )
        assert ev["moved"]["path"] == [[x, 8] for x in range(5, 11)]
        assert "terrain" not in ev  # along the row: no chairs, no glass

    def test_a_drag_takes_the_straightest_way(self, make_char):
        a, b = make_char("A"), make_char("B")
        R.place_scene(a, (4, 4), [])
        R.place_scene(b, (3, 4), [a])
        clinch(a, b)
        prev = R.drag_paths(a, b, [a, b], R.default_grid(), 2)
        assert R.path_to(prev, (6, 4)) == [(5, 4), (6, 4)] and prev[(6, 4)] == (5, 4)
        assert R.path_to(prev, (6, 6)) == [(5, 5), (6, 6)]
        for cell in prev:  # every way: the straightest of the shortest, its last step what the dict says
            way = R.path_to(prev, cell)
            assert way[-1] == cell and prev[cell] == (way[-2] if len(way) > 1 else (4, 4))
            assert len(way) == R.drag_steps(prev, cell)

    def test_a_long_drag_is_straight_to_the_end(self, make_char):
        """Each destination keeps its own way (against brute force over every way of fewest steps), even where it
        differs from the way to the cells on it."""
        a, b = make_char("A"), make_char("B")
        R.place_scene(a, (1, 1), [])
        R.place_scene(b, (1, 2), [a])
        clinch(a, b)
        grid = R.default_grid()
        prev = R.drag_paths(a, b, [a, b], grid, 4)
        start = (1, 1)

        def ways(cur, k):
            if k == 0:
                yield ()
                return
            for dx, dy in R.DIRECTIONS.values():
                n = (cur[0] + dx, cur[1] + dy)
                if not R.blocking(grid, n):
                    for rest in ways(n, k - 1):
                        yield (n, *rest)

        for cell in prev:
            way = R.path_to(prev, cell)
            k = R.cell_dist(start, cell)
            assert len(way) == k and way[-1] == cell  # fewest steps
            assert all(R.cell_dist(p, q) == 1 for p, q in zip([start, *way], way))
            best = min(straightness(start, cell, w) for w in ways(start, k) if w[-1] == cell)
            assert straightness(start, cell, way) == best
        assert R.path_to(prev, (5, 1)) == [(2, 1), (3, 1), (4, 1), (5, 1)]
        assert R.path_to(prev, (5, 5)) == [(2, 2), (3, 3), (4, 4), (5, 5)]


def test_a_push_out_through_the_door_stops_at_the_edge(make_char):
    """The arena's door is on its edge: a shove from inside slams into nothing (off the map), no wall named."""
    g = R.default_grid()
    a, b = make_char("A"), make_char("B")
    scene = [a, b]
    R.place_scene(a, (4, 8), scene, g)
    R.place_scene(b, (4, 9), scene, g)
    info: dict = {}
    assert R.push(b, a, 1, scene, g, info=info) == 1 and R.position(b) == (4, 9) and "against" not in info
