"""The points tournaments on the screens (the bracket, a match, auto-play, the start menu's summaries), from the
points-tournaments spec's scenarios: the flow run on the presenter harness as in test_tournament_screens.py."""

from __future__ import annotations

import pytest

from fights.present.fight import setup as PF_SETUP
from fights.present.start import runs as PS_RUNS
from fights.engine import resolve as R
from fights.engine import schema as S
from fights.engine import tournament as T
from fights.present import kit as K
from fights.present import tournament as PT
from fight_harness import press, until
from test_points_tournaments import CREWS, WIN, duels, place, points, run, started, typed
from test_tournament_screens import args_for, columns, down, play, quit_bracket, scripted
from test_tournament_screens import _no_countdown  # noqa: F401  (an autouse fixture)

FFA, COURSE = "tournament_free_for_all", "tournament_course"


async def go(app, pilot):
    """The bracket: Enter, the next match."""
    await press(pilot, "enter")


def table(app) -> list[list[str]]:
    """The bracket's table, its rows as words (the heading line first)."""
    return [line.split() for line in str(app.query_one("#table").render()).split("\n")[2:]]


def fall(*order: str):
    """A match script: the entrants named fall one turn after another, then Enter at the outcome."""

    async def script(app, pilot):
        for name in order:
            for fid in app.match.fighters[name]:
                down(app, fid)
            app.turn_no += 1
            app.scenario_tick()
        await until(pilot, lambda: app.over and app.sc.outcome)
        await press(pilot, "enter")

    return script


def log_of(state, si=0, mi=0) -> str:
    return (state.match_folder(si, mi) / PF_SETUP.LOG_FILE).read_text(encoding="utf-8")


async def finishes(app, _pilot) -> None:
    """The runner is on the finish line at the end of their turn."""
    runner = app.chars[0]
    app.session.set_status(runner, R.st(runner) | {"position": [9, 1]})
    app.cross_the_line(runner)


# =========================================================================== the bracket


def test_after_a_free_for_all(tmp_path, monkeypatch):
    state = started(tmp_path, points("free_for_all", 4, [FFA] * 2))
    a, b, c, d = state.entrant_names()
    seen = {}

    async def look(app, pilot):
        seen["table"], seen["now"], seen["sub"] = table(app), columns(app), app.sub_title
        await press(pilot, "left")
        seen["before"] = columns(app)
        seen["keys"] = {x.key: x.description for x in app.BINDINGS}
        await press(pilot, "left")
        seen["first"] = columns(app)
        await press(pilot, "right")
        seen["back"] = columns(app)
        await press(pilot, "ctrl+q")

    scripted(monkeypatch, [go, fall(b, d, a), look])
    play(state, args_for(tmp_path))
    assert seen["table"][0] == ["R1", "Pts"]
    assert seen["table"][1] == ["1.", *c.split(), "3", "3"] and seen["table"][4] == ["4.", *b.split(), "0", "0"]
    (now,) = seen["now"]
    assert now.startswith("Round 2 of 2 · Free for all") and "Tournament Free for All" in now and "next" in now
    assert seen["sub"].startswith("Next: free for all, 4 fighters")
    (before,) = seen["before"]
    lines = [line.split() for line in before.split("\n")]
    assert before.startswith("Round 1 of 2 · Free for all")
    assert ["1.", *c.split(), "3", "pts"] in lines and ["2.", *a.split(), "2", "pts"] in lines
    assert ["3.", *d.split(), "1", "pt"] in lines and ["4.", *b.split(), "0", "pts"] in lines
    assert seen["first"] == seen["before"] and seen["back"] == seen["now"]
    assert (seen["keys"]["left"], seen["keys"]["right"]) == ("Round before", "Round after")


def test_between_runs(tmp_path):
    state = started(tmp_path, points("agility", 4, [COURSE] * 2))
    for mi, turns in enumerate((6, None)):
        state.record_run(0, mi, turns, WIN, {})
    names = [m["slots"][0] for m in state.stages[0]["matches"]]
    bracket = PT.Bracket(state)
    lines = PT.stage_columns(state)[0].plain.split("\n")
    assert f"  {names[0]}  6 turns" in lines and f"  {names[1]}  didn't finish" in lines
    assert f"  {names[2]}  next" in lines and f"  {names[3]}" in lines
    assert all(r["rounds"] == [] and r["points"] == 0 for r in state.points_table())
    assert bracket.sub_title.startswith(f"Next: {names[2]} runs")
    for mi, turns in ((2, 5), (3, 9)):
        state.record_run(0, mi, turns, WIN, {})
    over = PT.bracket_text(state, 0).plain.split("\n")
    assert over[-4:] == [
        f"✓ {names[2]}  5 turns  3 pts",
        f"  {names[0]}  6 turns  2 pts",
        f"  {names[3]}  9 turns  1 pt",
        f"  {names[1]}  didn't finish  0 pts",
    ]


