"""Save games of a chronicle without Textual, from the save-games spec's scenarios.

The world is the fixtures' Ashford (a region of turn 14, a town of turn 1, the Anchor behind the town's bar door),
the encounters test_rest's (its town and region written into tmp_path with a risk layer). A chronicle lives in
tmp_path; a fighter's status or the clock is set by a DM's `reconcile` entry (which never autosaves), and saves are
made and loaded through engine/saves.py as the screens do. The DM app is a second Chronicle object on the same folder
with a fresh heartbeat (dm.beat()).
"""

from __future__ import annotations

import copy
import json
import shutil
import time

import pytest

from fights.engine import dm as DM
from fights.engine import saves as SV
from fights.engine import world as W
from test_rest import AIDA, WIN, ZOIE, do, fix, read, start, to_ambush, world_with

AIDA_ID, ZOIE_ID = "aida_grassi", "zoie_ross"


def ids(chron: W.Chronicle) -> list[str]:
    return [m["id"] for m in SV.list_saves(chron.folder)]


def log_text(chron: W.Chronicle) -> str:
    return (chron.folder / W.LOG_FILE).read_text(encoding="utf-8")


def autos(chron: W.Chronicle) -> list[str]:
    return [m["id"] for m in SV.list_saves(chron.folder) if m["kind"] == SV.AUTO]


def at_day(chron: W.Chronicle, day: int, half: str = "day") -> None:
    """The clock set (by the DM) to `day`'s day or night half."""
    fix(chron, clock=(day - 1) * 2 + (half == "night"))


def reopened(chron: W.Chronicle) -> W.Chronicle:
    return W.Chronicle.load(chron.folder, chron.world)


# =========================================================================== a save is a copy


def test_saved_mid_fight(tmp_path):
    chron = start(tmp_path, in_town=True)
    fix(chron, at={"map": "town", "cell": [3, 2]})
    assert chron.do({"op": W.ENTER, "entry": "bar_door", "fighters": chron.living()}) is None
    m = chron.open_place()
    m["session"].save()  # the fight's state on disk, as the fight screen keeps it
    (m["folder"] / "fight.settings").write_text(json.dumps({"round": 3}), encoding="utf-8")  # the screen's round
    log = log_text(chron)
    meta = SV.save(chron.folder, SV.QUICK, world=chron.world)
    slot = chron.folder / "saves" / "quick-quick"
    assert (slot / W.LOG_FILE).is_file() and (slot / W.STATE_FILE).is_file()
    place = slot / m["folder"].name
    for f in m["folder"].iterdir():
        if f.is_file():
            assert (place / f.name).read_bytes() == f.read_bytes(), f.name
    assert json.loads((place / "fight.settings").read_text(encoding="utf-8"))["round"] == 3
    assert meta["place"] == "anchor" and meta["place_name"] == "The Anchor"
    assert json.loads((slot / SV.META).read_text(encoding="utf-8"))["place"] == "anchor"
    assert log_text(chron) == log
    assert not (slot / W.LOCK_FILE).exists() and not (slot / "saves").exists()


def test_a_save_says_what_it_holds(tmp_path):
    chron = start(tmp_path, (AIDA, ZOIE), in_town=True)
    at_day(chron, 7, "night")
    meta = SV.save(chron.folder, SV.NAMED, "docks", world=chron.world)
    assert (meta["kind"], meta["name"], meta["day"], meta["half"], meta["clock"]) == ("named", "docks", 7, "night", 13)
    assert meta["map"] == "town" and meta["map_name"] == "Ashford Town" and meta["place"] is None
    assert meta["seq"] == chron.seq and meta["made"]
    assert [f["name"] for f in meta["party"]] == ["Aida Grassi", "Zoie Ross"]
    assert all(f["hp"] == f["max_hp"] and not f["dead"] for f in meta["party"])
    assert SV.half_words(meta) == "day 7, by night"


def test_an_interrupted_save(tmp_path):
    chron = start(tmp_path)
    left = chron.folder / "saves" / "named-docks-1.tmp"
    left.mkdir(parents=True)
    (left / W.LOG_FILE).write_text("half", encoding="utf-8")
    assert ids(chron) == []
    meta = SV.save(chron.folder, SV.NAMED, "docks")
    assert meta["id"] == "named-docks-1" and not left.exists()
    assert ids(chron) == ["named-docks-1"]


# =========================================================================== autosaves


def test_a_nights_sleep(tmp_path):
    chron = start(tmp_path, in_town=True)
    fix(chron, clock=5)
    assert do(chron, {"op": W.SLEEP}, {"encounter": 1}) is None
    assert chron.state["clock"] == 6
    meta = SV.find(chron.folder, "auto-day4")
    assert meta is not None and (meta["day"], meta["half"]) == (4, "day")


def test_a_week_on_the_road(tmp_path):
    chron = start(tmp_path)
    fix(chron, clock=4)
    assert do(chron, {"op": W.MOVE, "to": [6, 6]}, {"encounter": 100}) is None
    assert chron.state["clock"] == 18
    assert autos(chron) == ["auto-day10"]


