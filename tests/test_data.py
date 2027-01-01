"""Invariants on the test data (tests/fixtures/data/, a snapshot of data/ the tests own): the common action pool,
the creatures, the fighter sheets, maps, tilesets and scenarios.

The sheets are only read here, never saved. The real data/ is checked for validity only, in test_shipped_data.py
(the skill's mirror of data/common/ too).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from fights.present.map import draw as PM_DRAW
from fights.engine import balance as B
from fights.engine import paths
from fights.engine import resolve as R
from fights.engine import session as SE
from fights.engine import schema as S

ROOT = paths.ROOT
SHEETS = [str(f) for f in R.data_files(paths.DATA / "fighters")]


def check_action(a: dict):
    """The action schema (schema.Action: fields, types, conditions, stats, dice, the cross-field rules)."""
    assert S.action_errors(a) == [], f"{a.get('id')}: {S.action_errors(a)}"


# --------------------------------------------------------------------------- tables


def test_builder_knows_every_condition():
    """The character builder's vocabulary (inflictable + engine-managed states) is the engine's CONDITIONS."""
    import importlib.util

    path = ROOT / ".claude" / "skills" / "brawl-character" / "scripts" / "build_character.py"
    spec = importlib.util.spec_from_file_location("build_character", path)
    builder = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(builder)
    assert set(builder.REQ_CONDITIONS) == set(R.CONDITIONS)


def test_beat_cond_covers_conditions():
    assert set(R.BEAT_COND) == set(R.CONDITIONS)


def test_stances_are_conditions():
    assert set(R.STANCES) <= set(R.CONDITIONS)


def test_condition_durations():
    for name, (_, _, dur) in R.CONDITIONS.items():
        assert dur is None or (isinstance(dur, int) and dur > 0), name


# --------------------------------------------------------------------------- common pool


def test_common_ids_unique():
    ids = [a["id"] for a in R.common_actions()]
    assert len(ids) == len(set(ids))


@pytest.mark.parametrize("aid", [a["id"] for _, a in R.load_entries(R.COMMON_PATH, "actions", lambda a: a.get("id"))])
def test_common_action_schema(aid):
    check_action(next(a for a in R.common_actions() if a["id"] == aid))


# --------------------------------------------------------------------------- creatures


def test_creature_ids_unique():
    ids = [t["id"] for t in R.common_creatures()]
    assert ids and len(ids) == len(set(ids))


@pytest.mark.parametrize(
    "cid", [t["id"] for _, t in R.load_entries(R.COMMON_CREATURES_PATH, "creatures", lambda t: t.get("id"))]
)
def test_creature_template(cid, tmp_path):
    tpl = R.creature_template(cid)
    assert R.check_creature(tpl) is None
    kind = R.creature_type(tpl)
    usable = {  # common actions this type gets: an own action with the same id would silently replace one
        a["id"] for a in R.common_actions() if kind in a.get("requires", {}).get("self_type", R.CREATURE_TYPES)
    }
    for a in tpl.get("actions", []):
        check_action(dict(a, source="character"))
        assert a.get("description"), f"{cid}.{a['id']}: description required"
        assert a["id"] not in usable, f"{cid}.{a['id']} replaces the common action its type would get"
    (c,) = R.spawn_creature(cid, tmp_path)
    s = R.fresh_status(c)
    assert S.STATUS_FIELDS <= set(s) and s == c["starting_status"]
    assert c["creature"] == cid and R.creature_type(c) == R.creature_type(tpl)
    for a in R.all_actions(c):  # nothing their type may not use, and every move resolves its legality
        assert R.creature_type(c) in a.get("requires", {}).get("self_type", R.CREATURE_TYPES)


def test_beasts_lose_the_hand_moves(tmp_path):
    (wolf,) = R.spawn_creature("wolf", tmp_path)
    ids = {a["id"] for a in R.all_actions(wolf)}
    assert {"close_in", "back_off", "flee", "break_free", "pin", "bite"} <= ids
    assert not {"jab", "choke", "pick_up", "shoot", "help", "taunt"} & ids


def test_every_common_action_is_open_to_humanoids():
    for a in R.common_actions():
        assert "humanoid" in a.get("requires", {}).get("self_type", R.CREATURE_TYPES), a["id"]


# --------------------------------------------------------------------------- fighter sheets


@pytest.mark.skipif(not SHEETS, reason="no fighter sheets")
@pytest.mark.parametrize("path", SHEETS, ids=[Path(p).stem for p in SHEETS])
class TestSheets:
    def test_loads(self, path):
        c = R.load(path)
        assert set(c["stats"]) == set(R.STATS)
        assert R.creature_type(c) in R.CREATURE_TYPES
        assert all(isinstance(v, int) for v in c["stats"].values())
        assert isinstance(R.initiative_of(c), int)

    def test_sheet_schema(self, path):
        """schema.Sheet: exact stats, the status shape, a fresh starting status, unique action ids."""
        assert S.sheet_errors(R.load(path)) == []

    def test_own_actions(self, path):
        c = R.load(path)
        ids = [a["id"] for a in c["actions"]]
        assert len(ids) == len(set(ids))
        for a in c["actions"]:
            check_action(a)

    def test_no_current_status(self, path):
        """A sheet is a definition: a fight's state lives in that fight's folder (fight.state)."""
        assert "current_status" not in json.loads(Path(path).read_text(encoding="utf-8"))

    def test_why_not_never_crashes(self, path):
        """Every action of the sheet, on its starting status (what loading gives it outside a fight), at every
        range."""
        sheet = R.load(path)
        other = json.loads(json.dumps(sheet))
        other["name"], other["_id"] = "Dummy", "dummy"
        fight = SE.Session(R.new_state(R.make_defs([sheet, other], R.default_grid()), [sheet["_id"], "dummy"]))
        for r in R.RANGES:
            fight.set_range(sheet["_id"], "dummy", r)
            for a in R.all_actions(fight.fighter(sheet["_id"])):
                t = None if a.get("target", "opponent") == "self" else "dummy"
                command = R.Command(
                    actor=sheet["_id"],
                    action=a,
                    target=t,
                    object={"name": "x", "tags": []},
                    others=(),
                    env={"wall", "blinding"},
                )
                res = R.why_not(fight.state, command)
                assert res is None or isinstance(res, str)


# --------------------------------------------------------------------------- maps

MAPS = [str(f) for f in R.data_files(paths.DATA / "maps")]


@pytest.mark.parametrize("path", MAPS, ids=lambda p: Path(p).stem)
def test_map_validates(path):
    """Every shipped map is a valid schema.Map, loads, and has room to fight: at least two floor cells."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    assert S.map_error(data) is None, S.map_error(data)
    grid = R.load_map(path)
    assert sum(not c["blocks"] for c in grid["cells"].values()) >= 2


