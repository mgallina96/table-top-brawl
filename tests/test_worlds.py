"""Worlds and chronicles without Textual, from the worlds and chronicles specs' scenarios.

The world is the fixtures' Ashford (`worlds/ashford.json`: the map `region`, turn 14, with the entry `to_town` down
to the map `town`, turn 1, whose entry `bar_door` goes into the place `anchor`, Bar Brawl). A test that changes the
world writes a copy of it into tmp_path (its maps found by name in the fixtures' maps folder, or written beside it);
a chronicle lives in tmp_path. A place is played by an `enter` with its fighters, open_place(), then record_place()
with the statuses the fight screen would hand over."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from fights.engine import balance as B
from fights.engine import campaign as C
from fights.engine import filenames as FN
from fights.engine import paths
from fights.engine import resolve as R
from fights.engine import settings as SET
from fights.engine import world as W

ASHFORD = paths.DATA / "worlds" / "ashford.json"
AIDA = {"sheet": "fighters/aida_grassi.json"}
PETE = {"sheet": "fighters/pete_rammer.json"}
WIN = {"side": "players", "result": "win", "type": "defeat", "text": "the rat is done"}
LOSS = {"side": "bar", "result": "win", "type": "last_side", "text": "the rat keeps the bar"}


def write(path: Path, data) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return path


def ashford() -> dict:
    return json.loads(ASHFORD.read_text(encoding="utf-8"))


def town_map() -> dict:
    return json.loads((paths.DATA / "maps" / "ashford_town.json").read_text(encoding="utf-8"))


def region_map() -> dict:
    return json.loads((paths.DATA / "maps" / "ashford_region.json").read_text(encoding="utf-8"))


def wfile(tmp_path, data: dict) -> Path:
    return write(tmp_path / "worlds" / "ashford.json", data)


def lint(tmp_path, data: dict) -> tuple[list[str], list[str]]:
    return B.world_lint(data, wfile(tmp_path, data))


def start(tmp_path, picks=(AIDA,), world: Path | dict = ASHFORD) -> W.Chronicle:
    path = world if isinstance(world, Path) else wfile(tmp_path, world)
    rec = W.load_world(path)
    return W.Chronicle.start(tmp_path / "run", rec, [C.entry(p, paths.DATA) for p in picks], seed=1)


def walk(chron: W.Chronicle, *cells) -> None:
    for cell in cells:
        assert chron.do({"op": W.MOVE, "to": list(cell)}) is None, cell


def to_town(chron: W.Chronicle) -> None:
    """From the start (4,6 on region, pace 3) to town 1,8."""
    walk(chron, (7, 6), (10, 4))
    assert chron.do({"op": W.ENTER, "entry": "to_town"}) is None


def to_the_bar(chron: W.Chronicle) -> None:
    """From town 1,8 to the Anchor's door (3,2)."""
    walk(chron, (2, 5), (3, 2))


def enter_bar(chron: W.Chronicle) -> None:
    assert chron.do({"op": W.ENTER, "entry": "bar_door", "fighters": chron.living()}) is None
    chron.open_place()


def statuses(chron: W.Chronicle, **over: dict) -> dict:
    out = {}
    for fid in chron.state["current"]["fighters"]:
        out[fid] = chron.fresh(fid) | over.get(fid, {})
    return out


def log_lines(chron: W.Chronicle) -> list[str]:
    return (chron.folder / W.LOG_FILE).read_text(encoding="utf-8").splitlines()


# =========================================================================== world files and their checks


def test_a_region_and_a_town():
    world = W.load_world(ASHFORD)
    assert list(world["maps"]) == ["region", "town"] and list(world["places"]) == ["anchor"]
    assert world["start"]["map"] == "region" and world["maps"]["region"]["parent"] is None
    assert world["maps"]["town"]["parent"] == "region" and world["maps"]["town"]["via"] == "to_town"
    assert world["places"]["anchor"]["scenario_name"] == "Bar Brawl"
    assert world["maps"]["region"]["turn"] == 14 and world["maps"]["town"]["turn"] == 1


def test_a_link_to_nowhere(tmp_path):
    data = ashford()
    data["maps"][1]["entries"][0]["to"] = {"place": "cellar"}
    with pytest.raises(SystemExit) as e:
        W.load_world(wfile(tmp_path, data))
    assert str(e.value).endswith("maps: town: entry bar_door goes to unknown place 'cellar'")


