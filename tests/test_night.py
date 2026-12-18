"""Night (the `night-that-matters` change), from the night, worlds, scenarios and shops specs.

Sight at night is played on a one-map world written into tmp_path (the fixtures' Ashford Town, turn 1, sight 2; the
party at 4,6) and on a town over a long-turn region. People at night are the tavern's of tests/tavern.py (a regular
added on 20,2 when a test needs her), set up as the fight screen sets them up (test_peace.tavern_state()). A
chronicle's clock is set by a DM's `reconcile` entry, its dice scripted by name. What needs the screen (waking, the
trade panel, a dark fight's tags) is in tests/test_night_screens.py.
"""

from __future__ import annotations

import copy
import json

from conftest import ScriptedDice, action
from fights.present.fight import setup as PF_SETUP
from fights.engine import balance as B
from fights.engine import campaign as C
from fights.engine import dialogue as DL
from fights.engine import npcs as NP
from fights.engine import paths
from fights.engine import peace as PC
from fights.engine import resolve as R
from fights.engine import roam as RM
from fights.engine import vocab as V
from fights.engine import world as W
from tavern import TAVERN, VINCE, at_the_npc_tavern, at_the_tavern, enter_tavern, tavern_world, write
from test_npcs import talk
from test_peace import tavern_state
from test_rest import AMBUSH, town, world_with
from test_roam import county, one
from test_roam import start as county_start
from test_roam import world_file as county_file

ZOIE = {"sheet": "fighters/zoie_ross.json"}
AIDA = "aida_grassi"
REGULAR = {
    "id": "regular",
    "sheet": "fighters/zoya_mitchell.json",
    "at": [20, 2],
    "side": "tavern",
    "attitude": "passive",
    "night": "absent",
}


def fix(chron: W.Chronicle, **changes) -> None:
    """The DM sets state keys (a reconcile entry, as the load check writes one)."""
    chron.write({"op": W.RECONCILE, "by": W.DM, "changes": copy.deepcopy(changes)})


def do(chron: W.Chronicle, command: dict, dice: dict | None = None) -> str | None:
    chron.dice = ScriptedDice(dice or {})
    try:
        return chron.do(command)
    finally:
        chron.dice = None


def town_world(tmp_path, **town_fields) -> W.Chronicle:
    """A world of Ashford Town alone (turn 1, sight 2, `town_fields` on top), its party Zoie Ross at 4,6."""
    data = {
        "name": "Night Town",
        "party": {"size": 1},
        "start": {"map": "town", "at": [4, 6]},
        "maps": [{"id": "town", "map": "Ashford Town", "turn": 1, "sight": 2} | town_fields],
    }
    rec = W.load_world(write(tmp_path / "worlds" / "night_town.json", data))
    return W.Chronicle.start(tmp_path / "run", rec, [C.entry(ZOIE, paths.DATA)], seed=1)


def seen(chron: W.Chronicle, mid: str = "town") -> set[tuple[int, int]]:
    return W.seen_of(chron.state, mid)


def world_lint(tmp_path, **town_fields) -> tuple[list[str], list[str]]:
    data = json.loads((paths.DATA / "worlds" / "ashford.json").read_text(encoding="utf-8"))
    data["maps"][1] |= town_fields
    path = write(tmp_path / "worlds" / "ashford.json", data)
    return B.world_lint(json.loads(path.read_text(encoding="utf-8")), path)


def tavern_at_night(tmp_path, scenario: dict | None = None, *, clock: int = 31) -> W.Chronicle:
    """The tavern world (its scenario `scenario`), the party at its door with the clock at `clock`, then in."""
    chron = at_the_tavern(tmp_path, world=tavern_world(tmp_path, scenario))
    fix(chron, clock=clock)
    enter_tavern(chron)
    return chron


def with_people(**night: str) -> dict:
    """The tavern with its regular, each preset's `night` from `night` (by preset id)."""
    sc = copy.deepcopy(TAVERN)
    sc["fighters"].append(copy.deepcopy(REGULAR))
    for f in sc["fighters"]:
        if f["id"] in night:
            f["night"] = night[f["id"]]
    return sc


def leave(chron: W.Chronicle, session, refs) -> None:
    """The party leaves, the place's facts written as the screen writes them."""
    statuses = {n: chron.fresh(n) for n in chron.state["current"]["fighters"]}
    facts = PC.facts(session.state, refs, [], chron.living(), chron.place_facts("tavern"))
    chron.peace_do(W.LEAVE_PLACE, statuses=statuses, facts=facts)