def test_ten_kept(tmp_path):
    chron = start(tmp_path, in_town=True)
    for day in range(2, 12):
        at_day(chron, day)
        SV.save(chron.folder, SV.AUTO)
    assert len(autos(chron)) == 10
    at_day(chron, 11, "night")
    assert do(chron, {"op": W.WAIT}) is None
    assert chron.state["clock"] == 22
    assert autos(chron) == [f"auto-day{d}" for d in range(12, 2, -1)]


def test_not_by_night(tmp_path):
    chron = start(tmp_path, in_town=True)
    fix(chron, clock=4)
    assert do(chron, {"op": W.WAIT}) is None
    assert chron.state["clock"] == 5 and autos(chron) == []


def test_the_dms_fix_never_autosaves(tmp_path):
    chron = start(tmp_path, in_town=True)
    fix(chron, clock=6)
    assert autos(chron) == []


def test_an_ambush_autosaves_when_settled(tmp_path):
    chron = to_ambush(tmp_path)
    assert autos(chron) == []  # the middle of an ambush: not a morning yet
    result = chron.record_place(WIN, {AIDA_ID: chron.fresh(AIDA_ID) | {"hp": 4}}, {})
    assert result == "win" and chron.state["clock"] == 6
    assert autos(chron) == ["auto-day4"]


def test_a_long_turns_encounter_autosaves_when_settled(tmp_path):
    region = read("maps/ashford_region.json")
    region["risk"] = ["." * 16 for _ in region["rows"]]
    region["risk"][6] = "....9006" + "." * 8  # as test_rest's road: 20% from 4,6 to 7,6
    region["encounters"] = [{"scenario": "Road Ambush"}]
    chron = start(tmp_path, world=world_with(tmp_path, region_map=region))
    assert do(chron, {"op": W.MOVE, "to": [7, 6]}, {"encounter": 20, "encounter_pick": 1, "camp_cell": 1}) is None
    assert chron.is_encounter() and chron.state["clock"] == 14 and autos(chron) == []
    chron.record_place(WIN, {AIDA_ID: chron.fresh(AIDA_ID)}, {})
    assert autos(chron) == ["auto-day8"]


def test_undo_and_load_never_autosave(tmp_path):
    chron = start(tmp_path, in_town=True)
    fix(chron, clock=5)
    SV.save(chron.folder, SV.QUICK)
    assert do(chron, {"op": W.WAIT}) is None
    assert autos(chron) == ["auto-day4"]
    shutil.rmtree(chron.folder / "saves" / "auto-day4")
    assert chron.undo() is None and chron.state["clock"] == 5
    assert do(chron, {"op": W.WAIT}) is None  # day 4 again: autosaved again
    shutil.rmtree(chron.folder / "saves" / "auto-day4")
    SV.load(chron.folder, SV.QUICK_ID)
    assert reopened(chron).state["clock"] == 5 and autos(chron) == []


# =========================================================================== quick and named saves


def test_quick_save_twice(tmp_path):
    chron = start(tmp_path, in_town=True)
    at_day(chron, 3)
    SV.save(chron.folder, SV.QUICK)
    at_day(chron, 5)
    SV.save(chron.folder, SV.QUICK)
    quick = [m for m in SV.list_saves(chron.folder) if m["kind"] == SV.QUICK]
    assert len(quick) == 1 and quick[0]["day"] == 5 and quick[0]["id"] == SV.QUICK_ID


def test_two_saves_called_docks(tmp_path):
    chron = start(tmp_path, in_town=True)
    first = SV.save(chron.folder, SV.NAMED, "docks")
    second = SV.save(chron.folder, SV.NAMED, "docks")
    assert (first["id"], second["id"]) == ("named-docks-1", "named-docks-2")
    named = [m for m in SV.list_saves(chron.folder) if m["kind"] == SV.NAMED]
    assert [m["id"] for m in named] == ["named-docks-2", "named-docks-1"]  # newest first
    assert all(m["name"] == "docks" and m["made"] for m in named)


def test_slugs():
    assert SV.slug("Before the docks!") == "before-the-docks"
    assert SV.slug("???") == "save"


# =========================================================================== loading


def bad_trade(chron: W.Chronicle) -> None:
    """Aida hands Zoie everything she carries (a trade on the map)."""
    mine, hers = copy.deepcopy(chron.fresh(AIDA_ID)), copy.deepcopy(chron.fresh(ZOIE_ID))
    hers["pack"] = [*hers.get("pack", []), *mine.get("pack", [])]
    mine["pack"] = []
    command = {"op": W.TRADE, "fighter": AIDA_ID, "partner": ZOIE_ID, "free": True, "gave": [], "got": []}
    assert chron.do(command | {"statuses": {AIDA_ID: mine, ZOIE_ID: hers}}) is None


