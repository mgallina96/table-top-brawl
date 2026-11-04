"""Rest and the risk of the road in a world, without Textual (the `rest-and-risk` change).

Scenarios of world-rest, world-encounters and scenarios ("The party zone"). The world is the fixtures' Ashford (a
region of turn 14, a town of turn 1), written into tmp_path with its town map given a risk layer, areas and encounter
tables when a test needs them; the encounter is the fixtures' Road Ambush (a rat on the arena, `party_zone` 2,2 to
4,3). A chronicle's dice are scripted by name (`chron.dice`), and a fighter's status is set by a DM's `reconcile`
entry, as the load check writes one.
"""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path

import pytest

from conftest import ScriptedDice
from fights.engine import balance as B
from fights.engine import campaign as C
from fights.engine import paths
from fights.engine import playout as PO
from fights.engine import resolve as R
from fights.engine import rest as RS
from fights.engine import schema as S
from fights.engine import world as W

ASHFORD = paths.DATA / "worlds" / "ashford.json"
AIDA = {"sheet": "fighters/aida_grassi.json"}
PETE = {"sheet": "fighters/pete_rammer.json"}
ZOIE = {"sheet": "fighters/zoie_ross.json"}
KIT = {"name": "first aid kit", "tags": ["light", "consumable"], "uses": 3, "use": {"mend": 1, "remove": ["bleeding"]}}
WIN = {"side": "players", "result": "win", "type": "defeat", "text": "the rat is done"}
FLED = {"side": "road", "result": "win", "type": "last_side", "text": "the rat keeps the road"}
AMBUSH = "Road Ambush"


def write(path: Path, data) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return path


def read(name: str) -> dict:
    return json.loads((paths.DATA / name).read_text(encoding="utf-8"))


def town(risk: str = "0", encounters=None, areas=None) -> dict:
    """Ashford's town map with every street cell at risk `risk`, the default table `encounters`, `areas`."""
    data = read("maps/ashford_town.json")
    data["risk"] = ["".join(risk if g != "#" else "." for g in row) for row in data["rows"]]
    data["encounters"] = [{"scenario": AMBUSH}] if encounters is None else encounters
    if areas is not None:
        data["areas"] = areas
    return data


def world_with(tmp_path, town_map: dict | None = None, region_map: dict | None = None) -> Path:
    """Ashford in tmp_path, its maps written beside it when given."""
    data = read("worlds/ashford.json")
    folder = tmp_path / "worlds"
    if town_map is not None:
        write(folder / "town.json", town_map)
        data["maps"][1]["map"] = "town.json"
    if region_map is not None:
        write(folder / "region.json", region_map)
        data["maps"][0]["map"] = "region.json"
    return write(folder / "ashford.json", data)


def start(tmp_path, picks=(AIDA,), world: Path = ASHFORD, *, in_town: bool = False) -> W.Chronicle:
    rec = W.load_world(world)
    chron = W.Chronicle.start(tmp_path / "run", rec, [C.entry(p, paths.DATA) for p in picks], seed=1)
    if in_town:
        at_town(chron)
    return chron


def at_town(chron: W.Chronicle) -> None:
    """From the start (4,6 on region) to town 1,8 at clock 0: the DM puts the party there (one reconcile entry)."""
    fix(chron, at={"map": "town", "cell": [1, 8]})


def fix(chron: W.Chronicle, **changes) -> None:
    """The DM sets state keys (a reconcile entry, as the load check writes one)."""
    chron.write({"op": W.RECONCILE, "by": W.DM, "changes": copy.deepcopy(changes)})


def hurt(chron: W.Chronicle, fid: str, **status) -> None:
    """Fighter `fid`'s status as the chronicle keeps it, with `status` on top."""
    all_status = copy.deepcopy(chron.state["status"])
    all_status[fid] = chron.fresh(fid) | status
    fix(chron, status=all_status)


def st(chron: W.Chronicle, fid: str = "aida_grassi") -> dict:
    return chron.fresh(fid)


def do(chron: W.Chronicle, command: dict, dice: dict | None = None) -> str | None:
    chron.dice = ScriptedDice(dice or {})
    try:
        return chron.do(command)
    finally:
        chron.dice = None


