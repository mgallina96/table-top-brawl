"""Tournaments and campaigns in the browser (web-campaign-tournament): `fight --web` with a tournament or a campaign,
the web start menu's tournaments and campaigns (the play loop handing over to their flows), the runs' logic free of
Textual, and the browser smoke tests.

The web host's `Session` is driven as the client drives it (its messages); the server isn't started: `serve` is
replaced by a function that keeps the program factory `fight --web` would serve. The start menu's loop runs on the
presenter harness (tests/present.py)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from fights import fight as F
from fights.engine import campaign as C
from fights.engine import resolve as R
from fights.engine import tournament as T
from fights.present import campaign as PC
from fights.present import tournament as PT
from fights.present.loop import PlayLoop
from fights.present.presenter import KeysPresenter
from fights.present.scenario import Slots
from fights.present.start import screens as PS
from fights.ui.fight import start as FS
from fights.web import host as WH
from fights.web import server as WEB
from present import Harness
from test_campaign_screens import NIGHT, new_state
from test_start_menu import highlight, menu_prompts, open_list
from test_web_fight import chromium, poll, served, web_main  # noqa: F401  fixtures

SIZE = (160, 45)


def key(session: WH.Session, *names: str) -> None:
    """Keys as the client sends them."""
    for name in names:
        session.handle({"type": "key", "key": name})


def down_foes(fight, keep: list[str]) -> None:
    """Every fighter but `keep` (ids) goes down; the objectives are checked."""
    for c in fight.chars:
        if R.fid(c) not in keep:
            R.st(c)["hp"] = 0
            R.st(c)["conditions"]["down"] = 1
    fight.session.save()
    fight.scenario_tick()


def play_loop(monkeypatch, tmp_path, *extra: str) -> Harness:
    """`fight --web`'s play loop on the harness, its logs in tmp_path."""
    monkeypatch.setattr(PT, "COUNTDOWN", 0)
    monkeypatch.setattr(sys, "argv", ["fight", "--logs", str(tmp_path / "logs"), "--auto-place", "--delay", "0",
                                      "--motion", "off", "--callouts", "off", *extra])
    p = F.parser()
    args = p.parse_args(sys.argv[1:])
    F.apply_setting(p, args)
    F._apply_paths(p, args)
    return Harness(PlayLoop(p, args), SIZE)


def pick_in(h: Harness, item: str, listing: str, name: str) -> None:
    """New's `item` (new_tournament, new_campaign), then `name` in its list, Enter."""
    highlight(h, item)
    h.press("enter")
    i = next(i for i, t in enumerate(h.options(listing)) if t.startswith(name))
    h.highlight(listing, h.option_ids(listing)[i])
    h.press("enter")


# =========================================================================== `fight --web` with a run


def test_a_cup_in_a_tab(monkeypatch, tmp_path, served):
    """"A cup in a tab": the bracket first, its pane titled with the cup, the first semifinal next, paused."""
    assert web_main(monkeypatch, tmp_path, "--tournament", "Back Alley Cup", "--auto-place", "--delay", "0") == 0
    session = WH.Session(served[0](), SIZE)
    bracket = session.presenter
    assert isinstance(bracket, PT.Bracket)
    regions = {r["id"]: r for r in session.view_message()["regions"]}
    assert {"stages", "people", "brmsg"} <= set(regions)
    assert session.layout().of("stages").node.comp.border_title == "Back Alley Cup (b)"
    first = bracket.state.match(0, 0)["slots"]
    text = PT.bracket_text(bracket.state, 0)
    assert [text.plain[s.start:s.end] for s in text.spans if "reverse" in str(s.style)] == ["  " + n for n in first]
    assert bracket.message == "Auto-play paused: Enter plays the next match, p resumes"


def test_from_the_bracket_to_a_match_and_back(monkeypatch, tmp_path, served):
    """"From the bracket to a match and back": the match's sub-title, then the bracket with its winner marked."""
    assert web_main(monkeypatch, tmp_path, "--tournament", "Back Alley Cup", "--auto-place", "--delay", "0",
                    "--motion", "off", "--callouts", "off") == 0
    session = WH.Session(served[0](), SIZE)
    state = session.presenter.state
    key(session, "enter")
    match = session.presenter
    assert isinstance(match, PT.MatchFight)
    assert match.sub_title.startswith("Semifinal · Match 1 of 2")
    winner = match.match.entrants[0]
    down_foes(match, match.match.fighters[winner])
    assert match.ended()
    key(session, "enter")
    bracket = session.presenter
    assert isinstance(bracket, PT.Bracket)
    text = PT.bracket_text(state, 0)
    assert "✓ " + winner in text.plain
    second = state.match(0, 1)["slots"]
    assert [text.plain[s.start:s.end] for s in text.spans if "reverse" in str(s.style)] == ["  " + n for n in second]


