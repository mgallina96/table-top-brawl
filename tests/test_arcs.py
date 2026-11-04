"""Arcs without Textual, from the arcs, campaigns, chronicles and dialogue specs' scenarios (the arcs change).

The world is tests/arcs_world.py's town with its Night Shift arc; a chronicle lives in tmp_path. A step is played by
an `enter` and record_place() with the statuses the fight screen would hand over; the clock and the arcs' state are
set by the DM's reconcile where a scenario starts from them. The screens are in tests/test_arcs_screens.py.
"""

from __future__ import annotations

import copy
import json
import re

import pytest

from arcs_world import (
    ARC,
    LOSS,
    NIGHT_SHIFT,
    WIN,
    WORK,
    arc_world,
    chronicle,
    dm,
    enter,
    pending,
    play,
    stand,
    statuses,
    world_data,
)
from fights.engine import arcs as AR
from fights.engine import balance as B
from fights.engine import campaign as C
from fights.engine import dialogue as DL
from fights.engine import paths
from fights.engine import world as W
from tavern import write

ARCS = "night_shift"


def arc_state(chron: W.Chronicle, aid: str = ARCS) -> dict:
    return chron.state["arcs"][aid]


def lint(tmp_path, data: dict, campaign: dict | None = None) -> tuple[list[str], list[str]]:
    path = arc_world(tmp_path, data, campaign)
    return B.world_lint(json.loads(path.read_text(encoding="utf-8")), path)


# =========================================================================== arc records and their checks


def test_night_shift_in_harbor_county(tmp_path):
    """Scenario: Night Shift in Harbor County (on the test town; the shipped world loads in test_shipped_data)."""
    world = W.load_world(arc_world(tmp_path))
    assert [a["id"] for a in world["arcs"]] == [ARCS]
    arc = world["arcs"][0]
    assert arc["name"] == "Night Shift" and arc["places"]["mezzanine"] == "the_warehouse"
    found = C.find_campaign("Night Shift", tmp_path / "worlds")
    assert found is not None and C.load_campaign(found)["start"] == "alley"


def test_a_step_with_nowhere_to_happen(tmp_path):
    arc = copy.deepcopy(ARC)
    del arc["places"]["mezzanine"]
    errors, _ = lint(tmp_path, world_data(arcs=[arc]))
    assert "arcs: night_shift: step 'mezzanine' has no place" in errors


def test_the_arc_checks(tmp_path):
    arc = copy.deepcopy(ARC) | {"start": {"enter": "nowhere"}}
    arc["places"]["cellar"] = "the_anchor"
    arc["places"]["park"] = "the_moon"
    other = {"id": "town", "campaign": "no such campaign", "places": {}}
    errors, _ = lint(tmp_path, world_data(arcs=[arc, other]))
    assert "arcs: night_shift: start: unknown place 'nowhere'" in errors
    assert "arcs: night_shift: places: 'cellar' is no step of Night Shift" in errors
    assert "arcs: night_shift: step 'park': unknown place 'the_moon'" in errors
    assert "arcs: town: no campaign 'no such campaign'" in errors
    assert "id 'town' is used twice (maps, entries and places share their ids)" in errors


def test_a_campaign_with_errors_is_refused(tmp_path):
    broken = copy.deepcopy(NIGHT_SHIFT)
    broken["steps"][0]["next"] = [{"result": "win", "go": "nowhere"}]
    errors, _ = lint(tmp_path, world_data(), broken)
    assert any(
        e.startswith("arcs: night_shift: night_shift.json: steps: alley: next goes to unknown step") for e in errors
    )


def test_two_stories_in_one_bar(tmp_path):
    dock = {
        "id": "dock_war",
        "campaign": "night_shift.json",
        "places": {"alley": "the_anchor", "park": "the_park", "mezzanine": "the_lantern"},
    }
    lantern = copy.deepcopy(ARC)
    lantern["places"]["mezzanine"] = "the_lantern"
    _, warnings = lint(tmp_path, world_data(arcs=[lantern, dock]))
    assert "arcs: the_lantern hosts steps of night_shift and dock_war" in warnings


