"""The DM's tools without Textual (dm-tools): the DM commands, hidden notes, undo by author, replays, fights-world.

From the dm-tools and chronicles specs' scenarios. The world is the fixtures' Ashford (test_worlds' helpers: the
region with the way down to the town at 10,4, the town's Anchor at 3,2), the peaceful tavern of tests/tavern.py for a
place's memory; every chronicle lives in tmp_path.
"""

from __future__ import annotations

import json
import re

import pytest

from fights import dmcli
from fights.engine import dialogue as DL
from fights.engine import dm as DM
from fights.engine import npcs as NP
from fights.engine import paths
from fights.engine import world as W
from tavern import at_the_tavern, enter_tavern
from test_worlds import ASHFORD, PETE, WIN, enter_bar, log_lines, start, statuses, to_the_bar, to_town, walk, wfile

AIDA_ID = "aida_grassi"


def dm(chron: W.Chronicle, op: str, **fields) -> str | None:
    return chron.do({"op": op, **fields}, by=W.DM)


def last(chron: W.Chronicle) -> dict:
    return json.loads(log_lines(chron)[-1])


def painkillers(chron: W.Chronicle, fid: str = AIDA_ID) -> int:
    return NP.count_carried(chron.fresh(fid), "painkillers")


def words(chron: W.Chronicle) -> list[str]:
    return W.narration(chron.entries)


# =========================================================================== the DM commands


def test_a_gift(tmp_path):
    chron = start(tmp_path)
    assert dm(chron, DM.DM_GIVE, fighter=AIDA_ID, item="painkillers", count=2) is None
    assert painkillers(chron) == 2
    row = last(chron)
    assert row["op"] == "dm_give" and row["by"] == "dm"
    told = words(chron)
    assert told == ["A stranger presses two painkillers into Aida Grassi's hand."]
    assert not any(re.search(r"\d", line) for line in told)


def test_money_too(tmp_path):
    chron = start(tmp_path)
    assert dm(chron, DM.DM_GIVE, fighter=AIDA_ID, item="money", count=40) is None
    assert words(chron) == ["A stranger presses some coins into Aida Grassi's hand."]  # the fixtures' currency
    assert dm(chron, DM.DM_TAKE, fighter=AIDA_ID, item="money", count=30) is None
    from fights.engine import resolve as R

    assert R.money_carried(chron.fresh(AIDA_ID)) == 10


def test_never_a_kill(tmp_path):
    chron = start(tmp_path)
    assert dm(chron, DM.DM_HP, fighter=AIDA_ID, delta=-25) is None
    assert chron.fresh(AIDA_ID)["hp"] == 5
    assert dm(chron, DM.DM_HP, fighter=AIDA_ID, delta=-20) is None
    assert chron.fresh(AIDA_ID)["hp"] == 1
    assert dm(chron, DM.DM_HP, fighter=AIDA_ID, delta=100) is None
    assert chron.fresh(AIDA_ID)["hp"] == chron.fresh(AIDA_ID)["max_hp"]


def test_wounds_follow_as_a_mend(tmp_path):
    chron = start(tmp_path)
    assert dm(chron, DM.DM_WOUNDS, fighter=AIDA_ID, delta=2) is None
    st = chron.fresh(AIDA_ID)
    assert st["knockdowns"] == 2 and "wounded" in st["conditions"]
    assert dm(chron, DM.DM_WOUNDS, fighter=AIDA_ID, delta=-5) is None
    st = chron.fresh(AIDA_ID)
    assert st["knockdowns"] == 0 and "wounded" not in st["conditions"]


def test_the_dead_are_refused(tmp_path):
    chron = start(tmp_path)
    chron.state["dead"].append(AIDA_ID)
    assert dm(chron, DM.DM_HP, fighter=AIDA_ID, delta=3) == "Aida Grassi is dead"


def test_somewhere_else(tmp_path):
    chron = start(tmp_path)
    assert dm(chron, DM.DM_PUT, map="town", cell=[2, 7]) is None
    assert chron.state["at"] == {"map": "town", "cell": [2, 7]}
    seen = W.seen_of(chron.state, "town")
    assert {(2, 7), (3, 7), (2, 6), (1, 8)} <= seen
    assert words(chron) == ["Time seems to fold: the party stands somewhere else."]


def test_a_wall_is_no_place(tmp_path):
    chron = start(tmp_path)
    before = log_lines(chron)
    why = dm(chron, DM.DM_PUT, map="town", cell=[0, 0])
    assert why is not None and "0,0" in why
    assert log_lines(chron) == before