@pytest.mark.parametrize("path", MAPS, ids=lambda p: Path(p).stem)
def test_map_lints_without_errors(path):
    """The editor's map lint (balance.lint_map()) has no errors on the shipped maps (warnings are the author's call)."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    errors, _ = B.lint_map(data, asked=R.common_actions())
    assert errors == [], errors


@pytest.mark.parametrize("path", MAPS, ids=lambda p: Path(p).stem)
def test_map_feature_names_have_no_digits(path):
    """Feature names reach the narrator's summary, which carries no numbers (balance.map_name_errors())."""
    assert B.map_name_errors(json.loads(Path(path).read_text(encoding="utf-8"))) == []


def test_default_map_is_shipped():
    assert str(R.default_map_path()) in MAPS


WAREHOUSE = paths.DATA / "maps" / "warehouse.json"


def test_warehouse_is_a_big_connected_map():
    """The shipped 50x50 map: valid, 50x50, two exits, and every floor cell reaches one (4-way flood fill, so no
    corner-cutting between two blocking cells is needed)."""
    data = json.loads(WAREHOUSE.read_text(encoding="utf-8"))
    assert S.map_error(data) is None, S.map_error(data)
    grid = R.load_map(str(WAREHOUSE))
    assert (grid["w"], grid["h"]) == (50, 50)
    exits = [x for x, c in grid["cells"].items() if "exit" in c["tags"]]
    assert len({x[1] for x in exits}) == 2  # two loading doors, one north and one south
    seen, todo = set(exits), list(exits)
    while todo:
        x, y = todo.pop()
        for n in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if n in grid["cells"] and not grid["cells"][n]["blocks"] and n not in seen:
                seen.add(n)
                todo.append(n)
    floor = {x for x, c in grid["cells"].items() if not c["blocks"]}
    assert floor <= seen, sorted(floor - seen)[:5]
    hall = [(x, y) for x in range(16, 34) for y in range(16, 34)]
    assert sum(not grid["cells"][x]["blocks"] for x in hall) >= 300  # the central hall is open ground


