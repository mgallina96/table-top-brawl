"""Roaming groups on a world's maps, without Textual (the `roaming-encounters` change).

Scenarios of the roaming-encounters spec and the worlds spec's groups. The world is a county written into tmp_path:
`county` (the start map, twenty by twelve, woods at 10,2 to 14,5, a river at y 9, a lane at y 2 walled above, the way
`to_town` at 2,6) and `town` below it; the groups' fight is `wolves.json` beside them (the fixtures' Road Ambush, a
rat on the arena with a party zone). A chronicle lives in tmp_path; the DM puts the party and the tokens where a test
needs them (a `reconcile` entry, as the load check writes one), and a chronicle's dice are scripted by name.
"""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path

from conftest import ScriptedDice
from fights.engine import balance as B
from fights.engine import campaign as C
from fights.engine import paths
from fights.engine import roam as RM
from fights.engine import world as W

ZOIE = {"sheet": "fighters/zoie_ross.json"}  # pace 4
AIDA = {"sheet": "fighters/aida_grassi.json"}
WON = {"side": "players", "result": "win", "type": "defeat", "text": "the rat is done"}
FLED = {"side": "road", "result": "win", "type": "last_side", "text": "the rat keeps the road"}
LEGEND = {
    "#": {"name": "the wall", "tags": ["wall"], "blocks": True},
    ".": {"name": "the fields", "tags": []},
    "T": {"name": "the woods", "tags": []},
    "~": {"name": "the river", "tags": [], "blocks": True},
    "E": {"name": "the way out", "tags": ["exit"]},
}
COUNTY = [
    "####################",
    "####################",
    "#.........TTTTT....#",
    "#..##.##..TTTTT....#",
    "#.........TTTTT....#",
    "#.........TTTTT....#",
    "#..................#",
    "#..................#",
    "#..................#",
    "#~~~~~~~~~~~~~~~~~~#",
    "#..................#",
    "####################",
]
TOWN = ["##########", "#........#", "#........#", "E........#", "##########"]
WOLVES = {"id": "wolves", "name": "the wolves", "scenario": "wolves.json", "home": [10, 2, 14, 5], "count": 2}


def write(path: Path, data) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return path


def county(groups=None, turn: int = 1, to_town=(2, 6, 2, 6), town_groups=None) -> dict:
    """The county world: `groups` on the county map (default the wolves), `town_groups` on the town."""
    return {
        "name": "The County",
        "party": {"size": 2},
        "start": {"map": "county", "at": [2, 2]},
        "maps": [
            {
                "id": "county",
                "map": "county.json",
                "turn": turn,
                "sight": 2,
                "entries": [
                    {"id": "to_town", "name": "Town", "zone": list(to_town), "to": {"map": "town"}, "arrive": [1, 3]}
                ],
                "groups": [copy.deepcopy(WOLVES)] if groups is None else groups,
            },
            {"id": "town", "map": "town.json", "turn": 1, **({"groups": town_groups} if town_groups else {})},
        ],
    }


def world_file(tmp_path, data: dict | None = None) -> Path:
    folder = tmp_path / "worlds"
    write(folder / "county.json", {"name": "County", "legend": LEGEND, "rows": COUNTY})
    write(folder / "town.json", {"name": "Town", "legend": LEGEND, "rows": TOWN})
    ambush = json.loads((paths.DATA / "scenarios" / "road_ambush.json").read_text(encoding="utf-8"))
    write(folder / "wolves.json", ambush | {"name": "Wolves in the Park"})
    return write(folder / "county_world.json", county() if data is None else data)


def lint(tmp_path, data: dict) -> tuple[list[str], list[str]]:
    path = world_file(tmp_path, data)
    return B.world_lint(json.loads(path.read_text(encoding="utf-8")), path)


def start(tmp_path, data: dict | None = None, picks=(ZOIE,)) -> W.Chronicle:
    rec = W.load_world(world_file(tmp_path, data))
    return W.Chronicle.start(tmp_path / "run", rec, [C.entry(p, paths.DATA) for p in picks], seed=1)


def fix(chron: W.Chronicle, **changes) -> None:
    """The DM sets state keys (a reconcile entry, as the load check writes one)."""
    chron.write({"op": W.RECONCILE, "by": W.DM, "changes": copy.deepcopy(changes)})


