"""Panel keys and quit keys, the static checks (ui-keyboard-polish, test-suite): nothing is run.

Every presenter of `fights` either has a PANELS table (a key for each of its panels) or is listed in ONE_PANEL with
its reason; the tables are well formed and collide with no binding; `ctrl+q` quits every program and no plain `q`
does. The tests that open the screens are test_panel_keys_fight.py and test_panel_keys_editor.py."""

from __future__ import annotations

import importlib
import inspect
import pkgutil

import pytest

import fights
from fights.present import keys as KY
from fights.present import scenario as SC
from fights.present import tournament as PT
from fights.present import campaign as PC
from fights.present.editor import mapform as EMF
from fights.present.editor import presenter as EPR
from fights.present.editor import scnform as ESF
from fights.present.editor import world_placer as EW
from fights.present.fight import keys as FK
from fights.present.fight import screens as FDS
from fights.present.fight.screen import FightPresenter
from fights.present.keys import Panel
from fights.present.map.state import MAP_BINDINGS
from fights.present.presenter import Presenter, Program
from fights.present.start import screens as PS
from fights.present.world import screen as WS

BINDINGS = (KY.Binding,)


def classes() -> list[type]:
    """Every Presenter class defined in `fights`."""
    out = []
    for m in pkgutil.walk_packages(fights.__path__, "fights."):
        mod = importlib.import_module(m.name)
        out += [
            c
            for _, c in inspect.getmembers(mod, inspect.isclass)
            if c.__module__ == mod.__name__ and issubclass(c, Presenter)
        ]
    return out


def table(cls: type) -> tuple:
    """The class's PANELS (inherited ones count)."""
    return tuple(getattr(cls, "PANELS", ()))


# the classes with at most one panel, and why: the panel-key test asks nothing of them
ONE_PANEL = {
    "MorePresenter": "no panel: the ctrl+k list, a key for each line",
    "Journal": "one scroll box, the journal",
    "Tend": "one list, the choices",
    "Count": "one field, the number",
    "PartnerPick": "one list, the partners",
    "DMMenu": "one list, the commands",
    "DMForm": "one form: its fields in order, Tab between them",
    "NameSave": "one field, the name",
    "Talk": "one list, the choices",
    "Replay": "the web replay viewer: it only steps through a log, nothing to focus",
    "IconLab": "the icon preview: one column of controls (Tab moves through them), the maps take no keys",
    "Home": "two buttons, no panel",
    "Picker": "the start menu's presenters' base: they carry the keys",
    "Presenter": "the base of every presenter",
    "FightDialog": "the fight's dialogs' base: each one carries its own keys",
    "MapPick": "one panel, the list (the map picker's presenter)",
    "Placement": "one panel, the map (the placement screen's presenter)",
    "Sides": "one scroll area around its controls (the sides screen's presenter)",
    "Slots": "one focusable panel, the slots (the slot screen's presenter)",
    "ScenarioPanes": "the scenario screens' base: they carry the keys",
    "TargetPick": "one panel, the list",
    "FighterEdit": "a form: Tab goes through its fields, as the DM's forms",
    "SceneTags": "one panel, the tags field",
    "NarratePanel": "a form: Tab goes through its fields, as the DM's forms",
    "SpotPick": "one field and its list, the places",
    "AskPanel": "one field, the question",
    "KeyPanel": "one field, the API key",
    "Spawn": "one panel, the object list",
    "KeysPresenter": "one scroll area",
    "LoadSaves": "one panel, the chronicle's saves (the start menu's Load screen)",
    "Sure": "a yes-or-no question, no panel",
    "AskPresenter": "a dialog of controls (the editor presenter's AskScreen)",
    "ConfirmPresenter": "buttons only (the editor presenter's ConfirmScreen)",
    "FolderPickPresenter": "one list (the editor presenter's FolderPickScreen: Move's folders)",
    "PickPresenter": "one list (the editor presenter's pickers: PickScreen's kinds)",
    "PresetPickPresenter": "one list (the placer's fighters and creatures)",
    "ObjectPickPresenter": "one list (the placer's objects)",
    "ParticipantPickPresenter": "one list (a tournament's fighters and creatures)",
    "RoundPickPresenter": "one list (a round's scenarios)",
    "PersonPickPresenter": "one list (a campaign's fighters and creatures)",
    "StepScenarioPickPresenter": "one list (a campaign step's scenarios)",
    "MapFilePickPresenter": "one list (a world map's file)",
    "FarMapPickPresenter": "one list (a road's far map)",
    "MapPickPresenter": "one panel, the map (the world form's map picker)",
    "NewScenarioPresenter": "a dialog of controls (the presenter's NewScenarioScreen)",
    "LegendDetail": "one scroll area, the effects (the presenter's LegendDetailScreen)",
    "NewMapPresenter": "a dialog of controls (the presenter's NewMapScreen)",
}