def to_ambush(tmp_path, picks=(AIDA,), clock=5, risk="3", **dice) -> W.Chronicle:
    """A chronicle in a risky town at `clock`, its party asleep and ambushed by Road Ambush."""
    chron = start(tmp_path, picks, world_with(tmp_path, town(risk)), in_town=True)
    fix(chron, clock=clock)
    rolls = {"encounter": 1, "encounter_pick": 1, "camp_cell": [1] * len(picks)} | dice
    assert do(chron, {"op": W.SLEEP}, rolls) is None
    assert chron.is_encounter()
    return chron


def result(chron: W.Chronicle, outcome: dict, **over: dict) -> str:
    """The encounter's fight ends at `outcome`, each fighter's status as the chronicle has it with `over` on top."""
    statuses = {f: chron.fresh(f) | over.get(f, {}) for f in chron.state["current"]["fighters"]}
    return chron.record_place(outcome, statuses, {})


# =========================================================================== short-turn and long-turn maps


def test_a_city_and_a_region():
    world = W.load_world(ASHFORD)
    assert RS.short_turn(world["maps"]["town"]["turn"]) and not RS.short_turn(world["maps"]["region"]["turn"])
    assert (W.day_of(5), W.night(5)) == (3, True)


# =========================================================================== waiting


def test_a_short_rest(tmp_path):
    chron = start(tmp_path, in_town=True)
    fix(chron, clock=4)
    hurt(chron, "aida_grassi", hp=6, max_hp=28)
    assert do(chron, {"op": W.WAIT}) is None
    assert st(chron)["hp"] == 20 and chron.state["clock"] == 5 and not chron.state["short_rest"]


def test_never_above_the_max(tmp_path):
    chron = start(tmp_path, in_town=True)
    hurt(chron, "aida_grassi", hp=20, max_hp=28)
    assert do(chron, {"op": W.WAIT}) is None
    assert st(chron)["hp"] == 28


def test_a_second_wait(tmp_path):
    chron = start(tmp_path, in_town=True)
    hurt(chron, "aida_grassi", hp=2, max_hp=28)
    assert do(chron, {"op": W.SLEEP}, {"encounter": 50}) is None  # a full sleep: the short rest is ready
    hurt(chron, "aida_grassi", hp=2)
    clock = chron.state["clock"]
    do(chron, {"op": W.WAIT})
    do(chron, {"op": W.WAIT})
    assert st(chron)["hp"] == 16 and chron.state["clock"] == clock + 2
    assert [e.get("short_rest") for e in chron.entries[-2:]] == [True, False]


# =========================================================================== sleeping


def test_a_full_night(tmp_path):
    chron = start(tmp_path, in_town=True)
    fix(chron, clock=5, short_rest=False)
    hurt(chron, "aida_grassi", hp=9, max_hp=28, stamina=2, knockdowns=2, conditions={"wounded": None, "dazed": 1})
    assert do(chron, {"op": W.SLEEP}, {"encounter": 1}) is None  # risk 0: rolled, and nothing comes
    s = st(chron)
    assert s["hp"] == 28 and s["stamina"] == s["max_stamina"] and s["knockdowns"] == 2
    assert s["conditions"] == {"wounded": None}
    assert chron.state["short_rest"] and chron.state["clock"] == 6
    assert [r[0] for r in chron.entries[-1]["rolls"]] == ["encounter"]


def test_sleeping_by_day(tmp_path):
    chron = start(tmp_path, in_town=True)
    fix(chron, clock=4)
    assert do(chron, {"op": W.SLEEP}, {"encounter": 99}) is None
    assert chron.state["clock"] == 6


def test_no_sleep_on_the_region_map(tmp_path):
    chron = start(tmp_path)
    before = copy.deepcopy(chron.state)
    assert chron.do({"op": W.SLEEP}) == "a long turn sleeps already"
    assert chron.state == before and chron.entries == []


# =========================================================================== long turns


def test_a_week_on_the_road(tmp_path):
    chron = start(tmp_path)
    fix(chron, clock=4, short_rest=False)
    hurt(chron, "aida_grassi", hp=10, max_hp=28)
    assert do(chron, {"op": W.MOVE, "to": [6, 6]}, {"encounter": 100}) is None
    assert st(chron)["hp"] == 28 and chron.state["short_rest"] and chron.state["clock"] == 18


