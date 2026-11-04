"""Tournaments: the bracket (Bracket), a match (MatchFight) and the flow between them, from the fight-screen and
tournaments specs' scenarios.

The flow runs on the presenter harness (`loop_scripts.flow_scripted()`): every screen it shows is driven by the next
script of the test's list, so the loop (fight.tournament.play(), fight.main()) runs as it does for a player, with no
app. Two tests stay in Textual (`tui_fight`), what only Textual runs: the countdown under ManualTimers, and a match
quit and resumed through the Textual loop (TournamentApp, MatchApp)."""

from __future__ import annotations

import asyncio
import json
import sys

import pytest

from fights import fight as F
from fights.engine import resolve as R
from fights.engine import schema as S
from fights.engine import tournament as T
from fights.present import tournament as PT
from fights.present.fight.screens import Sides
from fights.ui.fight import tournament as FT
from fight_harness import press, settled, until
from loop_scripts import exited, flow_scripted

DUEL = "tournament_duel"
FOUR = [
    {"sheet": "fighters/aida_grassi.json"},
    {"sheet": "fighters/zoie_ross.json"},
    {"sheet": "fighters/pete_rammer.json"},
    {"sheet": "fighters/lola_corredor.json"},
]
SIZE = (160, 48)
# the fixtures' fighter ids (their sheets' stems; a creature's or a numbered copy's: the slug of its name)
ID = {
    "Aida Grassi": "aida_grassi",
    "Zoie Ross": "zoie_ross",
    "Pete Rammer": "pete_rammer",
    "Lola Corredor": "lola_corredor",
    "Luz Avalos": "luz_avalos",
    "Wolf": "wolf",
    "Wolf 2": "wolf_2",
}


@pytest.fixture(autouse=True)
def _no_countdown(monkeypatch):
    """The bracket's countdown before an all-AI match is 0 here (tests that look at it set their own)."""
    monkeypatch.setattr(PT, "COUNTDOWN", 0)


def scripted(monkeypatch, scripts: list) -> list:
    """Each screen of the tournament's flow runs on the harness, driven by the next script `async (app, pilot)`; a
    script that doesn't make its screen exit leaves it running until it does (an unattended match, the countdown)."""
    return flow_scripted(monkeypatch, scripts, SIZE)


def tui_scripted(monkeypatch, scripts: list) -> list:
    """Each App.run() of a bracket or a match runs headless in Textual, driven by the next script."""
    from tui import until as tui_until  # noqa: PLC0415

    seen = []

    def run(self, **_kw):
        script = scripts.pop(0)
        seen.append(self)

        async def go():
            async with self.run_test(size=SIZE) as pilot:
                await tui_until(pilot, lambda: self.ready or exited(self), what=f"{type(self).__name__}.ready")
                await script(self, pilot)
                await tui_until(pilot, lambda: exited(self), timeout=30, what=f"{type(self).__name__} to exit")

        asyncio.run(go())
        return self.return_value

    monkeypatch.setattr(FT.TournamentApp, "run", run)
    monkeypatch.setattr(FT.MatchApp, "run", run)
    return seen


def columns(app) -> list[str]:
    """The bracket's stage columns, as text."""
    return [app.harness.text(f"stage{i}") for i in range(len(PT.stage_columns(app.state, app.day)))]


def args_for(tmp_path, *extra: str):
    return F.parser().parse_args(
        [
            "--logs",
            str(tmp_path / "logs"),
            "--delay",
            "0",
            "--motion",
            "off",
            "--callouts",
            "off",
            "--auto-place",
            *extra,
        ]
    )


def new_state(tmp_path, participants, *, auto=(), round_limit=None, seed=7) -> T.TournamentState:
    rounds = [DUEL] * (len(participants).bit_length() - 1)
    data = {"name": "Screen Cup", "seed": seed, "participants": participants, "rounds": rounds}
    if round_limit:
        data["round_limit"] = round_limit
    path = tmp_path / "cup.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return T.TournamentState.start(tmp_path / "tour", T.load_tournament(path), auto=[ID.get(n, n) for n in auto])


async def nothing(app, pilot):
    """Let the app do what it does by itself."""


async def quit_app(app, pilot):
    await press(pilot, "ctrl+q")


async def resume_auto(app, pilot):
    """The bracket: `p` resumes auto-play (a tournament starts with it paused)."""
    await press(pilot, "p")


def fight_of(app):
    """A match's presenter: a Textual app's (`app.fight`), or the harness's presenter itself."""
    return app.fight if isinstance(app, F.FightApp) else app


def down(app, who: str) -> None:
    """`who` (a name or an id) goes down (0 HP, down): the other participant's objective is met at the next check."""
    c = next(c for c in fight_of(app).chars if who in (c["name"], R.fid(c)))
    R.st(c)["hp"] = 0
    R.st(c)["conditions"]["down"] = 1
    c.session.save()


def win_match(winner_index: int = 0):
    """A match script: the participant in slot `winner_index` wins (the other goes down), then Enter."""

    async def script(app, pilot):
        fight = fight_of(app)
        loser = fight.match.names[1 - winner_index]
        down(app, loser)
        fight.scenario_tick()
        if fight is not app:
            app.redrawn()
        await until(pilot, lambda: fight.over and fight.sc.outcome)
        await press(pilot, "enter")

    return script


# =========================================================================== the bracket


def test_start(monkeypatch, tmp_path):
    shown = {}

    async def look(app, pilot):
        texts = columns(app)
        shown["stages"] = texts
        shown["sub"] = app.sub_title
        shown["people"] = [
            app.query_one("#people").get_option_at_index(i).id for i in range(app.query_one("#people").option_count)
        ]
        await press(pilot, "ctrl+q")

    scripted(monkeypatch, [look])
    monkeypatch.setattr(sys, "argv", ["fight", "--tournament", "back_alley_cup", "--logs", str(tmp_path / "logs")])
    assert F.main() == 0
    folder = next((tmp_path / "logs").glob("*_tournament"))
    state = T.TournamentState.load(folder)
    first = state.match(0, 0)["slots"]
    assert len(shown["stages"]) == 2 and shown["stages"][0].startswith("Semifinal")
    assert shown["stages"][1] == "Final\n\n  drawn after the semifinal"  # the round still to draw
    assert all(n in shown["stages"][0] for m in state.stages[0]["matches"] for n in m["slots"])
    assert shown["sub"] == f"Next: {first[0]} vs {first[1]}  (Semifinal)"
    assert sorted(shown["people"]) == sorted(p["id"] for p in state.record["fighters"])  # the options' ids


def test_the_next_match_is_highlighted(tmp_path, monkeypatch):
    state = new_state(tmp_path, FOUR)
    styles = {}

    async def look(app, pilot):
        text = FT.bracket_text(app.state, 0)
        styles["reverse"] = [text.plain[s.start : s.end] for s in text.spans if "reverse" in str(s.style)]
        await press(pilot, "ctrl+q")

    scripted(monkeypatch, [look])
    assert FT.play(state, args_for(tmp_path)) == 0
    assert styles["reverse"] == ["  " + n for n in state.match(0, 0)["slots"]]


def test_after_a_match(tmp_path, monkeypatch):
    state = new_state(tmp_path, FOUR)
    after = {}

    async def play_it(app, pilot):
        await press(pilot, "enter")

    async def look(app, pilot):
        text = FT.bracket_text(app.state, 0)
        after["text"] = text.plain
        after["reverse"] = [text.plain[s.start : s.end] for s in text.spans if "reverse" in str(s.style)]
        await press(pilot, "ctrl+q")

    scripted(monkeypatch, [play_it, win_match(0), look])
    assert FT.play(state, args_for(tmp_path)) == 0
    first, second = state.match(0, 0), state.match(0, 1)
    assert first["winner"] == first["slots"][0]
    assert "✓ " + first["winner"] in after["text"]
    assert after["reverse"] == ["  " + n for n in second["slots"]]


# =========================================================================== a match