def test_a_world_flag_with_a_dot(tmp_path):
    data = world_data(vince_choices=[{"text": "Psst", "effects": [{"effect": "set_flag", "flag": "odd.flag"}]}])
    _, warnings = lint(tmp_path, data)
    assert any(w.startswith("flag 'odd.flag': only an arc's flags have a dot") for w in warnings)


def test_start_arc_on_an_unknown_arc(tmp_path):
    data = world_data(vince_choices=[{"text": "Work?", "effects": [{"effect": "start_arc", "arc": "dock_war"}]}])
    errors, _ = lint(tmp_path, data)
    assert "npcs: vince: dialogue: choice 'Work?': unknown arc 'dock_war'" in errors


# =========================================================================== deadlines in a campaign file


def test_standalone_as_before(tmp_path):
    arc_world(tmp_path)
    record = C.load_campaign(tmp_path / "worlds" / "night_shift.json")
    park = next(st for st in record["steps"] if st["id"] == "park")
    assert park["deadline"] == 2
    assert C.next_go(park["next"], "lose", []) == "mauled"
    assert C.next_go(park["next"], "win", []) == "mezzanine"
    state = C.CampaignState(tmp_path / "camp", record)
    state.add_fighter(C.entry({"sheet": "fighters/aida_grassi.json"}, paths.DATA))
    state.next = "park"
    state.open_step([state.party[0]])
    state.record_step(LOSS | {"side": "pack"}, {state.party[0]: state.fresh(state.party[0])}, {})
    assert state.ending == "mauled"


def test_a_deadline_with_nowhere_to_go(tmp_path):
    camp = copy.deepcopy(NIGHT_SHIFT)
    park = camp["steps"][1]
    park["deadline"] = 1
    park["next"] = [o for o in park["next"] if o.get("result") != "late"]
    camp["steps"][2]["next"].insert(0, {"result": "late", "go": "dawn"})
    _, warnings = B.campaign_lint(camp, write(tmp_path / "worlds" / "c.json", camp))
    assert "steps: park: late goes to the built-in too_late" in warnings
    assert "steps: mezzanine: a late option without a deadline is never taken" in warnings


# =========================================================================== starting an arc


def test_from_the_beginning(tmp_path):
    chron = chronicle(tmp_path, arc_world(tmp_path, world_data(arcs=[ARC | {"start": "begin"}])))
    assert AR.pending_at(chron.state, chron.world, "back_alley") == (ARCS, "alley")
    assert arc_state(chron)["since"] == 0


def test_walking_in_on_it(tmp_path):
    chron = chronicle(tmp_path, arc_world(tmp_path, world_data(arcs=[ARC | {"start": {"enter": "back_alley"}}])))
    assert ARCS not in chron.state["arcs"]
    assert enter(chron, "back_alley") is None
    row = chron.entries[-1]
    assert [r["arc"] for r in row["started"]] == [ARCS] and row["arc"] == ARCS and row["step"] == "alley"
    cur = chron.state["current"]
    assert cur["arc"] == ARCS and cur["step"] == "alley" and cur["scenario"].endswith("alley_boss.json")


def test_a_flag_starts_an_arc(tmp_path):
    chron = chronicle(tmp_path, arc_world(tmp_path, world_data(arcs=[ARC | {"start": {"flag": "heard_about_alley"}}])))
    dm(chron, flags=["heard_about_alley"])
    assert [r["arc"] for r in chron.entries[-1]["started"]] == [ARCS]
    assert AR.pending_at(chron.state, chron.world, "back_alley") == (ARCS, "alley")


# =========================================================================== a pending step replaces its place


def begun(tmp_path) -> W.Chronicle:
    """A chronicle whose night_shift began with it (the alley pending at the back alley)."""
    return chronicle(tmp_path, arc_world(tmp_path, world_data(arcs=[ARC | {"start": "begin"}])))


def test_the_alley_tonight(tmp_path):
    chron = begun(tmp_path)
    assert enter(chron, "back_alley") is None
    opened = chron.open_place()
    assert opened["scenario"]["name"] == "Dogs and their Boss"
    assert chron.record_place(WIN, statuses(chron), {"boss": "dead"}) == "win"
    assert "back_alley" not in chron.state["done"]
    h = chron.state["history"][-1]
    assert h["arc"] == ARCS and h["text"] == "The dogs scatter."
    assert enter(chron, "back_alley") is None  # nothing pending now: the place itself
    assert "arc" not in chron.state["current"]


