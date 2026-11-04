"""The world's people on the fight screen's peaceful place (npcs-and-shops): the dialogue on the talk screen, the
shop's prices and the haggle key in the trade panel, a companion who joins, a rumour taken back.

The world is tests/tavern.py's tavern with Vince (the barman, a shop and a dialogue) and Dez (the bouncer, who joins
when asked); the rules are tested in tests/test_npcs.py. Vince stands at 12,5 (talked to from 12,6), Dez at 10,14
(from 10,13).
"""

from __future__ import annotations

import copy

import pytest

from fights import fight as F
from fights.engine import dice as D
from fights.engine import resolve as R
from fights.engine import world as W
from fights.ui.fight import peace as FP
from fights.ui.fight import trade as FTR
from tavern import DEZ, VINCE, at_the_npc_tavern
from loop_scripts import argv, world_scripted
from test_peace_screens import BY_THE_BAR, BY_THE_BOUNCER, no_rolls, quit_app, walk, walk_in
from test_trade import money
from fight_harness import press, settled, until
from fights.present.world.trade import Trade
from fights.present.world.peace import Talk


AIDA, ZOIE, VINCE_ID, DEZ_ID = "aida_grassi", "zoie_ross", "vince", "dez"


def door(tmp_path, npcs=(VINCE, DEZ), aida_money: int | None = None) -> W.Chronicle:
    chron = at_the_npc_tavern(tmp_path, npcs, folder=tmp_path / "logs" / "2026-11-03_221500_chronicle")
    if aida_money is not None:
        statuses = {n: copy.deepcopy(chron.fresh(n)) for n in chron.living()}
        statuses[AIDA]["pack"] = [money(aida_money)]
        chron.write({"op": W.RECONCILE, "by": W.DM, "changes": {"status": statuses}})
    return chron


def play(monkeypatch, tmp_path, chron: W.Chronicle, *scripts) -> list:
    seen = world_scripted(monkeypatch, [walk_in, *scripts])
    argv(monkeypatch, tmp_path, "--resume", chron.folder)
    assert F.main() == 0
    return seen


async def talk_to(app, pilot, cell=BY_THE_BAR) -> None:
    """Aida walks next to someone and talks (`y`): the talk screen open."""
    no_rolls(app)
    await walk(app, pilot, AIDA, cell)
    await press(pilot, "y")
    await until(pilot, lambda: isinstance(app.screen, Talk), what="the talk screen")


def options(app) -> list[tuple[str, bool]]:
    ol = app.screen.query_one("#talkchoices")
    return [(str(ol.get_option_at_index(i).prompt), ol.get_option_at_index(i).disabled) for i in range(ol.option_count)]


async def choose(app, pilot, text: str) -> None:
    """The talk screen's choice starting with `text` taken (Enter on it)."""
    k = next(i for i, (t, _) in enumerate(options(app)) if t.startswith(text))
    app.screen.query_one("#talkchoices").highlighted = k
    await press(pilot, "enter")
    await settled(pilot)


def talks(folder) -> list[dict]:
    return [e for e in W.Chronicle.load(folder).entries if e["op"] == W.TALK]


def test_a_greyed_choice(monkeypatch, tmp_path):
    v = copy.deepcopy(VINCE)
    v["dialogue"]["nodes"][0]["choices"].append({"text": "A round for the house.", "needs": {"money": 10}})
    chron = door(tmp_path, [v, DEZ], aida_money=4)
    shown = {}

    async def look(app, pilot):
        await talk_to(app, pilot)
        shown["text"] = str(app.screen.query_one("#talktext").render())
        shown["options"] = options(app)
        await press(pilot, "escape")
        await quit_app(app, pilot)

    play(monkeypatch, tmp_path, chron, look)
    assert "What'll it be?" in shown["text"] and "Vince" in shown["text"]
    assert shown["options"][-1] == ("A round for the house.  (you don't have the money)", True)
    assert [d for _, d in shown["options"][:3]] == [False, False, False]


