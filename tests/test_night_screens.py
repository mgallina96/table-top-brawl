"""Night on the fight screen (the `night-that-matters` change): sleepers in a peaceful place, a shop shut for the
night, a fight that starts in the dark.

The world is tests/tavern.py's tavern, its barman (Luz Avalos, at 12,5) `asleep` at night; the party walks in with
the clock at 31 (a night). Every app the world's loop opens runs through test_campaign_screens' `scripted()`. The
rules are tested in tests/test_night.py.
"""

from __future__ import annotations

import copy

import pytest

from fights.present.map import draw as PM_DRAW
from fights import fight as F
from fights.engine import resolve as R
from fights.engine import world as W
from tavern import TAVERN, VINCE, at_the_npc_tavern, at_the_tavern, tavern_world
from loop_scripts import argv, world_scripted
from test_peace_screens import BARMAN, BOUNCER, BY_THE_BAR, BY_THE_BOUNCER, no_rolls, quit_app, walk, walk_in
from fight_harness import press, settled, until
from fights.present.world.peace import Talk
from fights.present.scenario import Slots


AIDA = "aida_grassi"
FOLDER = "2026-11-03_231500_chronicle"


def night_door(tmp_path, *, clock: int = 31) -> W.Chronicle:
    """The tavern world with its barman asleep at night, the party at the door with the clock at `clock`."""
    sc = copy.deepcopy(TAVERN)
    sc["fighters"][0]["night"] = "asleep"
    chron = at_the_tavern(tmp_path, folder=tmp_path / "logs" / FOLDER, world=tavern_world(tmp_path, sc))
    chron.write({"op": W.RECONCILE, "by": W.DM, "changes": {"clock": clock}})
    return chron


def play(monkeypatch, tmp_path, chron: W.Chronicle, *scripts) -> list:
    seen = world_scripted(monkeypatch, [walk_in, *scripts])
    argv(monkeypatch, tmp_path, "--resume", chron.folder)
    assert F.main() == 0
    return seen


def notes_of(app) -> list[str]:
    """The app's notifications from now on, as a list it fills."""
    notes: list[str] = []
    app.notify = lambda message, **_kw: notes.append(str(message))
    return notes


def test_asleep_behind_the_bar_on_the_screen(monkeypatch, tmp_path):
    chron = night_door(tmp_path)
    shown = {}

    async def look(app, pilot):
        no_rolls(app)
        barman = app.by_id(BARMAN)
        shown["prone"] = R.has(barman, "prone") and R.st(barman).get("asleep")
        shown["dark"] = R.DARK in app.session.state.env
        await walk(app, pilot, AIDA, BY_THE_BAR)
        shown["partners"] = [R.fid(o) for o in app.trade_partners(app.actor)]
        text = PM_DRAW.map_text(app.grid, app.chars)
        i = 5 * (2 * app.grid["w"] + 1) + 2 * 12  # the barman's cell, 12,5: two characters a cell, a line a row
        shown["label"] = text.plain[i : i + 2]
        await quit_app(app, pilot)

    play(monkeypatch, tmp_path, chron, look)
    assert shown["prone"] and shown["dark"]
    assert BARMAN not in shown["partners"]
    assert shown["label"] == "Lz"  # Luz Avalos asleep: her initial and a "z"


def test_woken_by_a_word(monkeypatch, tmp_path):
    chron = night_door(tmp_path)
    shown = {}

    async def chat(app, pilot):
        no_rolls(app)
        await walk(app, pilot, AIDA, BY_THE_BAR)
        await press(pilot, "y")
        await until(pilot, lambda: isinstance(app.screen, Talk), what="the greeting")
        shown["greeting"] = app.screen.greeting["text"]
        shown["awake"] = not R.st(app.by_id(BARMAN)).get("asleep") and not R.has(app.by_id(BARMAN), "prone")
        await press(pilot, "escape")
        await settled(pilot)
        shown["said"] = list(app.summaries)
        await press(pilot, "u")
        await settled(pilot)
        shown["undone"] = R.st(app.by_id(BARMAN)).get("asleep") and R.has(app.by_id(BARMAN), "prone")
        shown["ops"] = [e["op"] for e in app.step.chron.entries[-1:]]
        await quit_app(app, pilot)

    play(monkeypatch, tmp_path, chron, chat)
    assert shown["greeting"] == "What'll it be?" and shown["awake"]
    assert "[The barman wakes up.]" in shown["said"]
    assert shown["undone"] and shown["ops"] == [W.ENTER]