def test_a_long_wait_rolls_and_sleeps(tmp_path):
    chron = start(tmp_path)
    hurt(chron, "aida_grassi", hp=10)
    assert do(chron, {"op": W.WAIT}, {"encounter": 100}) is None
    assert st(chron)["hp"] == st(chron)["max_hp"] and chron.state["clock"] == 14


# =========================================================================== no healing between fights


def test_hurt_after_a_fight(tmp_path):
    chron = start(tmp_path)
    walk = [(7, 6), (10, 4)]
    for cell in walk:
        assert do(chron, {"op": W.MOVE, "to": list(cell)}, {"encounter": 100}) is None
    assert chron.do({"op": W.ENTER, "entry": "to_town"}) is None
    for cell in [(2, 5), (3, 2)]:
        assert chron.do({"op": W.MOVE, "to": list(cell)}) is None
    assert chron.do({"op": W.ENTER, "entry": "bar_door", "fighters": chron.living()}) is None
    chron.open_place()
    end = chron.fresh("aida_grassi") | {"hp": 6, "max_hp": 28}
    chron.record_place(WIN | {"side": "players"}, {"aida_grassi": end}, {})
    assert W.Chronicle.load(chron.folder).fresh("aida_grassi")["hp"] == 6


# =========================================================================== tending the party on the map


def test_a_kit_by_the_fire(tmp_path):
    chron = start(tmp_path, (AIDA, ZOIE), in_town=True)
    hurt(chron, "aida_grassi", knockdowns=1, conditions={"wounded": None})
    hurt(chron, "zoie_ross", pack=[copy.deepcopy(KIT)])
    clock = chron.state["clock"]
    assert (
        do(chron, {"op": W.USE, "actor": "zoie_ross", "action": "use_packed_on", "target": "aida_grassi", "item": 0})
        is None
    )
    assert st(chron)["knockdowns"] == 0 and "wounded" not in st(chron)["conditions"]
    assert st(chron, "zoie_ross")["pack"][0]["uses"] == 2 and chron.state["clock"] == clock
    assert chron.entries[-1]["op"] == W.USE


def test_tomorrow_then(tmp_path):
    chron = start(tmp_path, (AIDA, ZOIE), in_town=True)
    hurt(chron, "aida_grassi", knockdowns=2, conditions={"wounded": None})
    patch = {"op": W.USE, "actor": "zoie_ross", "action": "patch_up", "target": "aida_grassi"}
    assert do(chron, patch, {"mend_check": 10}) is None
    assert st(chron)["knockdowns"] == 1
    assert do(chron, patch) == "already patched up today"
    assert do(chron, {"op": W.SLEEP}, {"encounter": 100}) is None
    assert do(chron, patch, {"mend_check": 10}) is None and st(chron)["knockdowns"] == 0


def aria_with(tmp_path, charges: int | None) -> dict:
    data = read("fighters/aria_calder.json")
    for a in data["actions"]:
        if a["id"] == "field_dressing" and charges:
            a["charges"] = charges
    return {"sheet": str(write(tmp_path / "sheets" / "aria_calder.json", data))}


def test_no_free_top_up(tmp_path):
    chron = start(tmp_path / "plain", (aria_with(tmp_path / "plain", None), AIDA), in_town=True)
    assert "field_dressing" not in [a["id"] for a in chron.use_options("aria_calder")]
    chron = start(tmp_path / "limited", (aria_with(tmp_path / "limited", 2), AIDA), in_town=True)
    assert "field_dressing" in [a["id"] for a in chron.use_options("aria_calder")]
    dress = {"op": W.USE, "actor": "aria_calder", "action": "field_dressing", "target": "aida_grassi"}
    for _ in range(2):
        hurt(chron, "aida_grassi", hp=5)
        assert do(chron, dress, {"heal": 2}) is None
    assert do(chron, dress) == "no charges left until a sleep"
    assert do(chron, {"op": W.SLEEP}, {"encounter": 100}) is None
    hurt(chron, "aida_grassi", hp=5)
    assert do(chron, dress, {"heal": 2}) is None


