"""The trade panel on the fight screen's peaceful place and on the world screen (the trade change).

Scenarios: trade ("Two bandages for Zoie", "Changed her mind"), peace-mode ("A round at the bar") and chronicles
("Taken back"). The world is tests/tavern.py's, its barman stocked with a preset `pack`; the party's statuses are set
by a DM's fix (a `reconcile` entry) before the chronicle is resumed. The rules are tested in tests/test_trade.py.
"""

from __future__ import annotations

import copy

import pytest

from fights import fight as F
from fights.engine import resolve as R
from fights.engine import world as W
from fights.ui.fight import peace as FP
from fights.ui.fight import trade as FTR
from fights.ui import presenter_host as PH
from fights.ui.fight import world as FW
from tavern import TAVERN, at_the_tavern, tavern_world
from loop_scripts import argv, world_scripted
from test_peace_screens import BY_THE_BAR, no_rolls, quit_app, walk, walk_in
from test_trade import bandages, money, names
from panel_check import problems
from fight_harness import press, settled, until
from fights.present.world.trade import Trade
from fights.present.world.trade import Count


AIDA, ZOIE, BARMAN = "aida_grassi", "zoie_ross", "luz_avalos"
FLASK = {"name": "hip flask", "tags": ["light"], "value": 10}


def stocked_door(tmp_path, aida_pack: list) -> W.Chronicle:
    """The chronicle at the tavern's door, the barman selling a hip flask, Aida carrying `aida_pack`."""
    sc = copy.deepcopy(TAVERN)
    sc["fighters"][0]["pack"] = [dict(FLASK), money(30)]
    world = tavern_world(tmp_path, scenario=sc)
    chron = at_the_tavern(tmp_path, folder=tmp_path / "logs" / "2026-11-03_201500_chronicle", world=world)
    set_packs(chron, {AIDA: aida_pack})
    return chron


def set_packs(chron: W.Chronicle, packs: dict) -> None:
    """The party's packs set by a DM's fix."""
    statuses = {n: copy.deepcopy(chron.fresh(n)) for n in chron.living()}
    for n, pack in packs.items():
        statuses[n]["pack"] = pack
    chron.write({"op": W.RECONCILE, "by": W.DM, "changes": {"status": statuses}})


def play(monkeypatch, tmp_path, chron: W.Chronicle, *scripts, textual: bool = False) -> list:
    """The chronicle resumed through fight.main(), its screens on the harness (`textual`: in Textual, the adapter's)."""
    seen = world_scripted(monkeypatch, list(scripts), textual=(PH.PresenterApp,) if textual else ())
    argv(monkeypatch, tmp_path, "--resume", chron.folder)
    assert F.main() == 0
    return seen


async def open_with_the_barman(app, pilot) -> None:
    """In peace: Aida walks to the bar and opens the trade panel (`T`), the barman's column focused."""
    no_rolls(app)
    await walk(app, pilot, AIDA, BY_THE_BAR)
    await press(pilot, "T")
    await until(pilot, lambda: isinstance(getattr(app.screen, "presenter", app.screen), Trade), what="the trade panel")
    await press(pilot, "b")


def trades(chron_folder) -> list[dict]:
    return [e for e in W.Chronicle.load(chron_folder).entries if e["op"] == W.TRADE]


@pytest.mark.tui_fight
def test_a_round_at_the_bar(monkeypatch, tmp_path):
    """The adapter's test: the trade panel's arrows across its columns in Textual."""
    chron = stocked_door(tmp_path, [money(20)])
    shown = {}

    async def buy(app, pilot):
        await open_with_the_barman(app, pilot)
        shown["problems"] = problems(app)
        right = app.screen.query_one("#traderight")
        shown["right"] = [str(right.get_option_at_index(i).prompt) for i in range(right.option_count)]
        await press(pilot, "left")
        shown["balance"] = str(app.screen.query_one("#tradebal").render())
        await press(pilot, "enter")
        await until(pilot, lambda: not isinstance(app.screen, FTR.TradeScreen))
        shown["aida"] = names(R.st(app.fight.by_id(AIDA)))
        shown["barman"] = R.money_carried(R.st(app.fight.by_id(BARMAN)))
        shown["peace"] = app.fight.in_peace
        await quit_app(app, pilot)

    seen = play(monkeypatch, tmp_path, chron, walk_in, buy, textual=True)
    assert [type(a) for a in seen] == [FW.WorldApp, FP.PeaceApp]
    assert shown["problems"] == []
    assert "hip flask" in shown["right"][0] and "10 coins" in shown["right"][0]
    assert "pays 10 coins" in shown["balance"]
    assert shown["aida"][-2:] == [("money", 10), ("hip flask", 1)] and shown["barman"] == 40
    assert shown["peace"]
    done = W.Chronicle.load(chron.folder)
    log = (done.place_folder() / F.LOG_FILE).read_text(encoding="utf-8")
    assert "initiative" not in log.lower()
    (row,) = trades(chron.folder)
    assert row["got"] == [{"name": "hip flask", "count": 1}] and row["preset"] and row["partner"] == "barman"
    assert row.get("fight_seq")