def test_not_during_a_fight(tmp_path):
    chron = start(tmp_path)
    to_town(chron)
    to_the_bar(chron)
    enter_bar(chron)
    before = len(log_lines(chron))
    assert dm(chron, DM.DM_HP, fighter=AIDA_ID, delta=-3) == "the party is in a fight"
    assert len(log_lines(chron)) == before
    assert dm(chron, DM.DM_FLAG, flag="rats_seen") is None
    assert last(chron)["op"] == "dm_flag" and "rats_seen" in chron.state["flags"]


def test_an_ambush_out_of_nowhere(tmp_path):
    chron = start(tmp_path)
    assert chron.state["at"]["map"] == "region"
    assert dm(chron, DM.DM_SPAWN, scenario="Dogs in the Alley") is None
    cur = chron.state["current"]
    assert chron.is_encounter() and cur["name"] == "Dogs in the Alley" and chron.state["pending"] is None
    assert cur["scenario"].endswith("dogs_in_the_alley.json")
    x, y = cur["cells"][AIDA_ID]  # no party_zone: the party's slot zone (1,3 to 3,5)
    assert 1 <= x <= 3 and 3 <= y <= 5
    m = chron.open_encounter()
    assert m["scenario"]["map"] == "alley.json" and m["names"] == [AIDA_ID]
    assert m["scenario"]["slots"][0]["at"] == [x, y]
    assert chron.record_place(WIN, statuses(chron), {}) == "win"
    h = chron.state["history"][-1]
    assert h["kind"] == W.ENCOUNTER and h["name"] == "Dogs in the Alley" and chron.state["current"] is None
    assert words(chron) == ["Trouble comes out of nowhere."]


def test_a_spawn_on_a_scenario_that_isnt_there(tmp_path):
    chron = start(tmp_path)
    assert dm(chron, DM.DM_SPAWN, scenario="Nowhere At All") == "no scenario 'Nowhere At All'"


def test_a_place_forgotten(tmp_path):
    chron = at_the_tavern(tmp_path)
    enter_tavern(chron)
    facts = {"dead": ["barman"], "gone": [], "hostile": ["bouncer"], "ground": None, "map": None, "packs": {}}
    chron.peace_do(W.LEAVE_PLACE, statuses=statuses(chron), facts=facts)
    assert chron.place_facts("tavern") == facts
    assert dm(chron, DM.DM_FORGET, place="tavern") is None
    assert chron.place_facts("tavern") is None
    enter_tavern(chron)
    m = chron.open_place()
    people = {f["id"]: f for f in m["scenario"]["fighters"]}
    assert set(people) == {"barman", "bouncer"}
    assert people["barman"]["attitude"] == "passive" and people["bouncer"]["attitude"] == "defensive"
    assert m["peace"] and m["grudge"] is None


def test_a_flag_cleared(tmp_path):
    chron = start(tmp_path)
    choice = {"text": "About Pete...", "needs": {"flags": ["pete_dead"]}}
    assert dm(chron, DM.DM_FLAG, flag="pete_dead", set=True) is None
    assert DL.visible(choice, chron.state["flags"])
    assert dm(chron, DM.DM_FLAG, flag="pete_dead", set=False) is None
    assert "pete_dead" not in chron.state["flags"]
    assert not DL.visible(choice, chron.state["flags"])
    assert dm(chron, DM.DM_FLAG, flag="pete_dead", set=False) == "pete_dead isn't set"


def test_the_player_cant_give_dm_commands(tmp_path):
    chron = start(tmp_path)
    assert chron.do({"op": DM.DM_FLAG, "flag": "x"}) == DM.DM_ONLY


def test_an_npc_changed(tmp_path):
    from tavern import at_the_npc_tavern

    chron = at_the_npc_tavern(tmp_path)
    assert dm(chron, DM.DM_NPC, npc="dez", attitude="aggressive") is None
    assert dm(chron, DM.DM_NPC, npc="vince", fate="gone") is None
    assert NP.fate(chron.state, "vince") == "gone"
    enter_tavern(chron)
    people = {f["id"]: f for f in chron.open_place()["scenario"]["fighters"]}
    assert "vince" not in people and people["dez"]["attitude"] == "aggressive"
    told = words(chron)
    assert told.index("Word comes about Dez.") + 1 == told.index("Word comes about Vince.")


def test_reveal_and_hide(tmp_path):
    chron = start(tmp_path)
    assert (3, 2) not in W.seen_of(chron.state, "town")
    assert dm(chron, DM.DM_REVEAL, entry="bar_door") is None
    assert (3, 2) in W.seen_of(chron.state, "town")
    assert dm(chron, DM.DM_HIDE, map="region", zone=[4, 6, 4, 6]) is None
    assert (4, 6) not in W.seen_of(chron.state, "region")