def test_a_campaign_in_a_tab(monkeypatch, tmp_path, served):
    """"A campaign in a tab": the party picker, Aida Grassi and Wolf added, then the campaign screen."""
    assert web_main(monkeypatch, tmp_path, "--campaign", "Fixture Night") == 0
    session = WH.Session(served[0](), SIZE)
    party = session.presenter
    assert isinstance(party, PC.Party)
    for name in ("Aida Grassi", "Wolf"):
        party.highlighted["cands"] = next(i for i, o in enumerate(party.options) if o["name"] == name)
        key(session, "space")
    key(session, "enter")
    camp = session.presenter
    assert isinstance(camp, PC.Campaign)
    story = PC.story_text(camp.state).plain
    lines = [PC.fighter_line(camp.state, n).plain for n in camp.state.party]
    assert "No steps played yet." in story
    assert lines[0].startswith("Aida Grassi") and "HP 30/30" in lines[0] and lines[1].startswith("Wolf")
    assert "Next: Dogs in the Alley" in PC.next_text(camp.state).plain


def test_a_world_still_waits(monkeypatch, tmp_path, served, capsys):
    """"A world still waits": the not-here-yet line, status 1, nothing served."""
    assert web_main(monkeypatch, tmp_path, "--world", "Ashford") == 1
    assert "Ashford isn't in the web version yet: run `uv run fight` for it" in capsys.readouterr().err
    assert served == []


def test_an_unknown_cup_is_the_command_lines_error(monkeypatch, tmp_path, served, capsys):
    """The errors `fight` gives, on stderr with its status: an unknown file, an `--auto` name not a participant."""
    with pytest.raises(SystemExit) as e:
        web_main(monkeypatch, tmp_path, "--tournament", "No Such Cup")
    assert e.value.code == 2 and "--tournament 'No Such Cup': no such file" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        web_main(monkeypatch, tmp_path, "--tournament", "Back Alley Cup", "--auto", "Nobody")
    assert "--auto 'Nobody': not the name of a participant" in capsys.readouterr().err
    assert served == []


# =========================================================================== the start menu's runs


def test_a_cup_from_the_menu(monkeypatch, tmp_path):
    """"A cup from the menu" and ui-presenters' "From the menu to a cup and back": the bracket, the first semifinal's
    MatchFight, the bracket again, then the home with the cup at the top of its Resume list."""
    h = play_loop(monkeypatch, tmp_path)
    pick_in(h, "new_tournament", "tourlist", "Back Alley Cup")
    bracket = h.presenter
    assert isinstance(bracket, PT.Bracket) and bracket.paused and bracket.message == PT.PAUSED_LINE
    h.press("enter")
    match = h.presenter
    assert isinstance(match, PT.MatchFight) and (match.match.stage, match.match.index) == (0, 0)
    down_foes(match, match.match.fighters[match.match.entrants[0]])
    h.press("enter")
    assert isinstance(h.presenter, PT.Bracket) and h.presenter is not bracket
    h.press("ctrl+q")
    assert isinstance(h.presenter, PS.Home) and not h.exited
    open_list(h, FS.RESUME_MENU)
    assert menu_prompts(h)[0].startswith("Back Alley Cup\n")


def test_a_campaign_to_resume(monkeypatch, tmp_path):
    """"A campaign to resume": a folder whose second step is in progress reopens that step's fight; after its
    outcome, Enter shows the campaign screen with both steps in the story."""
    state = new_state(tmp_path)
    state.open_step(state.living())
    state.record_step({"side": "players", "result": "win", "text": "done"},
                      {n: state.fresh(n) for n in state.current["fighters"]}, {})
    args = F.parser().parse_args(["--auto-place", "--delay", "0", "--motion", "off", "--logs", str(tmp_path / "logs")])
    saved = PC.step_fight(state, state.living()[:2], args)  # the second step begun, its fight saved
    Harness(saved, SIZE)
    saved.close()
    h = play_loop(monkeypatch, tmp_path)
    open_list(h, FS.RESUME_MENU)
    run = next(i for i, r in enumerate(h.program.menu.runs) if Path(r["path"]) == state.folder)
    highlight(h, f"run{run}")
    h.press("enter")
    step = h.presenter
    assert isinstance(step, PC.StepFight) and step.step.sid == "park"
    step.sc.round = 9
    step.scenario_tick(round_started=True)
    assert step.ended()
    h.press("enter")
    camp = h.presenter
    assert isinstance(camp, PC.Campaign)
    story = PC.story_text(camp.state).plain
    assert "1. Dogs in the Alley" in story and "2. Wolves in the Park" in story