def day5_then_trade(tmp_path) -> W.Chronicle:
    chron = start(tmp_path, (AIDA, ZOIE), in_town=True)
    at_day(chron, 4, "night")
    assert do(chron, {"op": W.WAIT}) is None  # the morning of day 5: autosaved
    at_day(chron, 6)
    bad_trade(chron)
    return chron


def test_a_bad_trade_undone(tmp_path):
    chron = day5_then_trade(tmp_path)
    log = log_text(chron)
    meta = SV.load(chron.folder, "auto-day5", world=chron.world)
    assert meta["day"] == 5
    again = reopened(chron)
    assert again.state["clock"] == 8 and W.TRADE not in [e["op"] for e in again.entries]
    backup = SV.find(chron.folder, SV.BACKUP_ID)
    assert backup["day"] == 6
    assert (chron.folder / "saves" / SV.BACKUP_ID / W.LOG_FILE).read_text(encoding="utf-8") == log
    assert not (chron.folder / "saves" / SV.STAGE).exists()


def test_back_again(tmp_path):
    chron = day5_then_trade(tmp_path)
    SV.load(chron.folder, "auto-day5")
    SV.load(chron.folder, SV.BACKUP_ID)
    again = reopened(chron)
    assert W.day_of(again.state["clock"]) == 6 and again.entries[-1]["op"] == W.TRADE
    assert SV.find(chron.folder, SV.BACKUP_ID)["day"] == 5


def test_undo_after_a_load(tmp_path):
    chron = start(tmp_path)
    assert do(chron, {"op": W.MOVE, "to": [6, 6]}, {"encounter": 100}) is None
    SV.save(chron.folder, SV.QUICK)
    assert do(chron, {"op": W.MOVE, "to": [7, 6]}, {"encounter": 100}) is None
    SV.load(chron.folder, SV.QUICK_ID)
    again = reopened(chron)
    assert again.state["at"]["cell"] == [6, 6]
    assert again.undo() is None
    assert again.state["at"]["cell"] == [4, 6]


def test_a_load_writes_nothing_to_the_log(tmp_path):
    chron = start(tmp_path, in_town=True)
    SV.save(chron.folder, SV.QUICK)
    log = log_text(chron)
    SV.load(chron.folder, SV.QUICK_ID)
    assert log_text(chron) == log


def test_no_quick_save_yet(tmp_path):
    chron = start(tmp_path)
    assert SV.find(chron.folder, SV.QUICK_ID) is None
    with pytest.raises(ValueError, match=SV.NO_SAVE):
        SV.load(chron.folder, SV.QUICK_ID)


def test_deleting(tmp_path):
    chron = start(tmp_path, in_town=True)
    named = SV.save(chron.folder, SV.NAMED, "docks")
    SV.save(chron.folder, SV.QUICK)
    assert not SV.delete(chron.folder, SV.QUICK_ID)
    assert SV.delete(chron.folder, named["id"])
    assert ids(chron) == [SV.QUICK_ID]


def test_the_list(tmp_path):
    chron = start(tmp_path, in_town=True)
    at_day(chron, 3)
    SV.save(chron.folder, SV.AUTO)
    at_day(chron, 4)
    SV.save(chron.folder, SV.AUTO)
    SV.save(chron.folder, SV.NAMED, "docks")
    SV.save(chron.folder, SV.QUICK)
    SV.load(chron.folder, SV.QUICK_ID)  # the backup
    assert ids(chron) == [SV.BACKUP_ID, SV.QUICK_ID, "auto-day4", "auto-day3", "named-docks-1"]


# =========================================================================== the DM at the table


def test_players_cant_load(tmp_path):
    chron = start(tmp_path)
    assert SV.load_refusal(chron.folder) is None
    DM.beat(chron.folder)
    assert SV.load_refusal(chron.folder) == SV.DM_HERE
    meta = SV.save(chron.folder, SV.QUICK)  # saving still works
    assert meta["id"] == SV.QUICK_ID
    assert not (chron.folder / "saves" / SV.QUICK_ID / DM.HEARTBEAT_FILE).exists()


def test_the_dm_loads(tmp_path):
    players = start(tmp_path, in_town=True)
    at_day(players, 1, "night")
    assert do(players, {"op": W.WAIT}) is None  # day 2: autosaved
    at_day(players, 4)
    dm = W.Chronicle.load(players.folder, players.world)
    DM.beat(players.folder)
    before = time.time()
    SV.load(dm.folder, "auto-day2")
    assert players.refresh() and players.rewound
    assert W.day_of(players.state["clock"]) == 2
    assert SV.backup_after(players.folder, before - 1)


def test_a_rewound_log_reopens_from_the_state_file(tmp_path):
    chron = start(tmp_path, in_town=True)
    SV.save(chron.folder, SV.QUICK)
    at_day(chron, 3)
    other = W.Chronicle.load(chron.folder, chron.world)
    SV.load(other.folder, SV.QUICK_ID)
    chron.refresh()
    assert chron.state == W.Chronicle.load(chron.folder, chron.world).state