BAR = paths.DATA / "maps" / "bar.json"


def test_bar_has_every_kind_of_terrain_and_is_connected():
    """The shipped bar map (design Decision 9): 24x16, lints clean, one walkable region (crossable cells link),
    and has a crossable bar, crossable tables, slow chairs that trip, glass, an opaque crowd, a window, a
    fireplace that burns whoever is shoved into it, and two exits."""
    data = json.loads(BAR.read_text(encoding="utf-8"))
    assert B.lint_map(data, asked=R.common_actions()) == ([], [])
    grid = R.load_map(str(BAR))
    assert (grid["w"], grid["h"]) == (24, 16)
    assert len(B.map_regions(grid)) == 1
    kinds = {e["name"]: e for e in grid["cells"].values()}
    assert kinds["the bar"]["cross"] and kinds["the bar"]["cost"] == 3 and "wall" in kinds["the bar"]["tags"]
    assert kinds["a table"]["cross"] and kinds["a table"]["cost"] == 2
    assert kinds["the chairs"]["cost"] == 2 and kinds["the chairs"]["effects"][0]["check"] == {"stat": "AGI", "dc": 6}
    assert kinds["broken glass"]["effects"][0]["when"] == "enter"
    assert kinds["a crowd"]["opaque"] and not kinds["a crowd"]["blocks"] and kinds["a crowd"]["cost"] == 2
    assert kinds["a window"]["blocks"] and not kinds["a window"]["opaque"]
    assert kinds["the fireplace"]["effects"][0] == {
        "when": "shoved",
        "damage": "1d6",
        "text": "is shoved against the fireplace",
    }
    assert len({e["name"] for e in grid["cells"].values() if "exit" in e["tags"]}) == 2


@pytest.mark.parametrize(
    "name, size, exits", [("alley", (32, 12), 3), ("park", (40, 24), 1), ("pit_arena", (30, 20), 1)]
)
def test_content_maps_are_clean_and_connected(name, size, exits):
    """The night alley, the park and the pit: lint clean (no warnings either), one walkable region, the named
    exits, a light, and a hidden trap in the alley and the pit."""
    path = paths.DATA / "maps" / f"{name}.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert B.lint_map(data, asked=R.common_actions()) == ([], [])
    grid = R.load_map(str(path))
    assert (grid["w"], grid["h"]) == size
    assert len(B.map_regions(grid)) == 1
    assert len({e["name"] for e in grid["cells"].values() if "exit" in e["tags"]}) == exits
    assert any(e.get("light") for e in data["legend"].values())
    assert any(e.get("hidden") for e in data["legend"].values()) == (name != "park")