def test_a_result_changed(tmp_path):
    chron = start(tmp_path)
    to_town(chron)
    to_the_bar(chron)
    enter_bar(chron)
    chron.record_place(WIN, statuses(chron), {})
    assert "anchor" in chron.state["done"]
    assert dm(chron, DM.DM_RESULT, history=0, result="lose") is None
    h = chron.state["history"][0]
    assert h["result"] == "lose" and h["text"] == "The rat keeps the Anchor." and "anchor" not in chron.state["done"]
    assert dm(chron, DM.DM_RESULT, history=0, result="win") is None
    assert "anchor" in chron.state["done"]


def test_an_arc_moved_and_stalled(tmp_path):
    import arcs_world as AW

    chron = AW.chronicle(tmp_path)
    assert dm(chron, DM.DM_ARC, arc="night_shift", go="park") is None  # not started yet: started there
    st = chron.state["arcs"]["night_shift"]
    assert st["step"] == "park" and not st["stalled"] and W.AR.pending(st) == "park"
    assert dm(chron, DM.DM_ARC, arc="night_shift", go="mezzanine") is None
    assert chron.state["arcs"]["night_shift"]["step"] == "mezzanine"
    assert dm(chron, DM.DM_ARC, arc="night_shift", stall=True) is None
    assert W.AR.pending(chron.state["arcs"]["night_shift"]) is None
    again = W.Chronicle.load(chron.folder)  # the load check never resumes a DM's stall
    assert W.AR.pending(again.state["arcs"]["night_shift"]) is None
    assert dm(again, DM.DM_ARC, arc="night_shift", stall=False) is None
    assert W.AR.pending(again.state["arcs"]["night_shift"]) == "mezzanine"
    assert dm(again, DM.DM_ARC, arc="night_shift", go="dawn") is None
    assert again.state["arcs"]["night_shift"]["ending"] == "dawn"
    assert dm(again, DM.DM_ARC, arc="night_shift", go="nowhere") == "Night Shift has no step or ending 'nowhere'"
    assert W.narration(again.entries)[-3:] == ["Night Shift waits.", "Night Shift goes on.", "Night Shift moves on."]


def test_the_dm_speaks(tmp_path):
    chron = start(tmp_path)
    assert dm(chron, DM.DM_SAY, text="The rain stops.") is None
    assert words(chron) == ["The rain stops."]


# =========================================================================== hidden notes


def test_a_secret(tmp_path):
    """The fixtures have no key: the hidden gift is a painkiller (the spec's "a key")."""
    from fights.ui.fight import world as FW

    chron = start(tmp_path)
    assert dm(chron, DM.DM_GIVE, fighter=AIDA_ID, item="painkillers", hidden=True, note="for the cellar") is None
    assert painkillers(chron) == 1
    assert words(chron) == []
    player = FW.log_text(chron).plain
    assert "for the cellar" not in player and "painkiller" not in player
    shown = FW.log_text(chron, dm=True)
    line = next(s for s in shown.spans if "for the cellar" in shown.plain[s.start : s.end])
    assert line.style == "dim"


# =========================================================================== undo by author


def test_taken_back(tmp_path):
    chron = start(tmp_path)
    dm(chron, DM.DM_GIVE, fighter=AIDA_ID, item="painkillers")
    assert chron.undo(by=W.DM) is None
    assert painkillers(chron) == 0
    assert not any(json.loads(r)["op"] == "dm_give" for r in log_lines(chron)[1:])


def test_not_yours(tmp_path):
    chron = start(tmp_path)
    dm(chron, DM.DM_GIVE, fighter=AIDA_ID, item="painkillers")
    assert chron.undo() == "the DM did that"
    assert painkillers(chron) == 1


def test_not_the_players_either(tmp_path):
    chron = start(tmp_path)
    walk(chron, (6, 7))
    assert chron.undo(by=W.DM) == "the last entry is the player's"
    assert chron.state["at"]["cell"] == [6, 7]


def test_a_reconcile_stays(tmp_path):
    chron = start(tmp_path)
    chron.write({"op": W.RECONCILE, "by": W.DM, "changes": {}, "notes": ["a fix"]})
    before = log_lines(chron)
    assert chron.undo(by=W.DM) == W.FIXED
    assert log_lines(chron) == before


def test_a_begun_spawn_stays(tmp_path):
    chron = start(tmp_path)
    dm(chron, DM.DM_SPAWN, scenario="Dogs in the Alley")
    folder = chron.place_folder()
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "fight.settings").write_text("{}", encoding="utf-8")
    assert chron.undo(by=W.DM) == DM.SPAWN_BEGUN


# =========================================================================== replays


def test_replaying_the_dm(tmp_path):
    chron = start(tmp_path)
    walk(chron, (6, 7))
    dm(chron, DM.DM_GIVE, fighter=AIDA_ID, item="painkillers", count=2)
    dm(chron, DM.DM_PUT, map="town", cell=[2, 7])
    want = chron.state
    (chron.folder / W.STATE_FILE).unlink()
    again = W.Chronicle.load(chron.folder)
    assert again.state == want
    assert again.state["at"] == {"map": "town", "cell": [2, 7]} and painkillers(again) == 2