def place(chron: W.Chronicle, cell, clock: int | None = None, mid: str = "county", **tokens) -> None:
    """The party at `cell` on `mid`; each token named at its cell (active), the others as they are."""
    groups = copy.deepcopy(chron.state.get("groups") or {})
    for tid, at in tokens.items():
        t = groups.setdefault("county", {}).setdefault(tid, {"group": tid.split("_")[0], "state": RM.ACTIVE})
        t["cell"] = list(at)
    changes = {"at": {"map": mid, "cell": list(cell)}, "groups": groups}
    fix(chron, **changes, **({} if clock is None else {"clock": clock}))


def do(chron: W.Chronicle, command: dict, dice: dict | None = None) -> str | None:
    chron.dice = ScriptedDice(dice or {})
    try:
        return chron.do(command)
    finally:
        chron.dice = None


def cells(chron: W.Chronicle, mid: str = "county") -> dict[str, list[int]]:
    return {tid: t["cell"] for tid, t in W.tokens_of(chron.state, mid).items()}


def one(**over) -> list[dict]:
    """A single-token wolves group, `over` on top."""
    return [copy.deepcopy(WOLVES) | {"count": 1} | over]


def rolled(chron: W.Chronicle) -> list[str]:
    return [r[0] for r in chron.entries[-1].get("rolls", [])]


def result(chron: W.Chronicle, outcome: dict, **over: dict) -> str:
    statuses = {f: chron.fresh(f) | over.get(f, {}) for f in chron.state["current"]["fighters"]}
    return chron.record_place(outcome, statuses, {})


# =========================================================================== the world file


def test_wolves_on_the_county(tmp_path):
    data = county([copy.deepcopy(WOLVES) | {"when": "night", "respawn": 7}])
    errors, _ = lint(tmp_path, data)
    assert errors == []
    world = W.load_world(world_file(tmp_path, data))
    (group,) = world["maps"]["county"]["groups"]
    assert group["id"] == "wolves" and RM.token_ids(group) == ["wolves", "wolves_2"]
    assert group["pace"] == 2 and group["sight"] == 2 and group["chase"] is True
    assert Path(group["scenario"]).name == "wolves.json"


def test_a_world_without_groups(tmp_path):
    chron = start(tmp_path, county([]))
    assert "groups" not in chron.state
    assert do(chron, {"op": W.MOVE, "to": [4, 2]}) is None
    assert set(chron.entries[-1]) == {"seq", "op", "by", "to", "half", "rolls"}  # the move goes into the night


def test_a_home_in_the_river(tmp_path):
    errors, _ = lint(tmp_path, county(one(home=[1, 9, 18, 9])))
    assert "maps: county: group wolves: home has no cell to stand on" in errors


def test_wolves_at_the_door(tmp_path):
    errors, warnings = lint(tmp_path, county(to_town=(10, 2, 10, 2)))
    assert errors == []
    assert "maps: county: group wolves: home overlaps entry to_town" in warnings


def test_the_group_checks(tmp_path):
    def errors_of(**over) -> list[str]:
        return lint(tmp_path, county(one(**over)))[0]

    assert any("no scenario 'nowhere.json'" in e for e in errors_of(scenario="nowhere.json"))
    assert "maps: county: group wolves: home 10,2,30,5 is outside the map" in errors_of(home=[10, 2, 30, 5])
    assert "maps: county: group wolves: at 2,2 is outside its home" in errors_of(at=[2, 2])
    assert any("tokens and only" in e for e in errors_of(home=[10, 2, 10, 2], count=2))
    assert any("pace" in e and "from 1" in e for e in errors_of(pace=0))
    assert any("when" in e for e in errors_of(when="dusk"))
    assert any("used twice" in e for e in errors_of(id="to_town"))
    no_zone = json.loads((paths.DATA / "scenarios" / "road_ambush.json").read_text(encoding="utf-8"))
    del no_zone["party_zone"]
    write(tmp_path / "worlds" / "nozone.json", no_zone)
    path = tmp_path / "worlds" / "county_world.json"
    write(path, county(one(scenario="nozone.json")))
    assert any("has no party_zone" in e for e in B.world_lint(json.loads(path.read_text("utf-8")), path)[0])


# =========================================================================== tokens in the chronicle


def test_wolves_in_the_woods(tmp_path):
    chron = start(tmp_path)
    tokens = W.tokens_of(chron.state, "county")
    assert list(tokens) == ["wolves", "wolves_2"]
    assert [t["cell"] for t in tokens.values()] == [[10, 2], [11, 2]]
    assert {t["state"] for t in tokens.values()} == {RM.ACTIVE}