def test_the_round_is_under_the_table(tmp_path):
    """Beside it, a window of the usual width cut the runners' turns off."""
    bracket = PT.Bracket(started(tmp_path, points("agility", 4, [COURSE] * 2)))
    (stages,) = [c for c in K.walk(bracket.view()) if getattr(c, "id", None) == "stagerow"]
    assert isinstance(stages, K.Column) and [c.id for c in stages.children] == ["table", "stage0"]


def test_duels_and_drawn_teams_in_the_bracket(tmp_path):
    rounds = [typed("duel"), typed("random_teams", team_size=2, high_risk=1), typed("free_for_all")]
    bye = PT.bracket_text(started(tmp_path, points("mixed", 5, [typed("duel")]), "odd"), 0).plain
    assert any(f"\n  bye: {e['name']}" in bye for e in started(tmp_path, points("mixed", 5, [typed("duel")]), "odd2").record["entrants"])
    state = started(tmp_path, points("mixed", 6, rounds))
    shown = PT.bracket_text(state, 0).plain
    assert shown.startswith("Round 1 of 3 · Duels") and "bye" not in shown
    a, b = state.match(0, 0)["slots"]
    assert PT.Bracket(state).sub_title.startswith(f"Next: {a} vs {b}")
    duels(state)
    assert f"✓ {a}  {T.pot(6) // 3} pts" in PT.bracket_text(state, 0).plain
    teams = PT.bracket_text(state, 1).plain
    assert teams.startswith("Round 2 of 3 · Random teams · high risk")
    for t in state.stages[1]["teams"]:
        assert t["name"] in teams and all(state.name_of(n) in teams for n in t["members"])
    assert PT.Bracket(state).sub_title.startswith("Next: random teams, 6 fighters")
    later = PT.bracket_text(state, 2).plain
    assert later == "Round 3 of 3 · Free for all\n\n  Tournament Free for All"
    place(state, ["Team One", "Team Two", "Team Three"])
    assert "1. Team One" in PT.bracket_text(state, 1).plain and "pts each" in PT.bracket_text(state, 1).plain


def test_a_skipped_round(tmp_path):
    state = started(tmp_path, points("mixed", 2, [typed("free_for_all")] * 2))
    a, b = state.entrant_names()
    dead = R.fresh_status(R.load(state.sheet_for(state.members(b)[0]))) | {"hp": -99}
    place(state, [a, b], {state.members(b)[0]: dead})
    assert state.winner == a and "skipped" in PT.bracket_text(state, 1).plain
    assert PT.points_text(state).plain.split("\n")[3].split()[-3:] == ["1", "-", "1"]


# =========================================================================== a match


def test_a_lone_runner(tmp_path, monkeypatch):
    rounds = [typed("free_for_all"), typed("free_for_all"), typed("agility"), typed("duel"), typed("duel")]
    state = started(tmp_path, points("mixed", 6, rounds))
    place(state, state.entrant_names())
    place(state, state.entrant_names())
    state.record_run(2, 0, 5, WIN, {})
    runner = state.match(2, 1)["slots"][0]
    seen = {}

    async def look(app, pilot):
        seen["chars"] = [c["name"] for c in app.chars]
        seen["sub"] = app.sub_title
        app.action_keep_going()
        seen["said"] = app.harness.notifications[-1]
        app.sc.round = 7
        await finishes(app, pilot)
        await until(pilot, lambda: app.over and app.sc.outcome)
        await press(pilot, "u")
        seen["undo"] = app.harness.notifications[-1]
        await press(pilot, "enter")

    scripted(monkeypatch, [go, look, quit_bracket])
    play(state, args_for(tmp_path))
    assert seen["chars"] == [runner] and seen["sub"].startswith("Round 3 of 5 · Agility · Run 2 of 6")
    assert seen["said"] == (PT.NO_KEEP_GOING, "warning")
    assert seen["undo"] == ("The match is recorded: it can't be taken back", "warning")
    m = state.match(2, 1)
    assert m["turns"] == 7 and m["how"] == "finish" and m["winner"] is None and state.next_match() == (2, 2)
    assert f"Run 2 of 6: {runner}" in log_of(state, 2, 1)