def test_a_done_place_still_plays_its_step(tmp_path):
    chron = chronicle(tmp_path, arc_world(tmp_path, world_data(arcs=[ARC | {"start": "begin"}])))
    dm(chron, done=["back_alley"])
    stand(chron, (5, 5))
    assert chron.why_not({"op": W.ENTER, "entry": "back_alley_door"}) is None
    assert enter(chron, "back_alley") is None and chron.state["current"]["arc"] == ARCS


def test_a_brawl_at_the_lantern(tmp_path):
    arc = copy.deepcopy(ARC) | {"start": "begin"}
    arc["places"]["alley"] = "the_lantern"
    chron = chronicle(tmp_path, arc_world(tmp_path, world_data(arcs=[arc])))
    stand(chron, (8, 3))
    ahead = chron.fight_at("the_lantern")
    assert ahead["arc"] == ARCS and ahead["peace"] is False and ahead["scenario"].endswith("alley_boss.json")
    assert chron.do({"op": W.ENTER, "entry": "the_lantern_door", "fighters": chron.living(), "peace": True}) is None
    cur = chron.state["current"]
    assert cur["arc"] == ARCS and not cur.get("peace")
    opened = chron.open_place()
    assert opened["peace"] is False and opened["scenario"]["name"] == "Dogs and their Boss"


# =========================================================================== steps advance the arc


def test_sparing_the_boss(tmp_path):
    chron = begun(tmp_path)
    play(chron, "back_alley", WIN, {"boss": "alive"})
    assert "night_shift.boss_spared" in chron.state["flags"]
    assert AR.pending_at(chron.state, chron.world, "the_park") == (ARCS, "park")
    row = chron.entries[-1]
    assert row["arc"] == ARCS and row["step"] == "alley" and row["go"] == "park"


def test_an_ending(tmp_path):
    chron = begun(tmp_path)
    play(chron, "back_alley", WIN, {"boss": "dead"})
    st = arc_state(chron)
    assert st["ending"] == "dawn" and st["text"] == "The sky goes grey over the east side."
    assert AR.pending_places(chron.state, chron.world) == {}
    assert "Night Shift is over. The sky goes grey over the east side." in W.narration(chron.entries)


def test_joins_past_six_are_skipped(tmp_path):
    camp = copy.deepcopy(NIGHT_SHIFT)
    camp["steps"][0]["joins"] = [{"creature": "wolf"}] * 6
    chron = chronicle(tmp_path, arc_world(tmp_path, world_data(arcs=[ARC | {"start": "begin"}]), camp))
    play(chron, "back_alley", WIN, {"boss": "dead"})
    assert len(chron.state["party"]) == 6
    assert chron.entries[-1]["skipped"] == ["Wolf"]
    assert arc_state(chron)["history"][-1]["note"] == "the party is full: Wolf doesn't join"


# =========================================================================== deadlines


def park_pending_at_four(tmp_path) -> W.Chronicle:
    chron = chronicle(tmp_path)
    dm(chron, clock=4, arcs=pending(since=4))
    return chron


def test_two_days_to_reach_the_park(tmp_path):
    chron = park_pending_at_four(tmp_path)
    for _ in range(3):
        assert chron.do({"op": W.WAIT}) is None
        assert "late" not in chron.entries[-1]
    assert chron.do({"op": W.WAIT}) is None
    assert chron.state["clock"] == 8
    row = chron.entries[-1]
    assert row["late"][0]["arc"] == ARCS and row["late"][0]["go"] == "too_late_park"
    st = arc_state(chron)
    assert st["ending"] == "too_late_park" and st["history"][-1]["result"] == "late"


def test_just_in_time(tmp_path):
    chron = park_pending_at_four(tmp_path)
    for _ in range(3):
        chron.do({"op": W.WAIT})
    assert chron.state["clock"] == 7
    assert enter(chron, "the_park") is None
    dm(chron, clock=9)  # the fight lasted past the deadline
    assert "late" not in chron.entries[-1]
    chron.record_place(WIN | {"side": "players"}, statuses(chron), {})
    assert arc_state(chron)["step"] == "mezzanine" and arc_state(chron)["history"][-1]["result"] == "win"