def test_two_ways_into_the_town(tmp_path):
    data = ashford()
    data["maps"][0]["entries"].append(
        {"id": "east_road", "name": "East road", "zone": [13, 7, 13, 7], "to": {"map": "town"}}
    )
    errors, _ = lint(tmp_path, data)
    assert "maps: town: reached by two entries (to_town, east_road)" in errors


def test_a_loop_back_up(tmp_path):
    data = ashford()
    data["maps"][1]["entries"].append(
        {"id": "back_out", "name": "Back out", "zone": [5, 5, 5, 5], "to": {"map": "region"}}
    )
    errors, _ = lint(tmp_path, data)
    assert "maps: town: entry back_out leads to region, which is above it" in errors


def test_a_loop_below_the_start(tmp_path):
    data = ashford()
    data["maps"].append(
        {
            "id": "cellar",
            "map": "Ashford Town",
            "turn": 1,
            "entries": [{"id": "up_again", "name": "Up", "zone": [5, 5, 5, 5], "to": {"map": "town"}}],
        }
    )
    data["maps"][1]["entries"].append({"id": "down", "name": "Down", "zone": [5, 6, 5, 6], "to": {"map": "cellar"}})
    errors, _ = lint(tmp_path, data)
    assert "maps: town: reached by two entries (to_town, up_again)" in errors


def test_no_way_out(tmp_path):
    town = town_map()
    town["rows"][8] = "#" + town["rows"][8][1:]
    write(tmp_path / "worlds" / "town.json", town)
    data = ashford()
    data["maps"][1]["map"] = "town.json"
    errors, warnings = lint(tmp_path, data)
    assert errors == []
    assert "maps: town: no exit cell, the party can't leave it" in warnings


def test_a_blocked_start(tmp_path):
    region = region_map()
    row = region["rows"][6]
    region["rows"][6] = row[:4] + "#" + row[5:]
    write(tmp_path / "worlds" / "region.json", region)
    data = ashford()
    data["maps"][0]["map"] = "region.json"
    errors, _ = lint(tmp_path, data)
    assert "start: 4,6 on region is not a cell to stand on" in errors


def test_levels_and_bad_zones_are_refused(tmp_path):
    data = ashford()
    data["maps"][1]["map"] = "Loft"  # a map with levels? the fixtures' two-level loft, by its file name
    data["maps"][1]["map"] = "two_level_loft.json"
    data["maps"][0]["entries"][0]["zone"] = [10, 3, 40, 5]
    data["maps"][0]["entries"][0]["arrive"] = [0, 0]
    errors, _ = lint(tmp_path, data)
    assert "maps: town: an overworld map has no levels" in errors
    assert "maps: region: entry to_town: zone 10,3,40,5 is outside the map" in errors


def test_ids_are_unique_and_turns_whole(tmp_path):
    data = ashford()
    data["places"][0]["id"] = "town"
    data["maps"][1]["entries"][0]["to"] = {"place": "town"}
    data["maps"][0]["turn"] = 0
    errors, _ = lint(tmp_path, data)
    assert any("turn" in e for e in errors)
    data["maps"][0]["turn"] = 14
    errors, _ = lint(tmp_path, data)
    assert "id 'town' is used twice (maps, entries and places share their ids)" in errors


def test_a_river_is_slow(tmp_path):
    region = region_map()
    region["legend"]["r"] = {"name": "the river", "tags": [], "cost": 3}
    region["rows"] = [
        row[:5] + ("r" if 0 < y < len(region["rows"]) - 1 else "#") + row[6:] for y, row in enumerate(region["rows"])
    ]
    path = write(tmp_path / "region.json", region)
    grid = R.load_map(path)
    state = {"over": False, "current": None, "at": {"map": "region", "cell": [4, 6]}}
    world = {"maps": {"region": {"map": str(path)}}}
    assert W.why_not(state, world, {"op": W.MOVE, "to": [6, 6]}, pace=4) is None
    assert W.why_not(state, world, {"op": W.MOVE, "to": [7, 6]}, pace=4) == "too far: 5 steps, the party covers 4"
    assert W.cheapest(grid, (4, 6), (6, 6))[0] == 4


# =========================================================================== the chronicle folder


