"""Peaceful places, from the peace-mode, worlds, chronicles and scenarios specs' scenarios.

The world is tests/tavern.py's: the fixtures' Ashford with the peaceful tavern (a passive barman with a greeting, a
defensive bouncer, a trigger zone behind the counter). A visit's entries are written as the fight screen writes them
(`Chronicle.peace_do()`, `record_place()`); the place's facts come from a fight state (`peace.facts()`) and set up the
next visit (`Chronicle.open_place()`). What needs the screen (moving, talking, picking a fight, the calm) is in
tests/test_peace_screens.py."""

from __future__ import annotations

import copy
import json

from fights.present.fight import setup as PF_SETUP
from fights.engine import balance as B
from fights.engine import peace as PC
from fights.engine import resolve as R
from fights.engine import world as W
from tavern import TAVERN, at_the_tavern, enter_tavern, tavern_world, world_data, write


def lint_world(tmp_path, **place) -> tuple[list[str], list[str]]:
    path = tavern_world(tmp_path, **place)
    return B.world_lint(json.loads(path.read_text(encoding="utf-8")), path)


def visit_and_leave(chron: W.Chronicle, facts: dict | None = None) -> None:
    """A visit that ends at the door, leaving `facts` (default: nothing remembered)."""
    enter_tavern(chron)
    statuses = {n: chron.fresh(n) for n in chron.state["current"]["fighters"]}
    chron.peace_do(W.LEAVE_PLACE, statuses=statuses, facts=facts or PC.empty_facts())


# =========================================================================== worlds and scenarios: the lint


def test_no_way_out(tmp_path):
    sc = copy.deepcopy(TAVERN) | {"map": "soft_mat.json", "triggers": []}
    sc["fighters"][0]["at"], sc["fighters"][1]["at"] = [7, 1], [7, 4]
    sc["objects"] = []
    sc["slots"] = [{"label": "First in", "side": "players", "zone": [1, 1, 2, 4]}]
    path = tavern_world(tmp_path, scenario=sc)
    errors, _ = B.world_lint(json.loads(path.read_text(encoding="utf-8")), path)
    assert "places: tavern: a peaceful place needs an exit to leave by" in errors


def test_once_means_nothing_here(tmp_path):
    errors, warnings = lint_world(tmp_path, once=True)
    assert errors == []
    assert "places: tavern: a peaceful place is never done: once means nothing here" in warnings


def test_a_greeting_with_a_bad_choice(tmp_path):
    sc = copy.deepcopy(TAVERN)
    sc["fighters"][1]["greeting"]["choices"].append({"text": "Shall we dance?", "then": "dance"})
    errors, _ = B.lint_scenario(sc, write(tmp_path / "scenarios" / "tavern.json", sc))
    assert errors == [
        "fighters: bouncer: greeting: choice 3 ('Shall we dance?') has then 'dance': it must be end, leave or fight"
    ]


def test_greetings_and_triggers_are_checked(tmp_path):
    sc = copy.deepcopy(TAVERN)
    sc["fighters"][0]["greeting"] = {"text": " "}
    sc["triggers"] = [[2, 7, 3, 7], {"zone": [40, 40, 41, 41], "text": "x"}]
    errors, _ = B.lint_scenario(sc, write(tmp_path / "scenarios" / "tavern.json", sc))
    assert "fighters: barman: greeting has no text" in errors
    assert "triggers: 1: the zone covers the slot 'First in': the party would start a fight there" in errors
    assert any(e.startswith("triggers: 2: zone 40,40 to 41,41 is outside the map") for e in errors)


def test_the_shipped_shape_lints_clean(tmp_path):
    errors, warnings = lint_world(tmp_path)
    assert errors == [] and warnings == []


# =========================================================================== the chronicle