def test_only_recovery(tmp_path):
    chron = start(tmp_path, (AIDA, ZOIE), in_town=True)
    offered = chron.use_options("zoie_ross")
    assert offered and all(a["category"] == "recovery" for a in offered)
    assert "jab" not in [a["id"] for a in offered] and "patch_up" in [a["id"] for a in offered]
    assert do(chron, {"op": W.USE, "actor": "zoie_ross", "action": "jab", "target": "aida_grassi"}) == W.NOT_LIMITED


# =========================================================================== the risk layer, areas, tables


def test_a_painted_dock():
    grid = {"risk": ["........", "........", "........", "..1155.."]}
    assert RS.cell_risk(grid, (4, 3)) == 50 and RS.cell_risk(grid, (0, 0)) == 0 and RS.cell_risk({}, (4, 3)) == 0


def test_a_wrong_character():
    data = town()
    data["risk"][0] = "x" + data["risk"][0][1:]
    assert S.map_error(data) == "risk row 0: 'x' is not a digit"


def test_the_docks_table():
    grid = {
        "areas": {
            "rows": ["..dd", "...."],
            "legend": {"d": {"name": "the docks", "encounters": [{"scenario": "Dock Gang"}]}},
        },
        "encounters": [{"scenario": "Street Thugs"}],
    }
    assert RS.table_at(grid, (2, 0)) == ("the docks", [{"scenario": "Dock Gang"}])
    assert RS.table_at(grid, (0, 1)) == (None, [{"scenario": "Street Thugs"}])


# =========================================================================== rolling for an encounter


def test_a_safe_camp(tmp_path):
    chron = start(tmp_path, world=world_with(tmp_path, town("0")), in_town=True)
    assert do(chron, {"op": W.SLEEP}, {"encounter": 1}) is None
    assert chron.entries[-1]["encounter"] is None and not chron.is_encounter() and chron.state["clock"] == 2


def test_an_unlucky_night(tmp_path):
    chron = start(tmp_path, world=world_with(tmp_path, town("3")), in_town=True)
    assert do(chron, {"op": W.SLEEP}, {"encounter": 30, "encounter_pick": 1, "camp_cell": 1}) is None
    assert chron.is_encounter() and chron.state["pending"]["kind"] == "sleep"


def test_the_average_of_the_road(tmp_path):
    assert RS.path_risk({"risk": ["0052"]}, [(0, 0), (1, 0), (2, 0), (3, 0)]) == 18
    region = read("maps/ashford_region.json")
    region["risk"] = ["." * 16 for _ in region["rows"]]
    region["risk"][6] = "....9006" + "." * 8  # from 4,6 (risk 9, not counted) over 5,6 6,6 to 7,6: (0 + 0 + 60) / 3
    region["encounters"] = [{"scenario": AMBUSH}]
    chron = start(tmp_path, world=world_with(tmp_path, region_map=region))
    assert do(chron, {"op": W.MOVE, "to": [7, 6]}, {"encounter": 21}) is None and not chron.is_encounter()
    chron.undo()
    assert do(chron, {"op": W.MOVE, "to": [7, 6]}, {"encounter": 20, "encounter_pick": 1, "camp_cell": 1}) is None
    assert chron.is_encounter() and chron.state["pending"]["kind"] == "turn" and chron.state["clock"] == 14


def test_walking_the_city_by_day(tmp_path):
    chron = start(tmp_path, world=world_with(tmp_path, town("9")), in_town=True)
    assert do(chron, {"op": W.MOVE, "to": [2, 7]}) is None
    assert do(chron, {"op": W.WAIT}) is None
    assert [e["rolls"] for e in chron.entries[-2:]] == [[], []]


# =========================================================================== picking the encounter


def test_weighted():
    table = [{"scenario": "Rats", "weight": 3}, {"scenario": "Dock Gang", "weight": 1}]
    assert RS.pick(table, 4)["scenario"] == "Dock Gang" and RS.pick(table, 3)["scenario"] == "Rats"
    assert RS.total_weight(table) == 4


