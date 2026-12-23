"""Peaceful places on the fight screen (PeaceApp), from the peace-mode, fight-screen, chronicles and scenarios specs.

Every app the world's loop opens runs through test_campaign_screens' `scripted()`. The world is tests/tavern.py's:
the chronicle starts in tmp_path's logs folder at the tavern's door, then fight.main() resumes it; the world screen's
`e` walks the whole party in (no slot screen). Aida Grassi and Zoie Ross start in the zone 2,7 to 4,8; the barman
(Luz Avalos, passive) stands at 12,5, the bouncer (Pete Rammer, defensive) at 10,14 by the door (11,15)."""

from __future__ import annotations

import copy

import pytest

from fights.present.world.peace import PeaceFight
from fights.present.world.screen import WorldScreen
from fights.present.fight import setup as PF_SETUP
from fights.present.world import peace as PW_PEACE
from fights import fight as F
from fights.engine import dice as D
from fights.engine import paths
from fights.engine import peace as PC
from fights.engine import resolve as R
from fights.engine import world as W
from tavern import BAR_EXIT, BEHIND_THE_COUNTER, TAVERN, at_the_tavern, tavern_world, write
from loop_scripts import argv, world_scripted
from fight_harness import press, settled, until
from fights.present.world.peace import Talk
from fights.present.fight.screen import FightPresenter
from fights.present.scenario import Slots


AIDA, ZOIE = "aida_grassi", "zoie_ross"
BARMAN, BOUNCER = "luz_avalos", "pete_rammer"
BY_THE_BAR = (12, 6)  # next to the barman
BY_THE_BOUNCER = (10, 13)
KIT = {"name": "first aid kit", "tags": ["light", "consumable"], "uses": 3, "use": {"mend": 1, "remove": ["bleeding"]}}


def door(tmp_path) -> W.Chronicle:
    return at_the_tavern(tmp_path, folder=tmp_path / "logs" / "2026-11-02_201500_chronicle")


async def walk_in(app, pilot):
    """The world screen: `e` at the tavern's door."""
    await press(pilot, "e")


def fight_of(app):
    """The peaceful place's presenter: the harness's presenter itself."""
    return app


def cell(app, fid: str) -> tuple:
    return tuple(R.position(fight_of(app).by_id(fid)))


async def walk(app, pilot, fid: str, to: tuple) -> None:
    """In peace: `fid` highlighted, then walked to `to` (Enter on the map, through the board)."""
    fight = fight_of(app)
    fight.select_party(fid)
    fight.board.map_pick(to)
    if fight is not app:
        app.redrawn()
    await settled(pilot)


def no_rolls(app) -> None:
    fight_of(app).dice = D.Scripted({})  # any roll in peace fails the test


def play(monkeypatch, tmp_path, chron: W.Chronicle, *scripts) -> list:
    seen = world_scripted(monkeypatch, [walk_in, *scripts])
    argv(monkeypatch, tmp_path, "--resume", chron.folder)
    assert F.main() == 0
    return seen


async def quit_app(app, pilot):
    await press(pilot, "ctrl+q")


async def start_trouble(app, pilot):
    """A fight broken out by the trigger zone, nobody on the AI (the turns wait for the player)."""
    app.auto = set()
    app.dice = D.Scripted({}, otherwise=D.Dice(3))
    await walk(app, pilot, AIDA, BEHIND_THE_COUNTER)
    await until(pilot, lambda: not app.in_peace)


# =========================================================================== peace


def test_walking_into_the_bar(monkeypatch, tmp_path):
    chron = door(tmp_path)
    shown = {}

    async def look(app, pilot):
        shown["peace"] = app.in_peace
        shown["placed"] = {R.fid(c): R.position(c) for c in app.chars}
        shown["keys"] = dict(app.init_keys)
        await quit_app(app, pilot)

    seen = play(monkeypatch, tmp_path, chron, look)
    assert [type(a) for a in seen] == [WorldScreen, PeaceFight]
    assert shown["peace"] and shown["keys"] == {}
    assert set(shown["placed"]) == {AIDA, ZOIE, BARMAN, BOUNCER} and all(shown["placed"].values())
    log = (W.Chronicle.load(chron.folder).place_folder() / PF_SETUP.LOG_FILE).read_text(encoding="utf-8")
    assert "initiative" not in log.lower()
    last = W.Chronicle.load(chron.folder).entries[-1]
    assert last["op"] == W.ENTER and last["fighters"] == [AIDA, ZOIE]


