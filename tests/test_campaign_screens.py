"""Campaigns: the party picker (Party), the campaign screen (Campaign), a step's fight (StepFight), the flow between
them and the start menu's campaigns, from the campaigns and fight-screen specs.

The flow runs on the presenter harness (`loop_scripts.flow_scripted()`): every screen it shows is driven by the next
script of the test's list, so fight.main() runs as it does for a player, with no app. The campaign is the fixtures'
Fixture Night (the alley, then the park; Zoie Ross joins after the alley) or one written in tmp_path. The menu to the
party picker in Textual is the one adapter test (`tui_fight`). The world's tests import the Textual loop's helpers
from here (`scripted`, `argv`, `pick`, `win_step`, `text_of`, `new_state`, `party_lines`: tests/loop_scripts.py)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from fights import fight as F
from fights.engine import campaign as C
from fights.engine import paths
from fights.engine import resolve as R
from fights.present import campaign as PC
from fights.present import kit as K
from fights.present.scenario import Slots
from fights.present.start import screens as PS
from fights.ui.fight import campaign as FC
from fights.ui.fight import start as FS
from fight_harness import press, settled, until
from loop_scripts import (  # noqa: F401  the world's tests import them from here
    AIDA,
    NIGHT,
    SIZE,
    WOLF,
    argv,
    flow_scripted,
    new_state,
    pick,
    scripted,
    survive_step,
    text_of,
    win_step,
)

PETE = {"sheet": "fighters/pete_rammer.json"}


def party_lines(app) -> list[str]:
    ol = app.query_one("#party")
    return [str(ol.get_option_at_index(i).prompt) for i in range(ol.option_count)]


async def quit_app(app, pilot):
    await press(pilot, "ctrl+q")


async def slots(app, pilot) -> Slots:
    """The campaign screen's Enter: the slot screen for the next step."""
    await press(pilot, "enter")
    await until(pilot, lambda: isinstance(app.harness.presenter, Slots))
    await settled(pilot)
    return app.harness.presenter


def picks_of(screen) -> list[str | None]:
    return [None if v == K.BLANK else F.sheet_name(v) for v in screen.picks()]


def offered(screen) -> list[str]:
    return [n for n, _ in screen.options]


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

    seen = flow_scripted(monkeypatch, [party, look])
    argv(monkeypatch, tmp_path, "--campaign", "Fixture Night")
    assert F.main() == 0
    assert [type(a) for a in seen] == [PC.Party, PC.Campaign]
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
        await pick(app, pilot, "Aida Grassi")
        shown["one"] = (app.message, app.harness.presenter is app, text_of(app, "#crewtext").split("\n")[0])
        await pick(app, pilot, "Aida Grassi")
        shown["msg"] = app.message
        await press(pilot, "escape")

    scripted_screens = flow_scripted(monkeypatch, [party])
    argv(monkeypatch, tmp_path, "--campaign", "Fixture Night")
    assert F.main() == 0
    assert shown["one"] == ("pick 1 more for the party (space adds the highlighted one)", True, "1 of 2")
    assert "pick 1 more" in shown["msg"]
    assert [type(a) for a in scripted_screens] == [PC.Party]
    assert not list((tmp_path / "logs").glob("*_campaign"))  # nothing written before the party is picked


def test_a_sheet_once_a_creature_twice(monkeypatch, tmp_path):
    record = C.load_campaign(NIGHT)
    party = PC.Party(record, PC.candidates(record, paths.DATA / "fighters"))
    from present import Harness  # noqa: PLC0415

    h = Harness(party, SIZE)

    def add(name: str) -> None:
        h.highlight("cands", f"cand{next(i for i, o in enumerate(party.options) if o['name'] == name)}")
        h.press("space")

    add("Aida Grassi")
    add("Aida Grassi")
    assert h.message == "Aida Grassi is in the party already" and h.text("crewtext").startswith("1 of 2")
    h.press("minus")
    add("Wolf")
    add("Wolf")
    assert "1. Wolf\n2. Wolf 2" in h.text("crewtext") and h.text("crewtext").startswith("2 of 2")


def test_more_fighters_than_slots(monkeypatch, tmp_path):
    state = new_state(tmp_path, picks=(AIDA, PETE, WOLF))
    shown = {}

    async def look(app, pilot):
        screen = await slots(app, pilot)
        shown["offered"] = offered(screen)
        shown["picks"] = picks_of(screen)
        await press(pilot, "ctrl+q")

    flow_scripted(monkeypatch, [look])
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

    seen = flow_scripted(monkeypatch, [go, win_step, back])
    argv(monkeypatch, tmp_path, "--resume", state.folder)
    assert F.main() == 0
    assert [type(a) for a in seen] == [PC.Campaign, PC.StepFight, PC.Campaign]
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
        ol = app.query_one("#party")
        shown["pete"] = ol.get_option_at_index(1).prompt
        screen = await slots(app, pilot)
        shown["offered"] = offered(screen)
        await press(pilot, "ctrl+q")

    flow_scripted(monkeypatch, [look])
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

    flow_scripted(monkeypatch, [go, leave])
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

    flow_scripted(monkeypatch, [resumed, back])
    argv(monkeypatch, tmp_path, "--resume", state.folder)
    assert F.main() == 0
    assert shown["kind"] is PC.StepFight and shown["round"] == 3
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
        before = len(app.harness.notifications)
        await press(pilot, "K")
        shown["k"] = app.harness.notifications[before:]
        await press(pilot, "enter")

    flow_scripted(monkeypatch, [go, step, quit_app])
    argv(monkeypatch, tmp_path, "--resume", state.folder)
    assert F.main() == 0
    assert shown["undo"] == "The step is recorded: it can't be taken back"
    assert shown["sub"].startswith("Fixture Night · Dogs in the Alley")
    assert shown["k"] == [(PC.NO_KEEP_GOING, "warning")]