def test_taking_back_the_wait(tmp_path):
    chron = park_pending_at_four(tmp_path)
    for _ in range(4):
        chron.do({"op": W.WAIT})
    assert arc_state(chron)["ending"] == "too_late_park"
    assert chron.undo() is None
    st = arc_state(chron)
    assert st["step"] == "park" and st["since"] == 4 and st["ending"] is None


def test_too_late(tmp_path):
    chron = park_pending_at_four(tmp_path)
    for _ in range(4):
        chron.do({"op": W.WAIT})
    words = W.narration(chron.entries)
    late = [w for w in words if w.startswith("Too late:")]
    assert late == ["Too late: Across the park to the north gate, before the wolves have their fill."]
    assert not re.search(r"\d", late[0]) and "turn" not in late[0].lower()


def test_late_without_a_late_option(tmp_path):
    camp = copy.deepcopy(NIGHT_SHIFT)
    camp["steps"][1]["next"] = [o for o in camp["steps"][1]["next"] if o.get("result") != "late"]
    chron = chronicle(tmp_path, arc_world(tmp_path, campaign=camp))
    dm(chron, clock=4, arcs=pending(since=4))
    for _ in range(4):
        chron.do({"op": W.WAIT})
    assert arc_state(chron)["ending"] == "too_late" and arc_state(chron)["text"] == "Too late."


# =========================================================================== arc flags


def test_reading_a_world_flag(tmp_path):
    camp = copy.deepcopy(NIGHT_SHIFT)
    camp["steps"][0]["next"].insert(0, {"result": "lose", "flags": ["world.heard_about_alley"], "go": "park"})
    chron = chronicle(tmp_path, arc_world(tmp_path, world_data(arcs=[ARC | {"start": "begin"}]), camp))
    dm(chron, flags=["heard_about_alley"])
    play(chron, "back_alley", LOSS)
    assert arc_state(chron)["step"] == "park"
    assert AR.view(ARCS, ["heard_about_alley", "night_shift.boss_spared", "dock_war.x"]) == {
        "world.heard_about_alley",
        "boss_spared",
        "dock_war.x",
    }
    assert AR.full_name(ARCS, "boss_spared") == "night_shift.boss_spared"
    assert AR.full_name(ARCS, "world.x") == "x" and AR.full_name(ARCS, "dock_war.x") == "dock_war.x"


# =========================================================================== arcs survive an edited world


def test_the_park_was_deleted(tmp_path):
    chron = park_pending_at_four(tmp_path)
    camp = copy.deepcopy(NIGHT_SHIFT)
    camp["steps"] = [st for st in camp["steps"] if st["id"] != "park"]
    camp["steps"][0]["next"][0]["go"] = "mezzanine"
    arc = copy.deepcopy(ARC)
    del arc["places"]["park"]
    arc_world(tmp_path, world_data(arcs=[arc]), camp)
    again = W.Chronicle.load(tmp_path / "run")
    assert "arcs: night_shift: step 'park' no longer exists: stalled" in again.warnings
    assert arc_state(again)["stalled"] is True
    assert AR.pending_places(again.state, again.world) == {}


def test_back_again(tmp_path):
    test_the_park_was_deleted(tmp_path)
    chron = W.Chronicle.load(tmp_path / "run")
    dm(chron, clock=12)
    arc_world(tmp_path)
    again = W.Chronicle.load(tmp_path / "run")
    st = arc_state(again)
    assert st["stalled"] is False and st["since"] == 12 and st["step"] == "park"
    assert AR.pending_at(again.state, again.world, "the_park") == (ARCS, "park")


def test_an_arc_the_world_no_longer_has(tmp_path):
    chron = park_pending_at_four(tmp_path)
    assert chron.state["arcs"]
    arc_world(tmp_path, world_data(arcs=[], vince_choices=()))
    again = W.Chronicle.load(tmp_path / "run")
    assert again.state["arcs"] == {} and "arcs: night_shift is gone: its story is dropped" in again.warnings


# =========================================================================== the narrator