def test_a_straight_place_is_unchanged(monkeypatch, tmp_path):
    chron = door(tmp_path)
    for c in ((4, 5), (3, 2)):
        assert chron.do({"op": W.MOVE, "to": list(c)}) is None
    shown = {}

    async def enter(app, pilot):
        await press(pilot, "e")
        await until(pilot, lambda: isinstance(app.screen, Slots))
        shown["slots"] = True
        await press(pilot, "ctrl+q")

    world_scripted(monkeypatch, [enter])
    argv(monkeypatch, tmp_path, "--resume", chron.folder)
    assert F.main() == 0
    assert shown["slots"]


def test_across_the_room_and_back(monkeypatch, tmp_path):
    chron = door(tmp_path)
    shown = {}

    async def stroll(app, pilot):
        no_rolls(app)
        npcs = cell(app, BARMAN), cell(app, BOUNCER)
        entries = len(app.step.chron.entries)
        for to in ((8, 9), (15, 12), (5, 12)):
            await walk(app, pilot, AIDA, to)
        await walk(app, pilot, ZOIE, (6, 12))
        shown["at"] = cell(app, AIDA), cell(app, ZOIE)
        shown["npcs"] = (cell(app, BARMAN), cell(app, BOUNCER)) == npcs
        shown["chronicle"] = len(app.step.chron.entries) - entries
        shown["peace"], shown["order"] = app.in_peace, dict(app.init_keys)
        await quit_app(app, pilot)

    play(monkeypatch, tmp_path, chron, stroll)
    assert shown["at"] == ((5, 12), (6, 12)) and shown["npcs"] and shown["chronicle"] == 0
    assert shown["peace"] and shown["order"] == {}


def test_not_through_a_wall_on_the_screen(monkeypatch, tmp_path):
    chron = door(tmp_path)
    shown = {}

    async def bump(app, pilot):
        before = cell(app, AIDA)
        app.select_party(AIDA)
        shown["why"] = app.walk((0, 0))
        shown["still"] = cell(app, AIDA) == before
        await quit_app(app, pilot)

    play(monkeypatch, tmp_path, chron, bump)
    assert shown["why"] and shown["still"]


def test_a_kit_at_the_bar(monkeypatch, tmp_path):
    chron = door(tmp_path)
    shown = {}

    async def tend(app, pilot):
        no_rolls(app)
        await walk(app, pilot, AIDA, (5, 9))
        await walk(app, pilot, ZOIE, (6, 9))
        app.session.edit(ZOIE)["holding"] = copy.deepcopy(KIT)
        aida = app.session.edit(AIDA)
        aida["knockdowns"], aida["conditions"]["wounded"] = 1, None
        app.session.save()
        app.select_party(ZOIE)
        app.actions.set_target(AIDA)
        app.action_id = "use_item_on"
        app.actions.rebuild_actions()
        await press(pilot, "x")
        await settled(pilot)
        shown["knockdowns"] = R.st(app.by_id(AIDA)).get("knockdowns", 0)
        shown["peace"], shown["order"] = app.in_peace, dict(app.init_keys)
        await quit_app(app, pilot)

    play(monkeypatch, tmp_path, chron, tend)
    assert shown["knockdowns"] == 0 and shown["peace"] and shown["order"] == {}


def test_no_jab_in_peace(monkeypatch, tmp_path):
    chron = door(tmp_path)
    shown = {}

    async def look(app, pilot):
        listed = app.listed_actions(app.actor)
        shown["ids"] = [a["id"] for a in listed]
        shown["peaceful"] = all(PC.peaceful(a) for a in listed)
        await quit_app(app, pilot)

    play(monkeypatch, tmp_path, chron, look)
    assert "jab" not in shown["ids"] and "pick_up" in shown["ids"]
    assert shown["peaceful"]


def test_peace_leaves_the_fights_letters_alone(monkeypatch, tmp_path):
    """keyboard, "Peace leaves the fight's letters alone": `F` in peace adds and removes fighters, `P` picks a fight."""
    chron = door(tmp_path)
    shown = {}

    async def look(app, pilot):
        app.auto = set()
        await press(pilot, "F")
        shown["F"] = type(app.harness.presenter).__name__
        await press(pilot, "escape", "P")
        shown["P"] = "jab" in [a["id"] for a in app.listed_actions(app.actor)]
        await quit_app(app, pilot)

    play(monkeypatch, tmp_path, chron, look)
    assert shown == {"F": "RosterDialog", "P": True}