def test_the_sub_title_says_the_stage_and_the_match(tmp_path, monkeypatch):
    state = new_state(tmp_path, FOUR)
    seen = {}

    async def look(app, pilot):
        seen["sub"] = app.sub_title
        await press(pilot, "ctrl+q")

    scripted(monkeypatch, [lambda app, pilot: press(pilot, "enter"), look])
    FT.play(state, args_for(tmp_path))
    assert seen["sub"].startswith("Semifinal · Match 1 of 2  |  Scenario: Tournament Duel  |  Round 1")


def test_no_keeping_going(tmp_path, monkeypatch):
    state = new_state(tmp_path, FOUR[:2])
    seen = {}

    async def script(app, pilot):
        down(app, app.match.names[1])
        app.scenario_tick()
        await until(pilot, lambda: app.over and app.sc.outcome)
        before = len(app.harness.notifications)
        await press(pilot, "K")
        seen["notes"] = [n for n, _ in app.harness.notifications[before:]]
        seen["over"] = app.over and not app.sc.done
        await press(pilot, "enter")

    scripted(monkeypatch, [lambda app, pilot: press(pilot, "enter"), script, quit_bracket])
    FT.play(state, args_for(tmp_path))
    assert seen["notes"] == [PT.NO_KEEP_GOING] and PT.NO_KEEP_GOING == "A tournament match ends at its outcome"
    assert seen["over"]
    assert state.winner == state.match(0, 0)["slots"][0]
    log = (state.match_folder(0, 0) / F.LOG_FILE).read_text(encoding="utf-8")
    assert "Red win: everyone left standing is with them. Enter: back to the bracket." in log


async def quit_bracket(app, pilot):
    await press(pilot, "ctrl+q")


def test_the_referee_decides_a_match_at_its_round_limit(tmp_path, monkeypatch):
    state = new_state(tmp_path, FOUR[:2], auto=["Aida Grassi", "Zoie Ross"], round_limit=1)
    scripted(monkeypatch, [resume_auto, nothing, quit_bracket])
    FT.play(state, args_for(tmp_path))
    m = state.match(0, 0)
    assert m["how"] == "tiebreak" and m["text"].endswith("the referee calls it for them")
    assert state.winner == m["winner"]


# =========================================================================== unattended and control


def test_all_on_auto(tmp_path, monkeypatch):
    # a round limit keeps the unattended match short (it ends by its objective or the referee, by itself either way)
    state = new_state(tmp_path, FOUR[:2], auto=["Aida Grassi", "Zoie Ross"], round_limit=4)
    final = {}

    async def look(app, pilot):
        final["sub"] = app.sub_title
        final["paused"] = app.paused
        await press(pilot, "ctrl+q")

    apps = scripted(monkeypatch, [resume_auto, nothing, look])
    assert FT.play(state, args_for(tmp_path)) == 0
    assert [type(a).__name__ for a in apps] == ["Bracket", "MatchFight", "Bracket"]
    assert state.winner in ("Aida Grassi", "Zoie Ross")
    assert final["sub"] == f"{state.winner} wins the tournament"
    assert final["paused"] is False  # resumed in the first bracket, still so after the match


def test_a_tournament_starts_paused(tmp_path, monkeypatch):
    state = new_state(tmp_path, FOUR[:2], auto=["Aida Grassi", "Zoie Ross"])
    seen = {}

    async def look(app, pilot):
        seen["start"] = (app.paused, app.timer, str(app.query_one("#brmsg").render()))
        seen["still"] = not exited(app)  # and with no timer armed, nothing can start it
        await press(pilot, "p")
        seen["resumed"] = (app.paused, app.timer is not None)
        await press(pilot, "p")
        seen["again"] = (app.paused, app.timer)
        await press(pilot, "ctrl+q")

    scripted(monkeypatch, [look])
    monkeypatch.setattr(PT, "COUNTDOWN", 5)
    FT.play(state, args_for(tmp_path))
    assert seen["start"] == (True, None, "Auto-play paused: Enter plays the next match, p resumes")
    assert seen["still"] and seen["resumed"] == (False, True) and seen["again"] == (True, None)


def test_a_panel_key_pauses_the_countdown(tmp_path, monkeypatch):
    """The panel keys (b, s) are keys like any other: with the automatic start armed, one pauses auto-play."""
    state = new_state(tmp_path, FOUR[:2], auto=["Aida Grassi", "Zoie Ross"])
    seen = {}

    async def look(app, pilot):
        await press(pilot, "p")
        seen["armed"] = (app.paused, app.timer is not None)
        await press(pilot, "b")
        seen["after"] = (app.paused, app.timer, app.focused)
        await press(pilot, "ctrl+q")

    scripted(monkeypatch, [look])
    monkeypatch.setattr(PT, "COUNTDOWN", 5)
    FT.play(state, args_for(tmp_path))
    assert seen["armed"] == (False, True) and seen["after"] == (True, None, "stages")


@pytest.mark.tui_fight
def test_the_countdown(tmp_path, monkeypatch):
    """In Textual: the bracket's timers are the test's (ManualTimers through the adapter's context), the countdown is
    checked second by second, and the match starts at 5 s, with no real time waited."""
    from tui import ManualTimers  # noqa: PLC0415
    from tui import press as tui_press  # noqa: PLC0415
    from tui import settled as tui_settled  # noqa: PLC0415
    from tui import until as tui_until  # noqa: PLC0415

    state = new_state(tmp_path, FOUR[:2], auto=["Aida Grassi", "Zoie Ross"])
    seen, made = {}, {}
    real = FT.TournamentApp

    def make(**kw):
        app = real(**kw)
        made.update(app=app, timers=ManualTimers(app, monkeypatch))
        return app

    def line(app) -> str:
        return str(app.screen.query_one("#brmsg").render())

    async def look(app, pilot):
        timers = made["timers"]
        await tui_press(pilot, "p")
        seen["start"] = (line(app), len(timers.armed()))  # the start and the seconds ticker
        timers.advance(2.2)
        await tui_settled(pilot)
        seen["later"] = (line(app), exited(app))
        timers.advance(2.8)
        await tui_until(pilot, lambda: exited(app), what="the match starting at 5 s")

    async def match(app, pilot):
        seen["match"] = app.fight.match.names
        await tui_press(pilot, "ctrl+q")

    apps = tui_scripted(monkeypatch, [look, match])
    monkeypatch.setattr(PT, "COUNTDOWN", 5)
    monkeypatch.setattr(FT, "TournamentApp", make)
    FT.play(state, args_for(tmp_path))
    words = "All on the AI: the next match starts in {} s (any key pauses, Enter starts it now)"
    assert made["app"].countdown == 5  # play() asks for the 5 s countdown
    assert seen["start"] == (words.format(5), 2)
    assert seen["later"] == (words.format(3), False)  # 2.2 s in: 3 s to go, nothing started
    assert [type(a).__name__ for a in apps] == ["TournamentApp", "MatchApp"]
    assert sorted(seen["match"]) == ["aida_grassi", "zoie_ross"]


def test_the_countdown_on_the_harness_clock(tmp_path, monkeypatch):
    """The countdown on the context's timers: the harness's clock moves it, a tick a second, the start at 5 s."""
    state = new_state(tmp_path, FOUR[:2], auto=["Aida Grassi", "Zoie Ross"])
    seen = {}

    async def look(app, pilot):
        await press(pilot, "p")
        seen["start"] = (app.message, sorted(t.name for t in app.harness.timers))
        app.harness.advance(2.2)
        seen["later"] = (app.message, exited(app))
        app.harness.advance(2.8)
        seen["end"] = (exited(app), app.harness.return_value)

    async def match(app, pilot):
        await press(pilot, "ctrl+q")

    apps = scripted(monkeypatch, [look, match])
    monkeypatch.setattr(PT, "COUNTDOWN", 5)
    FT.play(state, args_for(tmp_path))
    words = PT.COUNTDOWN_LINE
    assert seen["start"] == (words.format(5), ["start", "tick"])
    assert seen["later"] == (words.format(3), False)
    assert seen["end"] == (True, "play")
    assert [type(a).__name__ for a in apps] == ["Bracket", "MatchFight"]