def test_a_fresh_chronicle(tmp_path):
    chron = start(tmp_path, picks=(AIDA, {"creature": "rat"}))
    header, entries = W.read_log(chron.folder)
    assert header["world_name"] == "Ashford" and header["world"] == "ashford" and entries == []
    assert [p["name"] for p in header["party"]] == ["Aida Grassi", "Rat"]
    state = json.loads((chron.folder / W.STATE_FILE).read_text(encoding="utf-8"))
    assert state["seq"] == 0 and state["at"] == {"map": "region", "cell": [4, 6]} and state["clock"] == 0
    assert not {"maps", "entries", "start", "briefing", "turn", "zone"} & set(state)
    assert state["places"] == {}  # the peaceful places' facts (peace-mode), not the world's places
    assert set(state) == {
        "version",
        "seq",
        "world",
        "setting",
        "fighters",
        "party",
        "status",
        "dead",
        "at",
        "clock",
        "seen",
        "done",
        "history",
        "current",
        "over",
        "control",
        "short_rest",
        "pending",
        "places",
        "flags",
        "npcs",
        "arcs",
    }


def test_the_world_is_read_fresh(tmp_path):
    data = ashford()
    chron = start(tmp_path, world=data)
    data["places"].append({"id": "cellar", "name": "The cellar", "scenario": "Bar Brawl"})
    data["maps"][1]["entries"].append(
        {"id": "cellar_door", "name": "The cellar door", "zone": [3, 3, 3, 3], "to": {"place": "cellar"}}
    )
    wfile(tmp_path, data)
    again = W.Chronicle.load(chron.folder)
    assert [e["id"] for e in again.world["maps"]["town"]["entries"]] == ["bar_door", "cellar_door"]


# =========================================================================== commands, the log, replay and undo


def test_a_move_is_logged(tmp_path):
    """On the region (a long turn, rest-and-risk) the move also carries its encounter roll and the nights' sleep; on
    the town (a short turn) the line is the bare command."""
    chron = start(tmp_path)
    assert chron.do({"op": W.MOVE, "to": [6, 6]}) is None
    row = json.loads(log_lines(chron)[-1])
    assert {k: row[k] for k in ("seq", "op", "by", "to")} == {"seq": 1, "op": "move", "by": "player", "to": [6, 6]}
    assert [r[:3] for r in row["rolls"]] == [["encounter", None, "1d100"]] and row["encounter"] is None
    assert json.loads((chron.folder / W.STATE_FILE).read_text(encoding="utf-8"))["seq"] == 1
    walk(chron, (9, 5))
    assert chron.do({"op": W.MOVE, "to": [10, 4]}) is None
    assert chron.do({"op": W.ENTER, "entry": "to_town"}) is None
    assert chron.do({"op": W.MOVE, "to": [2, 7]}) is None
    # the town's move crosses into the night (night-that-matters: the entry says so for its words)
    assert (
        log_lines(chron)[-1] == '{"seq": 5, "op": "move", "by": "player", "to": [2, 7], "half": "night", "rolls": []}'
    )


def test_too_far(tmp_path):
    chron = start(tmp_path)
    assert chron.pace() == 3  # Aida Grassi: AGI 5, no speed
    before = log_lines(chron)
    assert chron.do({"op": W.MOVE, "to": [9, 6]}) == "too far: 5 steps, the party covers 3"
    assert log_lines(chron) == before


def test_replaying_a_day(tmp_path):
    chron = start(tmp_path)
    walk(chron, (7, 6), (10, 4), (11, 4))
    assert chron.do({"op": W.ENTER, "entry": "to_town"}) is None
    saved = json.loads((chron.folder / W.STATE_FILE).read_text(encoding="utf-8"))
    (chron.folder / W.STATE_FILE).unlink()
    again = W.Chronicle.load(chron.folder)
    assert again.state == FN.located_tree({k: v for k, v in saved.items() if k != "control"}, chron.folder)
    assert again.state["at"] == {"map": "town", "cell": [1, 8]} and again.state["clock"] == 42


def test_undo_a_step(tmp_path):
    chron = start(tmp_path)
    walk(chron, (6, 6))
    assert chron.state["clock"] == 14
    assert chron.undo() is None
    assert chron.state["at"]["cell"] == [4, 6] and chron.state["clock"] == 0
    assert len(log_lines(chron)) == 1  # the header alone
    assert W.Chronicle.load(chron.folder).state["clock"] == 0


def test_a_fight_cant_be_undone(tmp_path):
    chron = start(tmp_path)
    to_town(chron)
    to_the_bar(chron)
    enter_bar(chron)
    chron.record_place(WIN, statuses(chron), {})
    assert chron.entries[-1]["op"] == W.PLACE_RESULT
    assert chron.undo() == "the place is recorded: it can't be taken back"


