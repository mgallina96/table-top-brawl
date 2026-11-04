"""The runs drawn as Textual draws them (web-campaign-tournament, "The runs drawn as Textual draws them").

Each screen is built twice alike (the same files, seeds and keys): once in Textual under the adapter (TournamentApp,
PartyApp, CampaignApp, MatchApp, StepApp), once on the web host (the layout engine and the renderer). Every named
widget's region equals the layout engine's rectangle for its id, and every cell of the screen equals Textual's.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

from fights import fight as F
from fights.engine import campaign as C
from fights.engine import paths
from fights.engine import resolve as R
from fights.engine import tournament as T
from fights.present import campaign as PC
from fights.present import tournament as PT
from fights.present.presenter import Presenter, Program
from fights.ui.fight import campaign as FC
from fights.ui.fight import tournament as FT
from fights.web import host as WH
from parity import differences, report, textual_cells, widget_name
from tui import press, settled, until

pytestmark = pytest.mark.tui_fight

SIZES = [(160, 45), (120, 40), (100, 30)]
CUP = paths.DATA / "tournaments" / "back_alley_cup.json"
ROBIN = paths.DATA / "tournaments" / "round_robin_cup.json"
NIGHT = paths.DATA / "campaigns" / "fixture_night.json"
SKIP_REGIONS = {"header", "footer"}  # their regions are the screen's edges in both; their cells are compared


class One(Program):
    """The web host's program of one presenter (no app-level keys: the runs' screens have their own)."""

    TITLE = "Brawl"
    BINDINGS = ()

    def __init__(self, presenter: Presenter, bindings=()) -> None:
        self.presenter = presenter
        self.BINDINGS = tuple(bindings)

    def first(self) -> Presenter:
        return self.presenter


def textual(app, size, keys=(), *, after=None) -> tuple[list, dict]:
    """The app's screen as cells after `keys` (then `after(app)`), and each named widget's region."""
    out = {}

    async def go():
        async with app.run_test(size=size) as pilot:
            await until(pilot, lambda: app.ready)
            await settled(pilot)
            for k in keys:
                await press(pilot, k)
            if after is not None:
                after(app)
                await settled(pilot)
            await settled(pilot)
            out["cells"] = textual_cells(app)
            out["regions"] = {
                widget_name(w): tuple(w.region) for w in app.screen.walk_children() if widget_name(w) is not None
            }
        if hasattr(app, "fight"):
            app.fight.close()

    asyncio.run(go())
    return out["cells"], out["regions"]


def web(program: Program, size, keys=(), *, after=None) -> tuple[list, object]:
    """The program's screen on the web host after `keys` (then `after(session)`): its cells and its layout."""
    session = WH.Session(program, size)
    for k in keys:
        session.handle({"type": "key", "key": k})
    if after is not None:
        after(session)
        session.changed()
    grid, layout = session.draw()
    return grid.cells, layout


def same_screen(want, got, *, regions: bool = True) -> None:
    """Every named widget's region equals the layout's rectangle (`regions`), and every cell is Textual's.

    A fight's regions aren't compared (web-fight's parity holds its cells; the roster's text sits in a stable gutter
    Textual measures a cell narrower, which draws nothing), nor its log's scrollbar thumb: a headless Textual wraps a
    long intro line at an 80-column console where the kit wraps it at the log's width (web-fight's pitfall), so the
    thumb's eighths differ by one.
    """
    want_cells, regions_of = want
    got_cells, layout = got
    for name, region in regions_of.items() if regions else ():
        if name in SKIP_REGIONS:
            continue
        laid = layout.of(name)
        if laid is None:
            continue  # a widget the kit draws as part of another (a list pane's list is the pane)
        assert tuple(laid.region) == region, (name, tuple(laid.region), region)
    diffs = differences(want_cells, got_cells)
    log = layout.of("log")
    if not regions and log is not None and log.scrollbar is not None:  # a fight's log: its thumb aside (see below)
        bar = log.scrollbar
        diffs = [d for d in diffs if not bar.contains(d[0], d[1])]
    assert not diffs, report(want_cells, got_cells, limit=20)


# =========================================================================== the bracket