def test_a_hidden_entry_replays_too(tmp_path):
    chron = start(tmp_path)
    dm(chron, DM.DM_FLAG, flag="cellar_key", hidden=True)
    (chron.folder / W.STATE_FILE).unlink()
    assert "cellar_key" in W.Chronicle.load(chron.folder).state["flags"]


# =========================================================================== roaming groups


def test_roaming_groups_moved_by_the_dm(tmp_path):
    import test_roam as TR

    chron = TR.start(tmp_path)
    tokens = W.tokens_of(chron.state, "county")
    tid, token = next(iter(tokens.items()))
    group = W.group_of(chron.world, "county", token)
    home = W.RM.home_cells(W.grid_of(chron.world, "county"), group["home"])
    taken = [t["cell"] for t in tokens.values()]
    free = next(list(c) for c in home if list(c) not in taken)
    assert dm(chron, DM.DM_ROAM_MOVE, token=tid, cell=free) is None
    assert W.tokens_of(chron.state, "county")[tid]["cell"] == free
    assert dm(chron, DM.DM_ROAM_REMOVE, token=tid) is None
    assert W.tokens_of(chron.state, "county")[tid]["state"] == "beaten"
    assert dm(chron, DM.DM_ROAM_SPAWN, group=group["id"], map="county", cell=free) is None
    assert W.tokens_of(chron.state, "county")[tid]["state"] == "active"
    name = W.cap(group["name"])
    assert words(chron)[-3:] == [f"{name} are on the move.", f"{name} are gone.", f"{name} appear."]
    assert dm(chron, DM.DM_ROAM_MOVE, token=tid, cell=[0, 0]) == f"0,0 is not in the home of {group['name']}"


# =========================================================================== fights-world


def test_from_the_command_line(tmp_path, capsys):
    chron = start(tmp_path)
    assert dmcli.main([str(chron.folder), "give", "Aida Grassi", "painkillers", "--count", "2"]) == 0
    out = capsys.readouterr().out
    assert out.strip() == "A stranger presses two painkillers into Aida Grassi's hand."
    row = last(chron)
    assert row["op"] == "dm_give" and row["by"] == "dm" and row["count"] == 2


def test_refused_on_the_command_line(tmp_path, capsys):
    chron = start(tmp_path)
    before = log_lines(chron)
    assert dmcli.main([str(chron.folder), "take", "Aida Grassi", "crowbar"]) == 1
    assert capsys.readouterr().out.strip() == "no object 'crowbar'"
    assert dmcli.main([str(chron.folder), "take", "Aida Grassi", "katana"]) == 1
    assert capsys.readouterr().out.strip() == "Aida Grassi doesn't carry a katana"
    assert log_lines(chron) == before


def test_status_list_hidden_json_and_undo(tmp_path, capsys):
    chron = start(tmp_path, picks=({"sheet": "fighters/aida_grassi.json"}, PETE))
    folder = str(chron.folder)
    assert dmcli.main([folder, "flag", "cellar_key", "--hidden", "--note", "for later"]) == 0
    assert capsys.readouterr().out.strip() == "hidden"
    assert dmcli.main([folder, "say", "The rain stops.", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["text"] == "The rain stops."
    assert dmcli.main([folder, "status"]) == 0
    status = capsys.readouterr().out
    assert "Ashford Region (region) at 4,6" in status and "cellar_key" in status and "Pete Rammer" in status
    assert dmcli.main([folder, "list"]) == 0
    listed = capsys.readouterr().out
    assert "The rain stops." in listed and "cellar_key" not in listed
    assert dmcli.main([folder, "list", "--hidden", "--last", "2"]) == 0
    assert "for later" in capsys.readouterr().out
    assert dmcli.main([folder, "undo"]) == 0
    capsys.readouterr()
    assert W.Chronicle.load(folder).entries[-1]["op"] == "dm_flag"


def test_the_load_check_runs_first(tmp_path, capsys):
    world = json.loads(ASHFORD.read_text(encoding="utf-8"))
    chron = start(tmp_path, world=world)
    dm(chron, DM.DM_PUT, map="town", cell=[2, 7])
    world["maps"] = world["maps"][:1]
    world["maps"][0]["entries"] = []
    world["places"] = []
    wfile(tmp_path, world)
    assert dmcli.main([str(chron.folder), "status"]) == 0
    assert "Ashford Region (region)" in capsys.readouterr().out
    assert last(chron)["op"] == W.RECONCILE


def test_not_a_chronicle(tmp_path):
    with pytest.raises(SystemExit):
        dmcli.main([str(tmp_path), "status"])


def test_the_paths_are_the_fixtures():
    assert paths.DATA.name == "data" and "fixtures" in str(paths.DATA)