def test_an_enter_into_a_begun_fight_cant_be_undone(tmp_path):
    chron = start(tmp_path)
    to_town(chron)
    to_the_bar(chron)
    enter_bar(chron)
    chron.place_folder().mkdir(parents=True, exist_ok=True)
    (chron.place_folder() / "fight.settings").write_text("{}", encoding="utf-8")
    assert chron.undo() == W.BEGUN


def test_the_dm_moved_the_party(tmp_path):
    chron = start(tmp_path)
    first, second = W.Chronicle.load(chron.folder), W.Chronicle.load(chron.folder)
    assert second.do({"op": W.MOVE, "to": [6, 7]}, by=W.DM) is None
    assert first.refresh() == 1
    assert first.state["at"]["cell"] == [6, 7] and first.seq == len(log_lines(chron)) - 1 == 1
    assert json.loads(log_lines(chron)[-1])["by"] == "dm"


def test_a_lost_race(tmp_path):
    chron = start(tmp_path)
    walk(chron, (6, 6), (8, 6), (10, 6))
    first, second = W.Chronicle.load(chron.folder), W.Chronicle.load(chron.folder)
    assert first.seq == second.seq == 3
    assert second.do({"op": W.MOVE, "to": [13, 6]}) is None
    with pytest.raises(W.Race):
        first.write({"seq": 4, "op": W.MOVE, "by": W.PLAYER, "to": [8, 6]})
    assert len(log_lines(chron)) == 5  # the header and four entries
    first.refresh()
    assert first.why_not({"op": W.MOVE, "to": [8, 6]}) == "too far: 5 steps, the party covers 3"
    assert first.do({"op": W.MOVE, "to": [11, 6]}) is None and first.seq == 5


def test_a_stale_lock_is_broken(tmp_path):
    import os  # noqa: PLC0415

    chron = start(tmp_path)
    lock = chron.folder / W.LOCK_FILE
    lock.write_text("123", encoding="utf-8")
    old = lock.stat().st_mtime - W.LOCK_STALE - 5
    os.utime(lock, (old, old))
    assert chron.do({"op": W.MOVE, "to": [6, 6]}) is None and not lock.exists()


# =========================================================================== the load check


def docks_world() -> dict:
    data = ashford()
    data["maps"].append({"id": "docks", "map": "Ashford Town", "turn": 1})
    data["maps"][1]["entries"].append(
        {"id": "to_docks", "name": "The docks", "zone": [9, 7, 9, 7], "to": {"map": "docks"}}
    )
    return data


def test_the_docks_were_deleted(tmp_path):
    data = docks_world()
    chron = start(tmp_path, world=data)
    to_town(chron)
    walk(chron, (4, 7), (7, 7), (9, 7))
    assert chron.do({"op": W.ENTER, "entry": "to_docks"}) is None
    assert chron.state["at"]["map"] == "docks"
    data["maps"].pop()
    data["maps"][1]["entries"].pop()
    wfile(tmp_path, data)
    again = W.Chronicle.load(chron.folder)
    assert again.state["at"] == {"map": "region", "cell": [4, 6]}
    assert again.entries[-1]["op"] == W.RECONCILE and again.entries[-1]["by"] == W.DM
    assert again.warnings == ["the party's map 'docks' is gone: back at the start"]
    quiet = W.Chronicle.load(chron.folder)
    assert quiet.warnings == [] and quiet.entries[-1]["seq"] == again.entries[-1]["seq"]


def test_a_wall_where_they_stood(tmp_path):
    town = town_map()
    write(tmp_path / "worlds" / "town.json", town)
    data = ashford()
    data["maps"][1]["map"] = "town.json"
    chron = start(tmp_path, world=data)
    to_town(chron)
    walk(chron, (4, 5), (7, 3))
    rows = town["rows"]
    rows[3] = rows[3][:6] + "###" + rows[3][9:]
    write(tmp_path / "worlds" / "town.json", town)
    R.forget_map(tmp_path / "worlds" / "town.json")
    again = W.Chronicle.load(chron.folder)
    assert again.state["at"] == {"map": "town", "cell": [7, 4]}
    assert again.warnings == ["the party's cell 7,3 on 'town' is blocked: moved to 7,4"]