@pytest.mark.parametrize(("limit", "last"), [(None, T.RUN_LIMIT), (3, 3)])
def test_lost_on_the_roofs(tmp_path, monkeypatch, limit, last):
    over = {"round_limit": limit} if limit else {}
    state = started(tmp_path, points("agility", 2, **over))
    seen = {}

    async def lost(app, pilot):
        app.sc.round = last
        app.scenario_tick(round_started=True)
        seen["at the limit"] = app.sc.outcome
        app.sc.round = last + 1
        app.scenario_tick(round_started=True)
        await until(pilot, lambda: app.over and app.sc.outcome)
        await press(pilot, "enter")

    scripted(monkeypatch, [go, lost, quit_bracket])
    play(state, args_for(tmp_path))
    m = state.match(0, 0)
    assert seen["at the limit"] is None
    assert T.decided(m) and m["turns"] is None and m["how"] == T.TIME_UP and state.next_match() == (0, 1)


@pytest.mark.parametrize(("kind", "scenario", "stalls"), [("agility", COURSE, False), ("free_for_all", FFA, True)])
def test_running_is_no_stall(tmp_path, monkeypatch, kind, scenario, stalls):
    """Three quiet rounds: a lone runner has nobody to fight, so nothing is said (the clock still counts for the AI)."""
    state = started(tmp_path, points(kind, 3, [scenario]))
    seen = {}

    async def quiet(app, pilot):
        for _ in range(3 * len(app.order)):
            app.autoplay.note_stall(app.autoplay.stall_view())
        seen["quiet"] = app.stall.quiet
        seen["said"] = [n[0] for n in app.harness.notifications if "has stalled" in n[0]]
        await press(pilot, "ctrl+q")

    scripted(monkeypatch, [go, quiet])
    play(state, args_for(tmp_path))
    assert seen["quiet"] == 3 and bool(seen["said"]) is stalls
    assert ("has stalled" in log_of(state)) is stalls


def test_a_runner_goes_down(tmp_path, monkeypatch):
    state = started(tmp_path, points("agility", 2))

    async def falls(app, pilot):
        down(app, app.match.names[0])
        app.scenario_tick()
        await until(pilot, lambda: app.over and app.sc.outcome)
        await press(pilot, "enter")

    scripted(monkeypatch, [go, falls, quit_bracket])
    play(state, args_for(tmp_path))
    assert T.decided(state.match(0, 0)) and state.match(0, 0)["turns"] is None


def test_a_free_for_alls_intro_and_places(tmp_path, monkeypatch):
    state = started(tmp_path, points("free_for_all", 4, [FFA] * 2))
    a, b, c, d = state.entrant_names()
    seen = {}

    async def script(app, pilot):
        seen["sub"], seen["sides"] = app.sub_title, dict(app.sides)
        await fall(b, d, a)(app, pilot)

    scripted(monkeypatch, [go, script, quit_bracket])
    play(state, args_for(tmp_path))
    assert seen["sub"].startswith("Round 1 of 2 · Free for all  |  Scenario: Tournament Free for All")
    assert len(set(seen["sides"].values())) == 4
    log = log_of(state)
    assert all(name in log.split("Free for all: ", 1)[1].split("\n")[0] for name in (a, b, c, d))
    assert f"Places and points: 1. {c} 3, 2. {a} 2, 3. {d} 1, 4. {b} 0." in log
    assert state.stages[0]["points"] == {a: 2, b: 0, c: 3, d: 1}


def test_drawn_teams_in_the_intro(tmp_path, monkeypatch):
    state = started(tmp_path, points("mixed", 4, [typed("random_teams", team_size=2), typed("duel")]))
    scripted(monkeypatch, [go, quit_bracket])
    play(state, args_for(tmp_path))
    intro = log_of(state)
    for t in state.stages[0]["teams"]:
        assert f"{t['name']} ({', '.join(state.name_of(n) for n in t['members'])})" in intro


