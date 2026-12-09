"""fight.py: the fight on the presenter harness (tests/fight_harness.py, no app), and its main() entry point.

Sheets live in tmp_path. The app's dice are replaced with ScriptedDice before mount (`initiative()` for the
initiative d10s), so every roll is scripted by name.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from rich.text import Text
from textual.app import App
from textual.widgets import Button, DataTable, Input, OptionList, Select, Static

from fights.engine import ai as AI
from fights import fight as F
from fights.present.fight.log import STRIP_BORDER  # the strip's box: a row over and one under its lines
from fights.present.fight import screens as FD
from fights.present import kit as K
from fights.present import scenario as FSC
from fights.present.presenter import KeysPresenter
from fights.present.fight import auto as AP  # the modules that read the constants patched (moved from ui/fight/)
from fights.present.fight import log as FL
from fights.engine import paths
from fights.engine import resolve as R
from fights.engine.steps.migrate import migrate_action
from conftest import (
    Dice,
    ScriptedDice,
    action,
    always,
    initiative,
    saved_grapples,
    saved_status,
    sheet,
    spring_trap,
    state_of,
    trap_dict,
    use_library,
    Events,
    made,
    clinch,
    arrange,
)
from fight_harness import (
    RecordingFight,
    click,
    footer_keys as harness_footer_keys,
    scenario_app,
    fight_app,
    press,
    settled,
    start,
    until,
)


RecordingApp = RecordingFight  # FightPresenter keeping what it logged and notified (tests/fight_harness.py)


class LoggingFight(F.FightPresenter):
    """FightPresenter keeping what it logged (`logged`): the presenter of the adapter's tests' TextualApp."""

    def __init__(self, *args, **kw):
        self.logged: list[str] = []
        super().__init__(*args, **kw)

    def log_line(self, text, style=""):
        self.logged.append(text)
        super().log_line(text, style)


class TextualApp(F.FightApp):
    """FightApp keeping what it logged (its presenter's `logged`) and notified (`notes`): the adapter's tests
    (tui_fight), what only Textual draws. The fight is the presenter's: `app.fight.order`, `app.fight.dice = ...`."""

    PRESENTER = LoggingFight

    def __init__(self, *args, **kw):
        self.notes: list[tuple[str, str]] = []
        super().__init__(*args, **kw)

    @property
    def logged(self) -> list[str]:
        """What the fight logged."""
        return self.fight.logged

    def notify(self, message, *, severity="information", **kw):
        self.notes.append((message, severity))
        super().notify(message, severity=severity, **kw)


def textual_run(app, test, size=(180, 60)):
    """run_app() on FightApp under the Textual adapter: `await test(app, pilot)` once it has started."""
    from tui import start as tstart  # noqa: PLC0415  the adapter's tests only

    async def go():
        async with app.run_test(size=size) as pilot:
            await tstart(app, pilot, screen=F.MapPickScreen)
            await test(app, pilot)

    asyncio.run(go())
    return app


def textual_drive(chars, test, *, init=(), env="", rng=None, size=(180, 60)):
    """drive() on FightApp under the Textual adapter (tests/tui.py's waits): `await test(app, pilot)`."""
    from tui import start as tstart  # noqa: PLC0415  the adapter's tests only

    app = TextualApp(chars, env, None)
    app.fight.dice = initiative(chars, init)

    async def go():
        async with app.run_test(size=size) as pilot:
            await tstart(app, pilot)
            if rng is not None:
                app.fight.dice = rng
            await test(app, pilot)

    asyncio.run(go())
    return app


def drive(chars, test, *, init=(), env="", rng=None, tiles=None):
    """Mount the app with `init` as the initiative d10s (one per fighter, in order), then run `await test(app,
    pilot)` with `rng` as the dice when given. `tiles`: the tileset (None: by the theme; "ascii" for the drawing
    before tiles)."""
    app = RecordingApp(chars, env, None, tiles=tiles)
    app.dice = initiative(chars, init)

    async def go():
        async with app.run_test(size=(180, 60)) as pilot:
            await start(app, pilot)
            if rng is not None:
                app.dice = rng
            await test(app, pilot)

    asyncio.run(go())
    return app


def roster_of(app) -> dict:
    """The roster's lines by fighter name, in the order shown (app.roster_lines says whose (an id) each line is)."""
    out: dict = {}
    for fid, line in zip(app.roster_lines, app.roster_text.plain.split("\n")):
        if fid:
            out.setdefault(app.by_id(fid)["name"], []).append(line.rstrip())
    return out


def fight_of(app):
    """The fight presenter of `app`: a Textual app's (`app.fight`), or the harness's presenter itself."""
    return app.fight if isinstance(app, App) else app  # App, not F.FightApp: the `ran` fixture patches it


async def show_action(app, pilot, action):
    """The action listed, even a blocked one (they are folded until h shows them)."""
    ol = app.query_one("#actions", OptionList)
    if action not in [ol.get_option_at_index(i).id for i in range(ol.option_count)]:
        fight = fight_of(app)
        fight.show_blocked = True
        fight.actions.rebuild_actions()
        if fight is not app:
            app.redrawn()
        await settled(pilot)
    return ol


async def choose(app, pilot, action=None, target=None):
    fight = fight_of(app)
    if target is not None:
        fight.actions.set_target(target)
        if fight is not app:
            app.redrawn()
        await settled(pilot)
    if action is not None:
        ol = await show_action(app, pilot, action)
        ol.highlighted = ol.get_option_index(action)
        await settled(pilot)
    assert target is None or fight.target_id == target
    assert action is None or fight.action_id == action


def on_disk(c):
    return saved_status(c["_path"])


def resumable_here(*chars, **settings) -> Path:
    """The open fight's folder (where make_char() and R.save() put the statuses) as a fight to --resume: a
    fight.settings listing these sheets."""
    folder = R.CLI_FIGHT
    folder.mkdir(parents=True, exist_ok=True)
    data = {"sheets": [os.path.abspath(c["_path"]) for c in chars], "sides": {}, "lethal": {}, "env": "", **settings}
    (folder / F.SETTINGS).write_text(json.dumps(data), encoding="utf-8")
    return folder


@pytest.fixture
def duo(make_char):
    # A has the higher initiative bonus; with equal d10s A goes first
    return [make_char("A", initiative=5), make_char("B", initiative=1)]


# =========================================================================== small helpers


def test_standing(make_char):
    assert F.standing(make_char("A"))
    assert not F.standing(make_char("B", current={"hp": 0}))
    assert not F.standing(make_char("C", current={"hp": -30}))


def test_is_self():
    assert F.is_self({"target": "self"})
    assert not F.is_self({"target": "opponent"})
    assert not F.is_self({})


# =========================================================================== mount / initiative


class TestMount:
    def test_initiative_order(self, duo):
        async def t(app, pilot):
            assert app.order == ["B", "A"]  # B: 10+1=11, A: 1+5=6
            assert app.actor["name"] == "B"
            assert app.target_id == "A"
            assert "Order: B > A" in app.logged
            assert "  B: 11 (d10 10 + 1)" in app.logged
            assert "--- Turn 1: B's turn ---" in app.logged
            assert list(roster_of(app)) == ["B", "A"]
            assert app.focused == "actions"

        drive(duo, t, init=(1, 10))

    def test_initiative_tie_uses_bonus(self, duo):
        async def t(app, pilot):
            assert app.order == ["A", "B"]  # both total 6; A's bonus is higher

        drive(duo, t, init=(1, 5))

    def test_targets_list_has_opponents_and_self(self, duo):
        async def t(app, pilot):
            ids = [i for i, _ in app.query_one("#targets", F.Selector).items]
            assert ids == ["B", F.SELF]

        drive(duo, t, init=(5, 5))

    def test_actions_usable_first(self, duo):
        async def t(app, pilot):
            ol = app.query_one("#actions", OptionList)
            opts = [ol.get_option_at_index(i) for i in range(ol.option_count)]
            ids = [o.id for o in opts if o.id is not None]
            assert sorted(ids) == sorted(a["id"] for a in R.all_actions(app.actor))
            acts = {a["id"]: a for a in R.all_actions(app.actor)}
            blocked = [app.actions.check(acts[i], real=False) is not None for i in ids]
            assert blocked == sorted(blocked)  # all usable (False) before all blocked (True)
            # within a usable/blocked group: category, then name
            keys = [(b, acts[i].get("category", ""), acts[i]["name"].lower()) for b, i in zip(blocked, ids)]
            assert keys == sorted(keys)
            assert app.action_id == ids[0]

        drive(duo, t, init=(5, 5))

    def test_selection_kept_per_fighter(self, duo):
        async def t(app, pilot):
            first = app.actor["name"]
            other = "A" if first == "B" else "B"
            await choose(app, pilot, "guard")
            assert app.last_action[first] == "guard"
            app.turn = (app.turn + 1) % len(app.order)
            app.begin_turn()
            await settled(pilot)
            assert app.actor["name"] == other
            # the other fighter has no memory: falls back to the top action, not "guard"
            ol = app.query_one("#actions", OptionList)
            assert app.action_id == ol.get_option_at_index(0).id
            app.turn = (app.turn + 1) % len(app.order)
            app.begin_turn()
            await settled(pilot)
            assert app.actor["name"] == first
            assert app.action_id == "guard"
            # a remembered action that is blocked now moves the selection to the top
            app.last_action[other] = "press"  # needs a wall, none in the scene
            app.turn = (app.turn + 1) % len(app.order)
            app.begin_turn()
            await settled(pilot)
            ol = app.query_one("#actions", OptionList)
            assert app.action_id == ol.get_option_at_index(0).id != "press"
            # an id the fighter doesn't have also falls back
            app.last_action[first] = "no_such_action"
            app.turn = (app.turn + 1) % len(app.order)
            app.begin_turn()
            await settled(pilot)
            assert app.action_id == ol.get_option_at_index(0).id

        drive(duo, t, init=(5, 5))

    def test_target_kept_per_fighter(self, make_char):
        chars = [make_char(n, initiative=i) for n, i in (("A", 9), ("B", 5), ("C", 1))]

        async def wait_on(app, pilot, target):
            """Select `target`, then act with `wait` (no roll): the turn passes."""
            await choose(app, pilot, "wait", target)
            app.action_act()
            await settled(pilot)

        async def t(app, pilot):
            assert app.order == ["A", "B", "C"]
            await wait_on(app, pilot, "C")  # A
            assert app.last_target["A"] == "C"
            await wait_on(app, pilot, F.SELF)  # B
            assert app.actor["name"] == "C" and app.target_id == "A"  # no memory: the usual default
            await wait_on(app, pilot, "B")  # C
            assert app.actor["name"] == "A" and app.target_id == "C"  # back on C, not the default
            assert app.query_one("#targets", F.Selector).value == "C"
            await wait_on(app, pilot, "C")  # A
            assert app.actor["name"] == "B" and app.target_id == F.SELF  # remembered "no target"
            await wait_on(app, pilot, "A")  # B
            await wait_on(app, pilot, "B")  # C
            R.st(app.by_name("C")).update(hp=0)  # merely down: still remembered
            R.st(app.by_name("C"))["conditions"]["down"] = None
            app.turn = 0
            app.begin_turn()
            await settled(pilot)
            assert app.actor["name"] == "A" and app.target_id == "C"
            R.st(app.by_name("C"))["hp"] = -50  # dead: dropped, the usual default instead
            app.begin_turn()
            await settled(pilot)
            assert app.target_id == "B"

        drive(chars, t, init=(1, 1, 1))

    def test_dry_run_doesnt_change_the_memory(self, make_char):
        chars = [make_char(n, initiative=i) for n, i in (("A", 9), ("B", 5), ("C", 1))]

        async def t(app, pilot):
            await choose(app, pilot, "wait", "C")
            app.action_dry_run()
            await settled(pilot)
            assert "A" not in app.last_target and app.actor["name"] == "A"

        drive(chars, t, init=(1, 1, 1))

    def test_compulsion_beats_the_remembered_target(self, make_char):
        chars = [make_char(n, initiative=i) for n, i in (("A", 9), ("B", 5), ("C", 1))]

        async def t(app, pilot):
            app.last_target["A"] = "C"
            R.st(app.by_name("A"))["conditions"]["compelled"] = 2
            R.st(app.by_name("A"))["compelled"] = {
                "by": "B",
                "action": "x",
                "name": "x",
                "category": ["strike"],
                "actions": [],
                "target": "B",
                "fallback": "free",
                "resist": {"stat": "NRV", "dc": 8},
                "broken_by_damage": None,
            }
            app.begin_turn()
            await settled(pilot)
            assert app.actor["name"] == "A" and app.target_id == "B"

        drive(chars, t, init=(1, 1, 1))

    def test_leaving_forgets_the_target_memory(self, make_char):
        chars = [make_char(n, initiative=i) for n, i in (("A", 9), ("B", 5), ("C", 1), ("D", 0))]

        async def t(app, pilot):
            await choose(app, pilot, "wait", "C")
            app.action_act()
            await settled(pilot)
            assert app.last_target == {"A": "C"}
            assert app.leave("A") is None and app.last_target == {}

        drive(chars, t, init=(1, 1, 1, 1))

    def test_starts_on_first_standing_fighter(self, make_char):
        chars = [
            make_char("A", initiative=9, current={"hp": 0, "conditions": {"down": None}}),
            make_char("B", initiative=5),
            make_char("C", initiative=1),
        ]

        async def t(app, pilot):
            assert app.order == ["A", "B", "C"]
            assert app.actor["name"] == "B"
            assert app.target_id == "C"  # standing opponents come first

        drive(chars, t, init=(1, 1, 1))

    def test_down_opponent_selected_when_no_one_else(self, make_char):
        chars = [make_char("A", initiative=9), make_char("B", current={"hp": -3, "conditions": {"down": None}})]

        async def t(app, pilot):
            assert app.target_id == "B"
            assert app.query_one("#targets", F.Selector).items[0][1].plain.split(" · ")[0] == "B (down)"

        drive(chars, t, init=(1, 1))


# =========================================================================== act / dry run


class TestAct:
    def test_act_saves_and_advances(self, duo):
        async def t(app, pilot):
            await choose(app, pilot, "close_in", "B")
            app.action_act()
            await settled(pilot)
            assert R.band_between(duo[0], duo[1]) == "striking" and saved_grapples() == []
            assert "range" not in on_disk(duo[0]) and on_disk(duo[0])["stamina"] == 9
            assert app.actor["name"] == "B" and app.turn == 1
            assert any(
                line.startswith("[ACT] A moves") and "A tries: close the distance on B" in line for line in app.logged
            )
            assert "--- Turn 2: B's turn ---" in app.logged

        drive(duo, t, init=(5, 5), rng=ScriptedDice())

    @pytest.mark.tui_fight
    def test_a_jab_as_before(self, duo, fight):
        """fight-screen spec, "A jab as before": under the adapter (FightApp's screen draws FightPresenter), x on jab
        logs the jab's lines, B is up, and the fight's log and state hold the jab and its damage."""
        fight.set_range(*duo, "striking")

        async def t(app, pilot):
            assert isinstance(app.screen, F.FightScreen) and app.screen.presenter is app.fight
            await choose(app, pilot, "jab", "B")
            await press(pilot, "x")
            assert "   attack 15 (d10 9 + TEC 5 + 1 to hit) vs defense 10 (d10 5 + AGI 5)" in app.logged
            assert app.fight.actor["name"] == "B" and app.fight.turn == 1
            log = (fight.folder / "fight.commands").read_text(encoding="utf-8").splitlines()
            act = next(e for e in map(json.loads, reversed(log)) if e.get("op") == "act")
            assert (act["command"]["actor"], act["command"]["action"], act["command"]["target"]) == ("A", "jab", "B")
            assert fight.state.fighters["B"]["hp"] < 20 and on_disk(duo[1])["hp"] == fight.state.fighters["B"]["hp"]

        textual_drive(duo, t, init=(5, 5), rng=ScriptedDice({"attack": 9, "defense": 5, "damage": 1}))

    def test_turn_wraps(self, duo):
        async def t(app, pilot):
            for _ in range(2):
                await choose(app, pilot, "guard")
                app.action_act()
                await settled(pilot)
            assert app.turn == 0 and app.actor["name"] == "A"

        drive(duo, t, init=(5, 5), rng=ScriptedDice())

    def test_rolled_action_logs_rolls(self, duo):
        duo[0].session.set_range(*duo, "striking")
        for c in duo:
            c.session.save()

        async def t(app, pilot):
            await choose(app, pilot, "jab", "B")
            app.action_act()
            await settled(pilot)
            assert "   attack 15 (d10 9 + TEC 5 + 1 to hit) vs defense 10 (d10 5 + AGI 5)" in app.logged
            assert "   margin 5 -> crit, damage 5" in app.logged
            assert on_disk(duo[1])["hp"] == 15

        drive(duo, t, init=(5, 5), rng=ScriptedDice({"attack": 9, "defense": 5, "damage": 3}))

    def test_a_dazed_jab_logs_its_parts(self, duo):
        duo[0].session.set_range(*duo, "striking")
        R.st(duo[0])["conditions"]["dazed"] = 2
        for c in duo:
            c.session.save()

        async def t(app, pilot):
            await choose(app, pilot, "jab", "B")
            app.action_act()
            await settled(pilot)
            assert "   attack 11 (d10 7 + TEC 5 + 1 to hit - 2 dazed) vs defense 7 (d10 2 + AGI 5)" in app.logged
            assert any(line.startswith("   margin 4 -> hit, damage ") for line in app.logged)

        drive(duo, t, init=(5, 5), rng=ScriptedDice({"attack": 7, "defense": 2, "damage": 3}))

    def test_a_miss_logs_no_damage(self, duo):
        duo[0].session.set_range(*duo, "striking")
        for c in duo:
            c.session.save()

        async def t(app, pilot):
            await choose(app, pilot, "jab", "B")
            app.action_act()
            await settled(pilot)
            assert "   attack 7 (d10 1 + TEC 5 + 1 to hit) vs defense 14 (d10 9 + AGI 5)" in app.logged
            assert "   margin -7 -> miss" in app.logged

        drive(duo, t, init=(5, 5), rng=ScriptedDice({"attack": 1, "defense": 9}))

    def test_act_appends_one_entry_and_a_dry_run_none(self, duo, fight):
        """fight-screen spec, "Act" and "Dry run changes nothing": an act is one `act` entry of fight.commands, a dry run
        leaves the log and the state as they were."""
        log = fight.folder / "fight.commands"
        fight.set_range(*duo, "striking")

        async def t(app, pilot):
            before = log.read_text(encoding="utf-8"), fight.state
            await choose(app, pilot, "jab", "B")
            app.action_dry_run()
            await settled(pilot)
            assert (log.read_text(encoding="utf-8"), fight.state) == before
            n = len(before[0].splitlines())
            app.action_act()
            await settled(pilot)
            added = log.read_text(encoding="utf-8").splitlines()[n:]
            assert [json.loads(line)["op"] for line in added][
                0
            ] == "act"  # then its narrator line, the next turn's begin

        drive(duo, t, init=(5, 5), rng=ScriptedDice({"attack": [9, 9], "defense": [5, 5], "damage": [3, 3]}))

    def test_dry_run_changes_nothing(self, duo):
        duo[0].session.set_range(*duo, "striking")
        for c in duo:
            c.session.save()
        before = [open(c["_path"], "rb").read() for c in duo]

        async def t(app, pilot):
            mem = json.dumps([R.st(c) for c in duo])
            await choose(app, pilot, "jab", "B")
            app.action_dry_run()
            await settled(pilot)
            assert json.dumps([R.st(c) for c in duo]) == mem
            assert app.turn == 0 and app.actor["name"] == "A"
            assert any(line.startswith("[DRY RUN") for line in app.logged)

        drive(duo, t, init=(5, 5), rng=ScriptedDice({"attack": 9, "defense": 5, "damage": 3}))
        assert [open(c["_path"], "rb").read() for c in duo] == before

    def test_blocked_action_notifies_and_stays(self, duo):
        before = []

        async def t(app, pilot):
            before.extend(open(c["_path"], "rb").read() for c in duo)  # as placed on the arena at the start
            await choose(app, pilot, "jab", "B")
            app.action_act()
            await settled(pilot)
            assert app.turn == 0
            assert app.notes[-1] == ("jab: wrong range (apart; needs striking/clinch)", "error")
            d = app.query_one("#detail", Static)
            assert "Blocked: wrong range" in str(d.content)

        drive(duo, t, init=(5, 5), rng=ScriptedDice())
        assert [open(c["_path"], "rb").read() for c in duo] == before

    def test_opponent_action_with_self_target_is_blocked(self, duo):
        async def t(app, pilot):
            await choose(app, pilot, "close_in", F.SELF)
            assert app.actions.check(app.selected_action(), real=False) == "needs a defender: select a target"
            app.action_act()
            await settled(pilot)
            assert app.turn == 0

        drive(duo, t, init=(5, 5), rng=ScriptedDice())

    def test_self_action_with_self_target(self, duo):
        async def t(app, pilot):
            await choose(app, pilot, "guard", F.SELF)
            app.action_act()
            await settled(pilot)
            assert on_disk(duo[0])["conditions"] == {"guarding": None}
            assert app.target_id == "A"  # SELF isn't an opponent of B, so B's turn re-picks a target

        drive(duo, t, init=(5, 5), rng=ScriptedDice())

    def test_keys(self, duo):
        async def t(app, pilot):
            await choose(app, pilot, "guard")
            app.query_one("#actions", OptionList).focus()
            await press(pilot, "d")
            assert app.turn == 0 and any(line.startswith("[DRY RUN") for line in app.logged)
            await press(pilot, "x")
            assert app.turn == 1

        drive(duo, t, init=(5, 5), rng=ScriptedDice())

    def test_act_button(self, duo):
        async def t(app, pilot):
            await choose(app, pilot, "guard")
            await press(pilot, "x")  # no button any more: the footer's x
            assert app.turn == 1

        drive(duo, t, init=(5, 5), rng=ScriptedDice())

    def test_nerve_and_flags_logged(self, duo):
        duo[0].session.set_range(*duo, "striking")
        R.st(duo[1])["hp"] = 7
        for c in duo:
            c.session.save()

        async def t(app, pilot):
            await choose(app, pilot, "jab", "B")
            app.action_act()
            await settled(pilot)
            assert "   nerve check: 6 (d10 1 + NRV 5) vs 7 -> FAILED" in app.logged
            assert "   ! B:wants_to_yield" in app.logged

        drive(duo, t, init=(5, 5), rng=ScriptedDice({"attack": 6, "defense": 5, "damage": 1, "nerve": 1}))


# =========================================================================== objects, env, range


class TestControls:
    def test_pick_up_takes_highlighted_pool_object(self, duo, fight):
        fight.set_ground([{"name": "chair", "tags": ["heavy", "swingable"]}])

        async def t(app, pilot):
            await choose(app, pilot, "pick_up")
            app.action_act()
            await settled(pilot)
            assert on_disk(duo[0])["holding"] == {"name": "chair", "tags": ["heavy", "swingable"]}
            assert list(fight.state.ground) == []

        drive(duo, t, init=(5, 5), rng=ScriptedDice())

    @pytest.mark.parametrize("dry", [False, True])
    def test_pick_up_without_object_blocked(self, duo, dry):
        async def t(app, pilot):
            await choose(app, pilot, "pick_up")
            app.do_action(dry=dry)
            await settled(pilot)
            assert app.notes[-1] == (
                "grab an object: needs an object: pick one from the ground (o), or add one with n",
                "error",
            )
            assert app.turn == 0

        drive(duo, t, init=(5, 5), rng=ScriptedDice())

    def test_env_input_rebuilds_actions(self, duo):
        duo[0].session.set_range(*duo, "striking")
        for c in duo:
            c.session.save()

        async def t(app, pilot):
            dirt = next(a for a in R.all_actions(app.actor) if a["id"] == "throw_dirt")
            assert app.actions.check(dirt, real=False) == "scene has no 'blinding' (pass --env)"
            ol = app.query_one("#actions", OptionList)
            idx = lambda: ol.get_option_index("throw_dirt")
            before = idx()
            await press(pilot, "e")  # the scene tags' dialog
            app.screen.query_one("#envinput", Input).value = " wall , blinding"
            await press(pilot, "enter")
            assert app.env == {"wall", "blinding"} and "Scene tags: blinding, wall" in app.logged
            assert app.actions.check(dirt, real=False) is None
            assert idx() < before  # moved up among the usable actions

        drive(duo, t, init=(5, 5))

    def test_env_from_command_line(self, duo):
        async def t(app, pilot):
            assert app.env == {"wall"}

        app = RecordingApp(duo, "wall", None)
        app.dice = ScriptedDice({"initiative:A": 5, "initiative:B": 5})

        async def go():
            async with app.run_test() as pilot:
                await start(app, pilot)
                await t(app, pilot)

        asyncio.run(go())

    def test_cycle_range(self, duo):
        async def t(app, pilot):
            seen = []
            for _ in range(3):
                app.action_cycle_range()
                await settled(pilot)
                seen.append(R.band_between(duo[0], duo[1]))
                assert [g["kind"] for g in saved_grapples()] == (["clinch"] if seen[-1] == "clinch" else [])
            assert seen == ["striking", "clinch", "apart"]
            assert "Range A / B set to striking" in app.logged
            assert app.turn == 0

        drive(duo, t, init=(5, 5))

    def test_cycle_range_needs_target(self, duo):
        async def t(app, pilot):
            await choose(app, pilot, target=F.SELF)
            app.action_cycle_range()
            assert app.notes[-1] == ("Select an opponent as target first", "warning")

        drive(duo, t, init=(5, 5))

    def test_cycle_range_key(self, duo):
        async def t(app, pilot):
            app.query_one("#actions", OptionList).focus()
            await press(pilot, "r")
            assert R.band_between(duo[0], duo[1]) == "striking"

        drive(duo, t, init=(5, 5))

    def test_target_change_rebuilds_legality(self, make_char):
        chars = [make_char("A", initiative=9), make_char("B"), make_char("C")]
        R.set_range_scene(chars[0], chars[2], "striking")
        for c in chars:
            c.session.save()

        async def t(app, pilot):
            await choose(app, pilot, "jab", "B")
            assert "Blocked" in str(app.query_one("#detail", Static).content)
            await choose(app, pilot, target="C")
            assert app.action_id == "jab"
            assert "Usable now" in str(app.query_one("#detail", Static).content)
            assert app.target_id == "C"

        drive(chars, t, init=(1, 1, 1))


# =========================================================================== details pane


class TestDetail:
    def detail(self, app):
        return str(app.query_one("#detail", Static).content)

    def test_description_and_narration(self, make_char):
        sig = action(id="kiss", name="Glasgow kiss", description="headbutt, dazes", narration="a headbutt to the face")
        chars = [make_char("A", initiative=9, actions=[sig]), make_char("B")]

        async def t(app, pilot):
            await choose(app, pilot, "kiss")
            d = self.detail(app)
            assert "headbutt, dazes\nnarrated as: a headbutt to the face\n" in d

        drive(chars, t, init=(1, 1))

    def test_strike_detail(self, make_char):
        chars = [make_char("A", initiative=9, stats={"STR": 8}), make_char("B")]

        async def t(app, pilot):
            await choose(app, pilot, "haymaker")
            d = self.detail(app)
            assert "haymaker  (haymaker)" in d
            assert "strike · cost 3 · common" in d
            assert "Range: striking" in d
            assert "Attack: STR 8 -2 to-hit +0 conditions" in d
            assert "Defense: AGI 5 +0 conditions" in d
            assert "Damage: 1d8 + ((STR-4)//2 = +2) (+2 on crit)" in d
            assert "On hit: dazed (margin>=3)" in d
            assert "On miss, self: off_balance" in d

        drive(chars, t, init=(1, 1))

    @pytest.mark.parametrize(
        "aid,text",
        [
            ("guard", "Target: self"),
            ("close_in", "Always succeeds"),
            ("catch_breath", "Recovers 4 + END//4 stamina"),
            ("headbutt", "Costs you 1 HP"),
            ("choke", "Submission hold"),
            ("pick_up", "Needs an object"),
            ("tackle", "Sets range: clinch"),
            ("get_up", "Self loses: prone"),
            ("guard", "Self gains: guarding"),
            ("swing_object", "Damage from held object: (nothing held)"),
            ("stomp", "Needs: defender: prone; defender not: pinned"),
        ],
    )
    def test_detail_lines(self, duo, aid, text):
        async def t(app, pilot):
            await choose(app, pilot, aid)
            assert text in self.detail(app)

        drive(duo, t, init=(5, 5))

    def test_personal_action_marked(self, make_char):
        sig = migrate_action(
            {
                "id": "sig",
                "name": "signature",
                "category": "strike",
                "target": "opponent",
                "range": ["apart"],
                "cost": 1,
                "attack": "STR",
                "defense": "AGI",
                "description": "a very personal move",
            }
        )
        chars = [make_char("A", initiative=9, actions=[sig]), make_char("B")]

        async def t(app, pilot):
            await choose(app, pilot, "sig")
            d = self.detail(app)
            assert "· personal" in d and "a very personal move" in d
            ol = app.query_one("#actions", OptionList)
            assert "★" in str(ol.get_option("sig").prompt)

        drive(chars, t, init=(1, 1))


# =========================================================================== skipping and ending


class TestFlow:
    def test_down_fighter_skipped(self, make_char):
        chars = [
            make_char("A", initiative=9),
            make_char("C", initiative=5, current={"hp": 0, "conditions": {"down": None}}),
            make_char("B", initiative=1),
        ]

        async def t(app, pilot):
            assert app.order == ["A", "C", "B"]
            await choose(app, pilot, "guard")
            app.action_act()
            await settled(pilot)
            assert app.actor["name"] == "B"
            assert not app.over

        drive(chars, t, init=(1, 1, 1), rng=ScriptedDice())

    def test_last_one_alive(self, make_char):
        finisher = migrate_action(
            {
                "id": "finisher",
                "name": "finisher",
                "category": "strike",
                "target": "opponent",
                "cost": 0,
                "auto": True,
                "damage": "1d6",
            }
        )
        chars = [
            make_char("A", initiative=9, actions=[finisher]),
            make_char("B", current={"hp": -9, "knockdowns": 1, "conditions": {"down": None, "wounded": None}}),
        ]

        async def t(app, pilot):
            await choose(app, pilot, "finisher", "B")
            app.action_act()
            await settled(pilot)
            assert app.over
            assert (
                app.logged[-1] == "Fight over: A is the last one in the fight. Press f to bring in a fighter and go on."
            )
            assert app.query_one("#act", Button).disabled and app.query_one("#dry", Button).disabled
            assert on_disk(chars[1])["hp"] == -15
            n = len(app.logged)
            app.action_act()  # nothing happens once the fight is over
            app.action_cycle_range()
            await settled(pilot)
            assert len(app.logged) == n

        drive(chars, t, init=(1, 1), rng=ScriptedDice({"damage": 6}))

    def test_nobody_standing(self, make_char):
        chars = [
            make_char("A", initiative=9, current={"hp": 1, "conditions": {"bleeding": 3}}),
            make_char("B", current={"hp": 0, "knockdowns": 1, "conditions": {"down": None, "wounded": None}}),
        ]

        async def t(app, pilot):
            await choose(app, pilot, "wait")
            app.action_act()
            await settled(pilot)
            assert app.over
            assert (
                app.logged[-1]
                == "Nobody is left standing (everyone alive is down). Fight stopped. Press f to bring in a fighter and go on."
            )
            assert on_disk(chars[0])["hp"] == 0

        drive(chars, t, init=(1, 1), rng=ScriptedDice())

    def test_everybody_dead_message(self, duo):
        async def t(app, pilot):
            for c in duo:
                R.st(c)["hp"] = -20
            app.finish()
            await settled(pilot)
            assert app.logged[-1] == "Fight over: everybody is dead. Press f to bring in a fighter and go on."
            assert app.notes[-1][0] == "Fight over: everybody is dead. Press f to bring in a fighter and go on."

        drive(duo, t, init=(5, 5))

    def test_already_over_on_mount(self, make_char):
        chars = [make_char("A", initiative=9), make_char("B", current={"hp": -30, "conditions": {"down": None}})]

        async def t(app, pilot):
            assert app.over
            assert (
                app.logged[-1] == "Fight over: A is the last one in the fight. Press f to bring in a fighter and go on."
            )

        drive(chars, t, init=(1, 1))

    def test_dead_fighters_shown(self, make_char):
        chars = [
            make_char("A", initiative=9),
            make_char("B"),
            make_char("C", current={"hp": -30, "conditions": {"down": None}}),
        ]

        async def t(app, pilot):
            labels = [t.plain.split(" · ")[0] for _, t in app.query_one("#targets", F.Selector).items]
            assert labels == ["B", "C (dead)", "self / no target"]
            assert sorted(roster_of(app)) == ["A", "B", "C"]

        drive(chars, t, init=(1, 1, 1))


# =========================================================================== fixed creatures


def fixture_sheet(fight, cid, folder):
    """A spawned fixed creature (a trap), joined to the test's fight like any sheet of the fight's folder."""
    (c,) = R.spawn_creature(cid, folder)
    return fight.join(R.load(c["_path"]))


class TestFixedInTheApp:
    def test_the_last_one_standing(self, make_char, tmp_path, fight):
        """A trap still standing doesn't keep the fight going."""
        finisher = migrate_action(
            {
                "id": "finisher",
                "name": "finisher",
                "category": "strike",
                "target": "opponent",
                "range": ["apart", "striking", "clinch"],
                "cost": 0,
                "auto": True,
                "damage": "1d6",
            }
        )
        trap = fixture_sheet(fight, "blade_trap", tmp_path / "den")
        chars = [
            make_char("Marco", initiative=9, actions=[finisher]),
            make_char("Dario", current={"hp": -9, "knockdowns": 1, "conditions": {"down": None, "wounded": None}}),
            trap,
        ]

        async def t(app, pilot):
            assert app.actor["name"] == "Marco"
            await choose(app, pilot, "finisher", "Dario")
            app.action_act()
            await settled(pilot)
            assert app.over and F.standing(app.by_name("Blade trap 1"))
            assert app.logged[-1].startswith("Fight over: Marco is the last one in the fight.")

        drive(chars, t, init=(1, 1, 1), rng=ScriptedDice({"damage": 6}))

    def test_nothing_in_reach_skips_the_turn(self, make_char, tmp_path, fight):
        trap = fixture_sheet(fight, "blade_trap", tmp_path / "den")
        R.place_scene(trap, (7, 7), [trap])
        a, b = make_char("A", initiative=0), make_char("B", initiative=0)
        R.place_scene(a, (2, 2), [trap, a])
        R.place_scene(b, (2, 4), [trap, a, b])

        async def t(app, pilot):
            assert "--- Turn 1: Blade trap 1 is fixed with nothing in reach, and skips the turn ---" in app.logged
            assert app.actor["name"] in ("A", "B") and not app.over

        drive([a, b, trap], t, init=(1, 1, 10))

    def test_an_ai_fixture_with_no_pick_passes_its_turn(self, make_char, tmp_path, fight, monkeypatch):
        """A fixture has no `wait`: when the AI finds nothing the rules missed, its turn passes, auto-play goes on."""
        monkeypatch.setattr(F.AI, "suggest", lambda *a, **k: [])
        monkeypatch.setattr(F, "DELAY", 60)
        turret = fixture_sheet(fight, "crossbow_turret", tmp_path / "den")
        a, b = make_char("A", initiative=0), make_char("B", initiative=0)
        chars = [a, b, turret]
        app = RecordingApp(chars, "", None, auto={R.fid(turret)})
        app.dice = initiative(chars, (1, 1, 10))

        async def go():
            async with app.run_test(size=(180, 60)) as pilot:
                await start(app, pilot, workers=False)
                await until(pilot, lambda: app.actor is not None and app.actor["name"] != turret["name"], timeout=30)
                assert "--- Turn 1: Crossbow turret 1's turn ---" in app.logged
                assert "   Crossbow turret 1 finds nothing to do and lets the turn pass" in app.logged
                assert not app.auto_paused and app.turn_no == 2 and not app.over

        asyncio.run(go())

    def test_cant_leave_and_shown_fixed(self, make_char, tmp_path, fight):
        turret = fixture_sheet(fight, "crossbow_turret", tmp_path / "den")
        chars = [make_char("A", initiative=9), make_char("B"), make_char("C"), turret]

        async def t(app, pilot):
            assert app.leave_blocker(app.by_name("Crossbow turret 1")) == "can't leave: fixed in place"
            assert "fixed" in " ".join(roster_of(app)["Crossbow turret 1"][1:])
            await press(pilot, "f")
            ids = [o.id for o in app.screen.query_one("#rosterlist", OptionList).options]
            assert "lA" in ids and "lCrossbow turret 1" not in ids

        drive(chars, t, init=(1, 1, 1, 1))

    def test_a_trap_doesnt_count_for_leaving(self, make_char, tmp_path, fight):
        """With two fighters and a trap, leaving would end the fight."""
        chars = [make_char("A", initiative=9), make_char("B"), fixture_sheet(fight, "blade_trap", tmp_path / "den")]

        async def t(app, pilot):
            assert "that would end the fight" in app.leave_blocker(app.by_name("A"))

        drive(chars, t, init=(1, 1, 1))


# =========================================================================== main()


class TestMain:
    @pytest.fixture
    def ran(self, monkeypatch):
        apps = []
        monkeypatch.setattr(F, "FightApp", RecordingApp)  # main() builds the fight on the harness's presenter
        monkeypatch.setattr(RecordingApp, "run", lambda self: apps.append(self))
        return apps

    def argv(self, monkeypatch, *args):
        monkeypatch.setattr(sys, "argv", ["fight.py", *map(str, args)])

    def test_runs(self, monkeypatch, ran, duo):
        self.argv(monkeypatch, duo[0]["_path"], duo[1]["_path"], "--env", "wall", "--seed", "3")
        assert F.main() == 0
        app = ran[0]
        assert [c["name"] for c in app.chars] == ["A", "B"]
        assert app.env_text == "wall"
        assert app.dice.tiebreak("initiative", None) == __import__("random").Random(3).random()

    def test_log_path(self, monkeypatch, ran, duo, tmp_path):
        self.argv(monkeypatch, duo[0]["_path"], duo[1]["_path"], "--logs", tmp_path / "logs")
        assert F.main() == 0
        path = ran[0].log_path
        folder = ran[0].creature_dir
        assert path == folder / "log.txt" == folder / F.LOG_FILE  # in the fight's folder
        assert folder.parent == tmp_path / "logs" and re.fullmatch(r"\d{4}-\d\d-\d\d_\d{6}", folder.name)
        assert not path.exists()  # opened only when the app mounts
        assert not (folder.parent / f"{folder.name}.txt").exists()

    def test_no_log(self, monkeypatch, ran, duo):
        self.argv(monkeypatch, duo[0]["_path"], duo[1]["_path"], "--no-log")
        assert F.main() == 0
        assert ran[0].log_path is None

    def test_needs_two(self, monkeypatch, ran, duo, capsys):
        self.argv(monkeypatch, duo[0]["_path"])
        with pytest.raises(SystemExit) as e:
            F.main()
        assert e.value.code == 2 and "need at least two characters" in capsys.readouterr().err
        assert ran == []

    def test_a_trap_is_not_a_second_fighter(self, monkeypatch, ran, duo, capsys, tmp_path):
        self.argv(monkeypatch, duo[0]["_path"], "--creature", "blade_trap", "--logs", tmp_path / "logs")
        with pytest.raises(SystemExit) as e:
            F.main()
        assert e.value.code == 2 and "need at least two characters" in capsys.readouterr().err
        assert ran == [] and not (tmp_path / "logs").exists()  # refused before anything is spawned

    def test_unique_names(self, monkeypatch, ran, make_char, tmp_path, capsys):
        make_char("A", file="a1.json")
        make_char("A", file="a2.json")
        self.argv(monkeypatch, tmp_path / "a1.json", tmp_path / "a2.json")
        with pytest.raises(SystemExit):
            F.main()
        assert "names must be unique" in capsys.readouterr().err

    def test_finished_fight_refused(self, monkeypatch, ran, make_char, capsys):
        a = make_char("A")
        b = make_char("B", current={"hp": -30})
        self.argv(monkeypatch, "--resume", resumable_here(a, b))
        with pytest.raises(SystemExit):
            F.main()
        assert "the fight is already over" in capsys.readouterr().err

    def test_nobody_standing_refused(self, monkeypatch, ran, make_char, capsys):
        a = make_char("A", current={"hp": 0})
        b = make_char("B", current={"hp": -1})
        self.argv(monkeypatch, "--resume", resumable_here(a, b))
        with pytest.raises(SystemExit):
            F.main()
        assert "nobody standing" in capsys.readouterr().err

    def test_a_new_fight_is_fresh(self, monkeypatch, ran, make_char, tmp_path, fight):
        """Whatever an earlier fight left them in (or a sheet's leftover says), a new fight starts them fresh."""
        a = make_char("A")
        b = make_char("B", current={"hp": -30, "conditions": {"down": None}})
        data = json.loads(open(b["_path"]).read())
        data["current_status"] = dict(data["starting_status"], hp=-30)  # a leftover from before fight states
        Path(b["_path"]).write_text(json.dumps(data))
        before = open(b["_path"], "rb").read()
        self.argv(monkeypatch, a["_path"], b["_path"], "--no-log")
        assert F.main() == 0
        app = ran[0]
        assert R.st(app.chars[1])["hp"] == 20 and R.st(app.chars[1])["conditions"] == {}
        assert app.creature_dir.parent == tmp_path / "logs" and app.session.folder == app.creature_dir
        assert open(b["_path"], "rb").read() == before

    def test_reset(self, monkeypatch, ran, make_char, fight):
        a = make_char("A")
        b = make_char("B", current={"hp": -30, "conditions": {"down": None}, "range": {"A": "clinch"}})
        fight.set_ground([*fight.state.ground, {"name": "beer bottle", "tags": ["light"], "at": [4, 4]}])
        spring_trap(fight, spent=(2, 2, 0))  # a trap sprung in that fight: live and unseen again
        spring_trap(fight, revealed=(2, 2))
        fight.save()
        before = open(b["_path"], "rb").read()
        folder = resumable_here(a, b)
        self.argv(monkeypatch, "--resume", folder, "--reset")
        assert F.main() == 0
        assert R.st(ran[0].chars[1]) == R.fresh_status(ran[0].chars[1])
        assert R.st(ran[0].chars[1])["hp"] == 20
        saved = json.loads((folder / R.STATE).read_text())
        assert saved["ground"] == [] and saved["terrain"] == {"spent": [], "revealed": []}
        assert saved["fighters"]["B"]["hp"] == 20 and saved["grapples"] == []  # everyone fresh again
        assert list(ran[0].session.state.ground) == [] and open(b["_path"], "rb").read() == before
        assert ran[0].session.state.traps == R.Traps()

    def test_reset_without_resume_says_a_new_fight_is_fresh(self, monkeypatch, ran, duo, capsys):
        self.argv(monkeypatch, duo[0]["_path"], duo[1]["_path"], "--reset", "--no-log")
        assert F.main() == 0
        assert "a new fight always starts fresh" in capsys.readouterr().err
        assert state_of(ran[0].creature_dir)["fighters"]["A"]["hp"] == 20  # a new fight, fresh as always

    def test_pool_option_is_gone(self, monkeypatch, ran, duo, capsys):
        self.argv(monkeypatch, duo[0]["_path"], duo[1]["_path"], "--pool", "objects.json")
        with pytest.raises(SystemExit):
            F.main()
        assert "unrecognized arguments" in capsys.readouterr().err

    def test_common(self, monkeypatch, ran, duo, tmp_path):
        pool = tmp_path / "pool.json"
        pool.write_text(json.dumps({"actions": []}))
        self.argv(monkeypatch, duo[0]["_path"], duo[1]["_path"], "--common", pool)
        F.main()
        assert R.library().paths[0] == pool
        assert R.all_actions(ran[0].chars[0]) == []

    def test_missing_key(self, monkeypatch, ran, duo, tmp_path):
        bad = tmp_path / "bad.json"
        bad.write_text("{}")
        self.argv(monkeypatch, duo[0]["_path"], bad)
        with pytest.raises(SystemExit, match="missing 'name'"):
            F.main()


# =========================================================================== submissions, unconscious, interrupts


def holding_scene(make_char):
    """A (init 1) has B pinned; C (init 9) is next to A."""
    c, a = make_char("C", initiative=9), make_char("A", initiative=1)
    b = make_char("B", initiative=0, current={"conditions": {"prone": None}})
    a.session.set_range(a, b, "clinch")
    a.session.set_range(c, a, "striking")
    arrange(b, pinned_by="A", submission_progress=1)
    return [c, a, b]


class TestSubmissionsInTheApp:
    def test_unconscious_is_labelled_and_skips_turns_then_wakes(self, make_char):
        chars = [
            make_char("A", initiative=9),
            make_char("C", initiative=5, current={"conditions": {"unconscious": 1}}),
            make_char("B", initiative=1),
        ]

        async def t(app, pilot):
            labels = [t.plain.split(" · ")[0] for _, t in app.query_one("#targets", F.Selector).items]
            assert "C (unconscious)" in labels
            await choose(app, pilot, "guard")
            app.action_act()
            await settled(pilot)
            assert any("C is unconscious and skips the turn ---" in l for l in app.logged)
            assert "   ! C:woke_up" in app.logged
            assert "unconscious" not in on_disk(chars[1])["conditions"]
            assert "dazed" in on_disk(chars[1])["conditions"]
            assert app.actor["name"] == "B" and not app.over

        drive(chars, t, init=(1, 1, 1), rng=ScriptedDice())

    def test_fight_goes_on_while_the_last_other_fighter_is_only_unconscious(self, make_char):
        chars = [make_char("A", initiative=9), make_char("B", current={"conditions": {"unconscious": 3}})]

        async def t(app, pilot):
            assert not app.over
            await choose(app, pilot, "guard")
            app.action_act()
            await settled(pilot)
            assert not app.over and app.actor["name"] == "A"  # B skipped its turn

        drive(chars, t, init=(1, 1), rng=ScriptedDice())

    def test_pull_off_frees_the_victim_in_the_files(self, make_char):
        chars = holding_scene(make_char)
        b = chars[2]

        async def t(app, pilot):
            assert app.actor["name"] == "C"
            await choose(app, pilot, "pull_off", "A")
            app.action_act()
            await settled(pilot)
            assert R.pinned_by(b) is None and R.band_between(app.by_name("A"), b) == "striking"
            assert not any("B" in (g["holder"], g["held"]) for g in saved_grapples())  # B is in no grapple any more
            assert "   ! B:released" in app.logged

        drive(chars, t, init=(1, 1, 1), rng=ScriptedDice({"attack": 6, "defense": 5}))

    def test_pull_off_dry_run_touches_nobody(self, make_char):
        chars = holding_scene(make_char)
        b = chars[2]

        async def t(app, pilot):
            before = open(b["_path"]).read()
            await choose(app, pilot, "pull_off", "A")
            app.action_dry_run()
            await settled(pilot)
            assert open(b["_path"]).read() == before
            assert R.pinned_by(b) == "A"

        drive(chars, t, init=(1, 1, 1), rng=ScriptedDice({"attack": 6, "defense": 5}))

    def test_pull_off_needs_a_hold_on_the_target(self, make_char):
        chars = holding_scene(make_char)
        R.set_range_scene(chars[0], chars[2], "striking")  # B is in reach, but isn't holding anyone

        async def t(app, pilot):
            await choose(app, pilot, None, "B")
            a = next(x for x in R.all_actions(app.actor) if x["id"] == "pull_off")
            assert app.actions.check(a, real=True) == "defender is not holding anyone down"

        drive(chars, t, init=(1, 1, 1))

    def test_a_downed_holder_lets_go_in_the_files(self, make_char):
        smash = migrate_action(
            {
                "id": "smash",
                "name": "smash",
                "category": "strike",
                "target": "opponent",
                "range": ["striking"],
                "cost": 0,
                "attack": "STR",
                "defense": "AGI",
                "to_hit": 20,
                "damage": "1d6",
            }
        )
        chars = holding_scene(make_char)
        chars[0]["actions"].append(smash)
        R.st(chars[1])["hp"] = 1
        b = chars[2]

        async def t(app, pilot):
            await choose(app, pilot, "smash", "A")
            app.action_act()
            await settled(pilot)
            assert (
                saved_grapples() == [] and R.band_between(app.by_name("A"), b) == "striking"
            )  # the clinch ends with them
            assert "A can't hold B any more" in app.logged

        drive(chars, t, init=(1, 1, 1), rng=ScriptedDice({"attack": 5, "defense": 5, "damage": 6}))

    def test_submission_detail_text(self, make_char):
        chars = [make_char("A", initiative=9), make_char("B")]

        async def t(app, pilot):
            await choose(app, pilot, "choke")
            text = str(app.query_one("#detail", Static).render())
            assert "Submission hold: 2 hits lock it" in text
            assert "escaping a lock: -3 to hit" in text
            assert "out cold for 3 turns" in text
            await choose(app, pilot, "pull_off")
            assert "Breaks the defender's hold" in str(app.query_one("#detail", Static).render())

        drive(chars, t, init=(1, 1))

    def test_hold_conditions_with_entries(self, make_char):
        """A hold's conditions may be {cond, turns} entries (the editor writes them): the detail lists them (it
        used to crash), without a margin, which a hold never rolls for."""
        lock = action(
            id="lock",
            name="lock",
            category="grapple",
            range=["striking", "clinch"],
            submission={
                "lock_at": 1,
                "hold": {
                    "stamina": 1,
                    "conditions": ["winded", {"cond": "dazed", "min_margin": 2}, {"cond": "rattled", "turns": 3}],
                },
            },
        )
        lock.pop("source")
        chars = [make_char("A", initiative=9, actions=[lock]), make_char("B")]

        async def t(app, pilot):
            await choose(app, pilot, "lock")
            text = str(app.query_one("#detail", Static).render())
            assert "each turn locked: -1 stamina, winded, dazed, rattled (3 turns)" in text

        drive(chars, t, init=(1, 1))


# =========================================================================== roster: leaving and joining


class TestRoster:
    @pytest.fixture
    def trio(self, make_char):
        # order with equal d10s: A (10), B (6), C (2); A acts first
        return [make_char("A", initiative=9), make_char("B", initiative=5), make_char("C", initiative=1)]

    def test_leave_blockers(self, make_char):
        chars = [
            make_char("A", initiative=9),
            make_char("D", current={"hp": 0, "conditions": {"down": None}}),
            make_char("U", current={"conditions": {"unconscious": 2}}),
            make_char("K", current={"hp": -30}),
            make_char("B"),
            make_char("C"),
        ]
        chars[4].session.set_range(chars[4], chars[5], "clinch")

        async def t(app, pilot):
            by = app.by_name
            assert "down" in app.leave_blocker(by("D"))
            assert "unconscious" in app.leave_blocker(by("U"))
            assert "dead" in app.leave_blocker(by("K"))
            assert "clinched with C" in app.leave_blocker(by("B"))
            assert app.leave("B") is not None and "B" in app.order
            R.set_range_scene(by("B"), by("C"), "striking")
            assert app.leave_blocker(by("B")) is None
            assert app.leave("D") is not None and "D" in app.order

        drive(chars, t, init=(1,) * 6)

    def test_leave_keeps_turn_and_symmetry(self, trio):
        R.set_range_scene(trio[0], trio[1], "striking")

        async def t(app, pilot):
            assert app.order == ["A", "B", "C"]
            assert app.leave("B") is None
            assert app.order == ["A", "C"] and app.actor["name"] == "A"
            assert [c["name"] for c in app.chars] == ["A", "C"]
            assert R.band_between(trio[0], trio[1]) == "apart"  # no stale striking with the leaver
            assert saved_grapples() == [] and "B" not in R.reach_of(trio[0])
            assert app.target_id == "C"
            assert list(roster_of(app)) == ["A", "C"]

        drive(trio, t, init=(1, 1, 1))

    def test_actor_leaving_passes_the_turn(self, trio):
        async def t(app, pilot):
            assert app.leave("A") is None
            assert app.order == ["B", "C"] and app.actor["name"] == "B"
            assert any("B's turn ---" in l for l in app.logged)

        drive(trio, t, init=(1, 1, 1))

    def test_leaver_before_actor_shifts_turn(self, trio):
        async def t(app, pilot):
            await choose(app, pilot, "guard")
            app.action_act()  # now B acts
            await settled(pilot)
            assert app.actor["name"] == "B"
            assert app.leave("A") is None
            assert app.actor["name"] == "B" and app.turn == 0

        drive(trio, t, init=(1, 1, 1), rng=ScriptedDice())

    def test_cannot_leave_the_last_two(self, duo):
        async def t(app, pilot):
            assert "end the fight" in app.leave("A")
            assert len(app.chars) == 2

        drive(duo, t, init=(1, 1))

    def test_join_rolls_initiative_and_keeps_actor(self, duo, make_char):
        newcomer = make_char("D", initiative=7)

        async def t(app, pilot):
            assert app.order == ["A", "B"] and app.actor["name"] == "A"
            assert app.join(newcomer["_path"], reset=False) is None
            assert app.order == ["D", "A", "B"]  # 5+7=12 beats A's 6
            assert app.actor["name"] == "A"
            assert "D" in [o["name"] for o in app.opponents()]
            assert R.band_between(app.by_name("A"), app.by_name("D")) == "apart"
            assert "range" not in on_disk(app.by_name("D")) and app.by_name("D")["_id"] not in R.reach_of(
                app.by_name("A")
            )
            assert any("D joins the fight: 12 (d10 5 + 7)" in line for line in app.logged)

        drive(duo, t, init=(1, 1), rng=ScriptedDice({"initiative": 5}))

    def test_join_late_in_the_order(self, duo, make_char):
        newcomer = make_char("D", initiative=0)

        async def t(app, pilot):
            app.join(newcomer["_path"], reset=False)
            assert app.order == ["A", "B", "D"] and app.actor["name"] == "A"
            await choose(app, pilot, "guard")
            app.action_act()
            await settled(pilot)
            assert app.actor["name"] == "B"

        drive(duo, t, init=(1, 1), rng=ScriptedDice({"initiative": 1}))

    def test_join_reset(self, duo, make_char):
        newcomer = make_char("D", current={"hp": 3, "conditions": {"bleeding": [3]}})
        full = newcomer["starting_status"]["hp"]

        async def t(app, pilot):
            assert app.join(newcomer["_path"], reset=True) is None
            d = app.by_name("D")
            assert R.st(d)["hp"] == full and "bleeding" not in R.st(d)["conditions"]
            assert on_disk(d)["hp"] == full

        drive(duo, t, init=(1, 1), rng=ScriptedDice({"initiative": 1}))

    def test_join_without_reset_keeps_wounds(self, duo, make_char):
        newcomer = make_char("D", current={"hp": 3})

        async def t(app, pilot):
            assert app.join(newcomer["_path"], reset=False) is None
            assert R.st(app.by_name("D"))["hp"] == 3

        drive(duo, t, init=(1, 1), rng=ScriptedDice({"initiative": 1}))

    @pytest.mark.parametrize(
        "current", [{"hp": 0, "conditions": {"down": None}}, {"conditions": {"unconscious": 2}}, {"hp": -30}]
    )
    def test_cannot_join_down_unconscious_or_dead(self, duo, make_char, current):
        newcomer = make_char("D", current=current)

        async def t(app, pilot):
            assert "can't join" in app.join(newcomer["_path"], reset=False)
            assert [c["name"] for c in app.chars] == ["A", "B"]
            assert app.join(newcomer["_path"], reset=True) is None  # reset brings them back
            assert "D" in app.order

        drive(duo, t, init=(1, 1), rng=ScriptedDice({"initiative": 1}))

    def test_cannot_join_twice_or_from_bad_path(self, duo, tmp_path):
        async def t(app, pilot):
            assert "already in the fight" in app.join(duo[0]["_path"], reset=True)
            assert app.join(str(tmp_path / "nope.json"), reset=True)
            (tmp_path / "bad.json").write_text("{}")
            assert "missing" in app.join(str(tmp_path / "bad.json"), reset=True)
            assert len(app.chars) == 2

        drive(duo, t, init=(1, 1))

    def test_stale_clinch_is_cleared_on_join(self, duo, make_char):
        newcomer = make_char("D", current={"range": {"A": "clinch"}})

        async def t(app, pilot):
            assert app.join(newcomer["_path"], reset=False) is None
            assert R.band_between(app.by_name("D"), app.by_name("A")) == "apart"

        drive(duo, t, init=(1, 1), rng=ScriptedDice({"initiative": 1}))

    def test_roster_screen(self, duo, make_char):
        make_char("D", initiative=0)

        async def t(app, pilot):
            await press(pilot, "f")
            ol = app.screen.query_one("#rosterlist", OptionList)
            ids = [o.id for o in ol.options]
            spawns = ["s" + t["id"] for t in R.common_creatures()]
            assert ids == ["lA", "lB", "j0"] + spawns
            ol.highlighted = 2
            await press(pilot, "enter")
            assert "D" in app.order
            ol = app.screen.query_one("#rosterlist", OptionList)
            assert [o.id for o in ol.options] == ["lA", "lB", "lD"] + spawns
            ol.highlighted = 2
            await press(pilot, "enter")
            assert "D" not in app.order

        drive(duo, t, init=(1, 1), rng=ScriptedDice({"initiative": 1}))

    def test_roster_reset_toggle(self, duo, make_char):
        newcomer = make_char("D", current={"hp": 3})

        async def t(app, pilot):
            await press(pilot, "f")
            assert app.screen.reset
            await press(pilot, "r")
            assert not app.screen.reset
            assert str(app.screen.query_one("#reset", Static).render()).startswith("[ ]")
            await click(pilot, "#reset")
            assert app.screen.reset
            assert str(app.screen.query_one("#reset", Static).render()).startswith("[x]")
            await press(pilot, "r")
            ol = app.screen.query_one("#rosterlist", OptionList)
            ol.highlighted = 2
            await press(pilot, "enter")
            assert R.st(app.by_name("D"))["hp"] == 3  # reset off: wounds kept

        drive(duo, t, init=(1, 1), rng=ScriptedDice({"initiative": 1}))

    def test_roster_summary_and_dimming(self, duo, make_char):
        make_char("D", current={"hp": 0, "conditions": {"down": None}})
        duo[0].session.set_range(duo[0], duo[1], "clinch")

        async def t(app, pilot):
            await press(pilot, "f")
            scr = app.screen
            ol = scr.query_one("#rosterlist", OptionList)
            detail = lambda: str(scr.query_one("#rosterdetail", Static).render())
            style = lambda i: ol.get_option_at_index(i).prompt.style

            ol.highlighted = 0  # A: clinched with B
            await settled(pilot)
            assert "A" in detail() and "can't leave: clinched with B" in detail()
            assert style(0) == "dim"

            ol.highlighted = 2  # D: down, reset is on -> can join
            await settled(pilot)
            assert "Can join the fight" in detail() and "reset to starting" in detail()
            assert style(2) == ""

            await press(pilot, "r")  # reset off: judged as saved (down)
            ol = scr.query_one("#rosterlist", OptionList)
            assert "can't join: down" in detail()
            assert style(2) == "dim"

        drive(duo, t, init=(1, 1), rng=ScriptedDice())

    def test_join_restarts_a_finished_fight(self, make_char):
        finisher = migrate_action(
            {
                "id": "finisher",
                "name": "finisher",
                "category": "strike",
                "target": "opponent",
                "cost": 0,
                "auto": True,
                "damage": "1d6",
            }
        )
        chars = [
            make_char("A", initiative=9, actions=[finisher]),
            make_char("B", current={"hp": -9, "knockdowns": 1, "conditions": {"down": None, "wounded": None}}),
        ]
        newcomer = make_char("D", initiative=0)

        async def t(app, pilot):
            await choose(app, pilot, "finisher", "B")
            app.action_act()
            await settled(pilot)
            assert app.over
            assert "fight is over" in app.leave_blocker(app.by_name("A"))
            assert app.leave("A")
            assert app.join(newcomer["_path"], reset=True) is None
            await settled(pilot)
            assert not app.over
            assert not app.query_one("#act", Button).disabled
            assert "The fight resumes." in app.logged
            assert app.actor["name"] == "D"  # A just acted; next in line (B is dead, skipped)
            assert app.order == ["A", "B", "D"]

        drive(chars, t, init=(1, 1), rng=ScriptedDice({"damage": 6, "initiative": 1}))


def test_log_file(duo, tmp_path):
    path = tmp_path / "logs" / "fight.txt"
    app = RecordingApp(duo, "wall", None, path)
    app.dice = ScriptedDice({"initiative:A": 1, "initiative:B": 1})

    async def go():
        async with app.run_test(size=(180, 60)) as pilot:
            await start(app, pilot)
            app.log_line("a line")

    asyncio.run(go())
    lines = path.read_text().splitlines()
    assert lines[0].startswith("# Fight started") and lines[0].endswith("A, B (scene: wall)")
    assert lines[1:] == app.logged
    assert "a line" in lines and app.log_file is None


@pytest.mark.tui_fight
def test_ctrl_c_copies_and_ctrl_q_quits(duo):
    """ctrl+c never quits (it only copies a log selection); ctrl+q does, as in the editor (the adapter's test)."""

    async def t(app, pilot):
        await press(pilot, "ctrl+c")
        assert app.is_running and any("ctrl+q quits" in m for m, _ in app.notes)
        await press(pilot, "ctrl+q")
        assert not app.is_running

    textual_drive(duo, t, init=(1, 1))


# =========================================================================== AI suggestion and sides


class TestAI:
    def test_suggest_picks_but_does_not_act(self, duo):
        # at striking range there is something to hit with. Apart, the two equal fighters' best move is a
        # toss-up between cover up and taunting (the position term sees no gain in closing in), so a target
        # isn't guaranteed there
        R.set_range_scene(duo[0], duo[1], "striking")

        async def t(app, pilot):
            before = (app.turn_no, R.st(app.by_name("B"))["hp"], app.actor["name"])
            app.action_id = "guard"
            await press(pilot, "i")
            assert (app.turn_no, R.st(app.by_name("B"))["hp"], app.actor["name"]) == before  # nothing played
            assert app.target_id == "B" and app.action_id != "guard"
            assert app.actions.check(app.selected_action(), real=True) is None  # a legal pick, ready to Act
            text = str(app.query_one("#detail", Static).render())
            assert "AI suggestion" in text and "> " in text
            assert app.focused == "act"

        drive(duo, t, init=(1, 1))

    def test_suggest_follows_sides(self, make_char):
        chars = [make_char("A", initiative=9, side="bar"), make_char("B", side="bar"), make_char("C")]

        async def t(app, pilot):
            for c in app.chars[1:]:
                R.set_range_scene(app.actor, c, "striking")
            app.actions.rebuild_actions()
            await press(pilot, "i")
            assert app.target_id == "C"
            app.sides["C"] = "bar"  # everybody friends: nothing to attack
            app.sides["B"] = "bar"
            await press(pilot, "i")
            assert app.target_id not in ("B", "C") or app.selected_action()["id"] in ("help", "shake_awake")

        drive(chars, t, init=(1, 1, 1))

    def test_sides_screen(self, duo):
        async def t(app, pilot):
            await press(pilot, "g")
            screen = app.screen
            assert isinstance(screen, FD.Sides)
            box = next(i for i in screen.query(Input) if i.name == "B")
            box.value = "cops"
            sel = next(s for s in screen.query(Select) if s.name == "A")
            sel.value = "dead"
            await settled(pilot)
            await press(pilot, "escape")
            assert app.sides["B"] == "cops" and app.lethal["A"] == "dead"
            assert any(line.startswith("Sides:") and "B cops" in line for line in app.logged)
            assert "cops" in " ".join(roster_of(app)["B"][1:])

        drive(duo, t, init=(1, 1))

    def test_cli_flags(self, monkeypatch, duo):
        apps = []
        monkeypatch.setattr(F, "FightApp", RecordingApp)  # main() builds the fight on the harness's presenter
        monkeypatch.setattr(RecordingApp, "run", lambda self: apps.append(self))
        monkeypatch.setattr(
            sys,
            "argv",
            [
                "fight.py",
                duo[0]["_path"],
                duo[1]["_path"],
                "--side",
                "A=bar",
                "--side",
                "B=bar",
                "--lethality",
                "A=unconscious",
            ],
        )
        assert F.main() == 0
        assert apps[0].sides == {"A": "bar", "B": "bar"} and apps[0].lethal == {"A": "unconscious"}
        for bad in (["--lethality", "A=maim"], ["--side", "Nobody=bar"], ["--side", "A"]):
            monkeypatch.setattr(sys, "argv", ["fight.py", duo[0]["_path"], duo[1]["_path"], *bad])
            with pytest.raises(SystemExit):
                F.main()


def test_requires_in_words():
    req = {
        "min_stat": {"TEC": 5},
        "target_has_any": [["prone", "dazed"], "unconscious"],
        "target_pinned_by_self": True,
        "self_tags": ["cop"],
        "target_tags_not": ["undead"],
        "env_tag": "wall",
        "holding_tag": "swingable",
        "self_type": ["humanoid"],
        "not_holding": False,
    }
    assert F.requires_text(req) == (
        "TEC 5+; defender: prone+dazed or unconscious; you pin the defender; you tagged cop; "
        "defender not tagged undead; scene: wall; holding something swingable; you: humanoid"
    )
    assert F.requires_text({"new_key": [1]}) == "new_key [1]"  # a key added later still shows


# =========================================================================== saved settings (fight.settings)


class TestSettings:
    def test_written_at_start_and_when_sides_change(self, duo, tmp_path):
        folder = tmp_path / "fight"
        app = RecordingApp(duo, "wall", None, creature_dir=folder)
        app.dice = ScriptedDice({"initiative:A": 1, "initiative:B": 1})

        async def go():
            async with app.run_test(size=(180, 60)) as pilot:
                await start(app, pilot)
                saved = F.load_settings(folder)
                assert saved["sides"] == {} and saved["env"] == ""  # the fight state's now, read back as before
                saved = {k: v for k, v in saved.items() if k not in ("sides", "env")}
                assert saved == {
                    "sheets": [os.path.abspath(c["_path"]) for c in duo],
                    "lethal": {},
                    "attitude": {},
                    "goal": {},
                    "auto": [],
                    "delay": F.DELAY,
                    "motion_speed": 1.0,
                    "map": None,
                    "zones": {},
                    "scenario": None,
                    "scenario_name": None,
                    "objectives": None,
                    "waves": [],
                    "scenario_state": None,
                    "round": 1,
                }
                stamp = (folder / F.SETTINGS).stat().st_mtime_ns
                app.action_act()  # a turn that changes none of it: not rewritten
                await settled(pilot)
                assert (folder / F.SETTINGS).stat().st_mtime_ns == stamp
                await press(pilot, "g")
                box = next(i for i in app.screen.query(Input) if i.name == "B")
                box.value = "cops"
                sel = next(s for s in app.screen.query(Select) if s.name == "A")
                sel.value = "dead"
                await settled(pilot)
                await press(pilot, "escape")
                saved = F.load_settings(folder)
                assert state_of(folder)["sides"] == {"B": "cops"} and saved["lethal"]["A"] == "dead"
                await press(pilot, "e")
                app.screen.query_one("#envinput", Input).value = "wall,open"
                await press(pilot, "enter")
                assert state_of(folder)["env"] == ["open", "wall"]
                await press(pilot, "f")  # the roster scans the folder: the settings file is no sheet
                assert all(not p.endswith(F.SETTINGS) for _, p in app.screen.candidates())

        asyncio.run(go())

    def test_setting_an_attitude(self, duo, tmp_path, monkeypatch):
        """fight-screen "Attitude per fight": set in the sides screen, saved, read back on resume, --attitude wins."""
        folder = tmp_path / "fight"
        app = RecordingApp(duo, "", None, creature_dir=folder)
        app.dice = ScriptedDice({"initiative:A": 1, "initiative:B": 1})

        async def go():
            async with app.run_test(size=(180, 60)) as pilot:
                await start(app, pilot)
                await press(pilot, "g")
                sel = next(s for s in app.screen.query(Select) if s.name == "B" and s.has_class("attitude"))
                assert sel.value == "aggressive"
                sel.value = "passive"
                await settled(pilot)
                await press(pilot, "escape")
                assert app.attitudes == {"B": "passive"}
                assert F.load_settings(folder)["attitude"] == {"B": "passive"}
                assert any(line.startswith("Sides:") and "passive" in line for line in app.logged)

        asyncio.run(go())
        apps = []
        monkeypatch.setattr(F, "FightApp", RecordingApp)  # main() builds the fight on the harness's presenter
        monkeypatch.setattr(RecordingApp, "run", lambda self: apps.append(self))
        monkeypatch.setattr(sys, "argv", ["fight.py", "--resume", str(folder)])
        assert F.main() == 0
        b = next(c for c in apps[0].chars if c["name"] == "B")
        assert apps[0].attitudes == {"B": "passive"} and AI.attitude_of(b, apps[0].attitudes) == "passive"
        ranked = AI.suggest(b, apps[0].chars, set(), attitudes=apps[0].attitudes)
        assert ranked and not any(r["action"].get("category") == "strike" for r in ranked)  # B plays passive
        monkeypatch.setattr(sys, "argv", ["fight.py", "--resume", str(folder), "--attitude", "B=avoiding"])
        assert F.main() == 0
        assert apps[1].attitudes == {"B": "avoiding"}

    def test_a_bad_attitude_on_the_command_line(self, duo, monkeypatch, capsys):
        monkeypatch.setattr(F.FightApp, "run", lambda self: None)
        monkeypatch.setattr(sys, "argv", ["fight.py", duo[0]["_path"], duo[1]["_path"], "--attitude", "B=timid"])
        with pytest.raises(SystemExit):
            F.main()
        assert "aggressive, defensive, passive, avoiding, follow" in capsys.readouterr().err

    def test_a_settings_file_without_attitude(self, duo, tmp_path):
        folder = tmp_path / "old"
        folder.mkdir()
        (folder / F.SETTINGS).write_text(
            json.dumps({"version": 2, "sheets": [c["_path"] for c in duo]}), encoding="utf-8"
        )
        assert F.load_settings(folder)["attitude"] == {}

    def test_no_folder_no_file(self, duo):
        app = RecordingApp(duo, "", None)
        app.save_settings()  # no creature_dir: nothing to write, no error
        assert app.saved_settings is None

    @pytest.fixture
    def ran(self, monkeypatch):
        apps = []
        monkeypatch.setattr(F, "FightApp", RecordingApp)  # main() builds the fight on the harness's presenter
        monkeypatch.setattr(RecordingApp, "run", lambda self: apps.append(self))
        return apps

    def resumable(self, duo, tmp_path, **settings) -> Path:
        folder = tmp_path / "logs" / "2026-10-15_120000"
        (wolf,) = R.spawn_creature("wolf", folder)
        data = {
            "sheets": [c["_path"] for c in duo] + [wolf["_path"]],
            "sides": {"A": "bar", "B": "bar"},
            "lethal": {"Wolf 1": "dead"},
            "env": "open",
            **settings,
        }
        (folder / F.SETTINGS).write_text(json.dumps(data), encoding="utf-8")
        return folder

    def test_resume(self, monkeypatch, ran, duo, tmp_path):
        folder = self.resumable(duo, tmp_path)
        monkeypatch.setattr(sys, "argv", ["fight.py", "--resume", str(folder)])
        assert F.main() == 0
        app = ran[0]
        assert [c["name"] for c in app.chars] == ["A", "B", "Wolf 1"]
        wolf = R.fid(app.chars[2])  # a settings file without "version": its names read as ids
        assert app.sides == {"A": "bar", "B": "bar"} and app.lethal == {wolf: "dead"} and app.env_text == "open"
        assert app.creature_dir == folder and app.log_path == folder / "log.txt"

    def test_resume_moves_old_sides_and_env_into_the_state(self, monkeypatch, ran, duo, tmp_path):
        """fight-screen spec, "Saved settings and resuming": an older fight.settings with `sides` and `env` gives the
        fight's state those values once, and loses them at its next write."""
        folder = self.resumable(duo, tmp_path)
        monkeypatch.setattr(sys, "argv", ["fight.py", "--resume", str(folder)])
        assert F.main() == 0
        app = ran[0]
        assert app.session.state.sides == {"A": "bar", "B": "bar"} and set(app.session.state.env) == {"open"}
        app.saved_settings = None  # force a write
        app.save_settings()
        written = json.loads((folder / F.SETTINGS).read_text(encoding="utf-8"))
        assert "sides" not in written and "env" not in written and written["lethal"]

    def test_resume_goes_on_with_the_round(self, monkeypatch, ran, duo, tmp_path):
        """A fight without a scenario keeps its round across a resume (the narration log's headings go on)."""
        folder = self.resumable(duo, tmp_path, round=3)
        monkeypatch.setattr(sys, "argv", ["fight.py", "--resume", str(folder)])
        assert F.main() == 0
        assert ran[0].round_no == 3 and ran[0].objectives is None

    def test_resume_moves_an_old_log_into_the_folder(self, monkeypatch, ran, duo, tmp_path):
        folder = self.resumable(duo, tmp_path)
        old = folder.parent / "2026-10-15_120000.txt"
        old.write_text("# Fight started 2026-10-15 12:00:00: A, B\nan old line\n", encoding="utf-8")
        monkeypatch.setattr(sys, "argv", ["fight.py", "--resume", str(folder)])
        assert F.main() == 0
        assert not old.exists() and ran[0].log_path == folder / "log.txt"
        assert (folder / "log.txt").read_text(encoding="utf-8").endswith("an old line\n")

    def test_resume_with_both_logs_leaves_the_old_one(self, monkeypatch, ran, duo, tmp_path):
        folder = self.resumable(duo, tmp_path)
        old = folder.parent / "2026-10-15_120000.txt"
        old.write_text("an old line\n", encoding="utf-8")
        (folder / "log.txt").write_text("a newer line\n", encoding="utf-8")
        monkeypatch.setattr(sys, "argv", ["fight.py", "--resume", str(folder)])
        assert F.main() == 0
        assert old.read_text(encoding="utf-8") == "an old line\n"
        assert (folder / "log.txt").read_text(encoding="utf-8") == "a newer line\n"
        assert ran[0].log_path == folder / "log.txt"

    def test_resume_with_no_log_moves_nothing(self, monkeypatch, ran, duo, tmp_path):
        folder = self.resumable(duo, tmp_path)
        old = folder.parent / "2026-10-15_120000.txt"
        old.write_text("an old line\n", encoding="utf-8")
        monkeypatch.setattr(sys, "argv", ["fight.py", "--resume", str(folder), "--no-log"])
        assert F.main() == 0
        assert old.exists() and not (folder / "log.txt").exists() and ran[0].log_path is None

    def test_resume_flags_win_and_files_join(self, monkeypatch, ran, duo, tmp_path, make_char):
        folder = self.resumable(duo, tmp_path)
        c = make_char("C")
        monkeypatch.setattr(
            sys, "argv", ["fight.py", "--resume", str(folder), c["_path"], "--side", "A=cops", "--env", "wall"]
        )
        assert F.main() == 0
        app = ran[0]
        assert [x["name"] for x in app.chars] == ["A", "B", "Wolf 1", "C"]
        assert app.sides == {"A": "cops", "B": "bar"} and app.env_text == "wall"

    def test_resume_a_moved_folder(self, monkeypatch, ran, duo, tmp_path, capsys):
        """A sheet that's gone is left out (with a word on stderr); one found next to the settings is used."""
        folder = self.resumable(duo, tmp_path)
        wolf = next(folder.glob("*.json")).name  # its uuid file, listed as if the folder had moved
        data = json.loads((folder / F.SETTINGS).read_text(encoding="utf-8"))
        data["sheets"] = [duo[0]["_path"], str(tmp_path / "elsewhere" / wolf), str(tmp_path / "gone.json")]
        (folder / F.SETTINGS).write_text(json.dumps(data), encoding="utf-8")
        monkeypatch.setattr(sys, "argv", ["fight.py", "--resume", str(folder)])
        assert F.main() == 0
        assert [c["name"] for c in ran[0].chars] == ["A", "Wolf 1"]
        assert "gone.json is gone" in capsys.readouterr().err

    @pytest.mark.parametrize("flag", [True, False], ids=["--fighters", "default"])
    def test_resume_finds_a_moved_sheet_in_the_fighters_folder(self, monkeypatch, ran, duo, tmp_path, flag):
        """A fight recorded with the sheets at their old place (.../fighters/B.json, before data/) finds B.json by
        name in the fighters folder: --fighters DIR, else the default one."""
        folder = self.resumable(duo, tmp_path, sheets=[duo[0]["_path"], str(tmp_path / "old" / "fighters" / "B.json")])
        if flag:
            monkeypatch.setattr(sys, "argv", ["fight.py", "--resume", str(folder), "--fighters", str(tmp_path)])
        else:
            monkeypatch.setattr(F, "FIGHTERS_PATH", tmp_path)
            monkeypatch.setattr(sys, "argv", ["fight.py", "--resume", str(folder)])
        assert F.main() == 0
        assert [c["name"] for c in ran[0].chars] == ["A", "B"]
        assert ran[0].chars[1]["_path"] == duo[1]["_path"]

    def test_resume_needs_settings(self, monkeypatch, ran, tmp_path):
        monkeypatch.setattr(sys, "argv", ["fight.py", "--resume", str(tmp_path)])
        with pytest.raises(SystemExit, match="no fight.settings"):
            F.main()

    def test_auto_flag(self, monkeypatch, ran, duo, capsys):
        monkeypatch.setattr(sys, "argv", ["fight.py", duo[0]["_path"], duo[1]["_path"], "--auto", "B"])
        assert F.main() == 0
        assert ran[0].auto == {"B"}
        monkeypatch.setattr(sys, "argv", ["fight.py", duo[0]["_path"], duo[1]["_path"], "--auto", "Nobody"])
        with pytest.raises(SystemExit):
            F.main()
        assert "--auto 'Nobody'" in capsys.readouterr().err

    def test_resume_keeps_auto_and_adds_flags(self, monkeypatch, ran, duo, tmp_path):
        folder = self.resumable(duo, tmp_path, auto=["Wolf 1", "Gone"])  # a name no longer in the fight is dropped
        monkeypatch.setattr(sys, "argv", ["fight.py", "--resume", str(folder), "--auto", "A"])
        assert F.main() == 0
        assert ran[0].auto == {R.fid(ran[0].by_name("Wolf 1")), "A"}

    def test_older_settings_have_no_auto(self, monkeypatch, ran, duo, tmp_path):
        folder = self.resumable(duo, tmp_path)  # written before `auto` was saved
        assert "auto" not in json.loads((folder / F.SETTINGS).read_text(encoding="utf-8"))
        monkeypatch.setattr(sys, "argv", ["fight.py", "--resume", str(folder)])
        assert F.main() == 0
        assert ran[0].auto == set()


# =========================================================================== the fight folder's logs


class TestNarrationLog:
    """log.txt and narration.txt in the fight's folder: the narrator lines by round, the turns that do nothing left
    out."""

    @staticmethod
    def run(chars, test, folder, init, *, log=True, **kw):
        app = RecordingApp(chars, "", None, log_path=folder / F.LOG_FILE if log else None, **kw)
        app.dice = initiative(chars, init)

        async def go():
            async with app.run_test(size=(180, 60)) as pilot:
                await start(app, pilot)
                await test(app, pilot)

        asyncio.run(go())
        return app

    @staticmethod
    async def wait(app, pilot, dest=None):
        """The actor does nothing, after moving to `dest` when given."""
        await choose(app, pilot, "wait")
        if dest is not None:
            app.dest = dest
        app.action_act()
        await settled(pilot)

    @staticmethod
    def moved(app, name):
        """The movement sentences of `name`'s turns that moved and then did nothing, from the logged summaries."""
        out = []
        for line in app.logged:
            if line.startswith(f"[{name} ") and f". {name}: do nothing" in line:
                out.append(line[1 : line.index(f" {name}: do nothing")])
        return out

    def test_rounds_waits_and_skips(self, make_char, tmp_path, fight):
        trap = fixture_sheet(fight, "blade_trap", tmp_path / "den")
        R.place_scene(trap, (7, 7), [trap])
        a, b = make_char("A", initiative=5), make_char("B", initiative=1)
        R.place_scene(a, (2, 2), [trap, a])
        R.place_scene(b, (2, 5), [trap, a, b])
        moves = {1: (3, 2), 3: (4, 2)}  # A moves in rounds 1 and 3; round 2 is quiet; B never moves
        path = tmp_path / "bout" / F.NARRATION_FILE

        async def t(app, pilot):
            while app.round_no <= 3:
                mover = app.actor["name"] == "A"
                await self.wait(app, pilot, moves.get(app.round_no) if mover else None)
            assert any("Blade trap" in line and "skips the turn" in line for line in app.logged)
            m1, m3 = self.moved(app, "A")
            assert path.read_text(encoding="utf-8") == f"Round 1\n{m1}\n\nRound 3\n{m3}\n\n"

        app = self.run([a, b, trap], t, tmp_path / "bout", (1, 1, 1))
        text = path.read_text(encoding="utf-8")
        assert "Round 2" not in text and "Round 4" not in text  # quiet rounds: no heading
        assert "nothing" not in text
        assert (tmp_path / "bout" / F.LOG_FILE).exists() and len(self.moved(app, "A")) == 2

    def test_a_finished_fight_writes_its_round(self, make_char, tmp_path):
        finisher = migrate_action(
            {
                "id": "finisher",
                "name": "finisher",
                "category": "strike",
                "target": "opponent",
                "range": ["apart", "striking", "clinch"],
                "cost": 0,
                "auto": True,
                "damage": "1d6",
            }
        )
        chars = [
            make_char("Marco", initiative=9, actions=[finisher]),
            make_char("Dario", current={"hp": -9, "knockdowns": 1, "conditions": {"down": None, "wounded": None}}),
        ]
        path = tmp_path / "bout" / F.NARRATION_FILE

        async def t(app, pilot):
            app.dice = ScriptedDice({"damage": 6})
            await choose(app, pilot, "finisher", "Dario")
            app.action_act()
            await settled(pilot)
            assert app.over
            said = next(line for line in app.logged if line.startswith("[Marco: finisher"))
            assert path.read_text(encoding="utf-8") == f"Round 1\n{said[1:-1]}\n\n"  # before quitting

        self.run(chars, t, tmp_path / "bout", (1, 1))

    def test_quit_then_resume_appends(self, make_char, tmp_path):
        a, b = on_map((make_char("A", initiative=5), 2, 2), (make_char("B", initiative=1), 2, 7))
        folder = tmp_path / "bout"
        path = folder / F.NARRATION_FILE

        async def first(app, pilot):
            await self.wait(app, pilot, (3, 2))  # A, round 1
            await self.wait(app, pilot)  # B
            await self.wait(app, pilot, (4, 2))  # A, round 2: then quit
            assert app.round_no == 2

        one = self.run([a, b], first, folder, (1, 1), creature_dir=folder)
        m1, m2 = self.moved(one, "A")
        assert path.read_text(encoding="utf-8") == f"Round 1\n{m1}\n\nRound 2\n{m2}\n\n"
        saved = F.load_settings(folder)
        assert one.session.state.scenario["round"] == 2  # the round is the fight state's now
        assert saved["scenario_state"] is None and saved["round"] == 1

        async def again(app, pilot):
            assert app.round_no == 2 and app.actor["name"] == "B"  # the saved order and actor: nothing is rolled
            await self.wait(app, pilot)  # B: round 3 starts
            await self.wait(app, pilot, (5, 2))  # A, round 3
            await self.wait(app, pilot)  # B: round 4 starts
            await self.wait(app, pilot, (6, 2))

        chars = [a, b]
        two = self.run(chars, again, folder, (), creature_dir=folder)  # the saved order and round: nothing rolled
        m3, m4 = self.moved(two, "A")
        assert path.read_text(encoding="utf-8") == (
            f"Round 1\n{m1}\n\nRound 2\n{m2}\n\nRound 3\n{m3}\n\nRound 4\n{m4}\n\n"
        )

    def test_no_log_writes_neither_file(self, make_char, tmp_path):
        a, b = on_map((make_char("A", initiative=5), 2, 2), (make_char("B", initiative=1), 2, 7))
        folder = tmp_path / "bout"

        async def t(app, pilot):
            await self.wait(app, pilot, (3, 2))
            await self.wait(app, pilot)

        self.run([a, b], t, folder, (1, 1), log=False, creature_dir=folder)
        assert not (folder / F.LOG_FILE).exists() and not (folder / F.NARRATION_FILE).exists()

    def test_an_older_log_left_beside_is_noted(self, duo, tmp_path):
        folder = tmp_path / "logs" / "2026-10-15_120000"
        folder.mkdir(parents=True)
        (folder.parent / "2026-10-15_120000.txt").write_text("an old line\n", encoding="utf-8")

        async def t(app, pilot):
            pass

        self.run(duo, t, folder, (1, 1))
        first = (folder / F.LOG_FILE).read_text(encoding="utf-8").splitlines()[0]
        assert "older log" in first and "2026-10-15_120000.txt" in first


# =========================================================================== AI-played fighters (auto-play)


def entry(app, action_id, score, tied=False, simulated=True):
    """A suggest() entry for a test: only what rank_with_repeats() reads."""
    r = {
        "action": {"id": action_id, "name": action_id},
        "target": None,
        "score": score,
        "parts": [],
        "simulated": simulated,
        "heuristic": score,
    }
    if tied:
        r["tied"] = True
    return r


class TestRepeats:
    """The anti-loop penalty on the AI's suggestion (fight.py rank_with_repeats / history)."""

    def ids(self, ranked):
        return [r["action"]["id"] for r in ranked]

    def test_no_history_keeps_suggests_order(self, duo):
        async def t(app, pilot):
            ranked = [
                entry(app, "x", 3.0),
                entry(app, "y", 2.0, tied=True),
                entry(app, "z", 1.0),
                entry(app, "rest", 0.5, simulated=False),
            ]
            assert self.ids(app.autoplay.rank_with_repeats(ranked)) == ["x", "y", "z", "rest"]
            assert not any("repeat" in r for r in ranked)

        drive(duo, t, init=(1, 1))

    def test_penalty_values_and_rerank(self, duo):
        async def t(app, pilot):
            fp, name = app.autoplay.fingerprint(), app.actor["name"]
            for n, pen in ((1, 0.5), (2, 1.5), (3, 3.0)):
                app.history[(name, "x", fp)] = n
                ranked = [entry(app, "x", 10.0), entry(app, "y", 9.0)]
                out = app.autoplay.rank_with_repeats(ranked)
                assert ranked[0]["repeat"] == pen and ranked[0]["played"] == n
                assert "repeat" not in ranked[1]
                assert (self.ids(out)[0] == "x") == (pen < 1.0)  # x leads by 1.0

        drive(duo, t, init=(1, 1))

    def test_clear_best_is_kept(self, duo):
        async def t(app, pilot):
            app.history[(app.actor["name"], "x", app.autoplay.fingerprint())] = 2  # penalty 1.5
            ranked = [entry(app, "x", 10.0), entry(app, "y", 5.0)]
            assert self.ids(app.autoplay.rank_with_repeats(ranked)) == ["x", "y"]

        drive(duo, t, init=(1, 1))

    def test_tied_moves_count_as_the_best_and_keep_their_order(self, duo):
        async def t(app, pilot):
            app.history[(app.actor["name"], "x", app.autoplay.fingerprint())] = 1
            ranked = [
                entry(app, "x", 4.0),
                entry(app, "y", 3.9, tied=True),
                entry(app, "z", 3.8, tied=True),
                entry(app, "w", 1.0),
                entry(app, "rest", 9.0, simulated=False),
            ]
            # x pays 0.5, so the tied y and z (at the best's 4.0) pass it, in suggest()'s order; the unplayed
            # moves stay behind the played-out block whatever their heuristic
            assert self.ids(app.autoplay.rank_with_repeats(ranked)) == ["y", "z", "x", "w", "rest"]

        drive(duo, t, init=(1, 1))

    def test_other_fighters_and_situations_are_separate(self, duo):
        async def t(app, pilot):
            fp = app.autoplay.fingerprint()
            app.history[("B", "x", fp)] = 5  # someone else's repeats
            app.history[(app.actor["name"], "x", fp + (("ghost", 1, (), ()),))] = 5  # another situation
            ranked = [entry(app, "x", 2.0), entry(app, "y", 1.9)]
            assert self.ids(app.autoplay.rank_with_repeats(ranked)) == ["x", "y"]

        drive(duo, t, init=(1, 1))

    def test_stances_are_not_progress(self, duo):
        async def t(app, pilot):
            fp = app.autoplay.fingerprint()
            R.st(app.actor)["conditions"]["guarding"] = None
            R.st(app.actor)["conditions"]["bracing"] = 1
            assert app.autoplay.fingerprint() == fp
            R.st(app.actor)["conditions"]["dazed"] = 2
            assert app.autoplay.fingerprint() != fp
            R.st(app.actor)["conditions"]["dazed"] = 1  # the timer isn't part of it
            again = app.autoplay.fingerprint()
            R.st(app.actor)["conditions"]["dazed"] = 3
            assert app.autoplay.fingerprint() == again
            R.st(app.actor)["hp"] -= 1
            assert app.autoplay.fingerprint() != again

        drive(duo, t, init=(1, 1))

    def test_real_turns_count_alternation_and_the_users_too(self, duo, monkeypatch, tmp_path):
        pass

        async def t(app, pilot):
            a, b = app.by_name("A"), app.by_name("B")
            # a dry run counts for nothing
            await choose(app, pilot, "guard")
            app.action_dry_run()
            assert app.history == {}
            seen = []
            for _ in range(2):  # A and B each cover up, twice: nothing changes, so the situation repeats
                fp = app.autoplay.fingerprint()
                for who in ("A", "B"):
                    assert app.actor["name"] == who
                    await choose(app, pilot, "guard")
                    app.action_act()
                    await settled(pilot)
                seen.append(fp)
            assert seen[0] == seen[1]
            assert app.history[("A", "guard", seen[0])] == 2
            assert app.history[("B", "guard", seen[0])] == 2

        drive(duo, t, init=(1, 1))

    def test_history_is_not_saved(self, duo, tmp_path):
        """A fight starts with no history and the settings file carries none, so a resume starts clean."""

        async def t(app, pilot):
            assert app.history == {}
            app.history[("A", "guard", app.autoplay.fingerprint())] = 3
            assert "history" not in app.settings() and "guard" not in F.json.dumps(app.settings())

        drive(duo, t, init=(1, 1))

    def test_penalized_pick_says_so(self, duo):
        async def t(app, pilot):
            app.history[(app.actor["name"], "x", app.autoplay.fingerprint())] = 2
            ranked = app.autoplay.rank_with_repeats([entry(app, "x", 10.0)])
            assert "repeat -1.5" in app.autoplay.explain_pick(ranked[0])
            assert "repeat" not in app.autoplay.explain_pick(entry(app, "y", 1.0))

        drive(duo, t, init=(1, 1))

    def test_a_loop_breaks_in_a_real_suggestion(self, make_char, monkeypatch, tmp_path):
        """Auto fighter whose best moves are marginal: after some repeats a different move is on top."""
        pass
        chars = [make_char("A", initiative=5), make_char("B", initiative=1)]

        async def t(app, pilot):
            first = app.autoplay.rank_with_repeats(AI_suggest(app))[0]["action"]["id"]
            fp = app.autoplay.fingerprint()
            for _ in range(60):
                app.history[(app.actor["name"], first, fp)] = app.history.get((app.actor["name"], first, fp), 0) + 1
                nxt = app.autoplay.rank_with_repeats(AI_suggest(app))[0]["action"]["id"]
                if nxt != first:
                    return
            raise AssertionError(f"still {first} after 60 repeats")

        drive(chars, t, init=(1, 1))


class TestStall:
    """The fight's stall clock (ai-breaks-standoffs): noted after every turn, passed to the AI, logged, not saved."""

    async def cover(self, app, pilot, rounds: int):
        for _ in range(rounds):
            for who in ("A", "B"):
                assert app.actor["name"] == who
                await choose(app, pilot, "guard")
                app.action_act()
                await settled(pilot)

    def test_two_cover_up_rounds_stall_it(self, duo, monkeypatch):
        pass

        async def t(app, pilot):
            assert app.stall.quiet == 0
            app.action_dry_run()  # a dry run is no turn
            await settled(pilot)
            assert app.stall.run == 0
            await self.cover(app, pilot, 1)
            assert app.stall.quiet == 1 and not any("has stalled" in line for line in app.logged)
            await self.cover(app, pilot, 1)
            assert app.stall.quiet == 2
            said = [line for line in app.logged if "has stalled" in line]
            assert said == ["The fight has stalled (2 rounds): idle moves cost more"]
            await self.cover(app, pilot, 1)  # one more step: said again
            assert [line for line in app.logged if "has stalled" in line][-1] == (
                "The fight has stalled (3 rounds): idle moves cost more"
            )

        drive(duo, t, init=(1, 1))

    def test_a_hit_resets_it(self, duo, monkeypatch):
        pass

        async def t(app, pilot):
            await self.cover(app, pilot, 2)
            assert app.stall.quiet == 2
            R.st(app.by_name("B"))["hp"] -= 2  # as if A's turn had hurt B
            before = app.autoplay.stall_view()
            R.st(app.by_name("B"))["hp"] -= 2
            app.autoplay.note_stall(before)
            assert app.stall.quiet == 0

        drive(duo, t, init=(1, 1))

    def test_skipped_turns_count(self, make_char, monkeypatch):
        pass
        chars = [make_char("A", initiative=5), make_char("B", initiative=3), make_char("C", initiative=1)]

        async def t(app, pilot):
            R.st(app.by_name("C"))["hp"] = 0
            R.knock_down(app.by_name("C"), Events())
            await self.cover(app, pilot, 2)  # C skips each round: three turns a round, all quiet
            assert app.stall.quiet == 2 and app.stall.run == 6

        drive(chars, t, init=(1, 1, 1))

    def test_the_suggestion_gets_the_clock_and_says_so(self, duo, monkeypatch):
        pass
        seen = []
        real = F.AI.suggest

        def spy(*args, **kw):
            seen.append(kw.get("stall"))
            return real(*args, **kw)

        monkeypatch.setattr(F.AI, "suggest", spy)

        async def t(app, pilot):
            app.stall.quiet = 3
            app.action_ai_suggest(quiet=True)
            assert seen == [3]
            r = entry(app, "guard", 1.0)
            r["parts"], r["stalling"] = [("guarding", 0.3), ("stamina", -0.2), (F.AI.STALLING, -2.0)], 2.0
            assert "stalling -2.0" in app.autoplay.explain_pick(r, top=1)  # shown whatever the cut

        drive(duo, t, init=(1, 1))

    def test_not_saved_a_resume_starts_fresh(self, duo, monkeypatch):
        pass

        async def t(app, pilot):
            await self.cover(app, pilot, 2)
            assert app.stall.quiet == 2
            assert "stall" not in F.json.dumps(app.settings())

        drive(duo, t, init=(1, 1))

        async def again(app, pilot):  # the same sheets, a new app: what a resume builds
            assert app.stall.quiet == 0 and app.stall.run == 0 and app.stall.best_gap is None

        drive(duo, again)  # (the saved order is kept: nothing is rolled)


def AI_suggest(app):
    return F.AI.suggest(app.actor, app.chars, app.env, app.sides, app.lethal, grid=app.grid)


class TestAutoplay:
    @pytest.fixture(autouse=True)
    def fast(self, monkeypatch, tmp_path):
        monkeypatch.setattr(F, "DELAY", 0.001)  # Textual timers divide by the interval
        pass

    def run(self, chars, test, *, auto=(), init=(1, 1), seed=1, creature_dir=None, still=True):
        """`still=False`: the fight plays itself from the start (every fighter auto), so it is never settled: only
        wait for the app's start."""
        app = RecordingApp(chars, "", None, creature_dir=creature_dir, auto=auto)
        app.dice = initiative(chars, init, otherwise=Dice(seed))

        async def go():
            async with app.run_test(size=(180, 60)) as pilot:
                if still:
                    await start(app, pilot, workers=False)  # the AI may still be thinking: some tests look at that
                else:
                    await until(pilot, lambda: app.ready, what="FightApp.ready")
                await test(app, pilot)

        asyncio.run(go())
        return app

    @staticmethod
    def acts(app):
        return [line for line in app.logged if line.startswith("[ACT]")]

    def test_auto_fighter_answers(self, duo):
        async def t(app, pilot):
            assert app.actor["name"] == "A" and self.acts(app) == []  # A is the user's: nothing plays on its own
            await choose(app, pilot, "guard")
            app.action_act()
            await until(pilot, lambda: len(self.acts(app)) == 2)
            await settled(pilot)
            assert app.actor["name"] == "A" and len(self.acts(app)) == 2  # B played once, then it's A again
            ai = next(i for i, line in enumerate(app.logged) if line.startswith("   AI (B):"))
            assert ai < app.logged.index(self.acts(app)[1])  # the reason comes before the outcome
            assert on_disk(duo[1]) == R.st(app.by_name("B"))  # B's turn was saved
            assert app.auto_streak == 1

        self.run(duo, t, auto={"B"})

    def test_an_auto_turn_walks_up_and_acts(self, make_char):
        """The AI's pick includes its destination: the auto turn moves (saved, logged) and then acts. B hits harder
        than A (an even pair may as well taunt from afar and step back)."""
        chars = on_map(
            (make_char("A", initiative=5), 2, 4), (make_char("B", stats={"STR": 8, "TEC": 8}, initiative=1), 6, 4)
        )

        async def t(app, pilot):
            await choose(app, pilot, "wait")
            app.action_act()
            await until(pilot, lambda: len(self.acts(app)) == 2)
            await settled(pilot)
            assert app.actor["name"] == "A"
            where = on_disk(chars[1])["position"]
            assert R.cell_dist(where, (2, 4)) <= 1 and where != [6, 4]  # B walked up to A
            assert any(line.startswith("   B moves 6,4 -> ") for line in app.logged)
            assert any("[moves next to A" in line for line in app.logged if line.startswith("   AI (B):"))

        self.run(chars, t, auto={"B"})

    def test_auto_turn_leaves_the_next_fighter_alone(self, duo):
        """Highlight events queued by the auto turn's selection don't land on the next fighter's panes."""
        R.set_range_scene(duo[0], duo[1], "striking")
        for c in duo:
            c.session.save()

        async def t(app, pilot):
            await choose(app, pilot, "guard", "B")
            app.action_act()
            await until(pilot, lambda: len(self.acts(app)) == 2)
            for _ in range(5):
                await settled(pilot)
            assert not self.acts(app)[1].startswith("[ACT] B tries: cover up")  # B picked something else
            assert app.actor["name"] == "A"
            assert (app.action_id, app.last_action["A"], app.target_id) == ("guard", "guard", "B")

        self.run(duo, t, auto={"B"})

    def test_status_marks_auto(self, duo):
        async def t(app, pilot):
            rows = roster_of(app)
            assert " AI " not in rows["A"][0] + " " and "B AI" in rows["B"][0]

        self.run(duo, t, auto={"B"})

    def test_pause_and_step(self, duo, monkeypatch):
        monkeypatch.setattr(F, "DELAY", 60)  # the timer never fires during the test

        async def t(app, pilot):
            await until(pilot, lambda: app.auto_timer is not None)  # picked (by the worker), waiting to play
            assert app.actor["name"] == "A"
            await press(pilot, "p")
            assert app.auto_paused and app.auto_timer is None
            await settled(pilot)
            assert self.acts(app) == []
            await press(pilot, "full_stop")  # one turn, still paused
            await until(pilot, lambda: len(self.acts(app)) == 1)
            await settled(pilot)
            assert len(self.acts(app)) == 1 and app.actor["name"] == "B" and app.auto_paused
            assert app.auto_timer is None and app.auto_streak == 0  # a step is the user's call: no streak
            await press(pilot, "full_stop")
            await until(pilot, lambda: len(self.acts(app)) == 2)
            await settled(pilot)
            assert len(self.acts(app)) == 2 and app.actor["name"] == "A"
            await press(pilot, "p")  # resume: A's turn is picked and scheduled again
            await until(pilot, lambda: app.auto_timer is not None)
            assert not app.auto_paused
            assert "Auto-play resumed" in app.logged

        self.run(duo, t, auto={"A", "B"})

    def test_toggle_key(self, duo, monkeypatch):
        monkeypatch.setattr(F, "DELAY", 60)

        async def t(app, pilot):
            assert app.actor["name"] == "A" and app.auto == set()
            await press(pilot, "A")
            await until(pilot, lambda: app.auto_timer is not None)
            assert app.auto == {"A"}
            await press(pilot, "A")  # taken back before it played
            assert app.auto == set() and app.auto_timer is None and self.acts(app) == []
            assert "A is played by you again" in app.logged
            await press(pilot, "full_stop")  # not an auto fighter: nothing plays
            assert self.acts(app) == []

        self.run(duo, t)

    def test_stale_timer_plays_nothing(self, duo, monkeypatch):
        monkeypatch.setattr(F, "DELAY", 60)

        async def t(app, pilot):
            await until(pilot, lambda: app.auto_best is not None)  # A's pick is in and scheduled
            turn = app.turn_no
            app.auto_paused = True  # paused after it was scheduled (without cancelling the timer)
            app.autoplay.auto_fire(turn)
            assert self.acts(app) == []
            app.auto_paused = False
            await choose(app, pilot, "guard")
            app.action_act()  # the user plays A's turn themselves: the turn changes
            await settled(pilot)
            n = len(self.acts(app))
            app.auto.discard("B")
            app.autoplay.auto_fire(turn)  # the old turn's timer
            assert len(self.acts(app)) == n

        self.run(duo, t, auto={"A", "B"})

    def test_two_auto_enemies_fight_to_the_end(self, duo):
        async def t(app, pilot):
            await until(
                pilot, lambda: app.over or app.auto_paused, timeout=90
            )  # a whole AI fight: slow when the machine runs the full selection
            assert not all(F.standing(c) for c in app.chars), app.logged[-5:]  # someone down, dead or out cold
            assert app.over or any("nobody left to fight" in line for line in app.logged)
            assert app.auto_streak < F.AUTO_ROUNDS * len(app.order)

        R.set_range_scene(duo[0], duo[1], "striking")  # apart, these two only taunt each other
        for c in duo:
            c.session.save()
        self.run(duo, t, auto={"A", "B"}, seed=3, still=False)

    def test_only_allies_left_pauses(self, make_char):
        chars = [
            make_char("A", initiative=5, side="bar"),
            make_char("B", side="bar"),
            make_char("C", current={"hp": 0, "conditions": {"down": None}}),
        ]

        async def t(app, pilot):
            assert app.auto_paused and self.acts(app) == []
            assert any("nobody left to fight" in line for line in app.logged)

        self.run(chars, t, auto={"A", "B"}, init=(1, 1, 1))

    def test_nothing_but_waiting_pauses_at_the_cap(self, duo, monkeypatch, tmp_path):
        only_wait = tmp_path / "wait.json"
        only_wait.write_text(json.dumps({"actions": [next(a for a in R.common_actions() if a["id"] == "wait")]}))
        monkeypatch.setattr(R, "COMMON_PATH", only_wait)
        R.reload_library()
        use_library(duo[0].session)
        monkeypatch.setattr(AP, "AUTO_ROUNDS", 3)

        async def t(app, pilot):
            await until(pilot, lambda: app.auto_paused)
            assert len(self.acts(app)) == 6 and app.auto_streak == 6  # 3 rounds of two fighters
            assert any("3 rounds of AI turns in a row" in line for line in app.logged)

        self.run(duo, t, auto={"A", "B"}, still=False)

    @pytest.mark.parametrize("chair_first", [False, True])  # the object it wants isn't just the one highlighted
    def test_auto_pick_up_takes_the_chosen_object(self, duo, monkeypatch, tmp_path, chair_first, fight):
        pool = tmp_path / "pool.json"
        pool.write_text(
            json.dumps({"actions": [a for a in R.common_actions() if a["id"] in ("pick_up", "swing_object", "wait")]})
        )
        monkeypatch.setattr(R, "COMMON_PATH", pool)
        R.reload_library()
        use_library(fight)
        chair = {"name": "chair", "tags": ["heavy", "swingable"]}
        bottle = {"name": "beer bottle", "tags": ["light", "swingable", "throwable", "breakable"]}
        fight.set_ground([chair, bottle] if chair_first else [bottle, chair])
        picks = []
        real = F.AI.suggest
        monkeypatch.setattr(F.AI, "suggest", lambda *a, **k: picks.append(real(*a, **k)) or picks[-1])

        async def t(app, pilot):
            await until(pilot, lambda: len(self.acts(app)) == 1)
            best = picks[0][0]
            assert best["action"]["id"] == "pick_up"
            assert on_disk(duo[0])["holding"] == best["object"]
            assert all(o is not best["object"] for o in fight.state.ground) and len(fight.state.ground) == 1

        R.set_range_scene(duo[0], duo[1], "striking")  # nothing to swing yet: the pick-up is the move
        for c in duo:
            c.session.save()
        self.run(duo, t, auto={"A"})

    def test_sides_screen_auto_column(self, duo, tmp_path, monkeypatch):
        monkeypatch.setattr(F, "DELAY", 60)
        folder = tmp_path / "fight"

        async def t(app, pilot):
            await press(pilot, "g")
            box = next(b for b in app.screen.query(F.Tick) if b.name == "B")
            assert not box.value and str(box.render()).startswith("[ ]")
            box.value = True
            await settled(pilot)
            assert str(box.render()).startswith("[x]")
            await press(pilot, "escape")
            assert app.auto == {"B"} and F.load_settings(folder)["auto"] == ["B"]
            assert any(line.startswith("Sides:") and "B on their own (down) [AI]" in line for line in app.logged)

        self.run(duo, t, creature_dir=folder)

    # ------------------------------------------------------------------ the AI's pick is computed off the screen's thread

    @staticmethod
    def slow(monkeypatch, seconds=0.0):
        """A suggest() that takes a while (on the harness its worker waits for the test anyway), and its threads."""
        real, seen = F.AI.suggest, []

        def slowly(*a, **k):
            seen.append(threading.current_thread())
            time.sleep(seconds)
            return real(*a, **k)

        monkeypatch.setattr(F.AI, "suggest", slowly)
        monkeypatch.setattr(F, "DELAY", 60)  # the pick stays pending: the turn is not played behind the test
        return seen

    def test_the_screen_stays_responsive_while_the_pick_computes(self, duo, monkeypatch):
        seen = self.slow(monkeypatch)

        async def t(app, pilot):
            assert app.thinking and app.actor["name"] == "A" and app.auto_best is None
            await press(pilot, "g", workers=False)  # a key is handled meanwhile: the sides screen opens
            assert isinstance(app.screen, FD.Sides) and app.thinking
            await press(pilot, "escape", workers=False)
            assert not isinstance(app.screen, FD.Sides)
            assert app.query_one("#act", Button).disabled and app.query_one("#dry", Button).disabled
            app.do_action(dry=False)  # Act is refused until the pick is in
            assert self.acts(app) == [] and any("still thinking" in n for n, _ in app.notes)
            await until(pilot, lambda: not app.thinking, timeout=30)
            assert seen  # the pick ran in the context's worker (the adapter's runs it on a thread)
            assert app.auto_best is not None and app.auto_timer is not None  # the result was applied
            assert not app.query_one("#act", Button).disabled

        self.run(duo, t, auto={"A"})

    def test_the_pick_is_computed_on_copies(self, duo, monkeypatch):
        """The AI stands the actor on cells while it thinks: on copies, so the map never draws them there."""
        real, given = F.AI.suggest, []

        def probing(actor, scene, *a, **k):
            given.append((actor, list(scene)))
            return real(actor, scene, *a, **k)

        monkeypatch.setattr(F.AI, "suggest", probing)
        monkeypatch.setattr(F, "DELAY", 60)

        async def t(app, pilot):
            await until(pilot, lambda: not app.thinking and app.auto_best is not None, timeout=30)
            actor, scene = given[0]
            live = {R.fid(c): R.st(c) for c in app.chars}
            assert R.fid(actor) == R.fid(app.actor) and R.st(actor) is not live[R.fid(actor)]
            assert all(R.st(c) is not live[R.fid(c)] for c in scene)
            target = app.auto_best[0]["target"]
            assert target is None or R.fid(target) in live  # the pick still names the fight's fighters

        self.run(duo, t, auto={"A"})

    def test_a_result_that_lands_after_a_pause_is_dropped(self, duo, monkeypatch):
        self.slow(monkeypatch)

        async def t(app, pilot):
            assert app.thinking
            await press(pilot, "p", workers=False)  # paused while the pick is being computed
            await until(pilot, lambda: not app.thinking, timeout=30)
            await settled(pilot)
            assert app.auto_paused and app.auto_best is None and app.auto_timer is None and self.acts(app) == []
            assert not any(line.startswith("   AI (A):") for line in app.logged)

        self.run(duo, t, auto={"A"})

    def test_a_resume_while_thinking_keeps_the_pick(self, duo, monkeypatch):
        self.slow(monkeypatch)

        async def t(app, pilot):
            await press(pilot, "p", workers=False)
            await press(pilot, "p", workers=False)  # paused and resumed before the pick came in
            await until(pilot, lambda: app.auto_best is not None, timeout=30)  # the pick is in
            assert not app.auto_paused and not app.thinking and app.auto_timer is not None

        self.run(duo, t, auto={"A"})

    def test_a_failing_suggestion_pauses_instead_of_crashing(self, duo, monkeypatch):
        def broken(*a, **k):
            raise RuntimeError("boom")

        monkeypatch.setattr(F.AI, "suggest", broken)

        async def t(app, pilot):
            await until(pilot, lambda: app.auto_paused)
            assert any("the AI failed for A: RuntimeError: boom" in line for line in app.logged)
            assert not app.thinking and not app.query_one("#act", Button).disabled

        self.run(duo, t, auto={"A"})

    def test_thirty_ai_fighters_are_not_paused_after_two_hundred_turns(self, duo):
        async def t(app, pilot):
            app.order = app.order * 15  # a turn order of 30
            app.auto_streak = 200
            assert app.autoplay.auto_stop_reason() is None
            app.auto_streak = F.AUTO_ROUNDS * 30
            assert "30 rounds" in app.autoplay.auto_stop_reason()

        self.run(duo, t)

    def test_the_loop_check_ignores_a_fight_beyond_the_horizon(self, make_char, tmp_path):
        """With more than a few fighters within reach, the situation is the actor's neighbourhood: someone else's
        blow far away doesn't make it a new one, and a change next to the actor does."""
        rows = ["." * 50 for _ in range(50)]
        big = tmp_path / "big.json"
        big.write_text(json.dumps({"name": "big", "rows": rows, "legend": {}}))
        near = [make_char(f"N{i}", side="red", file=f"n{i}.json", initiative=9) for i in range(8)]
        far = [make_char(f"F{i}", side="blue", file=f"f{i}.json") for i in range(2)]
        placed = [(c, 5 + i % 4, 5 + i // 4) for i, c in enumerate(near)] + [(c, 40 + i, 40) for i, c in enumerate(far)]
        chars = on_map_in(big, *placed)
        app = RecordingApp(chars, "", None, map_path=str(big))
        app.dice = ScriptedDice({"initiative": always(1)})

        async def t(app, pilot):
            actor = app.actor
            base = app.autoplay.fingerprint()
            assert len(base) < len(chars)  # the neighbourhood, not everyone
            far_one = next(c for c in chars if c["name"].startswith("F"))
            R.st(far_one)["hp"] -= 3
            assert app.autoplay.fingerprint() == base  # a distant fight goes on
            close = next(c for c in app.chars if c is not actor and R.cell_dist(R.position(c), R.position(actor)) <= 3)
            R.st(close)["hp"] -= 3
            assert app.autoplay.fingerprint() != base

        async def go():
            async with app.run_test(size=(180, 60)) as pilot:
                await start(app, pilot)
                await t(app, pilot)

        asyncio.run(go())


# =========================================================================== variety in the AI's picks


class TestVariety:
    """The fight screen's varied pick (ai.pick_varied()): its own seeded generator, drawn once per turn,
    recency noted after real turns, the explanation."""

    @pytest.fixture(autouse=True)
    def fast(self, monkeypatch):
        monkeypatch.setattr(F, "DELAY", 0.001)
        pass

    @staticmethod
    def play(chars, test, *, seed=7, auto=(), variety=True, rng=None, still=True):
        app = RecordingApp(chars, "", seed, auto=auto, variety=variety)
        if rng is not None:
            app.dice = rng

        async def go():
            async with app.run_test(size=(180, 60)) as pilot:
                if still:
                    await start(app, pilot)
                else:
                    await until(pilot, lambda: app.ready, what="FightApp.ready")
                await test(app, pilot)

        asyncio.run(go())
        return app

    def test_the_generator_is_the_fights_own(self, duo):
        a = RecordingApp(duo, "", 7)
        b = RecordingApp(duo, "", 7)
        assert a.ai_rng is not a.dice.source
        assert a.ai_rng.random() == b.ai_rng.random()  # seeded: f"{seed}:ai"
        assert a.ai_rng.getstate() != __import__("random").Random(7).getstate()

    def test_same_seed_same_fight(self, make_char, monkeypatch):
        import copy

        monkeypatch.setattr(AP, "AUTO_ROUNDS", 3)  # six auto turns, then it pauses
        logs = []

        async def t(app, pilot):
            await until(pilot, lambda: app.over or app.auto_paused, timeout=30, what="the fight pauses or ends")
            logs.append(list(app.logged))

        for _ in range(2):  # the same fighters made again, the fight started over: the same fight
            duo = [make_char("A", initiative=5), make_char("B", initiative=1)]
            duo[0].session.reset([R.fid(c) for c in duo])  # (a saved order would be kept, not rolled again)
            self.play(duo, t, auto={"A", "B"}, still=False)
        assert sum(line.startswith("[ACT]") for line in logs[0]) >= 2
        assert logs[0] == logs[1]

    def test_the_dice_dont_move(self, make_char):
        drawn = {}

        def run(variety):
            import copy

            rng = Dice(7, record=True)

            async def t(app, pilot):
                await until(
                    pilot,
                    lambda: any(line.startswith("[ACT]") for line in app.logged),
                    timeout=30,
                    what="A's first turn",
                )
                drawn[variety] = [x.value for x in rng.asked]

            duo = [make_char("A", initiative=5), make_char("B", initiative=1)]
            duo[0].session.reset([R.fid(c) for c in duo])  # the fight started over, so initiative is rolled again
            self.play(duo, t, auto={"A"}, variety=variety, rng=rng, still=False)

        run(True)
        run(False)
        on, off = drawn[True], drawn[False]
        assert len(on) > 2 and len(off) > 2  # initiative, then the first turn's dice
        n = min(len(on), len(off))
        assert on[:n] == off[:n]  # the same rolls, whatever move was picked

    def test_suggest_then_play(self, duo, monkeypatch):
        real = F.AI.suggest

        def all_close(*args, **kw):  # every played-out move a close call: the draw matters
            got = real(*args, **kw)
            for r in got:
                if r.get("simulated"):
                    r["tied"] = True
            return got

        monkeypatch.setattr(F.AI, "suggest", all_close)

        async def t(app, pilot):
            await press(pilot, "i")
            first = (app.action_id, app.target_id, app.dest)
            note = app.ai_note["lines"][0]
            assert "picked among" in note and "close calls" in note
            await press(pilot, "i")
            assert (app.action_id, app.target_id, app.dest) == first  # drawn once this turn
            app.auto.add("A")
            app.auto_paused = True  # `.` plays the turn now, through the worker
            await press(pilot, ".")
            await until(pilot, lambda: "A" in app.recent, what="A's turn played")
            assert app.recent["A"] == (first[0], None)  # the move played is the one suggested

        self.play(duo, t)

    def test_recency_is_noted_after_real_turns_only(self, duo):
        async def t(app, pilot):
            await choose(app, pilot, "guard")
            app.action_dry_run()
            await settled(pilot)
            assert "A" not in app.recent  # a dry run is no turn
            app.action_act()
            await until(pilot, lambda: app.actor["name"] == "B", what="B's turn")
            assert app.recent["A"] == ("guard", None)
            assert "recent" not in F.json.dumps(app.settings())  # not saved

        self.play(duo, t)

    def test_variety_off_takes_the_first(self, duo):
        async def t(app, pilot):
            ranked = [entry(app, "x", 3.0), entry(app, "y", 3.0, tied=True)]
            app.recent.note("A", "x")
            assert [r["action"]["id"] for r in app.autoplay.vary_pick(ranked)] == ["x", "y"]

        self.play(duo, t, variety=False)

    def test_explanation_says_the_close_calls_and_recency(self, duo):
        async def t(app, pilot):
            app.recent.note("A", "x")
            ranked = [entry(app, "x", 3.0), entry(app, "y", 2.9, tied=True), entry(app, "z", 2.8)]
            out = app.autoplay.vary_pick(ranked)
            pick = out[0]
            assert pick["close_calls"] == 2  # x paid 0.75: y (tied, at 3.0) and z (2.8) are left within 0.5
            assert pick["action"]["id"] in ("y", "z")
            assert "[picked among 2 close calls]" in app.autoplay.explain_pick(pick)
            x = next(r for r in out if r["action"]["id"] == "x")
            assert "used last turn -0.75" in app.autoplay.explain_pick(x)
            again = app.autoplay.vary_pick(
                [entry(app, "x", 3.0), entry(app, "y", 2.9, tied=True), entry(app, "z", 2.8)]
            )
            assert again[0]["action"]["id"] == pick["action"]["id"]  # the same turn, the same ranking: one draw

        self.play(duo, t)


# =========================================================================== auto-play delay


class TestAutoplayDelay:
    @pytest.fixture(autouse=True)
    def quiet(self, monkeypatch, tmp_path):
        pass

    def run(self, chars, test, *, auto=(), delay=None, creature_dir=None):
        app = RecordingApp(chars, "", None, creature_dir=creature_dir, auto=auto, delay=delay)
        app.dice = initiative(chars, (1, 1), otherwise=Dice(1))
        app.timers = []
        real = app.later

        def spy(seconds, name, fn):
            app.timers.append(seconds)
            return real(60, name, fn)  # never fires during the test (the harness's clock stands still)

        app.later = spy

        async def go():
            async with app.run_test(size=(180, 60)) as pilot:
                await start(app, pilot)
                await test(app, pilot)

        asyncio.run(go())
        return app

    def test_default_is_the_constant(self, duo, monkeypatch):
        assert fight_app(duo, "", None).delay == F.DELAY == 0.8
        monkeypatch.setattr(F, "DELAY", 2)
        assert fight_app(duo, "", None).delay == 2

    def test_keys_step_the_ladder(self, duo):
        async def t(app, pilot):
            await press(pilot, "plus")
            assert app.delay == 0.4
            await press(pilot, "minus")
            await press(pilot, "minus")
            assert app.delay == 1.5
            assert [x for x in app.logged if x.startswith("Auto-play delay")] == [
                "Auto-play delay: 0.4 s",
                "Auto-play delay: 0.8 s",
                "Auto-play delay: 1.5 s",
            ]
            await press(pilot, "equals_sign")  # the same as plus
            assert app.delay == 0.8

        self.run(duo, t)

    def test_ends_of_the_ladder(self, duo):
        async def t(app, pilot):
            app.delay = 0.2
            await press(pilot, "plus")
            assert app.delay == 0 and "Auto-play delay: 0 s" in app.logged
            n = len(app.logged)
            await press(pilot, "plus")
            assert app.delay == 0 and len(app.logged) == n
            assert "already as fast as it goes" in app.notes[-1][0]
            app.delay = F.DELAYS[-1]
            await press(pilot, "minus")
            assert app.delay == 6 and "already as slow as it goes" in app.notes[-1][0]

        self.run(duo, t)

    def test_off_the_ladder(self, duo):
        async def t(app, pilot):
            await press(pilot, "plus")
            assert app.delay == 0.8
            app.delay = 1
            await press(pilot, "minus")
            assert app.delay == 1.5

        self.run(duo, t, delay=1)

    def test_timer_uses_the_delay(self, duo):
        async def t(app, pilot):
            await until(pilot, lambda: app.timers)
            assert app.timers == [3]

        self.run(duo, t, auto={"A"}, delay=3)

    def test_zero_uses_min_delay(self, duo):
        async def t(app, pilot):
            await until(pilot, lambda: app.timers)
            assert app.timers == [F.MIN_DELAY] and app.delay == 0

        self.run(duo, t, auto={"A"}, delay=0)

    def test_scheduled_turn_keeps_its_delay(self, duo):
        async def t(app, pilot):
            await until(pilot, lambda: app.timers)
            assert app.timers == [3]
            await press(pilot, "plus")  # the pending timer is untouched
            assert app.delay == 1.5 and app.timers == [3] and app.auto_timer is not None
            await press(pilot, "full_stop")  # A plays; B's turn is picked with the new delay
            await until(pilot, lambda: app.timers[-1] == 1.5)
            assert app.timers[-1] == 1.5

        self.run(duo, t, auto={"A", "B"}, delay=3)

    def test_subtitle(self, duo):
        async def t(app, pilot):
            assert "AI delay" not in app.sub_title
            await press(pilot, "A")
            assert "AI delay 0.8 s" in app.sub_title
            await press(pilot, "plus")
            assert "AI delay 0.4 s" in app.sub_title
            await press(pilot, "A")
            assert "AI delay" not in app.sub_title

        self.run(duo, t)

    def test_subtitle_with_auto_fighter(self, duo):
        async def t(app, pilot):
            assert "AI delay 1.5 s" in app.sub_title and "On the ground" in app.sub_title

        self.run(duo, t, auto={"B"}, delay=1.5)

    def test_change_is_saved(self, duo, tmp_path):
        folder = tmp_path / "logs" / "fight"

        async def t(app, pilot):
            assert F.load_settings(folder)["delay"] == 0.8
            await press(pilot, "plus")
            assert F.load_settings(folder)["delay"] == 0.4

        self.run(duo, t, creature_dir=folder)


class TestDelayOption:
    @pytest.fixture
    def ran(self, monkeypatch):
        apps = []
        monkeypatch.setattr(F, "FightApp", RecordingApp)  # main() builds the fight on the harness's presenter
        monkeypatch.setattr(RecordingApp, "run", lambda self: apps.append(self))
        return apps

    def argv(self, monkeypatch, duo, *extra):
        monkeypatch.setattr(sys, "argv", ["fight.py", duo[0]["_path"], duo[1]["_path"], *extra])

    def test_option(self, monkeypatch, ran, duo):
        self.argv(monkeypatch, duo, "--delay", "1.5")
        assert F.main() == 0
        assert ran[0].delay == 1.5
        self.argv(monkeypatch, duo, "--delay", "0")
        assert F.main() == 0
        assert ran[1].delay == 0
        self.argv(monkeypatch, duo)
        assert F.main() == 0
        assert ran[2].delay == F.DELAY

    @pytest.mark.parametrize("bad", ["-1", "fast", "nan", "inf"])
    def test_invalid(self, monkeypatch, ran, duo, capsys, bad):
        self.argv(monkeypatch, duo, "--delay", bad)
        with pytest.raises(SystemExit) as e:
            F.main()
        assert e.value.code == 2 and "--delay" in capsys.readouterr().err
        assert ran == []

    def resumable(self, duo, tmp_path, **settings) -> Path:
        folder = tmp_path / "logs" / "2026-10-15_120000"
        folder.mkdir(parents=True)
        data = {"sheets": [c["_path"] for c in duo], **settings}
        (folder / F.SETTINGS).write_text(json.dumps(data), encoding="utf-8")
        return folder

    def test_resume_restores_it(self, monkeypatch, ran, duo, tmp_path):
        folder = self.resumable(duo, tmp_path, delay=0.2)
        monkeypatch.setattr(sys, "argv", ["fight.py", "--resume", str(folder)])
        assert F.main() == 0
        assert ran[0].delay == 0.2

    def test_option_wins_over_saved(self, monkeypatch, ran, duo, tmp_path):
        folder = self.resumable(duo, tmp_path, delay=0.2)
        monkeypatch.setattr(sys, "argv", ["fight.py", "--resume", str(folder), "--delay", "3"])
        assert F.main() == 0
        assert ran[0].delay == 3

    def test_older_settings_default(self, monkeypatch, ran, duo, tmp_path):
        folder = self.resumable(duo, tmp_path)
        assert "delay" not in json.loads((folder / F.SETTINGS).read_text(encoding="utf-8"))
        monkeypatch.setattr(sys, "argv", ["fight.py", "--resume", str(folder)])
        assert F.main() == 0
        assert ran[0].delay == 0.8


class TestMotionSpeed:
    """fight-screen "Motion speed": `}` / `{` step MOTION_SPEEDS, --motion-speed sets it, fight.settings keeps it."""

    def run(self, chars, test, *, motion_speed=None, creature_dir=None):
        app = RecordingApp(chars, "", None, creature_dir=creature_dir, motion_speed=motion_speed)
        app.dice = initiative(chars, (1, 1), otherwise=Dice(1))

        async def go():
            async with app.run_test(size=(180, 60)) as pilot:
                await start(app, pilot)
                await test(app, pilot)

        asyncio.run(go())
        return app

    def test_faster(self, duo, tmp_path):
        """Scenario "Faster": from 1, `}` twice: 1.5, then 2, each logged, the sub-title says `motion ×2`; saved."""
        folder = tmp_path / "logs" / "fight"

        async def t(app, pilot):
            assert app.motion_speed == 1 and "motion ×" not in app.sub_title
            await press(pilot, "right_curly_bracket")
            assert app.motion_speed == 1.5 and "motion ×1.5" in app.sub_title
            await press(pilot, "right_curly_bracket")
            assert app.motion_speed == 2
            assert [x for x in app.logged if x.startswith("Motion speed")] == ["Motion speed: ×1.5", "Motion speed: ×2"]
            assert "motion ×2" in app.sub_title and app.notes[-1][0] == "Motion ×2"
            assert F.load_settings(folder)["motion_speed"] == 2
            await press(pilot, "left_curly_bracket")
            await press(pilot, "left_curly_bracket")
            assert app.motion_speed == 1 and "motion ×" not in app.sub_title

        self.run(duo, t, creature_dir=folder)

    def test_slower_at_the_end_of_the_ladder(self, duo):
        """Scenario "Slower at the end of the ladder": at 0.5, `{` leaves it and warns."""

        async def t(app, pilot):
            await press(pilot, "left_curly_bracket")
            await press(pilot, "left_curly_bracket")
            assert app.motion_speed == 0.5
            n = len(app.logged)
            await press(pilot, "left_curly_bracket")
            assert app.motion_speed == 0.5 and len(app.logged) == n
            assert "already as slow as it goes" in app.notes[-1][0] and app.notes[-1][1] == "warning"
            app.motion_speed = 3.0  # MOTION_SPEEDS[-1]
            await press(pilot, "right_curly_bracket")
            assert app.motion_speed == 3 and "already as fast as it goes" in app.notes[-1][0]

        self.run(duo, t)

    def test_off_the_ladder(self, duo):
        """Scenario "Off the ladder": started at 1.2, `}` goes to 1.5 (and `{` from 1.2 to 1)."""

        async def t(app, pilot):
            assert app.motion_speed == 1.2 and "motion ×1.2" in app.sub_title
            await press(pilot, "right_curly_bracket")
            assert app.motion_speed == 1.5
            app.motion_speed = 1.2
            await press(pilot, "left_curly_bracket")
            assert app.motion_speed == 1

        self.run(duo, t, motion_speed=1.2)

    def test_the_turns_frames_take_the_speed(self, duo):
        """The speed reaches build_animation(): a played move's steps last MOVE_STEP / the speed."""
        from fights.present.map import draw as MD  # noqa: PLC0415

        async def t(app, pilot):
            app.motion = True
            m = app.board.map_view()
            seen = []
            real = m.play
            m.play = lambda anim, done=None: (seen.append(list(anim)), real(anim, done))
            a = app.actor
            cell = R.position(a)
            app.board.map_pick((cell[0], cell[1] + 1))
            await settled(pilot)
            app.action_act()
            await settled(pilot)
            steps = [f for f in seen[0] if f.phase == MD.MOVE]
            assert steps and all(f.duration == pytest.approx(MD.MOVE_STEP / 2) for f in steps)

        self.run(duo, t, motion_speed=2)


class TestMotionSpeedOption:
    @pytest.fixture
    def ran(self, monkeypatch):
        apps = []
        monkeypatch.setattr(F, "FightApp", RecordingApp)  # main() builds the fight on the harness's presenter
        monkeypatch.setattr(RecordingApp, "run", lambda self: apps.append(self))
        return apps

    def argv(self, monkeypatch, duo, *extra):
        monkeypatch.setattr(sys, "argv", ["fight.py", duo[0]["_path"], duo[1]["_path"], *extra])

    def test_option(self, monkeypatch, ran, duo):
        self.argv(monkeypatch, duo, "--motion-speed", "1.2")
        assert F.main() == 0
        assert ran[0].motion_speed == 1.2
        self.argv(monkeypatch, duo)
        assert F.main() == 0
        assert ran[1].motion_speed == 1

    @pytest.mark.parametrize("bad", ["0", "-1", "fast", "nan", "inf"])
    def test_a_bad_value(self, monkeypatch, ran, duo, capsys, bad):
        """Scenario "A bad value": --motion-speed 0 (or any non-positive, non-finite value) is a usage error."""
        self.argv(monkeypatch, duo, "--motion-speed", bad)
        with pytest.raises(SystemExit) as e:
            F.main()
        assert e.value.code == 2 and "--motion-speed" in capsys.readouterr().err
        assert ran == []

    def resumable(self, duo, tmp_path, **settings) -> Path:
        folder = tmp_path / "logs" / "2026-10-15_120000"
        folder.mkdir(parents=True)
        data = {"sheets": [c["_path"] for c in duo], **settings}
        (folder / F.SETTINGS).write_text(json.dumps(data), encoding="utf-8")
        return folder

    def test_resume_keeps_it(self, monkeypatch, ran, duo, tmp_path):
        """Scenario "Resume keeps it": a fight saved at 1.5 resumes at 1.5; --motion-speed given wins."""
        folder = self.resumable(duo, tmp_path, motion_speed=1.5)
        monkeypatch.setattr(sys, "argv", ["fight.py", "--resume", str(folder)])
        assert F.main() == 0
        assert ran[0].motion_speed == 1.5
        monkeypatch.setattr(sys, "argv", ["fight.py", "--resume", str(folder), "--motion-speed", "3"])
        assert F.main() == 0
        assert ran[1].motion_speed == 3

    def test_older_settings_default(self, monkeypatch, ran, duo, tmp_path):
        """Scenario "Resume keeps it": a fight.settings without `motion_speed` resumes at 1."""
        folder = self.resumable(duo, tmp_path)
        monkeypatch.setattr(sys, "argv", ["fight.py", "--resume", str(folder)])
        assert F.main() == 0
        assert ran[0].motion_speed == 1

    def test_played_closed_and_resumed(self, duo, tmp_path, monkeypatch, ran):
        """Scenario "Resume keeps it": played at 1.5 (the key), closed, resumed without the flag: 1.5."""
        folder = tmp_path / "logs" / "fight"
        app = RecordingApp(duo, "", None, creature_dir=folder)
        app.dice = initiative(duo, (1, 1), otherwise=Dice(1))

        async def go():
            async with app.run_test(size=(180, 60)) as pilot:
                await start(app, pilot)
                await press(pilot, "right_curly_bracket")

        asyncio.run(go())
        assert json.loads((folder / F.SETTINGS).read_text(encoding="utf-8"))["motion_speed"] == 1.5
        monkeypatch.setattr(sys, "argv", ["fight.py", "--resume", str(folder)])
        assert F.main() == 0
        assert ran[0].motion_speed == 1.5


# =========================================================================== the grid


class TestGridInTheApp:
    def test_unplaced_fighters_go_to_opposite_halves(self, make_char):
        chars = [
            make_char("A", initiative=9, side="bar"),
            make_char("B", initiative=5),
            make_char("C", initiative=1, side="bar"),
        ]

        async def t(app, pilot):
            west = {c["name"] for c in chars if R.position(c)[0] < 5}
            assert west == {"A", "C"}
            assert all(R.band_between(x, y) == "apart" for x in chars for y in chars if x is not y)
            assert all(on_disk(c)["position"] == list(R.position(c)) for c in chars)  # saved
            assert any(line.startswith("On Arena: A at ") for line in app.logged)

        drive(chars, t, init=(1, 1, 1))

    def test_a_placed_scene_keeps_its_grapples(self, make_char):
        chars = holding_scene(make_char)  # C next to A, who pins B
        c, a, b = chars

        async def t(app, pilot):
            assert R.dist(a, b) == 1 and R.band_between(a, b) == "clinch" and R.pinned_by(b) == "A"
            assert R.dist(c, a) == 1 and R.band_between(c, b) == "apart"

        drive(chars, t, init=(1, 1, 1))

    def test_dash_from_the_start(self, duo):
        async def t(app, pilot):
            await choose(app, pilot, "close_in", "B")
            app.action_act()
            await settled(pilot)
            assert R.dist(*duo) == 1 and on_disk(duo[0])["position"] == list(R.position(duo[0]))
            assert app.summaries[-1].startswith("[A closes in on B.")

        drive(duo, t, init=(5, 5), rng=ScriptedDice())

    def test_joiners_arrive_out_of_reach_and_leavers_leave_the_map(self, duo, make_char):
        newcomer = make_char("D", initiative=0, side="bar")

        async def t(app, pilot):
            assert app.join(newcomer["_path"], reset=False) is None
            d = app.by_name("D")
            assert all(R.dist(d, o) >= 2 for o in app.chars if o is not d)  # app.chars is the duo list
            assert on_disk(d)["position"] == list(R.position(d))
            assert app.leave("D") is None
            assert R.position(d) is None and "position" not in on_disk(d)

        drive(duo, t, init=(1, 1), rng=ScriptedDice({"initiative": 1}))

    def test_the_map_is_saved_in_the_settings(self, duo, tmp_path):
        room = tmp_path / "room.json"
        room.write_text(
            json.dumps(
                {
                    "name": "Bar",
                    "rows": ["#####", "#...#", "#...#", "#####"],
                    "legend": {"#": {"name": "the wall", "tags": ["wall"], "blocks": True}},
                }
            )
        )
        folder = tmp_path / "fight"
        app = RecordingApp(duo, "", None, creature_dir=folder, map_path=str(room))
        app.dice = ScriptedDice({"initiative:A": 1, "initiative:B": 1})

        async def go():
            async with app.run_test(size=(180, 60)) as pilot:
                await start(app, pilot)
                assert F.load_settings(folder)["map"] == str(room)
                assert all(1 <= R.position(c)[0] <= 3 and 1 <= R.position(c)[1] <= 2 for c in duo)

        asyncio.run(go())


# =========================================================================== the map pane, destinations, placement


def on_map(*placements):
    """Place (char, x, y) triples in order and save them: positions and ranges consistent, as the engine keeps them."""
    done = []
    for c, x, y in placements:
        R.place_scene(c, (x, y), done)
        done.append(c)
    for c in done:
        c.session.save()
    return [c for c, _, _ in placements]


def on_map_in(path, *placements):
    """on_map() on another map (a file): (char, x, y) triples, placed and saved."""
    grid, done = R.load_map(path), []
    for c, x, y in placements:
        R.place_scene(c, (x, y), done, grid)
        done.append(c)
    for c in done:
        c.session.save()
    return [c for c, _, _ in placements]


def cell_style(text, grid, x, y) -> str:
    """The style string of map cell (x, y) in map_text()'s output (2 characters per cell, one line per row)."""
    i = y * (2 * grid["w"] + 1) + 2 * x
    return " ".join(str(s.style) for s in text.spans if s.start <= i < s.end)


def cell_text(text, grid, x, y) -> str:
    i = y * (2 * grid["w"] + 1) + 2 * x
    return text.plain[i : i + 2]


def run_app(app, test, size=(180, 60)):
    async def go():
        async with app.run_test(size=size) as pilot:
            await start(app, pilot, screen=FD.MapPick)  # a catalog: the start waits on the picker
            await test(app, pilot)

    asyncio.run(go())
    return app


def test_label_of():
    assert F.label_of("Marco", ["Marco", "Dario"]) == "Ma"
    assert F.label_of("A", ["A", "B"]) == "A "
    assert [F.label_of(n, ["Wolf", "Wolf 2", "Dario"]) for n in ("Wolf", "Wolf 2")] == ["W1", "W2"]
    assert F.label_of("Dario", ["Wolf", "Wolf 2", "Dario"]) == "Da"


class TestMapPane:
    def test_fighters_features_and_sides(self, make_char):
        m, d = on_map(
            (make_char("Marco", initiative=5, side="bar"), 2, 3),
            (make_char("Dario", initiative=1, side="street"), 5, 3),
        )

        async def t(app, pilot):
            view = mapv(app)
            assert view.display  # wide terminal: shown
            assert "the wall" not in str(view.render())  # no legend in the pane: hovering a cell says what it is
            assert (
                app.board.describe_cell((0, 0)) == "the wall (blocks)" and app.board.describe_cell((4, 9)) == "the door"
            )
            assert app.board.describe_cell((2, 3)).endswith("Marco (bar)")
            text = F.map_text(app.grid, app.chars, sides=app.sides, colors=app.side_colors, actor=app.actor)
            assert cell_text(text, app.grid, 2, 3) == "Ma" and cell_text(text, app.grid, 5, 3) == "Da"
            assert cell_text(text, app.grid, 0, 0) == "##" and cell_text(text, app.grid, 4, 9) == "DD"
            assert cell_text(text, app.grid, 1, 1) == "· "
            ma, da = cell_style(text, app.grid, 2, 3), cell_style(text, app.grid, 5, 3)
            assert app.side_colors["bar"] in ma and app.side_colors["street"] in da
            assert app.side_colors["bar"] != app.side_colors["street"]
            assert "reverse" in ma and "reverse" not in da  # Marco's turn

        drive([m, d], t, init=(5, 5))

    def test_down_dimmed_auto_underlined(self, make_char):
        a, b = on_map((make_char("A"), 2, 3), (make_char("B", current={"hp": 0}), 6, 3))
        text = F.map_text(R.default_grid(), [a, b], auto={"A"})
        assert "underline" in cell_style(text, R.default_grid(), 2, 3)
        assert "dim" in cell_style(text, R.default_grid(), 6, 3)
        assert F.NO_SIDE_COLOR in cell_style(text, R.default_grid(), 2, 3)  # on their own: grey

    def test_m_toggles_the_pane_on_a_narrow_terminal(self, duo):
        app = RecordingApp(duo, "", None)
        app.dice = ScriptedDice({"initiative:A": 1, "initiative:B": 1})

        async def t(app, pilot):
            view = mapv(app)
            assert not view.display  # under 100 columns: hidden
            await press(pilot, "m")
            assert view.display and app.focused == "map"
            await press(pilot, "m")  # the tall map: the turn panel and the details give it their rows
            assert view.display and app.map_tall and app.focused == "map"
            await press(pilot, "m")
            assert not view.display and not app.map_tall and app.focused == "actions"

        run_app(app, t, size=(90, 50))

    def test_refreshed_after_a_turn(self, make_char):
        a, b = on_map((make_char("A", initiative=5), 2, 4), (make_char("B", initiative=1), 7, 4))

        async def t(app, pilot):
            await choose(app, pilot, "close_in", "B")
            app.action_act()
            await settled(pilot)
            view = mapv(app)
            plain = str(view.render())
            row = plain.splitlines()[4 + view.pad[1]]  # the arena is centred in the pane's frame
            assert row.index("A ") + 2 == row.index("B ")  # A's label right next to B's now

        drive([a, b], t, init=(5, 5), rng=ScriptedDice())


class TestDestination:
    def chars(self, make_char, bx=8, by=1):
        return on_map((make_char("A", initiative=5), 2, 4), (make_char("B", initiative=1), bx, by))

    def test_cursor_stays_inside_the_reachable_cells(self, make_char):
        chars = self.chars(make_char)

        async def t(app, pilot):
            view = mapv(app)
            await press(pilot, "m")
            assert app.focused == "map" and view.cursor == (2, 4)
            assert view.shade == set(R.reachable(app.actor, app.chars, app.grid))
            for _ in range(6):
                await press(pilot, "right")
            assert view.cursor == (5, 4)  # speed 3: the last reachable cell that way
            for _ in range(6):
                await press(pilot, "l")
            assert view.cursor == (5, 4)
            await press(pilot, "k", "k")
            assert view.cursor == (5, 2)
            assert app.dest is None  # moving the cursor sets nothing
            await press(pilot, "enter")
            assert app.dest == (5, 2)
            await press(pilot, "escape")
            assert app.dest is None and view.cursor == (2, 4)

        drive(chars, t, init=(5, 5))

    def test_walking_away_from_a_downed_clinch_partner(self, make_char, fight):
        """A re-clinched B, who is down (and let go once already): A's reachable cells are shaded, not just A's own."""
        a, b = self.chars(make_char, bx=3, by=4)
        clinch(a, b)
        R.st(b)["hp"] = 0
        R.st(b)["conditions"]["down"] = None
        R.st(b)["let_go"] = True
        fight.save()

        async def t(app, pilot):
            view = mapv(app)
            await until(pilot, lambda: app.actor is not None and app.actor["name"] == "A")
            assert R.band_between(app.actor, app.by_name("B")) == "clinch"
            await press(pilot, "m")
            assert (1, 4) in view.shade and len(view.shade) > 1  # two cells from B

        drive([a, b], t, init=(5, 5))

    def test_enter_then_act_moves_and_jabs(self, make_char):
        chars = self.chars(make_char, bx=5, by=4)

        async def t(app, pilot):
            await press(pilot, "m", "right", "right", "enter")
            assert app.dest == (4, 4)
            await choose(app, pilot, "jab", "B")
            assert app.actions.check(app.selected_action(), real=True) is None
            app.action_act()
            await settled(pilot)
            assert on_disk(chars[0])["position"] == [4, 4] and R.band_between(*chars) == "striking"
            assert "   A moves 2,4 -> 4,4" in app.logged
            assert any(line.startswith("[ACT]") and "jab" in line for line in app.logged)
            assert app.actor["name"] == "B" and app.dest is None  # the next turn starts standing still

        drive(chars, t, init=(5, 5), rng=ScriptedDice({"attack": 1, "defense": 10}))  # jab misses

    def test_a_click_sets_the_destination(self, make_char):
        chars = self.chars(make_char)

        async def t(app, pilot):
            px, py = mapv(app).pad  # the arena centred in the frame
            await click(pilot, "#mappane", offset=(2 + px + 2 * 3, 1 + py + 4))  # border + padding, then cell 3,4
            assert app.dest == (3, 4)
            await click(pilot, "#mappane", offset=(2 + px + 2 * 8, 1 + py + 8))  # out of reach: nothing
            assert app.dest == (3, 4)

        drive(chars, t, init=(5, 5))

    def test_actions_follow_the_destination(self, make_char):
        chars = self.chars(make_char, bx=6, by=4)

        async def t(app, pilot):
            jab = next(a for a in R.all_actions(app.actor) if a["id"] == "jab")
            app.board.map_pick((3, 4))  # 3 cells from B
            await settled(pilot)
            assert "wrong range" in app.actions.check(jab, real=False)
            ol = app.query_one("#actions", OptionList)
            assert "✗ jab" in str(ol.get_option("jab").prompt)
            await choose(app, pilot, "jab", "B")
            assert "From 3,4" in str(app.query_one("#detail", Static).render())
            app.board.map_pick((5, 4))  # next to B
            await settled(pilot)
            assert app.actions.check(jab, real=False) is None

        drive(chars, t, init=(5, 5))

    def test_dash_shades_farther_and_keeps_a_valid_destination(self, make_char):
        chars = self.chars(make_char)

        async def t(app, pilot):
            await choose(app, pilot, "jab", "B")
            near = app.board.shade_cells()
            await choose(app, pilot, "close_in")
            far = app.board.shade_cells()
            assert near < far and (7, 4) in far and (7, 4) not in near
            app.board.map_pick((7, 4))
            await settled(pilot)
            assert app.dest == (7, 4) and app.actions.check(app.selected_action(), real=True) is None
            await choose(app, pilot, "jab")  # out of the free move's reach: back to standing still
            assert app.dest is None

        drive(chars, t, init=(5, 5))

    def test_dash_to_the_chosen_cell(self, make_char):
        chars = self.chars(make_char)

        async def t(app, pilot):
            await choose(app, pilot, "close_in", "B")
            app.board.map_pick((6, 6))
            await settled(pilot)
            app.action_act()
            await settled(pilot)
            assert on_disk(chars[0])["position"] == [6, 6]

        drive(chars, t, init=(5, 5), rng=ScriptedDice())

    def test_dry_run_uses_the_destination_on_copies(self, make_char):
        chars = self.chars(make_char, bx=5, by=4)

        async def t(app, pilot):
            app.board.map_pick((4, 4))
            await choose(app, pilot, "jab", "B")
            app.action_dry_run()
            await settled(pilot)
            assert "   A moves 2,4 -> 4,4" in app.logged
            assert R.position(chars[0]) == (2, 4) and on_disk(chars[0])["position"] == [2, 4]
            assert mapv(app).border_subtitle.startswith("dry run")
            assert app.dest == (4, 4)  # still chosen for the real act

        drive(chars, t, init=(5, 5), rng=ScriptedDice({"attack": 1, "defense": 10}))

    def test_away_cell_for_a_slipping_action(self, make_char):
        spin = action(id="spin", name="spin", range=["striking", "clinch"], set_range="apart", category="movement")
        a, b = on_map((make_char("A", initiative=5, actions=[spin]), 3, 4), (make_char("B", initiative=1), 4, 4))

        async def t(app, pilot):
            await choose(app, pilot, "jab", "B")
            await press(pilot, "w")
            assert not app.away_mode  # jab doesn't slip away
            await choose(app, pilot, "spin")
            await press(pilot, "w")
            view = mapv(app)
            cells = app.board.away_cells()
            assert app.away_mode and app.focused == "map" and view.shade == set(cells)
            assert (2, 3) in cells
            view.cursor = (2, 3)
            await press(pilot, "enter")
            assert app.away == (2, 3) and not app.away_mode and app.dest is None
            assert "Slips away to 2,3" in str(app.query_one("#detail", Static).render())
            app.action_act()
            await settled(pilot)
            assert on_disk(a)["position"] == [2, 3] and R.band_between(a, b) == "apart"

        drive([a, b], t, init=(5, 5), rng=ScriptedDice({"attack": 9, "defense": 2}))

    def test_ai_suggestion_sets_the_destination(self, make_char):
        """`i` picks the destination with the action (replacing whatever was picked), shows it and plays nothing."""
        chars = self.chars(make_char, bx=5, by=4)

        async def t(app, pilot):
            app.board.map_pick((3, 4))  # the user's own pick is replaced
            await settled(pilot)
            best = app.action_ai_suggest()
            await settled(pilot)
            assert best["to"] is not None and app.dest == tuple(best["to"])
            assert R.cell_dist(app.dest, R.position(chars[1])) == 1 and app.dest in app.board.shade_cells_for_dest()
            assert app.target_id == "B" and app.actions.check(app.selected_action(), real=True) is None
            assert mapv(app).home == app.dest  # the map shows it
            assert "[moves next to B" in app.ai_note["lines"][0]
            assert not any(line.startswith("[ACT]") for line in app.logged)
            assert on_disk(chars[0])["position"] == [2, 4]  # nothing moved

        drive(chars, t, init=(5, 5))

    def test_ai_suggestion_stays_put_when_it_is_in_reach(self, make_char):
        chars = on_map((make_char("A", initiative=5), 4, 4), (make_char("B", initiative=1), 5, 4))

        async def t(app, pilot):
            app.board.map_pick((3, 4))
            await settled(pilot)
            best = app.action_ai_suggest()
            await settled(pilot)
            assert best["to"] is None and app.dest is None

        drive(chars, t, init=(5, 5))


class TestThenMove:
    """W: the second destination, the move after the action."""

    def detail(self, app) -> str:
        return str(app.query_one("#detail", Static).render())

    def test_jab_then_circle(self, make_char):
        a, b = on_map((make_char("A", initiative=5), 3, 2), (make_char("B", initiative=1), 4, 2))

        async def t(app, pilot):
            await choose(app, pilot, "jab", "B")
            await press(pilot, "W")
            view = mapv(app)
            assert app.then_mode and app.focused == "map" and view.cursor == (3, 2)
            assert view.shade == R.then_reach(
                app.selected_action(), a, b, None, app.chars, sides=app.sides, grid=app.grid
            )
            view.cursor = (4, 1)
            await press(pilot, "enter")
            assert app.then == (4, 1) and not app.then_mode and app.dest is None
            await until(pilot, lambda: "Then moves to 4,1" in self.detail(app))
            app.action_act()
            await settled(pilot)
            assert on_disk(a)["position"] == [4, 1]
            assert "   A then moves 3,2 -> 4,1" in app.logged
            assert app.actor is b and app.then is None and not app.then_mode  # B's turn starts without one

        drive([a, b], t, init=(5, 5), rng=ScriptedDice({"attack": 1, "defense": 10}))

    def test_esc_clears_it(self, make_char):
        a, b = on_map((make_char("A", initiative=5), 3, 2), (make_char("B", initiative=1), 4, 2))

        async def t(app, pilot):
            await choose(app, pilot, "jab", "B")
            await press(pilot, "W")
            mapv(app).cursor = (4, 1)
            await press(pilot, "enter")
            assert app.then == (4, 1)
            await press(pilot, "W")
            await press(pilot, "escape")
            assert app.then is None and not app.then_mode

        drive([a, b], t, init=(5, 5))

    def test_not_for_a_dash(self, make_char):
        a, b = on_map((make_char("A", initiative=5), 2, 4), (make_char("B", initiative=1), 8, 1))

        async def t(app, pilot):
            await choose(app, pilot, "close_in", "B")
            await press(pilot, "W")
            assert ("W: close_in carries the whole move", "warning") in app.notes
            assert app.then is None and not app.then_mode

        drive([a, b], t, init=(5, 5))

    def test_warned_before_the_roll(self, make_char):
        a, b = on_map((make_char("A", initiative=5), 3, 4), (make_char("B", initiative=1), 4, 4))

        async def t(app, pilot):
            await choose(app, pilot, "shove", "B")
            await press(pilot, "W")
            mapv(app).cursor = (4, 4)
            await press(pilot, "enter")
            assert app.then == (4, 4)
            await until(pilot, lambda: "Then moves to 4,4" in self.detail(app))
            assert (
                "only if the action clears the way (now: can't reach 4,4 after the action: taken by B)"
                in self.detail(app)
            )
            assert app.actions.check(app.selected_action(), real=True) is None  # legal: it is judged after the shove

        drive([a, b], t, init=(5, 5))

    def test_a_new_destination_drops_it(self, make_char):
        a, b = on_map((make_char("A", initiative=5), 2, 4), (make_char("B", initiative=1), 8, 1))

        async def t(app, pilot):
            await choose(app, pilot, "guard")
            await press(pilot, "W")
            mapv(app).cursor = (2, 7)
            await press(pilot, "enter")
            assert app.then == (2, 7)
            app.board.map_pick((4, 4))  # two cells of the speed spent before: 2,7 is three more away
            await settled(pilot)
            assert app.dest == (4, 4) and app.then is None

        drive([a, b], t, init=(5, 5))

    def test_the_ai_pick_sets_it(self, make_char):
        a, b = on_map(
            (
                make_char(
                    "A", initiative=5, current={"holding": {"name": "beer bottle", "tags": ["light", "throwable"]}}
                ),
                2,
                4,
            ),
            (make_char("B", initiative=1, speed=4), 7, 4),
        )

        async def t(app, pilot):
            pick = next(
                r
                for r in F.AI.suggest(a, app.chars, app.env, app.sides, app.lethal, grid=app.grid, deep=False)
                if r.get("then")
            )
            app.autoplay.select_pick(pick)
            await settled(pilot)
            assert app.then == tuple(pick["then"])
            await until(pilot, lambda: f"Then moves to {R.fmt_cell(pick['then'])}" in self.detail(app))

        drive([a, b], t, init=(5, 5))


class TestPlacement:
    def app(self, chars, **kw):
        app = RecordingApp(chars, "", None, placement=True, **kw)
        app.dice = ScriptedDice({"initiative": always(5)})
        return app

    def test_by_cursor_and_undo(self, make_char):
        chars = [make_char("A", initiative=5), make_char("B", initiative=1)]

        async def t(app, pilot):
            screen = app.screen
            assert isinstance(screen, FD.Placement) and screen.current is chars[0]
            assert app.logged[-1] == "Order: A > B"  # no turn yet
            view = screen.query_one("#placemap", F.MapView)
            first = view.cursor
            assert first == app.suggest_cell(chars[0]) and R.position(chars[0]) is None
            await press(pilot, "enter")
            assert R.position(chars[0]) == first and screen.current is chars[1]
            await press(pilot, "u")
            assert R.position(chars[0]) is None and screen.current is chars[0]
            await press(pilot, "right", "enter")
            assert R.position(chars[0]) == (first[0] + 1, first[1])
            view.cursor = (first[0] + 2, first[1])
            await press(pilot, "enter")  # right next to A
            assert not isinstance(app.screen, FD.Placement)
            assert R.position(chars[1]) == (first[0] + 2, first[1]) and R.band_between(*chars) == "striking"
            assert on_disk(chars[1])["position"] == [first[0] + 2, first[1]]
            assert "--- Turn 1: A's turn ---" in app.logged

        run_app(self.app(chars), t)

    def test_drawn_before_any_key(self, make_char):
        chars = [make_char("A", initiative=5), make_char("B", initiative=1)]

        async def t(app, pilot):
            screen = app.screen
            assert "Place A" in str(screen.query_one("#placehead", Static).content)
            view = screen.query_one("#placemap", F.MapView)
            assert "·" in str(view.content) and R.fmt_cell(view.cursor) in str(view.border_title)
            # the fight screen behind it too: everyone in the table, nobody's turn yet
            assert len(roster_of(app)) == 2 and "▶" not in app.roster_text.plain
            back = app.query_one("#map", F.MapView)
            assert "·" in str(back.content) and not back.shade
            await press(pilot, "enter")
            assert "A" in str(back.content)

        run_app(self.app(chars), t)

    def test_taken_cells_are_not_offered(self, make_char):
        chars = [make_char("A", initiative=5), make_char("B", initiative=1)]

        async def t(app, pilot):
            screen = app.screen
            view = screen.query_one("#placemap", F.MapView)
            await press(pilot, "enter")
            assert R.position(chars[0]) not in view.shade and (0, 0) not in view.shade

        run_app(self.app(chars), t)

    def test_a_auto_places_sides_on_opposite_halves(self, make_char):
        chars = [make_char("A", initiative=5, side="bar"), make_char("B", initiative=1, side="street")]

        async def t(app, pilot):
            assert isinstance(app.screen, FD.Placement)
            await press(pilot, "a")
            assert not isinstance(app.screen, FD.Placement)
            (ax, _), (bx, _) = R.position(chars[0]), R.position(chars[1])
            assert (ax < 5) != (bx < 5) and R.dist(*chars) >= 2
            assert any(line.startswith("On Arena: A at") and "(auto)" in line for line in app.logged)

        run_app(self.app(chars), t)

    def with_a_body(self, make_char):
        """Marco and Lucia unplaced, Dario dead (no cell) where he fell, 5,5."""
        return [
            make_char("Marco", initiative=5),
            make_char("Lucia", initiative=1),
            make_char("Dario", initiative=3, current={"hp": -30, "conditions": {"down": None}, "died_at": [5, 5]}),
        ]

    def check_the_body(self, app, dario):
        assert R.position(dario) is None and R.st(dario)["died_at"] == [5, 5] and "position" not in on_disk(dario)
        assert all(R.position(app.by_name(n)) not in (None, (5, 5)) for n in ("Marco", "Lucia"))
        text = F.map_text(app.grid, app.chars)
        assert cell_text(text, app.grid, 5, 5) == "Da" and cell_style(text, app.grid, 5, 5) == F.DEAD_STYLE
        line = next(x for x in app.logged if x.startswith("On Arena: "))
        assert "Marco at" in line and "Lucia at" in line and "Dario" not in line

    def test_the_dead_are_not_placed(self, make_char):
        chars = self.with_a_body(make_char)

        async def t(app, pilot):
            screen = app.screen
            assert isinstance(screen, FD.Placement) and screen.names == ["Marco", "Lucia"]
            await press(pilot, "enter")  # Marco on the suggested cell
            await press(pilot, "a")  # Lucia auto-placed
            assert not isinstance(app.screen, FD.Placement)
            self.check_the_body(app, chars[2])

        run_app(self.app(chars), t)

    def test_auto_placement_skips_the_dead(self, make_char):
        chars = self.with_a_body(make_char)
        app = RecordingApp(chars, "", None)
        app.dice = ScriptedDice({"initiative:Marco": 5, "initiative:Lucia": 5, "initiative:Dario": 5})

        async def t(app, pilot):
            assert not isinstance(app.screen, FD.Placement)
            self.check_the_body(app, chars[2])

        run_app(app, t)

    def test_placed_fighters_skip_the_screen(self, make_char):
        chars = on_map((make_char("A", initiative=5), 2, 4), (make_char("B", initiative=1), 6, 4))

        async def t(app, pilot):
            assert not isinstance(app.screen, FD.Placement)
            assert R.position(chars[0]) == (2, 4) and app.actor["name"] == "A"

        run_app(self.app(chars), t)

    def test_joiner_placed_by_the_door(self, make_char):
        chars = on_map((make_char("A", initiative=5), 2, 4), (make_char("B", initiative=1), 6, 4))
        newcomer = make_char("D", initiative=0)

        async def t(app, pilot):
            app.dice = ScriptedDice({"initiative": 1})
            assert app.join(newcomer["_path"], reset=False) is None
            await settled(pilot)
            screen = app.screen
            assert isinstance(screen, FD.Placement) and app.placing
            view = screen.query_one("#placemap", F.MapView)
            assert view.cursor == (4, 9)  # the arena's door
            await press(pilot, "up", "enter")
            d = app.by_name("D")
            assert R.position(d) == (4, 8) and on_disk(d)["position"] == [4, 8] and not app.placing
            assert "D" in app.order

        run_app(self.app(chars), t)

    def test_spawned_wolves_each_on_their_own_cell(self, make_char, tmp_path):
        chars = on_map((make_char("A", initiative=5), 2, 4), (make_char("B", initiative=1), 6, 4))

        async def t(app, pilot):
            for _ in range(2):
                app.dice = ScriptedDice({"initiative": 1})
                err, name = app.spawn_creature("wolf")
                assert err is None
                await settled(pilot)
                assert isinstance(app.screen, FD.Placement)
                await press(pilot, "enter")
            wolves = [app.by_name("Wolf 1"), app.by_name("Wolf 2")]
            assert all(R.position(w) for w in wolves) and R.position(wolves[0]) != R.position(wolves[1])
            assert all(on_disk(w)["position"] == list(R.position(w)) for w in wolves)

        run_app(self.app(chars, creature_dir=tmp_path / "fight"), t)

    def test_esc_on_a_joiner_auto_places(self, make_char):
        chars = on_map((make_char("A", initiative=5), 2, 4), (make_char("B", initiative=1), 6, 4))
        newcomer = make_char("D", initiative=0)

        async def t(app, pilot):
            app.dice = ScriptedDice({"initiative": 1})
            app.join(newcomer["_path"], reset=False)
            await settled(pilot)
            await press(pilot, "escape")
            assert R.position(app.by_name("D")) is not None
            assert any(line.startswith("D arrives at") for line in app.logged)

        run_app(self.app(chars), t)


class TestMapMain:
    @pytest.fixture
    def ran(self, monkeypatch):
        apps = []
        monkeypatch.setattr(F, "FightApp", RecordingApp)  # main() builds the fight on the harness's presenter
        monkeypatch.setattr(RecordingApp, "run", lambda self: apps.append(self))
        return apps

    def argv(self, monkeypatch, *args):
        monkeypatch.setattr(sys, "argv", ["fight.py", *map(str, args)])

    def test_place_flag(self, monkeypatch, ran, duo):
        self.argv(monkeypatch, duo[0]["_path"], duo[1]["_path"], "--place", "A=2,2", "--no-log")
        assert F.main() == 0
        saved = state_of(ran[0].creature_dir)["fighters"]
        assert saved["A"]["position"] == [2, 2] and not saved["B"].get("position")
        assert ran[0].placement  # B is placed on the placement screen

    def test_place_errors(self, monkeypatch, ran, duo, capsys):
        for bad in ("A=0,0", "Z=2,2", "A=2"):
            self.argv(monkeypatch, duo[0]["_path"], duo[1]["_path"], "--place", bad, "--no-log")
            with pytest.raises(SystemExit):
                F.main()
        err = capsys.readouterr().err
        assert "blocks" in err and "the name of a fighter" in err and "a cell is X,Y" in err

    def test_placing_the_dead(self, monkeypatch, ran, duo, make_char, capsys):
        dario = make_char("Dario", current={"hp": -30, "conditions": {"down": None}, "died_at": [5, 5]})
        folder = resumable_here(*duo, dario)
        before = open(dario["_path"], "rb").read(), (folder / R.STATE).read_bytes()
        self.argv(monkeypatch, "--resume", folder, "--place", "Dario=3,4", "--no-log")
        with pytest.raises(SystemExit):
            F.main()
        assert "Dario is dead" in capsys.readouterr().err and not ran
        assert (open(dario["_path"], "rb").read(), (folder / R.STATE).read_bytes()) == before

    def test_auto_place_with_the_dead(self, monkeypatch, ran, duo, make_char):
        dario = make_char("Dario", current={"hp": -30, "conditions": {"down": None}, "died_at": [5, 5]})
        self.argv(
            monkeypatch,
            "--resume",
            resumable_here(*duo, dario),
            "--auto-place",
            "--no-log",
            "--map",
            R.default_map_path(),
        )
        assert F.main() == 0
        app = ran[0]
        app.dice = ScriptedDice({"initiative:A": 5, "initiative:B": 5, "initiative:Dario": 5})

        async def t(app, pilot):
            assert all(R.position(app.by_name(n)) is not None for n in ("A", "B"))
            assert R.position(app.by_name("Dario")) is None and R.st(app.by_name("Dario"))["died_at"] == [5, 5]

        run_app(app, t)

    def test_auto_place_flag(self, monkeypatch, ran, duo):
        self.argv(monkeypatch, duo[0]["_path"], duo[1]["_path"], "--auto-place", "--no-log")
        F.main()
        assert not ran[0].placement

    def write_fight(self, tmp_path, duo, map_path):
        folder = tmp_path / "fight"
        folder.mkdir(parents=True, exist_ok=True)
        on_map((duo[0], 1, 1), (duo[1], 3, 2))
        (folder / F.SETTINGS).write_text(
            json.dumps(
                {
                    "sheets": [os.path.abspath(c["_path"]) for c in duo],
                    "sides": {},
                    "lethal": {},
                    "env": "",
                    "map": str(map_path),
                }
            )
        )
        return folder

    def room(self, tmp_path, name="room.json"):
        path = tmp_path / name
        path.write_text(
            json.dumps(
                {
                    "name": "Bar",
                    "rows": ["#####", "#...#", "#...#", "#####"],
                    "legend": {"#": {"name": "the wall", "tags": ["wall"], "blocks": True}},
                }
            )
        )
        return path

    def test_resume_keeps_positions_and_the_map(self, monkeypatch, ran, duo, tmp_path):
        room = self.room(tmp_path)
        folder = self.write_fight(tmp_path, duo, room)
        self.argv(monkeypatch, "--resume", folder)
        F.main()
        app = ran[0]
        assert app.map_path == str(room) and app.grid["name"] == "Bar"
        assert [R.position(c) for c in app.chars] == [(1, 1), (3, 2)]

    def test_map_flag_wins(self, monkeypatch, ran, duo, tmp_path):
        folder = self.write_fight(tmp_path, duo, self.room(tmp_path))
        other = self.room(tmp_path, "other.json")
        self.argv(monkeypatch, "--resume", folder, "--map", other)
        F.main()
        assert ran[0].map_path == str(other)

    def test_missing_map_falls_back_to_the_arena(self, monkeypatch, ran, duo, tmp_path, capsys):
        folder = self.write_fight(tmp_path, duo, tmp_path / "gone.json")
        self.argv(monkeypatch, "--resume", folder)
        F.main()
        assert ran[0].map_path is None and ran[0].grid["name"] == "Arena"
        assert "is gone, going on in the default arena" in capsys.readouterr().err

    def test_resumed_app_saves_the_map_and_skips_placement(self, duo, tmp_path):
        room = self.room(tmp_path)
        folder = self.write_fight(tmp_path, duo, room)
        app = RecordingApp(duo, "", None, creature_dir=folder, map_path=str(room), placement=True)
        app.dice = ScriptedDice({"initiative:A": 5, "initiative:B": 5})

        async def t(app, pilot):
            assert not isinstance(app.screen, FD.Placement)
            assert F.load_settings(folder)["map"] == str(room)
            assert [R.position(c) for c in duo] == [(1, 1), (3, 2)]

        run_app(app, t)


# =========================================================================== the dead on the map


class TestTheDeadOnTheMap:
    KILL = action(id="kill", name="kill", damage="1d6", source="character")

    def test_a_kill_through_act_leaves_a_body(self, make_char):
        a, b, c = on_map(
            (make_char("A", initiative=9, actions=[self.KILL]), 3, 4),
            (make_char("B", initiative=1, current={"hp": -8, "conditions": {"down": None}}), 4, 4),
            (make_char("C", initiative=1), 7, 7),
        )

        async def t(app, pilot):
            await choose(app, pilot, "kill", "B")
            app.action_act()
            await settled(pilot)
            assert R.dead(b) and R.position(b) is None and R.st(b)["died_at"] == [4, 4]
            assert on_disk(b)["died_at"] == [4, 4]
            view = mapv(app)
            plain = str(view.render())
            px, py = view.pad  # the arena centred in the pane's frame
            assert plain.splitlines()[4 + py][px + 8 : px + 10] == "B "
            assert app.board.describe_cell((4, 4)).endswith("B's body")
            text = F.map_text(app.grid, app.chars, sides=app.sides, colors=app.side_colors)
            assert cell_text(text, app.grid, 4, 4) == "B " and cell_style(text, app.grid, 4, 4) == F.DEAD_STYLE

        drive([a, b, c], t, init=(5, 1, 1), rng=ScriptedDice({"attack": 9, "defense": 1, "damage": 6}))

    def test_a_dry_run_kill_shows_the_body_on_the_copies(self, make_char):
        a, b, c = on_map(
            (make_char("A", initiative=9, actions=[self.KILL]), 3, 4),
            (make_char("B", initiative=1, current={"hp": -8, "conditions": {"down": None}}), 4, 4),
            (make_char("C", initiative=1), 7, 7),
        )

        async def t(app, pilot):
            await choose(app, pilot, "kill", "B")
            app.action_dry_run()
            await settled(pilot)
            assert not R.dead(b) and R.position(b) == (4, 4) and "died_at" not in R.st(b)  # nothing changed
            view = mapv(app)
            plain = str(view.render())
            px, py = view.pad
            assert plain.splitlines()[4 + py][px + 8 : px + 10] == "B "

        drive([a, b, c], t, init=(5, 1, 1), rng=ScriptedDice({"attack": 9, "defense": 1, "damage": 6}))

    def test_a_resume_draws_the_bodies(self, monkeypatch, make_char, tmp_path):
        apps = []
        monkeypatch.setattr(F, "FightApp", RecordingApp)  # main() builds the fight on the harness's presenter
        monkeypatch.setattr(RecordingApp, "run", lambda self: apps.append(self))
        a, c = on_map((make_char("A", initiative=9), 1, 1), (make_char("C", initiative=1), 7, 7))
        b = make_char("B", current={"hp": -30, "conditions": {"down": None}, "died_at": [5, 3]})
        folder = resumable_here(a, b, c)
        monkeypatch.setattr(sys, "argv", ["fight.py", "--resume", str(folder)])
        assert F.main() == 0
        app = apps[0]
        text = F.map_text(app.grid, app.chars)
        assert cell_text(text, app.grid, 5, 3) == "B " and cell_style(text, app.grid, 5, 3) == F.DEAD_STYLE
        assert F.legend_text(app.grid, app.chars, None, {}, 48).plain.endswith("dead")

    def test_picking_a_map_clears_the_bodies(self, make_char, tmp_path):
        a, c = make_char("A", initiative=9), make_char("C", initiative=1)
        b = make_char("B", current={"hp": -30, "conditions": {"down": None}, "died_at": [5, 3]})
        app = picker_app([a, b, c], creature_dir=tmp_path / "fight")
        app.dice = ScriptedDice({"initiative:A": 1, "initiative:B": 1, "initiative:C": 1})

        async def t(app, pilot):
            screen = app.screen
            assert isinstance(screen, FD.MapPick)
            screen.query_one("#picklist", OptionList).highlighted = index_of(screen, "Warehouse")
            await settled(pilot)
            await press(pilot, "enter")
            assert app.grid["name"] == "Warehouse"
            assert "died_at" not in R.st(b) and F.bodies(app.grid, app.chars) == {}
            assert "dead" not in str(mapv(app).render())
            assert R.position(b) is None and not R.needs_cell(b)  # placed nowhere on the new map either
            assert not any("B at" in line for line in app.logged)

        run_app(app, t)


# =========================================================================== objects on the map, throws, drags


class TestFeaturesInTheApp:
    BOTTLE = {"name": "beer bottle", "tags": ["light", "swingable", "throwable", "breakable"]}

    @pytest.fixture(autouse=True)
    def _ground(self, fight):
        saved = list(fight.state.ground)
        fight.set_ground([])
        yield
        fight.set_ground(saved)

    def test_objects_are_drawn_on_the_map(self, make_char, fight):
        a, b = on_map((make_char("A", initiative=5), 2, 4), (make_char("B", initiative=1), 7, 4))
        fight.set_ground([*fight.state.ground, dict(self.BOTTLE, at=[4, 4])])
        fight.set_ground([*fight.state.ground, dict(self.BOTTLE, at=[2, 4])])  # under A: the fighter is drawn

        async def t(app, pilot):
            text = F.map_text(app.grid, app.chars, objects=fight.state.ground)
            assert cell_text(text, app.grid, 4, 4) == F.OBJECT_GLYPH == "∘ "
            assert cell_text(text, app.grid, 2, 4) == "A "
            assert cell_text(text, app.grid, 5, 4) == "· "
            assert "object" in F.legend_text(app.grid, app.chars, None, {}, 30, objects=fight.state.ground).plain
            assert "object" not in F.legend_text(app.grid, app.chars, None, {}, 30).plain
            assert "∘" in str(mapv(app).render())

        drive([a, b], t, init=(5, 5), tiles="ascii")

    def test_the_picker_lists_what_is_in_reach_of_the_destination(self, make_char, fight):
        a, b = on_map((make_char("A", initiative=5), 2, 4), (make_char("B", initiative=1), 8, 1))
        fight.set_ground(
            [*fight.state.ground, dict(self.BOTTLE, at=[3, 4]), dict(self.BOTTLE, name="brick", at=[6, 4])]
        )
        near, far = fight.state.ground[-2:]

        async def t(app, pilot):
            await choose(app, pilot, "pick_up", "B")
            ol = app.query_one("#pool", F.Selector)
            assert [i for i, _ in ol.items] == ["p0"] and ol.display
            assert app.actions.chosen_object() is near
            assert app.actions.check(app.selected_action(), real=True) is None
            app.board.map_pick((5, 4))  # walk toward the brick: it is in reach from there, the bottle is not
            await settled(pilot)
            assert [i for i, _ in ol.items] == ["p1"]
            assert app.actions.chosen_object() is far
            assert app.actions.check(app.selected_action(), real=True) is None
            app.action_act()
            await settled(pilot)
            assert R.st(a)["holding"]["name"] == "brick" and list(fight.state.ground) == [near]
            assert on_disk(a)["position"] == [5, 4]

        drive([a, b], t, init=(5, 5), rng=ScriptedDice())

    def test_spawn_goes_to_the_free_cell_nearest_the_actor(self, make_char, fight):
        a, b = on_map((make_char("A", initiative=5), 2, 4), (make_char("B", initiative=1), 7, 4))

        async def t(app, pilot):
            tpl = next(o for o in R.common_objects() if o["name"] == "beer bottle")
            assert app.spawn_cell() == (2, 3)  # nobody on it, nothing on it, nearest to 2,4 (straight before diagonal)
            app.spawn(tpl)
            assert fight.state.ground[-1]["at"] == [2, 3]
            assert app.spawn_cell() == (1, 4)  # taken cells are skipped
            app.spawn(tpl, at=(5, 5))
            assert fight.state.ground[-1]["at"] == [5, 5]
            assert any("added to the ground at 5,5" in line for line in app.logged)

        drive([a, b], t, init=(5, 5))

    def test_the_spawn_screen_asks_for_a_cell(self, make_char, fight):
        a, b = on_map((make_char("A", initiative=5), 2, 4), (make_char("B", initiative=1), 7, 4))

        async def t(app, pilot):
            await press(pilot, "n")
            screen = app.screen
            assert isinstance(screen, FD.Spawn)
            ol = screen.query_one("#spawnlist", OptionList)
            ol.highlighted = 0
            screen.query_one("#spawncell", Input).value = "6,6"
            ol.focus()
            await press(pilot, "enter")
            assert fight.state.ground[-1]["at"] == [6, 6]
            screen.query_one("#spawncell", Input).value = "0,0"  # a wall
            await press(pilot, "enter")
            assert len(fight.state.ground) == 1 and "isn't a floor cell" in str(
                screen.query_one("#spawnmsg", Static).render()
            )
            screen.query_one("#spawncell", Input).value = ""  # blank: the default
            await press(pilot, "enter")
            assert len(fight.state.ground) == 2 and fight.state.ground[-1]["at"] == [2, 3]

        drive([a, b], t, init=(5, 5))

    def test_an_object_on_a_wall_of_this_map_is_moved_when_the_app_starts(self, make_char, fight):
        a, b = on_map((make_char("A", initiative=5), 2, 4), (make_char("B", initiative=1), 7, 4))
        fight.set_ground(
            [*fight.state.ground, dict(self.BOTTLE)]
        )  # no cell: in reach wherever they stand (library use)
        fight.set_ground([*fight.state.ground, dict(self.BOTTLE, at=[0, 0])])  # on a wall of this map

        async def t(app, pilot):
            assert "at" not in fight.state.ground[0]
            assert fight.state.ground[1]["at"] and not R.blocking(app.grid, fight.state.ground[1]["at"])

        drive([a, b], t, init=(5, 5))

    def test_w_picks_where_a_thrown_defender_lands(self, make_char):
        a, b = on_map((make_char("A", initiative=5), 3, 4), (make_char("B", initiative=1), 4, 4))
        clinch(a, b)
        a.session.save()
        b.session.save()

        async def t(app, pilot):
            await choose(app, pilot, "throw", "B")
            assert "land behind the thrower" in str(app.query_one("#detail", Static).render())
            await press(pilot, "w")
            cells = app.board.away_cells()
            assert app.away_mode and (2, 4) in cells and (3, 3) in cells and mapv(app).shade == set(cells)
            view = mapv(app)
            view.cursor = (3, 3)
            await press(pilot, "enter")
            assert app.away == (3, 3)
            assert "They land on 3,3" in str(app.query_one("#detail", Static).render())
            app.action_act()
            await settled(pilot)
            assert on_disk(b)["position"] == [3, 3] and "prone" in on_disk(b)["conditions"]

        drive([a, b], t, init=(5, 5), rng=ScriptedDice({"attack": 10, "defense": 1, "damage": 3}))

    def test_w_is_for_slipping_and_throwing_only(self, duo):
        async def t(app, pilot):
            await choose(app, pilot, "jab", "B")
            await press(pilot, "w")
            assert not app.away_mode
            assert any("only for an action that slips out of reach or throws" in m for m, _ in app.notes)

        drive(duo, t, init=(5, 5))

    def test_a_drag_shades_its_cells_and_goes_where_picked(self, make_char):
        a, b = on_map((make_char("A", initiative=5), 4, 4), (make_char("B", initiative=1), 5, 4))
        clinch(a, b)
        a.session.save()
        b.session.save()

        async def t(app, pilot):
            await choose(app, pilot, "drag", "B")
            cells = app.board.shade_cells()
            assert cells == set(R.drag_paths(a, b, app.chars, app.grid, 2)) and (2, 4) in cells
            assert (6, 4) in cells  # the defender's own cell can be crossed: they follow
            app.board.map_pick((2, 4))
            await settled(pilot)
            assert app.dest == (2, 4) and app.actions.check(app.selected_action(), real=True) is None
            assert "Drags them to 2,4" in str(app.query_one("#detail", Static).render())
            app.action_act()
            await settled(pilot)
            assert on_disk(a)["position"] == [2, 4] and on_disk(b)["position"] == [3, 4]
            assert R.band_between(a, b) == "clinch" and "   A moves 4,4 -> 2,4" in app.logged

        drive([a, b], t, init=(5, 5), rng=ScriptedDice({"attack": 10, "defense": 1}))


# =========================================================================== the map window (big maps)

WAREHOUSE = str(paths.MAPS / "warehouse.json")


def big_app(chars, **kw):
    app = RecordingApp(chars, "", None, map_path=WAREHOUSE, **kw)
    app.dice = ScriptedDice({"initiative": always(5)})
    return app


async def wait_turn(app, pilot):
    """The actor does nothing (draws no dice): the next turn begins."""
    await choose(app, pilot, "wait")
    app.action_act()
    await settled(pilot)


def mapv(app):
    """The map's part (FightPresenter's MapView stand-in: its state, title, display and text, as Board draws them)."""
    return fight_of(app).part("map")


def centred(win, cell) -> bool:
    """The window is centred on the cell as far as the map's edges allow."""
    probe = F.Viewport(win.x0, win.y0, win.cols, win.rows, w=win.w, h=win.h).centre_on(cell)
    return probe == win


@pytest.fixture
def empty_ground(monkeypatch):
    """No objects left on the ground by another test (the pool is global): they would add a legend line."""
    pass


@pytest.mark.usefixtures("empty_ground")
class TestMapWindow:
    def test_the_arena_fits_whole(self, duo):
        on_map((duo[0], 2, 4), (duo[1], 6, 4))

        async def t(app, pilot):
            view = mapv(app)
            assert view.window.is_whole and (view.window.x0, view.window.y0) == (0, 0)
            assert "off screen" not in str(view.render())

        for size in ((200, 55), (120, 35)):
            run_app(RecordingApp(duo, "", None), t, size=size)

    def test_a_big_map_is_a_window_on_it(self, make_char):
        chars = on_map_in(WAREHOUSE, (make_char("A", initiative=5), 5, 5), (make_char("B", initiative=1), 45, 45))

        async def t(app, pilot):
            view = mapv(app)
            win = view.window
            assert (win.cols, win.rows) == (39, 11) and not win.is_whole
            lines = str(view.render()).split("\n")
            assert {len(line) for line in lines[: win.rows]} == {78}
            assert len(lines) == win.rows + 1  # the window and the off-screen line
            assert centred(win, (5, 5))  # A's turn
            await wait_turn(app, pilot)
            assert app.actor["name"] == "B" and centred(view.window, (45, 45))  # a user turn recentres

        run_app(big_app(chars), t, size=(120, 35))

    def test_the_cursor_scrolls_the_window(self, make_char):
        chars = on_map_in(WAREHOUSE, (make_char("A", initiative=5), 25, 25), (make_char("B", initiative=1), 45, 45))

        async def t(app, pilot):
            view = mapv(app)
            await press(pilot, "m")
            assert app.focused == "map" and view.cursor == (25, 25)
            view.window.y0 = 25 - (view.window.rows - 3)  # 2 cells between the cursor and the bottom edge
            await press(pilot, "down")
            assert view.cursor == (25, 26)
            assert view.window.from_cell(view.cursor)[1] == view.window.rows - 3  # scrolled one cell
            assert view.window.y0 == 25 - (view.window.rows - 3) + 1

        run_app(big_app(chars), t, size=(200, 55))

    def test_a_click_through_the_offset(self, make_char):
        chars = on_map_in(WAREHOUSE, (make_char("A", initiative=5), 12, 15), (make_char("B", initiative=1), 45, 45))

        async def t(app, pilot):
            view = mapv(app)
            view.window.x0, view.window.y0 = 10, 10
            view.window.clamp()
            assert (view.window.x0, view.window.y0) == (10, 10)
            app.board.refresh_map()
            await click(
                pilot, "#mappane", offset=(2 + 2, 1 + 5)
            )  # border + padding, then the content's column 2, row 5
            assert app.dest == (11, 15)

        run_app(big_app(chars), t, size=(120, 35))

    def test_panning_and_recentring(self, make_char):
        chars = on_map_in(WAREHOUSE, (make_char("A", initiative=5), 25, 25), (make_char("B", initiative=1), 45, 45))

        async def t(app, pilot):
            view = mapv(app)
            await press(pilot, "m")
            y0 = view.window.y0
            await press(pilot, "J")
            assert view.window.y0 == y0 + 4 and not view.follow
            await press(pilot, "shift+down", "pagedown")
            assert view.window.y0 == 39  # the bottom edge stops it (50 - 11)
            await press(pilot, "pagedown")
            assert view.window.y0 == 39
            assert view.border_subtitle.startswith("A off screen (c)")
            await press(pilot, "c")
            assert view.follow and centred(view.window, (25, 25))
            assert "off screen" not in view.border_subtitle
            await press(pilot, "H", "shift+left", "H", "H")
            assert view.window.x0 == 0 and not view.follow
            await press(pilot, "right_square_bracket")  # the next fighter after the actor: B
            assert centred(view.window, (45, 45)) and not view.follow
            await press(pilot, "left_square_bracket")
            assert centred(view.window, (25, 25))

        run_app(big_app(chars), t, size=(120, 35))

    def test_the_wheel_pans(self, make_char):
        chars = on_map_in(WAREHOUSE, (make_char("A", initiative=5), 25, 25), (make_char("B", initiative=1), 45, 45))

        async def t(app, pilot):
            view = mapv(app)
            x0, y0 = view.window.x0, view.window.y0
            h = app.harness
            h.map_mouse("map", "wheel", 1, 1, direction=1)  # the map hears the wheel; its state pans
            assert (view.window.x0, view.window.y0) == (x0, y0 + 3) and not view.follow
            h.map_mouse("map", "wheel", 1, 1, direction=-1, shift=True)
            assert (view.window.x0, view.window.y0) == (x0 - 3, y0 + 3)  # columns

        run_app(big_app(chars), t, size=(120, 35))

    def test_follow_across_user_and_ai_turns(self, make_char):
        chars = on_map_in(
            WAREHOUSE,
            (make_char("A", initiative=5), 5, 5),
            (make_char("B", initiative=3), 45, 45),
            (make_char("C", initiative=1), 5, 45),
        )
        app = big_app(chars, auto={"B", "C"})
        app.auto_paused = True  # their turns are played by hand here: only who plays them matters

        async def t(app, pilot):
            view = mapv(app)
            await press(pilot, "m", "J")  # looking elsewhere: follow off
            win = (view.window.x0, view.window.y0)
            await wait_turn(app, pilot)
            assert app.actor["name"] == "B"
            assert (view.window.x0, view.window.y0) == win  # an AI turn: the window stays
            assert view.border_subtitle.startswith("B off screen (c)")
            view.follow = True
            await wait_turn(app, pilot)
            assert app.actor["name"] == "C" and centred(view.window, (5, 45))  # following: centred on the AI
            view.follow = False
            view.window.pan(40, -40)
            await wait_turn(app, pilot)
            assert app.actor["name"] == "A" and centred(view.window, (5, 5))  # the user's turn: always

        run_app(app, t, size=(200, 55))

    def test_offscreen_counts(self, make_char):
        chars = on_map_in(
            WAREHOUSE,
            (make_char("A", initiative=5, side="blue"), 40, 25),
            (make_char("R1", initiative=1, side="red"), 1, 24),
            (make_char("R2", initiative=1, side="red"), 1, 26),
        )

        async def t(app, pilot):
            view = mapv(app)
            assert view.window.x0 == 11 and view.window.contains((40, 25))  # the right edge stops it (50 - 39)
            last = str(view.render()).split("\n")[-1]
            assert last == "off screen:  ← 2 ■"
            text = view.render()
            red = text.plain.rindex("■")
            col = app.side_colors["red"]
            rgb = "rgb({},{},{})".format(*(int(col[i : i + 2], 16) for i in (1, 3, 5)))
            # the red square, in the side's colour (the part's Rich text names it in hex, Textual's Content in rgb)
            assert any(s.start <= red < s.end and (rgb in str(s.style) or col in str(s.style)) for s in text.spans)

        run_app(big_app(chars), t, size=(120, 35))

    def test_the_expanded_map(self, make_char):
        chars = on_map_in(WAREHOUSE, (make_char("A", initiative=5), 25, 25), (make_char("B", initiative=1), 45, 45))

        async def t(app, pilot):
            view = mapv(app)
            normal = (view.window.cols, view.window.rows)
            await press(pilot, "M")
            assert app.expanded and app.focused == "map"
            for wid in ("#side", "#work", "#log"):
                assert app.query_one(wid).size.height == 0, wid
            # the log strip under it takes STRIP_ROWS of its rows, and one more for its top border
            assert (view.window.cols, view.window.rows) == (50, 49 - F.STRIP_ROWS - STRIP_BORDER) and app.query_one(
                "#mappane"
            ).size.width > 100
            await press(pilot, "right", "enter")  # Enter picks and comes back
            assert not app.expanded and app.dest == (26, 25) and (view.window.cols, view.window.rows) == normal
            assert app.query_one("#work").size.height > 0
            assert app.board.to_for(app.selected_action()) == (26, 25)  # the actions are judged from there
            await press(pilot, "M", "escape")  # Esc resets and comes back
            assert not app.expanded and app.dest is None
            await press(pilot, "M", "right")
            await press(pilot, "M")  # M comes back unchanged
            assert not app.expanded and app.dest is None
            await press(pilot, "M", "m")  # m: back and the pane hidden
            assert not app.expanded and not view.display
            assert app.focused == "actions"

        run_app(big_app(chars), t, size=(200, 55))

    def test_a_destination_from_the_big_map_is_shown(self, make_char):
        chars = on_map_in(WAREHOUSE, (make_char("A", initiative=5), 25, 25), (make_char("B", initiative=1), 45, 45))

        async def t(app, pilot):
            view = mapv(app)
            await press(pilot, "m")
            for _ in range(4):
                await press(pilot, "K")  # the window panned away from A
            assert not view.window.contains((25, 25 + 3))
            await press(pilot, "M", "down", "down", "down", "enter")
            assert app.dest == (25, 28) and view.window.contains((25, 28))  # scrolled to show it

        run_app(big_app(chars), t, size=(200, 55))

    def test_x_from_the_big_map_acts_and_comes_back(self, make_char):
        chars = on_map_in(WAREHOUSE, (make_char("A", initiative=5), 25, 25), (make_char("B", initiative=1), 45, 45))

        async def t(app, pilot):
            await choose(app, pilot, "wait")
            await press(pilot, "M")
            assert app.expanded
            await press(pilot, "x")
            assert not app.expanded and app.actor["name"] == "B"

        run_app(big_app(chars), t, size=(200, 55))

    def test_the_overview(self, make_char):
        chars = on_map_in(WAREHOUSE, (make_char("A", initiative=5), 25, 25), (make_char("B", initiative=1), 45, 45))

        async def t(app, pilot):
            view = mapv(app)
            await press(pilot, "M", "z")
            assert view.overview and view.ov_scale == 1
            rows = str(view.render()).split("\n")
            assert len([r for r in rows if set(r) <= {"▀", "◆"}]) == 25 and len(rows[0]) == 50  # 50 x 25
            before = view.window.key()
            await press(pilot, "right", "escape")  # Esc: back, the window where it was
            assert not view.overview and view.window.key() == before
            await press(pilot, "M")  # the normal pane
            await press(pilot, "z")
            for _ in range(10):
                await press(pilot, "down")
            target = view.ov_cursor
            await press(pilot, "enter")  # the detail view, centred there, following off
            assert not view.overview and centred(view.window, target) and not view.follow
            await press(pilot, "z")
            assert view.overview
            await click(pilot, "#mappane", offset=(2 + 3, 1 + 2))  # the character at 3,2 of the content
            cell = F.overview_cell(view.ov_scale, 3, 2)
            assert not view.overview and centred(view.window, cell) and app.dest is None  # no destination picked

        run_app(big_app(chars), t, size=(200, 55))

    def test_the_overview_on_a_small_terminal(self, make_char):
        chars = on_map_in(WAREHOUSE, (make_char("A", initiative=5), 25, 25), (make_char("B", initiative=1), 45, 45))

        async def t(app, pilot):
            view = mapv(app)
            assert view.window.cols == 39 and view.window.rows == 11
            await press(pilot, "m", "z")
            cols, rows = view.budget
            assert (cols, rows) == (78, 11)
            assert view.overview and view.ov_scale == F.overview_scale(app.grid, cols, rows) == 3
            lines = [r for r in str(view.render()).split("\n") if r and set(r) <= {"▀", "◆"}]
            assert len(lines) <= rows and max(map(len, lines)) <= cols
            assert view.border_subtitle.startswith("overview")

        run_app(big_app(chars, tiles="ascii"), t, size=(120, 35))  # half blocks


BOXED = {"#map": "#mappane", "#log": "#logpane"}  # the map's and the log's borders are their panes'


def outer(app, selector) -> tuple[int, int]:
    """A widget's size with its border and padding (what the layout gives it); (0, 0) when not displayed."""
    w = app.query_one(BOXED.get(selector, selector))
    return (w.outer_size.width, w.outer_size.height) if w.display else (0, 0)


def details_parent(app) -> str:
    view = app.view()
    ids = [c.id for c in K.walk(view)]
    assert ids.count("detailbox") == 1 and ids.count("detail") == 1  # one details pane, wherever it is
    return K.parents(view)[id(K.find(view, "detailbox"))].id


@pytest.mark.usefixtures("empty_ground")
class TestLayout:
    """The map-first layout: the roster on the left, the map on the right with the turn panel and the details side by
    side under it, the log across the bottom (fight.py's layout())."""

    def arena(self, make_char, n=2):
        return on_map(*[(make_char(f"F{i}", initiative=6 - i), 2 + i, 2) for i in range(n)])

    def warehouse(self, make_char, sides=()):
        sides = list(sides) or [None, None]
        return on_map_in(
            WAREHOUSE,
            *[
                (make_char(f"F{i}", initiative=6 - i, **({"side": s} if s else {})), 25 + i, 25)
                for i, s in enumerate(sides)
            ],
        )

    @pytest.mark.parametrize(
        "size, side, map_h, work, turn, details, log, window",
        [
            (
                (200, 55),
                56,
                24,
                18,
                60,
                84,
                11,
                (50, 21),
            ),  # the sidebar at its cap; the warehouse's 50 columns all show
            ((160, 45), 51, 20, 14, 55, 54, 9, (50, 17)),
            ((120, 35), 38, 14, 12, 41, 41, 7, (39, 11)),
        ],
    )
    def test_the_warehouse(self, make_char, size, side, map_h, work, turn, details, log, window):
        async def t(app, pilot):
            await settled(pilot)
            right = size[0] - side
            assert outer(app, "#side") == (side, size[1] - 2 - log)
            assert outer(app, "#map") == (right, map_h) and outer(app, "#work") == (right, work)
            assert outer(app, "#turn") == (turn, work) and outer(app, "#detailbox") == (details, work)
            assert outer(app, "#log") == (size[0], log)
            view = mapv(app)
            assert (view.window.cols, view.window.rows) == window
            assert details_parent(app) == "work" and "Details" in app.query_one("#detailbox").border_title

        run_app(big_app(self.warehouse(make_char)), t, size=size)

    def test_a_small_map_gives_its_rows_to_the_turn_panel(self, make_char):
        async def t(app, pilot):
            await settled(pilot)
            assert outer(app, "#map") == (144, 13)  # the arena's 10 rows, the border and the off-screen line
            assert outer(app, "#work") == (144, 29) and mapv(app).window.is_whole

        run_app(RecordingApp(self.arena(make_char), "", None), t, size=(200, 55))

    def test_a_narrow_terminal(self, make_char):
        async def t(app, pilot):
            await settled(pilot)
            assert not mapv(app).display and outer(app, "#side")[0] == 36
            assert outer(app, "#turn")[0] == 54
            work = app.harness.find("work")
            assert isinstance(work, K.Column) and [c.id for c in work.children][:2] == ["turn", "detailbox"]  # under it
            assert "Usable now" in str(app.query_one("#detail", Static).render())
            await press(pilot, "m")  # the map shown anyway, focused, over the turn panel
            assert app.focused == "map" and outer(app, "#map") == (54, 10)

        run_app(RecordingApp(self.arena(make_char), "", None), t, size=(90, 30))

    def test_a_short_terminal(self, make_char):
        async def t(app, pilot):
            await settled(pilot)
            assert not mapv(app).display  # under 30 rows the map starts hidden
            await press(pilot, "m")
            assert mapv(app).display and (mapv(app).window.cols, mapv(app).window.rows) == (39, 6)

        run_app(big_app(self.warehouse(make_char)), t, size=(120, 25))

    def test_hiding_and_showing_the_map(self, make_char):
        async def t(app, pilot):
            await settled(pilot)
            await choose(app, pilot, "wait")
            text = str(app.query_one("#detail", Static).render())
            await press(pilot, "m", "m", "m")  # focus, the tall map, then hide
            assert not mapv(app).display and outer(app, "#work") == (144, 42)
            assert text == str(app.query_one("#detail", Static).render())  # the same details, never moved
            await press(pilot, "m")
            assert app.focused == "map" and outer(app, "#map") == (144, 13)

        run_app(RecordingApp(self.arena(make_char), "", None), t, size=(200, 55))

    def test_the_tall_map(self, make_char):
        """m on the focused map: the turn panel and the details hidden, the map pane takes their rows (a bigger
        window), the map keeps the focus; m again hides it, and shown again it is back over the work row."""

        async def t(app, pilot):
            view = mapv(app)
            await settled(pilot)
            assert (view.window.cols, view.window.rows) == (50, 21)
            await press(pilot, "m", "m")
            assert app.map_tall and app.focused == "map" and app.sizes["work"] == 0
            assert K.find(fight_of(app).view(), "work").style["display"] == "none"
            assert view.window.cols == 50 and view.window.rows > 21
            await press(pilot, "m")
            assert not view.display and not app.map_tall
            await press(pilot, "m")
            assert view.display and (view.window.cols, view.window.rows) == (50, 21) and app.sizes["work"] > 0

        run_app(big_app(self.warehouse(make_char)), t, size=(200, 55))

    def test_a_resize(self, make_char):
        async def t(app, pilot):
            view = mapv(app)
            await settled(pilot)
            assert (view.window.cols, view.window.rows) == (50, 21)
            await pilot.resize_terminal(120, 35)
            await until(pilot, lambda: (view.window.cols, view.window.rows) == (39, 11), what="the 120x35 window")
            await pilot.resize_terminal(90, 30)
            await until(pilot, lambda: not view.display, what="the map hidden at 90x30")
            await pilot.resize_terminal(200, 55)
            await until(
                pilot, lambda: view.display and (view.window.cols, view.window.rows) == (50, 21), what="back at 200x55"
            )
            assert len(str(view.render()).split("\n")) == 21 + 1  # the window and the off-screen line

        run_app(big_app(self.warehouse(make_char)), t, size=(200, 55))

    def test_the_arena_centred(self, make_char):
        chars = on_map((make_char("A", initiative=5), 2, 2), (make_char("B", initiative=1), 7, 7))

        async def t(app, pilot):
            view = mapv(app)
            await until(pilot, lambda: view.pad == (60, 0), what="the arena centred in the 70-cell frame")
            lines = str(view.render()).split("\n")
            assert len(lines) == 10 + 1 and lines[0] == " " * 60 + "##" * 10
            assert lines[2][60 + 4 : 60 + 6] == "A "  # A at 2,2
            await click(pilot, "#mappane", offset=(2 + 60 + 2, 1 + 1))  # border + padding, then the cell 1,1
            assert app.dest == (1, 1)
            await click(pilot, "#mappane", offset=(2 + 3, 1 + 1))  # left of the arena: nothing
            assert app.dest == (1, 1)

        app = RecordingApp(chars, "", None, tiles="ascii")
        app.dice = ScriptedDice({"initiative:A": 5, "initiative:B": 5})  # A first
        run_app(app, t, size=(200, 55))

    def test_constant_height(self, make_char):
        chars = on_map_in(
            WAREHOUSE,
            (make_char("A", initiative=5, side="blue"), 40, 25),
            (make_char("B", initiative=1, side="red"), 41, 25),
        )

        async def t(app, pilot):
            view = mapv(app)
            await settled(pilot)
            rows = view.window.rows
            lines = str(view.render()).split("\n")
            assert len(lines) == rows + 1 and lines[-1] == ""  # nobody off screen: blank
            R.st(app.by_name("B"))["position"] = [1, 5]  # far to the north-west
            app.board.refresh_map()
            lines = str(view.render()).split("\n")
            assert len(lines) == rows + 1 and lines[-1].startswith("off screen:")

        run_app(big_app(chars), t, size=(200, 55))

    def test_no_legend_in_the_pane_but_a_tooltip(self, make_char):
        chars = on_map((make_char("A", initiative=5), 2, 2), (make_char("B", initiative=1), 7, 7))
        body = make_char("C", current={"hp": -50, "died_at": [5, 5]})

        async def t(app, pilot):
            view = mapv(app)
            await settled(pilot)
            assert "the wall" not in str(view.render())  # the pane draws no legend
            assert app.board.describe_cell((0, 0)) == "the wall (blocks)"
            assert app.board.describe_cell((2, 2)).endswith("A (on their own)")
            assert app.board.describe_cell((5, 5)).endswith("C's body")
            assert app.board.describe_cell((4, 9), short=True) == "the door"
            await press(pilot, "M")  # the big map keeps the whole legend
            assert "the wall" in str(view.render()) and "dead" in str(view.render())

        run_app(RecordingApp(chars + [body], "", None, tiles="ascii"), t, size=(200, 55))

    def test_the_overview_in_the_pane(self, make_char):
        async def t(app, pilot):
            view = mapv(app)
            await settled(pilot)
            rows = view.window.rows
            await press(pilot, "m", "z")
            assert view.overview
            lines = str(view.render()).split("\n")
            assert len(lines) == rows + 1 and lines[-1].startswith("overview")
            await press(pilot, "z", "M", "z")
            assert view.overview
            await press(pilot, "escape", "M")
            assert (view.window.cols, view.window.rows) == (50, 21)

        run_app(big_app(self.warehouse(make_char), tiles="ascii"), t, size=(200, 55))

    def test_legend_and_offscreen_limits(self, make_char):
        grid = R.load_map(WAREHOUSE)
        full = F.legend_text(grid, [], None, {}, 48).plain
        assert full.count("\n") == 1
        assert F.legend_text(grid, [], None, {}, 48, max_lines=2).plain == full  # nothing left out: no "…"
        one = F.legend_text(grid, [], None, {}, 48, max_lines=1).plain
        assert one == "## the wall  DD the loading door  …" and len(one) <= 48
        counts = {"←": {"red": 3}, "→": {"blue": 2}, "↑": {None: 1}}
        long = F.offscreen_text(counts, {}).plain
        cut = F.offscreen_text(counts, {}, 20).plain
        assert len(long) > 20 and len(cut) == 20 and cut.endswith("…") and long.startswith(cut[:-1])
        assert F.offscreen_text(counts, {}, 200).plain == long
        framed = F.framed(Text("ab\ncd"), 3, 1, 5).plain.split("\n")
        assert framed == ["", "   ab", "   cd", "", ""]

    @pytest.mark.parametrize(
        "size, log", [((200, 55), 11), ((160, 45), 9), ((120, 35), 7), ((90, 30), 6), ((300, 90), 14)]
    )
    def test_the_log_is_a_share_of_the_height(self, make_char, size, log):
        async def t(app, pilot):
            await settled(pilot)
            assert outer(app, "#log") == (size[0], log)

        run_app(RecordingApp(self.arena(make_char), "", None), t, size=size)


class TestTurnPanel:
    """The turn panel's one-line choices (target, object, compel target), the folded blocked actions, the scene
    tags' dialog, and the roster they light up."""

    def trio(self, make_char):
        return on_map(
            (make_char("A", initiative=9), 2, 2),
            (make_char("B", initiative=5), 7, 7),
            (make_char("C", initiative=1), 4, 2),
        )

    def test_targets_nearest_first_and_t_cycles(self, make_char):
        async def t(app, pilot):
            sel = app.query_one("#targets", F.Selector)
            assert [i for i, _ in sel.items] == ["C", "B", F.SELF]  # C 2 steps away, B 5
            assert [lab.plain for _, lab in sel.items][:2] == ["C · 2", "B · 5"]
            assert app.target_id == "C" and "Target ◂ C · 2 ▸  1/3 (t)" in str(sel.render())
            await press(pilot, "t")
            assert app.target_id == "B"
            await press(pilot, "t", "t")  # self, then round again
            assert app.target_id == "C"

        drive(self.trio(make_char), t, init=(1, 1, 1))

    def test_the_selector_steps_with_the_arrows_and_a_click(self, make_char):
        async def t(app, pilot):
            sel = app.query_one("#targets", F.Selector)
            sel.focus()
            await settled(pilot)  # focus() lands on Textual's next turn
            await press(pilot, "right")
            assert app.target_id == "B"
            await press(pilot, "left")
            assert app.target_id == "C"
            await click(pilot, "#targets", offset=(sel.size.width - 2, 0))  # the right half: the next one
            assert app.target_id == "B"

        drive(self.trio(make_char), t, init=(1, 1, 1))

    def test_big_t_filters_and_picks(self, make_char):
        async def t(app, pilot):
            await press(pilot, "T")
            assert isinstance(app.screen, FD.TargetPick)
            await press(pilot, "b", "enter")
            assert app.target_id == "B" and not isinstance(app.screen, FD.TargetPick)
            await press(pilot, "T", "escape")  # Esc changes nothing
            assert app.target_id == "B"

        drive(self.trio(make_char), t, init=(1, 1, 1))

    def test_a_click_on_the_roster_or_the_map_targets(self, make_char):
        async def t(app, pilot):
            line = app.roster_lines.index("B")
            await click(pilot, "#status", offset=(6, line))
            assert app.target_id == "B"
            await click(pilot, "#status", offset=(6, app.roster_lines.index("A")))  # the actor: no change
            assert app.target_id == "B"
            app.actions.map_target((4, 2))  # C's cell
            assert app.target_id == "C"
            app.actions.map_target((5, 5))  # nobody there
            assert app.target_id == "C"

        drive(self.trio(make_char), t, init=(1, 1, 1))

    def test_the_roster_lights_the_actor_and_the_target(self, make_char):
        async def t(app, pilot):
            stripe, mine, aimed = F.ROSTER_BG[app.dark_theme()]

            def bg_of(name):  # the styles under the first character of the fighter's first line
                lines = app.roster_text.plain.split("\n")
                at = sum(len(line) + 1 for line in lines[: app.roster_lines.index(name)])
                return " ".join(str(sp.style) for sp in app.roster_text.spans if sp.start <= at < sp.end)

            assert mine in bg_of("A") and aimed in bg_of("C") and aimed not in bg_of("B")
            first = {n: roster_of(app)[n][0] for n in "ABC"}
            assert first["A"].startswith("▶") and first["C"].startswith("◎")
            await press(pilot, "t")  # B the target now: the light moves with it
            assert aimed in bg_of("B") and aimed not in bg_of("C")

        drive(self.trio(make_char), t, init=(1, 1, 1))

    def test_every_condition_in_full_and_the_bars(self, make_char):
        chars = self.trio(make_char)
        R.st(chars[1]).update(hp=9, conditions={"prone": 1, "bleeding": [2, 3], "dazed": 2})
        chars[1].session.save()

        async def t(app, pilot):
            rows = roster_of(app)
            assert "9/" in rows["B"][0]  # the bar says how many out of how many
            assert "prone (1)" in " ".join(rows["B"]) and "bleeding ×2 (2, 3)" in " ".join(rows["B"])
            assert len(rows["A"]) == 1  # nothing more to say: one line
            assert F.meter(9, 28, F.HP_COLORS).plain == "  9/28 "

        drive(chars, t, init=(1, 1, 1))

    def test_burning_and_poison_instances_in_full(self, make_char):
        chars = self.trio(make_char)
        R.st(chars[1]).update(conditions={"burning": [2, 3], "poisoned": [4], "wet": 2})
        chars[1].session.save()

        async def t(app, pilot):
            text = " ".join(roster_of(app)["B"])
            assert "burning ×2 (2, 3)" in text and "poisoned (4)" in text and "wet (2)" in text

        drive(chars, t, init=(1, 1, 1))

    def test_a_narrow_roster_puts_the_bars_under_the_name(self, make_char):
        async def t(app, pilot):
            await settled(pilot)
            rows = roster_of(app)
            assert "/" not in rows["A"][0] and "/" in rows["A"][1]

        run_app(RecordingApp(self.trio(make_char), "", None), t, size=(90, 30))

    def test_blocked_actions_fold_and_h_shows_them(self, make_char):
        async def t(app, pilot):
            ol = app.query_one("#actions", OptionList)
            ids = lambda: [ol.get_option_at_index(i).id for i in range(ol.option_count)]
            blocked = [a["id"] for a in R.all_actions(app.actor) if app.actions.check(a, real=False)]
            assert blocked and not set(blocked) & set(ids())
            last = str(ol.get_option_at_index(ol.option_count - 1).prompt)
            assert last.strip() == f"+ {len(blocked)} blocked (h)"
            await press(pilot, "h")
            assert set(blocked) <= set(ids())
            await press(pilot, "h")
            assert not set(blocked) & set(ids())

        app = RecordingApp(self.trio(make_char), "", None, fold_blocked=True)
        app.dice = ScriptedDice({"initiative:A": 1, "initiative:B": 1, "initiative:C": 1})
        run_app(app, t)

    def test_the_scene_tags_dialog(self, make_char):
        async def t(app, pilot):
            await press(pilot, "e")
            screen = app.screen
            assert isinstance(screen, FD.SceneTags) and "The map's own: none" in str(
                screen.query_one("#envmap", Static).render()
            )
            screen.query_one("#envinput", Input).value = "blinding"
            await press(pilot, "escape")  # cancelled: nothing
            assert app.env == set()
            await press(pilot, "e")
            app.screen.query_one("#envinput", Input).value = "blinding, wall"
            await press(pilot, "enter")
            assert app.env == {"blinding", "wall"} and "Scene tags: blinding, wall" in app.logged

        drive(self.trio(make_char), t, init=(1, 1, 1))

    def test_the_object_selector_and_o(self, make_char, fight):
        chars = self.trio(make_char)
        fight.set_ground(
            [
                *fight.state.ground,
                *[
                    {"name": "brick", "tags": ["throwable"], "at": [2, 3]},
                    {"name": "beer bottle", "tags": ["throwable", "breakable"], "at": [3, 3]},
                ],
            ]
        )

        async def t(app, pilot):
            sel = app.query_one("#pool", F.Selector)
            assert not sel.display
            await choose(app, pilot, "pick_up")
            assert sel.display and [i for i, _ in sel.items] == ["p0", "p1"]
            assert app.actions.chosen_object()["name"] == "brick"
            await press(pilot, "o")
            assert app.actions.chosen_object()["name"] == "beer bottle"

        drive(chars, t, init=(1, 1, 1))

    def test_the_tooltip_keeps_a_hidden_trap_hidden(self, make_char):
        a, b = on_map_in(BAR, (make_char("A", initiative=5), 18, 2), (make_char("B", initiative=1), 3, 12))

        async def t(app, pilot):
            assert (
                app.board.describe_cell((20, 1)) == app.board.describe_cell((19, 1)) == "the floor"
            )  # the plate looks so
            assert app.board.describe_cell((0, 9)) == "the fireplace (blocks) — shoved: 1d6 damage"

        app = RecordingApp([a, b], "", None, map_path=BAR)
        app.dice = ScriptedDice({"initiative:A": 5, "initiative:B": 5})
        run_app(app, t)


@pytest.mark.usefixtures("empty_ground")
class TestBigFight:
    def forty(self, make_char, dead=0):
        chars = [make_char(f"Red {i}", initiative=5, side="red") for i in range(20)]
        chars += [make_char(f"Blue {i}", initiative=1, side="blue") for i in range(20)]
        for c in chars[:dead]:
            R.st(c)["hp"] = -50
            c.session.save()
        return chars

    def names(self, app) -> list[str]:
        return list(roster_of(app))

    def test_forty_fighters_in_two_zones_play(self, make_char):
        chars = self.forty(make_char)
        zones = {"red": (2, 20, 11, 29), "blue": (38, 20, 47, 29)}

        async def t(app, pilot):
            for c in chars:
                side = c["side"]
                assert F.in_zone(R.position(c), zones[side]), c["name"]
                assert on_disk(c)["position"] == list(R.position(c))
            for _ in range(3):
                await wait_turn(app, pilot)
            assert app.turn_no == 4 and not app.over

        run_app(big_app(chars, zones=zones), t, size=(200, 55))

    def test_the_table_with_forty(self, make_char):
        chars = self.forty(make_char)
        zones = {"red": (2, 20, 11, 29), "blue": (38, 20, 47, 29)}

        async def t(app, pilot):
            actor = app.actor
            assert self.names(app) == app.order and len(app.order) == 40  # by initiative: the turn order as it is
            assert app.status_title == "Fighters (F) · by initiative (v)" == app.query_one("#side").border_title
            await wait_turn(app, pilot)
            assert app.actor is not actor and self.names(app) == app.order  # a turn later: not a row moved
            actor = app.actor
            await press(pilot, "v")
            names = self.names(app)
            assert len(names) == 40 and names[0] == actor["name"]
            here = R.position(actor)
            nearest = min(
                (c for c in app.chars if c is not actor),
                key=lambda c: (R.cell_dist(here, R.position(c)), app.order.index(c["name"])),
            )
            assert names[1] == nearest["name"]
            assert app.status_title == "Fighters (F) · by distance (v)"
            await press(pilot, "v")
            assert app.status_title == "Fighters (F) · by side (v)"
            await press(pilot, "v")
            assert app.status_mode == "initiative"

        run_app(big_app(chars, zones=zones), t, size=(200, 55))

    def test_the_actor_scrolled_into_view(self, make_char):
        """Each new turn asks the roster's actor lines into view (ctx.scroll_to(lines=...)), once per turn: the
        roster drawn again during the turn asks nothing (a scroll of the user's stays)."""
        chars = self.forty(make_char)
        zones = {"red": (2, 20, 11, 29), "blue": (38, 20, 47, 29)}

        def asked(app):
            return [s for s in app.harness.scrolled if s[0] == "status"]

        def rows(app):
            fid = R.fid(app.actor)
            return (app.roster_lines.index(fid), app.roster_lines.count(fid))

        async def t(app, pilot):
            assert asked(app)[-1] == ("status", False, rows(app))
            n = len(asked(app))
            app.roster.refresh_roster_text()
            assert len(asked(app)) == n  # the same turn: no second ask
            await wait_turn(app, pilot)
            assert len(asked(app)) == n + 1 and asked(app)[-1] == ("status", False, rows(app))

        run_app(big_app(chars, zones=zones), t, size=(200, 55))

    def test_the_dead_last(self, make_char):
        chars = self.forty(make_char, dead=2)
        zones = {"red": (2, 20, 11, 29), "blue": (38, 20, 47, 29)}

        async def t(app, pilot):
            dead = [n for n in app.order if n in ("Red 0", "Red 1")]
            assert self.names(app) == [n for n in app.order if n not in dead] + dead  # by initiative too
            await press(pilot, "v")  # by distance: the dead last
            assert self.names(app)[-2:] == [n for n in app.order if n in ("Red 0", "Red 1")]
            last = list(roster_of(app))[-1]
            at = app.roster_text.plain.index(last, app.roster_text.plain.index("\n"))
            assert any("strike" in str(sp.style) for sp in app.roster_text.spans if sp.start <= at < sp.end)

        run_app(big_app(chars, zones=zones), t, size=(200, 55))

    def test_a_small_fight_is_unchanged(self, make_char):
        chars = on_map(*[(make_char(f"F{i}", initiative=6 - i), 1 + i, 4) for i in range(6)])

        async def t(app, pilot):
            assert self.names(app) == app.order and app.status_title == "Fighters (F)"
            assert roster_of(app)[app.order[0]][0].startswith("▶")

        run_app(RecordingApp(chars, "", None), t, size=(200, 55))


class TestZones:
    @pytest.fixture
    def ran(self, monkeypatch):
        apps = []
        monkeypatch.setattr(F, "FightApp", RecordingApp)  # main() builds the fight on the harness's presenter
        monkeypatch.setattr(RecordingApp, "run", lambda self: apps.append(self))
        return apps

    def test_from_the_command_line(self, monkeypatch, ran, make_char, capsys):
        reds = [make_char(f"Red {i}", side="red") for i in range(6)]
        files = [c["_path"] for c in reds]
        monkeypatch.setattr(sys, "argv", ["fight.py", *files, "--zone", "red=3,3,1,1"])
        assert F.main() == 0
        assert ran[0].zones == {"red": (1, 1, 3, 3)}
        for bad, why in (
            ("red=2,2,3,3", "the zone holds 4 cells for 6 fighters"),
            ("red=2,2,12,3", "outside the map"),
            ("red=1,2", "expected SIDE=X1,Y1,X2,Y2"),
        ):
            monkeypatch.setattr(sys, "argv", ["fight.py", *files, "--zone", bad])
            with pytest.raises(SystemExit):
                F.main()
            assert why in capsys.readouterr().err

    def test_saved_and_resumed(self, monkeypatch, ran, make_char, tmp_path):
        a, b = make_char("A", side="red"), make_char("B", side="blue")
        folder = tmp_path / "fight"
        app = RecordingApp([a, b], "", None, creature_dir=folder, zones={"red": (1, 1, 3, 3)})
        app.dice = ScriptedDice({"initiative:A": 5, "initiative:B": 5})

        async def t(app, pilot):
            assert F.load_settings(folder)["zones"] == {"red": (1, 1, 3, 3)}
            assert F.in_zone(R.position(a), (1, 1, 3, 3))

        run_app(app, t)
        monkeypatch.setattr(sys, "argv", ["fight.py", "--resume", str(folder)])
        assert F.main() == 0
        assert ran[-1].zones == {"red": (1, 1, 3, 3)}
        monkeypatch.setattr(sys, "argv", ["fight.py", "--resume", str(folder), "--zone", "blue=6,6,8,8"])
        assert F.main() == 0
        assert ran[-1].zones == {"red": (1, 1, 3, 3), "blue": (6, 6, 8, 8)}
        monkeypatch.setattr(sys, "argv", ["fight.py", "--resume", str(folder), "--zone", "red=5,1,8,3"])
        assert F.main() == 0
        assert ran[-1].zones == {"red": (5, 1, 8, 3)}  # given wins for its side

    def test_older_settings_have_no_zones(self, monkeypatch, ran, duo, tmp_path):
        folder = tmp_path / "fight"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / F.SETTINGS).write_text(json.dumps({"sheets": [c["_path"] for c in duo]}), encoding="utf-8")
        assert F.load_settings(folder)["zones"] == {}
        monkeypatch.setattr(sys, "argv", ["fight.py", "--resume", str(folder)])
        assert F.main() == 0
        assert ran[-1].zones == {}

    def test_a_joiner_of_a_zoned_side(self, make_char):
        chars = on_map((make_char("A", initiative=5, side="blue"), 2, 4), (make_char("B", initiative=1), 7, 4))
        red = make_char("Red", side="red")

        async def t(app, pilot):
            app.dice = ScriptedDice({"initiative": 1})
            assert app.join(red["_path"], reset=False) is None
            await settled(pilot)
            assert F.in_zone(R.position(app.by_name("Red")), (6, 1, 8, 2))

        run_app(RecordingApp(chars, "", None, zones={"red": (6, 1, 8, 2)}), t)

    def placing(self, make_char):
        chars = [make_char(f"Red {i}", initiative=5, side="red") for i in range(12)]
        chars.append(make_char("Blue", initiative=1, side="blue"))
        app = RecordingApp(chars, "", None, placement=True)
        app.dice = ScriptedDice({"initiative": always(5)})
        return chars, app

    def test_a_zone_from_the_placement_screen(self, make_char):
        chars, app = self.placing(make_char)

        async def t(app, pilot):
            screen = app.screen
            view = screen.query_one("#placemap", F.MapView)
            assert isinstance(screen, FD.Placement) and screen.current["side"] == "red"
            await press(pilot, "z")
            assert screen.zone_mode
            view.cursor = (1, 1)
            await press(pilot, "enter")
            view.cursor = (2, 2)
            await press(pilot, "enter")  # 4 cells for 12: refused
            assert screen.zone_mode and screen.corner is None
            assert "holds 4 free cells for 12 fighters" in str(screen.query_one("#placemsg", Static).content)
            view.cursor = (1, 1)
            await press(pilot, "enter")
            view.cursor = (4, 4)
            assert ZONE_CELLS_SHOWN(screen) == 16  # the rectangle being marked is drawn
            await press(pilot, "enter")
            assert all(F.in_zone(R.position(c), (1, 1, 4, 4)) for c in chars[:12])
            assert app.zones == {"red": (1, 1, 4, 4)} and screen.current is chars[12] and not screen.zone_mode
            await press(pilot, "u")  # the whole group comes off
            assert all(R.position(c) is None for c in chars[:12]) and app.zones == {}
            assert screen.current["name"] == screen.names[0]
            await press(pilot, "z", "escape")  # Esc cancels the zone, the screen stays
            assert not screen.zone_mode and isinstance(app.screen, FD.Placement)

        run_app(app, t)

    def test_a_fighter_on_their_own_has_no_zone(self, make_char):
        a, b = make_char("A", initiative=5), make_char("B", initiative=1)
        app = RecordingApp([a, b], "", None, placement=True)
        app.dice = ScriptedDice({"initiative:A": 5, "initiative:B": 5})

        async def t(app, pilot):
            screen = app.screen
            await press(pilot, "z")
            assert not screen.zone_mode and "on their own" in str(screen.query_one("#placemsg", Static).content)

        run_app(app, t)


def ZONE_CELLS_SHOWN(screen) -> int:  # noqa: N802
    """How many cells the placement screen draws with the zone background."""
    return len(screen.zone_shown(screen.current))


# =========================================================================== keys: the footer and the keys screen

import inspect  # noqa: E402

from fights.ui import mapview  # noqa: E402

FOOTER_KEYS = {"x", "d", "i", "m", "f", "question_mark", "ctrl+q"}
MODAL_SCREENS = (F.PlacementScreen, F.RosterScreen, F.SidesScreen, F.SpawnScreen, F.MapPickScreen)


def keyed_classes():
    """Every Screen/Widget class defined in fight.py or mapview.py that declares BINDINGS of its own."""
    for mod in (F, mapview):
        for _, cls in inspect.getmembers(mod, inspect.isclass):
            if cls.__module__ == mod.__name__ and "BINDINGS" in cls.__dict__:
                yield cls


def footer_keys(app) -> set[str]:
    from textual.widgets._footer import FooterKey

    return {k.key for k in app.screen.query(FooterKey) if "-command-palette" not in k.classes}


class TestKeys:
    def test_bindings_come_from_the_groups(self):
        assert F.FightApp.BINDINGS == [b for _, group in F.KEY_GROUPS for b in group]
        assert [g for g, _ in F.KEY_GROUPS] == ["General", "Turn", "Panes", "AI", "Map", "Fight"]

    def test_every_binding_has_a_description(self):
        for cls in [F.FightApp, *keyed_classes()]:
            for b in cls.BINDINGS:
                assert b.description, f"{cls.__name__}: key {b.key!r} has no description"

    def test_every_keyed_class_has_a_group(self):
        classes = list(keyed_classes())
        assert F.MapView in classes and F.RosterScreen in classes
        for cls in classes:
            if cls in (F.FightApp, F.KeysScreen):
                continue
            assert getattr(cls, "HELP_GROUP", None), f"{cls.__name__} declares BINDINGS but no HELP_GROUP"
        assert F.MapView.HELP_GROUP == "Map"
        assert [s.HELP_GROUP for s in MODAL_SCREENS] == ["Placing", "Roster", "Sides", "Add object", "Map pick"]

    def test_a_stray_binding_fails_the_check(self, monkeypatch):
        """What the grouping test catches: a key appended to BINDINGS outside KEY_GROUPS."""
        stray = F.Binding("y", "act", "Stray")
        monkeypatch.setattr(F.FightApp, "BINDINGS", [*F.FightApp.BINDINGS, stray])
        flat = [b for _, group in F.KEY_GROUPS for b in group]
        assert [b.key for b in F.FightApp.BINDINGS if b not in flat] == ["y"]

    def test_the_footer_set(self):
        assert {b.key for b in F.FightApp.BINDINGS if b.show} == FOOTER_KEYS
        f = next(b for b in F.FightApp.BINDINGS if b.key == "f")
        assert f.description == "Fighters" and f.tooltip == "Add or remove fighters"
        shown_map = {b.key for b in F.MapView.BINDINGS if b.show}
        assert shown_map == {"enter", "escape", "c", "z"}

    @pytest.mark.parametrize("cls", [F.FightApp, F.MapView, *MODAL_SCREENS, F.KeysScreen], ids=lambda c: c.__name__)
    def test_every_binding_has_its_action(self, cls):
        for b in cls.BINDINGS:
            name = b.action.split("(")[0]
            assert name in ("dismiss", "quit") or callable(getattr(cls, f"action_{name}", None)), (
                f"{cls.__name__}: {b.key!r} -> {b.action} has no method"
            )

    @pytest.mark.tui_fight
    def test_footer_headless(self, duo):
        chars = on_map((duo[0], 2, 4), (duo[1], 5, 4))

        async def t(app, pilot):
            await settled(pilot)
            assert app.focused.id == "actions"
            assert footer_keys(app) == FOOTER_KEYS
            from textual.widgets._footer import FooterKey

            assert app.screen.query(FooterKey).filter(".-command-palette")  # Textual's palette entry stays
            await press(pilot, "m")
            assert app.focused.id == "map"
            assert footer_keys(app) == FOOTER_KEYS | {"enter", "escape", "c", "z"}

        textual_run(TextualApp(chars, "", None), t, size=(120, 40))

    def test_key_rows(self):
        app = F.FightApp.__new__(F.FightApp)  # get_key_display() and the palette flags need no running app
        groups = F.key_rows(app)
        assert [g for g, _ in groups] == ["General", "Turn", "Panes", "AI", "Map", "Fight"]
        rows = dict(groups)
        disp = app.get_key_display
        # every key of every binding exactly once in its group
        sources = {name: list(bs) for name, bs in F.KEY_GROUPS}
        sources["Map"] += F.MapView.BINDINGS
        for name, bindings in sources.items():
            listed = [k for keys, _ in rows[name] for k in keys.split(" ") if keys]
            if name == "General":
                listed.remove(disp(F.Binding(app.COMMAND_PALETTE_BINDING, "command_palette", "")))
            assert sorted(listed) == sorted(disp(b) for b in bindings), name
        assert ("?", "Keys") in rows["General"]
        assert any(desc == "Command palette" for _, desc in rows["General"])
        assert ("+ =", "AI faster") in rows["AI"]
        assert ("w", "Slip away to") in rows["Turn"]
        assert ("f", "Add or remove fighters") in rows["Fight"]  # the tooltip, not the footer label
        assert ("K", "After a scenario's outcome: play on, with no more objectives") in rows["Fight"]
        steps = [disp(b) for b in F.MapView.BINDINGS if b.action.startswith("step(")]
        assert len(steps) == 8 and (" ".join(steps), "Move the cursor (overview: move the window)") in rows["Map"]
        assert ("", F.MAP_SUBLINE) in rows["Map"]
        assert rows["Map"].index(("", F.MAP_SUBLINE)) == 14  # after m, M, 0, ^+, ^-, v, O, S, R, b, B, Z, }, {
        assert ("O", "Overlays: threat, sight") in rows["Map"] and ("R", "Rulers") in rows["Map"]
        assert any(disp(F.Binding("shift+left", "pan(-1,0)", "")) in keys for keys, _ in rows["Map"])

    def test_key_rows_over_a_modal_screen(self):
        app = F.FightApp.__new__(F.FightApp)
        groups = F.key_rows(app, F.RosterScreen.__new__(F.RosterScreen))  # its class's HELP_GROUP and BINDINGS
        assert groups[0][0] == "Roster" and groups[1][0] == "General"
        assert [desc for _, desc in groups[0][1]] == [
            "Leave the path field; then close",
            "Toggle reset",
            "Focus Roster",
            "Focus Summary",
        ]
        assert groups[0][1][1][0] == " ".join(app.get_key_display(b) for b in F.RosterScreen.BINDINGS[1:3])
        assert [k for k, _ in groups[0][1][2:]] == ["l", "d"]

    def test_keys_screen_opens_closes_and_changes_nothing(self, duo):
        chars = on_map((duo[0], 2, 4), (duo[1], 5, 4))

        async def t(app, pilot):
            await press(pilot, "m", "right", "right", "enter")
            assert app.dest == (4, 4)
            await choose(app, pilot, "jab", "B")
            logged, turn_no = len(app.logged), app.turn_no
            for close in ("escape", "question_mark", "q"):
                await press(pilot, "question_mark")
                assert isinstance(app.screen, KeysPresenter)
                text = " ".join(str(s.content) for s in app.screen.query(".keygroup"))
                assert "General" in text and "Slip away to" in text and "Pan the window" in text
                assert sum(isinstance(s, KeysPresenter) for s in app.screen_stack) == 1
                await press(pilot, close)
                assert not isinstance(app.screen, KeysPresenter), close
            assert (app.action_id, app.target_id, app.dest) == ("jab", "B", (4, 4))
            assert app.actor["name"] == "A" and app.turn_no == turn_no
            assert len(app.logged) == logged and on_disk(chars[0])["position"] == [2, 4]

        drive(chars, t, init=(1, 1))

    def test_keys_screen_underlines_only_the_headings(self, duo):
        async def t(app, pilot):
            await press(pilot, "question_mark")
            assert isinstance(app.screen, KeysPresenter)
            groups = list(app.screen.query(".keygroup"))
            assert [str(s.content).split("\n")[0] for s in groups][:2] == ["General", "Turn"]
            for s in groups:
                text = s.content
                assert "underline" not in str(text.style)  # not the base style: the rows would inherit it
                heading = text.plain.split("\n")[0]
                under = [sp for sp in text.spans if "underline" in str(sp.style)]
                assert [(sp.start, sp.end) for sp in under] == [(0, len(heading))], heading
            turn = next(s.content for s in groups if s.content.plain.startswith("Turn"))
            row = turn.plain.index("x ")
            assert not any("underline" in str(sp.style) for sp in turn.spans if sp.start <= row < sp.end)

        drive(duo, t, init=(1, 1))

    def test_keys_over_the_roster(self, duo):
        async def t(app, pilot):
            await press(pilot, "f")
            assert isinstance(app.screen, FD.RosterDialog)
            await press(pilot, "question_mark")
            assert isinstance(app.screen, KeysPresenter)
            assert [g for g, _ in app.screen.groups][:2] == ["Roster", "General"]
            await press(pilot, "escape")
            assert isinstance(app.screen, FD.RosterDialog)
            app.screen.query_one("#rosterpath", Input).focus()
            await press(pilot, "question_mark")  # a text field types it
            assert isinstance(app.screen, FD.RosterDialog)
            assert app.screen.query_one("#rosterpath", Input).value == "?"

        drive(duo, t, init=(1, 1))

    def test_hidden_keys_still_work(self, duo):
        async def t(app, pilot):
            app.delay = 0.8
            await press(pilot, "plus")
            assert app.delay == 0.4
            assert app.target_id == "B"
            await press(pilot, "t")  # the next target: here "self / no target"
            assert app.target_id == F.SELF
            before = app.status_mode
            await press(pilot, "v")
            assert app.status_mode != before

        drive(duo, t, init=(1, 1))


# =========================================================================== the map picker and misfit cells

ARENA = str(R.default_map_path().resolve())


def picker_app(chars, folder=None, **kw):
    """A RecordingApp with the map catalog of `folder` (default: the real maps/), initiative d10s 1, 1."""
    folder = R.MAPS_PATH if folder is None else folder
    app = RecordingApp(chars, "", None, maps=R.map_catalog(folder), maps_folder=folder, **kw)
    app.dice = ScriptedDice({"initiative": always(1)})
    return app


def index_of(screen, name):
    return next(i for i, m in enumerate(screen.catalog) if m["grid"] and m["grid"]["name"] == name)


def set_cell(c, x, y):
    """Record a cell on the sheet as an earlier fight left it (no check against any map), saved."""
    R.st(c)["position"] = [x, y]
    c.session.save()


def a_floor_cell(grid, blocked_on):
    """A cell standable on `grid` that `blocked_on` blocks (or doesn't have)."""
    return next(x for x, cell in sorted(grid["cells"].items()) if not cell["blocks"] and R.blocking(blocked_on, x))


class TestMapPicker:
    def test_pick_the_warehouse(self, duo, tmp_path):
        folder = tmp_path / "fight"
        log = tmp_path / "fight.txt"
        app = picker_app(duo, log_path=log, creature_dir=folder)

        async def t(app, pilot):
            screen = app.screen
            assert isinstance(screen, FD.MapPick)
            ol = screen.query_one("#picklist", OptionList)
            assert ol.highlighted == index_of(screen, "Arena") == screen.default
            assert "Rolling initiative..." not in app.logged and not log.exists() and not app.order
            ol.highlighted = index_of(screen, "Warehouse")
            await settled(pilot)
            assert "50x50" in screen.shown.plain
            await press(pilot, "enter")
            assert not isinstance(app.screen, FD.MapPick)
            assert app.grid["name"] == "Warehouse" and app.map_path == WAREHOUSE
            assert os.path.isabs(app.map_path)
            assert "Rolling initiative..." in app.logged and log.exists()
            assert all(not R.blocking(app.grid, R.position(c)) for c in duo)
            assert F.load_settings(folder)["map"] == WAREHOUSE

        run_app(app, t)

    def test_esc_takes_the_arena(self, duo, tmp_path):
        folder = tmp_path / "fight"
        app = picker_app(duo, creature_dir=folder)

        async def t(app, pilot):
            app.screen.query_one("#picklist", OptionList).highlighted = index_of(app.screen, "Warehouse")
            await settled(pilot)
            await press(pilot, "escape")
            assert app.grid["name"] == "Arena" and app.map_path is None
            assert F.load_settings(folder)["map"] is None

        run_app(app, t)

    def test_preview_fits(self):
        cat = R.map_catalog(R.MAPS_PATH)
        ware = next(m for m in cat if m["grid"] and m["grid"]["name"] == "Warehouse")
        text = F.map_preview(ware, [], 40, 20, R.MAPS_PATH).plain
        lines = text.split("\n")
        assert len(lines) <= 20 and max(map(len, lines)) <= 40
        assert "Warehouse" in lines[0] and "50x50" in lines[0] and "warehouse.json" in lines[0]
        assert "cells to stand on" in text and "exits" in text and "scene tags: none" in text
        assert "the wall" in text and "the loading door" in text
        assert "▀" in text  # the map itself is drawn
        small = F.map_preview(ware, [], 20, 12).plain  # a narrow pane wraps the long lines
        assert F.text_lines(small, 20) <= 12
        assert all(len(line) <= 20 for line in small.split("\n") if "▀" in line)

    def test_preview_in_the_screen_fits_the_pane(self, duo):
        app = picker_app(duo)

        async def t(app, pilot):
            screen = app.screen
            screen.query_one("#picklist", OptionList).highlighted = index_of(screen, "Warehouse")
            await settled(pilot)
            cols, rows = screen.preview_size()
            assert F.text_lines(screen.shown.plain, cols) <= rows

        run_app(app, t, size=(100, 30))

    def test_preview_names_who_is_placed_fresh(self, duo):
        set_cell(duo[0], 3, 4)

        async def t(app, pilot):
            assert "Placed fresh: A (was 3,4)" in app.screen.shown.plain

        run_app(picker_app(duo), t)

    def test_broken_file(self, duo, tmp_path):
        maps = tmp_path / "maps"
        maps.mkdir()
        (maps / "arena.json").write_bytes(R.default_map_path().read_bytes())
        (maps / "broken.json").write_text('{"name": "Bar"', encoding="utf-8")
        (maps / "warehouse.json").write_bytes(Path(WAREHOUSE).read_bytes())
        app = picker_app(duo, folder=maps)

        async def t(app, pilot):
            screen = app.screen
            ol = screen.query_one("#picklist", OptionList)
            assert ol.highlighted == 0  # not the default arena's file: the first usable one
            assert "unusable" in str(ol.get_option_at_index(1).prompt)
            ol.highlighted = 1
            await settled(pilot)
            assert "can't read the map" in screen.shown.plain
            await press(pilot, "enter")
            assert app.screen is screen and screen.message.startswith("can't use broken.json:")
            ol.highlighted = 0
            await settled(pilot)
            assert screen.message == ""
            await press(pilot, "enter")
            assert app.grid["name"] == "Arena" and app.map_path == str(maps / "arena.json")

        run_app(app, t)

    @pytest.mark.parametrize("key", ["enter", "escape"])
    def test_a_pick_clears_every_cell(self, duo, key):
        a, b = on_map((duo[0], 3, 4), (duo[1], 4, 4))
        clinch(a, b)
        a.session.save()
        b.session.save()
        app = picker_app(duo, placement=True)

        async def t(app, pilot):
            await press(pilot, key)
            assert isinstance(app.screen, FD.Placement)
            assert R.position(a) is None and R.position(b) is None
            assert R.band_between(a, b) == "apart"
            assert "On Arena: everyone is placed fresh (A was at 3,4, B was at 4,4)" in app.logged
            assert app.logged.index("Rolling initiative...") > 0  # the line waited for the log
            await press(pilot, "a")  # auto-place the rest
            assert all(not R.blocking(app.grid, R.position(c)) for c in duo)

        run_app(app, t)

    def test_objects_fit_the_picked_map(self, duo, monkeypatch, fight):
        arena, ware = R.load_map(ARENA), R.load_map(WAREHOUSE)
        on_ware = a_floor_cell(ware, arena)  # warehouse floor, off the arena
        fight.set_ground(
            [
                {"name": "chair", "tags": ["heavy"], "at": [0, 0]},
                {"name": "bottle", "tags": ["light"], "at": list(on_ware)},
            ]
        )
        app = picker_app(duo)
        assert fight.state.ground[1]["at"] == list(on_ware)  # the arena didn't move it before the pick

        async def t(app, pilot):
            app.screen.query_one("#picklist", OptionList).highlighted = index_of(app.screen, "Warehouse")
            await settled(pilot)
            await press(pilot, "enter")
            assert not R.blocking(ware, fight.state.ground[0]["at"])
            assert fight.state.ground[1]["at"] == list(on_ware)

        run_app(app, t)

    def test_no_catalog_no_picker(self, duo):
        async def t(app, pilot):
            assert not isinstance(app.screen, FD.MapPick)
            assert app.map_catalog is None and app.order

        drive(duo, t, init=(1, 1))

    def test_zones_that_do_not_fit_are_dropped(self, duo):
        app = picker_app(duo, zones={"red": (30, 30, 35, 35), "blue": (1, 1, 2, 2)})

        async def t(app, pilot):
            await press(pilot, "enter")  # the arena
            assert app.zones == {"blue": (1, 1, 2, 2)}

        run_app(app, t)


class TestMisfits:
    def test_misfits(self, make_char):
        chars = [make_char(n) for n in "ABCDE"]
        for c, cell in zip(chars, [(30, 40), (0, 0), (3, 4), (3, 4), (5, 5)]):
            set_cell(c, *cell)
        got = [(c["name"], cell, why) for c, cell, why in F.misfits(chars, R.load_map(ARENA))]
        assert got == [("A", (30, 40), "off the map"), ("B", (0, 0), "the wall"), ("D", (3, 4), "taken by C")]

    def test_placed_again(self, make_char):
        chars = [make_char(n) for n in "ABCDE"]
        for c, cell in zip(chars, [(30, 40), (0, 0), (3, 4), (3, 4), (5, 5)]):
            set_cell(c, *cell)
        a, e = chars[0], chars[4]
        a.session.state = a.session.state.replace(  # a clinch from the old map, the two far apart now
            grapples=({"kind": "clinch", "holder": "A", "held": "E", "while_out": []},)
        )
        a.session.save()
        e.session.save()
        app = RecordingApp(chars, "", None, map_path=ARENA)
        app.dice = ScriptedDice({"initiative": always(1)})

        async def t(app, pilot):
            assert "A's cell 30,40 doesn't fit Arena (off the map): placed again" in app.logged
            assert "B's cell 0,0 doesn't fit Arena (the wall): placed again" in app.logged
            assert "D's cell 3,4 doesn't fit Arena (taken by C): placed again" in app.logged
            assert not any(line.startswith(("C's cell", "E's cell")) for line in app.logged)
            assert R.position(chars[2]) == (3, 4) and R.position(e) == (5, 5)
            cells = [R.position(c) for c in chars]
            assert len(set(cells)) == 5 and all(not R.blocking(app.grid, x) for x in cells)
            assert R.band_between(a, e) != "clinch"
            assert on_disk(a)["position"] == list(R.position(a))

        run_app(app, t)

    def test_cells_that_fit_stay(self, duo):
        on_map((duo[0], 2, 4), (duo[1], 6, 4))
        app = RecordingApp(duo, "", None, map_path=ARENA)
        app.dice = ScriptedDice({"initiative:A": 1, "initiative:B": 1})

        async def t(app, pilot):
            assert not any("doesn't fit" in line for line in app.logged)
            assert R.position(duo[0]) == (2, 4) and R.position(duo[1]) == (6, 4)

        run_app(app, t)


class TestMapPickMain:
    @pytest.fixture
    def ran(self, monkeypatch):
        apps = []
        monkeypatch.setattr(F, "FightApp", RecordingApp)  # main() builds the fight on the harness's presenter
        monkeypatch.setattr(RecordingApp, "run", lambda self: apps.append(self))
        return apps

    def argv(self, monkeypatch, *args):
        monkeypatch.setattr(sys, "argv", ["fight.py", *map(str, args)])

    def room(self, folder, name="room.json"):
        folder.mkdir(exist_ok=True)
        path = folder / name
        path.write_text(
            json.dumps(
                {
                    "name": "Bar",
                    "rows": ["#####", "#...#", "#...#", "#####"],
                    "legend": {"#": {"name": "the wall", "tags": ["wall"], "blocks": True}},
                }
            )
        )
        return path

    def test_fresh_fight_gets_the_catalog(self, monkeypatch, ran, duo):
        self.argv(monkeypatch, duo[0]["_path"], duo[1]["_path"], "--no-log")
        assert F.main() == 0
        names = {m["grid"]["name"] for m in ran[0].map_catalog if m["grid"]}
        assert {"Arena", "Warehouse"} <= names and ran[0].map_path is None

    @pytest.mark.parametrize(
        "extra", [["--map", "data/maps/warehouse.json"], ["--place", "A=2,2"], ["--zone", "red=1,1,3,3"]]
    )
    def test_no_picker_with_a_map_or_cells(self, monkeypatch, ran, duo, extra):
        if extra[0] == "--map":
            extra = ["--map", WAREHOUSE]
        self.argv(monkeypatch, duo[0]["_path"], duo[1]["_path"], "--no-log", *extra)
        F.main()
        assert ran[0].map_catalog is None

    def test_no_picker_on_resume(self, monkeypatch, ran, duo, tmp_path):
        folder = tmp_path / "fight"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / F.SETTINGS).write_text(
            json.dumps(
                {
                    "sheets": [os.path.abspath(c["_path"]) for c in duo],
                    "sides": {},
                    "lethal": {},
                    "env": "",
                    "map": WAREHOUSE,
                }
            )
        )
        self.argv(monkeypatch, "--resume", folder, "--no-log")
        F.main()
        assert ran[0].map_catalog is None and ran[0].map_path == WAREHOUSE

    def test_one_usable_map(self, monkeypatch, ran, duo, tmp_path):
        maps = tmp_path / "maps"
        room = self.room(maps)
        (maps / "broken.json").write_text("{", encoding="utf-8")
        self.argv(monkeypatch, duo[0]["_path"], duo[1]["_path"], "--no-log", "--maps", maps)
        F.main()
        assert ran[0].map_catalog is None and ran[0].map_path == str(room) and ran[0].grid["name"] == "Bar"

    def test_only_broken_maps(self, monkeypatch, ran, duo, tmp_path, capsys):
        maps = tmp_path / "maps"
        maps.mkdir()
        (maps / "broken.json").write_text('{"name": "Bar"', encoding="utf-8")
        self.argv(monkeypatch, duo[0]["_path"], duo[1]["_path"], "--no-log", "--maps", maps)
        with pytest.raises(SystemExit):
            F.main()
        err = capsys.readouterr().err
        assert "no usable map in" in err and "broken.json: can't read the map" in err and not ran

    def test_missing_maps_folder(self, monkeypatch, ran, duo, tmp_path, capsys):
        self.argv(monkeypatch, duo[0]["_path"], duo[1]["_path"], "--no-log", "--maps", tmp_path / "nope")
        with pytest.raises(SystemExit):
            F.main()
        assert "no such folder" in capsys.readouterr().err and not ran


# =========================================================================== the positions line (P, s)


class TestPositionsCopy:
    @pytest.fixture
    def by_the_door(self, make_char):
        m, d = make_char("Marco", initiative=5), make_char("Dario", initiative=1)
        return on_map_in(WAREHOUSE, (m, 24, 1), (d, 25, 1))

    def test_p_is_in_the_fight_group_and_not_in_the_footer(self):
        fight = dict(F.KEY_GROUPS)["Fight"]
        keys = [b.key for b in fight]
        p = fight[keys.index("P")]
        assert keys.index("P") == keys.index("s") + 1 and not p.show and p.description
        assert "P" not in FOOTER_KEYS

    def test_toggle_shows_in_the_sub_title(self, by_the_door):
        async def t(app, pilot):
            assert not app.with_positions and "with positions" not in app.sub_title
            await press(pilot, "P")
            assert app.with_positions and "with positions" in app.sub_title
            assert any("With positions: on" in line for line in app.logged)
            assert ("With positions on", "information") in app.notes
            await press(pilot, "P")
            assert not app.with_positions and "with positions" not in app.sub_title

        run_app(big_app(by_the_door), t)

    def test_copy_with_and_without_positions(self, by_the_door):
        async def t(app, pilot):
            copied = app.harness.clipboard  # what ctx.copy() was given
            app.dice = ScriptedDice({"attack": 9, "defense": 2, "damage": 3})
            await choose(app, pilot, "jab", "Dario")
            app.action_act()
            await settled(pilot)
            line = app.summaries[-1]
            await press(pilot, "s")  # off: the narrator lines only, as before
            await press(pilot, "P", "s")
            assert copied == [
                line,
                "Marco is by the loading door, close to Dario; Dario is by the loading door, close to Marco.\n" + line,
            ]

        run_app(big_app(by_the_door), t)


# =========================================================================== the fight's state (fight.state)


class TestFightState:
    """The fight screen keeps everyone's status and the ground in its folder's fight.state, never in a sheet."""

    @pytest.fixture
    def ran(self, monkeypatch):
        apps = []
        monkeypatch.setattr(F, "FightApp", RecordingApp)  # main() builds the fight on the harness's presenter
        monkeypatch.setattr(RecordingApp, "run", lambda self: apps.append(self))
        return apps

    def argv(self, monkeypatch, *args):
        monkeypatch.setattr(sys, "argv", ["fight.py", *map(str, args)])

    def test_act_saves_the_fight_not_the_sheets(self, duo, fight):
        before = [open(c["_path"], "rb").read() for c in duo]

        async def t(app, pilot):
            await choose(app, pilot, "close_in", "B")
            app.action_act()
            await settled(pilot)

        drive(duo, t, init=(5, 5), rng=ScriptedDice())
        assert [open(c["_path"], "rb").read() for c in duo] == before
        state = state_of(fight.folder)
        assert (
            "range" not in state["fighters"]["A"] and state["fighters"]["A"]["stamina"] == 9 and state["grapples"] == []
        )
        assert state["ground"] == []

    def test_resume_brings_back_hp_positions_and_the_ground(self, monkeypatch, ran, make_char, fight):
        a, b = on_map((make_char("A", initiative=9), 2, 2), (make_char("B", initiative=1), 6, 6))
        R.st(b)["hp"] = 7
        fight.set_ground([*fight.state.ground, {"name": "beer bottle", "tags": ["light", "throwable"], "at": [4, 4]}])
        fight.save()
        folder = resumable_here(a, b)
        self.argv(monkeypatch, "--resume", folder, "--no-log")
        assert F.main() == 0
        app = ran[0]
        assert R.st(app.by_name("B"))["hp"] == 7
        assert R.position(app.by_name("A")) == (2, 2) and R.position(app.by_name("B")) == (6, 6)
        assert [o["at"] for o in fight.state.ground] == [[4, 4]] and fight.folder == folder

    def test_a_fighter_who_fled_comes_back_as_they_left(self, make_char):
        chars = [make_char("A", initiative=9), make_char("B", initiative=5), make_char("C", initiative=1)]
        path = chars[1]["_path"]

        async def t(app, pilot):
            R.st(app.by_name("B"))["hp"] = 5
            assert app.leave("B") is None
            assert app.join(path, reset=False) is None
            assert R.st(app.by_name("B"))["hp"] == 5

        drive(chars, t, init=(1, 1, 1), rng=ScriptedDice({"initiative": 1}))

    def test_a_renamed_sheet_is_reported_and_kept(self, monkeypatch, ran, duo, capsys, fight):
        fight.state = fight.state.replace(fighters={**fight.state.fighters, "Marco": R.fresh_status(duo[0])})
        fight.save()
        folder = resumable_here(*duo)
        self.argv(monkeypatch, "--resume", folder, "--no-log")
        assert F.main() == 0
        assert "fight.state: no sheet for Marco (deleted?)" in capsys.readouterr().err  # an id no sheet has
        assert "Marco" in state_of(folder)["fighters"]

    def test_a_fighter_who_fled_is_not_reported(self, monkeypatch, ran, duo, make_char, capsys):
        lucia = make_char("Lucia", current={"hp": 5})  # her sheet is next to the others: she may join again
        folder = resumable_here(*duo)
        self.argv(monkeypatch, "--resume", folder, "--no-log")
        assert F.main() == 0
        assert "no sheet named" not in capsys.readouterr().err
        assert state_of(folder, "Lucia")["hp"] == 5 and lucia["name"] not in {c["name"] for c in ran[0].chars}

    def test_two_fights_one_fighter(self, monkeypatch, ran, duo, make_char, tmp_path):
        marco = make_char("Marco", current={"hp": 0, "conditions": {"down": None}})
        old = resumable_here(*duo, marco)
        self.argv(monkeypatch, duo[0]["_path"], duo[1]["_path"], marco["_path"], "--no-log")
        assert F.main() == 0
        assert R.st(ran[0].by_name("Marco"))["hp"] == 20  # fresh in the new fight
        assert ran[0].creature_dir != old
        self.argv(monkeypatch, "--resume", old, "--no-log")
        assert F.main() == 0
        assert R.st(ran[1].by_name("Marco"))["hp"] == 0  # still down in the old one

    def test_resuming_a_fight_from_before_fight_states(self, monkeypatch, ran, tmp_path):
        """A folder with only fight.settings: the sheets' leftover current_status is that fight's state."""
        sheets = []
        for name, hp in (("A", 6), ("B", 20)):
            data = sheet(name, initiative=9 if name == "A" else 1)
            data["current_status"] = dict(data["starting_status"], hp=hp)  # a leftover from before fight states
            path = tmp_path / f"{name.lower()}.json"
            path.write_text(json.dumps(data))
            sheets.append(str(path))
        folder = tmp_path / "logs" / "2026-01-01_120000"
        folder.mkdir(parents=True)
        (folder / F.SETTINGS).write_text(json.dumps({"sheets": sheets, "sides": {}, "lethal": {}, "env": ""}))
        self.argv(monkeypatch, "--resume", folder, "--no-log", "--auto-place")
        assert F.main() == 0
        app = ran[0]
        assert R.st(app.by_name("A"))["hp"] == 6
        app.dice = ScriptedDice({"initiative:A": 5, "initiative:B": 5})

        async def t(app, pilot):
            await choose(app, pilot, "guard")
            app.action_act()
            await settled(pilot)

        run_app(app, t)
        assert state_of(folder, "a")["hp"] == 6 and state_of(folder, "b")["hp"] == 20  # a.json, b.json: by id
        assert json.loads(open(sheets[0]).read())["current_status"]["hp"] == 6  # the leftover stays as it was

    def test_adding_an_object_saves_the_ground(self, duo, fight):
        async def t(app, pilot):
            app.spawn(next(o for o in R.common_objects() if o["name"] == "baseball bat"))

        drive(duo, t, init=(5, 5))
        assert [o["name"] for o in state_of(fight.folder)["ground"]] == ["baseball bat"]


# =========================================================================== terrain on the map pane


class TestTerrainPane:
    def test_the_bar_legend_marks_slow_and_crossable_features(self):
        grid = R.load_map(str(paths.MAPS / "bar.json"))
        plain = F.legend_text(grid, [], {}, {}, 300).plain
        assert (
            "a crowd (slow 2)" in plain and "the bar (climb 3, high cover)" in plain and "the chairs (slow 2)" in plain
        )
        assert "a table (climb 2, low cover)" in plain
        assert "broken glass" in plain and "broken glass (" not in plain

    def test_a_risky_path_in_the_details(self, make_char, tmp_path):
        room = tmp_path / "chairs.json"
        room.write_text(
            json.dumps(
                {
                    "name": "Chairs",
                    "rows": ["#######", "#.h.g.#", "#######"],
                    "legend": {
                        "#": {"name": "the wall", "tags": ["wall"], "blocks": True},
                        "h": {
                            "name": "the chairs",
                            "tags": [],
                            "cost": 2,
                            "effects": [{"when": "enter", "check": {"stat": "AGI", "dc": 6}, "conditions": ["prone"]}],
                        },
                        "g": {
                            "name": "broken glass",
                            "tags": [],
                            "effects": [{"when": "enter", "conditions": ["bleeding"]}],
                        },
                    },
                }
            )
        )
        a, b = make_char("A", initiative=5, speed=5), make_char("B", initiative=1)
        on_map_in(str(room), (a, 1, 1), (b, 5, 1))
        app = RecordingApp([a, b], "", None, map_path=str(room))
        app.dice = ScriptedDice({"initiative:A": 1, "initiative:B": 1})

        async def go():
            async with app.run_test(size=(180, 60)) as pilot:
                await start(app, pilot)
                assert app.actor is a
                assert app.board.describe_cell((2, 1)) == "the chairs (slow 2) — enter: AGI 6 or prone"
                app.board.map_pick((4, 1))
                await settled(pilot)
                await choose(app, pilot, "jab", "B")
                await until(pilot, lambda: "From 4,1" in str(app.query_one("#detail", Static).render()))
                text = str(app.query_one("#detail", Static).render())
                assert "through the chairs: AGI 6 or prone" in text and "on broken glass: bleeding" in text
                assert text.index("From 4,1") < text.index("through the chairs")
                app.board.map_pick((3, 1))
                await settled(pilot)
                await until(pilot, lambda: "From 3,1" in str(app.query_one("#detail", Static).render()))
                assert "broken glass" not in str(app.query_one("#detail", Static).render())

        asyncio.run(go())

    def test_terrain_risks(self, make_char, tmp_path):
        grid = R.grid_of(
            {
                "name": "R",
                "rows": ["#####", "#.e.#", "#####"],
                "legend": {
                    "#": {"name": "w", "blocks": True},
                    "e": {"name": "the embers", "tags": [], "effects": [{"when": "stay", "damage": "1d4"}]},
                },
            }
        )
        a = make_char("A")
        R.place_scene(a, (1, 1), [], grid)
        wait = next(x for x in R.all_actions(a) if x["id"] == "wait")
        assert F.terrain_risks(wait, a, [a], grid, {}, to=(2, 1)) == ["on the embers: 1d4 damage"]
        assert F.terrain_risks(wait, a, [a], grid, {}, to=(3, 1)) == []  # only passing over: no stay
        assert F.terrain_risks(wait, a, [a], R.default_grid(), {}, to=(3, 1)) == []

    def test_warned_of_the_trip(self, make_char):
        bar = R.load_map(BAR)
        p, z = make_char("Pete Rammer", stats={"AGI": 3}, speed=3), make_char("Zoie Ross")
        R.place_scene(p, (4, 8), [], bar)
        R.place_scene(z, (6, 8), [p], bar)
        jab = next(x for x in R.all_actions(p) if x["id"] == "jab")
        assert F.terrain_risks(jab, p, [p, z], bar, {}, to=(5, 9)) == [
            "on the chairs: AGI 6 or prone, ending the turn there"
        ]
        assert F.terrain_risks(jab, p, [p, z], bar, {}, to=(5, 9), after=True, budget=3) == [
            "on the chairs: AGI 6 or prone, ending the move there"
        ]


# =========================================================================== traps on the fight screen

BAR = str(paths.MAPS / "bar.json")
PLATE = (20, 1)


class TestTrapsOnScreen:
    def bar_app(self, make_char):
        a, b = make_char("A", initiative=5, speed=5), make_char("B", initiative=1)
        on_map_in(BAR, (a, 22, 1), (b, 2, 2))
        app = RecordingApp([a, b], "", None, map_path=BAR)
        app.dice = ScriptedDice({"initiative:A": 1, "initiative:B": 1})
        return app, a, b

    def test_nothing_to_see_and_a_dry_run_onto_it(self, make_char, fight):
        app, a, b = self.bar_app(make_char)

        async def go():
            async with app.run_test(size=(180, 60)) as pilot:
                await start(app, pilot)
                assert app.actor is a
                pane = str(mapv(app).render())
                assert "pp" not in pane and "plate" not in pane
                app.board.map_pick(PLATE)
                await settled(pilot)
                await choose(app, pilot, "wait")
                await until(pilot, lambda: "From 20,1" in str(app.query_one("#detail", Static).render()))
                assert "plate" not in str(app.query_one("#detail", Static).render())
                app.dice = ScriptedDice({"cell_check": 1, "cell_damage": 2})  # the plate's check (missed) and its 1d6
                app.action_dry_run()
                await settled(pilot)
                assert any("sprung" in line for line in app.logged)  # the dry run did walk onto it
                assert trap_dict(fight) == {"spent": set(), "revealed": set()}  # ... and it stuck to nothing
                assert "pp" not in str(mapv(app).render())
                app.dice = ScriptedDice({"cell_check": 1, "cell_damage": 2})
                app.action_act()
                await settled(pilot)
                assert trap_dict(fight) == {"spent": {(20, 1, 0)}, "revealed": {PLATE}}
                assert any("A sets off a pressure plate." in line for line in app.logged)
                assert "pp" in F.map_text(app.grid, []).plain  # A stands on it: drawn on an empty map
                assert "a sprung trap" in F.legend_text(app.grid, app.chars, app.sides, {}, 300).plain

        asyncio.run(go())
        assert state_of(fight.folder)["terrain"] == {"spent": [[20, 1, 0]], "revealed": [[20, 1]]}

    def test_the_map_picker_clears_them(self, duo, tmp_path, fight):
        spring_trap(fight, spent=(20, 1, 0))
        spring_trap(fight, revealed=(20, 1))
        app = picker_app(duo, creature_dir=tmp_path / "fight")

        async def t(app, pilot):
            await press(pilot, "enter")
            assert app.grid["name"] == "Arena"
            assert trap_dict(fight) == {"spent": set(), "revealed": set()}

        run_app(app, t)


class TestTiles:
    """The map pane draws with a tileset: --tiles, else dark or light by the theme; its border title is the map's
    name; the overview of a big map is braille."""

    def warehouse(self, make_char):
        return on_map_in(
            WAREHOUSE,
            (make_char("F0", initiative=6, side="red"), 25, 25),
            (make_char("F1", initiative=5, side="blue"), 26, 25),
        )

    def test_the_frame_is_named_and_the_overview_is_braille(self, make_char):
        async def t(app, pilot):
            view = mapv(app)
            assert app.tileset["name"] == "dark"  # the default theme is dark
            assert view.border_title == "Warehouse (m)"
            assert app.side_colors == {"red": F.SIDE_COLORS[0], "blue": F.SIDE_COLORS[1]}
            await press(pilot, "m", "z")
            s = view.ov_scale
            assert view.overview and s.mode == "braille" and (s.cw, s.ch) == (2, 4)
            lines = str(view.render()).split("\n")
            drawn = [r for r in lines if r and all(0x2800 <= ord(ch) <= 0x28FF or ch == "◆" for ch in r)]
            assert len(drawn) == 13 and max(map(len, drawn)) == 25  # 50 x 50 in 25 x 13
            assert len(lines) == view.window.rows + 1
            assert "braille" in view.border_subtitle and "2x4" in view.border_subtitle
            x, y = view.ov_cursor
            await press(pilot, "right", "down")  # the overview's cursor moves by a character: 2 cells, 4 rows
            assert view.ov_cursor == (x + 2, y + 4)
            await press(pilot, "escape", "M")
            assert view.border_title == "Warehouse (m)"  # the expanded map keeps it

        run_app(big_app(self.warehouse(make_char)), t, size=(200, 55))

    @pytest.mark.tui_fight
    def test_light_theme_light_tiles(self, make_char):
        """The theme is Textual's (the hosts draw textual-dark): the adapter's test."""
        chars = on_map((make_char("A", initiative=5, side="red"), 2, 2), (make_char("B", initiative=1), 7, 7))

        async def t(app, pilot):
            fight = app.fight
            assert fight.tileset["name"] == "light"
            assert fight.side_colors["red"] == F.load_tileset("light")["sides"][0]
            assert "╔═" in str(mapv(app).render())
            app.theme = "textual-dark"  # the theme changes: so do the tiles, and the sides' colors
            await settled(pilot)
            assert fight.tileset["name"] == "dark" and fight.side_colors["red"] == F.SIDE_COLORS[0]

        app = TextualApp(chars, "", None)
        app.theme = "textual-light"
        textual_run(app, t, size=(200, 55))

    def test_tiles_given_win_over_the_theme(self, make_char):
        chars = on_map((make_char("A", initiative=5), 2, 2), (make_char("B", initiative=1), 7, 7))

        async def t(app, pilot):
            assert app.tileset["name"] == "ascii" and "##" in str(mapv(app).render())
            app.theme = "textual-light"
            await settled(pilot)
            assert app.tileset["name"] == "ascii"

        run_app(RecordingApp(chars, "", None, tiles="ascii"), t, size=(200, 55))


class TestTilesArgument:
    def test_tiles_reaches_the_app(self, monkeypatch, duo, tmp_path):
        apps = []
        monkeypatch.setattr(F, "FightApp", RecordingApp)  # main() builds the fight on the harness's presenter
        monkeypatch.setattr(RecordingApp, "run", lambda self: apps.append(self))
        paths = [str(duo[0]["_path"]), str(duo[1]["_path"])]
        monkeypatch.setattr(sys, "argv", ["fight.py", *paths, "--tiles", "light"])
        assert F.main() == 0
        assert apps[-1].tiles == "light" and apps[-1].tileset["name"] == "light"
        monkeypatch.setattr(sys, "argv", ["fight.py", *paths])
        assert F.main() == 0
        assert apps[-1].tiles is None  # by the theme, once it runs
        monkeypatch.setattr(sys, "argv", ["fight.py", *paths, "--tiles", str(tmp_path / "nope.json")])
        with pytest.raises(SystemExit):
            F.main()


# =========================================================================== map overlays (map-overlays)


def map_lines(app) -> list[str]:
    return str(mapv(app).render()).splitlines()


@pytest.mark.usefixtures("empty_ground")
class TestOverlaysInTheApp:
    def test_o_cycles_the_overlays(self, make_char):
        a, b = on_map((make_char("A", initiative=5, side="a"), 2, 4), (make_char("B", initiative=1, side="b"), 7, 4))

        async def t(app, pilot):
            assert app.overlays == () and "threat" not in app.sub_title
            seen = []
            for _ in range(4):
                await press(pilot, "O")
                seen.append(app.overlays)
            assert seen == [("threat",), ("sight",), ("threat", "sight"), ()]
            await press(pilot, "O")
            assert app.sub_title.endswith("|  threat")
            hook = app.board.map_overlay(app.actor, app.chars)
            assert hook((5, 4)) is not None and hook((1, 1)) is None  # B's reach, not the far corner
            await press(pilot, "O")
            assert app.sub_title.endswith("|  sight")
            await press(pilot, "M")  # the big map's legend has the overlay's sample
            assert "unseen" in str(mapv(app).render())
            await press(pilot, "M")
            await press(pilot, "O")
            assert app.sub_title.endswith("|  threat + sight")
            await press(pilot, "O")
            assert "threat" not in app.sub_title and "sight" not in app.sub_title

        drive([a, b], t, init=(5, 5))

    def test_the_threat_is_kept_while_nothing_moves(self, make_char, monkeypatch):
        a, b = on_map((make_char("A", initiative=5, side="a"), 2, 4), (make_char("B", initiative=1, side="b"), 7, 4))
        calls = []
        real = AI.threat_cells

        def counting(*args, **kw):
            calls.append(1)
            return real(*args, **kw)

        monkeypatch.setattr(AI, "threat_cells", counting)

        async def t(app, pilot):
            await press(pilot, "O")
            n = len(calls)
            assert n >= 1
            mapv(app).focus()
            await press(pilot, "right", "right", "left")  # cursor moves: a lookup, no new search
            assert len(calls) == n
            await choose(app, pilot, "close_in", "B")
            app.action_act()
            await settled(pilot)  # B's turn now: another actor, another threat
            assert len(calls) > n

        drive([a, b], t, init=(5, 5), rng=ScriptedDice())

    def test_the_destination_path_and_the_shove_arrow(self, make_char):
        a, b = on_map((make_char("A", initiative=5), 2, 4), (make_char("B", initiative=1), 6, 4))

        async def t(app, pilot):
            app.board.map_pick((5, 4))  # next to B
            await settled(pilot)
            marks = app.board.previews().marks()
            path = R.move_path(app.actor, (5, 4), app.chars, app.grid, app.sides)
            assert path == [(3, 4), (4, 4), (5, 4)]  # the engine's own way, straight along the row
            assert all(marks[c] == F.PATH_MARK for c in path)
            await choose(app, pilot, "shove", "B")
            marks = app.board.previews().marks()
            assert marks[(7, 4)][0] == "→ "  # from 5,4 B goes east
            px, py = mapv(app).pad
            assert map_lines(app)[py + 4][px + 2 * 7 : px + 2 * 7 + 2] == "→ "

        drive([a, b], t, init=(5, 5), tiles="ascii")

    def test_a_throws_line(self, make_char):
        bottle = {"name": "beer bottle", "tags": ["light", "throwable", "breakable"]}
        a = make_char("A", initiative=5, current={"holding": bottle})
        a, b = on_map((a, 2, 2), (make_char("B", initiative=1), 6, 2))

        async def t(app, pilot):
            await choose(app, pilot, "throw_object", "B")
            marks = app.board.previews().marks()
            assert [c for c in sorted(marks) if marks[c] == F.LINE_MARK] == [(3, 2), (4, 2), (5, 2)]

        drive([a, b], t, init=(5, 5), tiles="ascii")

    def test_a_spread_shot_draws_a_line_to_each_target(self, make_char):
        volley = action(id="volley", name="volley", range=["apart", "striking"], hits=2, spread=True)
        a = make_char("A", initiative=5, actions=[volley])
        a, b, c = on_map((a, 2, 2), (make_char("B", initiative=1), 7, 2), (make_char("C", initiative=1), 7, 6))

        async def t(app, pilot):
            await choose(app, pilot, "volley", "B")
            app.hit_ids = {2: R.fid(c)}  # the second hit on C
            lines = [cells for kind, cells in app.board.previews().paths() if kind == "line"]
            assert sorted(cells[-1] for cells in lines) == [(7, 2), (7, 6)]

        drive([a, b, c], t, init=(5, 5, 5), tiles="ascii")

    def test_a_line_reaches_a_big_target_whose_corner_is_screened(self, make_char, tmp_path):
        rows = ["." * 20 for _ in range(10)]
        rows[4] = rows[4][:6] + "#" + rows[4][7:]  # screens B's top-left cell (8,4) from A's row
        p = tmp_path / "screened.json"
        p.write_text(json.dumps({"name": "screened", "rows": rows, "legend": {"#": {"name": "wall", "blocks": True}}}))
        gun = action(id="gun", name="gun", range=["apart", "striking"])
        a = make_char("A", initiative=5, actions=[gun])
        a, b = on_map_in(p, (a, 2, 4), (make_char("B", initiative=1, size="huge"), 8, 4))

        app = RecordingApp([a, b], "", None, map_path=p, tiles="ascii")
        app.dice = ScriptedDice({"initiative": always(5)})

        async def go():
            async with app.run_test(size=(180, 60)) as pilot:
                await start(app, pilot)
                await choose(app, pilot, "gun", "B")
                pv = app.board.previews()
                assert pv.line_to in R.cells_of(app.chars[1]), pv  # to a cell of B's that A sees, not cut at the wall

        asyncio.run(go())

    def test_r_rulers_and_a_click_under_them(self, make_char):
        me = make_char("Me", initiative=5)
        other = make_char("Other", initiative=1)
        on_map_in(WAREHOUSE, (me, 13, 22), (other, 40, 40))
        app = big_app([me, other])

        async def t(app, pilot):
            view = mapv(app)
            assert view.ruler == (0, 0)
            plain = (view.window.cols, view.window.rows)
            await press(pilot, "R")  # the rulers take a cell column and a line
            assert (
                app.rulers
                and view.ruler == (2, 1)
                and (view.window.cols, view.window.rows) == (plain[0] - 1, plain[1] - 1)
            )
            view.window.x0, view.window.y0 = 10, 20
            app.board.refresh_map()
            await settled(pilot)
            lines = map_lines(app)
            assert lines[0].startswith("  0 1 2 3 4 5") and lines[1].startswith("20") and lines[2].startswith("21")
            await click(
                pilot, "#mappane", offset=(2 + view.pad[0] + 2 + 2 * (12 - 10), 1 + view.pad[1] + 1 + (21 - 20))
            )
            assert app.dest == (12, 21)
            await press(pilot, "R")
            assert view.ruler == (0, 0) and (view.window.cols, view.window.rows) == plain

        run_app(app, t, size=(120, 35))  # a window narrower than the warehouse

    def test_no_rulers_in_the_small_pane(self, duo):
        on_map((duo[0], 2, 4), (duo[1], 6, 4))
        app = RecordingApp(duo, "", None)
        app.dice = ScriptedDice({"initiative:A": 5, "initiative:B": 5})

        async def t(app, pilot):
            await press(pilot, "m", "R")  # the map shown on a short terminal: a window of 6 rows
            assert app.rulers and mapv(app).ruler == (0, 0)  # no room for them
            assert any("no room" in m for m, _ in app.notes)

        run_app(app, t, size=(120, 25))


# =========================================================================== the expanded map's log strip


def strip(app):
    """The log strip's pane (its top border and its rows; the log in it is #strip)."""
    return app.query_one("#strippane")


async def played(app, pilot, n: int) -> list[str]:
    """n turns of doing nothing, played as an auto turn plays them (do_action(): x would leave the big map);
    their narrator lines."""
    said, fight = [], fight_of(app)
    for _ in range(n):
        await choose(app, pilot, "wait")
        fight.do_action(dry=False)
        if fight is not app:
            app.redrawn()
        await settled(pilot)
        said.append(fight.summaries[0])
    return said


@pytest.mark.usefixtures("empty_ground")
class TestStrip:
    def test_only_under_the_expanded_map(self, duo):
        async def t(app, pilot):
            assert not strip(app).display and not app.query_one("#stripnote").display
            await press(pilot, "M")
            assert strip(app).display and strip(app).size.height == F.STRIP_ROWS
            await press(pilot, "M")
            assert not strip(app).display

        drive(duo, t, init=(1, 1))

    def test_b_cycles_its_size_and_the_window_refits(self, make_char):
        chars = on_map_in(WAREHOUSE, (make_char("A", initiative=5), 25, 25), (make_char("B", initiative=1), 45, 45))

        async def t(app, pilot):
            view = mapv(app)
            await press(pilot, "M")
            rows = view.window.rows
            await press(pilot, "b")
            assert strip(app).size.height == 8 and view.window.rows == rows - 4  # its border is not in .size
            await press(pilot, "b")
            assert not strip(app).display and view.window.rows == rows + F.STRIP_ROWS + STRIP_BORDER
            await press(pilot, "b")
            assert strip(app).size.height == F.STRIP_ROWS and view.window.rows == rows
            assert (
                app.query_one("#mappane").size.height + strip(app).size.height <= app.size[1] - 2
            )  # header and footer

        run_app(big_app(chars), t, size=(200, 55))

    def test_following(self, duo):
        async def t(app, pilot):
            await press(pilot, "M")
            said = await played(app, pilot, 3)
            assert app.strip_texts[-3:] == said
            assert all(line.startswith("[") and line.endswith("]") for line in app.strip_texts)  # narrator only
            assert app.strip_following and not app.query_one("#stripnote").display

        drive(duo, t, init=(1, 1))

    def test_following_ai_turns(self, duo, monkeypatch):
        """Both fighters AI-played: the strip under the big map shows each turn's narrator line as it is played."""
        monkeypatch.setattr(F, "DELAY", 0.001)
        app = RecordingApp(duo, "", None, auto={"A", "B"})
        app.dice = initiative(duo, (1, 1), otherwise=Dice(3))

        async def go():
            async with app.run_test(size=(180, 60)) as pilot:
                await until(pilot, lambda: app.ready, what="FightApp.ready")
                app.board.set_expanded(on=True)
                await until(pilot, lambda: len(app.strip_texts) >= 3, timeout=20, what="three AI turns")
                app.autoplay.pause_auto("test over")
                await until(pilot, lambda: not app.thinking, what="the AI done")
                narrator = [
                    line
                    for line in app.logged
                    if line.startswith("[") and not line.startswith("[ACT]") and not line.startswith("[DRY")
                ]
                assert app.expanded and app.strip_texts == narrator[-len(app.strip_texts) :]
                assert strip(app).display

        asyncio.run(go())

    def test_lines_written_before_it_opened_are_there(self, duo):
        async def t(app, pilot):
            said = await played(app, pilot, 2)
            await press(pilot, "M")
            await until(pilot, lambda: app.strip_texts[-2:] == said, what="the strip filled from its buffer")

        drive(duo, t, init=(1, 1))

    def test_B_switches_to_the_whole_log_and_back(self, duo):
        async def t(app, pilot):
            await press(pilot, "M")
            said = await played(app, pilot, 2)
            await press(pilot, "B")
            assert app.strip_mode == "all" and app.strip_texts == app.logged  # every line, in order
            await played(app, pilot, 1)
            assert app.strip_texts == app.logged
            await press(pilot, "B")
            assert app.strip_mode == "summary" and app.strip_texts[:2] == said and len(app.strip_texts) == 3

        drive(duo, t, init=(1, 1))

    def test_the_buffers_are_bounded(self, duo, monkeypatch):
        monkeypatch.setattr(FL, "STRIP_KEEP", 3)

        async def t(app, pilot):
            app.log_strip.strip_buf = {k: FL.deque(maxlen=3) for k in app.log_strip.strip_buf}
            said = await played(app, pilot, 5)
            await press(pilot, "M")
            await until(pilot, lambda: app.strip_texts == said[-3:], what="the last three narrator lines")

        drive(duo, t, init=(1, 1))

    @pytest.mark.tui_fight
    def test_holding_and_resuming(self, duo):
        """The strip holds its place when scrolled up, Textual's scrolling (the adapter's test)."""

        async def t(app, pilot):
            await press(pilot, "M")
            await played(app, pilot, 8)
            log = app.query_one("#strip")  # the log in the strip's pane
            await until(
                pilot, lambda: log.max_scroll_y > 0 and log.scroll_y >= log.max_scroll_y, what="a strip to scroll"
            )
            log.scroll_to(y=0, animate=False)
            await until(pilot, lambda: not app.fight.strip_following, what="the strip to hold")
            await played(app, pilot, 2)
            note = app.query_one("#stripnote", Static)
            assert note.display and str(note.render()) == "↓ 2 new"
            assert log.scroll_y == 0  # it kept its place
            assert log.size.height == F.STRIP_ROWS - 1  # the note's row comes out of the strip's own
            log.scroll_end(animate=False)
            await until(pilot, lambda: app.fight.strip_following and not note.display, what="following again")
            assert app.fight.strip_new == 0

        textual_drive(duo, t, init=(1, 1))

    def test_esc_gives_the_focus_back_to_the_map(self, duo):
        async def t(app, pilot):
            await press(pilot, "M")
            app.query_one("#strip").focus()
            await settled(pilot)
            assert app.focused == "strip"
            await press(pilot, "escape")
            assert app.focused == "map" and app.expanded

        drive(duo, t, init=(1, 1))

    def test_b_and_B_are_map_keys_not_in_the_footer(self):
        group = dict(F.KEY_GROUPS)["Map"]
        keys = {b.key: b for b in group}
        assert keys["b"].action == "strip_size" and keys["B"].action == "strip_mode"
        assert not keys["b"].show and not keys["B"].show


# =========================================================================== toasts for big events


@pytest.mark.usefixtures("empty_ground")
class TestToasts:
    def test_ordinary_turns_never_toast(self, duo):
        async def t(app, pilot):
            await played(app, pilot, 3)  # (a fourth quiet turn would make two rounds: the stall)
            assert app.notes == []

        drive(duo, t, init=(1, 1))

    def test_the_end(self, make_char):
        finisher = migrate_action(
            {
                "id": "finisher",
                "name": "finisher",
                "category": "strike",
                "target": "opponent",
                "cost": 0,
                "auto": True,
                "damage": "1d6",
            }
        )
        chars = [
            make_char("Zoie Ross", initiative=9, actions=[finisher]),
            make_char("B", current={"hp": -9, "knockdowns": 1, "conditions": {"down": None, "wounded": None}}),
        ]

        async def t(app, pilot):
            await choose(app, pilot, "finisher", "B")
            app.action_act()
            await settled(pilot)
            (note,) = app.notes
            assert note[0].startswith("Fight over: Zoie Ross is the last one in the fight")

        drive(chars, t, init=(1, 1), rng=ScriptedDice({"damage": 6}))

    def test_a_join_and_a_flee(self, duo, make_char):
        newcomer = make_char("Wolf 2", initiative=0)
        third = make_char("C", initiative=0)

        async def t(app, pilot):
            assert app.join(newcomer["_path"], reset=False) is None
            assert app.notes == [("Wolf 2 joins", "information")]
            assert app.join(third["_path"], reset=False) is None
            assert app.leave("C") is None  # leaving through the roster is fleeing
            assert app.notes[-1] == ("C fled", "information")
            app.after_turn(made(actor="A", action="flee", flags=["A:fled"]), app.by_name("A"))
            await settled(pilot)
            assert app.notes[-1] == ("A fled", "information")
            assert [m for m, _ in app.notes].count("A fled") == 1

        drive(duo, t, init=(1, 1), rng=ScriptedDice({"initiative:Wolf 2": 5, "initiative:C": 5}))

    def test_auto_play_pausing_says_why(self, duo):
        async def t(app, pilot):
            app.autoplay.pause_auto("nobody left to fight")
            assert app.notes == [("Auto-play paused: nobody left to fight", "warning")]

        drive(duo, t, init=(1, 1))

    def test_the_stall_toasts_once_when_it_starts(self, duo):
        async def t(app, pilot):
            for _ in range(3):
                for _who in ("A", "B"):
                    await choose(app, pilot, "guard")
                    app.action_act()
                    await settled(pilot)
            said = [line for line in app.logged if "has stalled" in line]
            assert len(said) == 2  # 2 rounds, then 3
            assert app.notes == [("The fight has stalled (2 rounds): idle moves cost more", "warning")]

        drive(duo, t, init=(1, 1))


# =========================================================================== scenarios (--scenario, the picker, slots)

SCENARIO_DIR = paths.SCENARIOS


def scenario_file(folder: Path, name="s.json", **over) -> Path:
    """A copy of the shipped dogs in the alley in `folder` (so it can be changed or removed), `over` laid over it."""
    data = json.loads((SCENARIO_DIR / "dogs_in_the_alley.json").read_text(encoding="utf-8"))
    data.update(over)
    path = folder / name
    folder.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


class TestScenarioMain:
    @pytest.fixture
    def ran(self, monkeypatch):
        """main()'s FightApp is a RecordingApp that isn't run (the test mounts it when it wants to)."""
        apps = []
        monkeypatch.setattr(F, "FightApp", RecordingApp)
        monkeypatch.setattr(RecordingApp, "run", lambda self: apps.append(self))
        return apps

    @pytest.fixture
    def slots_app(self, monkeypatch):
        """ScenarioApp.run() answers what the test queues instead of opening (None: quit)."""
        answers, seen = [], []

        def run(self):
            seen.append(self)
            return answers.pop(0)

        monkeypatch.setattr(F.ScenarioApp, "run", run)
        return SimpleNamespace(answers=answers, seen=seen)

    def argv(self, monkeypatch, *args):
        monkeypatch.setattr(sys, "argv", ["fight.py", *map(str, args)])

    def test_dogs_in_the_alley(self, monkeypatch, ran, duo, tmp_path):
        self.argv(
            monkeypatch,
            "--scenario",
            "dogs_in_the_alley",
            duo[0]["_path"],
            duo[1]["_path"],
            "--logs",
            tmp_path / "logs",
        )
        assert F.main() == 0
        app = ran[0]
        names = [c["name"] for c in app.chars]
        assert names == ["Guard dog 1", "Guard dog 2", "Guard dog 3", "A", "B"]
        assert [R.position(c) for c in app.chars[:3]] == [(29, 4), (28, 5), (29, 6)]
        assert all(F.in_zone(R.position(c), (1, 3, 3, 5)) for c in app.chars[3:])
        dogs = [R.fid(c) for c in app.chars[:3]]  # spawned: uuid ids
        assert app.sides == {**dict.fromkeys(dogs, "dogs"), "A": "players", "B": "players"}
        assert app.auto == set(dogs)
        assert app.grid["name"] == "Night Alley" and app.zones == {"players": (1, 3, 3, 5)}
        assert sorted((o["name"], tuple(o["at"])) for o in app.session.state.ground) == [
            ("brick", (10, 9)),
            ("iron pipe", (6, 6)),
        ]
        assert app.intro[0] == "Scenario: Dogs in the Alley"
        assert app.scenario == str(SCENARIO_DIR / "dogs_in_the_alley.json")
        assert app.creature_dir.parent == tmp_path / "logs" and (app.creature_dir / f"{dogs[2]}.json").exists()
        assert app.map_catalog is None  # no map picker
        assert [o["type"] for o in app.objectives] == ["escape", "defeat", "last_side"]
        assert app.waves[0]["when"] == {"round": 4} and app.waves[0]["fighters"][0]["auto"] is True
        assert app.sc.refs == {} and app.round_no == 1

    def test_overrides_win(self, monkeypatch, ran, duo, tmp_path):
        self.argv(
            monkeypatch,
            "--scenario",
            "Dogs in the Alley",
            duo[0]["_path"],
            duo[1]["_path"],
            "--logs",
            tmp_path / "logs",
            "--side",
            "A=dogs",
            "--auto",
            "B",
            "--lethality",
            "Guard dog 1=dead",
            "--env",
            "blinding",
        )
        assert F.main() == 0
        app = ran[0]
        dog = R.fid(app.by_name("Guard dog 1"))
        assert app.sides["A"] == "dogs" and "B" in app.auto and app.lethal == {dog: "dead"}
        assert app.env_text == "blinding"

    def test_too_many_sheets(self, monkeypatch, ran, make_char, duo, tmp_path, capsys):
        c = make_char("C")
        self.argv(
            monkeypatch,
            "--scenario",
            "dogs_in_the_alley",
            duo[0]["_path"],
            duo[1]["_path"],
            c["_path"],
            "--logs",
            tmp_path / "logs",
        )
        with pytest.raises(SystemExit):
            F.main()
        assert "the scenario has 2 slots" in capsys.readouterr().err
        assert ran == [] and not (tmp_path / "logs").exists()

    @pytest.mark.parametrize(
        "extra",
        [
            ("--map", "data/maps/bar.json"),
            ("--place", "A=3,4"),
            ("--zone", "p=1,1,2,2"),
            ("--creature", "wolf"),
            ("--resume", "data/logs/x"),
        ],
    )
    def test_refused_with(self, monkeypatch, ran, duo, capsys, extra):
        self.argv(monkeypatch, "--scenario", "death_match", duo[0]["_path"], *extra)
        with pytest.raises(SystemExit):
            F.main()
        assert F.SCENARIO_EXCLUSIVE in capsys.readouterr().err and ran == []

    def test_lint_errors_refused(self, monkeypatch, ran, duo, tmp_path, capsys):
        path = scenario_file(tmp_path / "sc", objects=[{"name": "laser", "at": [6, 6]}])
        self.argv(monkeypatch, "--scenario", path, duo[0]["_path"], duo[1]["_path"], "--logs", tmp_path / "logs")
        with pytest.raises(SystemExit):
            F.main()
        assert "objects: unknown object 'laser'" in capsys.readouterr().err
        assert not (tmp_path / "logs").exists()

    def test_unknown_scenario(self, monkeypatch, ran, duo, capsys):
        self.argv(monkeypatch, "--scenario", "nope", duo[0]["_path"])
        with pytest.raises(SystemExit):
            F.main()
        assert "no such file, nor a scenario of that name" in capsys.readouterr().err

    def test_a_given_name_a_preset_brings(self, monkeypatch, ran, duo, tmp_path, capsys):
        path = scenario_file(
            tmp_path / "sc",
            fighters=[{"sheet": duo[0]["_path"], "at": [29, 4]}, {"creature": "guard_dog", "at": [28, 5]}],
        )
        self.argv(monkeypatch, "--scenario", path, duo[0]["_path"], "--logs", tmp_path / "logs")
        with pytest.raises(SystemExit):
            F.main()
        assert "A is already in the scene" in capsys.readouterr().err

    def test_fewer_sheets_ask_on_the_slot_screen(self, monkeypatch, ran, slots_app, duo, tmp_path):
        path = str(SCENARIO_DIR / "dogs_in_the_alley.json")
        slots_app.answers.append((path, [duo[0]["_path"], duo[1]["_path"]]))
        self.argv(
            monkeypatch,
            "--scenario",
            "dogs_in_the_alley",
            duo[0]["_path"],
            "--logs",
            tmp_path / "logs",
            "--fighters",
            Path(duo[0]["_path"]).parent,
        )
        assert F.main() == 0
        asked = slots_app.seen[0]
        assert asked.scenario["name"] == "Dogs in the Alley" and asked.given == [duo[0]["_path"]]
        assert {"A", "B"} <= {n for n, _ in asked.fighters}
        assert [c["name"] for c in ran[0].chars][-2:] == ["A", "B"]

    def test_quitting_the_slot_screen_writes_nothing(self, monkeypatch, ran, slots_app, duo, tmp_path):
        slots_app.answers.append(None)
        self.argv(monkeypatch, "--scenario", "dogs_in_the_alley", "--logs", tmp_path / "logs")
        assert F.main() == 0
        assert ran == [] and not (tmp_path / "logs").exists()

    @pytest.fixture
    def menu(self, monkeypatch):
        """The start menu's run() answers what the test queues (None: quit) instead of opening."""
        from fights.ui.fight import start as FS

        answers = []
        monkeypatch.setattr(FS.StartApp, "run", lambda self: answers.pop(0))
        return answers

    def test_new_scenario_opens_the_picker(self, monkeypatch, ran, slots_app, menu, make_char, tmp_path):
        from fights.ui.fight import start as FS

        files = [make_char(n)["_path"] for n in ("A", "B", "C")]
        slots_app.answers.append((str(SCENARIO_DIR / "wolves_in_the_park.json"), files))
        menu.extend([FS.Choice(FS.SCENARIO), None])
        self.argv(monkeypatch, "--logs", tmp_path / "logs")
        assert F.main() == 0
        assert menu == []  # the menu came back after the fight, then quit
        picker = slots_app.seen[0]
        assert picker.scenario is None
        assert [e["scenario"]["name"] for e in picker.entries] == [
            "Bar Brawl",
            "Death Match",
            "Dogs in the Alley",
            "Loft Brawl",
            "Road Ambush",
            "Tournament Duel",
            "Tournament Teams",
            "Wolves in the Park",
        ]
        app = ran[0]
        assert app.grid["name"] == "City Park"
        assert [c["name"] for c in app.chars] == ["Wolf Alpha 1", "Wolf 1", "Wolf 2", "Wolf 3", "A", "B", "C"]
        assert set(app.sides.values()) == {"pack", "players"}

    def test_no_sheets_opens_the_menu(self, monkeypatch, ran, slots_app, menu, tmp_path):
        menu.append(None)
        self.argv(monkeypatch, "--scenarios", tmp_path / "none")
        assert F.main() == 0
        assert menu == [] and ran == [] and slots_app.seen == []

    def test_starts_placed_with_the_intro_then_resumes(self, monkeypatch, ran, duo, tmp_path, fight):
        """The fight starts with everyone on their cells and the intro first in the log, saves the scenario in its
        settings, and resumes without reading the scenario file (gone by then)."""
        path = scenario_file(tmp_path / "sc")
        self.argv(monkeypatch, "--scenario", path, duo[0]["_path"], duo[1]["_path"], "--logs", tmp_path / "logs")
        assert F.main() == 0
        app = ran[0]
        app.auto = set()  # nobody plays themselves while the test looks
        app.dice = ScriptedDice(
            {
                "initiative:Guard dog 1": 1,
                "initiative:Guard dog 2": 1,
                "initiative:Guard dog 3": 1,
                "initiative:A": 1,
                "initiative:B": 1,
            }
        )

        async def go():
            async with app.run_test(size=(180, 60)) as pilot:
                await start(app, pilot)
                assert app.logged[:3] == [
                    "Scenario: Dogs in the Alley",
                    "Three guard dogs, off the chain, between you and the avenue.",
                    "Rolling initiative...",
                ]
                assert not isinstance(app.screen, FD.Placement) and not app.placing
                assert "Scenario: Dogs in the Alley" in app.sub_title
                saved = F.load_settings(app.creature_dir)
                assert saved["scenario"] == str(path.resolve()) and saved["scenario_name"] == "Dogs in the Alley"
                assert saved["map"] == str(R.MAPS_PATH / "alley.json")
                await pilot.press("ctrl+q")

        asyncio.run(go())
        folder = app.creature_dir
        cells = {c["name"]: R.position(c) for c in app.chars}
        path.unlink()
        self.argv(monkeypatch, "--resume", folder)
        assert F.main() == 0
        back = ran[1]
        assert {c["name"]: R.position(c) for c in back.chars} == cells
        assert back.grid["name"] == "Night Alley" and back.zones == {"players": (1, 3, 3, 5)}
        assert sorted(o["name"] for o in back.session.state.ground) == ["brick", "iron pipe"]
        assert back.scenario == str(path.resolve()) and back.intro == []

    def test_resume_restores_the_scenario_state(self, monkeypatch, ran, duo, tmp_path):
        """A fight in round 5 with the round-4 wave in comes back in round 5, the wave done, the objectives and
        waves from fight.settings (the scenario file is gone)."""
        path = scenario_file(tmp_path / "sc")
        self.argv(monkeypatch, "--scenario", path, duo[0]["_path"], duo[1]["_path"], "--logs", tmp_path / "logs")
        assert F.main() == 0
        app = ran[0]
        app.auto = set()
        app.dice = ScriptedDice(
            {
                "initiative:Guard dog 1": 1,
                "initiative:Guard dog 2": 1,
                "initiative:Guard dog 3": 1,
                "initiative:A": 1,
                "initiative:B": 1,
            }
        )

        async def go():
            async with app.run_test(size=(180, 60)) as pilot:
                await start(app, pilot)
                app.sc.round, app.sc.waves_done = 5, [0]
                app.save_settings()
                await pilot.press("ctrl+q")

        asyncio.run(go())
        folder = app.creature_dir
        objectives, waves = app.objectives, app.waves
        path.unlink()
        self.argv(monkeypatch, "--resume", folder)
        assert F.main() == 0
        back = ran[1]
        assert back.round_no == 5 and back.sc.waves_done == [0]
        assert back.objectives == objectives and back.waves == waves
        dogs = [R.fid(back.by_name(f"Guard dog {i}")) for i in (1, 2, 3)]
        assert back.sc.started == {"dogs": dogs, "players": ["A", "B"]}
        assert F.OB.due_waves(back.waves, back.chars, back.sides, back.sc, round_started=True) == []


class TestScenarioObjectives:
    """Objectives, rounds and waves on the fight screen: synthetic fighters on the arena, sides players / dogs,
    every turn a `wait` (no dice), so the scripted d10s are the initiative rolls only."""

    SIDES = {"A": "players", "B": "dogs", "C": "players"}

    def app(self, chars, tmp_path, objectives, waves=(), state=None, init=(1, 1)):
        app = RecordingApp(
            chars,
            "",
            None,
            creature_dir=tmp_path / "fight",
            sides=dict(self.SIDES),
            objectives=objectives,
            waves=list(waves),
            scenario_state=state,
        )
        app.dice = initiative(chars, init)
        return app

    async def wait(self, app, pilot):
        """The actor does nothing: the turn passes."""
        await choose(app, pilot, "wait")
        app.action_act()
        await settled(pilot)

    def test_an_outcome_ends_the_fight_and_k_goes_on(self, make_char, tmp_path):
        a = make_char("A", initiative=5)
        b = make_char("B", initiative=1, current={"hp": 0})
        chars = on_map((a, 2, 4), (b, 7, 4))
        objs = [{"type": "last_side", "side": "players"}, {"type": "last_side", "side": "dogs"}]
        app = self.app(chars, tmp_path, objs)

        async def t(app, pilot):
            assert app.actor["name"] == "A" and not app.over
            assert "Round 1" in app.sub_title
            await self.wait(app, pilot)
            await until(pilot, lambda: app.over, what="the outcome")
            msg = "Players win: everyone left standing is with them. K keeps going."
            assert app.logged[-1] == msg and msg in [m for m, _ in app.notes]
            assert app.query_one("#act", Button).disabled and app.query_one("#dry", Button).disabled
            saved = F.load_settings(tmp_path / "fight")
            assert app.session.state.scenario["outcome"]["text"] == "Players win: everyone left standing is with them"
            assert saved["objectives"] == objs
            await press(pilot, "K")
            await until(pilot, lambda: not app.over and app.actor["name"] == "A", what="play going on")
            assert app.sc.done and "=== Round 2 ===" in app.logged  # B (down) skipped, the order wrapped
            assert not app.query_one("#act", Button).disabled
            assert app.session.state.scenario["done"] is True
            await self.wait(app, pilot)  # no objective is checked again
            await until(pilot, lambda: app.actor["name"] == "A" and app.round_no == 3, what="round 3")
            assert not app.over

        run_app(app, t)

    def test_k_before_an_outcome_does_nothing(self, make_char, tmp_path):
        chars = on_map((make_char("A", initiative=5), 2, 4), (make_char("B", initiative=1), 7, 4))
        app = self.app(chars, tmp_path, [{"type": "last_side", "side": "players"}])

        async def t(app, pilot):
            await press(pilot, "K")
            assert not app.over and not app.sc.done
            assert app.notes[-1][0] == "K keeps a scenario going after its outcome"

        run_app(app, t)

    def test_protect_is_a_loss(self, make_char, tmp_path):
        a = make_char("A", initiative=5)
        b = make_char("B", initiative=3)
        c = make_char("C", initiative=1, current={"hp": 0})
        chars = on_map((a, 2, 4), (b, 7, 4), (c, 2, 6))
        app = self.app(
            chars,
            tmp_path,
            [{"type": "protect", "side": "players", "who": ["witness"]}],
            state={"refs": {"witness": "C"}},
            init=(1, 1, 1),
        )

        async def t(app, pilot):
            await self.wait(app, pilot)
            await until(pilot, lambda: app.over, what="the loss")
            assert app.logged[-1] == "Players lose: C is down. K keeps going."
            assert app.sc.outcome["result"] == "lose"

        run_app(app, t)

    def test_leaving_counts_as_an_escape(self, make_char, tmp_path):
        chars = on_map(
            (make_char("A", initiative=5), 2, 4),
            (make_char("B", initiative=3), 7, 4),
            (make_char("C", initiative=1), 2, 6),
        )
        objs = [{"type": "escape", "side": "players", "count": 1, "text": "one of them got away"}]
        app = self.app(chars, tmp_path, objs, init=(1, 1, 1))

        async def t(app, pilot):
            assert "1 of 1 out" not in app.sub_title and "0 of 1 out" in app.sub_title
            assert app.leave("C") is None
            await until(pilot, lambda: app.over, what="the escape")
            assert app.logged[-1] == "Players win: one of them got away. K keeps going."
            assert app.sc.fled == ["C"] and "1 of 1 out" in app.sub_title

        run_app(app, t)

    def test_a_round_wave_arrives_placed_with_its_message(self, make_char, tmp_path):
        chars = on_map((make_char("A", initiative=5), 2, 4), (make_char("B", initiative=1), 7, 4))
        waves = [
            {
                "when": {"round": 2},
                "message": "A guard dog slips in at the door.",
                "fighters": [
                    {"creature": "guard_dog", "at": [4, 8], "side": "dogs"},
                    {"creature": "guard_dog", "at": [4, 8], "side": "dogs", "auto": False, "lethality": "dead"},
                ],
            }
        ]
        app = self.app(chars, tmp_path, [{"type": "survive", "side": "players", "rounds": 8}], waves, init=(1, 1, 1, 1))

        async def t(app, pilot):
            assert "Round 1 · survive to round 8" in app.sub_title
            await self.wait(app, pilot)  # A
            assert not any(c["name"] == "Guard dog 1" for c in app.chars)
            await self.wait(app, pilot)  # B: the order wraps
            await until(pilot, lambda: any(c["name"] == "Guard dog 2" for c in app.chars), what="the wave")
            dog, dog2 = app.by_name("Guard dog 1"), app.by_name("Guard dog 2")
            assert R.position(dog) == (4, 8)
            assert R.cell_dist(R.position(dog2), (4, 8)) == 1  # its cell was taken: the nearest free one
            assert app.sides[R.fid(dog)] == app.sides[R.fid(dog2)] == "dogs"
            assert R.fid(dog) in app.auto and R.fid(dog2) not in app.auto
            assert app.lethal == {R.fid(dog2): "dead"}
            assert "[A guard dog slips in at the door.]" in app.logged
            assert "A guard dog slips in at the door." in [m for m, _ in app.notes]
            assert app.summaries[-1] == "[A guard dog slips in at the door.]"  # s copies it
            assert app.sc.waves_done == [0] and app.round_no == 2
            assert "Round 2 · survive to round 8" in app.sub_title
            assert app.actor["name"] == "A" and set(app.order) == {"A", "B", R.fid(dog), R.fid(dog2)}
            assert not any(isinstance(s, FD.Placement) for s in app.screen_stack)
            scenario = app.session.state.scenario
            assert scenario["round"] == 2 and scenario["waves_done"] == [0]
            assert state_of(tmp_path / "fight", R.fid(dog))["position"] == [4, 8]

        run_app(app, t)

    def test_a_repeating_wave_comes_again(self, make_char, tmp_path):
        chars = on_map((make_char("A", initiative=5), 2, 4), (make_char("B", initiative=1), 7, 4))
        waves = [
            {
                "when": {"round": 2},
                "message": "A thug walks in.",
                "times": 2,
                "every": 1,
                "fighters": [{"creature": "guard_dog", "at": [4, 8], "side": "dogs", "auto": False}],
            }
        ]
        app = self.app(chars, tmp_path, [{"type": "survive", "side": "players", "rounds": 8}], waves, init=(1, 1, 1, 1))

        async def t(app, pilot):
            for _ in range(2):  # round 1: A, B
                await self.wait(app, pilot)
            await until(pilot, lambda: any(c["name"] == "Guard dog 1" for c in app.chars), what="the first")
            assert app.sc.repeats == {0: [1, 3]} and app.sc.waves_done == []
            for _ in range(3):  # round 2: A, B, the dog
                await self.wait(app, pilot)
            await until(pilot, lambda: any(c["name"] == "Guard dog 2" for c in app.chars), what="the second")
            assert app.round_no == 3 and app.sc.waves_done == [0] and app.sc.repeats == {}
            assert app.logged.count("[A thug walks in.]") == 2
            assert app.session.state.scenario["waves_done"] == [0]

        run_app(app, t)

    def test_an_entered_wave_arrives_once(self, make_char, tmp_path):
        chars = on_map((make_char("A", initiative=5), 2, 4), (make_char("B", initiative=1), 7, 7))
        waves = [
            {
                "when": {"entered": [3, 1, 5, 3], "side": "players"},
                "message": "Two dogs hear the noise.",
                "fighters": [{"creature": "guard_dog", "zone": [6, 1, 8, 2], "side": "dogs", "auto": False}],
            }
        ]
        app = self.app(chars, tmp_path, [{"type": "last_side", "side": "players"}], waves, init=(1, 1, 1))

        async def t(app, pilot):
            await choose(app, pilot, "wait")
            app.dest = (3, 3)
            app.action_act()  # A moves into the zone and waits
            await settled(pilot)
            await until(pilot, lambda: any(c["name"] == "Guard dog 1" for c in app.chars), what="the wave")
            assert R.position(app.by_name("A")) == (3, 3)
            assert F.in_zone(R.position(app.by_name("Guard dog 1")), (6, 1, 8, 2))
            assert "Guard dog 1" not in app.auto  # nobody plays themselves while the test plays every turn
            assert app.logged.count("[Two dogs hear the noise.]") == 1
            while app.actor["name"] != "A":
                await self.wait(app, pilot)
            await self.wait(app, pilot)  # A ends another turn in the zone: no second wave
            assert [c["name"] for c in app.chars].count("Guard dog 1") == 1
            assert not any(c["name"] == "Guard dog 2" for c in app.chars)

        run_app(app, t)

    def test_no_objectives_without_a_scenario(self, make_char, tmp_path):
        chars = on_map((make_char("A", initiative=5), 2, 4), (make_char("B", initiative=1), 7, 4))
        app = RecordingApp(chars, "", None, creature_dir=tmp_path / "fight")
        app.dice = ScriptedDice({"initiative:A": 1, "initiative:B": 1})

        async def t(app, pilot):
            await self.wait(app, pilot)
            await self.wait(app, pilot)
            assert app.round_no == 2 and "Round" not in app.sub_title
            assert not any("Round" in line for line in app.logged)
            saved = F.load_settings(tmp_path / "fight")
            assert saved["objectives"] is None and saved["scenario_state"] is None

        run_app(app, t)


def scenario_entries_app(tmp_path, **kw):
    """A ScenarioApp on a folder with a good scenario and a broken one, the sheets of tmp_path/fighters."""
    folder = tmp_path / "sc"
    scenario_file(folder, "a_dogs.json")
    scenario_file(folder, "b_broken.json", objects=[{"name": "laser", "at": [6, 6]}])
    return scenario_app(F.scenario_entries(folder), F.sheet_options(tmp_path / "fighters"), folder=folder, **kw)


@pytest.fixture
def roster(tmp_path):
    """Three sheets in tmp_path/fighters (the slot screen's options)."""
    folder = tmp_path / "fighters"
    folder.mkdir()
    for n in ("Ann", "Bob", "Cid"):
        data = sheet(n)
        (folder / f"{n.lower()}.json").write_text(json.dumps(data), encoding="utf-8")
    return folder


class TestScenarioApp:
    def run(self, app, test):
        async def go():
            async with app.run_test(size=(160, 50)) as pilot:  # the harness: ScenarioRun
                await start(app, pilot)
                await test(app, pilot)

        asyncio.run(go())
        return app.return_value

    def test_pick_and_fill(self, tmp_path, roster):
        app = scenario_entries_app(tmp_path)

        async def t(app, pilot):
            screen = app.screen
            assert isinstance(screen, FSC.ScenarioPick)
            ol = screen.query_one("#scnlist", OptionList)
            assert ol.highlighted == 0
            await until(pilot, lambda: screen.query_one("#scnmap").border_title == "Night Alley  32×12")
            assert "Guard dog 3" in screen.shown.plain and "First in" in screen.shown.plain
            assert str(ol.get_option_at_index(1).prompt) == "b_broken.json\nunusable"
            ol.highlighted = 1
            await settled(pilot)
            assert "can't use this scenario" in screen.shown.plain
            assert screen.query_one("#scnmap").border_title == ""
            await press(pilot, "enter")
            assert screen.message == "can't use b_broken.json: objects: unknown object 'laser'"
            assert app.screen is screen
            ol.highlighted = 0
            await press(pilot, "enter")
            slots = app.screen
            assert isinstance(slots, FSC.Slots)
            first, second = slots.query_one("#slot0", Select), slots.query_one("#slot1", Select)
            await press(pilot, "enter")
            assert slots.message == "fill every slot first: First in, Second in"
            assert isinstance(app.screen, FSC.Slots)
            first.value = str((roster / "ann.json").resolve())
            await settled(pilot)
            second.value = str((roster / "ann.json").resolve())  # Ann is in the first slot already
            await until(pilot, lambda: slots.message == "Ann is already in the scene")
            await until(pilot, lambda: second.value == K.BLANK)
            second.value = str((roster / "bob.json").resolve())
            await settled(pilot)
            await press(pilot, "enter")

        result = self.run(app, t)
        assert result == (
            str((tmp_path / "sc" / "a_dogs.json").resolve()),
            [str((roster / f"{n}.json").resolve()) for n in ("ann", "bob")],
        )

    def test_esc_goes_back_to_the_picker(self, tmp_path, roster):
        app = scenario_entries_app(tmp_path)

        async def t(app, pilot):
            await press(pilot, "enter")
            assert isinstance(app.screen, FSC.Slots)
            await press(pilot, "escape")
            assert isinstance(app.screen, FSC.ScenarioPick)
            await press(pilot, "escape")

        assert self.run(app, t) is None

    def test_a_name_a_preset_brings(self, tmp_path, roster):
        sc = R.load_scenario(
            scenario_file(
                tmp_path / "sc",
                fighters=[{"sheet": str(roster / "ann.json"), "at": [29, 4]}, {"creature": "guard_dog", "at": [28, 5]}],
            )
        )
        app = scenario_app(fighters=F.sheet_options(roster), scenario=sc, given=[str(roster / "bob.json")])

        async def t(app, pilot):
            slots = app.screen
            assert isinstance(slots, FSC.Slots)
            assert slots.query_one("#slot0", Select).value == str((roster / "bob.json").resolve())  # given
            second = slots.query_one("#slot1", Select)
            second.value = str((roster / "ann.json").resolve())
            await until(pilot, lambda: slots.message == "Ann is already in the scene")
            await until(pilot, lambda: second.value == K.BLANK)
            await press(pilot, "escape")  # with --scenario, Esc quits

        assert self.run(app, t) is None

    def test_quitting_writes_nothing(self, tmp_path, roster, _fight):
        app = scenario_entries_app(tmp_path)
        before = sorted(p.name for p in tmp_path.rglob("*"))

        async def t(app, pilot):
            await press(pilot, "enter")
            app.screen.query_one("#slot0", Select).value = str((roster / "ann.json").resolve())
            await settled(pilot)
            await pilot.press("ctrl+q")

        assert self.run(app, t) is None
        assert sorted(p.name for p in tmp_path.rglob("*")) == before
        assert not (_fight.folder / R.STATE).exists()

    def shipped(self, **kw):
        """The picker on the shipped scenarios, the shipped sheets in its slots' lists."""
        return scenario_app(
            F.scenario_entries(R.SCENARIOS_PATH), F.sheet_options(F.FIGHTERS_PATH), folder=R.SCENARIOS_PATH, **kw
        )

    def run_at(self, app, size, test):
        async def go():
            async with app.run_test(size=size) as pilot:
                await start(app, pilot)
                await test(app, pilot)

        asyncio.run(go())
        return app.return_value

    async def wolves(self, app, pilot):
        """Highlight Wolves in the Park in the picker; its panes drawn."""
        screen = app.screen
        ol = screen.query_one("#scnlist", OptionList)
        ol.highlighted = next(
            i for i in range(ol.option_count) if str(ol.get_option_at_index(i).prompt).startswith("Wolves in the Park")
        )
        await until(pilot, lambda: screen.query_one("#scnmap").border_title == "City Park  40×24")
        await settled(pilot)
        return screen

    def test_the_frame(self, tmp_path, roster):
        async def t(app, pilot):
            screen = app.screen
            assert app.title == "Brawl" and screen.sub_title() == "pick a scenario"
            assert {type(c) for c in K.walk(screen.view())} >= {K.Header, K.Footer}
            assert harness_footer_keys(app) == {"enter", "escape", "ctrl+q", "question_mark"}
            assert screen.query_one("#scnlist").border_title == "Scenarios (s)"
            assert screen.query_one("#scnbrief").border_title == "Briefing (b)"
            await press(pilot, "enter")
            slots = app.screen
            assert slots.sub_title() == "Dogs in the Alley: fill the slots"
            assert harness_footer_keys(app) == {"enter", "escape", "ctrl+q", "question_mark"}
            assert slots.query_one("#slotlist").border_title == "Slots"
            assert slots.query_one("#slotcard").border_title == "Fighter"
            assert not slots.query(F.Button)
            await press(pilot, "question_mark")
            assert isinstance(app.screen, KeysPresenter)
            assert [g for g, _ in app.screen.groups] == ["Slots", "General"]
            assert ("⏎", "Start the fight") in app.screen.groups[0][1]
            assert ("?", "Keys") in app.screen.groups[1][1]
            await press(pilot, "escape")
            assert app.screen is slots

        self.run(scenario_entries_app(tmp_path), t)

    def test_the_list_fills_its_pane(self):
        async def t(app, pilot):
            screen = app.screen
            ol = screen.query_one("#scnlist", OptionList)
            assert ol.option_count == 8
            assert str(ol.get_option_at_index(7).prompt) == "Wolves in the Park\npack · 3 slots"

        self.run_at(self.shipped(), (160, 45), t)

    def test_what_the_picker_shows(self):
        async def t(app, pilot):
            screen = await self.wolves(app, pilot)
            assert screen.full and screen.focused == "scnlist"  # full size at 160x45, and the list keeps the keys
            assert not isinstance(screen.query_one("#scnmap")._comp(), K.Map)  # a text: it can't take the focus
            assert app.focused == "scnlist"
            text = screen.shown.plain
            for words in (
                "A pack came down from the hills",
                "Goals",
                "players  survive 8 rounds",
                "pack     be the last side standing",
                "when players enter 2,14 to 15,22: Wolf ×2 (pack)",
                "pack  Wolf Alpha 1, Wolf 1, Wolf 2, Wolf 3  AI",
                "Lead",
                "Second",
                "Third",
            ):
                assert words in text
            brief = screen.query_one("#scnbrieftext", F.Static)
            assert brief.content is screen.shown
            # the slots' zone lit in the players' colour: the map's zone cells differ from the plain drawing
            sc = screen.current["scenario"]
            lit, _ = F.scenario_map(sc, screen.grid, 80, 24, lit=sc["slots"], tileset=app.tileset)
            plain, _ = F.scenario_map(sc, screen.grid, 80, 24, tileset=app.tileset)
            assert lit.plain == plain.plain and lit.spans != plain.spans

        self.run_at(self.shipped(), (160, 45), t)

    def test_a_small_terminal(self):
        async def t(app, pilot):
            screen = await self.wolves(app, pilot)
            for wid in ("#scnlist", "#scnmap", "#scnbrief"):
                assert screen.query_one(wid) is not None, wid
            assert not screen.full  # the overview

        self.run_at(self.shipped(), (80, 24), t)

    def test_who_was_picked(self):
        async def t(app, pilot):
            await self.wolves(app, pilot)
            await press(pilot, "enter")
            slots = app.screen
            assert isinstance(slots, FSC.Slots)
            card = slots.query_one("#slotcardtext", F.Static)
            assert str(card.content) == "(choose a sheet)"
            slots.query_one("#slot0", Select).value = str((F.FIGHTERS_PATH / "aida_grassi.json").resolve())
            await until(pilot, lambda: str(card.content).startswith("Aida Grassi"))
            shown = str(card.content).replace(F.NBSP, " ")
            assert "average · dodger" in shown and "STR 4  AGI 5  END 6  TEC 3  WIT 7  NRV 5" in shown
            assert slots.slot == 0
            slots.query_one("#slot1", Select).focus()
            await until(pilot, lambda: slots.slot == 1)
            assert str(card.content) == "(choose a sheet)"
            assert slots.map_args()["lit"] == [slots.sc["slots"][1]]
            await press(pilot, "enter")  # Enter starts, not opens the list
            assert slots.message == "fill every slot first: Second, Third"
            assert isinstance(app.screen, FSC.Slots)

        self.run_at(self.shipped(), (160, 45), t)

    def test_enter_picks_in_an_open_list(self, tmp_path, roster):
        async def t(app, pilot):
            await press(pilot, "enter")
            slots = app.screen
            first = slots.query_one("#slot0", Select)
            first.focus()
            await press(pilot, "space")
            assert first.expanded
            await press(pilot, "down", "enter")  # the list's first sheet
            await until(pilot, lambda: first.value != K.BLANK)
            assert not first.expanded and slots.message == ""

        self.run(scenario_entries_app(tmp_path), t)

    def test_chosen_sheets_on_the_map(self, tmp_path, roster):
        sc = R.load_scenario(
            scenario_file(
                tmp_path / "sc",
                slots=[
                    {"label": "First in", "side": "players", "at": [2, 4]},
                    {"label": "Second in", "side": "players", "at": [2, 5]},
                ],
            )
        )
        app = scenario_app(fighters=F.sheet_options(roster), scenario=sc, given=[str(roster / "bob.json")])

        async def t(app, pilot):
            slots = app.screen
            names = [s["name"] for s in slots.map_args()["stubs"]]
            assert names[-2:] == ["Bob", "Second in"]

        assert self.run(app, t) is None

    def test_screens_have_help_groups(self):
        assert FSC.ScenarioPick.HELP_GROUP == "Scenario pick" and FSC.Slots.HELP_GROUP == "Slots"


# =========================================================================== consumables (consumable-objects)

BANDAGE = {"name": "bandage", "tags": ["light", "consumable"], "uses": 2, "use": {"remove": ["bleeding"]}}
MOONSHINE = {
    "name": "moonshine",
    "tags": ["light", "throwable", "breakable", "consumable"],
    "use": {"stamina": 6, "gives": [{"cond": "poisoned", "check": {"stat": "END", "dc": 9}}]},
}


def detail_text(app) -> str:
    return str(app.query_one("#detail", Static).content)


class TestConsumables:
    """fight-screen, "Consumables on the fight screen": the uses left beside a held consumable, and its details."""

    def test_a_bandage_in_hand(self, make_char):
        chars = [make_char("A", initiative=5, current={"holding": BANDAGE}), make_char("B", initiative=1)]

        async def t(app, pilot):
            await choose(app, pilot, "use_item")
            assert any("holding bandage ×2" in line for line in roster_of(app)["A"])
            await until(pilot, lambda: "ends bleeding" in detail_text(app))
            assert "2 uses left" in detail_text(app)

        drive(chars, t, init=(5, 5), rng=ScriptedDice())

    def test_moonshines_details(self, make_char):
        chars = [make_char("A", initiative=5, current={"holding": MOONSHINE}), make_char("B", initiative=1)]

        async def t(app, pilot):
            await choose(app, pilot, "use_item")
            await until(pilot, lambda: "6 stamina" in detail_text(app))
            assert "poisons, END 9 avoids" in detail_text(app)
            assert any(line.endswith("holding moonshine") for line in roster_of(app)["A"])

        drive(chars, t, init=(5, 5), rng=ScriptedDice())

    def test_the_last_one(self, make_char):
        chars = [make_char("A", initiative=5, current={"holding": BANDAGE}), make_char("B", initiative=1)]

        async def t(app, pilot):
            await choose(app, pilot, "use_item")
            app.action_act()
            await until(pilot, lambda: app.actor["name"] == "B")
            line = " ".join(roster_of(app)["A"])
            assert "holding bandage" in line and "×" not in line
            await choose(app, pilot, "wait")
            app.action_act()
            await until(pilot, lambda: app.actor["name"] == "A")
            await choose(app, pilot, "use_item")
            app.action_act()
            await until(pilot, lambda: app.actor["name"] == "B")
            assert R.st(app.by_name("A"))["holding"] is None
            assert not any("holding" in line for line in roster_of(app)["A"])

        drive(chars, t, init=(5, 5), rng=ScriptedDice())


# =========================================================================== the pack (character-inventory)

BAT = {"name": "baseball bat", "tags": ["swingable"], "requires": {"STR": 4}}
KNIFE = {"name": "kitchen knife", "tags": ["sharp", "swingable"]}


def last_command(app) -> dict:
    """The command of the fight log's last `act` entry."""
    lines = (app.session.folder / "fight.commands").read_text(encoding="utf-8").splitlines()
    return next(e["command"] for e in map(json.loads, reversed(lines)) if e.get("op") == "act")


class TestPack:
    """fight-screen, "The pack on the fight screen": the pack and its load on the fighter's line, the item picker."""

    def chars(self, make_char):
        packed = {"holding": BAT, "pack": [BANDAGE, KNIFE]}
        return [make_char("A", initiative=5, stats={"STR": 4}, current=packed), make_char("B", initiative=1)]

    def test_supplies_on_the_line(self, make_char):
        async def t(app, pilot):
            await choose(app, pilot, "wait")
            line = " ".join(roster_of(app)["A"])
            assert "holding baseball bat" in line and "pack: bandage ×2, kitchen knife · 3/10" in line

        drive(self.chars(make_char), t, init=(5, 5), rng=ScriptedDice())

    def test_choosing_what_to_draw(self, make_char):
        async def t(app, pilot):
            await choose(app, pilot, "draw")
            sel = app.query_one("#pool", F.Selector)
            await until(pilot, lambda: sel.display and [i for i, _ in sel.items] == ["i0", "i1"])
            assert sel.title == "Item"
            app.part("pool").set_items(sel.items, "i1")  # the selector's part: the widget is drawn from it
            app.action_act()
            await until(pilot, lambda: app.actor["name"] == "B")
            assert last_command(app)["item"] == 1
            a = app.by_name("A")
            assert R.st(a)["holding"]["name"] == "kitchen knife"
            assert [o["name"] for o in R.pack_of(a)] == ["bandage", "baseball bat"]
            assert any("holding kitchen knife" in line for line in roster_of(app)["A"])

        drive(self.chars(make_char), t, init=(5, 5), rng=ScriptedDice())

    def test_an_item_without_a_use_is_dimmed(self, make_char):
        async def t(app, pilot):
            await choose(app, pilot, "use_packed")
            sel = app.query_one("#pool", F.Selector)
            await until(pilot, lambda: sel.display and len(sel.items) == 2)
            styles = {i: str(label.style) for i, label in sel.items}
            assert styles["i1"] == "dim" and styles["i0"] != "dim"

        drive(self.chars(make_char), t, init=(5, 5), rng=ScriptedDice())


# =========================================================================== worn gear (worn-equipment)

HELMET = {
    "name": "motorcycle helmet",
    "tags": ["light", "equipment"],
    "weight": 2,
    "wear": {"slot": "head", "mods": {"defense": {"strike": 1}}},
}
JACKET = {
    "name": "leather jacket",
    "tags": ["equipment"],
    "weight": 3,
    "wear": {"slot": "body", "resistant": ["blunt"]},
}
KNUCKLES = {
    "name": "brass knuckles",
    "tags": ["light", "equipment"],
    "weight": 1,
    "wear": {"slot": "hands", "mods": {"attack": {"strike": 1}}},
}


class TestWorn:
    """fight-screen, "Gear on the fight screen": what is worn on the fighter's line, the pieces in the odds."""

    def test_dressed_on_the_line(self, make_char):
        chars = [make_char("A", initiative=5, current={"worn": [HELMET, JACKET]}), make_char("B", initiative=1)]

        async def t(app, pilot):
            await choose(app, pilot, "wait")
            assert any("wearing: motorcycle helmet, leather jacket" in line for line in roster_of(app)["A"])

        drive(chars, t, init=(5, 5), rng=ScriptedDice())

    def test_knuckles_in_the_odds(self, make_char):
        chars = [make_char("A", initiative=5, current={"worn": [KNUCKLES]}), make_char("B", initiative=1)]

        async def t(app, pilot):
            await choose(app, pilot, "jab")
            await until(pilot, lambda: "brass knuckles +1" in str(app.query_one("#detail", Static).content))

        drive(chars, t, init=(5, 5), rng=ScriptedDice())

    def test_putting_on_from_the_pack(self, make_char):
        packed = {"pack": [{"name": "brick", "tags": []}, HELMET], "worn": [{**HELMET, "name": "gas mask"}]}
        chars = [make_char("A", initiative=5, current=packed), make_char("B", initiative=1)]

        async def t(app, pilot):
            await choose(app, pilot, "wear")
            sel = app.query_one("#pool", F.Selector)
            await until(pilot, lambda: sel.display and [i for i, _ in sel.items] == ["i1"])
            assert str(dict(sel.items)["i1"].style) == "dim"  # the head is taken
            await choose(app, pilot, "take_off")
            await until(pilot, lambda: [i for i, _ in sel.items] == ["i0"])
            sel.set_items(sel.items, "i0")
            app.action_act()
            await until(pilot, lambda: app.actor["name"] == "B")
            assert last_command(app)["item"] == 0
            assert [o["name"] for o in R.pack_of(app.by_name("A"))] == ["brick", "motorcycle helmet", "gas mask"]

        drive(chars, t, init=(5, 5), rng=ScriptedDice())