def test_the_pit_hurts_whoever_is_shoved_in():
    kinds = {e["name"]: e for e in R.load_map(str(paths.DATA / "maps" / "pit_arena.json"))["cells"].values()}
    pit = {e["when"]: e for e in kinds["a spiked pit"]["effects"]}
    assert set(pit) == {"enter", "shoved", "stay"} and "check" not in pit["shoved"] and pit["shoved"]["damage"]
    assert not kinds["a spiked pit"]["blocks"]


# --------------------------------------------------------------------------- tilesets

TILESETS = [str(f) for f in R.data_files(paths.DATA / "tiles")]


def test_the_shipped_tilesets():
    from fights.engine import tilesets as T

    # the fixture keeps a `light` of its own: a creator's tileset beside the shipped names (dark, ascii)
    assert set(T.TILESETS) <= {Path(p).stem for p in TILESETS}


@pytest.mark.parametrize("path", TILESETS, ids=lambda p: Path(p).stem)
def test_tileset_validates(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    assert S.tileset_error(data) is None, S.tileset_error(data)
    assert data["name"] == Path(path).stem


def test_dark_and_light_have_the_same_tiles():
    """A map that names a tile looks right on dark and light terminals alike."""
    from fights.engine import tilesets as T

    assert set(T.load_tileset("dark")["tiles"]) == set(T.load_tileset("light")["tiles"])


@pytest.mark.parametrize("path", MAPS, ids=lambda p: Path(p).stem)
def test_every_feature_resolves_to_a_tile(path):
    """Every cell of every shipped map gets a tile from every shipped tileset (the cell as the fight sees it and as
    the editor does), and dark and light have every tile a map names."""
    from fights.engine import tilesets as T

    grid = R.load_map(path)
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    for name in ("dark", "light", "ascii"):
        ts = T.load_tileset(name)
        for cell in grid["cells"]:
            for shown in (True, False):
                tile, look = PM_DRAW.tile_of(grid, cell, ts, shown=shown)
                assert ts["tiles"][tile] is look
        if name != "ascii":  # ascii has no named tiles: they draw as their default, the look before tiles
            assert not [w for w in B.lint_map(data, tileset=ts)[1] if "tileset" in w]


SCENARIOS = R.data_files(paths.DATA / "scenarios")


def test_the_fixture_scenarios():
    assert [p.stem for p in SCENARIOS] == [
        "bar_brawl",
        "death_match",
        "dogs_in_the_alley",
        "loft_brawl",
        "road_ambush",
        "tournament_course",
        "tournament_duel",
        "tournament_free_for_all",
        "tournament_teams",
        "wolves_in_the_park",
    ]


TOURNAMENTS = R.data_files(paths.DATA / "tournaments")


@pytest.mark.parametrize("path", TOURNAMENTS, ids=lambda p: p.stem)
def test_fixture_tournaments_lint_clean(path):
    """Every fixture tournament lints clean and loads (its rounds eligible)."""
    from fights.engine import tournament as T

    assert B.tournament_errors(json.loads(path.read_text(encoding="utf-8")), path) == []
    assert T.load_tournament(path)["name"]


@pytest.mark.parametrize("path", SCENARIOS, ids=lambda p: p.stem)
def test_shipped_scenarios_lint_clean(path):
    """Every shipped scenario: no errors and no warnings (the map's own warnings included), and it loads."""
    data = json.loads(path.read_text(encoding="utf-8"))
    no_exit = ["map: no exit: flee can't be used here"]  # the course's map: a runner has nowhere else to go
    assert B.lint_scenario(data, path) == ([], no_exit if path.stem == "tournament_course" else [])
    sc = R.load_scenario(path)
    if path.stem in (
        "tournament_duel",
        "tournament_free_for_all",
        "tournament_teams",
        "road_ambush",
    ):  # the default arena on purpose (small: quick matches), map_path None
        assert sc["map_path"] is None and R.default_map_path().is_file()
    else:
        assert sc["map_path"] and Path(sc["map_path"]).is_file()
