"""Campaigns on the fight screen: the party picker (PartyApp), the campaign screen (CampaignApp), a step's fight
(StepApp), the loop between them and the start menu's campaigns, from the campaigns and fight-screen specs.

Every app the loop opens runs through `scripted()`: App.run() becomes a headless run_test() driven by the next
script of the test's list, so fight.main() runs as it does for a player. The campaign is the fixtures' Fixture Night
(the alley, then the park; Zoie Ross joins after the alley) or one written in tmp_path."""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

import pytest
from textual.app import App
from textual.widgets import OptionList, Select

from fights import fight as F
from fights.engine import campaign as C
from fights.engine import paths
from fights.engine import resolve as R
from fights.ui.fight import campaign as FC
from fights.present.start import screens as PS
from fights.ui.fight import start as FS
from tui import press, settled, until

pytestmark = pytest.mark.tui_fight

SIZE = (160, 48)
NIGHT = paths.DATA / "campaigns" / "fixture_night.json"
AIDA = {"sheet": "fighters/aida_grassi.json"}
PETE = {"sheet": "fighters/pete_rammer.json"}
WOLF = {"creature": "wolf"}


def exited(app) -> bool:
    return bool(getattr(app, "_exit", False)) or not app.is_running


def scripted(monkeypatch, scripts: list) -> list:
    """Every App.run() runs headless, driven by the next script `async (app, pilot)`; returns the apps run."""
    seen = []

    def run(self, **_kw):
        script = scripts.pop(0)
        seen.append(self)

        async def go():
            async with self.run_test(size=SIZE) as pilot:
                await until(pilot, lambda: getattr(self, "ready", False) or exited(self),
                            what=f"{type(self).__name__} to start")
                await script(self, pilot)
                await until(pilot, lambda: exited(self), timeout=30, what=f"{type(self).__name__} to exit")

        asyncio.run(go())
        return self.return_value

    monkeypatch.setattr(App, "run", run)
    return seen


def argv(monkeypatch, tmp_path, *extra) -> None:
    """fight.py with the logs in tmp_path, no placement screen, no animation."""
    monkeypatch.setattr(sys, "argv", ["fight.py", "--logs", str(tmp_path / "logs"), "--auto-place", "--delay", "0",
                                      "--motion", "off", "--callouts", "off", *map(str, extra)])


def new_state(tmp_path, picks=(AIDA, WOLF), path=NIGHT) -> C.CampaignState:
    record = C.load_campaign(path)
    folder = tmp_path / "logs" / "2026-10-30_101500_campaign"
    return C.CampaignState.start(folder, record, [C.entry(p, paths.DATA) for p in picks])


def text_of(app, wid: str) -> str:
    return str(app.query_one(wid).render())


def party_lines(app) -> list[str]:
    ol = app.query_one("#party", OptionList)
    return [str(ol.get_option_at_index(i).prompt) for i in range(ol.option_count)]


async def quit_app(app, pilot):
    await press(pilot, "ctrl+q")


async def pick(app, pilot, *names: str):
    """The party screen: each candidate named added (space), then Enter."""
    ol = app.screen.query_one("#cands", OptionList)
    for name in names:
        ol.highlighted = next(i for i, o in enumerate(app.screen.options) if o["name"] == name)
        await press(pilot, "space")
    await press(pilot, "enter")


async def slots(app, pilot) -> F.SlotScreen:
    """The campaign screen's Enter: the slot screen for the next step."""
    await press(pilot, "enter")
    await until(pilot, lambda: isinstance(app.screen, F.SlotScreen))
    await settled(pilot)
    return app.screen


def picks_of(screen) -> list[str | None]:
    return [None if v is Select.NULL else F.sheet_name(v) for v in screen.picks()]


def offered(screen) -> list[str]:
    return [n for n, _ in screen.options]


async def win_step(app, pilot):
    """A step's fight: every foe goes down, the objectives are checked, then Enter back to the campaign."""
    for c in app.chars:
        if R.fid(c) not in app.step.names:
            R.st(c)["hp"] = 0
            R.st(c)["conditions"]["down"] = 1
    app.session.save()
    app.scenario_tick()
    await until(pilot, lambda: app.over and app.sc.outcome)
    await press(pilot, "enter")