def test_nothing_to_fix(tmp_path):
    chron = start(tmp_path)
    walk(chron, (6, 6))
    again = W.Chronicle.load(chron.folder)
    assert again.warnings == [] and [e["op"] for e in again.entries] == [W.MOVE]


def test_the_place_in_progress_is_gone(tmp_path):
    data = ashford()
    chron = start(tmp_path, world=data)
    to_town(chron)
    to_the_bar(chron)
    assert chron.do({"op": W.ENTER, "entry": "bar_door", "fighters": chron.living()}) is None
    data["places"] = []
    data["maps"][1]["entries"] = []
    wfile(tmp_path, data)
    again = W.Chronicle.load(chron.folder)
    assert again.state["current"] is None
    assert again.warnings == ["the place 'anchor' is gone: its fight is dropped"]


def test_a_world_that_fails_its_lint_is_refused(tmp_path):
    data = ashford()
    chron = start(tmp_path, world=data)
    walk(chron, (6, 6))
    before = log_lines(chron)
    data["start"]["map"] = "nowhere"
    wfile(tmp_path, data)
    with pytest.raises(SystemExit, match="start: unknown map 'nowhere'"):
        W.Chronicle.load(chron.folder)
    assert log_lines(chron) == before


def test_a_missing_sheet_is_a_warning(tmp_path):
    sheet = json.loads((paths.DATA / "fighters" / "pete_rammer.json").read_text(encoding="utf-8"))
    path = write(tmp_path / "pete.json", sheet)
    chron = start(tmp_path, picks=(AIDA, {"sheet": str(path)}))
    path.unlink()
    again = W.Chronicle.load(chron.folder)
    assert again.warnings == ["Pete Rammer's sheet is missing"]


# =========================================================================== pace, the clock, seen cells


def test_the_fast_help_the_slow(tmp_path):
    aida = json.loads((paths.DATA / "fighters" / "aida_grassi.json").read_text(encoding="utf-8")) | {"speed": 5}
    thug = json.loads((paths.DATA / "fighters" / "pete_rammer.json").read_text(encoding="utf-8"))
    thug = thug | {"name": "Thug", "stats": thug["stats"] | {"AGI": 3}}
    thug.pop("speed", None)
    a = write(tmp_path / "sheets" / "aida_grassi.json", aida)
    t = write(tmp_path / "sheets" / "thug.json", thug)
    chron = start(tmp_path, picks=({"sheet": str(a)}, {"sheet": str(t)}))
    assert chron.pace() == 4
    assert W.pace_of([5, 3]) == 4 and W.pace_of([3, 4]) == 4 and W.pace_of([3, 3, 4]) == 3 and W.pace_of([]) == 1


def test_a_week_on_the_road():
    world = W.load_world(ASHFORD)
    state = W.opening(world, [], "default") | {"clock": 1}
    after = W.apply(state, world, {"op": W.MOVE, "to": [7, 6]})
    assert after["clock"] == 15 and after["at"]["cell"] == [7, 6]


def test_day_and_night():
    assert W.clock_text(5) == "Day 3, night"
    assert W.clock_text(0) == "Day 1, day" and W.clock_text(15) == "Day 8, night"


def test_seen_on_the_way(tmp_path):
    chron = start(tmp_path)
    walk(chron, (6, 6))
    seen = W.seen_of(chron.state, "region")
    assert (8, 6) in seen and (9, 6) not in seen


def test_entering_and_leaving_dont_take_time(tmp_path):
    chron = start(tmp_path)
    walk(chron, (7, 6), (10, 4), (11, 4))
    assert chron.state["clock"] == 42
    assert chron.do({"op": W.ENTER, "entry": "to_town"}) is None
    assert chron.state["at"] == {"map": "town", "cell": [1, 8]} and chron.state["clock"] == 42  # into the town
    assert (1, 5) in W.seen_of(chron.state, "town")  # sight 3 round the arrival
    walk(chron, (0, 8))
    assert chron.do({"op": W.LEAVE}) is None
    assert chron.state["at"] == {"map": "region", "cell": [10, 3]} and chron.state["clock"] == 43  # back out


def test_not_at_the_door(tmp_path):
    chron = start(tmp_path)
    assert chron.do({"op": W.ENTER, "entry": "to_town"}) == "not at To town: stand in its zone"
    assert chron.do({"op": W.LEAVE}) == "not on an exit: stand on one to leave"


# =========================================================================== places