def test_walking_into_the_bar_writes_the_whole_party(tmp_path):
    chron = at_the_tavern(tmp_path)
    enter_tavern(chron)
    last = chron.entries[-1]
    assert last["op"] == W.ENTER and last["fighters"] == ["aida_grassi", "zoie_ross"]
    m = chron.open_place()
    assert m["peace"] and m["grudge"] is None and m["names"] == ["aida_grassi", "zoie_ross"]
    assert [s["label"] for s in m["scenario"]["slots"]] == ["First in", "Second in"]


def test_a_quiet_visit(tmp_path):
    chron = at_the_tavern(tmp_path)
    before = len(chron.entries)
    visit_and_leave(chron)
    assert [e["op"] for e in chron.entries[before:]] == [W.ENTER, W.LEAVE_PLACE]
    assert chron.state["current"] is None and chron.state["at"] == {"map": "town", "cell": [8, 3]}
    assert "tavern" not in chron.state["done"]
    assert chron.why_not({"op": W.ENTER, "entry": "tavern_door"}) is None


def test_once_is_ignored(tmp_path):
    chron = at_the_tavern(tmp_path, world=tavern_world(tmp_path, once=True))
    enter_tavern(chron)
    chron.record_place({"side": "players", "result": "win", "text": "x"}, {}, {}, facts=PC.empty_facts())
    assert "tavern" not in chron.state["done"]
    assert chron.why_not({"op": W.ENTER, "entry": "tavern_door"}) is None


def test_the_door_is_shut_behind_them(tmp_path):
    chron = at_the_tavern(tmp_path)
    visit_and_leave(chron)
    assert chron.undo() == "the place is recorded: it can't be taken back"


def test_a_calm_and_a_brawl_cant_be_taken_back_on_the_world_screen(tmp_path):
    chron = at_the_tavern(tmp_path)
    enter_tavern(chron)
    chron.peace_do(W.BRAWL, how=PC.ATTACK, fighter="aida_grassi", who="Aida Grassi")
    assert chron.undo() == PC.BEGUN
    chron.peace_do(W.CALM, facts=PC.empty_facts())
    assert chron.undo() == W.RECORDED


def test_a_talk_and_a_take_are_taken_back(tmp_path):
    chron = at_the_tavern(tmp_path)
    enter_tavern(chron)
    chron.peace_do(W.TAKE, fighter="aida_grassi", who="Aida Grassi", object="beer bottle", fight_seq=9)
    assert chron.take_back((W.TAKE, W.TALK)) and chron.entries[-1]["op"] == W.ENTER


def test_a_peace_entry_needs_a_peaceful_place(tmp_path):
    chron = at_the_tavern(tmp_path)
    assert chron.why_not({"op": W.TALK}) == "no peaceful place is in progress"


def test_a_night_at_the_tavern(tmp_path):
    chron = at_the_tavern(tmp_path)
    start = len(chron.entries)
    enter_tavern(chron)
    chron.peace_do(W.TALK, fighter="aida_grassi", who="Aida Grassi", preset="barman", choice=0)
    chron.peace_do(W.BRAWL, how=PC.ATTACK, fighter="aida_grassi", who="Aida Grassi")
    chron.peace_do(W.CALM, facts=PC.empty_facts())
    chron.peace_do(W.LEAVE_PLACE, statuses={}, facts=PC.empty_facts())
    words = W.narration(chron.entries[start:])
    assert words == [
        "The party walks into the Tavern.",
        "Aida Grassi talks to the barman.",
        "A fight breaks out in the Tavern.",
        "Things calm down in the Tavern.",
        "The party leaves the Tavern.",
    ]
    assert not any(ch.isdigit() for w in words for ch in w) and not any("turn" in w.lower() for w in words)


def test_the_other_words(tmp_path):
    take = {"op": W.TAKE, "name": "The Tavern", "fighter": "zoie_ross", "who": "Zoie Ross", "object": "beer bottle"}
    grudge = {"op": W.BRAWL, "name": "The Tavern", "how": PC.GRUDGE, "preset": "bouncer"}
    assert W.narration([take, grudge]) == [
        "Zoie Ross picks up beer bottle.",
        "The bouncer remembers the party: a fight breaks out at once.",
    ]