def test_esc_on_the_party_picker(monkeypatch, tmp_path):
    """"Esc on the party picker": the start menu is back and no campaign folder was written."""
    h = play_loop(monkeypatch, tmp_path)
    pick_in(h, "new_campaign", "tourlist", "Fixture Night")
    assert isinstance(h.presenter, PC.Party)
    h.press("escape")
    assert isinstance(h.presenter, PS.Home) and not h.exited
    assert not list((tmp_path / "logs").glob("*_campaign"))


def test_a_campaign_is_here(monkeypatch, tmp_path):
    """web-shell's "A campaign is here": New campaign shows the campaign list, no not-here-yet notification."""
    h = play_loop(monkeypatch, tmp_path)
    highlight(h, "new_campaign")
    h.press("enter")
    assert isinstance(h.presenter, PS.CampaignPick)
    assert not any("isn't in the web version" in n for n, _ in h.notifications)


def test_not_here_yet(monkeypatch, tmp_path):
    """web-shell's "Not here yet": a world chosen from New world says so and stays on its list."""
    h = play_loop(monkeypatch, tmp_path)
    pick_in(h, "new_world", "tourlist", "Ashford")
    assert h.notifications[-1] == ("New world isn't in the web version yet: run `uv run fight` for it", "warning")
    assert isinstance(h.presenter, PS.WorldPick)


def test_the_party_pickers_keys(monkeypatch, tmp_path):
    """The party picker in the loop has the app-level ctrl+q and `?` ("Party picker"), as PartyApp has."""
    h = play_loop(monkeypatch, tmp_path)
    pick_in(h, "new_campaign", "tourlist", "Fixture Night")
    h.press("question_mark")
    keys = h.presenter
    assert isinstance(keys, KeysPresenter) and [g for g, _ in keys.groups] == ["Party", "Party picker"]
    h.press("escape")
    h.press("ctrl+q")
    assert isinstance(h.presenter, PS.Home)


# =========================================================================== Textual-free


def test_a_match_in_a_fresh_interpreter(tmp_path):
    """"A match in a fresh interpreter": the Back Alley Cup to its first match in a web session, a jab with `x`, and
    no textual module loaded."""
    code = f"""
import sys, argparse
from fights.engine import resolve as R
from fights.engine import tournament as T
from fights.present import tournament as PT
from fights.web import host as WH
args = argparse.Namespace(tournament="Back Alley Cup", tournaments=R.TOURNAMENTS_PATH, scenarios=R.SCENARIOS_PATH,
    auto=[], seed=7, logs={str(tmp_path / "logs")!r}, env="", no_log=False, delay=None, auto_place=True, tiles=None,
    motion="off", callouts="off", resume=None)
state = PT.start_tournament(argparse.ArgumentParser(), args)
session = WH.Session(PT.TournamentFlow(state, args), (160, 45))
session.handle({{"type": "key", "key": "enter"}})
fp = session.presenter
assert isinstance(fp, PT.MatchFight), type(fp)
fp.action_id = "jab"
fp.actions.rebuild_actions()
session.handle({{"type": "key", "key": "x"}})
print(next(line for line in reversed(fp.parts["log"].buffer.plain) if line.startswith("[ACT]")))
print(sorted(m for m in sys.modules if m == "textual" or m.startswith("textual.")))
"""
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=False)
    assert out.returncode == 0, out.stderr
    last, mods = out.stdout.strip().splitlines()[-2:]
    assert last.startswith("[ACT] ") and " tries: " in last
    assert mods == "[]"


def test_the_flows_live_in_the_presenters():
    """The runs' presenters, text and flows are fights.present's, re-exported by the Textual modules."""
    from fights.ui.fight import campaign as FC  # noqa: PLC0415
    from fights.ui.fight import tournament as FT  # noqa: PLC0415

    for name in ("Bracket", "MatchFight", "TournamentFlow", "match_lines", "stage_columns", "start_tournament"):
        assert getattr(FT, name) is getattr(PT, name)
        assert getattr(PT, name).__module__ == "fights.present.tournament"
    for name in ("Party", "Campaign", "StepFight", "CampaignFlow", "fighter_line", "step_setup"):
        assert getattr(FC, name) is getattr(PC, name)
        assert getattr(PC, name).__module__ == "fights.present.campaign"


# =========================================================================== in Chromium