def test_only_by_day(tmp_path):
    chron = start(tmp_path, world=world_with(tmp_path, town("9", [{"scenario": AMBUSH, "when": "day"}])), in_town=True)
    assert do(chron, {"op": W.SLEEP}, {"encounter": 1}) is None
    assert not chron.is_encounter() and chron.state["clock"] == 2


# =========================================================================== the party in an encounter


def test_placed_at_random(tmp_path):
    chron = to_ambush(tmp_path, (AIDA, PETE), camp_cell=[5, 1])
    hp = {f: chron.fresh(f)["hp"] for f in chron.living()}
    assert chron.state["current"]["cells"] == {"aida_grassi": [3, 3], "pete_rammer": [2, 2]}
    m = chron.open_encounter()
    assert [(s["label"], s["at"]) for s in m["scenario"]["slots"]] == [("Aida Grassi", [3, 3]), ("Pete Rammer", [2, 2])]
    assert m["names"] == ["aida_grassi", "pete_rammer"]
    for f in chron.living():
        s = m["session"].state.fighters.get(f) or chron.fresh(f)
        assert s["hp"] == hp[f] and "unconscious" not in s.get("conditions", {})


# =========================================================================== an interrupted sleep


def test_ambushed_and_won(tmp_path):
    chron = to_ambush(tmp_path)
    assert chron.state["clock"] == 5 and chron.state["pending"]["kind"] == "sleep"
    assert result(chron, WIN, aida_grassi={"hp": 4, "max_hp": 28}) == "win"
    assert st(chron)["hp"] == 28 and chron.state["short_rest"] and chron.state["clock"] == 6
    assert chron.state["pending"] is None and chron.state["current"] is None
    assert chron.state["history"][-1]["kind"] == W.ENCOUNTER


def test_driven_off(tmp_path):
    chron = start(tmp_path, world=world_with(tmp_path, town("3")), in_town=True)
    fix(chron, clock=5, short_rest=False)
    assert do(chron, {"op": W.SLEEP}, {"encounter": 1, "encounter_pick": 1, "camp_cell": 1}) is None
    assert result(chron, FLED, aida_grassi={"hp": 7}) == "lose"
    assert st(chron)["hp"] == 7 and not chron.state["short_rest"] and chron.state["clock"] == 6


def test_resumed_mid_ambush(tmp_path):
    chron = to_ambush(tmp_path)
    chron.open_encounter()
    again = W.Chronicle.load(chron.folder)
    assert again.is_encounter() and again.state["pending"]["kind"] == "sleep"
    assert again.undo() == W.ENCOUNTERED
    result(again, WIN, aida_grassi={"hp": 3})
    assert st(again)["hp"] == st(again)["max_hp"] and again.state["clock"] == 6


def test_nobody_alive_after_an_ambush(tmp_path):
    chron = to_ambush(tmp_path)
    result(chron, FLED, aida_grassi={"hp": -60})
    assert chron.state["over"]


# =========================================================================== encounter checks


def lint_world(tmp_path, town_map: dict) -> tuple[list[str], list[str]]:
    path = world_with(tmp_path, town_map)
    return B.world_lint(json.loads(path.read_text(encoding="utf-8")), path)


def test_risk_with_nothing_to_meet(tmp_path):
    data = town("0", encounters=[])
    data["risk"][2] = data["risk"][2][:2] + "5" + data["risk"][2][3:]
    errors, _ = lint_world(tmp_path, data)
    assert "maps: town: cell 2,2: risk but no encounter table" in errors


def test_a_zone_too_small(tmp_path):
    sc = read("scenarios/road_ambush.json")
    sc["party_zone"] = [2, 2, 3, 3]
    write(
        tmp_path / "worlds" / "small.json",
        sc | {"name": "Small Ambush", "map": str(paths.DATA / "maps" / "arena.json")},
    )
    errors, _ = lint_world(tmp_path, town("3", encounters=[{"scenario": "small.json"}]))
    assert "maps: town: encounters: small.json: party_zone has 4 free cells, a party can be six" in errors