# =========================================================================== the world file


def test_brighter_than_day(tmp_path):
    errors, _ = world_lint(tmp_path, id="town", sight=2, night_sight=3)
    assert "maps: town: night_sight 3 is above sight 2" in errors


def test_city_brighter_than_day_named(tmp_path):
    data = {
        "name": "City",
        "party": {"size": 1},
        "start": {"map": "city", "at": [4, 6]},
        "maps": [{"id": "city", "map": "Ashford Town", "turn": 1, "sight": 2, "night_sight": 3}],
    }
    path = write(tmp_path / "worlds" / "city.json", data)
    errors, _ = B.world_lint(data, path)
    assert errors == ["maps: city: night_sight 3 is above sight 2"]


def test_unused_on_the_region(tmp_path):
    data = json.loads((paths.DATA / "worlds" / "ashford.json").read_text(encoding="utf-8"))
    data["maps"][0] |= {"id": "county", "night_sight": 1}
    data["start"]["map"] = "county"
    path = write(tmp_path / "worlds" / "ashford.json", data)
    errors, warnings = B.world_lint(data, path)
    assert errors == []
    assert "maps: county: night_sight is unused on a long-turn map" in warnings


def test_night_sight_below_one(tmp_path):
    errors, _ = world_lint(tmp_path, night_sight=0)
    assert any("night_sight" in e and "from 1" in e for e in errors)


def test_night_wolves_on_a_long_turn_map(tmp_path):
    data = county(one(when="night"), turn=14)
    _, warnings = B.world_lint(data, county_file(tmp_path, data))
    assert any(w.startswith("maps: county: group wolves: when on a long-turn map") for w in warnings)


def test_the_default_night_sight(tmp_path):
    assert [W.night_sight_default(s) for s in (0, 1, 2, 3, 4, 5)] == [0, 1, 1, 1, 2, 2]
    chron = town_world(tmp_path)
    assert chron.world["maps"]["town"]["night_sight"] == 1


# =========================================================================== sight at night


def test_seen_less_at_night(tmp_path):
    chron = town_world(tmp_path)
    fix(chron, clock=5)
    assert chron.do({"op": W.MOVE, "to": [6, 6]}) is None
    assert (7, 6) in seen(chron) and (8, 6) not in seen(chron)


def test_seen_as_by_day(tmp_path):
    chron = town_world(tmp_path)
    fix(chron, clock=4)
    assert chron.do({"op": W.MOVE, "to": [6, 6]}) is None
    assert (8, 6) in seen(chron)


def test_a_lit_city(tmp_path):
    chron = town_world(tmp_path, night_sight=2)
    fix(chron, clock=5)
    assert chron.do({"op": W.MOVE, "to": [6, 6]}) is None
    assert (8, 6) in seen(chron)


def test_the_region_keeps_its_sight(tmp_path):
    data = {
        "name": "Night Town",
        "party": {"size": 1},
        "start": {"map": "town", "at": [4, 6]},
        "maps": [
            {
                "id": "town",
                "map": "Ashford Town",
                "turn": 1,
                "sight": 2,
                "entries": [
                    {"id": "out", "name": "Out", "zone": [4, 6, 4, 6], "to": {"map": "region"}, "arrive": [7, 4]}
                ],
            },
            {"id": "region", "map": "Ashford Region", "turn": 14, "sight": 3},
        ],
    }
    rec = W.load_world(write(tmp_path / "worlds" / "night_town.json", data))
    chron = W.Chronicle.start(tmp_path / "run", rec, [C.entry(ZOIE, paths.DATA)], seed=1)
    fix(chron, clock=7)
    assert chron.do({"op": W.ENTER, "entry": "out"}) is None
    assert seen(chron, "region") == {(x, y) for x in range(4, 11) for y in range(1, 8)}


def test_arriving_in_town_at_night(tmp_path):
    chron = at_the_tavern(tmp_path, world=tavern_world(tmp_path))
    rec = chron.world["maps"]["town"]
    assert W.sight_now(rec, 31) == 1 and W.sight_now(rec, 30) == rec["sight"]
    assert W.sight_now(chron.world["maps"]["region"], 31) == chron.world["maps"]["region"]["sight"]


# =========================================================================== nightfall and daybreak