def test_a_rumour_and_thanks(monkeypatch, tmp_path):
    chron = door(tmp_path)
    shown = {}

    async def ask(app, pilot):
        await talk_to(app, pilot)
        await choose(app, pilot, "Seen anything odd?")
        await until(pilot, lambda: isinstance(app.screen, Talk), what="the rumour")
        shown["rumour"] = str(app.screen.query_one("#talktext").render())
        await choose(app, pilot, "Thanks.")
        shown["peace"] = app.in_peace
        await quit_app(app, pilot)

    play(monkeypatch, tmp_path, chron, ask)
    assert "Dogs." in shown["rumour"] and shown["peace"]
    assert [t["choice"] for t in talks(chron.folder)] == ["Seen anything odd?", "Thanks."]
    assert W.Chronicle.load(chron.folder).state["flags"] == ["heard_about_alley"]


def test_taking_back_a_rumour(monkeypatch, tmp_path):
    chron = door(tmp_path)

    async def ask_and_undo(app, pilot):
        await talk_to(app, pilot)
        await choose(app, pilot, "Seen anything odd?")
        await press(pilot, "escape")
        await settled(pilot)
        await press(pilot, "u")
        await settled(pilot)
        await quit_app(app, pilot)

    play(monkeypatch, tmp_path, chron, ask_and_undo)
    assert talks(chron.folder) == [] and W.Chronicle.load(chron.folder).state["flags"] == []


async def to_the_shop(app, pilot) -> None:
    await talk_to(app, pilot)
    await choose(app, pilot, "What's for sale?")
    await until(pilot, lambda: isinstance(app.screen, Trade), what="the trade panel")


def right_column(app) -> list[str]:
    right = app.screen.query_one("#traderight")
    return [str(right.get_option_at_index(i).prompt) for i in range(right.option_count)]


def test_lets_see_and_haggle(monkeypatch, tmp_path):
    chron = door(tmp_path, aida_money=20)
    shown = {}

    async def shop(app, pilot):
        await to_the_shop(app, pilot)
        shown["before"] = right_column(app)
        app.step.chron.dice = D.Scripted({"haggle": 3})
        await press(pilot, "h")
        await until(pilot, lambda: str(app.screen.query_one("#trademsg").render()), what="the haggle's words")
        shown["said"] = str(app.screen.query_one("#trademsg").render())
        shown["after"] = right_column(app)
        app.step.chron.dice = D.Scripted({})
        await press(pilot, "h")
        await until(pilot, lambda: "again" in str(app.screen.query_one("#trademsg").render()), what="no more")
        shown["again"] = str(app.screen.query_one("#trademsg").render())
        await press(pilot, "b")
        app.screen.query_one("#traderight").highlighted = next(
            i for i, t in enumerate(right_column(app)) if t.startswith("painkillers")
        )
        await press(pilot, "left", "enter")
        await until(pilot, lambda: not isinstance(app.screen, Trade))
        shown["money"] = R.money_carried(R.st(app.by_id(AIDA)))
        await quit_app(app, pilot)

    play(monkeypatch, tmp_path, chron, shop)
    assert any(t.startswith("painkillers") and "8 coins" in t for t in shown["before"])
    assert any(t.startswith("painkillers") and "7 coins" in t for t in shown["after"])
    assert "better price" in shown["said"] and shown["again"] == "he won't haggle again today"
    assert shown["money"] == 13
    done = W.Chronicle.load(chron.folder)
    (haggle,) = [e for e in done.entries if e["op"] == W.HAGGLE]
    assert haggle["roll"] == 3 and haggle["met_dc"]
    (trade,) = [e for e in done.entries if e["op"] == W.TRADE]
    assert trade["partner"] == VINCE_ID and trade["npc"] and trade["paid"] == 7


def test_dez_comes_along(monkeypatch, tmp_path):
    chron = door(tmp_path)
    shown = {}

    async def ask(app, pilot):
        await talk_to(app, pilot, BY_THE_BOUNCER)
        await choose(app, pilot, "Come with us.")
        shown["party"] = list(app.party)
        shown["side"] = app.sides.get(DEZ_ID)
        await quit_app(app, pilot)

    play(monkeypatch, tmp_path, chron, ask)
    assert shown["party"] == [AIDA, ZOIE, DEZ_ID] and shown["side"] == "players"
    done = W.Chronicle.load(chron.folder)
    assert done.state["party"] == [AIDA, ZOIE, DEZ_ID] and done.state["npcs"]["dez"]["fate"] == "joined"