def test_a_key_pauses_the_countdown(tmp_path, monkeypatch):
    state = new_state(tmp_path, FOUR[:2], auto=["Aida Grassi", "Zoie Ross"])
    seen = {}

    async def look(app, pilot):
        await press(pilot, "p")
        await press(pilot, "s")
        seen["after"] = (app.focused, [t.name for t in app.harness.timers], app.message)
        await press(pilot, "ctrl+q")

    scripted(monkeypatch, [look])
    monkeypatch.setattr(PT, "COUNTDOWN", 5)
    FT.play(state, args_for(tmp_path))
    assert seen["after"] == ("people", [], PT.PAUSED_LINE)


def test_paused_carries_into_the_match_and_waits_for_enter(tmp_path, monkeypatch):
    state = new_state(tmp_path, FOUR, auto=["Aida Grassi", "Zoie Ross", "Pete Rammer", "Lola Corredor"])
    seen = {}

    async def match(app, pilot):
        seen["paused"] = app.auto_paused
        down(app, app.match.names[1])
        app.scenario_tick()
        await until(pilot, lambda: app.over and app.sc.outcome)
        seen["stayed"] = not exited(app) and not app.unattended()  # all on the AI, but paused: no return armed
        await press(pilot, "enter")

    async def look(app, pilot):
        seen["bracket"] = (app.paused, app.timer)
        await press(pilot, "ctrl+q")

    scripted(monkeypatch, [lambda app, pilot: press(pilot, "enter"), match, look])
    FT.play(state, args_for(tmp_path))
    assert seen["paused"] and seen["stayed"] and seen["bracket"] == (True, None)
    log = (state.match_folder(0, 0) / F.LOG_FILE).read_text(encoding="utf-8")
    assert FT.PAUSED_NOTE in log


def test_pausing_in_a_match_carries_to_the_bracket(tmp_path, monkeypatch):
    state = new_state(tmp_path, FOUR, auto=["Aida Grassi", "Zoie Ross", "Pete Rammer", "Lola Corredor"])
    seen = {}

    async def match(app, pilot):
        await press(pilot, "p")
        seen["paused"] = app.auto_paused
        await win_match(0)(app, pilot)

    async def look(app, pilot):
        seen["bracket"] = (app.paused, app.timer)
        await press(pilot, "ctrl+q")

    real = PT.match_fight

    def slow(st, si, mi, args, **kw):
        app = real(st, si, mi, args, **kw)
        app.delay = 30  # p lands before the AI plays
        return app

    monkeypatch.setattr(PT, "match_fight", slow)
    scripted(monkeypatch, [resume_auto, match, look])
    FT.play(state, args_for(tmp_path))
    assert seen["paused"] and seen["bracket"] == (True, None)


def test_taking_control_stops_the_automatic_start(tmp_path, monkeypatch):
    state = new_state(tmp_path, FOUR[:2], auto=["Aida Grassi", "Zoie Ross"])
    seen = {}

    async def take(app, pilot):
        await press(pilot, "p")
        seen["armed"] = app.timer is not None
        people = app.query_one("#people")
        people.highlighted = [people.get_option_at_index(i).id for i in range(people.option_count)].index("zoie_ross")
        await press(pilot, "a")
        seen["timer"] = app.timer
        seen["control"] = T.TournamentState.load(app.state.folder).control["zoie_ross"]
        seen["still"] = not exited(app)  # and with the timer gone, nothing starts it
        await press(pilot, "enter")

    async def match(app, pilot):
        seen["auto"] = set(app.auto)
        await press(pilot, "ctrl+q")

    apps = scripted(monkeypatch, [take, match])
    monkeypatch.setattr(PT, "COUNTDOWN", 2)
    FT.play(state, args_for(tmp_path))
    assert seen["armed"] and seen["timer"] is None and seen["control"] == "player" and seen["still"]
    assert seen["auto"] == {"aida_grassi"}
    assert type(apps[1]).__name__ == "MatchFight"


def test_a_toggles_everyone(tmp_path, monkeypatch):
    state = new_state(tmp_path, FOUR, auto=["Aida Grassi"])

    async def script(app, pilot):
        await press(pilot, "A")
        assert all(v == "ai" for v in app.state.control.values())
        assert app.timer is None  # paused: no automatic start
        await press(pilot, "A")
        assert all(v == "player" for v in app.state.control.values())
        await press(pilot, "ctrl+q")

    scripted(monkeypatch, [script])
    FT.play(state, args_for(tmp_path, "--delay", "5"))
    assert set(T.TournamentState.load(state.folder).control.values()) == {"player"}


def test_taking_over_mid_match(tmp_path, monkeypatch):
    state = new_state(tmp_path, FOUR, auto=["Aida Grassi", "Zoie Ross", "Pete Rammer", "Lola Corredor"], round_limit=2)
    seen = {}

    async def take(app, pilot):
        name = R.fid(app.actor)
        seen["name"] = name
        await press(pilot, "A")
        seen["auto"] = name in app.auto
        seen["saved"] = T.TournamentState.load(app.match.state.folder).control[name]
        winner = app.match.names.index(name)
        down(app, app.match.names[1 - winner])
        app.scenario_tick()
        await until(pilot, lambda: app.over and app.sc.outcome)
        seen["stayed"] = not exited(app) and not app.unattended()  # taken back: no automatic return armed
        await press(pilot, "enter")

    async def final(app, pilot):
        seen["final_auto"] = set(app.auto)
        seen["final_names"] = list(app.match.names)
        await press(pilot, "ctrl+q")

    apps = scripted(monkeypatch, [resume_auto, take, nothing, nothing, lambda a, p: press(p, "enter"), final])
    # the first match: a long AI delay, so A lands on the first participant's turn before the AI plays it
    real = PT.match_fight

    def slow_first(st, si, mi, args, **kw):
        app = real(st, si, mi, args, **kw)
        if (si, mi) == (0, 0):
            app.delay = 30
        return app

    monkeypatch.setattr(PT, "match_fight", slow_first)
    FT.play(state, args_for(tmp_path))
    assert seen["auto"] is False and seen["saved"] == "player" and seen["stayed"]
    assert seen["name"] in seen["final_names"] and seen["name"] not in seen["final_auto"]
    assert [type(a).__name__ for a in apps][:2] == ["Bracket", "MatchFight"]


def test_side_locked_ai_free(tmp_path, monkeypatch):
    state = new_state(tmp_path, FOUR[:2])
    seen = {}

    async def script(app, pilot):
        name = app.match.names[0]
        await press(pilot, "g")
        screen = app.harness.presenter
        assert isinstance(screen, Sides) and screen.locked
        box = next(b for b in screen.query(F.Tick) if b.name == name)
        box.value = True
        await settled(pilot)
        seen["control"] = T.TournamentState.load(app.match.state.folder).control[name]
        before = len(app.harness.notifications)
        field = next(i for i in screen.query(F.Input) if i.name == name)
        field.value = "elsewhere"
        await settled(pilot)
        seen["notes"] = [n for n, _ in app.harness.notifications[before:]]
        seen["field"] = field.value
        seen["side"] = app.sides.get(name)
        await press(pilot, "escape")
        await press(pilot, "ctrl+q")

    scripted(monkeypatch, [lambda app, pilot: press(pilot, "enter"), script])
    FT.play(state, args_for(tmp_path))
    assert seen["control"] == "ai"
    assert seen["notes"] == [PT.SIDES_LOCKED] and PT.SIDES_LOCKED == "sides are set by the match"
    assert seen["field"] == "red" and seen["side"] == "red"


# =========================================================================== quit and resume


def test_quit_between_matches_and_resume(tmp_path, monkeypatch):
    state = new_state(tmp_path, FOUR)
    seen = {}

    async def look(app, pilot):
        seen["next"] = app.state.next_match()
        seen["text"] = FT.bracket_text(app.state, 0).plain
        await press(pilot, "ctrl+q")

    scripted(monkeypatch, [lambda app, pilot: press(pilot, "enter"), win_match(1), quit_bracket, look])
    FT.play(state, args_for(tmp_path))
    monkeypatch.setattr(sys, "argv", ["fight", "--resume", str(state.folder), "--logs", str(tmp_path / "logs")])
    assert F.main() == 0
    first = state.match(0, 0)
    assert seen["next"] == (0, 1) and "✓ " + first["slots"][1] in seen["text"]