def test_tokens_made_on_the_first_arrival(tmp_path):
    town_group = [{"id": "rats", "name": "the rats", "scenario": "wolves.json", "home": [5, 1, 8, 3], "at": [6, 2]}]
    chron = start(tmp_path, county(town_groups=town_group))
    assert "town" not in chron.state["groups"]
    place(chron, (2, 6))
    assert do(chron, {"op": W.ENTER, "entry": "to_town"}) is None
    assert cells(chron, "town") == {"rats": [6, 2]}


def test_only_where_the_party_is(tmp_path):
    chron = start(tmp_path)
    place(chron, (1, 3), mid="town", wolves=(11, 2))
    assert do(chron, {"op": W.WAIT}) is None
    assert cells(chron)["wolves"] == [11, 2]
    assert "groups" not in chron.entries[-1]


# =========================================================================== how tokens move


def test_they_catch_the_scent(tmp_path):
    chron = start(tmp_path, county(one(sight=4)))
    place(chron, (13, 5), wolves=(10, 2))
    assert do(chron, {"op": W.WAIT}, {"camp_cell": 1}) is None
    assert cells(chron)["wolves"] == [12, 4]
    assert "roam" not in rolled(chron)


def test_wandering(tmp_path):
    chron = start(tmp_path, county(one(home=[10, 2, 14, 2], at=[12, 2])))
    place(chron, (2, 8))
    assert do(chron, {"op": W.WAIT}, {"roam": 4}) is None
    assert cells(chron)["wolves"] == [13, 2]


def test_not_past_the_tree_line(tmp_path):
    chron = start(tmp_path, county(one(sight=4)))
    place(chron, (16, 3), wolves=(13, 3))
    assert do(chron, {"op": W.WAIT}) is None
    assert cells(chron)["wolves"][0] == 14  # one step, on the home's east edge
    assert chron.state["current"] is None


def test_asleep_by_day(tmp_path):
    chron = start(tmp_path, county([copy.deepcopy(WOLVES) | {"when": "night"}]))
    place(chron, (9, 2), clock=4)
    assert W.visible_tokens(chron.state, chron.world) == {}
    assert do(chron, {"op": W.WAIT}) is None  # the wolves at 10,2 are next to the party: by day nothing happens
    assert cells(chron) == {"wolves": [10, 2], "wolves_2": [11, 2]}
    assert chron.state["current"] is None and rolled(chron) == []
    # clock 5: the night; the party sees only its night sight (1) far, so the wolf two cells away stays unseen
    assert set(W.visible_tokens(chron.state, chron.world)) == {"wolves"}


def test_a_token_never_enters_another(tmp_path):
    chron = start(tmp_path, county(one(home=[10, 2, 11, 2], count=2)))
    place(chron, (2, 8))
    assert do(chron, {"op": W.WAIT}) is None  # each reaches no cell but its own: no roll
    assert cells(chron) == {"wolves": [10, 2], "wolves_2": [11, 2]}


# =========================================================================== touching a group


def test_walking_into_them(tmp_path):
    chron = start(tmp_path, county(one(home=[5, 3, 9, 6], at=[5, 3])))
    place(chron, (2, 2), wolves=(5, 3))
    assert do(chron, {"op": W.MOVE, "to": [6, 2]}, {"camp_cell": 1}) is None
    row = chron.entries[-1]
    assert row["stop"] == [4, 2] and row["met"]["token"] == "wolves" and row["met"]["how"] == RM.MOVED
    assert chron.state["at"]["cell"] == [4, 2] and chron.is_encounter()


def test_they_come_to_you(tmp_path):
    chron = start(tmp_path, county(one(home=[5, 5, 9, 8], sight=4), turn=14))
    place(chron, (8, 8), wolves=(6, 6))
    assert do(chron, {"op": W.WAIT}, {"camp_cell": 1}) is None  # a long turn: no `encounter` roll is scripted
    assert cells(chron)["wolves"] == [7, 7]
    assert chron.entries[-1]["met"]["how"] == RM.CAME and "encounter" not in rolled(chron)
    assert chron.state["pending"]["kind"] == "turn"


def test_slipping_past(tmp_path):
    chron = start(tmp_path, county(one(home=[10, 4, 14, 5], at=[14, 5], chase=False)))
    place(chron, (2, 2), wolves=(14, 5))
    assert do(chron, {"op": W.MOVE, "to": [6, 2]}, {"roam": 1}) is None
    assert "met" not in chron.entries[-1] and "stop" not in chron.entries[-1]
    assert chron.state["at"]["cell"] == [6, 2] and chron.state["current"] is None