def test_taken_back(monkeypatch, tmp_path):
    chron = stocked_door(tmp_path, [money(20)])
    shown = {}

    async def buy_and_undo(app, pilot):
        await open_with_the_barman(app, pilot)
        before = (copy.deepcopy(R.st(app.by_id(AIDA))), copy.deepcopy(R.st(app.by_id(BARMAN))))
        await press(pilot, "left", "enter")
        await until(pilot, lambda: not isinstance(app.screen, Trade))
        shown["bought"] = len(trades(chron.folder))
        await press(pilot, "u")
        await settled(pilot)
        shown["same"] = (R.st(app.by_id(AIDA)), R.st(app.by_id(BARMAN))) == before
        await quit_app(app, pilot)

    play(monkeypatch, tmp_path, chron, walk_in, buy_and_undo)
    assert shown["bought"] == 1 and shown["same"]
    assert trades(chron.folder) == []


def test_changed_her_mind(monkeypatch, tmp_path):
    chron = stocked_door(tmp_path, [money(20)])
    shown = {}

    async def browse(app, pilot):
        await open_with_the_barman(app, pilot)
        before = (copy.deepcopy(R.st(app.by_id(AIDA))), copy.deepcopy(R.st(app.by_id(BARMAN))))
        entries = len(app.session.entries)
        await press(pilot, "left")
        shown["moved"] = names(app.screen.deal.sides[0].status)
        await press(pilot, "escape")
        await until(pilot, lambda: not isinstance(app.screen, Trade))
        shown["same"] = (R.st(app.by_id(AIDA)), R.st(app.by_id(BARMAN))) == before
        shown["entries"] = len(app.session.entries) - entries
        await quit_app(app, pilot)

    play(monkeypatch, tmp_path, chron, walk_in, browse)
    assert ("hip flask", 1) in shown["moved"]
    assert shown["same"] and shown["entries"] == 0
    assert trades(chron.folder) == []


def test_two_bandages_for_zoie(monkeypatch, tmp_path):
    chron = at_the_tavern(tmp_path, folder=tmp_path / "logs" / "2026-11-03_211500_chronicle")
    set_packs(chron, {AIDA: [bandages(3)]})
    clock = chron.state["clock"]
    shown = {}

    async def give(app, pilot):
        await press(pilot, "r")
        await until(
            pilot, lambda: isinstance(getattr(app.screen, "presenter", app.screen), Trade), what="the trade panel"
        )
        shown["free"] = str(app.screen.query_one("#tradebal").render())
        await press(pilot, "down", "right")  # past the book in her hand, to the bandages
        await until(pilot, lambda: isinstance(app.screen, Count), what="how many")
        app.screen.query_one("#countin").value = "2"
        await press(pilot, "enter")
        await until(pilot, lambda: isinstance(app.screen, Trade))
        await press(pilot, "enter")
        await until(pilot, lambda: not isinstance(app.screen, Trade))
        await quit_app(app, pilot)

    play(monkeypatch, tmp_path, chron, give)
    assert "free" in shown["free"]
    done = W.Chronicle.load(chron.folder)
    assert names(done.fresh(AIDA))[-1] == ("bandage", 1) and names(done.fresh(ZOIE)) == [("bandage", 2)]
    assert R.money_carried(done.fresh(AIDA)) == 0 and done.state["clock"] == clock
    assert len(trades(chron.folder)) == 1
    assert W.narration(done.entries)[-1] == "Aida Grassi gives two bandages to Zoie Ross."