def test_a_punch_at_the_bar(monkeypatch, tmp_path):
    chron = door(tmp_path)
    shown = {}

    async def punch(app, pilot):
        app.auto = set()
        await walk(app, pilot, AIDA, BY_THE_BOUNCER)
        app.dice = D.Scripted({"attack": 9}, otherwise=D.Dice(5))
        await press(pilot, "P")
        shown["listed"] = "jab" in [a["id"] for a in app.listed_actions(app.actor)]
        app.actions.set_target(BOUNCER)
        app.action_id = "jab"
        app.actions.rebuild_actions()
        await press(pilot, "x")
        await until(pilot, lambda: not app.in_peace and not app.opening)
        shown["first"] = next(e for e in app.session.entries if e["op"] == "act")["command"]
        shown["provoked"] = R.provoked_by(app.by_id(BOUNCER))
        shown["keys"] = set(app.init_keys)
        await quit_app(app, pilot)

    play(monkeypatch, tmp_path, chron, punch)
    assert shown["listed"]
    assert shown["first"]["actor"] == AIDA and shown["first"]["action"] == "jab"
    assert shown["provoked"] == [AIDA] and shown["keys"] == {AIDA, ZOIE, BARMAN, BOUNCER}
    last = W.Chronicle.load(chron.folder).entries[-1]
    assert last["op"] == W.BRAWL and last["fighter"] == AIDA and last["how"] == PC.ATTACK


def test_behind_the_counter(monkeypatch, tmp_path):
    chron = door(tmp_path)
    shown = {}

    async def trespass(app, pilot):
        await start_trouble(app, pilot)
        shown["said"] = list(app.summaries)
        shown["keys"] = len(app.init_keys)
        await quit_app(app, pilot)

    play(monkeypatch, tmp_path, chron, trespass)
    assert "[That's staff only.]" in shown["said"] and shown["keys"] == 4
    last = W.Chronicle.load(chron.folder).entries[-1]
    assert last["op"] == W.BRAWL and last["how"] == PC.TRIGGER and last["text"] == "That's staff only."


def test_the_bouncer_goes_down(monkeypatch, tmp_path):
    chron = door(tmp_path)
    shown = {}

    async def calm(app, pilot):
        await start_trouble(app, pilot)
        where = cell(app, BOUNCER)
        bouncer = app.session.edit(BOUNCER)
        bouncer["hp"], bouncer["conditions"]["down"] = 0, None
        app.session.save()
        assert app.scenario_tick()
        await until(pilot, lambda: app.in_peace)
        shown["where"] = cell(app, BOUNCER) == where
        shown["barman"] = PC.up(app.by_id(BARMAN))
        await quit_app(app, pilot)

    play(monkeypatch, tmp_path, chron, calm)
    assert shown["where"] and shown["barman"]
    again = W.Chronicle.load(chron.folder)
    assert again.entries[-1]["op"] == W.CALM and again.state["current"]["place"] == "tavern"


def test_thrown_out(monkeypatch, tmp_path):
    chron = door(tmp_path)

    async def lose(app, pilot):
        await start_trouble(app, pilot)
        for n in (AIDA, ZOIE):
            s = app.session.edit(n)
            s["hp"], s["conditions"]["down"] = 0, None
        app.session.save()
        assert app.scenario_tick()
        await until(pilot, lambda: app.over and app.sc.outcome)
        await press(pilot, "enter")

    seen = play(monkeypatch, tmp_path, chron, lose, quit_app)
    assert [type(a) for a in seen] == [WorldScreen, PeaceFight, WorldScreen]
    again = W.Chronicle.load(chron.folder)
    assert again.state["current"] is None and again.state["history"][-1]["result"] == "lose"
    assert again.state["at"] == {"map": "town", "cell": [8, 3]} and "tavern" in again.state["places"]
    assert again.state["status"][AIDA]["stamina"] == again.state["status"][AIDA]["max_stamina"]  # settled


