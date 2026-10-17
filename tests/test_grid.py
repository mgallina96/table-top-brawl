"""The grid: maps, positions, distance derived from cells, speed, the move before the action, zone of control,
movement actions (dash, disengage, push), closing in and slipping away, the CLI and the summary's sentence.

The default arena (maps/arena.json) is 10x10: walls on the border (x or y = 0 or 9), a door at 4,9; the floor is
x and y 1..8. Fighters are placed explicitly with R.place() unless a test is about set_range()'s placement."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

import resolve as R
from conftest import ScriptedRNG, action, common, saved_status


def put(c, x, y, *others):
    R.place(c, (x, y), others)


def write_map(tmp_path, rows, legend=None, name="Room"):
    path = tmp_path / "room.json"
    path.write_text(json.dumps({"name": name, "rows": rows, "legend": legend or {
        "#": {"name": "the wall", "tags": ["wall"], "blocks": True}}}), encoding="utf-8")
    return path


# =========================================================================== maps
class TestMaps:
    def test_default_arena(self):
        g = R.default_grid()
        assert (g["name"], g["w"], g["h"]) == ("Arena", 10, 10)
        assert R.blocking(g, (0, 0)) and R.blocking(g, (9, 5)) and not R.blocking(g, (1, 1))
        assert g["cells"][(4, 9)] == {"name": "the door", "tags": ["exit"], "blocks": False, "cost": 1,
                                      "cross": False, "opaque": False, "effects": [], "hidden": False,
                                      "spent_name": None}
        assert R.blocking(g, (-1, 3)) and R.blocking(g, (10, 3))  # off the map

    def test_plain_legends_are_unchanged(self):
        g = R.default_grid()
        assert not g["terrain"] and not g["hazards"]
        for cell, e in g["cells"].items():
            assert e["opaque"] == e["blocks"] and not e["effects"] and not e["cross"]
            assert e["blocks"] or R.cost(g, cell) == 1

    def test_floor_is_implied(self, tmp_path):
        g = R.load_map(write_map(tmp_path, ["#..", "#.."]))
        assert g["cells"][(1, 0)] == {"name": "the floor", "tags": [], "blocks": False, "cost": 1, "cross": False,
                                      "opaque": False, "effects": [],
                                      "hidden": False, "spent_name": None}
        assert (g["w"], g["h"]) == (3, 2)

    @pytest.mark.parametrize("rows, legend, msg", [
        (["..T", "..."], None, "rows: unknown glyph 'T'"),
        (["..........", "........."], None, "rows must all have the same length"),
        ([], None, "rows must not be empty"),
        (["#"], {"#": {"name": "w", "tags": ["Bad"]}}, "legend '#': tags must be a list of snake_case words"),
        (["#"], {"#": {"name": "w", "solid": True}}, "legend '#': unknown fields ['solid']"),
    ])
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
        (tmp_path / "ragged.json").write_text(json.dumps({"name": "R", "rows": ["...", ".."], "legend": {}}),
                                              encoding="utf-8")
        cat = R.map_catalog(tmp_path)
        assert [Path(c["path"]).name for c in cat] == ["bad.json", "ragged.json", "room.json"]
        bad, ragged, room = cat
        assert bad["grid"] is None and "can't read the map" in bad["error"]
        assert ragged["grid"] is None and ragged["error"].endswith("rows must all have the same length")
        assert room["error"] is None and room["grid"]["name"] == "Room" and room["path"] == str(good)
        # nothing cached for a broken file: fixed, it loads on the next call
        (tmp_path / "ragged.json").write_text(json.dumps({"name": "R", "rows": ["...", "..."], "legend": {}}),
                                              encoding="utf-8")
        assert R.map_catalog(tmp_path)[1]["grid"]["name"] == "R"

    def test_subfolders_and_hidden(self, tmp_path):
        (tmp_path / "bars").mkdir()
        (tmp_path / ".drafts").mkdir()
        for p in (tmp_path / "bars" / "dive.json", tmp_path / ".drafts" / "old.json", tmp_path / ".hidden.json",
                  tmp_path / "a.json"):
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
        assert R.dist(a, b) == 1 and R.get_range(a, b) == R.get_range(b, a) == "striking"
        R.place(b, (4, 4), [a])
        assert R.get_range(a, b) == "apart"

    def test_place_refusals(self, make_char):
        a, b = make_char("Marco"), make_char("Dario")
        put(b, 3, 4)
        with pytest.raises(ValueError, match="cell 3,4 is taken by Dario"):
            R.place(a, (3, 4), [b])
        with pytest.raises(ValueError, match=re.escape("cell 0,0 blocks (the wall)")):
            R.place(a, (0, 0), [b])
        assert R.position(a) is None

    def test_three_fighters_stay_consistent(self, make_char):
        a, b, c = make_char("A"), make_char("B"), make_char("C")
        put(a, 2, 2)
        put(b, 3, 2, a)
        R.relate(a, b, "clinch")
        put(c, 5, 2, a, b)
        assert R.get_range(c, a) == R.get_range(c, b) == "apart"
        assert R.get_range(a, b) == "clinch"
        R.place(c, (4, 2), [a, b])  # next to B only
        assert R.get_range(c, b) == "striking" and R.get_range(c, a) == "apart"
        assert R.get_range(a, b) == "clinch"  # still adjacent: the grip holds

    def test_a_clinch_ends_when_the_pair_is_no_longer_adjacent(self, make_char):
        a, b = make_char("A"), make_char("B")
        R.set_range(a, b, "clinch")
        R.st(b).update(pinned_by="A", submission_progress=1)
        R.st(b)["conditions"].update(pinned=None, prone=None)
        x, y = R.position(a)
        R.move_to(a, (x - 1, y), [b])
        assert R.get_range(a, b) == "apart"
        assert R.st(b)["pinned_by"] is None and "pinned" not in R.st(b)["conditions"]
        assert R.st(b)["submission_progress"] == 0

    def test_set_range_places_unplaced_fighters(self, make_char):
        a, b = make_char("A"), make_char("B")
        R.set_range(a, b, "apart")
        assert R.position(a) == (3, 4) and R.position(b) == (6, 4)
        R.set_range(a, b, "clinch")  # a distance change moves the second one
        assert R.position(a) == (3, 4) and R.dist(a, b) == 1 and R.get_range(a, b) == "clinch"
        R.set_range(a, b, "striking")  # relation only
        assert R.dist(a, b) == 1 and R.get_range(a, b) == "striking"

    def test_set_range_keeps_out_of_a_third_fighters_way(self, make_char):
        """Pinning scenes: C next to A, who holds B; C isn't put on B's cell and stays apart from B."""
        a, b, c = make_char("A"), make_char("B"), make_char("C")
        R.set_range(a, b, "clinch")
        R.set_range(c, a, "striking")
        assert len({R.position(x) for x in (a, b, c)}) == 3
        assert R.dist(c, a) == 1 and R.dist(c, b) >= 2

    def test_the_dead_leave_the_grid(self, make_char):
        a, b = make_char("Aida"), make_char("Dario")
        put(a, 2, 2)
        put(b, 3, 2, a)
        R.relate(a, b, "clinch")
        a["current_status"]["hp"] = -30  # killed on the grid (the dead can't be placed)
        R.cleanup([a, b])
        assert R.position(a) is None and R.get_range(b, a) == "apart"
        put(make_char("C"), 2, 2, a, b)  # the cell is free again

    def test_flee_leaves_the_grid(self, make_char):
        a, b = make_char("A"), make_char("B")
        R.set_range(a, b, "apart")
        ev = R.resolve(a, common("flee"), b, None, ScriptedRNG(9, 2), [a, b])
        assert ev["fled"] and R.position(a) is None and R.get_range(b, a) == "apart"

    def test_the_dead_record_where_they_fell(self, make_char):
        a, b = make_char("A"), make_char("B")
        put(a, 3, 4)
        put(b, 4, 4, a)
        b["current_status"]["hp"] = -30
        R.cleanup([a, b])
        assert R.position(b) is None and b["current_status"]["died_at"] == [4, 4]
        R.cleanup([a, b])  # buried twice: still where they fell
        assert R.position(b) is None and b["current_status"]["died_at"] == [4, 4]
        assert R.reachable(a, [a, b], R.default_grid()).get((4, 4)) == 1  # a body is no obstacle
        ev = R.resolve(a, common("wait"), None, None, ScriptedRNG(), [a, b], to=(4, 4))
        assert ev["result"] == "auto" and R.position(a) == (4, 4)
        assert b["current_status"]["died_at"] == [4, 4]

    def test_unplaced_dead_record_nothing(self, make_char):
        a, b = make_char("A"), make_char("B", current={"hp": -30})
        R.cleanup([a, b])
        assert "died_at" not in b["current_status"]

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
        before = json.dumps(dario["current_status"], sort_keys=True)
        assert R.place_problem(dario, (3, 3), [a]) == "Dario is dead"
        assert R.place_problem(dario, (0, 0), [a]) == "Dario is dead"  # before any cell check
        with pytest.raises(ValueError, match="^Dario is dead$"):
            R.place(dario, (3, 3), [a])
        assert R.position(dario) is None and dario["current_status"]["died_at"] == [5, 5]
        assert json.dumps(dario["current_status"], sort_keys=True) == before

    def test_set_range_refuses_the_dead(self, make_char):
        a, b = make_char("A"), make_char("B")
        dario = make_char("Dario", current={"hp": -30, "conditions": {"down": None}, "died_at": [5, 5]})
        put(a, 3, 4)
        put(b, 6, 4, a)
        snap = [json.dumps(c["current_status"], sort_keys=True) for c in (a, b, dario)]
        for x, y in ((a, dario), (dario, a)):
            with pytest.raises(ValueError, match="^Dario is dead$"):
                R.set_range(x, y, "striking", [b])
        b["current_status"]["hp"] = -30  # placed, then dead (not buried yet): nobody moves either
        snap[1] = json.dumps(b["current_status"], sort_keys=True)
        with pytest.raises(ValueError, match="^B is dead$"):
            R.set_range(a, b, "striking")
        assert [json.dumps(c["current_status"], sort_keys=True) for c in (a, b, dario)] == snap

    def test_the_fled_record_nothing(self, make_char):
        a, b = make_char("A"), make_char("B")
        R.set_range(a, b, "apart")
        R.resolve(a, common("flee"), b, None, ScriptedRNG(9, 2), [a, b])
        R.cleanup([a, b])
        assert R.position(a) is None and "died_at" not in a["current_status"]

    def test_reset_clears_the_position(self, capsys, make_char, tmp_path, monkeypatch):
        a, b = make_char("A"), make_char("B")
        R.set_range(a, b, "striking")
        R.save(a)
        assert R.main(["reset", a["_path"]]) == 0
        assert "position" not in saved_status((tmp_path / "a.json"))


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

    def test_creatures_copy_their_speed(self, tmp_path, monkeypatch):
        (tmp_path / "c.json").write_text(json.dumps({"creatures": [{
            "id": "hare", "name": "Hare", "creature_type": "beast", "speed": 7,
            "stats": dict.fromkeys(R.STATS, 3)}]}), encoding="utf-8")
        monkeypatch.setattr(R, "COMMON_CREATURES_PATH", tmp_path / "c.json")
        (hare,) = R.spawn_creature("hare", tmp_path / "den")
        assert hare["speed"] == 7 and R.speed(hare) == 7


class TestReachable:
    def test_walls_block(self, make_char):
        a = make_char("A")  # speed 3
        put(a, 1, 1)
        cells = R.reachable(a, [a])
        assert (0, 1) not in cells and (4, 1) in cells and (1, 1) in cells

    def test_no_corner_cutting(self, make_char, tmp_path):
        grid = R.load_map(write_map(tmp_path, [
            ".....",
            ".#...",
            "..#..",
            ".....",
        ]))
        a = make_char("A")
        R.place(a, (1, 2), [], grid)  # 2,1 is free diagonally only between the walls at 1,1 and 2,2
        cells = R.reachable(a, [a], grid, budget=1)
        assert (2, 1) not in cells and (0, 1) in cells and (2, 3) in cells

    def test_passing_allies_and_the_down(self, make_char):
        a = make_char("A", side="bar")
        ally = make_char("Ally", side="bar")
        down = make_char("Down", current={"hp": 0, "conditions": {"down": None, "wounded": None}})
        foe = make_char("Foe")
        put(a, 1, 4)
        R.place(ally, (2, 3), [a])
        R.place(down, (2, 4), [a, ally])
        R.place(foe, (2, 5), [a, ally, down])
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
        why = R.why_not(common("jab"), a, b, set(), None, [a, b], to=(4, 2))
        assert why == "can't reach 4,2: next to Dario, one step only"

    def test_stopped_on_arrival(self, make_char):
        a, b = make_char("A", stats={"AGI": 9}), make_char("B")  # speed 5
        put(a, 1, 4)
        put(b, 5, 4, a)
        cells = R.reachable(a, [a, b])
        assert cells[(4, 4)] == 3  # next to B: the move ends there
        assert (6, 4) not in cells and (7, 4) not in cells  # beyond B, only through its reach
        assert (3, 1) in cells  # around, out of reach, is fine

    def test_packmates_dont_hold_each_other(self, tmp_path):
        w1, w2 = R.spawn_creature("wolf", tmp_path / "den", count=2)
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
            R.move_to(b, (4, 4), [a])
            R.relate(a, b, "clinch")
        elif how == "down":
            R.st(a).update(hp=0)
            R.st(a)["conditions"].update(down=None)
        else:
            R.st(a)["conditions"][how] = None
        assert R.reachable(a, [a, b]) == {(3, 4): 0}
        why = R.reach_problem(a, (3, 3), [a, b])
        assert why == {"clinch": "can't move: clinched with Dario", "pinned": "can't move: pinned",
                       "prone": "can't move: on the ground", "down": "can't move: down"}[how]


# =========================================================================== move, then act


class TestMoveThenAct:
    def test_move_and_jab(self, make_char):
        a, b = make_char("Marco"), make_char("Dario")  # speed 3
        put(a, 2, 4)
        put(b, 6, 4, a)
        jab = common("jab")
        assert R.why_not(jab, a, b, set(), None, [a, b]).startswith("wrong range")
        assert R.why_not(jab, a, b, set(), None, [a, b], to=(5, 4)) is None
        assert R.position(a) == (2, 4)  # judged on copies
        ev = R.resolve(a, jab, b, None, ScriptedRNG(9, 2, 3), [a, b], to=(5, 4))
        assert R.position(a) == (5, 4) and R.get_range(a, b) == "striking"
        assert ev["result"] == "crit" and ev["damage"] > 0
        assert {k: ev["moved"][k] for k in ("from", "to", "toward", "how")} == {
            "from": [2, 4], "to": [5, 4], "toward": "Dario", "how": "close"}
        assert ev["summary"].startswith("Marco closes in on Dario. Marco: jab against Dario")
        assert ev["beat"].startswith("Marco moves 2,4 -> 5,4; Marco tries: jab")

    def test_too_far(self, make_char):
        a, b = make_char("A"), make_char("B")
        put(a, 2, 2)
        put(b, 2, 8, a)
        before = json.dumps(R.st(a))
        assert R.why_not(common("guard"), a, None, set(), None, [a, b], to=(7, 2)) == "can't reach 7,2: too far"
        assert json.dumps(R.st(a)) == before

    def test_blocked_and_taken(self, make_char):
        a, b = make_char("A"), make_char("Dario")
        put(a, 2, 2)
        put(b, 4, 2, a)
        assert R.why_not(common("guard"), a, None, set(), None, [a, b], to=(0, 2)) == "can't reach 0,2: blocked"
        assert R.why_not(common("guard"), a, None, set(), None, [a, b], to=(4, 2)) == \
            "can't reach 4,2: taken by Dario"

    def test_no_dice_for_movement(self, make_char):
        def turn(move):
            a, b = make_char("A"), make_char("B")
            put(a, 2, 4)
            put(b, 5, 4 if move else 3, a)
            if not move:
                R.move_to(a, (4, 4), [b])
            rng = ScriptedRNG(9, 2, 3)
            ev = R.resolve(a, common("jab"), b, None, rng, [a, b], to=(4, 4) if move else None)
            return rng.calls, ev["damage"], rng.exhausted()

        assert turn(True) == turn(False)

    def test_moving_is_free(self, make_char):
        a, b = make_char("A", current={"stamina": 5}), make_char("B")
        put(a, 1, 4)
        put(b, 8, 8, a)
        R.resolve(a, action(id="feint", target="self", cost=2, category="defense"), None, None, ScriptedRNG(),
                  [a, b], to=(4, 4))
        assert R.position(a) == (4, 4) and R.st(a)["stamina"] == 4

    def test_standing_still_says_nothing_about_moving(self, make_char):
        a, b = make_char("A"), make_char("B")
        R.set_range(a, b, "striking")
        ev = R.resolve(a, common("jab"), b, None, ScriptedRNG(9, 2, 3), [a, b])
        assert "moved" not in ev and not ev["summary"].startswith("A closes")
        ev = R.resolve(a, common("guard"), None, None, ScriptedRNG(), [a, b], to=R.position(a))
        assert "moved" not in ev

    def test_backing_away_and_just_moving(self, make_char):
        a, b = make_char("A"), make_char("B")
        put(a, 3, 4)
        put(b, 6, 4, a)
        ev = R.resolve(a, common("taunt"), b, None, ScriptedRNG(1, 10), [a, b], to=(1, 4))
        assert ev["summary"].startswith("A backs off toward the wall. ")  # 1,4 is by the wall
        ev = R.resolve(a, common("guard"), None, None, ScriptedRNG(), [a, b], to=(1, 5))
        assert ev["summary"].startswith("A moves over by the wall. ")
        assert not re.search(r"\d", ev["summary"])


# =========================================================================== movement actions


class TestMovementActions:
    def test_dash_across_the_room(self, make_char):
        a, b = make_char("A"), make_char("B")  # speed 3: a dash covers 6
        put(a, 1, 1)
        put(b, 8, 8, a)
        dash = common("close_in")
        assert R.why_not(dash, a, b, set(), None, [a, b], to=(7, 1)) is None
        assert R.why_not(dash, a, b, set(), None, [a, b], to=(8, 1)) == "can't reach 8,1: too far"
        rng = ScriptedRNG()
        ev = R.resolve(a, dash, b, None, rng, [a, b], to=(7, 1))
        assert R.position(a) == (7, 1) and ev["result"] == "auto" and ev["damage"] == 0 and not rng.calls

    def test_dash_goes_toward_the_target_by_default(self, make_char):
        a, b = make_char("A"), make_char("B")
        put(a, 1, 4)
        put(b, 6, 4, a)
        ev = R.resolve(a, common("close_in"), b, None, ScriptedRNG(), [a, b])
        assert R.position(a) == (5, 4) and R.get_range(a, b) == "striking"
        assert ev["summary"].startswith("A closes in on B. ")
        assert R.why_not(common("close_in"), a, b, set(), None, [a, b]) == "nowhere to go closer to B"

    def test_dash_is_held_by_the_zone_of_control(self, make_char):
        a, b, c = make_char("A"), make_char("B"), make_char("C")
        put(a, 3, 4)
        put(b, 4, 4, a)
        put(c, 8, 8, a, b)
        assert R.why_not(common("close_in"), a, c, set(), None, [a, b, c], to=(5, 6)) == \
            "can't reach 5,6: next to B, one step only"

    def test_disengage_hit(self, make_char):
        a, b = make_char("A"), make_char("B")
        put(a, 3, 4)
        put(b, 4, 4, a)
        back = common("back_off")
        assert R.why_not(back, a, b, set(), None, [a, b], to=(1, 2)) is None  # 2 steps: free of B's reach
        ev = R.resolve(a, back, b, None, ScriptedRNG(9, 2), [a, b], to=(1, 2))
        assert ev["result"] == "crit" and R.position(a) == (1, 2) and R.get_range(a, b) == "apart"
        assert ev["summary"].startswith("A backs off toward the wall. ")

    def test_disengage_miss_stays(self, make_char):
        a, b = make_char("A"), make_char("B")
        put(a, 3, 4)
        put(b, 4, 4, a)
        ev = R.resolve(a, common("back_off"), b, None, ScriptedRNG(1, 10), [a, b], to=(1, 2))
        assert ev["result"] == "miss" and R.position(a) == (3, 4) and R.get_range(a, b) == "striking"
        assert "moved" not in ev

    def test_disengage_by_default_goes_far(self, make_char):
        a, b = make_char("A"), make_char("B")
        put(a, 3, 4)
        put(b, 4, 4, a)
        R.resolve(a, common("back_off"), b, None, ScriptedRNG(9, 2), [a, b])
        assert R.dist(a, b) == 3 and R.position(a) == (1, 2)  # as far as it gets, in the fewest steps

    def test_shove_pushes(self, make_char):
        a, b = make_char("A"), make_char("B")
        put(a, 3, 4)
        put(b, 4, 5, a)
        ev = R.resolve(a, common("shove"), b, None, ScriptedRNG(9, 5), [a, b])
        assert R.position(b) == (5, 6) and R.get_range(a, b) == "apart"
        assert ev["pushed"] == 1 and "push_blocked" not in ev

    def test_shove_into_the_wall(self, make_char):
        a, b = make_char("A"), make_char("B")
        put(a, 2, 4)
        put(b, 1, 4, a)
        ev = R.resolve(a, common("shove"), b, None, ScriptedRNG(9, 5), [a, b])
        assert R.position(b) == (1, 4) and ev["push_blocked"] == 1 and ev["pushed"] == 0
        assert R.get_range(a, b) == "striking"

    def test_shoved_out_of_the_clinch(self, make_char):
        c, a, b = make_char("C"), make_char("A"), make_char("B")
        put(c, 1, 4)
        put(a, 2, 4, c)
        put(b, 1, 5, c, a)
        R.relate(a, b, "clinch")
        R.st(b).update(pinned_by="A")
        R.st(b)["conditions"].update(pinned=None, prone=None)
        R.resolve(c, common("shove"), a, None, ScriptedRNG(9, 5), [c, a, b])
        assert R.position(a) == (3, 4) and R.get_range(a, b) == "apart"
        assert R.st(b)["pinned_by"] is None and "pinned" not in R.st(b)["conditions"]

    def test_push_snaps_to_the_nearest_direction(self):
        assert R.snap(3, 1) == (1, 0) and R.snap(2, 1) == (1, 1) and R.snap(2, 2) == (1, 1)
        assert R.snap(-1, 3) == (0, 1) and R.snap(0, 0) == (0, 0)


class TestClosingAndSlipping:
    def test_tackle_from_two_cells(self, make_char):
        a, b = make_char("A"), make_char("B")
        put(b, 3, 4)
        put(a, 5, 4, b)
        tackle = common("tackle")
        assert R.why_not(tackle, a, b, set(), None, [a, b]) is None
        R.resolve(a, tackle, b, None, ScriptedRNG(9, 2, 2), [a, b])
        assert R.position(a) == (4, 4) and R.get_range(a, b) == "clinch"

    def test_missed_tackle_stays_where_it_stepped(self, make_char):
        a, b = make_char("A"), make_char("B")
        put(b, 3, 4)
        put(a, 5, 4, b)
        ev = R.resolve(a, common("tackle"), b, None, ScriptedRNG(1, 10), [a, b])
        assert ev["result"] == "miss" and R.position(a) == (4, 4) and R.get_range(a, b) == "striking"

    def test_too_far_to_close_in(self, make_char):
        a, b = make_char("A"), make_char("B")
        put(b, 2, 4)
        put(a, 5, 4, b)
        assert R.why_not(common("tackle"), a, b, set(), None, [a, b]) == "too far to close in (3 cells; needs 2)"
        assert R.why_not(common("tackle"), a, b, set(), None, [a, b], to=(4, 4)) is None  # move, then tackle

    def test_no_room_to_close_in(self, make_char):
        a, b = make_char("A"), make_char("B", side="bar")
        put(b, 3, 4)
        put(a, 5, 4, b)
        crowd = [b, a]
        for i, y in enumerate((3, 4, 5)):  # every cell next to both is taken
            c = make_char(f"C{i}", side="bar")
            put(c, 4, y, *crowd)
            crowd.append(c)
        assert R.why_not(common("tackle"), a, b, set(), None, crowd) == "no room to close in"

    def test_slipping_away(self, make_char):
        a, b = make_char("A"), make_char("B")
        put(a, 3, 4)
        put(b, 4, 4, a)
        R.relate(a, b, "clinch")
        spin = action(id="spin", range=["striking", "clinch"], set_range="apart", category="movement")
        R.resolve(a, spin, b, None, ScriptedRNG(9, 2), [a, b])
        assert R.position(a) == (2, 5) and R.get_range(a, b) == "apart"  # first of the best, clockwise from N

    def test_slipping_away_where_asked(self, make_char):
        a, b = make_char("A"), make_char("B")
        put(a, 3, 4)
        put(b, 4, 4, a)
        spin = action(id="spin", range=["striking", "clinch"], set_range="apart", category="movement")
        R.resolve(a, spin, b, None, ScriptedRNG(9, 2), [a, b], away=(2, 3))
        assert R.position(a) == (2, 3)

    def test_back_to_the_wall(self, make_char):
        a, b = make_char("Aida"), make_char("Dario")
        put(a, 1, 1)
        put(b, 2, 2, a)
        R.relate(a, b, "clinch")
        spin = action(id="dance_floor_spin", name="spin", range=["striking", "clinch"], set_range="apart",
                      category="movement")
        ev = R.resolve(a, spin, b, None, ScriptedRNG(9, 2), [a, b])
        assert R.position(a) == (1, 1) and "Aida has nowhere to go" in ev["flags"]
        assert R.get_range(a, b) == "striking"  # out of the grip, but still in reach
        assert "Aida has nowhere to go" in ev["summary"]

    def test_grab_needs_adjacency_and_moves_nobody(self, make_char):
        a, b = make_char("A"), make_char("B")
        put(a, 3, 4)
        put(b, 4, 5, a)
        R.resolve(a, common("grab"), b, None, ScriptedRNG(9, 2), [a, b])
        assert R.get_range(a, b) == "clinch" and R.position(a) == (3, 4) and R.position(b) == (4, 5)


# =========================================================================== command line


def cli(capsys, *argv):
    code = R.main([str(x) for x in argv])
    return code, json.loads(capsys.readouterr().out)


@pytest.fixture
def sheets(make_char, tmp_path, monkeypatch):
    make_char("A")
    make_char("B")
    return tmp_path / "a.json", tmp_path / "b.json"


def on_disk(p):
    return saved_status(p)


class TestCli:
    def test_place(self, capsys, sheets):
        a, b = sheets
        assert cli(capsys, "place", a, "3,5")[0] == 0
        code, out = cli(capsys, "place", b, "4,5", "--with", a)
        assert code == 0 and out["position"] == [4, 5] and out["range"] == {"A": "striking"}
        assert on_disk(a)["range"] == {"B": "striking"} and on_disk(a)["position"] == [3, 5]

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
        assert on_disk(a)["position"] == [4, 5] and on_disk(b)["range"] == {"A": "striking"}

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
        base = {"id": "x", "name": "x", "category": "movement", "target": "opponent", "auto": True}
        assert R.schema.action_errors({**base, "move": "teleport"}) == ["move must be one of dash, disengage"]
        assert R.schema.action_errors({**base, "move": "dash", "set_range": "striking"}) == \
            ["move and set_range can't be combined"]
        assert R.schema.action_errors({**base, "move": "dash", "push": 1}) == ["move and push can't be combined"]
        assert R.schema.action_errors({**base, "push": 0}) == ["push must be an integer >= 1"]
        assert R.schema.action_errors({**base, "move": "dash"}) == []

    def test_speed_and_position(self, make_char):
        sheet = {k: v for k, v in make_char("A").items() if k != "_path"}
        assert R.schema.sheet_errors({**sheet, "speed": 0}) == ["speed must be an integer >= 1"]
        assert R.schema.sheet_errors({**sheet, "speed": 4}) == []
        cur = dict(sheet["current_status"])
        assert R.schema.sheet_errors({**sheet, "current_status": {**cur, "position": [1, 2]}}) == []
        assert R.schema.sheet_errors({**sheet, "current_status": {**cur, "position": [1]}}) == \
            ["current_status.position must be [x, y], two integers >= 0"]


# =========================================================================== paths (map-overlays)
BAR_MAP = str(Path(R.__file__).resolve().parent / "maps" / "bar.json")


class TestPaths:
    @pytest.mark.parametrize("path, cells", [
        (None, [(2, 4), (5, 4), (7, 7)]),
        (BAR_MAP, [(2, 9), (12, 7), (19, 12)]),
    ])
    def test_paths_are_cheapest_and_legal_and_change_nothing(self, make_char, path, cells):
        grid = R.load_map(path) if path else R.default_grid()
        a, b, c = make_char("A", speed=7), make_char("B", side="x"), make_char("C")
        for ch, cell in zip((a, b, c), cells):
            R.place(ch, cell, [o for o in (a, b, c) if o is not ch and R.position(o)], grid)
        chars = [a, b, c]
        for kw in ({}, {"budget": 12}, {"zoc": False}):
            plain = R.reachable(a, chars, grid, **kw)
            spent, prev = R.reachable(a, chars, grid, paths=True, **kw)
            assert spent == plain and list(spent) == list(plain)  # the same cells, costs and order
            for cell, cost in spent.items():
                way = R.path_to(prev, cell)
                assert way == R.move_path(a, cell, chars, grid, **kw)
                assert (way[-1] if way else R.position(a)) == cell
                steps = [R.position(a)] + way
                assert all(R.cell_dist(p, q) == 1 for p, q in zip(steps, steps[1:]))  # one step at a time
                assert sum(grid["cells"][x]["cost"] for x in way) == cost  # the cheapest: what it says it spent
                assert not any(grid["cells"][x]["blocks"] and not grid["cells"][x]["cross"] for x in way)
        for aid in ("close_in", "back_off"):
            act = common(aid)
            assert R.move_cells(act, a, chars, grid, paths=True)[0] == R.move_cells(act, a, chars, grid)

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