def test_a_wait_next_to_them(tmp_path):
    chron = start(tmp_path, county(one()))
    place(chron, (9, 2), wolves=(10, 2))
    assert do(chron, {"op": W.WAIT}, {"camp_cell": 1}) is None  # met before anything moves: no roll but the camp
    assert chron.entries[-1]["met"]["token"] == "wolves" and rolled(chron) == ["camp_cell"]


# =========================================================================== a group's fight and after


def test_the_wolves_fight(tmp_path):
    chron = start(tmp_path, county(one(home=[5, 3, 9, 6], at=[5, 3])), picks=(ZOIE, AIDA))
    place(chron, (2, 2), wolves=(5, 3))
    assert do(chron, {"op": W.MOVE, "to": [6, 2]}, {"camp_cell": [1, 1]}) is None
    cur = chron.state["current"]
    assert cur["kind"] == W.ENCOUNTER and cur["group"] == "wolves" and cur["name"] == "Wolves in the Park"
    assert cur["cells"] == {"zoie_ross": [2, 2], "aida_grassi": [3, 2]}  # the party zone 2,2 to 4,3
    assert chron.state["pending"] is None  # a short turn owes no rest
    m = chron.open_encounter()
    assert m["scenario"]["name"] == "Wolves in the Park" and [s["at"] for s in m["scenario"]["slots"]] == [
        [2, 2],
        [3, 2],
    ]


def test_close_in_on_the_camp(tmp_path):
    chron = start(tmp_path, county(one(sight=6)))  # at night a group notices the party within half its sight: 3
    place(chron, (13, 5), clock=3, wolves=(10, 2))
    assert do(chron, {"op": W.SLEEP}, {"camp_cell": 1}) is None
    row = chron.entries[-1]
    assert row["met"]["how"] == RM.CAMP and "encounter" not in rolled(chron)
    assert chron.state["pending"]["kind"] == "sleep" and chron.state["clock"] == 3
    result(chron, WON)
    assert chron.state["clock"] == 4 and chron.state["pending"] is None


def test_beaten_for_a_week(tmp_path):
    chron = start(tmp_path, county(one(respawn=7)))
    place(chron, (9, 2), clock=8, wolves=(10, 2))
    assert do(chron, {"op": W.WAIT}, {"camp_cell": 1}) is None
    assert result(chron, WON) == "win"
    token = W.tokens_of(chron.state, "county")["wolves"]
    assert token["state"] == RM.BEATEN and token["beaten"] == 9
    assert W.visible_tokens(chron.state, chron.world) == {}
    place(chron, (2, 8), clock=21)
    assert do(chron, {"op": W.WAIT}) is None  # clock 22: still beaten
    assert W.tokens_of(chron.state, "county")["wolves"]["state"] == RM.BEATEN
    assert do(chron, {"op": W.WAIT}, {"roam_spawn": 3, "roam": 1}) is None  # clock 23: back, then it wanders
    token = W.tokens_of(chron.state, "county")["wolves"]
    assert token["state"] == RM.ACTIVE and token["cell"] == [10, 2]
    assert W.token_state(token, W.groups_of(chron.world, "county")[0], 23) == "active"


def test_never_back_without_respawn(tmp_path):
    chron = start(tmp_path, county(one()))
    place(chron, (9, 2), wolves=(10, 2))
    do(chron, {"op": W.WAIT}, {"camp_cell": 1})
    result(chron, WON)
    place(chron, (2, 8), clock=99)
    assert do(chron, {"op": W.WAIT}) is None
    token = W.tokens_of(chron.state, "county")["wolves"]
    assert token["state"] == RM.BEATEN
    assert W.token_state(token, W.groups_of(chron.world, "county")[0], 99) == "beaten for good"


def test_driven_back(tmp_path):
    chron = start(tmp_path, county(one(home=[5, 3, 9, 6], at=[5, 3])))
    place(chron, (2, 2), wolves=(5, 3))
    do(chron, {"op": W.MOVE, "to": [6, 2]}, {"camp_cell": 1})
    assert result(chron, FLED) == "lose"
    assert chron.state["at"]["cell"] == [2, 2]
    assert W.tokens_of(chron.state, "county")["wolves"]["state"] == RM.SATED
    assert do(chron, {"op": W.MOVE, "to": [6, 2]}) is None  # the sated token neither touches nor moves
    assert "met" not in chron.entries[-1] and chron.state["at"]["cell"] == [6, 2]
    assert W.tokens_of(chron.state, "county")["wolves"] == {"group": "wolves", "cell": [5, 3], "state": RM.ACTIVE}