# =========================================================================== the place's facts


def tavern_state(tmp_path, chron: W.Chronicle):
    """The tavern's fight set up as the screen sets it up (its session's state, the scenario's refs)."""
    from fights import fight as F  # noqa: PLC0415  the scenario setup is the fight screen's

    m = chron.open_place()
    grid = R.load_map(m["scenario"]["map_path"])
    _, _, _, _, _, _, _, _, refs = PF_SETUP.scenario_setup(m["session"], m["scenario"], m["files"], m["folder"], grid)
    return m["session"], refs


def test_what_a_fight_leaves(tmp_path):
    chron = at_the_tavern(tmp_path)
    enter_tavern(chron)
    session, refs = tavern_state(tmp_path, chron)
    session.edit(refs["bouncer"])["provoked_by"] = ["aida_grassi"]
    session.edit(refs["barman"])["hp"] = -100
    facts = PC.facts(session.state, refs, [], ["aida_grassi", "zoie_ross"])
    assert facts["dead"] == ["barman"] and facts["hostile"] == ["bouncer"] and facts["gone"] == []
    assert facts["ground"] == [{"name": "beer bottle", **facts["ground"][0], "at": [6, 7]}]
    again = PC.facts(session.state, refs, [refs["bouncer"]], [], facts)
    assert again["hostile"] == [] and again["gone"] == ["bouncer"]  # fled: gone for good, no longer a grudge


def test_the_bouncer_holds_a_grudge(tmp_path):
    chron = at_the_tavern(tmp_path)
    visit_and_leave(chron, PC.empty_facts() | {"hostile": ["bouncer"]})
    enter_tavern(chron)
    m = chron.open_place()
    bouncer = next(f for f in m["scenario"]["fighters"] if f["id"] == "bouncer")
    assert bouncer["attitude"] == "aggressive" and bouncer["at"] == [10, 14]
    assert m["grudge"] == "bouncer"


def test_the_barman_ran(tmp_path):
    chron = at_the_tavern(tmp_path)
    visit_and_leave(chron, PC.empty_facts() | {"gone": ["barman"]})
    enter_tavern(chron)
    m = chron.open_place()
    assert [f["id"] for f in m["scenario"]["fighters"]] == ["bouncer"] and m["grudge"] is None


def test_a_bottle_on_the_floor(tmp_path):
    chron = at_the_tavern(tmp_path)
    enter_tavern(chron)
    session, refs = tavern_state(tmp_path, chron)
    ground = [dict(o) for o in session.state.ground]
    ground[0]["at"] = (4, 3)
    session.set_ground(ground)
    statuses = {n: chron.fresh(n) for n in chron.state["current"]["fighters"]}
    chron.peace_do(W.LEAVE_PLACE, statuses=statuses, facts=PC.facts(session.state, refs, [], chron.living()))
    enter_tavern(chron)
    m = chron.open_place()
    assert m["scenario"]["objects"] == []
    assert [(o["name"], tuple(o["at"])) for o in m["ground"]] == [("beer bottle", (4, 3))]


def test_the_tavern_was_deleted(tmp_path):
    chron = at_the_tavern(tmp_path)
    visit_and_leave(chron, PC.empty_facts() | {"dead": ["barman"]})
    assert chron.state["places"]["tavern"]["dead"] == ["barman"]
    data = world_data()
    data["maps"][1]["entries"] = [e for e in data["maps"][1]["entries"] if e["id"] != "tavern_door"]
    data["places"] = [p for p in data["places"] if p["id"] != "tavern"]
    write(tmp_path / "worlds" / "ashford.json", data)
    again = W.Chronicle.load(chron.folder)
    assert "the place 'tavern' is gone: what it remembered is dropped" in again.warnings
    assert again.state["places"] == {}
    assert W.Chronicle.load(chron.folder).warnings == []  # the next load is quiet