# the tables, key by key (a regression test for the letters: change one here when the design changes)
TABLES = {
    "FightPresenter": {"actions": "a", "map": "m", "log": "l", "side": "f", "detailbox": "d", "narration": "s"},
    "ScenarioPick": {"scnlist": "s", "scnbrief": "b"},
    "FighterPick": {"picksheets": "f", "pickcreatures": "c", "pickcard": "s"},
    "TournamentPick": {"tourlist": "t", "toursum": "s"},
    "Menu": {"menu": "m", "detail": "d"},
    "SettingPick": {"settinglist": "l"},
    "Bracket": {"stages": "b", "people": "s"},
    "Campaign": {"story": "s", "party": "p", "nextpane": "n"},
    "CampaignPick": {"tourlist": "c", "toursum": "s"},
    "WorldPick": {"tourlist": "w", "toursum": "s"},
    "WorldScreen": {"worldmap": "m", "party": "p", "worldlog": "l"},
    "Trade": {"tradeleft": "a", "traderight": "b"},
    "Party": {"cands": "f", "crew": "p"},
    "RosterDialog": {"rosterlist": "l", "rostersummary": "d"},
    "EditorPresenter": {
        "tree": "t",
        "form|form-sheet|form-creature|form-object|form-tournament|form-campaign|form-world": "F",
        "json": "n",
        "right": "i",
        "painter|placer|wd-placer": "M",
        "palette": "g",
        "entries": "e",
        "entry-fields": "d",
        "scn-briefing": "b",
        "tn-people": "p",
        "ts-tiles": "T",
        "ts-right": "R",
    },
}


class TreeKeys:
    """The editor tree's pane's keys (the presenter's `m` and Esc, scoped to #left), as a widget's BINDINGS."""

    BINDINGS = EPR.EditorPresenter.TREE_BINDINGS


class PainterKeys:
    """The painter's keys (the map form's, then the map's it doesn't rebind), as a widget's BINDINGS."""

    BINDINGS = (*EMF.PAINTER_BINDINGS, *(b for b in MAP_BINDINGS if b.key not in {x.key for x in EMF.PAINTER_BINDINGS}))


def owner_map(own: tuple) -> type:
    """A presenter map's keys (its owner's, then the map's it doesn't rebind), as a widget's BINDINGS."""
    return type(
        "OwnerMapKeys", (), {"BINDINGS": (*own, *(b for b in MAP_BINDINGS if b.key not in {x.key for x in own}))}
    )


class MapKeys:
    """The fight's focused map's keys, as a widget's BINDINGS."""

    BINDINGS = FK.FIGHT_MAP_BINDINGS


class SelectorKeys:
    """The turn panel's selectors' keys (the kit's Selector steps on left and right), as a widget's BINDINGS."""

    BINDINGS = (KY.Binding("left", "step(-1)", "Previous choice"), KY.Binding("right", "step(1)", "Next choice"))


# the keys bound where a table's panels have the focus, besides the class's own (the kit's lists, logs, trees and
# code editors bind no letter)
WIDGETS = {
    "FightPresenter": [MapKeys, SelectorKeys],
    "EditorPresenter": [TreeKeys, PainterKeys, owner_map(ESF.PLACER_BINDINGS), owner_map(EW.PLACER_BINDINGS)],
}
DEFAULT_WIDGETS: list[type] = []
# the painter's eyedropper `e` and the scenario's Entries `e`: the painter and the entries are never shown together
SHARED = {
    ("EditorPresenter", "e", "map_eyedrop"),
    # the world placer's group and place keys: the glyphs (map form) and the people (tournament form) never show with it
    ("EditorPresenter", "g", "wd_key('group')"),
    ("EditorPresenter", "p", "wd_key('place')"),
}


def bound_keys(cls: type) -> list[tuple[str, str]]:
    """(key, action) of the BINDINGS of `cls` and its bases, panel bindings left out."""
    out = []
    for c in cls.__mro__:
        for b in c.__dict__.get("BINDINGS", ()):
            if not isinstance(b, BINDINGS):
                continue
            if b.action.split("(")[0] in ("focus_panel", "focus_pane", "story"):
                continue
            out += [(k.strip(), b.action) for k in b.key.split(",")]
    return out