def test_entry_checks_and_area_warnings(tmp_path):
    data = town(
        "3", encounters=[{"scenario": "Bar Brawl"}, {"scenario": "Nowhere"}, {"scenario": AMBUSH, "when": "day"}]
    )
    data["areas"] = {"rows": ["q" + "." * 11] + ["." * 12] * 9, "legend": {"d": {"name": "the docks"}}}
    errors, warnings = lint_world(tmp_path, data)
    assert "maps: town: encounters: Bar Brawl has no party_zone (where an encounter places the party)" in errors
    assert "maps: town: encounters: no scenario 'Nowhere'" in errors
    assert "maps: town: areas: 'q' has no legend entry" in errors
    assert "maps: town: area 'the docks' is painted on no cell" in warnings
    assert not any("no encounter for the night" in w for w in warnings)  # Bar Brawl has no when


def test_no_entry_for_the_night_is_warned(tmp_path):
    _, warnings = lint_world(tmp_path, town("3", encounters=[{"scenario": AMBUSH, "when": "day"}]))
    assert "maps: town: the default table: no encounter for the night" in warnings


def test_a_clean_world_with_risk(tmp_path):
    errors, warnings = lint_world(tmp_path, town("3"))
    assert errors == [] and warnings == []


# =========================================================================== the narrator


def test_the_narrators_night(tmp_path):
    chron = to_ambush(tmp_path)
    result(chron, WIN)
    lines = W.narration(chron.entries)
    assert lines[-2:] == [W.TOLD["ambushed"], W.TOLD["slept"]]
    for line in W.TOLD.values():
        assert not re.search(r"\d", line) and "turn" not in line.lower()


def test_the_rest_of_the_narration(tmp_path):
    chron = start(tmp_path, in_town=True)
    hurt(chron, "aida_grassi", hp=3)
    do(chron, {"op": W.WAIT})
    do(chron, {"op": W.WAIT})
    told = [W.TOLD["waited"], W.TOLD["short_rest"], W.TOLD["nightfall"], W.TOLD["waited"], W.TOLD["daybreak"]]
    assert W.narration(chron.entries) == told  # from the day into the night, and back (night-that-matters)
    rough = W.narration([{"op": W.SLEEP, "encounter": {"side": "players"}}, {"op": W.PLACE_RESULT, "outcome": FLED}])
    assert rough == [W.TOLD["ambushed"], W.TOLD["rough_night"]]
    road = W.narration([{"op": W.MOVE, "encounter": {"side": "players", "area": "the docks"}}])
    assert road == ["Trouble finds the party on the way (the docks)."]


# =========================================================================== the party zone


def test_a_camp_in_the_clearing():
    path = paths.DATA / "scenarios" / "road_ambush.json"
    sc = R.load_scenario(path)
    assert sc["party_zone"] == [2, 2, 4, 3]
    errors, _ = B.lint_scenario(json.loads(path.read_text(encoding="utf-8")), path)
    assert errors == []
    assert RS.camp_cells(sc, R.load_map(sc["map_path"])) == [(2, 2), (3, 2), (4, 2), (2, 3), (3, 3), (4, 3)]


def test_off_the_map():
    path = paths.DATA / "scenarios" / "road_ambush.json"
    data = json.loads(path.read_text(encoding="utf-8")) | {"party_zone": [8, 8, 12, 9]}
    errors, _ = B.lint_scenario(data, path)
    assert any(e.startswith("party_zone:") for e in errors)


def test_a_playout_places_the_party_in_the_party_zone():
    sc = R.load_scenario(paths.DATA / "scenarios" / "road_ambush.json")
    party = [R.load(str(paths.DATA / "fighters" / f"{n}.json")) for n in ("aida_grassi", "zoie_ross")]
    pl = PO.setup(sc, party, dice=ScriptedDice({"camp_cell": [6, 1]}))
    cells = [R.position(c) for c in pl.state.view().fighters if R.fid(c) in pl.party]
    assert cells == [(4, 3), (2, 2)]
    pl = PO.setup(sc, party)  # no dice: the first cells
    assert [R.position(c) for c in pl.state.view().fighters if R.fid(c) in pl.party] == [(2, 2), (3, 2)]


@pytest.mark.parametrize("clock", [4, 5])
def test_next_day_half(clock):
    assert RS.next_day_half(clock) == 6
