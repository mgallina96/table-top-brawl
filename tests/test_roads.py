"""Roads between a world's maps, without Textual (the `sibling-exits-and-zone-painting` change, world-roads spec).

The world is a coast written into tmp_path: a county map (`county`, turn 14) with an entry down to each of two cities,
`harbor` (twenty cells wide, its east edge open at 19,4 to 19,6, the door `bar_door` into the Anchor at 3,2) and
`cove` (its west edge open at 0,2 to 0,4), and the road `coast_road` between the two cities' edges. A chronicle lives
in tmp_path; the DM puts the party where a test needs it (a `reconcile` entry, as the load check writes one), and a
chronicle's dice are scripted by name (`chron.dice`).
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

from conftest import ScriptedDice
from fights.engine import balance as B
from fights.engine import campaign as C
from fights.engine import paths
from fights.engine import world as W

AIDA = {"sheet": "fighters/aida_grassi.json"}
FLED = {"side": "road", "result": "win", "type": "last_side", "text": "the rat keeps the road"}
LEGEND = {
    "#": {"name": "the wall", "tags": ["wall"], "blocks": True},
    ".": {"name": "the street", "tags": []},
    "D": {"name": "the door", "tags": ["door"]},
    "E": {"name": "the way out", "tags": ["exit"]},
    "~": {"name": "the sea", "tags": [], "blocks": True},
}
HARBOR = [
    "####################",
    "#..................#",
    "#..D...............#",
    "#..................#",
    "#...................",
    "#...................",
    "#...................",
    "#..................#",
    "E..................#",
    "####################",
]
COVE = ["##########", "#........#", ".........#", ".........#", ".........#", "#........#", "####E#####"]
COUNTY = [
    "################",
    "#..............#",
    "#..............#",
    "#..............#",
    "#..............#",
    "#..............#",
    "################",
]
ROAD = {
    "id": "coast_road",
    "name": "Coast road",
    "ends": [
        {"map": "harbor", "zone": [19, 4, 19, 6], "arrive": [18, 5]},
        {"map": "cove", "zone": [0, 2, 0, 4], "arrive": [1, 3]},
    ],
}


def write(path: Path, data) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return path


def coast(**road) -> dict:
    """The coast world, `road` on top of coast_road's fields."""
    return {
        "name": "The Coast",
        "party": {"size": 1},
        "start": {"map": "county", "at": [2, 2]},
        "maps": [
            {
                "id": "county",
                "map": "county.json",
                "turn": 14,
                "entries": [
                    {
                        "id": "to_harbor",
                        "name": "Harbor",
                        "zone": [4, 2, 4, 2],
                        "to": {"map": "harbor"},
                        "arrive": [1, 8],
                    },
                    {"id": "to_cove", "name": "Cove", "zone": [10, 2, 11, 3], "to": {"map": "cove"}, "arrive": [4, 5]},
                ],
            },
            {
                "id": "harbor",
                "map": "harbor.json",
                "turn": 1,
                "entries": [{"id": "bar_door", "name": "The Anchor", "zone": [3, 2, 3, 2], "to": {"place": "anchor"}}],
            },
            {"id": "cove", "map": "cove.json", "turn": 1},
        ],
        "places": [{"id": "anchor", "name": "The Anchor", "scenario": "Bar Brawl"}],
        "roads": [copy.deepcopy(ROAD) | road],
    }


def world_file(tmp_path, data: dict | None = None, cove_rows: list[str] | None = None) -> Path:
    """The coast in tmp_path/worlds, its three maps beside it."""
    folder = tmp_path / "worlds"
    for name, rows in (("county", COUNTY), ("harbor", HARBOR), ("cove", cove_rows or COVE)):
        write(folder / f"{name}.json", {"name": name.title(), "legend": LEGEND, "rows": rows})
    return write(folder / "coast.json", coast() if data is None else data)


def lint(tmp_path, data: dict, cove_rows: list[str] | None = None) -> list[str]:
    path = world_file(tmp_path, data, cove_rows)
    return B.world_lint(json.loads(path.read_text(encoding="utf-8")), path)[0]