def test_the_wake_in_the_chronicle(monkeypatch, tmp_path):
    chron = night_door(tmp_path)

    async def chat(app, pilot):
        no_rolls(app)
        await walk(app, pilot, AIDA, BY_THE_BAR)
        await press(pilot, "y")
        await until(pilot, lambda: isinstance(app.screen, Talk), what="the greeting")
        await press(pilot, "escape")
        await settled(pilot)
        await quit_app(app, pilot)

    play(monkeypatch, tmp_path, chron, chat)
    last = W.Chronicle.load(chron.folder).entries[-1]
    assert (last["op"], last["preset"], last["how"], last["fighter"]) == (W.WAKE, "barman", W.WOKEN_BY_TALK, AIDA)


def test_caught_napping(monkeypatch, tmp_path):
    chron = night_door(tmp_path)
    shown = {}

    async def punch(app, pilot):
        from fights.engine import dice as D  # noqa: PLC0415

        app.auto = set()
        await walk(app, pilot, AIDA, BY_THE_BOUNCER)
        app.dice = D.Scripted({"attack": 9}, otherwise=D.Dice(5))
        await press(pilot, "F")
        app.actions.set_target(BOUNCER)
        app.action_id = "jab"
        app.actions.rebuild_actions()
        await press(pilot, "x")
        await until(pilot, lambda: not app.in_peace and not app.opening)
        barman = R.st(app.by_id(BARMAN))
        shown["barman"] = (barman.get("asleep"), "prone" in barman["conditions"], barman["conditions"].get("dazed"))
        shown["said"] = [e["text"] for e in app.session.entries if e["op"] == "say"]
        await quit_app(app, pilot)

    play(monkeypatch, tmp_path, chron, punch)
    assert shown["barman"] == (None, True, 1)
    assert "The barman wakes with a start." in shown["said"]
    ops = [(e["op"], e.get("how")) for e in W.Chronicle.load(chron.folder).entries[-2:]]
    assert ops == [(W.BRAWL, "attack"), (W.WAKE, W.WOKEN_BY_FIGHT)]


def test_resumed_in_the_night(monkeypatch, tmp_path):
    chron = night_door(tmp_path)
    shown = {}

    async def stroll(app, pilot):
        await walk(app, pilot, AIDA, (8, 9))
        await quit_app(app, pilot)

    play(monkeypatch, tmp_path, chron, stroll)

    async def back(app, pilot):
        barman = app.by_id(BARMAN)
        shown["asleep"] = R.st(barman).get("asleep") and R.has(barman, "prone")
        shown["peace"] = app.in_peace
        await quit_app(app, pilot)

    world_scripted(monkeypatch, [back])
    argv(monkeypatch, tmp_path, "--resume", chron.folder)
    assert F.main() == 0
    assert shown["asleep"] and shown["peace"]


def test_closed_for_the_night_on_the_screen(monkeypatch, tmp_path):
    chron = at_the_npc_tavern(tmp_path, [VINCE], folder=tmp_path / "logs" / FOLDER)
    chron.write({"op": W.RECONCILE, "by": W.DM, "changes": {"clock": 31}})
    shown = {}

    async def shop(app, pilot):
        no_rolls(app)
        notes = notes_of(app)
        await walk(app, pilot, AIDA, BY_THE_BAR)
        vince = next(o for o in app.trade_partners(app.actor) if o["name"] == "Vince")
        app.open_trade(app.actor, vince)
        await settled(pilot)
        shown["notes"] = list(notes)
        shown["screen"] = type(app.screen).__name__
        await press(pilot, "y")
        await until(pilot, lambda: isinstance(app.screen, Talk), what="the talk screen")
        ol = app.screen.query_one("#talkchoices")
        shown["sale"] = next(
            (str(o.prompt), o.disabled)
            for o in (ol.get_option_at_index(i) for i in range(ol.option_count))
            if str(o.prompt).startswith("What's for sale?")
        )
        await press(pilot, "escape")
        await quit_app(app, pilot)

    play(monkeypatch, tmp_path, chron, shop)
    assert shown["notes"] == ["Vince has shut up shop for the night."] and shown["screen"] != "TradeScreen"
    assert shown["sale"] == ("What's for sale?  (Vince has shut up shop for the night.)", True)


def test_a_night_in_the_alley(monkeypatch, tmp_path):
    chron = at_the_tavern(tmp_path, folder=tmp_path / "logs" / FOLDER, world=tavern_world(tmp_path))
    chron.write({"op": W.RECONCILE, "by": W.DM, "changes": {"at": {"map": "town", "cell": [3, 2]}, "clock": 3}})
    shown = {}

    async def enter(app, pilot):
        await press(pilot, "e")
        await until(pilot, lambda: isinstance(app.screen, Slots))
        await settled(pilot)
        await press(pilot, "enter")

    async def look(app, pilot):
        shown["env"] = set(app.session.state.env)
        await quit_app(app, pilot)

    world_scripted(monkeypatch, [enter, look])
    argv(monkeypatch, tmp_path, "--resume", chron.folder)
    assert F.main() == 0
    assert R.DARK in shown["env"]
