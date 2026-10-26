"""Tournaments on the fight screen: the bracket (TournamentApp), a match (MatchApp) and the loop between them, from
the fight-screen spec's tournament scenarios.

Every app the loop opens runs through `scripted()`: App.run() becomes a headless run_test() driven by the next script
of the test's list, so the loop (fight_tournament.play(), fight.main()) runs as it does for a player."""

from __future__ import annotations

import asyncio
import json
import sys

import pytest

from fights import fight as F
from fights.engine import resolve as R
from fights.engine import tournament as T
from fights.ui import fight_tournament as FT
from tui import press, settled, until

pytestmark = pytest.mark.tui_fight

DUEL = "tournament_duel"
FOUR = [
    {"sheet": "fighters/aida_grassi.json"},
    {"sheet": "fighters/zoie_ross.json"},
    {"sheet": "fighters/pete_rammer.json"},
    {"sheet": "fighters/lola_corredor.json"},
]
SIZE = (160, 48)


def exited(app) -> bool:
    return bool(getattr(app, "_exit", False)) or not app.is_running


def scripted(monkeypatch, scripts: list) -> list:
    """Each App.run() of a bracket or a match runs headless, driven by the next script `async (app, pilot)`; a script
    that doesn't make its app exit leaves it running until it does (an unattended match, an automatic start)."""
    seen = []

    def run(self, **_kw):
        script = scripts.pop(0)
        seen.append(self)

        async def go():
            async with self.run_test(size=SIZE) as pilot:
                # an AI match plays itself and is never settled: only its ready signal is waited for
                await until(pilot, lambda: self.ready or exited(self), what=f"{type(self).__name__}.ready")
                await script(self, pilot)
                await until(pilot, lambda: exited(self), timeout=30, what=f"{type(self).__name__} to exit")

        asyncio.run(go())
        return self.return_value

    monkeypatch.setattr(FT.TournamentApp, "run", run)
    monkeypatch.setattr(FT.MatchApp, "run", run)
    return seen


def args_for(tmp_path, *extra: str):
    return F.parser().parse_args(["--logs", str(tmp_path / "logs"), "--delay", "0", "--motion", "off",
                                  "--callouts", "off", "--auto-place", *extra])


def new_state(tmp_path, participants, *, auto=(), round_limit=None, seed=7) -> T.TournamentState:
    rounds = [DUEL] * (len(participants).bit_length() - 1)
    data = {"name": "Screen Cup", "seed": seed, "participants": participants, "rounds": rounds}
    if round_limit:
        data["round_limit"] = round_limit
    path = tmp_path / "cup.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return T.TournamentState.start(tmp_path / "tour", T.load_tournament(path), auto=auto)


async def nothing(app, pilot):
    """Let the app do what it does by itself."""


async def quit_app(app, pilot):
    await press(pilot, "ctrl+q")


async def resume_auto(app, pilot):
    """The bracket: `p` resumes auto-play (a tournament starts with it paused)."""
    await press(pilot, "p")


def down(app, name: str) -> None:
    """`name` goes down (0 HP, down): the other participant's objective is met at the next check."""
    c = app.by_name(name)
    R.st(c)["hp"] = 0
    R.st(c)["conditions"]["down"] = 1
    R.save(c)


def win_match(winner_index: int = 0):
    """A match script: the participant in slot `winner_index` wins (the other goes down), then Enter."""
    async def script(app, pilot):
        loser = app.match.names[1 - winner_index]
        down(app, loser)
        app.scenario_tick()
        await until(pilot, lambda: app.over and app.sc.outcome)
        await press(pilot, "enter")

    return script


# =========================================================================== the bracket


def test_start(monkeypatch, tmp_path):
    shown = {}

    async def look(app, pilot):
        texts = [str(s.render()) for s in app.query(".stage")]
        shown["stages"] = texts
        shown["sub"] = app.sub_title
        shown["people"] = [app.query_one("#people").get_option_at_index(i).id
                           for i in range(app.query_one("#people").option_count)]
        await press(pilot, "q")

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
    assert sorted(shown["people"]) == sorted(p["name"] for p in state.record["participants"])