def test_walking_into_the_night(tmp_path):
    chron = town_world(tmp_path)
    fix(chron, clock=4)
    assert chron.do({"op": W.MOVE, "to": [5, 6]}) is None
    assert chron.entries[-1]["half"] == "night"
    assert W.told(chron.entries[-1], None)[0] == ["Night falls."]
    assert W.narration(chron.entries)[-1] == "Night falls."


def test_waiting_for_morning(tmp_path):
    chron = town_world(tmp_path)
    fix(chron, clock=5)
    assert chron.do({"op": W.WAIT}) is None
    lines = W.told(chron.entries[-1], None)[0]
    assert lines[0] == "The party waits." and lines[-1] == "Day breaks."
    assert not any(ch.isdigit() for line in lines for ch in line)


def test_a_long_turn_tells_neither(tmp_path):
    chron = at_the_tavern(tmp_path, world=tavern_world(tmp_path))
    fix(chron, at={"map": "region", "cell": [4, 6]}, clock=5)
    assert do(chron, {"op": W.MOVE, "to": [6, 6]}, {"encounter": 100}) is None
    assert "half" not in chron.entries[-1]
    assert W.told(chron.entries[-1], None)[0] == ["The party makes camp and sleeps till morning."]


def test_a_sleep_keeps_its_words(tmp_path):
    chron = town_world(tmp_path)
    fix(chron, clock=5)
    assert do(chron, {"op": W.SLEEP}, {"encounter": 100}) is None
    assert W.told(chron.entries[-1], None)[0] == ["The party makes camp and sleeps till morning."]


# =========================================================================== people at night


def test_gone_home(tmp_path):
    chron = tavern_at_night(tmp_path, with_people(regular="absent"))
    session, refs = tavern_state(tmp_path, chron)
    assert "regular" not in refs and set(refs) == {"barman", "bouncer"}
    leave(chron, session, refs)
    assert chron.state["places"]["tavern"]["gone"] == [] and "regular" not in chron.state["places"]["tavern"]["packs"]
    fix(chron, clock=32)
    enter_tavern(chron)
    session, refs = tavern_state(tmp_path, chron)
    assert "regular" in refs and tuple(session.state.fighters[refs["regular"]]["position"]) == (20, 2)


def test_asleep_behind_the_bar(tmp_path):
    chron = tavern_at_night(tmp_path, with_people(barman="asleep"))
    session, refs = tavern_state(tmp_path, chron)
    barman = session.state.fighters[refs["barman"]]
    assert tuple(barman["position"]) == (12, 5)
    assert "prone" in barman["conditions"] and barman["asleep"] is True
    assert not session.state.fighters[refs["bouncer"]].get("asleep")


def test_present_by_default_and_by_day(tmp_path):
    chron = tavern_at_night(tmp_path, with_people(barman="asleep", regular="absent"), clock=30)
    session, refs = tavern_state(tmp_path, chron)
    assert {"barman", "bouncer", "regular"} <= set(refs)
    assert not session.state.fighters[refs["barman"]].get("asleep")
    assert "prone" not in session.state.fighters[refs["barman"]]["conditions"]


def test_woken_by_a_word_and_by_a_fight():
    status = {"hp": 5, "conditions": {"prone": None}, "asleep": True}
    up = PC.woken(status, by_fight=False)
    assert "asleep" not in up and "prone" not in up["conditions"]
    start = PC.woken(status, by_fight=True)
    assert "asleep" not in start and "prone" in start["conditions"] and start["conditions"]["dazed"] == 1
    assert status["asleep"] is True  # the status given is untouched


def test_the_wake_words():
    talk_row = {"op": W.WAKE, "place": "tavern", "name": "The Tavern", "preset": "barman", "how": W.WOKEN_BY_TALK}
    fight_row = talk_row | {"how": W.WOKEN_BY_FIGHT}
    npc_row = talk_row | {"npc": True, "whom": "Vince"}
    assert W.told(talk_row, None)[0] == ["The barman wakes up."]
    assert W.told(fight_row, None)[0] == ["The barman wakes with a start."]
    assert W.told(npc_row, None)[0] == ["Vince wakes up."]


def test_a_wake_is_undone(tmp_path):
    chron = tavern_at_night(tmp_path, with_people(barman="asleep"))
    chron.peace_do(W.WAKE, preset="barman", how=W.WOKEN_BY_TALK, fight_seq=3)
    assert chron.entries[-1]["op"] == W.WAKE
    assert chron.take_back([W.WAKE]) and chron.entries[-1]["op"] == W.ENTER