async def survive_step(app, pilot):
    """The park's fight: the rounds it asks for are over (its `survive` objective), then Enter back."""
    app.sc.round = 9
    app.scenario_tick(round_started=True)
    await until(pilot, lambda: app.over and app.sc.outcome)
    await press(pilot, "enter")


# =========================================================================== the party and the first look


def test_picking_the_crew_and_the_first_look(monkeypatch, tmp_path):
    shown = {}

    async def party(app, pilot):
        await pick(app, pilot, "Aida Grassi", "Wolf")

    async def look(app, pilot):
        shown["story"] = text_of(app, "#storytext")
        shown["party"] = party_lines(app)
        shown["next"] = text_of(app, "#nexttext")
        screen = await slots(app, pilot)
        shown["picks"] = picks_of(screen)
        await press(pilot, "ctrl+q")

    seen = scripted(monkeypatch, [party, look])
    argv(monkeypatch, tmp_path, "--campaign", "Fixture Night")
    assert F.main() == 0
    assert [type(a) for a in seen] == [FC.PartyApp, FC.CampaignApp]
    state = C.CampaignState.load(next((tmp_path / "logs").glob("*_campaign")))
    assert [state.name_of(n) for n in state.party] == ["Aida Grassi", "Wolf"]
    assert "No steps played yet." in shown["story"]
    assert shown["party"][0].startswith("Aida Grassi") and "HP 30/30" in shown["party"][0]
    assert shown["party"][1].startswith("Wolf")
    assert "Next: Dogs in the Alley" in shown["next"] and "Three dogs between you and the avenue." in shown["next"]
    assert shown["picks"] == ["Aida Grassi", "Wolf"]


def test_the_party_must_be_full(monkeypatch, tmp_path):
    shown = {}

    async def party(app, pilot):
        await pick(app, pilot, "Aida Grassi", "Aida Grassi")
        shown["msg"] = app.screen.message
        await press(pilot, "escape")

    scripted(monkeypatch, [party])
    argv(monkeypatch, tmp_path, "--campaign", "Fixture Night")
    assert F.main() == 0
    assert "pick 1 more" in shown["msg"]
    assert not list((tmp_path / "logs").glob("*_campaign"))  # nothing written before the party is picked


def test_more_fighters_than_slots(monkeypatch, tmp_path):
    state = new_state(tmp_path, picks=(AIDA, PETE, WOLF))
    shown = {}

    async def look(app, pilot):
        screen = await slots(app, pilot)
        shown["offered"] = offered(screen)
        shown["picks"] = picks_of(screen)
        await press(pilot, "ctrl+q")

    scripted(monkeypatch, [look])
    argv(monkeypatch, tmp_path, "--resume", state.folder)
    assert F.main() == 0
    assert shown["offered"] == ["Aida Grassi", "Pete Rammer", "Wolf"]
    assert shown["picks"] == ["Aida Grassi", "Pete Rammer"]  # the Wolf sits the step out


# =========================================================================== a step and back


def test_back_from_a_step(monkeypatch, tmp_path):
    state = new_state(tmp_path)
    shown = {}

    async def go(app, pilot):
        await slots(app, pilot)
        await press(pilot, "enter")

    async def back(app, pilot):
        shown["story"] = text_of(app, "#storytext")
        shown["party"] = party_lines(app)
        shown["next"] = text_of(app, "#nexttext")
        await press(pilot, "ctrl+q")

    seen = scripted(monkeypatch, [go, win_step, back])
    argv(monkeypatch, tmp_path, "--resume", state.folder)
    assert F.main() == 0
    assert [type(a) for a in seen] == [FC.CampaignApp, FC.StepApp, FC.CampaignApp]
    assert "1. Dogs in the Alley  won" in shown["story"] and "The dogs are done with you." in shown["story"]
    assert [line.split()[0] for line in shown["party"]] == ["Aida", "Wolf", "Zoie"]  # Zoie Ross joined
    assert "Next: Wolves in the Park" in shown["next"] and "The park, and its wolves." in shown["next"]
    again = C.CampaignState.load(state.folder)
    assert again.history[0]["result"] == "win" and again.next == "park"