def test_a_preset_gone_from_the_scenario_and_a_floor_on_another_map(tmp_path):
    chron = at_the_tavern(tmp_path)
    visit_and_leave(
        chron,
        {"dead": ["cook"], "gone": [], "hostile": ["bouncer"], "ground": [], "map": str(tmp_path / "elsewhere.json")},
    )
    again = W.Chronicle.load(chron.folder)
    assert "tavern: no preset 'cook' in its scenario any more: forgotten" in again.warnings
    assert "tavern: its scenario is on another map now: the floor it remembered is dropped" in again.warnings
    facts = again.state["places"]["tavern"]
    assert facts["dead"] == [] and facts["hostile"] == ["bouncer"] and facts["ground"] is None


def test_an_old_chronicle_has_no_places(tmp_path):
    chron = at_the_tavern(tmp_path)
    state = copy.deepcopy(chron.state)
    state.pop("places")
    assert W.reconcile(state, chron.world)[1] == []


# =========================================================================== encounters stay fights


def test_an_ambush_with_a_greeting(tmp_path):
    chron = at_the_tavern(tmp_path)
    enc = {
        "scenario": str(tmp_path / "worlds" / "tavern.json"),
        "scenario_name": "Tavern",
        "area": None,
        "when": "night",
        "side": "players",
        "cells": {"aida_grassi": [2, 7], "zoie_ross": [3, 7]},
    }
    state = W.apply(chron.state, chron.world, {"op": W.SLEEP, "encounter": enc})
    assert state["current"]["kind"] == W.ENCOUNTER and "peace" not in state["current"]


# =========================================================================== the rules of peace


def test_not_through_a_wall():
    grid = R.grid_of(
        {
            "name": "Closet",
            "rows": ["#######", "#..#..#", "#..#..#", "#######"],
            "legend": {
                "#": {"name": "the wall", "tags": ["wall"], "blocks": True},
                ".": {"name": "the floor", "tags": []},
            },
        }
    )
    sheet = {"_id": "a", "name": "A", "stats": dict.fromkeys(R.STATS, 3)}
    a = R.Fighter.stub(sheet, {"hp": 10, "max_hp": 10, "stamina": 5, "conditions": {}, "position": [1, 1]})
    assert PC.move_problem(a, (4, 1), [a], grid) == PC.NO_WAY
    assert PC.move_problem(a, (2, 2), [a], grid) is None


def test_the_endings():
    def who(i: str, side: str, att: str | None = None, hp: int = 10) -> dict:
        sheet = {"_id": i, "name": i, "side": side, "stats": dict.fromkeys(R.STATS, 3)} | (
            {"attitude": att} if att else {}
        )
        return R.Fighter.stub(sheet, {"hp": hp, "max_hp": 10, "stamina": 5, "conditions": {}, "position": [1, 1]})

    aida, barman, bouncer = who("aida", "players"), who("barman", "tavern"), who("bouncer", "tavern")
    attitudes = {"barman": "passive", "bouncer": "defensive"}
    assert not PC.calm([aida, barman, bouncer], ["aida"], "players", None, attitudes)
    down = who("bouncer", "tavern", hp=0)
    assert PC.calm([aida, barman, down], ["aida"], "players", None, attitudes)
    assert not PC.lost([aida, barman], ["aida"]) and PC.lost([who("aida", "players", hp=0), barman], ["aida"])


def test_what_peace_offers():
    pool = R.all_actions({"_id": "x", "name": "X", "stats": dict.fromkeys(R.STATS, 3), "actions": []})
    offered = {a["id"] for a in pool if PC.peaceful(a)}
    assert {"pick_up", "use_item_on", "patch_up", "help"} <= offered
    assert "jab" not in offered and "catch_breath" not in offered