@pytest.mark.tui_fight
def test_quit_mid_match_and_resume(tmp_path, monkeypatch):
    """In Textual: the loop's apps (TournamentApp, MatchApp over the flow's presenters), a match quit and resumed."""
    from tui import press as tui_press  # noqa: PLC0415

    state = new_state(tmp_path, FOUR[:2])
    seen = {}

    async def first(app, pilot):
        seen["names"] = list(app.fight.match.names)
        await tui_press(pilot, "ctrl+q")

    async def resumed(app, pilot):
        seen["resumed"] = type(app).__name__
        seen["chars"] = sorted(R.fid(c) for c in app.fight.chars)
        await win_match(0)(app, pilot)

    async def tui_quit(app, pilot):
        await tui_press(pilot, "ctrl+q")

    async def tui_enter(app, pilot):
        await tui_press(pilot, "enter")

    tui_scripted(monkeypatch, [tui_enter, first, resumed, tui_quit])
    FT.play(state, args_for(tmp_path))
    assert T.TournamentState.load(state.folder).current == [0, 0]
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "fight",
            "--resume",
            str(state.folder),
            "--logs",
            str(tmp_path / "logs"),
            "--delay",
            "0",
            "--motion",
            "off",
            "--callouts",
            "off",
        ],
    )
    assert F.main() == 0
    back = T.TournamentState.load(state.folder)
    assert seen["resumed"] == "MatchApp" and seen["chars"] == sorted(seen["names"])
    assert back.winner == back.name_of(seen["names"][0]) and back.current is None  # a participant: their entrant


def test_resumed_with_the_latest_control(tmp_path, monkeypatch):
    state = new_state(tmp_path, FOUR[:2])
    seen = {}

    async def toggle(app, pilot):
        await press(pilot, "a")
        await press(pilot, "ctrl+q")

    async def look(app, pilot):
        seen["control"] = dict(app.state.control)
        await press(pilot, "ctrl+q")

    scripted(monkeypatch, [toggle, look])
    FT.play(state, args_for(tmp_path, "--delay", "5"))
    first = state.remaining()[0]
    monkeypatch.setattr(sys, "argv", ["fight", "--resume", str(state.folder), "--logs", str(tmp_path / "logs")])
    F.main()
    assert seen["control"][state.members(first)[0]] == "ai"