def start(tmp_path, data: dict | None = None) -> W.Chronicle:
    rec = W.load_world(world_file(tmp_path, data))
    return W.Chronicle.start(tmp_path / "run", rec, [C.entry(AIDA, paths.DATA)], seed=1)


def fix(chron: W.Chronicle, **changes) -> None:
    """The DM sets state keys (a reconcile entry, as the load check writes one)."""
    chron.write({"op": W.RECONCILE, "by": W.DM, "changes": copy.deepcopy(changes)})


def at(chron: W.Chronicle, mid: str, cell, clock: int | None = None) -> None:
    fix(chron, at={"map": mid, "cell": list(cell)}, **({} if clock is None else {"clock": clock}))


def take(chron: W.Chronicle, dice: dict | None = None, rid: str = "coast_road") -> str | None:
    chron.dice = ScriptedDice(dice or {})
    try:
        return chron.do({"op": W.ROAD, "road": rid})
    finally:
        chron.dice = None


def hurt(chron: W.Chronicle, hp: int) -> None:
    status = copy.deepcopy(chron.state["status"])
    status["aida_grassi"] = chron.fresh("aida_grassi") | {"hp": hp}
    fix(chron, status=status)


# =========================================================================== roads in a world file


def test_two_cities_on_the_coast(tmp_path):
    world = W.load_world(world_file(tmp_path))
    assert world["maps"]["cove"]["parent"] == "county" and world["maps"]["cove"]["via"] == "to_cove"
    assert world["maps"]["harbor"]["parent"] == "county"
    assert world["roads"]["coast_road"]["turn"] == 0 and world["roads"]["coast_road"]["risk"] == 0
    assert lint(tmp_path, coast()) == []


def test_a_road_to_nowhere(tmp_path):
    data = coast()
    data["roads"][0]["ends"][1]["map"] = "bay"
    assert "roads: coast_road: end 2 is on unknown map 'bay'" in lint(tmp_path, data)


def test_a_road_over_a_door(tmp_path):
    data = coast()
    data["roads"][0]["ends"][0]["zone"] = [2, 1, 4, 3]
    assert "roads: coast_road: end 1 overlaps entry bar_door on harbor" in lint(tmp_path, data)


def test_arriving_in_the_sea(tmp_path):
    sea = [*COVE[:3], ".~.......#", *COVE[4:]]
    assert "roads: coast_road: end 2 arrives at 1,3 on cove, not a cell to stand on" in lint(tmp_path, coast(), sea)


def test_the_other_road_checks(tmp_path):
    same = coast()
    same["roads"][0]["ends"][1] = {"map": "harbor", "zone": [5, 5, 5, 5], "arrive": [5, 4]}
    assert "roads: coast_road: both ends are on harbor" in lint(tmp_path, same)
    outside = coast()
    outside["roads"][0]["ends"][1]["zone"] = [0, 2, 0, 40]
    assert "roads: coast_road: end 2 zone 0,2,0,40 is outside cove" in lint(tmp_path, outside)
    walled = coast()
    walled["roads"][0]["ends"][1]["zone"] = [0, 0, 1, 0]
    assert "roads: coast_road: end 2 zone has no cell to stand on" in lint(tmp_path, walled)
    twice = coast()
    twice["roads"].append(copy.deepcopy(ROAD) | {"id": "cliff_path", "name": "Cliff path"})
    assert "roads: cliff_path: end 1 overlaps road coast_road on harbor" in lint(tmp_path, twice)
    named = coast()
    named["roads"][0]["id"] = "cove"
    assert "id 'cove' is used twice (maps, entries and places share their ids)" in lint(tmp_path, named)
    risky = coast(turn=14, risk=2)
    assert "roads: coast_road: a long road with risk and no encounter table (its own or both ends' maps')" in lint(
        tmp_path, risky
    )
    assert lint(tmp_path, coast(turn=14, risk=2, encounters=[{"scenario": "Road Ambush"}])) == []
    one_end = coast()
    one_end["roads"][0]["ends"].pop()
    assert "roads.ends: must be exactly two ends" in lint(tmp_path, one_end)


# =========================================================================== taking a road