def test_nobody_alive(tmp_path):
    chron = start(tmp_path, county(one()))
    place(chron, (9, 2), wolves=(10, 2))
    do(chron, {"op": W.WAIT}, {"camp_cell": 1})
    result(chron, FLED, zoie_ross={"hp": -99})
    assert chron.state["over"]


# =========================================================================== replay and undo


def test_the_same_wolves_again(tmp_path):
    chron = start(tmp_path)
    place(chron, (2, 8))
    before = cells(chron)
    assert chron.do({"op": W.WAIT}) is None  # the seed's dice
    moved = cells(chron)
    assert moved != before
    assert chron.undo() is None
    assert cells(chron) == before
    assert chron.do({"op": W.WAIT}) is None
    assert cells(chron) == moved


def test_a_meeting_cant_be_undone(tmp_path):
    chron = start(tmp_path, county(one()))
    place(chron, (9, 2), wolves=(10, 2))
    do(chron, {"op": W.WAIT}, {"camp_cell": 1})
    assert chron.undo() == W.ENCOUNTERED


def test_replayed_as_it_was(tmp_path):
    chron = start(tmp_path)
    place(chron, (2, 8))
    for to in ([5, 8], [8, 8], [5, 8]):
        assert chron.do({"op": W.MOVE, "to": to}) is None
    stored = chron.entries[-1]["groups"]
    data = county([copy.deepcopy(WOLVES) | {"pace": 4}])
    write(tmp_path / "worlds" / "county_world.json", data)
    (tmp_path / "run" / W.STATE_FILE).unlink()
    again = W.Chronicle.load(tmp_path / "run", W.load_world(tmp_path / "worlds" / "county_world.json"))
    assert W.tokens_of(again.state, "county") == stored


# =========================================================================== the load check


def test_the_wolves_were_removed(tmp_path):
    start(tmp_path)
    write(tmp_path / "worlds" / "county_world.json", county([]))
    chron = W.Chronicle.load(tmp_path / "run", W.load_world(tmp_path / "worlds" / "county_world.json"))
    assert W.tokens_of(chron.state, "county") == {}
    assert "groups: wolves is gone" in chron.warnings
    assert chron.entries[-1]["op"] == W.RECONCILE
    quiet = W.Chronicle.load(tmp_path / "run", W.load_world(tmp_path / "worlds" / "county_world.json"))
    assert quiet.warnings == []


def test_a_group_added_and_a_token_off_its_home(tmp_path):
    start(tmp_path, county([]))
    write(tmp_path / "worlds" / "county_world.json", county())
    chron = W.Chronicle.load(tmp_path / "run", W.load_world(tmp_path / "worlds" / "county_world.json"))
    assert cells(chron) == {"wolves": [10, 2], "wolves_2": [11, 2]}
    assert "groups: wolves is new on county: at 10,2" in chron.warnings
    write(tmp_path / "worlds" / "county_world.json", county([copy.deepcopy(WOLVES) | {"home": [12, 2, 14, 5]}]))
    chron = W.Chronicle.load(tmp_path / "run", W.load_world(tmp_path / "worlds" / "county_world.json"))
    assert cells(chron) == {"wolves": [12, 2], "wolves_2": [12, 3]}
    assert "groups: wolves is off its home: moved to 12,2" in chron.warnings


# =========================================================================== the words


def test_the_narrators_road(tmp_path):
    chron = start(tmp_path, county(one(home=[5, 3, 9, 6], at=[5, 3])))
    place(chron, (2, 2), wolves=(5, 3))
    do(chron, {"op": W.MOVE, "to": [6, 2]}, {"camp_cell": 1})
    result(chron, WON)
    assert do(chron, {"op": W.MOVE, "to": [2, 2]}) is None
    words = W.narration(chron.entries)
    assert "The party runs into the wolves." in words
    assert "The wolves won't trouble the road for a while." in words
    assert not any(re.search(r"\d", w) or "turn" in w.lower() for w in words)


def test_the_other_words(tmp_path):
    chron = start(tmp_path, county(one()))
    place(chron, (9, 2), clock=3, wolves=(10, 2))
    do(chron, {"op": W.SLEEP}, {"camp_cell": 1})
    result(chron, FLED)
    words = W.narration(chron.entries)
    assert "The wolves close in on the camp in the dark." in words
    assert "The party falls back." in words and "Nobody gets any sleep that night." in words
    assert W.met_words({"how": RM.CAME, "name": "the wolves"}) == "The wolves catch up with the party."