def test_the_next_match_is_highlighted(tmp_path, monkeypatch):
    state = new_state(tmp_path, FOUR)
    styles = {}

    async def look(app, pilot):
        text = FT.bracket_text(app.state, 0)
        styles["reverse"] = [text.plain[s.start:s.end] for s in text.spans if "reverse" in str(s.style)]
        await press(pilot, "q")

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
        after["reverse"] = [text.plain[s.start:s.end] for s in text.spans if "reverse" in str(s.style)]
        await press(pilot, "q")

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
        notes = []
        monkeypatch.setattr(app, "notify", lambda msg, **kw: notes.append(msg))
        await press(pilot, "K")
        seen["notes"] = notes
        seen["over"] = app.over and not app.sc.done
        await press(pilot, "enter")

    scripted(monkeypatch, [lambda app, pilot: press(pilot, "enter"), script, quit_bracket])
    FT.play(state, args_for(tmp_path))
    assert seen["notes"] == [FT.NO_KEEP_GOING] and FT.NO_KEEP_GOING == "A tournament match ends at its outcome"
    assert seen["over"]
    assert state.winner == state.match(0, 0)["slots"][0]
    log = (state.match_folder(0, 0) / F.LOG_FILE).read_text(encoding="utf-8")
    assert "Red win: everyone left standing is with them. Enter: back to the bracket." in log


async def quit_bracket(app, pilot):
    await press(pilot, "q")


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
        await press(pilot, "q")

    apps = scripted(monkeypatch, [resume_auto, nothing, look])
    assert FT.play(state, args_for(tmp_path)) == 0
    assert [type(a).__name__ for a in apps] == ["TournamentApp", "MatchApp", "TournamentApp"]
    assert state.winner in ("Aida Grassi", "Zoie Ross")
    assert final["sub"] == f"{state.winner} wins the tournament"
    assert final["paused"] is False  # resumed in the first bracket, still so after the match


def test_a_tournament_starts_paused(tmp_path, monkeypatch):
    state = new_state(tmp_path, FOUR[:2], auto=["Aida Grassi", "Zoie Ross"])
    seen = {}

    async def look(app, pilot):
        seen["start"] = (app.paused, app.timer, str(app.query_one("#brmsg").render()))
        await pilot.pause(0.2)
        seen["still"] = not exited(app)
        await press(pilot, "p")
        seen["resumed"] = (app.paused, app.timer is not None)
        await press(pilot, "p")
        seen["again"] = (app.paused, app.timer)
        await press(pilot, "q")

    scripted(monkeypatch, [look])
    app = FT.TournamentApp(state, delay=5)
    monkeypatch.setattr(FT, "TournamentApp", lambda st, **kw: app)
    FT.play(state, args_for(tmp_path))
    assert seen["start"] == (True, None, "Auto-play paused: Enter plays the next match, p resumes")
    assert seen["still"] and seen["resumed"] == (False, True) and seen["again"] == (True, None)