def test_gone_for_good(monkeypatch, tmp_path):
    state = new_state(tmp_path, picks=(AIDA, PETE, WOLF))
    state.open_step(["aida_grassi", "pete_rammer"])
    end = {n: state.fresh(n) for n in ("aida_grassi", "pete_rammer")}
    end["pete_rammer"] = end["pete_rammer"] | {"hp": -40}
    state.record_step({"side": "players", "result": "win", "text": "done"}, end, {})
    shown = {}

    async def look(app, pilot):
        ol = app.query_one("#party", OptionList)
        shown["pete"] = ol.get_option_at_index(1).prompt
        screen = await slots(app, pilot)
        shown["offered"] = offered(screen)
        await press(pilot, "ctrl+q")

    scripted(monkeypatch, [look])
    argv(monkeypatch, tmp_path, "--resume", state.folder)
    assert F.main() == 0
    assert shown["pete"].plain.startswith("Pete Rammer") and "dead" in shown["pete"].plain
    assert any("strike" in str(span.style) for span in shown["pete"].spans) or "strike" in str(shown["pete"].style)
    assert "Pete Rammer" not in shown["offered"]


def test_quit_mid_step(monkeypatch, tmp_path):
    state = new_state(tmp_path)
    state.open_step(state.living())
    state.record_step({"side": "players", "result": "win", "text": "done"},
                      {n: state.fresh(n) for n in state.current["fighters"]}, {})
    assert state.next == "park"
    shown = {}

    async def go(app, pilot):
        await slots(app, pilot)
        await press(pilot, "enter")

    async def leave(app, pilot):
        app.sc.round = 3
        app.save_settings()
        await press(pilot, "ctrl+q")

    scripted(monkeypatch, [go, leave])
    argv(monkeypatch, tmp_path, "--resume", state.folder)
    assert F.main() == 0
    assert C.CampaignState.load(state.folder).current["step"] == "park"

    async def resumed(app, pilot):
        shown["round"] = app.round_no
        shown["kind"] = type(app)
        await survive_step(app, pilot)

    async def back(app, pilot):
        shown["story"] = text_of(app, "#storytext")
        await press(pilot, "ctrl+q")

    scripted(monkeypatch, [resumed, back])
    argv(monkeypatch, tmp_path, "--resume", state.folder)
    assert F.main() == 0
    assert shown["kind"] is FC.StepApp and shown["round"] == 3
    assert "1. Dogs in the Alley" in shown["story"] and "2. Wolves in the Park" in shown["story"]


def test_a_step_refuses_keep_going_and_undo_once_recorded(monkeypatch, tmp_path):
    state = new_state(tmp_path)
    shown = {}

    async def go(app, pilot):
        await slots(app, pilot)
        await press(pilot, "enter")

    async def step(app, pilot):
        for c in app.chars:
            if R.fid(c) not in app.step.names:
                R.st(c)["hp"] = 0
                R.st(c)["conditions"]["down"] = 1
        app.scenario_tick()
        await until(pilot, lambda: app.over and app.sc.outcome)
        shown["undo"] = app.undo_refusal()
        shown["sub"] = app.sub_title
        await press(pilot, "K")
        await press(pilot, "enter")

    scripted(monkeypatch, [go, step, quit_app])
    argv(monkeypatch, tmp_path, "--resume", state.folder)
    assert F.main() == 0
    assert shown["undo"] == "The step is recorded: it can't be taken back"
    assert shown["sub"].startswith("Fixture Night · Dogs in the Alley")


# =========================================================================== the end