@pytest.mark.web
def test_a_cup_in_chromium(chromium, tmp_path, monkeypatch):  # noqa: F811  the fixture
    """"A cup in Chromium": `a` hands the first fighter to the AI, `down` moves the highlight, `?` (a punctuation key
    through the client) opens the keys screen and Esc closes it, Enter opens the first semifinal's fight screen."""
    from fights.web import server as SV  # noqa: PLC0415
    from web_browser import serving  # noqa: PLC0415

    monkeypatch.setattr(PT, "COUNTDOWN", 0)
    p = F.parser()
    args = p.parse_args(["--tournament", "Back Alley Cup", "--logs", str(tmp_path / "logs"), "--auto-place",
                         "--delay", "0", "--motion", "off", "--callouts", "off", "--seed", "7"])
    F.apply_setting(p, args)
    F._apply_paths(p, args)
    state = PT.start_tournament(p, args)
    for fid in state.fighters_in():
        state.set_control(fid, T.PLAYER)
    server = SV.Server(lambda: PT.TournamentFlow(state, args))
    with serving(server.app()) as url:
        page = chromium.new_page(viewport={"width": 1600, "height": 900})
        page.goto(url + "?cols=160&rows=45")
        page.wait_for_function("window.__fights && window.__fights.firstPaint !== null", timeout=15000)
        session = next(iter(server.sessions.by_id.values()))
        bracket = session.presenter
        first = state.fighters_in()[0]
        page.keyboard.press("a")
        poll(page, lambda: state.control.get(first) == T.AI)
        page.wait_for_function("document.querySelector('[data-region=people]').textContent.includes('AI')")
        page.keyboard.press("ArrowDown")
        poll(page, lambda: bracket.highlighted["people"] == 1)
        page.keyboard.press("?")
        poll(page, lambda: isinstance(session.presenter, KeysPresenter))
        page.keyboard.press("Escape")
        poll(page, lambda: session.presenter is bracket)
        page.keyboard.press("Enter")
        poll(page, lambda: isinstance(session.presenter, PT.MatchFight))
        page.wait_for_function("document.querySelector('[data-region=logpane]') !== null", timeout=15000)
        assert (session.presenter.match.stage, session.presenter.match.index) == (0, 0)


@pytest.mark.web
def test_a_campaign_in_chromium(chromium, tmp_path, monkeypatch):  # noqa: F811  the fixture
    """"A campaign in Chromium": `space`, `down`, `space` fill the party ("1 of 2", then "2 of 2"), `-` takes the last
    one off and `space` adds it again (a punctuation key), Enter the campaign screen, Enter the slot screen, Enter its
    fight."""
    from fights.web import server as SV  # noqa: PLC0415
    from web_browser import serving  # noqa: PLC0415

    p = F.parser()
    args = p.parse_args(["--campaign", "Fixture Night", "--logs", str(tmp_path / "logs"), "--auto-place",
                         "--delay", "0", "--motion", "off", "--callouts", "off"])
    F.apply_setting(p, args)
    F._apply_paths(p, args)
    record = PC.campaign_record(p, args)
    server = SV.Server(lambda: PC.CampaignFlow.new(None, args, record))
    with serving(server.app()) as url:
        page = chromium.new_page(viewport={"width": 1600, "height": 900})
        page.goto(url + "?cols=160&rows=45")
        page.wait_for_function("window.__fights && window.__fights.firstPaint !== null", timeout=15000)
        session = next(iter(server.sessions.by_id.values()))
        party = session.presenter
        assert isinstance(party, PC.Party)

        def crew(text: str) -> None:
            page.wait_for_function(
                f"document.querySelector('[data-region=crew]').textContent.includes({text!r})", timeout=15000
            )

        page.keyboard.press("Space")
        crew("1 of 2")
        page.keyboard.press("ArrowDown")
        page.keyboard.press("Space")
        crew("2 of 2")
        page.keyboard.press("-")
        crew("1 of 2")
        page.keyboard.press("Space")
        crew("2 of 2")
        page.keyboard.press("Enter")
        poll(page, lambda: isinstance(session.presenter, PC.Campaign))
        page.keyboard.press("Enter")
        poll(page, lambda: isinstance(session.presenter, Slots))
        page.wait_for_function("document.body.textContent.includes('Dogs in the Alley: fill the slots')",
                               timeout=15000)
        page.keyboard.press("Enter")
        poll(page, lambda: isinstance(session.presenter, PC.StepFight))
        assert C.CampaignState.load(session.presenter.step.state.folder).current["step"] == "alley"


def test_night_is_the_fixtures():
    assert NIGHT.is_file()