def test_out_the_door(monkeypatch, tmp_path):
    chron = door(tmp_path)

    async def leave(app, pilot):
        no_rolls(app)
        await walk(app, pilot, AIDA, BAR_EXIT)
        await press(pilot, "L")

    seen = play(monkeypatch, tmp_path, chron, leave, quit_app)
    assert [type(a) for a in seen] == [WorldScreen, PeaceFight, WorldScreen]
    again = W.Chronicle.load(chron.folder)
    assert again.entries[-1]["op"] == W.LEAVE_PLACE and again.state["at"] == {"map": "town", "cell": [8, 3]}
    assert again.why_not({"op": W.ENTER, "entry": "tavern_door"}) is None


def test_not_while_fighting(monkeypatch, tmp_path):
    chron = door(tmp_path)
    shown = {}

    async def stuck(app, pilot):
        await start_trouble(app, pilot)
        await press(pilot, "L")
        shown["running"] = app.is_running and not app.in_peace
        await press(pilot, "P", "B", "n")  # outside peace they do nothing
        shown["focus"] = app.focused
        await quit_app(app, pilot)

    play(monkeypatch, tmp_path, chron, stuck)
    assert shown["running"] and shown["focus"] == "actions"
    assert W.Chronicle.load(chron.folder).entries[-1]["op"] == W.BRAWL


def test_a_quiet_visit_on_the_screen(monkeypatch, tmp_path):
    chron = door(tmp_path)
    before = len(chron.entries)

    async def stroll_out(app, pilot):
        no_rolls(app)
        await walk(app, pilot, ZOIE, (9, 10))
        await walk(app, pilot, AIDA, BAR_EXIT)
        await press(pilot, "L")

    play(monkeypatch, tmp_path, chron, stroll_out, quit_app)
    assert [e["op"] for e in W.Chronicle.load(chron.folder).entries[before:]] == [W.ENTER, W.LEAVE_PLACE]


# =========================================================================== talking


async def talk_to(app, pilot, choice: int) -> None:
    await press(pilot, "y")
    await until(pilot, lambda: isinstance(app.screen, Talk))
    await settled(pilot)
    for _ in range(choice):
        await press(pilot, "down")
    await press(pilot, "enter")
    await until(pilot, lambda: not isinstance(app.screen, Talk))


def test_a_word_with_the_barman(monkeypatch, tmp_path):
    chron = door(tmp_path)
    shown = {}

    async def chat(app, pilot):
        no_rolls(app)
        await walk(app, pilot, AIDA, BY_THE_BAR)
        await press(pilot, "y")
        await until(pilot, lambda: isinstance(app.screen, Talk))
        shown["greeting"] = app.screen.greeting["text"]
        await press(pilot, "enter")
        await until(pilot, lambda: not isinstance(app.screen, Talk))
        shown["peace"] = app.in_peace
        await quit_app(app, pilot)

    play(monkeypatch, tmp_path, chron, chat)
    assert shown["greeting"] == "What'll it be?" and shown["peace"]
    last = W.Chronicle.load(chron.folder).entries[-1]
    assert (last["op"], last["fighter"], last["preset"], last["choice"]) == (W.TALK, AIDA, "barman", 0)


def test_words_turn_to_blows(monkeypatch, tmp_path):
    chron = door(tmp_path)
    shown = {}

    async def insult(app, pilot):
        app.auto = set()
        await walk(app, pilot, AIDA, BY_THE_BOUNCER)
        app.dice = D.Scripted({}, otherwise=D.Dice(2))
        await talk_to(app, pilot, 0)
        await until(pilot, lambda: not app.in_peace)
        shown["keys"] = set(app.init_keys)
        shown["attitude"] = app.attitudes.get(BOUNCER)
        await quit_app(app, pilot)

    play(monkeypatch, tmp_path, chron, insult)
    assert shown["keys"] == {AIDA, ZOIE, BARMAN, BOUNCER} and shown["attitude"] == "aggressive"
    ops = [e["op"] for e in W.Chronicle.load(chron.folder).entries[-2:]]
    assert ops == [W.TALK, W.BRAWL]


# =========================================================================== undo and resume