def test_winning_and_done_is_done(tmp_path):
    chron = start(tmp_path, picks=(AIDA, PETE))
    to_town(chron)
    to_the_bar(chron)
    enter_bar(chron)
    assert chron.place_folder().name == "place1_anchor"
    assert chron.why_not({"op": W.MOVE, "to": [3, 3]}) == W.IN_PLACE
    assert chron.record_place(WIN, statuses(chron), {}) == "win"
    h = chron.state["history"][0]
    assert h["place"] == "anchor" and h["result"] == "win"
    assert h["text"] == "The rat is gone and the landlord pours a round."
    assert chron.state["done"] == ["anchor"] and chron.state["at"] == {"map": "town", "cell": [3, 2]}
    assert chron.do({"op": W.ENTER, "entry": "bar_door", "fighters": chron.living()}) == "The bar is quiet now."


def test_a_lost_place_stays_open(tmp_path):
    chron = start(tmp_path)
    to_town(chron)
    to_the_bar(chron)
    enter_bar(chron)
    assert chron.record_place(LOSS, statuses(chron), {}) == "lose"
    assert chron.state["done"] == [] and chron.state["history"][0]["text"] == "The rat keeps the Anchor."
    assert chron.why_not({"op": W.ENTER, "entry": "bar_door"}) is None


def test_no_free_healing(tmp_path):
    chron = start(tmp_path)
    to_town(chron)
    to_the_bar(chron)
    enter_bar(chron)
    bandage = {"name": "bandage", "tags": ["consumable"], "uses": 1}
    end = chron.fresh("aida_grassi") | {
        "hp": 6,
        "knockdowns": 1,
        "stamina": 1,
        "pack": [bandage],
        "conditions": {"wounded": 1, "dazed": 1},
        "position": [3, 4],
    }
    chron.record_place(WIN, {"aida_grassi": end}, {})
    s = W.Chronicle.load(chron.folder).state["status"]["aida_grassi"]
    assert s["hp"] == 6 and s["knockdowns"] == 1 and s["stamina"] == s["max_stamina"]
    assert s["pack"] == [bandage] and s["conditions"] == {"wounded": 1} and "position" not in s


def test_nobody_left(tmp_path):
    chron = start(tmp_path)
    to_town(chron)
    to_the_bar(chron)
    enter_bar(chron)
    chron.record_place(LOSS, statuses(chron, aida_grassi={"hp": -40}), {})
    assert chron.state["over"] and chron.state["dead"] == ["aida_grassi"]
    assert chron.do({"op": W.MOVE, "to": [3, 3]}) == "No one is left to go on."


# =========================================================================== settings


def test_resumed_in_its_setting(tmp_path, monkeypatch):
    import shutil  # noqa: PLC0415

    root = tmp_path / "data"
    shutil.copytree(Path(__file__).resolve().parent / "fixtures" / "settings", root)
    monkeypatch.setattr(paths, "DATA", root)
    monkeypatch.delenv(SET.ENV, raising=False)
    known = SET.read_settings()
    world = {
        "name": "Base Lands",
        "party": {"size": 1},
        "start": {"map": "lands", "at": [2, 2]},
        "maps": [{"id": "lands", "map": "1b7c5a2e-3f4d-4e6a-9b8c-0d1e2f3a4b5c.json", "turn": 2}],
    }
    write(root / "settings" / "base" / "worlds" / "5e1f9e6c-7d8b-4cae-9f20-4b5c6d7e8f90.json", world)
    SET.activate(known["base"], known)
    rec = W.load_world(W.find_world("Base Lands", R.WORLDS_PATH))
    sheet = R.FIGHTERS_PATH.folders[0] / "3d9e7c4a-5b6f-4a8c-9d0e-2f3a4b5c6d7e.json"
    chron = W.Chronicle.start(tmp_path / "run", rec, [C.entry({"sheet": str(sheet)}, root)])
    assert chron.state["setting"] == "base"
    SET.activate(known["child"], known)  # the default
    setting = SET.for_run(chron.folder)
    assert setting.id == "base"
    SET.activate(setting, known)
    again = W.Chronicle.load(chron.folder)
    assert again.world["name"] == "Base Lands" and again.warnings == []
    state = json.loads((chron.folder / W.STATE_FILE).read_text(encoding="utf-8"))
    write(chron.folder / W.STATE_FILE, state | {"setting": "modern-city"})
    with pytest.raises(SystemExit, match="this chronicle belongs to the setting 'modern-city', which doesn't exist"):
        SET.for_run(chron.folder)