def test_after_the_ending(monkeypatch, tmp_path):
    state = new_state(tmp_path)
    state.open_step(state.living())
    state.record_step({"side": "dogs", "result": "win", "text": "the alley is theirs"},
                      {n: state.fresh(n) for n in state.current["fighters"]}, {})
    assert state.ending == "home"
    shown = {}

    async def look(app, pilot):
        shown["next"] = text_of(app, "#nexttext")
        await press(pilot, "enter")
        shown["msg"] = app.message
        shown["screens"] = len(app.screen_stack)
        await press(pilot, "ctrl+q")

    scripted(monkeypatch, [look])
    argv(monkeypatch, tmp_path, "--resume", state.folder)
    assert F.main() == 0
    assert "The end: a loss" in shown["next"] and "You limp home." in shown["next"]
    assert shown["msg"] == FC.OVER and shown["screens"] == 1  # nothing can be played


def test_the_ai_toggle_is_saved(monkeypatch, tmp_path):
    state = new_state(tmp_path)

    async def toggle(app, pilot):
        app.query_one("#party", OptionList).highlighted = 1
        await press(pilot, "a")
        await press(pilot, "ctrl+q")

    scripted(monkeypatch, [toggle])
    argv(monkeypatch, tmp_path, "--resume", state.folder)
    assert F.main() == 0
    assert C.CampaignState.load(state.folder).control == {"aida_grassi": "player", "wolf": "ai"}


# =========================================================================== the start menu


def test_starting_a_campaign(monkeypatch, tmp_path):
    shown = {}

    async def menu(app, pilot):
        await press(pilot, "n")
        await until(pilot, lambda: isinstance(app.presenter, PS.Menu))
        ol = app.screen.query_one("#menu", OptionList)
        shown["ids"] = [ol.get_option_at_index(i).id for i in range(ol.option_count)]
        ol.highlighted = ol.get_option_index("new_campaign")
        await settled(pilot)
        await press(pilot, "enter")
        await until(pilot, lambda: isinstance(app.presenter, PS.CampaignPick))
        await settled(pilot)
        shown["summary"] = app.presenter.summary.plain
        await press(pilot, "enter")

    async def party(app, pilot):
        shown["party"] = (type(app.screen), app.record["name"])
        await press(pilot, "escape")

    async def menu_again(app, pilot):
        shown["home"] = type(app.presenter)
        await press(pilot, "ctrl+q")

    seen = scripted(monkeypatch, [menu, party, menu_again])
    argv(monkeypatch, tmp_path)
    assert F.main() == 0
    assert [type(a) for a in seen] == [FS.StartApp, FC.PartyApp, FS.StartApp]
    assert shown["ids"][-3:] == ["new_tournament", "new_campaign", "new_world"]  # New world after New campaign
    assert shown["party"] == (FC.PartyScreen, "Fixture Night")
    for words in ("Fixture Night", "Party: 2 fighters", "any fighter or creature", "Steps: 2, with 2 endings"):
        assert words in shown["summary"], words
    assert shown["home"] is PS.Home


def test_a_campaign_to_resume(tmp_path):
    sc = json.loads((paths.DATA / "scenarios" / "dogs_in_the_alley.json").read_text(encoding="utf-8"))
    (tmp_path / "warehouse.json").write_text(json.dumps(sc | {"name": "Warehouse Brawl"}), encoding="utf-8")
    data = json.loads(NIGHT.read_text(encoding="utf-8"))
    data["steps"][0]["next"] = [{"go": "warehouse"}]
    data["steps"][1] = data["steps"][1] | {"id": "warehouse", "scenario": "warehouse.json"}
    path = tmp_path / "night.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    state = new_state(tmp_path, path=path)
    state.open_step(state.living())
    state.record_step({"side": "players", "result": "win", "text": "done"},
                      {n: state.fresh(n) for n in state.current["fighters"]}, {})
    assert state.next == "warehouse"
    run = next(r for r in FS.saved_runs(tmp_path / "logs") if Path(r["path"]) == state.folder)
    assert (run["kind"], run["name"], run["progress"]) == ("campaign", "Fixture Night", "next: Warehouse Brawl")
    assert run["started"] == "30 Oct 10:15"
    assert "campaign · Default · 30 Oct 10:15 · next: Warehouse Brawl" in FS.run_label(run).plain  # its setting
    assert "Party: Aida Grassi, Wolf, Zoie Ross" in FS.run_detail(run).plain
