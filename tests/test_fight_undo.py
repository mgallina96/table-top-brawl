"""Taking a turn back on the fight screen (fight-screen, "Taking a turn back", "Undo and the logs", "Undo and
auto-play"; scenarios, "Rounds"): `u` and `ctrl+z`, what the screen shows afterwards, `log.txt`, `narration.txt` and the
strip, a resume after an undo. Synthetic fighters (`make_char`), scripted dice, the app on the fight in `tmp_path`."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest
from conftest import Dice, ScriptedDice, common, initiative, state_of
from widget_kinds import Button, OptionList
from fight_harness import HarnessFight, RecordingFight, fight_app, ManualTimers, press, settled, start, until

from fights.present.fight import log as PF_LOG
from fights.present.fight import setup as PF_SETUP
from fights import fight as F
from fights.engine import resolve as R
from fights.engine.steps.migrate import migrate_action


JAB = {"attack": 9, "defense": 5, "damage": 3}  # a hit for 3
SIDES = {"A": "players", "B": "dogs", "C": "players"}


class App(HarnessFight):
    """The fight that keeps what it logged and notified."""

    def __init__(self, *args, **kw):
        self.logged: list[str] = []
        self.notes: list[tuple[str, str]] = []
        super().__init__(*args, **kw)

    def log_line(self, text, style=""):
        self.logged.append(text)
        super().log_line(text, style)

    def notify(self, message, severity="information", timeout=None):
        self.notes.append((message, severity))
        super().notify(message, severity, timeout)


def place(*placements):
    """(char, x, y) triples placed on the arena and saved."""
    done = []
    for c, x, y in placements:
        R.place_scene(c, (x, y), done)
        done.append(c)
    for c in done:
        c.session.save()
    return [c for c, _, _ in placements]


def make_app(chars, tmp_path, *, init=(1, 1), dice=None, log=False, **kw) -> App:
    """An app on the fight in tmp_path/fight, initiative scripted (A first), `dice` for the rest."""
    log_path = tmp_path / "fight" / PF_SETUP.LOG_FILE if log else None
    app = App(chars, "", None, log_path, **kw)
    app.dice = initiative(chars, init, **({"otherwise": dice} if dice is not None else {}))
    return app


def run(app: App, test, size=(180, 60)) -> App:
    async def go():
        async with app.run_test(size=size) as pilot:
            await start(app, pilot)
            await test(app, pilot)

    asyncio.run(go())
    return app


async def choose(app, pilot, action="wait", target=None, dice=None):
    """`action` on `target` (an id or name) selected, with `dice` scripted when given."""
    if dice is not None:
        app.dice = ScriptedDice(dice)
    if target is not None:
        app.actions.set_target(target)
        await settled(pilot)
    ol = app.query_one("#actions", OptionList)
    if action not in [ol.get_option_at_index(i).id for i in range(ol.option_count)]:
        app.show_blocked = True
        app.actions.rebuild_actions()
        await settled(pilot)
    ol.highlighted = ol.get_option_index(action)
    await settled(pilot)


async def play(app, pilot, action="wait", target=None, dice=None):
    """The actor acts: `action` on `target` (an id or name), with `dice` scripted when given; the turn is over."""
    await choose(app, pilot, action, target, dice)
    turn = app.turn_no
    app.do_action(dry=False)  # (x would leave the big map)
    await until(pilot, lambda: app.turn_no > turn or app.over, what="the turn to be played")
    await settled(pilot)


def hp(app, name) -> int:
    return R.st(app.by_name(name))["hp"]


def entries(app) -> list[dict]:
    return app.session.entries


@pytest.fixture
def duo(make_char):
    a, b = make_char("A", initiative=5), make_char("B", initiative=1)
    place((a, 2, 4), (b, 3, 4))
    a.session.set_range(a, b, "striking")
    return [a, b]


class TestTheKey:
    def test_u_takes_a_jab_back(self, duo, tmp_path):
        async def t(app, pilot):
            await play(app, pilot, "jab", "B", JAB)
            hit = hp(app, "B")
            assert hit < 20 and app.actor["name"] == "B" and app.turn_no == 2
            await press(pilot, "u")
            assert hp(app, "B") == 20 and app.actor["name"] == "A" and app.turn_no == 1 and not app.over
            assert app.logged[-1] == "# Undone: back to the start of turn 1 (A's turn)"
            assert ("Undone: back to the start of turn 1 (A's turn)", "information") in app.notes
            assert app.summaries == [] and app.dest is None
            assert app.session.entries[-1]["op"] == "turn" and app.session.entries[-1]["begin"] is True
            assert state_of(app.session.folder)["turns"]["no"] == 1
            # the turn played again rolls new dice
            await play(app, pilot, "jab", "B", {"attack": 9, "defense": 5, "damage": 1})
            assert hit < hp(app, "B") < 20

        run(make_app(duo, tmp_path), t)

    def test_ctrl_z_does_the_same(self, duo, tmp_path):
        async def t(app, pilot):
            await play(app, pilot, "jab", "B", JAB)
            await press(pilot, "ctrl+z")
            assert hp(app, "B") == 20 and app.actor["name"] == "A" and app.turn_no == 1

        run(make_app(duo, tmp_path), t)

    def test_down_to_the_first_turn_and_no_further(self, duo, tmp_path):
        async def t(app, pilot):
            await play(app, pilot, "jab", "B", JAB)  # turn 1
            await play(app, pilot, "wait")  # turn 2 (B)
            await play(app, pilot, "jab", "B", JAB)  # turn 3
            assert app.turn_no == 4 and hp(app, "B") < 20
            for want in (3, 2, 1):
                await press(pilot, "u")
                assert app.turn_no == want
            assert hp(app, "B") == 20 and app.actor["name"] == "A"
            before = list(entries(app)), app.session.state
            await press(pilot, "u")
            assert ("Nothing to undo", "warning") in app.notes
            assert (list(entries(app)), app.session.state) == before and app.turn_no == 1

        run(make_app(duo, tmp_path), t)

    def test_a_dry_run_is_never_what_is_taken_back(self, duo, tmp_path):
        async def t(app, pilot):
            await play(app, pilot, "jab", "B", JAB)  # turn 1
            n = len(entries(app))
            await choose(app, pilot, "jab", "A", JAB)  # B's turn
            app.action_dry_run()
            await settled(pilot)
            assert len(entries(app)) == n  # a dry run leaves no entry
            await press(pilot, "u")
            assert app.turn_no == 1 and hp(app, "B") == 20 and app.actor["name"] == "A"

        run(make_app(duo, tmp_path), t)

    def test_refused_while_the_ai_thinks(self, duo, tmp_path):
        async def t(app, pilot):
            await play(app, pilot, "jab", "B", JAB)
            before = list(entries(app))
            app.thinking = True
            hit = hp(app, "B")
            await press(pilot, "u")
            app.thinking = False
            assert ("The AI is still thinking", "warning") in app.notes
            assert entries(app) == before and hp(app, "B") == hit

        run(make_app(duo, tmp_path), t)

    def test_a_joiner_goes_with_the_turn(self, make_char, duo, tmp_path):
        extra = make_char("C", initiative=3)

        async def t(app, pilot):
            await play(app, pilot, "wait")  # turn 1: A
            assert app.join(extra["_path"], reset=True) is None  # B's turn 2: C joins
            await settled(pilot)
            assert "C" in {c["name"] for c in app.chars} and len(app.order) == 3
            await play(app, pilot, "wait")  # B acts
            await press(pilot, "u")  # back to the start of turn 2: C had not joined
            assert app.turn_no == 2 and "C" not in {c["name"] for c in app.chars} and len(app.order) == 2
            assert app.actor["name"] == "B"

        run(make_app(duo, tmp_path, init=(1, 1, 1)), t)  # C's roll is the third


class TestRoundsAndWaves:
    OBJECTIVES = [{"type": "survive", "side": "players", "rounds": 8}]

    def app(self, duo, tmp_path, waves=()):
        return make_app(
            duo,
            tmp_path,
            init=(1, 1, 1, 1) if waves else (1, 1),  # a wave's fighter rolls initiative too
            sides=dict(SIDES),
            objectives=self.OBJECTIVES,
            waves=list(waves),
            creature_dir=tmp_path / "fight",  # where a wave's creatures are spawned
        )

    def test_the_round_comes_back(self, duo, tmp_path):
        async def t(app, pilot):
            await play(app, pilot)  # A
            await play(app, pilot)  # B: the order wraps, round 2 begins with A up
            await until(pilot, lambda: app.round_no == 2 and app.actor["name"] == "A", what="round 2")
            assert "Round 2" in app.sub_title
            await press(pilot, "u")
            assert app.round_no == 1 and "Round 1" in app.sub_title and app.actor["name"] == "B"
            assert app.turn_no == 2 and not app.round_due
            assert app.session.state.scenario["round"] == 1

        run(self.app(duo, tmp_path), t)

    def test_a_wave_taken_back_and_arriving_again(self, duo, tmp_path):
        waves = [
            {
                "when": {"round": 2},
                "message": "A guard dog slips in at the door.",
                "fighters": [{"creature": "guard_dog", "at": [4, 8], "side": "dogs"}],
            }
        ]

        async def t(app, pilot):
            await play(app, pilot)
            await play(app, pilot)  # round 2 begins: the wave arrives
            await until(pilot, lambda: any(c["name"] == "Guard dog 1" for c in app.chars), what="the wave")
            assert app.sc.waves_done == [0] and len(app.order) == 3
            await press(pilot, "u")  # B's turn taken back: the start of turn 2, round 1
            assert not any(c["name"] == "Guard dog 1" for c in app.chars) and len(app.order) == 2
            assert app.sc.waves_done == [] and app.round_no == 1 and app.session.state.scenario["waves_done"] == []
            await play(app, pilot)  # B again: round 2 begins, the wave arrives again
            await until(pilot, lambda: any(c["name"] == "Guard dog 2" for c in app.chars), what="the wave again")
            assert app.sc.waves_done == [0] and app.round_no == 2

        app = self.app(duo, tmp_path, waves)
        run(app, t)

    def test_a_finished_fight_is_open_again(self, make_char, tmp_path):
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
        marco = make_char("Marco", initiative=9, actions=[finisher])
        dario = make_char("Dario", current={"hp": -9, "knockdowns": 1, "conditions": {"down": None, "wounded": None}})
        chars = place((marco, 2, 4), (dario, 3, 4))

        async def t(app, pilot):
            await play(app, pilot, "finisher", "Dario", {"damage": 6})
            assert app.over and app.query_one("#act", Button).disabled
            await press(pilot, "u")
            assert not app.over and app.actor["name"] == "Marco" and app.turn_no == 1
            assert not app.query_one("#act", Button).disabled and not app.query_one("#dry", Button).disabled

        run(make_app(chars, tmp_path, init=(5, 1)), t)


class TestTheLogs:
    def app(self, duo, tmp_path):
        return make_app(duo, tmp_path, log=True)

    def test_log_txt_keeps_its_lines_and_gains_the_marker(self, duo, tmp_path):
        async def t(app, pilot):
            await play(app, pilot, "jab", "B", JAB)
            before = (tmp_path / "fight" / PF_SETUP.LOG_FILE).read_text(encoding="utf-8")
            assert "[ACT]" in before
            await press(pilot, "u")

        app = run(self.app(duo, tmp_path), t)
        text = (tmp_path / "fight" / PF_SETUP.LOG_FILE).read_text(encoding="utf-8")
        assert "[ACT]" in text and text.rstrip().endswith("# Undone: back to the start of turn 1 (A's turn)")
        assert text.count("--- Turn 1: A's turn ---") == 1
        assert app.log_strip.narration.lines == []  # the held line went

    def test_the_held_round(self, duo, tmp_path):
        async def t(app, pilot):
            await play(app, pilot, "jab", "B", JAB)
            await play(app, pilot, "jab", "A", JAB)  # round 1 is over and written
            await play(app, pilot, "jab", "B", JAB)  # round 2: held
            assert len(app.log_strip.narration.lines) == 1
            path = tmp_path / "fight" / PF_LOG.NARRATION_FILE
            written = path.read_bytes()
            await press(pilot, "u")
            assert app.log_strip.narration.lines == [] and path.read_bytes() == written

        run(self.app(duo, tmp_path), t)

    def test_a_round_already_written(self, duo, tmp_path):
        path = tmp_path / "fight" / PF_LOG.NARRATION_FILE

        async def t(app, pilot):
            await play(app, pilot, "jab", "B", JAB)
            await play(app, pilot, "jab", "A", JAB)  # round 1 ends: its paragraph is written
            await until(pilot, lambda: app.round_no == 2, what="round 2")
            first, second = [e["text"] for e in entries(app) if e["op"] == "say"][:2]
            assert path.read_text(encoding="utf-8") == f"Round 1\n{first} {second}\n\n"
            await press(pilot, "u")  # B's jab taken back
            assert path.read_text(encoding="utf-8") == f"Round 1\n{first}\n\n"
            assert app.round_no == 1 and app.actor["name"] == "B"
            await play(app, pilot, "jab", "A", JAB)  # B again: round 2 begins, round 1's lines are written again
            await until(pilot, lambda: app.round_no == 2, what="round 2 again")
            again = [e["text"] for e in entries(app) if e["op"] == "say"][-1]
            assert path.read_text(encoding="utf-8") == f"Round 1\n{first}\n\nRound 1\n{again}\n\n"

        run(self.app(duo, tmp_path), t)

    def test_an_emptied_round(self, duo, tmp_path):
        path = tmp_path / "fight" / PF_LOG.NARRATION_FILE

        async def t(app, pilot):
            await play(app, pilot)  # A waits: no line
            await play(app, pilot, "jab", "A", JAB)  # B's jab: round 1's only line
            await until(pilot, lambda: app.round_no == 2, what="round 2")
            assert path.read_text(encoding="utf-8").startswith("Round 1\n")
            await press(pilot, "u")
            assert not path.exists() or "Round 1" not in path.read_text(encoding="utf-8")

        run(self.app(duo, tmp_path), t)

    def test_a_line_that_is_not_there_is_reported(self, duo, tmp_path):
        path = tmp_path / "fight" / PF_LOG.NARRATION_FILE

        async def t(app, pilot):
            await play(app, pilot, "jab", "B", JAB)
            await play(app, pilot, "jab", "A", JAB)
            await until(pilot, lambda: app.round_no == 2, what="round 2")
            path.write_text("Round 1\nsomething edited by hand\n\n", encoding="utf-8")
            await press(pilot, "u")
            assert path.read_text(encoding="utf-8") == "Round 1\nsomething edited by hand\n\n"
            assert any(line.startswith("# narration.txt: could not take back: ") for line in app.logged)

        run(self.app(duo, tmp_path), t)

    def test_the_strip_drops_the_summary_and_s_has_nothing(self, duo, tmp_path):
        async def t(app, pilot):
            await press(pilot, "m", "z")  # the big map and its strip, narrator lines only
            await play(app, pilot, "jab", "B", JAB)
            await until(pilot, lambda: len(app.strip_texts) == 1, what="the summary in the strip")
            line = app.strip_texts[0]
            await press(pilot, "u")
            assert line not in app.strip_texts and app.strip_texts == []
            assert app.summaries == []
            await press(pilot, "Y")
            assert ("No summary yet", "warning") in app.notes

        run(self.app(duo, tmp_path), t)


class TestAutoPlay:
    def test_an_ai_turn_taken_back_pauses_auto_play(self, duo, tmp_path, monkeypatch):
        app = make_app(duo, tmp_path, dice=Dice(3), auto={"A"})
        timers = ManualTimers(app, monkeypatch)

        async def t(app, pilot):
            await until(pilot, lambda: app.auto_timer is not None, what="A's pick scheduled")
            timers.advance(60)  # A plays
            await until(pilot, lambda: app.turn_no >= 2, what="A's turn played")
            await settled(pilot)
            await press(pilot, "u")
            assert app.actor["name"] == "A" and app.turn_no == 1
            assert app.auto_paused and app.auto == {"A"} and app.auto_timer is None
            assert any(line.startswith("Auto-play paused: undo: p resumes") for line in app.logged)
            n = len(entries(app))
            assert not any(t.live for t in timers.armed() if getattr(t.callback, "__name__", "") == "auto_fire")
            assert len(entries(app)) == n  # no turn was played on its own

        run(app, t)

    def test_nobody_on_the_ai_leaves_auto_play_alone(self, duo, tmp_path):
        async def t(app, pilot):
            await play(app, pilot, "jab", "B", JAB)
            await press(pilot, "u")
            assert not app.auto_paused and not any("Auto-play paused" in line for line in app.logged)

        run(make_app(duo, tmp_path), t)


class TestResume:
    def test_a_quit_after_an_undo_resumes_at_the_same_turn(self, duo, tmp_path):
        folder = tmp_path / "fight"

        async def first(app, pilot):
            await play(app, pilot, "jab", "B", JAB)
            await play(app, pilot, "jab", "A", JAB)
            await press(pilot, "u")
            assert app.actor["name"] == "B" and app.turn_no == 2

        one = run(make_app(duo, tmp_path), first)
        ops = [e["op"] for e in one.session.entries]
        assert ops[-1] == "turn" and one.session.entries[-1]["begin"] is True
        saved = state_of(folder)
        assert saved["turns"]["no"] == 2 and saved["turns"]["order"] == one.order

        async def again(app, pilot):
            assert app.actor["name"] == "B" and app.turn_no == 2 and app.round_no == 1
            assert app.order == one.order and not any("Rolling initiative" in line for line in app.logged)
            assert any(line.startswith("Order: ") for line in app.logged)
            await press(pilot, "u")  # the first undo of a resumed session replays the log
            assert app.actor["name"] == "A" and app.turn_no == 1 and hp(app, "B") == 20

        two = make_app(duo, tmp_path, init=())
        run(two, again)

    def test_a_fight_without_turns_rolls_as_before(self, duo, tmp_path):
        async def t(app, pilot):
            assert app.session.state.turns is not None
            assert any("Rolling initiative" in line for line in app.logged)

        run(make_app(duo, tmp_path), t)

    def test_the_saved_order_is_kept_and_nothing_is_rolled(self, duo, tmp_path):
        async def first(app, pilot):
            await play(app, pilot)

        one = run(make_app(duo, tmp_path), first)

        async def again(app, pilot):
            assert app.order == one.order and app.init_keys == one.init_keys and app.actor["name"] == "B"
            assert app.dice.asked == []

        run(make_app(duo, tmp_path, init=()), again)

    def test_an_actor_who_had_acted_is_followed_by_the_next(self, duo, tmp_path):
        async def first(app, pilot):
            await play(app, pilot)
            # the act is saved and the turn marked played: as if the app quit before the next turn began
            app.session.turn(at=0, no=1, begin=True)
            app.session.act(R.Command(actor=app.by_name("A"), action=common("wait"), others=()), ScriptedDice({}))

        one = run(make_app(duo, tmp_path), first)
        assert one.session.state.turns.acted

        async def again(app, pilot):
            assert app.actor["name"] == "B"

        run(make_app(duo, tmp_path, init=()), again)

    def test_reset_rolls_again(self, duo, tmp_path):
        async def first(app, pilot):
            await play(app, pilot)

        run(make_app(duo, tmp_path), first)
        duo[0].session.reset([R.fid(c) for c in duo])

        async def again(app, pilot):
            assert any("Rolling initiative" in line for line in app.logged)

        run(make_app(duo, tmp_path), again)