def test_paused_carries_into_the_match_and_waits_for_enter(tmp_path, monkeypatch):
    state = new_state(tmp_path, FOUR, auto=["Aida Grassi", "Zoie Ross", "Pete Rammer", "Lola Corredor"])
    seen = {}

    async def match(app, pilot):
        seen["paused"] = app.auto_paused
        down(app, app.match.names[1])
        app.scenario_tick()
        await until(pilot, lambda: app.over and app.sc.outcome)
        await pilot.pause(0.2)
        seen["stayed"] = not exited(app)  # all on the AI, but paused: Enter goes back
        await press(pilot, "enter")

    async def look(app, pilot):
        seen["bracket"] = (app.paused, app.timer)
        await press(pilot, "q")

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
        await press(pilot, "q")

    real = FT.match_app

    def slow(st, si, mi, args, **kw):
        app = real(st, si, mi, args, **kw)
        app.delay = 30  # p lands before the AI plays
        return app

    monkeypatch.setattr(FT, "match_app", slow)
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
        people.highlighted = [people.get_option_at_index(i).id for i in range(people.option_count)].index("Zoie Ross")
        await press(pilot, "a")
        seen["timer"] = app.timer
        seen["control"] = T.TournamentState.load(app.state.folder).control["Zoie Ross"]
        await pilot.pause(0.2)
        seen["still"] = not exited(app)
        await press(pilot, "enter")

    async def match(app, pilot):
        seen["auto"] = set(app.auto)
        await press(pilot, "ctrl+q")

    apps = scripted(monkeypatch, [take, match])
    app = FT.TournamentApp(state, delay=2)
    monkeypatch.setattr(FT, "TournamentApp", lambda st, **kw: app)
    FT.play(state, args_for(tmp_path))
    assert seen["armed"] and seen["timer"] is None and seen["control"] == "player" and seen["still"]
    assert seen["auto"] == {"Aida Grassi"}
    assert type(apps[1]).__name__ == "MatchApp"


def test_a_toggles_everyone(tmp_path, monkeypatch):
    state = new_state(tmp_path, FOUR, auto=["Aida Grassi"])

    async def script(app, pilot):
        await press(pilot, "A")
        assert all(v == "ai" for v in app.state.control.values())
        assert app.timer is None  # paused: no automatic start
        await press(pilot, "A")
        assert all(v == "player" for v in app.state.control.values())
        await press(pilot, "q")

    scripted(monkeypatch, [script])
    FT.play(state, args_for(tmp_path, "--delay", "5"))
    assert set(T.TournamentState.load(state.folder).control.values()) == {"player"}


def test_taking_over_mid_match(tmp_path, monkeypatch):
    state = new_state(tmp_path, FOUR, auto=["Aida Grassi", "Zoie Ross", "Pete Rammer", "Lola Corredor"], round_limit=2)
    seen = {}

    async def take(app, pilot):
        name = app.actor["name"]
        seen["name"] = name
        await press(pilot, "A")
        seen["auto"] = name in app.auto
        seen["saved"] = T.TournamentState.load(app.match.state.folder).control[name]
        winner = app.match.names.index(name)
        down(app, app.match.names[1 - winner])
        app.scenario_tick()
        await until(pilot, lambda: app.over and app.sc.outcome)
        await pilot.pause(0.1)
        seen["stayed"] = not exited(app)  # taken back: no automatic return
        await press(pilot, "enter")

    async def final(app, pilot):
        seen["final_auto"] = set(app.auto)
        seen["final_names"] = list(app.match.names)
        await press(pilot, "ctrl+q")

    apps = scripted(monkeypatch, [resume_auto, take, nothing, nothing, lambda a, p: press(p, "enter"), final])
    # the first match: a long AI delay, so A lands on the first participant's turn before the AI plays it
    real = FT.match_app

    def slow_first(st, si, mi, args, **kw):
        app = real(st, si, mi, args, **kw)
        if (si, mi) == (0, 0):
            app.delay = 30
        return app

    monkeypatch.setattr(FT, "match_app", slow_first)
    FT.play(state, args_for(tmp_path))
    assert seen["auto"] is False and seen["saved"] == "player" and seen["stayed"]
    assert seen["name"] in seen["final_names"] and seen["name"] not in seen["final_auto"]
    assert [type(a).__name__ for a in apps][:2] == ["TournamentApp", "MatchApp"]