def test_an_npc_asleep_at_home(tmp_path):
    chron = at_the_npc_tavern(tmp_path, [VINCE | {"night": "asleep"}])
    fix(chron, clock=31)
    enter_tavern(chron)
    session, refs = tavern_state(tmp_path, chron)
    vince = session.state.fighters[refs["vince"]]
    assert vince["asleep"] is True and "prone" in vince["conditions"]


def test_an_npc_gone_home_is_no_fate(tmp_path):
    chron = at_the_npc_tavern(tmp_path, [VINCE | {"night": "absent"}])
    fix(chron, clock=31)
    enter_tavern(chron)
    session, refs = tavern_state(tmp_path, chron)
    assert "vince" not in refs
    statuses = {n: chron.fresh(n) for n in chron.state["current"]["fighters"]}
    here = chron.npcs_here(refs)
    chron.peace_do(
        W.LEAVE_PLACE,
        statuses=statuses,
        facts=PC.facts(session.state, NP.without(refs, here), [], chron.living()),
        npcs=chron.npc_facts(session.state, refs, [], chron.living()),
    )
    assert NP.fate(chron.state, "vince") is None


# =========================================================================== the scenario's presets


def test_a_bad_value(tmp_path):
    sc = copy.deepcopy(TAVERN)
    sc["fighters"][0]["night"] = "drunk"
    path = write(tmp_path / "scenarios" / "tavern.json", sc)
    errors, _ = B.lint_scenario(sc, path)
    assert "presets: barman: night must be present, absent or asleep" in errors


def test_ignored_in_a_straight_fight(tmp_path):
    from fights import fight as F  # noqa: PLC0415  the scenario setup is the fight screen's

    path = write(tmp_path / "scenarios" / "tavern.json", with_people(regular="absent", barman="asleep"))
    sc = R.load_scenario(str(path))
    session = R.open_fight(tmp_path / "fight")
    _, _, _, _, _, _, _, _, refs = PF_SETUP.scenario_setup(session, sc, [], tmp_path / "fight", R.load_map(sc["map_path"]))
    assert "regular" in refs
    assert not session.state.fighters[refs["barman"]].get("asleep")


# =========================================================================== fights in the dark


def test_a_night_in_the_alley(tmp_path):
    chron = at_the_tavern(tmp_path, world=tavern_world(tmp_path))
    fix(chron, at={"map": "town", "cell": [3, 2]}, clock=3)
    assert chron.do({"op": W.ENTER, "entry": "bar_door", "fighters": chron.living()}) is None
    assert chron.state["current"]["night"] is True
    assert chron.open_place()["dark"] is True


def test_a_day_in_the_alley(tmp_path):
    chron = at_the_tavern(tmp_path, world=tavern_world(tmp_path))
    fix(chron, at={"map": "town", "cell": [3, 2]}, clock=4)
    assert chron.do({"op": W.ENTER, "entry": "bar_door", "fighters": chron.living()}) is None
    assert "night" not in chron.state["current"] and chron.open_place()["dark"] is False


def test_ambushed_in_camp(tmp_path):
    rec = W.load_world(world_with(tmp_path, town("3")))
    chron = W.Chronicle.start(tmp_path / "run", rec, [C.entry(ZOIE, paths.DATA)], seed=1)
    fix(chron, at={"map": "town", "cell": [1, 8]}, clock=4)  # a sleep by day still counts as the night
    assert do(chron, {"op": W.SLEEP}, {"encounter": 1, "encounter_pick": 1, "camp_cell": [1]}) is None
    assert chron.is_encounter() and chron.state["current"]["night"] is True
    assert chron.open_encounter()["dark"] is True


def test_a_long_turn_is_never_dark(tmp_path):
    region = json.loads((paths.DATA / "maps" / "ashford_region.json").read_text(encoding="utf-8"))
    region["risk"] = ["".join("9" if g != "#" else "." for g in row) for row in region["rows"]]
    region["encounters"] = [{"scenario": AMBUSH}]
    rec = W.load_world(world_with(tmp_path, region_map=region))
    chron = W.Chronicle.start(tmp_path / "run", rec, [C.entry(ZOIE, paths.DATA)], seed=1)
    fix(chron, clock=5)
    rolls = {"encounter": 1, "encounter_pick": 1, "camp_cell": [1]}
    assert do(chron, {"op": W.MOVE, "to": [6, 6]}, rolls) is None
    assert chron.is_encounter() and "night" not in chron.state["current"]
    assert chron.open_encounter()["dark"] is False