def test_the_narrator_tells_arcs(tmp_path):
    chron = chronicle(tmp_path, arc_world(tmp_path, world_data(arcs=[ARC | {"start": {"enter": "back_alley"}}])))
    enter(chron, "back_alley")
    chron.record_place(WIN, statuses(chron), {"boss": "alive"})
    words = W.narration(chron.entries)
    assert "A new story begins: Night Shift." in words and "The dogs scatter." in words
    for w in words:
        assert not re.search(r"\d", w) and " turn" not in w.lower(), w


# =========================================================================== entries, replay and undo


def test_replayed_as_recorded(tmp_path):
    chron = park_pending_at_four(tmp_path)
    for _ in range(4):
        chron.do({"op": W.WAIT})
    seq = chron.seq
    (tmp_path / "run" / W.STATE_FILE).unlink()  # replay the whole log
    again = W.Chronicle.load(tmp_path / "run")
    rows = [e for e in again.entries if e.get("late")]
    assert [e["seq"] for e in rows] == [seq] and rows[0]["late"][0]["go"] == "too_late_park"
    assert arc_state(again)["ending"] == "too_late_park"


# =========================================================================== dialogue


def lantern(tmp_path, data: dict | None = None) -> tuple[W.Chronicle, object, dict]:
    """The party in the Lantern in peace, its fight set up: (chronicle, session, refs)."""
    from test_peace import tavern_state

    chron = chronicle(tmp_path, arc_world(tmp_path, data))
    stand(chron, (8, 3))
    assert (
        chron.do(
            {
                "op": W.ENTER,
                "entry": "the_lantern_door",
                "fighters": chron.living(),
                "peace": True,
                "name": "The Lantern",
            }
        )
        is None
    )
    session, refs = tavern_state(None, chron)
    return chron, session, refs


def a_talk(chron, session, refs) -> DL.Talk:
    from test_npcs import talk

    return talk(chron, session, refs)


def test_any_work_going(tmp_path):
    chron, session, refs = lantern(tmp_path)
    t = a_talk(chron, session, refs)
    k = next(i for i, c in enumerate(t.reply["choices"]) if c["text"] == "Any work going?")
    c, played = t.take(k)
    assert not isinstance(played, str)
    chron.peace_do(W.TALK, **t.fields(c, played))
    assert AR.pending_at(chron.state, chron.world, "back_alley") == (ARCS, "alley")
    assert chron.entries[-1]["effects"] == [{"effect": "start_arc", "arc": ARCS, "name": "Night Shift"}]
    assert "A new story begins: Night Shift." in W.told(chron.entries[-1], None)[0]


def test_asked_twice(tmp_path):
    chron, session, refs = lantern(tmp_path)
    dm(chron, arcs=pending(step="alley"))
    t = a_talk(chron, session, refs)
    why = dict((c["text"], w) for c, w in t.choices())
    assert why["Any work going?"] == "you already know about it"


def test_gossip_about_the_boss(tmp_path):
    gossip = {"text": "About that boss...", "needs": {"flags": ["night_shift.boss_spared"]}}
    chron, session, refs = lantern(tmp_path, world_data(vince_choices=[copy.deepcopy(WORK), gossip]))
    texts = [c["text"] for c in a_talk(chron, session, refs).reply["choices"]]
    assert "About that boss..." not in texts
    dm(chron, flags=["night_shift.boss_spared"])
    texts = [c["text"] for c in a_talk(chron, session, refs).reply["choices"]]
    assert "About that boss..." in texts


def test_undoing_a_start(tmp_path):
    chron, session, refs = lantern(tmp_path)
    t = a_talk(chron, session, refs)
    k = next(i for i, c in enumerate(t.reply["choices"]) if c["text"] == "Any work going?")
    c, played = t.take(k)
    chron.peace_do(W.TALK, **t.fields(c, played))
    assert ARCS in chron.state["arcs"]
    assert chron.undo() is None
    assert ARCS not in chron.state["arcs"] and AR.pending_places(chron.state, chron.world) == {}


@pytest.mark.parametrize("op", ["wait", "move"])
def test_the_late_check_runs_in_clock_moving_commands(tmp_path, op):
    chron = chronicle(tmp_path)
    dm(chron, clock=7, arcs=pending(since=4))
    stand(chron, (1, 7))
    command = {"op": W.WAIT} if op == "wait" else {"op": W.MOVE, "to": [1, 6]}
    assert chron.do(command) is None
    assert chron.entries[-1]["late"][0]["step"] == "park"