def test_side_locked_ai_free(tmp_path, monkeypatch):
    state = new_state(tmp_path, FOUR[:2])
    seen = {}

    async def script(app, pilot):
        name = app.match.names[0]
        await press(pilot, "g")
        screen = app.screen
        assert isinstance(screen, FT.MatchSidesScreen)
        box = next(b for b in screen.query(F.TickBox) if b.name == name)
        box.value = True
        await settled(pilot)
        seen["control"] = T.TournamentState.load(app.match.state.folder).control[name]
        notes = []
        monkeypatch.setattr(app, "notify", lambda msg, **kw: notes.append(msg))
        field = next(i for i in screen.query(F.Input) if i.name == name)
        field.value = "elsewhere"
        await until(pilot, lambda: notes)
        await settled(pilot)
        seen["notes"] = notes
        seen["field"] = field.value
        seen["side"] = app.sides.get(name)
        await press(pilot, "escape")
        await press(pilot, "ctrl+q")

    scripted(monkeypatch, [lambda app, pilot: press(pilot, "enter"), script])
    FT.play(state, args_for(tmp_path))
    assert seen["control"] == "ai"
    assert seen["notes"] == [FT.SIDES_LOCKED] and FT.SIDES_LOCKED == "sides are set by the match"
    assert seen["field"] == "red" and seen["side"] == "red"


# =========================================================================== quit and resume


def test_quit_between_matches_and_resume(tmp_path, monkeypatch):
    state = new_state(tmp_path, FOUR)
    seen = {}

    async def look(app, pilot):
        seen["next"] = app.state.next_match()
        seen["text"] = FT.bracket_text(app.state, 0).plain
        await press(pilot, "q")

    scripted(monkeypatch, [lambda app, pilot: press(pilot, "enter"), win_match(1), quit_bracket, look])
    FT.play(state, args_for(tmp_path))
    monkeypatch.setattr(sys, "argv", ["fight", "--resume", str(state.folder), "--logs", str(tmp_path / "logs")])
    assert F.main() == 0
    first = state.match(0, 0)
    assert seen["next"] == (0, 1) and "✓ " + first["slots"][1] in seen["text"]


def test_quit_mid_match_and_resume(tmp_path, monkeypatch):
    state = new_state(tmp_path, FOUR[:2])
    seen = {}

    async def first(app, pilot):
        seen["names"] = list(app.match.names)
        await press(pilot, "ctrl+q")

    async def resumed(app, pilot):
        seen["resumed"] = type(app).__name__
        seen["chars"] = sorted(c["name"] for c in app.chars)
        await win_match(0)(app, pilot)

    scripted(monkeypatch, [lambda app, pilot: press(pilot, "enter"), first, resumed, quit_bracket])
    FT.play(state, args_for(tmp_path))
    assert T.TournamentState.load(state.folder).current == [0, 0]
    monkeypatch.setattr(sys, "argv", ["fight", "--resume", str(state.folder), "--logs", str(tmp_path / "logs"),
                                      "--delay", "0", "--motion", "off", "--callouts", "off"])
    assert F.main() == 0
    back = T.TournamentState.load(state.folder)
    assert seen["resumed"] == "MatchApp" and seen["chars"] == sorted(seen["names"])
    assert back.winner == seen["names"][0] and back.current is None


def test_resumed_with_the_latest_control(tmp_path, monkeypatch):
    state = new_state(tmp_path, FOUR[:2])
    seen = {}

    async def toggle(app, pilot):
        await press(pilot, "a")
        await press(pilot, "q")

    async def look(app, pilot):
        seen["control"] = dict(app.state.control)
        app.timer and app.timer.stop()
        await press(pilot, "q")

    scripted(monkeypatch, [toggle, look])
    FT.play(state, args_for(tmp_path, "--delay", "5"))
    first = state.remaining()[0]
    monkeypatch.setattr(sys, "argv", ["fight", "--resume", str(state.folder), "--logs", str(tmp_path / "logs")])
    F.main()
    assert seen["control"][first] == "ai"


def test_unknown_auto_name(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["fight", "--tournament", "back_alley_cup", "--auto", "Nobody",
                                      "--logs", str(tmp_path / "logs")])
    with pytest.raises(SystemExit):
        F.main()
    assert "--auto 'Nobody': not the name of a participant" in capsys.readouterr().err