def test_time(tmp_path, monkeypatch):
    """A free for all at its round limit: the referee's call, the two still standing by their share of HP."""
    state = started(tmp_path, points("free_for_all", 4, [FFA] * 2, round_limit=3))
    a, b, c, d = state.entrant_names()

    async def script(app, pilot):
        for name, left in ((a, 20), (c, 10)):
            fighter = app.by_name(name)
            app.session.set_status(fighter, R.st(fighter) | {"hp": left, "max_hp": 30})
        for name in (b, d):
            down(app, name)
            app.turn_no += 1
            app.scenario_tick()
        assert app.sc.outcome is None
        app.sc.round = 4
        app.scenario_tick(round_started=True)
        await until(pilot, lambda: app.over and app.sc.outcome)
        await press(pilot, "enter")

    scripted(monkeypatch, [go, script, quit_bracket])
    play(state, args_for(tmp_path))
    assert state.stages[0]["points"] == {b: 0, d: 1, c: 2, a: 3}
    assert T.REFEREE_TEXT in state.match(0, 0)["text"] and "the referee's call" in PT.bracket_text(state, 0).plain


def test_teams_at_once(tmp_path, monkeypatch):
    state = started(tmp_path, points("free_for_all", rounds=[FFA] * 2, teams=CREWS))

    async def script(app, pilot):
        first = app.match.fighters["Night Shift"][0]
        down(app, first)
        app.scenario_tick()
        app.turn_no += 1
        await fall("The Pack", "Regulars")(app, pilot)

    scripted(monkeypatch, [go, script, quit_bracket])
    play(state, args_for(tmp_path))
    assert state.stages[0]["points"] == {"The Pack": 0, "Regulars": 1, "Night Shift": 2}


def test_fallen_resumed_and_taken_back(tmp_path, monkeypatch):
    state = started(tmp_path, points("free_for_all", 4, [FFA] * 2))
    names = state.entrant_names()
    seen = {}

    async def first(app, pilot):
        for name in names[:2]:
            down(app, name)
            app.turn_no += 1
            app.scenario_tick()
        seen["fallen"] = [f["id"] for f in app.sc.fallen]
        app.save_settings()
        await press(pilot, "ctrl+q")

    async def resumed(app, pilot):
        seen["resumed"] = [f["id"] for f in app.sc.fallen]
        await press(pilot, "ctrl+q")

    scripted(monkeypatch, [go, first, resumed])
    play(state, args_for(tmp_path))
    play(T.TournamentState.load(state.folder), args_for(tmp_path))
    assert seen["fallen"] == [state.members(n)[0] for n in names[:2]] == seen["resumed"]


def test_a_fall_taken_back(tmp_path, monkeypatch):
    state = started(tmp_path, points("free_for_all", 3, [FFA] * 2))
    seen = {}

    async def script(app, pilot):
        before = app.turn_no
        victim = next(c for c in app.chars if c is not app.actor)
        app.action_id = "wait"
        app.action_act()
        # the turn just played leaves the victim down (as its blow would)
        seen["victim"] = R.fid(victim)
        down(app, seen["victim"])
        app.sc.note_fallen(app.chars, app.sides, app.turn_no)
        seen["fell"] = [f["id"] for f in app.sc.fallen]
        await until(pilot, lambda: app.turn_no > before)
        await press(pilot, "u")
        seen["undone"] = list(app.sc.fallen)
        await press(pilot, "ctrl+q")

    scripted(monkeypatch, [go, script])
    play(state, args_for(tmp_path))
    assert seen["fell"] == [seen["victim"]] and seen["undone"] == []


def test_finished_off_after_the_outcome(tmp_path, monkeypatch):
    """A high-risk free for all: the places are those at the outcome, whatever the extra turns do."""
    rounds = [{"scenario": FFA, "high_risk": 1}, FFA]
    state = started(tmp_path, points("free_for_all", 4, rounds))
    a, b, c, d = state.entrant_names()

    async def script(app, pilot):
        for name in (b, d, a):
            down(app, name)
            app.turn_no += 1
            app.scenario_tick()
        assert app.sc.aftermath is not None and not app.over
        fid = app.match.fighters[c][0]
        app.session.set_status(app.by_id(fid), R.st(app.by_id(fid)) | {"hp": -99, "conditions": {"down": None}})
        app.end_aftermath()
        await until(pilot, lambda: app.over)
        await press(pilot, "enter")

    scripted(monkeypatch, [go, script, quit_bracket])
    play(state, args_for(tmp_path))
    assert state.stages[0]["points"] == {b: 0, d: 1, a: 2, c: 3}
    assert state.killed == state.members(c) and c not in state.match(1, 0)["slots"]