def test_along_the_coast(tmp_path):
    chron = start(tmp_path)
    at(chron, "harbor", (19, 5), clock=3)
    assert take(chron) is None
    assert chron.state["at"] == {"map": "cove", "cell": [1, 3]} and chron.state["clock"] == 3
    assert (2, 3) in W.seen_of(chron.state, "cove")
    last = chron.entries[-1]
    assert last["op"] == W.ROAD and last["from"] == 0 and last["rolls"] == []


def test_and_back(tmp_path):
    chron = start(tmp_path)
    at(chron, "cove", (0, 3))
    assert take(chron) is None
    assert chron.state["at"] == {"map": "harbor", "cell": [18, 5]}
    assert chron.entries[-1]["from"] == 1


def test_not_at_the_road(tmp_path):
    chron = start(tmp_path)
    at(chron, "harbor", (10, 5))
    before = len(chron.entries)
    assert take(chron) == "not at Coast road: stand at one of its ends"
    assert len(chron.entries) == before


def test_leaving_the_cove(tmp_path):
    chron = start(tmp_path)
    at(chron, "harbor", (19, 5))
    assert take(chron) is None
    assert chron.do({"op": W.MOVE, "to": [4, 6]}) is None
    assert chron.do({"op": W.LEAVE}) is None
    assert chron.state["at"] == {"map": "county", "cell": [10, 2]}  # the first cell of to_cove's zone


def test_a_road_taken_back_and_its_words(tmp_path):
    chron = start(tmp_path)
    at(chron, "harbor", (19, 5))
    assert take(chron) is None
    assert W.told(chron.entries[-1], None) == (["The party takes Coast road."], None)
    assert chron.undo() is None
    assert chron.state["at"] == {"map": "harbor", "cell": [19, 5]}


def test_a_road_gone_is_skipped_on_replay(tmp_path):
    chron = start(tmp_path)
    at(chron, "harbor", (19, 5))
    assert take(chron) is None
    (chron.folder / W.STATE_FILE).unlink()
    data = coast()
    data["roads"] = []
    write(tmp_path / "worlds" / "coast.json", data)
    again = W.Chronicle.load(chron.folder)
    assert again.state["at"] == {"map": "harbor", "cell": [19, 5]}


# =========================================================================== a long crossing


def long_road(tmp_path) -> W.Chronicle:
    chron = start(tmp_path, coast(turn=14, risk=2, encounters=[{"scenario": "Road Ambush"}]))
    at(chron, "harbor", (19, 5), clock=4)
    hurt(chron, 5)
    return chron


def test_a_week_by_the_cliffs(tmp_path):
    chron = long_road(tmp_path)
    assert take(chron, {"encounter": 50}) is None
    s = chron.state
    assert s["current"] is None and s["clock"] == 18
    assert s["at"] == {"map": "cove", "cell": [1, 3]}
    me = chron.fresh("aida_grassi")
    assert me["hp"] == me["max_hp"] and s["short_rest"] is True
    assert W.told(chron.entries[-1], None)[0] == ["The party takes Coast road.", W.TOLD["slept"]]


def test_ambushed_on_the_way(tmp_path):
    chron = long_road(tmp_path)
    fix(chron, short_rest=False)
    assert take(chron, {"encounter": 15, "encounter_pick": 1, "camp_cell": [1]}) is None
    assert chron.is_encounter()
    assert chron.state["at"] == {"map": "cove", "cell": [1, 3]}
    chron.open_encounter()
    statuses = {f: chron.fresh(f) for f in chron.state["current"]["fighters"]}
    chron.record_place(FLED, statuses, {})
    s = chron.state
    assert s["current"] is None and s["at"] == {"map": "cove", "cell": [1, 3]}
    assert chron.fresh("aida_grassi")["hp"] == 5 and s["short_rest"] is False


def test_a_seam_rolls_nothing(tmp_path):
    chron = start(tmp_path, coast(turn=1))
    at(chron, "harbor", (19, 5), clock=2)
    assert take(chron) is None  # ScriptedDice({}): any roll would fail the test
    assert chron.state["clock"] == 3 and chron.entries[-1]["rolls"] == []
    assert "encounter" not in chron.entries[-1]