def cup_after_first(folder, path=CUP, *, seed=7) -> T.TournamentState:
    """The cup started in `folder` (seeded), its first match won by its first slot with a third of their HP left."""
    state = T.TournamentState.start(folder, T.load_tournament(path), seed=seed)
    winner, loser = state.match(0, 0)["slots"]
    win_id, lose_id = state.find(winner), state.find(loser)
    _, top = PT.fighter_hp(state, win_id)
    status = R.fresh_status(R.read_json(Path(state.sheet_for(win_id)), [])) | {"hp": top // 3}
    outcome = {"type": "last_side", "text": "Red win: red walks out of the pit"}
    state.record_result(0, 0, winner, outcome, {win_id: status, lose_id: {**status, "hp": -5}})
    return state


@pytest.mark.parametrize("size", SIZES, ids=lambda s: f"{s[0]}x{s[1]}")
def test_the_bracket_at_three_sizes(tmp_path, size):
    """ "The bracket at three sizes": the Back Alley Cup after its first match."""
    want = textual(FT.TournamentApp(cup_after_first(tmp_path / "a"), countdown=3600), size)
    got = web(One(PT.Bracket(cup_after_first(tmp_path / "b"), countdown=3600)), size)
    same_screen(want, got)


def test_the_bracket_with_its_countdown(tmp_path):
    """The countdown line under the bracket, every fighter on the AI and auto-play resumed."""

    def all_ai(folder):
        state = cup_after_first(folder)
        for fid in state.fighters_in():
            state.set_control(fid, T.AI)
        return state

    want = textual(FT.TournamentApp(all_ai(tmp_path / "a"), countdown=3600), (160, 45), ("p",))
    got = web(One(PT.Bracket(all_ai(tmp_path / "b"), countdown=3600)), (160, 45), ("p",))
    assert "starts in 3600 s" in "".join(c.char for c in got[0][-2])
    same_screen(want, got)


def test_the_round_robin_and_its_second_matchday(tmp_path):
    """The Round Robin Cup's table and its matchday 2 (`right`)."""
    want = textual(
        FT.TournamentApp(T.TournamentState.start(tmp_path / "a", T.load_tournament(ROBIN), seed=7), countdown=3600),
        (160, 45),
        ("right",),
    )
    got = web(
        One(PT.Bracket(T.TournamentState.start(tmp_path / "b", T.load_tournament(ROBIN), seed=7), countdown=3600)),
        (160, 45),
        ("right",),
    )
    same_screen(want, got)


def big_cup(tmp_path) -> str:
    """A knockout of 32 participants (five stages): the fixtures' sheets, then wolves."""
    sheets = ["aida_grassi", "zoie_ross", "pete_rammer", "lola_corredor", "luz_avalos"]
    people = [{"sheet": f"fighters/{s}.json"} for s in sheets] + [{"creature": "wolf"}] * 27
    path = tmp_path / "big_cup.json"
    path.write_text(
        json.dumps({"name": "Big Cup", "seed": 3, "participants": people, "rounds": ["tournament_duel"] * 5}),
        encoding="utf-8",
    )
    return str(path)


def test_a_bracket_wider_than_its_pane(tmp_path):
    """ "A bracket wider than its pane": five stages at 100x30, the row cut at the pane's border."""
    cup = big_cup(tmp_path)
    want = textual(
        FT.TournamentApp(T.TournamentState.start(tmp_path / "a", T.load_tournament(cup), seed=3), countdown=3600),
        (100, 30),
    )
    got = web(
        One(PT.Bracket(T.TournamentState.start(tmp_path / "b", T.load_tournament(cup), seed=3), countdown=3600)),
        (100, 30),
    )
    same_screen(want, got)


# =========================================================================== the party picker and the campaign


def test_the_party_picker_with_a_message(tmp_path):
    """Fixture Night's party picker with Aida Grassi picked and the message of an Enter too soon."""
    record = C.load_campaign(NIGHT)
    keys = ("space", "enter")
    want = textual(FC.PartyApp(record, paths.DATA / "fighters"), (160, 45), keys)
    picker = PC.PartyPicker(record, paths.DATA / "fighters")
    got = web(picker, (160, 45), keys)
    assert picker.party.message.startswith("pick 1 more")
    same_screen(want, got)


def night_state(folder, *, dead: bool = False, ending: bool = False) -> C.CampaignState:
    """Fixture Night with Aida Grassi and Wolf after its first step (won; Wolf dead when `dead`; the ending)."""
    picks = [C.entry(p, paths.DATA) for p in ({"sheet": "fighters/aida_grassi.json"}, {"creature": "wolf"})]
    state = C.CampaignState.start(folder, C.load_campaign(NIGHT), picks)
    state.open_step(state.living())
    end = {n: state.fresh(n) for n in state.current["fighters"]}
    if dead:
        end["wolf"] = end["wolf"] | {"hp": -40}
    side, result = ("dogs", "win") if ending else ("players", "win")
    state.record_step({"side": side, "result": result, "text": "the dogs are done"}, end, {})
    return state


@pytest.mark.parametrize("case", ["dead", "ending"])
def test_the_campaign_screen(tmp_path, case):
    """ "The dead struck through" (Wolf dead after the first step), and the screen after the ending."""
    kw = {"dead": True} if case == "dead" else {"ending": True}
    want = textual(FC.CampaignApp(night_state(tmp_path / "a", **kw), tiles="dark"), (160, 45))
    camp = PC.Campaign(night_state(tmp_path / "b", **kw), tiles="dark")
    got = web(One(camp), (160, 45))
    if case == "dead":
        line = PC.fighter_line(camp.state, "wolf")
        assert "dead" in line.plain and "strike" in str(line.style)
    same_screen(want, got)


# =========================================================================== a match's and a step's fight


def args(tmp_path, n: int):
    return F.parser().parse_args(
        [
            "--logs",
            str(tmp_path / f"logs{n}"),
            "--delay",
            "0",
            "--motion",
            "off",
            "--callouts",
            "off",
            "--auto-place",
            "--seed",
            "3",
        ]
    )


def match_of(tmp_path, n: int) -> PT.MatchFight:
    state = T.TournamentState.start(tmp_path / f"cup{n}", T.load_tournament(CUP), seed=7)
    for fid in state.fighters_in():
        state.set_control(fid, T.PLAYER)
    return PT.match_fight(state, 0, 0, args(tmp_path, n), paused=True)


def test_a_matchs_fight(tmp_path):
    """A match's fight screen with its sub-title."""
    want = textual(FT.MatchApp(presenter=match_of(tmp_path, 1)), (160, 45))
    fight = match_of(tmp_path, 2)
    got = web(One(fight), (160, 45))
    assert fight.sub_title.startswith("Semifinal · Match 1 of 2  |  ")
    same_screen(want, got, regions=False)


def test_a_matchs_sides_screen(tmp_path):
    """The match's sides screen (`g`) over its fight; its locked side's refusal is the harness's test
    (test_tournament_screens' test_side_locked_ai_free)."""
    want = textual(FT.MatchApp(presenter=match_of(tmp_path, 1)), (160, 45), ("g",))
    got = web(One(match_of(tmp_path, 2)), (160, 45), ("g",))
    same_screen(want, got, regions=False)


def step_at_outcome(tmp_path, n: int) -> PC.StepFight:
    state = night_state(tmp_path / f"camp{n}")
    fight = PC.step_fight(state, state.living()[:2], args(tmp_path, n))
    fight.auto_paused = True  # the wolves wait: both screens show the fight as it starts
    return fight


def win(fight) -> None:
    for c in fight.chars:
        if R.fid(c) not in fight.step.names:
            R.st(c)["hp"] = 0
            R.st(c)["conditions"]["down"] = 1
    fight.session.save()
    fight.scenario_tick()


def test_a_steps_fight(tmp_path):
    """A campaign step's fight screen (its sub-title: the campaign and the step)."""
    want = textual(FC.StepApp(presenter=step_at_outcome(tmp_path, 1)), (160, 45))
    fight = step_at_outcome(tmp_path, 2)
    got = web(One(fight), (160, 45))
    assert fight.sub_title.startswith("Fixture Night · Wolves in the Park  |  ")
    same_screen(want, got, regions=False)