def test_unknown_auto_name(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(
        sys, "argv", ["fight", "--tournament", "back_alley_cup", "--auto", "Nobody", "--logs", str(tmp_path / "logs")]
    )
    with pytest.raises(SystemExit):
        F.main()
    assert "--auto 'Nobody': not the name of a participant" in capsys.readouterr().err


# =========================================================================== round robins and teams

TEAMS = "tournament_teams"
CREWS = [
    {"name": "Night Shift", "members": [{"sheet": "fighters/aida_grassi.json"}, {"sheet": "fighters/zoie_ross.json"}]},
    {"name": "The Pack", "members": [{"creature": "wolf"}, {"creature": "wolf"}]},
    {"name": "Regulars", "members": [{"sheet": "fighters/pete_rammer.json"}, {"sheet": "fighters/luz_avalos.json"}]},
]


def tournament(tmp_path, data, *, auto=()) -> T.TournamentState:
    data = {"name": "Screen Cup", "seed": 7, **data}
    path = tmp_path / "cup.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return T.TournamentState.start(tmp_path / "tour", T.load_tournament(path), auto=[ID.get(n, n) for n in auto])


def round_robin(tmp_path, people, **over) -> T.TournamentState:
    days = len(people) - 1 if len(people) % 2 == 0 else len(people)
    return tournament(tmp_path, {"format": "round_robin", "participants": people, "rounds": [DUEL] * days, **over})


def table_rows(app) -> list[str]:
    """The table's lines after its two heading lines."""
    return str(app.query_one("#table").render()).split("\n")[3:]


def test_a_round_robins_table(tmp_path, monkeypatch):
    state = round_robin(tmp_path, FOUR)
    seen = {}

    async def look(app, pilot):
        seen["table"] = table_rows(app)
        seen["shown"] = app.query_one("#table").display
        text = FT.bracket_text(app.state, 0)
        seen["reverse"] = [text.plain[s.start : s.end] for s in text.spans if "reverse" in str(s.style)]
        seen["columns"] = [c.split("\n")[0] for c in columns(app)]
        seen["sub"] = app.sub_title
        await press(pilot, "ctrl+q")

    scripted(monkeypatch, [lambda app, pilot: press(pilot, "enter"), win_match(0), look])
    FT.play(state, args_for(tmp_path))
    first, second = state.match(0, 0), state.match(0, 1)
    winner = first["winner"]
    assert seen["shown"] and seen["table"][0].split()[:2] == ["1.", *winner.split()[:1]]
    assert seen["table"][0].split()[-4:] == ["1", "1", "0", "1"]  # played, won, lost, points
    assert len(seen["table"]) == 4
    assert seen["reverse"] == ["  " + n for n in second["slots"]]
    assert seen["columns"] == ["Matchday 1 of 3"]
    assert seen["sub"] == f"Next: {second['slots'][0]} vs {second['slots'][1]}  (Matchday 1 of 3)"


def test_browsing_matchdays(tmp_path, monkeypatch):
    state = round_robin(tmp_path, FOUR)
    seen = []

    def column(app):
        return columns(app)[0]

    async def look(app, pilot):
        for key in ("right", "right", "right", "left", "left", "left", "left"):
            await press(pilot, key)
            seen.append(column(app))
        await press(pilot, "ctrl+q")

    scripted(monkeypatch, [lambda app, pilot: press(pilot, "enter"), win_match(0), look])
    FT.play(state, args_for(tmp_path))
    heads = [c.split("\n")[0] for c in seen]
    assert heads == [
        "Matchday 2 of 3",
        "Matchday 3 of 3",
        "Matchday 3 of 3",
        "Matchday 2 of 3",
        "Matchday 1 of 3",
        "Matchday 1 of 3",
        "Matchday 1 of 3",
    ]
    first = state.match(0, 0)
    assert "✓ " + first["winner"] in seen[4]  # a past matchday: its results
    a, b = state.schedule[1]["pairs"][0]
    assert f"  {a}\n  {b}" in seen[0]  # a matchday to come: its pairs


def test_no_matchdays_in_a_knockout(tmp_path, monkeypatch):
    state = new_state(tmp_path, FOUR)
    seen = {}

    async def look(app, pilot):
        seen["allowed"] = [b.key for b in app.BINDINGS if b.key in ("left", "right")]
        before = columns(app)
        await press(pilot, "right")
        seen["same"] = columns(app) == before and app.day is None
        await press(pilot, "question_mark")
        seen["keys"] = [d for _, rows in app.harness.presenter.groups for _, d in rows]
        await press(pilot, "escape")
        await press(pilot, "ctrl+q")

    scripted(monkeypatch, [look])
    FT.play(state, args_for(tmp_path))
    assert seen["allowed"] == [] and seen["same"]
    assert "Matchday after" not in seen["keys"] and "Play the next match" in seen["keys"]


def test_the_playoff_line_and_columns(tmp_path, monkeypatch):
    state = round_robin(tmp_path, FOUR, playoff=2, playoff_rounds=[DUEL])
    seen = {}

    async def look(app, pilot):
        seen["table"] = table_rows(app)
        seen["columns"] = columns(app)
        await press(pilot, "ctrl+q")

    scripted(monkeypatch, [look])
    FT.play(state, args_for(tmp_path))
    assert seen["table"][2].strip().startswith("─")  # under the second of the table
    assert seen["columns"][-1] == "Final\n\n  seeded by the table"


def test_teams_in_the_list(tmp_path, monkeypatch):
    state = tournament(
        tmp_path, {"format": "round_robin", "teams": CREWS, "rounds": [TEAMS] * 3}, auto=["Wolf", "Wolf 2"]
    )
    seen = {}

    async def look(app, pilot):
        people = app.query_one("#people")
        seen["ids"] = [people.get_option_at_index(i).id for i in range(people.option_count)]
        seen["lines"] = [str(people.get_option_at_index(i).prompt) for i in range(people.option_count)]
        await press(pilot, "ctrl+q")

    scripted(monkeypatch, [look])
    FT.play(state, args_for(tmp_path))
    assert seen["ids"] == ["aida_grassi", "zoie_ross", "wolf", "wolf_2", "pete_rammer", "luz_avalos"]
    assert seen["lines"][0].startswith("Night Shift · Aida Grassi") and seen["lines"][0].rstrip().endswith("you")
    assert seen["lines"][2].startswith("The Pack · Wolf ") and seen["lines"][2].rstrip().endswith("AI")
    assert all("HP " in line for line in seen["lines"])


def test_a_team_match(tmp_path, monkeypatch):
    state = tournament(tmp_path, {"format": "round_robin", "teams": CREWS, "rounds": [TEAMS] * 3})
    seen = {}

    async def look(app, pilot):
        seen["sub"] = app.sub_title
        seen["at"] = {R.fid(c): (R.position(c), app.sides.get(R.fid(c))) for c in app.chars}
        seen["entrants"] = list(app.match.entrants)
        seen["fighters"] = dict(app.match.fighters)
        await press(pilot, "ctrl+q")

    scripted(monkeypatch, [lambda app, pilot: press(pilot, "enter"), look])
    FT.play(state, args_for(tmp_path))
    a, b = seen["entrants"]
    assert seen["sub"].startswith("Matchday 1 of 3 · Match 1 of 1  |  Scenario: Tournament Teams")
    assert len(seen["at"]) == 4
    assert [seen["at"][n] for n in seen["fighters"][a]] == [((2, 2), "red"), ((2, 4), "red")]
    assert [seen["at"][n] for n in seen["fighters"][b]] == [((7, 7), "blue"), ((7, 5), "blue")]
    log = (state.match_folder(0, 0) / F.LOG_FILE).read_text(encoding="utf-8")
    assert f"Screen Cup: Matchday 1 of 3 · Match 1 of 1: {a} vs {b}" in log


def test_an_all_ai_round_robin_with_a_playoff(tmp_path, monkeypatch):
    names = ["Aida Grassi", "Zoie Ross", "Pete Rammer", "Lola Corredor"]
    state = round_robin(tmp_path, FOUR, playoff=2, playoff_rounds=[DUEL], round_limit=2)
    for n in names:
        state.set_control(ID[n], T.AI)
    final = {}

    async def go(app, pilot):
        """The first bracket resumes auto-play; the last one (a winner) is looked at and quit; the rest run alone."""
        if isinstance(app, PT.Bracket):
            if app.state.winner:
                final["sub"] = app.sub_title
                await press(pilot, "ctrl+q")
            elif not final.get("resumed"):
                final["resumed"] = True
                await press(pilot, "p")

    apps = scripted(monkeypatch, [go] * 40)
    assert FT.play(state, args_for(tmp_path)) == 0
    assert state.winner in names and final["sub"] == f"{state.winner} wins the tournament"
    assert [s["kind"] for s in state.stages] == ["matchday"] * 3 + ["playoff"]
    assert type(apps[-1]).__name__ == "Bracket"


def test_quit_mid_round_robin_and_resume(tmp_path, monkeypatch):
    people = [*FOUR, {"sheet": "fighters/luz_avalos.json"}]
    state = round_robin(tmp_path, people)
    seen = {}

    async def look(app, pilot, key):
        seen[key] = (
            table_rows(app),
            app.state.schedule,
            [s.get("bye") for s in app.state.stages],
            app.state.next_match(),
        )
        await press(pilot, "ctrl+q")

    async def before(app, pilot):
        await look(app, pilot, "before")

    async def after(app, pilot):
        await look(app, pilot, "after")

    play_it = lambda app, pilot: press(pilot, "enter")  # noqa: E731
    scripted(monkeypatch, [play_it, win_match(0), play_it, win_match(1), before, after])
    FT.play(state, args_for(tmp_path))
    assert seen["before"][3] == (1, 0)  # matchday 2 is next
    monkeypatch.setattr(sys, "argv", ["fight", "--resume", str(state.folder), "--logs", str(tmp_path / "logs")])
    assert F.main() == 0
    assert seen["after"] == seen["before"]


# =========================================================================== high-risk rounds

RISKY = {"scenario": DUEL, "high_risk": True}


def risky_duel(tmp_path, *, auto=(), round_limit=None, extra=None, **over) -> T.TournamentState:
    """A one-match tournament (Aida Grassi and Zoie Ross, 30 max HP each) whose only round is high risk.

    `extra`: its extra turns per fighter (None: the old `true`, read as one).
    """
    data = {
        "participants": FOUR[:2],
        "rounds": [RISKY if extra is None else {"scenario": DUEL, "high_risk": extra}],
        **over,
    }
    if round_limit:
        data["round_limit"] = round_limit
    return tournament(tmp_path, data, auto=auto)


def log_of(state, si=0, mi=0) -> str:
    return (state.match_folder(si, mi) / F.LOG_FILE).read_text(encoding="utf-8")


async def pass_turn(app, pilot) -> None:
    """The actor (played by the player) does nothing this turn ("wait"), and the next turn begins."""
    before = app.turn_no
    app.action_id = "wait"
    app.action_act()
    await until(pilot, lambda: app.turn_no > before or app.over, what="the turn to pass")


async def outcome_on_first_turn(app, pilot) -> tuple[str, str]:
    """The fighter up first (red) puts the other (blue) down and passes: the outcome comes on red's turn (names)."""
    red = app.actor["name"]
    blue = next(app.match.state.name_of(n) for n in app.match.names if n != R.fid(app.actor))
    down(app, blue)
    await pass_turn(app, pilot)
    return red, blue


def test_a_high_risk_match_is_lethal(tmp_path, monkeypatch):
    from fights.engine import ai as AI

    state = risky_duel(tmp_path)
    seen = {}

    async def first(app, pilot):
        seen["lethal"] = dict(app.lethal)
        seen["sub"] = app.sub_title
        c = app.by_name("Aida Grassi")
        seen["ai"] = AI.lethality_of(R.Fighter({**c.sheet, "lethality": "down"}, R.st(c), c.scene), app.lethal)
        app.lethal["zoie_ross"] = "unconscious"  # as the sides screen sets it
        app.save_settings()
        await press(pilot, "ctrl+q")

    async def resumed(app, pilot):
        seen["resumed"] = dict(app.lethal)
        await press(pilot, "ctrl+q")

    scripted(monkeypatch, [lambda app, pilot: press(pilot, "enter"), first, resumed])
    FT.play(state, args_for(tmp_path))
    FT.play(T.TournamentState.load(state.folder), args_for(tmp_path))
    assert seen["lethal"] == {"aida_grassi": "dead", "zoie_ross": "dead"}
    assert seen["ai"] == "dead"
    assert seen["sub"].startswith("Final · high risk · Match 1 of 1  |  ")
    assert seen["resumed"] == {"aida_grassi": "dead", "zoie_ross": "unconscious"}
    assert FT.high_risk_intro(1) in log_of(state)
    assert "each fighter has one more turn after the outcome." in FT.high_risk_intro(1)


def test_the_extra_round(tmp_path, monkeypatch):
    state = risky_duel(tmp_path)
    seen = {}

    async def script(app, pilot):
        red, blue = await outcome_on_first_turn(app, pilot)
        seen["red"], seen["blue"] = red, blue
        await until(pilot, lambda: app.actor["name"] == red and not app.over, what="red's extra turn")
        seen["during"] = (app.match.state.match(0, 0)["winner"], list(app.sc.aftermath), app.sc.done)
        seen["act"] = app.query_one("#act").disabled
        R.st(app.by_name(blue))["hp"] = -3  # what red's extra turn leaves blue with
        app.by_name(blue).session.save()
        await pass_turn(app, pilot)
        await until(pilot, lambda: app.over)
        seen["after"] = app.match.state.match(0, 0)["winner"]
        await press(pilot, "enter")

    apps = scripted(monkeypatch, [lambda app, pilot: press(pilot, "enter"), script, quit_bracket])
    FT.play(state, args_for(tmp_path))
    red, blue = seen["red"], seen["blue"]
    assert seen["during"] == (None, [ID[red]], True) and seen["act"] is False
    assert seen["after"] == red and state.winner == red
    assert state.status[ID[blue]]["hp"] == -3  # the statuses as the extra round left them
    log = log_of(state)
    start = log.index("High risk: one more turn each before the match ends.")
    skip = log.index(f"{blue} is down and skips the turn", start)
    extra = log.index(f"{red}'s turn", skip)
    assert log.index(f"{FT.AFTERMATH_END} Enter: back to the bracket.", extra)
    assert [type(a).__name__ for a in apps] == ["Bracket", "MatchFight", "Bracket"]


def test_killed_in_the_extra_round(tmp_path, monkeypatch):
    people = [*FOUR[:3], {"sheet": "fighters/luz_avalos.json"}]
    state = round_robin(tmp_path, people, full_recovery=True)
    state.record["high_risk_rounds"][0] = True
    state.stages[0]["high_risk"] = True
    state.save()
    seen = {}

    async def script(app, pilot):
        red, blue = await outcome_on_first_turn(app, pilot)
        seen["red"], seen["blue"] = red, blue
        await until(pilot, lambda: app.actor["name"] == red and not app.over, what="red's extra turn")
        R.st(app.by_name(blue))["hp"] = -16  # red's stomp: below -15 of 30
        app.by_name(blue).session.save()
        await pass_turn(app, pilot)
        await until(pilot, lambda: app.over)
        await press(pilot, "enter")

    async def look(app, pilot):
        people = app.query_one("#people")
        seen["people"] = [people.get_option_at_index(i).id for i in range(people.option_count)]
        await press(pilot, "ctrl+q")

    scripted(monkeypatch, [lambda app, pilot: press(pilot, "enter"), script, look])
    FT.play(state, args_for(tmp_path))
    red, blue = seen["red"], seen["blue"]
    assert state.match(0, 0)["winner"] == red and state.killed == [ID[blue]]
    assert ID[blue] not in seen["people"] and ID[red] in seen["people"]
    while (nxt := state.next_match()) is not None:
        state.record_result(*nxt, state.match(*nxt)["slots"][0], {"type": "last_side", "text": "Red win: x"}, {})
    later = [m for st in state.stages[1:] for m in st["matches"] if blue in m["slots"]]
    assert later and all(m["how"] == T.WALKOVER for m in later)


def test_quit_during_the_extra_round(tmp_path, monkeypatch):
    state = risky_duel(tmp_path)
    seen = {}

    async def first(app, pilot):
        red, blue = await outcome_on_first_turn(app, pilot)
        seen["red"] = red
        await until(pilot, lambda: app.actor["name"] == red and not app.over, what="red's extra turn")
        await press(pilot, "ctrl+q")

    async def resumed(app, pilot):
        seen["type"] = type(app).__name__
        seen["left"] = list(app.sc.aftermath)
        seen["actor"] = app.actor["name"]
        seen["winner"] = app.match.state.match(0, 0)["winner"]
        await pass_turn(app, pilot)
        await until(pilot, lambda: app.over)
        await press(pilot, "enter")

    scripted(monkeypatch, [lambda app, pilot: press(pilot, "enter"), first, resumed, quit_bracket])
    FT.play(state, args_for(tmp_path))
    assert T.TournamentState.load(state.folder).current == [0, 0]  # not recorded yet
    FT.play(T.TournamentState.load(state.folder), args_for(tmp_path))
    assert seen["type"] == "MatchFight" and seen["left"] == [ID[seen["red"]]] and seen["actor"] == seen["red"]
    assert seen["winner"] is None
    back = T.TournamentState.load(state.folder)
    assert back.winner == seen["red"] and back.current is None


@pytest.mark.parametrize(("hp", "dead"), [(-14, False), (-15, True)])
def test_bleeding_in_the_extra_round(tmp_path, monkeypatch, hp, dead):
    state = risky_duel(tmp_path)
    seen = {}

    async def script(app, pilot):
        red = app.actor["name"]
        blue = next(n for n in app.match.names if n != R.fid(app.actor))  # an id
        seen["blue"] = blue
        c = app.by_id(blue)
        R.st(c)["hp"] = hp
        R.st(c)["conditions"].update(down=None, bleeding=[3])
        c.session.save()
        await pass_turn(app, pilot)  # the outcome: blue is down; blue's skipped turn bleeds
        await until(pilot, lambda: app.actor["name"] == red or app.over, what="blue's skipped turn")
        seen["hp"] = R.st(c)["hp"]
        seen["dead"] = R.dead(c)
        if not app.over:
            await pass_turn(app, pilot)
        await until(pilot, lambda: app.over)
        await press(pilot, "enter")

    scripted(monkeypatch, [lambda app, pilot: press(pilot, "enter"), script, quit_bracket])
    FT.play(state, args_for(tmp_path))
    assert seen["hp"] == hp - 1 and seen["dead"] is dead
    assert T.is_dead(state.status[seen["blue"]]) is dead


def test_downed_by_bleeding_after_winning(tmp_path, monkeypatch):
    people = [*FOUR[:3], {"sheet": "fighters/luz_avalos.json"}]
    state = round_robin(tmp_path, people)
    state.record["high_risk_rounds"][0] = True
    state.stages[0]["high_risk"] = True
    state.save()
    seen = {}

    async def script(app, pilot):
        red, _ = await outcome_on_first_turn(app, pilot)
        seen["red"] = red
        await until(pilot, lambda: app.actor["name"] == red and not app.over, what="red's extra turn")
        c = app.by_name(red)
        R.st(c).update(hp=1, max_hp=30)  # the spec's fighter: 30 max HP
        R.st(c)["conditions"]["bleeding"] = [3]
        c.session.save()
        await pass_turn(app, pilot)
        await until(pilot, lambda: app.over)
        await press(pilot, "enter")

    scripted(monkeypatch, [lambda app, pilot: press(pilot, "enter"), script, quit_bracket])
    FT.play(state, args_for(tmp_path))
    red = seen["red"]
    left = state.status[ID[red]]
    assert state.match(0, 0)["winner"] == red
    assert left["hp"] == 0 and "down" in left["conditions"] and "wounded" in left["conditions"]
    assert left["knockdowns"] == 1
    for mi, m in enumerate(state.stages[0]["matches"]):
        if not m["winner"]:
            state.record_result(0, mi, m["slots"][0], {"type": "last_side", "text": "Red win: x"}, {})
    s = state.status[ID[red]]
    assert s["hp"] == 15 and s["conditions"] == {"wounded": None} and s["knockdowns"] == 1


def test_a_stalled_high_risk_match_has_no_extra_round(tmp_path, monkeypatch):
    state = risky_duel(tmp_path)
    seen = {}

    async def script(app, pilot):
        for n in app.match.names:
            down(app, n)
        app.scenario_tick()
        await until(pilot, lambda: app.over and app.sc.outcome)
        seen["aftermath"] = app.sc.aftermath
        seen["winner"] = app.match.state.match(0, 0)["winner"]
        await press(pilot, "enter")

    scripted(monkeypatch, [lambda app, pilot: press(pilot, "enter"), script, quit_bracket])
    FT.play(state, args_for(tmp_path))
    assert seen["aftermath"] is None and seen["winner"] in ("Aida Grassi", "Zoie Ross")
    assert state.match(0, 0)["how"] == "tiebreak" and "before the match ends" not in log_of(state)


def test_an_unattended_high_risk_match(tmp_path, monkeypatch):
    state = risky_duel(tmp_path, auto=["Aida Grassi", "Zoie Ross"], round_limit=2)
    apps = scripted(monkeypatch, [resume_auto, nothing, quit_bracket])
    assert FT.play(state, args_for(tmp_path)) == 0
    assert [type(a).__name__ for a in apps] == ["Bracket", "MatchFight", "Bracket"]
    assert state.winner in ("Aida Grassi", "Zoie Ross")
    log = log_of(state)
    assert log.index(FT.aftermath_start(1)) < log.index(FT.AFTERMATH_END)


def test_a_high_risk_final_on_the_bracket(tmp_path, monkeypatch):
    state = tournament(tmp_path, {"participants": FOUR, "rounds": [DUEL, RISKY]})
    seen = []

    async def look(app, pilot):
        seen.append([c.split("\n")[0] for c in columns(app)])
        await press(pilot, "ctrl+q")

    scripted(monkeypatch, [look, look])
    FT.play(state, args_for(tmp_path))
    for mi, m in enumerate(state.stages[0]["matches"]):
        state.record_result(0, mi, m["slots"][0], {"type": "last_side", "text": "Red win: x"}, {})
    FT.play(state, args_for(tmp_path))
    assert seen == [["Semifinal", "Final · high risk"], ["Semifinal", "Final · high risk"]]


def test_a_normal_round_has_no_extra_round(tmp_path, monkeypatch):
    state = new_state(tmp_path, FOUR[:2])
    seen = {}

    async def script(app, pilot):
        await outcome_on_first_turn(app, pilot)
        await until(pilot, lambda: app.over and app.sc.outcome)
        seen["aftermath"] = app.sc.aftermath
        seen["lethal"] = dict(app.lethal)
        seen["winner"] = app.match.state.match(0, 0)["winner"]
        await press(pilot, "enter")

    scripted(monkeypatch, [lambda app, pilot: press(pilot, "enter"), script, quit_bracket])
    FT.play(state, args_for(tmp_path))
    assert seen["aftermath"] is None and seen["winner"] is not None and "dead" not in seen["lethal"].values()
    assert "before the match ends" not in log_of(state)


# --------------------------------------------------------------------------- more than one extra turn


async def next_turn_of(app, pilot, name: str, after: int) -> None:
    """Wait for `name`'s next turn, at least two turns after turn `after` (the other fighter's skip between)."""
    await until(
        pilot, lambda: app.over or (app.turn_no >= after + 2 and app.actor["name"] == name), what=f"{name}'s next turn"
    )


def test_the_number_in_words():
    assert FT.turns_words(1) == "one more turn" and FT.turns_words(2) == "two more turns"
    assert FT.turns_words(10) == "ten more turns" and len(FT.NUMBER_WORDS) == S.HIGH_RISK_MAX + 1
    assert FT.aftermath_end(1) == "The extra round is over." and FT.aftermath_end(3) == "The extra rounds are over."
    assert FT.aftermath_start(2) == "High risk: two more turns each before the match ends."


def test_two_extra_rounds(tmp_path, monkeypatch):
    state = risky_duel(tmp_path, extra=2)
    seen = {}

    async def script(app, pilot):
        red, blue = await outcome_on_first_turn(app, pilot)
        seen["red"], seen["blue"] = red, blue
        await until(pilot, lambda: app.actor["name"] == red and not app.over, what="red's first extra turn")
        seen["first"] = (app.match.state.match(0, 0)["winner"], list(app.sc.aftermath), app.sc.aftermath_left)
        t = app.turn_no
        await pass_turn(app, pilot)
        await next_turn_of(app, pilot, red, t)
        seen["second"] = (
            app.over,
            app.match.state.match(0, 0)["winner"],
            list(app.sc.aftermath),
            app.sc.aftermath_left,
        )
        await pass_turn(app, pilot)
        await until(pilot, lambda: app.over)
        seen["after"] = app.match.state.match(0, 0)["winner"]
        await press(pilot, "enter")

    scripted(monkeypatch, [lambda app, pilot: press(pilot, "enter"), script, quit_bracket])
    FT.play(state, args_for(tmp_path))
    red, blue = seen["red"], seen["blue"]
    assert seen["first"] == (None, [ID[red]], 1)
    assert seen["second"] == (False, None, [ID[red]], 0)
    assert seen["after"] == red and state.winner == red
    log = log_of(state)
    assert "each fighter has two more turns after the outcome." in log
    first = log.index("High risk: two more turns each before the match ends.")
    skip = log.index(f"{blue} is down and skips the turn", first)
    turn = log.index(f"{red}'s turn", skip)
    second = log.index("High risk: one more turn each before the match ends.", turn)
    skip = log.index(f"{blue} is down and skips the turn", second)
    turn = log.index(f"{red}'s turn", skip)
    assert log.index("The extra rounds are over. Enter: back to the bracket.", turn)


def test_quit_during_the_first_of_two_extra_rounds(tmp_path, monkeypatch):
    state = risky_duel(tmp_path, extra=2)
    seen = {}

    async def first(app, pilot):
        red, _ = await outcome_on_first_turn(app, pilot)
        seen["red"] = red
        await until(pilot, lambda: app.actor["name"] == red and not app.over, what="red's extra turn")
        await press(pilot, "ctrl+q")

    async def resumed(app, pilot):
        red = seen["red"]
        seen["resumed"] = (list(app.sc.aftermath), app.sc.aftermath_left, app.actor["name"])
        t = app.turn_no
        await pass_turn(app, pilot)
        await next_turn_of(app, pilot, red, t)
        seen["second"] = (app.over, app.match.state.match(0, 0)["winner"], app.sc.aftermath_left)
        await pass_turn(app, pilot)
        await until(pilot, lambda: app.over)
        await press(pilot, "enter")

    scripted(monkeypatch, [lambda app, pilot: press(pilot, "enter"), first, resumed, quit_bracket])
    FT.play(state, args_for(tmp_path))
    assert T.TournamentState.load(state.folder).current == [0, 0]  # not recorded yet
    FT.play(T.TournamentState.load(state.folder), args_for(tmp_path))
    red = seen["red"]
    assert seen["resumed"] == ([ID[red]], 1, red)
    assert seen["second"] == (False, None, 0)
    back = T.TournamentState.load(state.folder)
    assert back.winner == red and back.current is None


def test_dead_in_the_first_of_three_extra_rounds(tmp_path, monkeypatch):
    state = risky_duel(tmp_path, extra=3)
    seen = {}

    async def script(app, pilot):
        red, blue = await outcome_on_first_turn(app, pilot)
        seen["red"], seen["blue"] = red, blue
        await until(pilot, lambda: app.actor["name"] == red and not app.over, what="red's extra turn")
        R.st(app.by_name(blue))["hp"] = -16  # red's stomp: below -15 of 30
        app.by_name(blue).session.save()
        await pass_turn(app, pilot)
        await until(pilot, lambda: app.over)
        seen["turns"] = app.turn_no
        await press(pilot, "enter")

    scripted(monkeypatch, [lambda app, pilot: press(pilot, "enter"), script, quit_bracket])
    FT.play(state, args_for(tmp_path))
    red, blue = seen["red"], seen["blue"]
    assert state.match(0, 0)["winner"] == red and T.is_dead(state.status[ID[blue]])
    log = log_of(state)
    assert "High risk: three more turns each before the match ends." in log
    assert "two more turns each" not in log
    assert log.count(f"{red}'s turn") == 2  # the outcome's turn and one extra turn, then the match ended


def test_an_unattended_match_with_two_extra_turns(tmp_path, monkeypatch):
    state = risky_duel(tmp_path, auto=["Aida Grassi", "Zoie Ross"], round_limit=2, extra=2)
    apps = scripted(monkeypatch, [resume_auto, nothing, quit_bracket])
    assert FT.play(state, args_for(tmp_path)) == 0
    assert [type(a).__name__ for a in apps] == ["Bracket", "MatchFight", "Bracket"]
    assert state.winner in ("Aida Grassi", "Zoie Ross")
    log = log_of(state)
    assert log.index(FT.aftermath_start(2)) < log.index(FT.aftermath_start(1)) < log.index(FT.AFTERMATH_END_MANY)


def test_an_old_fight_folder_ends_after_its_extra_round(tmp_path, monkeypatch):
    """A match quit in its extra round by the version before extra turns were a number: no cycle, no rounds left."""
    state = risky_duel(tmp_path, extra=2)
    seen = {}

    async def first(app, pilot):
        red, _ = await outcome_on_first_turn(app, pilot)
        seen["red"] = red
        await until(pilot, lambda: app.actor["name"] == red and not app.over, what="red's extra turn")
        app.sc.aftermath_cycle, app.sc.aftermath_left = None, 0  # as the older version saved it
        app.save_settings()
        await press(pilot, "ctrl+q")

    async def resumed(app, pilot):
        seen["left"] = list(app.sc.aftermath)
        await pass_turn(app, pilot)
        await until(pilot, lambda: app.over)
        await press(pilot, "enter")

    scripted(monkeypatch, [lambda app, pilot: press(pilot, "enter"), first, resumed, quit_bracket])
    FT.play(state, args_for(tmp_path))
    FT.play(T.TournamentState.load(state.folder), args_for(tmp_path))
    assert seen["left"] == [ID[seen["red"]]]
    assert T.TournamentState.load(state.folder).winner == seen["red"]
    assert "one more turn each before" not in log_of(state)


# =========================================================================== undo in a match


def test_undo_mid_match(tmp_path, monkeypatch):
    state = new_state(tmp_path, FOUR[:2])
    seen = {}

    async def script(app, pilot):
        first = app.actor["name"]
        await pass_turn(app, pilot)
        seen["acted"] = app.turn_no
        await press(pilot, "u")
        seen["back"] = (app.actor["name"] == first, app.turn_no, app.match.state.match(0, 0)["winner"])
        seen["marks"] = dict(app.match.state.control)
        await press(pilot, "ctrl+q")

    scripted(monkeypatch, [lambda app, pilot: press(pilot, "enter"), script])
    FT.play(state, args_for(tmp_path))
    assert seen["acted"] == 2 and seen["back"] == (True, 1, None)
    assert dict(T.TournamentState.load(state.folder).control) == seen["marks"]  # control marks are not undone


def test_undo_after_the_result_is_refused(tmp_path, monkeypatch):
    state = new_state(tmp_path, FOUR[:2])
    seen = {}

    async def script(app, pilot):
        down(app, app.match.names[1])
        app.scenario_tick()
        await until(pilot, lambda: app.over and app.sc.outcome)
        assert app.match.state.match(0, 0)["winner"] is not None  # recorded
        count, before = len(app.harness.notifications), (list(app.session.entries), app.session.state)
        await press(pilot, "u")
        seen["notes"] = app.harness.notifications[count:]
        seen["same"] = (list(app.session.entries), app.session.state) == before and app.over
        await press(pilot, "enter")

    scripted(monkeypatch, [lambda app, pilot: press(pilot, "enter"), script, quit_bracket])
    FT.play(state, args_for(tmp_path))
    assert seen["notes"] == [("The match is recorded: it can't be taken back", "warning")] and seen["same"]


def test_undo_restores_the_extra_round(tmp_path, monkeypatch):
    state = risky_duel(tmp_path, extra=2)
    seen = {}

    async def script(app, pilot):
        red, _ = await outcome_on_first_turn(app, pilot)
        await until(pilot, lambda: app.actor["name"] == red and not app.over, what="red's first extra turn")
        seen["red"] = red
        seen["start"] = (list(app.sc.aftermath), app.sc.aftermath_left, app.turn_no)
        t = app.turn_no
        await pass_turn(app, pilot)
        await next_turn_of(app, pilot, red, t)
        assert app.sc.aftermath_left == 0  # the second extra round has begun
        await press(pilot, "u")
        seen["undone"] = (app.actor["name"], list(app.sc.aftermath), app.sc.aftermath_left, app.turn_no)
        seen["winner"] = app.match.state.match(0, 0)["winner"]
        t = app.turn_no
        await pass_turn(app, pilot)  # the first extra round again, then the second
        await next_turn_of(app, pilot, red, t)
        await pass_turn(app, pilot)
        await until(pilot, lambda: app.over)
        await press(pilot, "enter")

    scripted(monkeypatch, [lambda app, pilot: press(pilot, "enter"), script, quit_bracket])
    FT.play(state, args_for(tmp_path))
    assert seen["undone"] == (seen["red"], [ID[seen["red"]]], 1, seen["start"][2]) and seen["winner"] is None
    assert seen["start"][:2] == ([ID[seen["red"]]], 1)
    assert state.winner == seen["red"]


# =========================================================================== the apps as shells (no compatibility layer)


def fight_app_classes() -> list[type]:
    """Every subclass of FightApp defined in `fights` (the Textual modules imported)."""
    import importlib  # noqa: PLC0415
    import pkgutil  # noqa: PLC0415

    import fights  # noqa: PLC0415

    for m in pkgutil.walk_packages(fights.__path__, "fights."):
        if m.name.startswith("fights.ui.fight"):
            importlib.import_module(m.name)
    out, todo = [], [F.FightApp]
    while todo:
        for sub in todo.pop().__subclasses__():
            if sub.__module__.startswith("fights."):
                out.append(sub)
                todo.append(sub)
    return out


def fight_logic_methods() -> set[str]:
    """The names of FightLogic's and FightPresenter's methods (what an app over the presenter once overrode)."""
    from fights.present.fight.logic import FightLogic  # noqa: PLC0415

    return {
        n
        for cls in (FightLogic, F.FightPresenter)
        for n, v in vars(cls).items()
        if callable(v) and not n.startswith("__")
    }


def test_a_match_is_its_own_presenter(tmp_path):
    """fight-screen's "A match is its own presenter": MatchApp draws a MatchFight and defines none of its methods."""
    state = new_state(tmp_path, FOUR[:2])
    app = FT.MatchApp(presenter=PT.match_fight(state, 0, 0, args_for(tmp_path)))
    assert type(app.fight) is PT.MatchFight
    own = {n for n in vars(FT.MatchApp) if n in fight_logic_methods()}
    assert own <= {"action_keys", "check_action"}  # Textual's own names, not the fight's
    app.fight.close()


def test_the_compatibility_layer_is_gone(tmp_path):
    """web-world (task 3.3): no `HOOKS` on the fight presenters, no forwarding on FightApp: the fight is `app.fight`.

    FightApp's dialogs go through the presenter's context (`ctx.push()`), drawn by screen_of() with their classes.
    """
    from fights.present.campaign import StepFight  # noqa: PLC0415
    from fights.present.fight import screens as FD  # noqa: PLC0415

    for cls in (F.FightPresenter, PT.MatchFight, StepFight):
        assert not hasattr(cls, "HOOKS"), cls
    for name in ("HOOKS", "FIGHT_STATE", "HOOKABLE", "fight_hooks", "forward_hooks", "FORWARDERS", "owner_data"):
        assert not hasattr(F, name), name
    for cls in fight_app_classes() + [F.FightApp]:
        assert "__getattr__" not in vars(cls) and "__setattr__" not in vars(cls), cls
        assert not {n for n in vars(cls) if n.startswith("open_")}, cls  # the dialogs are the presenter's
    state = new_state(tmp_path, FOUR[:2])
    app = FT.MatchApp(presenter=PT.match_fight(state, 0, 0, args_for(tmp_path)))
    with pytest.raises(AttributeError):
        app.board  # noqa: B018  the fight's state is the presenter's only
    app.over = True
    assert app.fight.over is not True  # a name set on the app stays the app's
    sides = FD.Sides(app.fight)
    assert isinstance(app.screen_of(sides), F.SidesScreen)
    app.fight.close()


def test_every_hook_has_an_override():
    """fight-screen's "Every hook has an override": a step's own hook is a world app's override, and the match's and
    the step's former overrides (K, p, g) are no Textual app's any more (the presenters hold them)."""
    from fights.present.campaign import StepFight  # noqa: PLC0415

    classes = fight_app_classes()
    assert {"MatchApp", "StepApp", "PlaceApp", "PeaceApp"} <= {c.__name__ for c in classes}
    from fights.present.world.place import PlaceFight  # noqa: PLC0415

    own = {n for cls in classes for n in vars(cls)}
    assert "record_step" not in own and "record_step" in vars(PlaceFight)  # web-world: the place's presenter's
    assert "record_step" in vars(StepFight)
    for name in ("action_keep_going", "action_pause_auto", "action_sides", "finish", "finish_scenario"):
        assert not any(name in vars(cls) for cls in classes), name