def test_every_screen_has_a_table_or_a_reason():
    names = {c.__name__ for c in classes()}
    assert set(ONE_PANEL) <= names, f"stale ONE_PANEL entries: {sorted(set(ONE_PANEL) - names)}"
    for c in classes():
        name = c.__name__
        if table(c):
            assert name not in ONE_PANEL, f"{name} has a PANELS table: take it out of ONE_PANEL"
        else:
            assert name in ONE_PANEL, f"{name} has no PANELS table and is not in ONE_PANEL"


def test_the_tables_are_the_designed_ones():
    seen = {c.__name__: c for c in classes() if table(c) and "PANELS" in c.__dict__}
    assert set(seen) == set(TABLES)
    for name, cls in seen.items():
        assert {p.id: p.key for p in table(cls)} == TABLES[name], name
        assert all(isinstance(p, Panel) and p.title for p in table(cls))


def test_a_match_plays_with_the_fight_panels():
    assert PT.MatchFight.PANELS is FightPresenter.PANELS


@pytest.mark.parametrize("cls", [c for c in classes() if "PANELS" in c.__dict__], ids=lambda c: c.__name__)
def test_a_table_is_well_formed(cls):
    rows = table(cls)
    keys = [p.key for p in rows]
    assert len(set(keys)) == len(keys), f"{cls.__name__}: a key is on two panels"
    ids = [one for p in rows for one in p.id.split("|")]
    assert len(set(ids)) == len(ids)
    for p in rows:
        assert len(p.key) == 1 and p.key.isalpha(), f"{cls.__name__}: {p.key!r} is not a plain letter"  # no modifier
    taken = set(bound_keys(cls))
    for w in WIDGETS.get(cls.__name__, DEFAULT_WIDGETS):
        taken |= set(bound_keys(w))
    clash = [(p.key, a) for p in rows for k, a in taken if k == p.key and (cls.__name__, k, a) not in SHARED]
    assert not clash, f"{cls.__name__}: a panel key is also bound: {clash}"


def test_the_panel_bindings_are_the_tables():
    """Each table row has its binding on the class (or, for the fight, in KEY_GROUPS)."""
    for cls in (
        FDS.RosterDialog,
        SC.ScenarioPick,
        PS.FighterPick,
        PS.Menu,
        PS.TournamentPick,
        PS.SettingPick,
        PT.Bracket,
        EPR.EditorPresenter,
    ):
        panel_keys = {b.key for b in cls.BINDINGS if isinstance(b, BINDINGS) and "focus_panel" in b.action}
        assert panel_keys == {p.key for p in table(cls)}, cls.__name__
    fight = [b for _, group in FK.KEY_GROUPS for b in group]
    fight_keys = {b.key for b in fight if "focus_pane" in b.action or b.action == "story"}
    assert fight_keys == {p.key for p in FightPresenter.PANELS}


# ---------------------------------------------------------------------------- quit is ctrl+q


def quits(action: str) -> bool:
    return action.split("(")[0] in ("quit", "app.quit", "quit_safely")


def test_no_screen_binds_a_plain_q_to_quit():
    for c in classes():
        for b in c.__dict__.get("BINDINGS", ()):
            if isinstance(b, BINDINGS):
                assert not (b.key == "q" and quits(b.action)), f"{c.__name__} binds q to {b.action}"


# the presenters and programs a program starts with: the start menu, the fight screen, a match, the scenario picker,
# the bracket, the party picker, the campaign screen, the world screen, the DM app, the editor
FIRST = [
    PS.StartMenu,
    FightPresenter,
    PT.MatchFight,
    SC.ScenarioProgram,
    PT.Bracket,
    PC.PartyPicker,
    PC.Campaign,
    WS.WorldScreen,
    WS.DMWorld,
    EPR.EditorPresenter,
]


@pytest.mark.parametrize("cls", FIRST, ids=lambda c: c.__name__)
def test_ctrl_q_quits_every_program(cls):
    """test-suite, "Quit is ctrl+q everywhere": one ctrl+q, a priority binding that quits (the fight's closes it),
    shown in the footer as ^q."""
    found = [b for b in cls.BINDINGS if isinstance(b, BINDINGS) and b.key == "ctrl+q"]
    assert len(found) == 1 and found[0].priority, cls.__name__
    assert quits(found[0].action) or found[0].action == "close_fight"
    assert found[0].show and KY.key_display(found[0]) == "^q"


def test_a_new_program_without_ctrl_q_fails():
    """Scenario "A new app": a Program whose first presenter has no ctrl+q fails the check."""

    class Bare(Presenter):
        BINDINGS = ()

    class NewProgram(Program):
        BINDINGS = ()

        def first(self) -> Presenter:
            return Bare()

    with pytest.raises(AssertionError):
        test_ctrl_q_quits_every_program(Bare)