def test_put_it_back(monkeypatch, tmp_path):
    chron = door(tmp_path)
    shown = {}

    async def grab(app, pilot):
        no_rolls(app)
        await walk(app, pilot, AIDA, (6, 8))
        app.session.edit(AIDA)["holding"] = None  # empty hands
        app.session.save()
        app.action_id = "pick_up"
        app.actions.rebuild_actions()
        await settled(pilot)
        await press(pilot, "x")
        await settled(pilot)
        shown["took"] = [o["name"] for o in app.session.state.ground]
        shown["entry"] = app.step.chron.entries[-1]["op"]
        await press(pilot, "u")
        await settled(pilot)
        shown["ground"] = [(o["name"], tuple(o["at"])) for o in app.session.state.ground]
        await quit_app(app, pilot)

    play(monkeypatch, tmp_path, chron, grab)
    assert shown["took"] == [] and shown["entry"] == W.TAKE
    assert shown["ground"] == [("beer bottle", (6, 7))]
    assert W.TAKE not in [e["op"] for e in W.Chronicle.load(chron.folder).entries]


def test_quit_in_peace(monkeypatch, tmp_path):
    chron = door(tmp_path)
    shown = {}

    async def stroll(app, pilot):
        await walk(app, pilot, AIDA, BY_THE_BAR)
        await quit_app(app, pilot)

    play(monkeypatch, tmp_path, chron, stroll)

    async def back(app, pilot):
        shown["kind"], shown["peace"], shown["at"] = type(app), app.in_peace, cell(app, AIDA)
        await quit_app(app, pilot)

    world_scripted(monkeypatch, [back])
    argv(monkeypatch, tmp_path, "--resume", chron.folder)
    assert F.main() == 0
    assert shown["kind"] is PW_PEACE.PeaceFight and shown["peace"] and shown["at"] == BY_THE_BAR


def test_quit_mid_brawl(monkeypatch, tmp_path):
    chron = door(tmp_path)
    shown = {}

    async def brawl(app, pilot):
        await start_trouble(app, pilot)
        app.sc.round = 2
        app.save_settings()
        await quit_app(app, pilot)

    play(monkeypatch, tmp_path, chron, brawl)

    async def back(app, pilot):
        shown["peace"], shown["round"] = app.in_peace, app.round_no
        await quit_app(app, pilot)

    world_scripted(monkeypatch, [back])
    argv(monkeypatch, tmp_path, "--resume", chron.folder)
    assert F.main() == 0
    assert not shown["peace"] and shown["round"] == 2


def test_the_grudge_on_the_screen(monkeypatch, tmp_path):
    chron = door(tmp_path)
    enter = {"op": W.ENTER, "entry": "tavern_door", "fighters": chron.living(), "peace": True, "name": "The Tavern"}
    assert chron.do(enter) is None
    facts = PC.empty_facts() | {"hostile": ["bouncer"]}
    chron.peace_do(W.LEAVE_PLACE, statuses={n: chron.fresh(n) for n in chron.living()}, facts=facts)
    shown = {}

    async def look(app, pilot):
        app.auto = set()
        shown["peace"] = app.in_peace
        shown["bouncer"] = cell(app, BOUNCER), R.st(app.by_id(BOUNCER))["hp"] == R.st(app.by_id(BOUNCER))["max_hp"]
        shown["attitude"] = app.attitudes.get(BOUNCER)
        await quit_app(app, pilot)

    play(monkeypatch, tmp_path, chron, look)
    assert not shown["peace"] and shown["bouncer"] == ((10, 14), True) and shown["attitude"] == "aggressive"
    assert [e for e in W.Chronicle.load(chron.folder).entries if e["op"] == W.BRAWL][-1]["how"] == PC.GRUDGE


# =========================================================================== a scenario played on its own


def test_played_as_a_straight_fight(monkeypatch, tmp_path):
    path = write(tmp_path / "scenarios" / "tavern.json", copy.deepcopy(TAVERN))
    shown = {}

    async def look(app, pilot):
        await settled(pilot)
        shown["kind"], shown["keys"] = type(app), len(app.init_keys)
        shown["peace"] = app.sc.peace
        await quit_app(app, pilot)

    world_scripted(monkeypatch, [look])
    argv(
        monkeypatch,
        tmp_path,
        "--scenario",
        path,
        paths.DATA / "fighters" / "aida_grassi.json",
        paths.DATA / "fighters" / "zoie_ross.json",
    )
    assert F.main() == 0
    assert shown["kind"] is FightPresenter and shown["keys"] == 4 and not shown["peace"]