def test_all_on_auto(tmp_path, monkeypatch):
    """A mixed tournament with a round of each type plays itself to its winner after one `p`."""
    rounds = [typed("free_for_all"), typed("duel"), typed("agility"), typed("random_teams", team_size=2)]
    data = points("mixed", 4, rounds, round_limit=1, full_recovery=True)
    state = started(tmp_path, data)
    for f in state.fighter_records():
        state.set_control(f["id"], T.AI)
    pressed = []

    async def auto(app, pilot):
        if isinstance(app, PT.Bracket):
            if app.state.winner:
                await press(pilot, "ctrl+q")
            elif not pressed:
                pressed.append("p")
                await press(pilot, "p")

    scripted(monkeypatch, [auto] * 40)
    play(state, args_for(tmp_path))
    assert state.winner in state.entrant_names() and pressed == ["p"]
    assert [s["type"] for s in state.stages] == ["free_for_all", "duel", "agility", "random_teams"]
    assert [len(s["matches"]) for s in state.stages] == [1, 2, 4, 1]
    assert all(set(s["points"]) == set(state.entrant_names()) for s in state.stages)


def test_the_ai_runs_alone(tmp_path, monkeypatch):
    """A runner on the AI plays the course through with nobody to fight, however many rounds it takes."""
    state = started(tmp_path, points("agility", 2), auto=["aida_grassi", "aria_calder"])
    seen = {}

    async def auto(app, pilot):
        if isinstance(app, PT.Bracket):
            await press(pilot, "ctrl+q" if app.state.winner else "p") if app.state.winner or not seen else None
        else:
            app.auto_streak = 10**6
            seen[app.match.index] = app.autoplay.auto_stop_reason()

    scripted(monkeypatch, [auto] * 8)
    play(state, args_for(tmp_path))
    assert seen == {0: None, 1: None} and state.winner
    assert all(m["turns"] and m["turns"] <= T.RUN_LIMIT for m in state.stages[0]["matches"])


@pytest.mark.parametrize("fmt", ["free_for_all", "mixed"])
def test_the_ai_plays_the_extra_round_alone(tmp_path, monkeypatch, fmt):
    """All on the AI, a high-risk match (a free for all, a duel) won by the last one standing: nothing pauses it."""
    high = {"scenario": FFA, "high_risk": 1} if fmt == "free_for_all" else typed("duel", high_risk=1)
    state = started(tmp_path, points(fmt, 2, [high]), auto=["aida_grassi", "aria_calder"])
    seen = {}

    async def auto(app, pilot):
        if isinstance(app, PT.Bracket):
            await press(pilot, "ctrl+q" if app.state.winner else "p")
            return
        down(app, app.match.names[1])
        app.scenario_tick()
        seen["extra"] = (list(app.sc.aftermath or ()) != [], app.autoplay.auto_stop_reason())

    scripted(monkeypatch, [auto] * 4)
    play(state, args_for(tmp_path))
    assert seen["extra"] == (True, None) and state.winner


# =========================================================================== the start menu


def test_in_the_start_menu(tmp_path):
    rec = T.load_tournament(T.find_tournament("points_mixed", R.TOURNAMENTS_PATH))
    shown = PS_RUNS.tournament_summary(rec).plain
    assert "mixed" in shown
    for kind, scenario in (("duel", "Tournament Duel"), ("agility", "Tournament Course")):
        assert any(S.TYPE_WORDS[kind] in line and scenario in line for line in shown.split("\n")), shown
    assert any("random teams" in line and "2" in line for line in shown.split("\n"))
    crews = T.load_tournament(T.find_tournament("points_teams", R.TOURNAMENTS_PATH))
    assert "teams free for all" in PS_RUNS.tournament_summary(crews).plain


def test_the_next_rounds_sub_title(tmp_path):
    """The sub-title names the next match and its round."""
    state = started(tmp_path, points("agility", 3, [COURSE] * 2))
    run(state, {e: 5 for e in state.entrant_names()})
    assert PT.Bracket(state).sub_title.endswith("(Round 2 of 2 · Agility)")