def test_a_night_only_action(make_char):
    prowl = action(id="prowl", requires={"env_tag": R.DARK})
    errors, _ = B.lint(prowl, [], scope="common")
    assert errors == []
    _, scene = B.asked_tags([prowl])
    assert scene == {"dark"} and R.DARK in V.SCENE_TAGS
    a, b = make_char("A"), make_char("B")
    R.set_range_scene(a, b, "striking")

    def why(env: set) -> str | None:
        return R.why_not(a.session.state, R.Command(actor=a, action=prowl, target=b, others=[a, b], env=env))

    assert why(set()) == "scene has no 'dark' (pass --env)"
    assert why({"dark"}) is None


# =========================================================================== shops' hours


def test_closed_for_the_night(tmp_path):
    chron = at_the_npc_tavern(tmp_path)
    fix(chron, clock=31)
    enter_tavern(chron)
    session, refs = tavern_state(tmp_path, chron)
    vince = NP.by_id(chron.world)["vince"]
    assert NP.shop_closed(vince, chron.state["clock"]) == "Vince has shut up shop for the night."
    t = talk(chron, session, refs)
    reasons = dict((c["text"], why) for c, why in t.choices())
    assert reasons["What's for sale?"] == "Vince has shut up shop for the night."
    assert reasons["Nothing."] is None  # talking works


def test_open_by_day(tmp_path):
    chron = at_the_npc_tavern(tmp_path)
    enter_tavern(chron)
    session, refs = tavern_state(tmp_path, chron)
    assert NP.shop_closed(NP.by_id(chron.world)["vince"], chron.state["clock"]) is None
    assert dict((c["text"], why) for c, why in talk(chron, session, refs).choices())["What's for sale?"] is None


def test_open_all_hours():
    vince = copy.deepcopy(VINCE)
    vince["shop"]["hours"] = "always"
    assert NP.shop_closed(vince, 31) is None and NP.shop_closed(vince, 30) is None


def test_a_night_market():
    vince = copy.deepcopy(VINCE)
    vince["shop"]["hours"] = "night"
    assert NP.shop_closed(vince, 30) == "Vince has shut up shop for the day."
    assert NP.shop_closed(vince, 31) is None


def test_hours_in_the_world_file(tmp_path):
    from tavern import npc_world  # noqa: PLC0415

    bad = copy.deepcopy(VINCE)
    bad["shop"]["hours"] = "dawn"
    path = npc_world(tmp_path, [bad])
    errors, _ = B.world_lint(json.loads(path.read_text(encoding="utf-8")), path)
    assert any("hours" in e for e in errors)


def test_no_shop_never_closes():
    assert NP.shop_closed({"name": "Dez"}, 31) is None
    assert DL.Sides.__dataclass_fields__["closed"].default is None


# =========================================================================== roaming groups at night


def test_wolves_notice_less_at_night(tmp_path):
    wolves = one(sight=4, chase=True)
    chron = county_start(tmp_path, county(wolves))
    groups = copy.deepcopy(chron.state["groups"])
    groups["county"]["wolves"]["cell"] = [12, 4]
    fix(chron, at={"map": "county", "cell": [8, 6]}, groups=groups, clock=5)
    assert do(chron, {"op": W.WAIT}, {"roam": 1}) is None  # four away: unseen at night (sight 2), it wanders
    assert "roam" in [r[0] for r in chron.entries[-1]["rolls"]]
    fix(chron, groups=groups, clock=6)
    assert do(chron, {"op": W.WAIT}) is None  # by day it sees the party and chases (no roll)
    assert "roam" not in [r[0] for r in chron.entries[-1]["rolls"]]


def test_a_token_in_the_dark(tmp_path):
    chron = county_start(tmp_path, county())
    groups = copy.deepcopy(chron.state["groups"])
    groups["county"]["wolves"]["cell"], groups["county"]["wolves_2"]["cell"] = [10, 2], [11, 2]
    fix(chron, at={"map": "county", "cell": [9, 2]}, groups=groups, clock=5)
    assert set(W.visible_tokens(chron.state, chron.world)) == {"wolves"}
    fix(chron, clock=6)
    assert set(W.visible_tokens(chron.state, chron.world)) == {"wolves", "wolves_2"}


def test_notice_halved():
    assert [RM.notice(s, dark=True) for s in (1, 2, 3, 4)] == [1, 1, 1, 2]
    assert RM.notice(3, dark=False) == 3