def test_the_slot_screen_from_a_campaign(monkeypatch, tmp_path):
    """The campaign screen pushes the slot presenter for the living party; Enter there ends it with the pick."""
    state = new_state(tmp_path)
    shown = {}

    async def go(app, pilot):
        screen = await slots(app, pilot)
        shown["pushed"] = (type(screen), app.harness.screens[0] is app, screen.sub_title())
        await press(pilot, "enter")

    async def step(app, pilot):
        shown["step"] = (type(app), sorted(app.step.names))
        await press(pilot, "ctrl+q")

    flow_scripted(monkeypatch, [go, step])
    argv(monkeypatch, tmp_path, "--resume", state.folder)
    assert F.main() == 0
    assert shown["pushed"] == (Slots, True, "Dogs in the Alley: fill the slots")
    assert shown["step"] == (PC.StepFight, ["aida_grassi", "wolf"])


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
        shown["screens"] = len(app.harness.screens)
        await press(pilot, "ctrl+q")

    flow_scripted(monkeypatch, [look])
    argv(monkeypatch, tmp_path, "--resume", state.folder)
    assert F.main() == 0
    assert "The end: a loss" in shown["next"] and "You limp home." in shown["next"]
    assert shown["msg"] == FC.OVER and shown["screens"] == 1  # nothing can be played


def test_the_ai_toggle_is_saved(monkeypatch, tmp_path):
    state = new_state(tmp_path)

    async def toggle(app, pilot):
        app.query_one("#party").highlighted = 1
        await press(pilot, "a")
        await press(pilot, "ctrl+q")

    flow_scripted(monkeypatch, [toggle])
    argv(monkeypatch, tmp_path, "--resume", state.folder)
    assert F.main() == 0
    assert C.CampaignState.load(state.folder).control == {"aida_grassi": "player", "wolf": "ai"}


# =========================================================================== the start menu


@pytest.mark.tui_fight
def test_starting_a_campaign(monkeypatch, tmp_path):
    """The menu to the party picker and back, in Textual (the adapter: PartyApp over the Party presenter)."""
    from textual.widgets import OptionList  # noqa: PLC0415

    import tui  # noqa: PLC0415

    shown = {}

    async def menu(app, pilot):
        await tui.press(pilot, "n")
        await tui.until(pilot, lambda: isinstance(app.presenter, PS.Menu))
        ol = app.screen.query_one("#menu", OptionList)
        shown["ids"] = [ol.get_option_at_index(i).id for i in range(ol.option_count)]
        ol.highlighted = ol.get_option_index("new_campaign")
        await tui.settled(pilot)
        await tui.press(pilot, "enter")
        await tui.until(pilot, lambda: isinstance(app.presenter, PS.CampaignPick))
        await tui.settled(pilot)
        shown["summary"] = app.presenter.summary.plain
        await tui.press(pilot, "enter")

    async def party(app, pilot):
        shown["party"] = (type(app.screen), app.record["name"])
        await tui.press(pilot, "space")
        shown["crew"] = str(app.screen.query_one("#crewtext").render()).split("\n")[0]
        await tui.press(pilot, "escape")

    async def menu_again(app, pilot):
        shown["home"] = type(app.presenter)
        await tui.press(pilot, "ctrl+q")

    seen = scripted(monkeypatch, [menu, party, menu_again])
    argv(monkeypatch, tmp_path)
    assert F.main() == 0
    assert [type(a) for a in seen] == [FS.StartApp, FC.PartyApp, FS.StartApp]
    assert shown["ids"][-3:] == ["new_tournament", "new_campaign", "new_world"]  # New world after New campaign
    assert shown["party"] == (FC.PartyScreen, "Fixture Night")
    assert shown["crew"] == "1 of 2"
    for words in ("Fixture Night", "Party: 2 fighters", "any fighter or creature", "Steps: 2, with 2 endings"):
        assert words in shown["summary"], words
    assert shown["home"] is PS.Home
    assert not list((tmp_path / "logs").glob("*_campaign"))  # Esc on the party picker writes nothing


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


# =========================================================================== the old names


def test_the_old_names_still_work():
    from fights.present import tournament as PT  # noqa: PLC0415
    from fights.ui.fight import tournament as FT  # noqa: PLC0415

    for name in ("fighter_line", "StepRun", "fight_app", "resumed_app", "PartyApp", "PartyScreen", "CAMPAIGN_CSS"):
        assert getattr(FC, name) is not None, name
    for name in ("bracket_text", "fighter_hp", "screen_options"):
        assert getattr(FT, name) is getattr(PT, name), name
    for name in ("fighter_line", "story_text", "next_text", "candidates", "StepRun", "CAMPAIGN_CSS"):
        assert getattr(FC, name) is getattr(PC, name), name


def test_a_place_still_records_through_its_override():
    """fight-screen's "A place still records through its override": a world's place app (PlaceApp) hands its
    record_step() to the step's presenter as a hook, and StepApp's own is the forwarder its super() reaches.
    (The world's screen tests play places to their outcome and read the chronicle.)"""
    from fights.ui.fight import world as FW  # noqa: PLC0415

    app = object.__new__(FW.PlaceApp)  # no fight built: only the class's hooks are read
    hooks = F.fight_hooks(app)
    assert hooks["record_step"].__func__ is FW.PlaceApp.record_step
    assert FC.StepApp.record_step is F.MORE_FORWARDERS["record_step"]
    assert "record_step" not in F.fight_hooks(object.__new__(FC.StepApp))
