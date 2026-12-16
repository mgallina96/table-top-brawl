"""Panel keys and quit keys, the static checks (ui-keyboard-polish): no app is started.

Every Screen, ModalScreen and App class of `fights`, and every presenter, either has a PANELS table (a key for each of its panels) or is
listed in ONE_PANEL with its reason; the tables are well formed and collide with no binding; `ctrl+q` quits every
top-level app and no plain `q` does. The tests that open the screens are test_panel_keys_fight.py and
test_panel_keys_editor.py."""

from __future__ import annotations

import importlib
import inspect
import pkgutil

import pytest
from textual.app import App
from textual.binding import Binding
from textual.screen import Screen
from textual.widgets import OptionList, RichLog, TextArea, Tree

import fights
from fights import editor as E
from fights import fight as F
from fights.ui import mapview as MV
from fights.present.editor import mapform as EMF
from fights.present.map.state import MAP_BINDINGS
from fights.present.editor import scnform as ESF
from fights.present.editor import presenter as EPR
from fights.present.editor import world_placer as EW
from fights.ui.fight import actions as FA
from fights.present import keys as KY
from fights.present.presenter import Presenter
from fights.present.start import screens as PS
from fights.ui.fight import start as FS
from fights.present import tournament as PT
from fights.ui.fight import tournament as FT
from fights.ui.panels import Panel

BINDINGS = (Binding, KY.Binding)  # a Textual binding, or a presenter's


def classes() -> list[type]:
    """Every Screen, App and Presenter class defined in `fights`."""
    out = []
    for m in pkgutil.walk_packages(fights.__path__, "fights."):
        mod = importlib.import_module(m.name)
        out += [
            c
            for _, c in inspect.getmembers(mod, inspect.isclass)
            if c.__module__ == mod.__name__ and issubclass(c, (Screen, App, Presenter))
        ]
    return out


def table(cls: type) -> tuple:
    """The class's PANELS (inherited ones count)."""
    return tuple(getattr(cls, "PANELS", ()))


# the classes with at most one panel, and why: the panel-key test asks nothing of them
ONE_PANEL = {
    "WorldApp": "a frame for the world screen (WorldMapScreen), which carries the panels",
    "DMApp": "a frame for the DM app's screen (DMMapScreen), which carries the panels",
    "Journal": "one scroll box, the journal",
    "Tend": "one list, the choices",
    "Count": "one field, the number",
    "PartnerPick": "one list, the partners",
    "DMMenu": "one list, the commands",
    "DMForm": "one form: its fields in order, Tab between them",
    "NameSave": "one field, the name",
    "Talk": "one list, the choices",
    "ViewModal": "the base of the dialogs' screens drawn from a presenter (each one's table is its presenter's)",
    "Replay": "the web replay viewer: it only steps through a log, nothing to focus",
    "IconLab": "the icon preview: one column of controls (Tab moves through them), the maps take no keys",
    "ScenarioApp": "its screens carry the keys (ScenarioPickScreen); the slot screen has the slots only",
    "SlotScreen": "one focusable panel, the slots (the card and the map can't take the focus)",
    "StartApp": "a frame for the home, menu and picker screens, which carry the keys",
    "PartyApp": "a frame for the party screen, which carries the keys",
    "TournamentApp": "a frame for the bracket's screen (BracketScreen), which carries the keys",
    "CampaignApp": "a frame for the campaign screen (CampaignScreen), which carries the keys",
    "Home": "two buttons, no panel",
    "Picker": "the start menu's presenters' base: they carry the keys",
    "Presenter": "the base of every presenter",
    "PresenterApp": "the Textual adapter's app: its presenters carry the keys",
    "PresenterScreen": "the Textual adapter's screen: its presenter's PANELS are copied onto each screen class",
    "PresenterModal": "the Textual adapter's dialog screen, likewise",
    "FightDialog": "the Textual adapter's fight dialog screen, likewise (its presenter's PANELS on each class)",
    "ViewScreen": "the Textual adapter's screen made per presenter, likewise",
    "MapPick": "one panel, the list (the map picker's presenter)",
    "Placement": "one panel, the map (the placement screen's presenter)",
    "Sides": "one scroll area around its controls (the sides screen's presenter)",
    "Slots": "one focusable panel, the slots (the slot screen's presenter)",
    "ScenarioPanes": "the scenario screens' base: they carry the keys",
    "FightScreen": "FightApp's screen of the fight presenter: the app carries the fight's panels (FightApp's row)",
    "TargetPick": "one panel, the list",
    "TurnPick": "one panel, the list",
    "FinisherPick": "one panel, the list, with a tick and its field under it",
    "FighterEdit": "a form: Tab goes through its fields, as the DM's forms",
    "SceneTags": "one panel, the tags field",
    "TextAsk": "one panel, the text field",
    "Spawn": "one panel, the object list",
    "KeysPresenter": "one scroll area",
    "LoadSaves": "one panel, the chronicle's saves (the start menu's Load screen)",
    "Sure": "a yes-or-no question, no panel",
    "PlacementScreen": "one panel, the map",
    "MapPickScreen": "one panel, the list",
    "TargetScreen": "one panel, the list",
    "TendScreen": "one panel, the list of what the fighter can do for the party",
    "JournalScreen": "one scroll area, the journal",
    "DMMenuScreen": "one panel, the list of the DM's commands",
    "DMFormScreen": "a dialog of controls (one DM command's form)",
    "TalkScreen": "one panel, the greeting's answers (the greeting above them is text)",
    "CountScreen": "one control, the number of a stack to move",
    "PartnerScreen": "one panel, the list of whom to trade with",
    "LoadScreen": "one panel, the chronicle's saves (its message line can't take the focus)",
    "SureScreen": "a yes-or-no question, no panel",
    "NameScreen": "a dialog of controls, the save's name",
    "EnvScreen": "one panel, the tags list",
    "SpawnScreen": "one panel, the object list",
    "SidesScreen": "one scroll area around its controls",
    "KeysScreen": "one scroll area",
    "AskScreen": "a dialog of controls",
    "NewCreatureScreen": "a dialog of controls",
    "NewFighterScreen": "a dialog of controls",
    "NewObjectScreen": "a dialog of controls",
    "NewTileScreen": "a dialog of controls",
    "NewTilesetScreen": "a dialog of controls",
    "RenameScreen": "a dialog of controls",
    "ConfirmScreen": "buttons only",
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
    "PickScreen": "one list",
    "DimPickScreen": "one list",
    "FolderPickScreen": "one list",
}

# the tables, key by key (a regression test for the letters: change one here when the design changes)
TABLES = {
    "FightApp": {"actions": "a", "map": "m", "side": "F", "detailbox": "D", "log|strip": "N"},
    "FightPresenter": {"actions": "a", "map": "m", "side": "F", "detailbox": "D", "log|strip": "N"},
    "ScenarioPickScreen": {"scnlist": "s", "scnbrief": "b"},
    "ScenarioPick": {"scnlist": "s", "scnbrief": "b"},
    "FighterPick": {"picksheets": "f", "pickcreatures": "c", "pickcard": "s"},
    "TournamentPick": {"tourlist": "t", "toursum": "s"},
    "Menu": {"menu": "m", "detail": "d"},
    "SettingPick": {"settinglist": "l"},
    "BracketScreen": {"stages": "b", "people": "s"},
    "Bracket": {"stages": "b", "people": "s"},
    "CampaignScreen": {"story": "s", "party": "p", "nextpane": "n"},
    "Campaign": {"story": "s", "party": "p", "nextpane": "n"},
    "CampaignPick": {"tourlist": "c", "toursum": "s"},
    "WorldPick": {"tourlist": "w", "toursum": "s"},
    "WorldMapScreen": {"worldmap": "m", "party": "p", "worldlog": "l"},
    "WorldScreen": {"worldmap": "m", "party": "p", "worldlog": "l"},
    "Trade": {"tradeleft": "a", "traderight": "b"},
    "PartyScreen": {"cands": "f", "crew": "p"},
    "Party": {"cands": "f", "crew": "p"},
    "RosterScreen": {"rosterlist": "l", "rostersummary": "d"},
    "RosterDialog": {"rosterlist": "l", "rostersummary": "d"},
    "TradeScreen": {"tradeleft": "a", "traderight": "b"},
    "EditorApp": {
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
TABLES["EditorPresenter"] = TABLES["EditorApp"]  # the editor presenter: the same panels and keys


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


# the widget classes whose bindings are active when a table's panels have the focus
WIDGETS = {
    "FightApp": [MV.MapView, FA.Selector, OptionList, RichLog],
    "EditorApp": [
        TreeKeys,
        PainterKeys,
        owner_map(ESF.PLACER_BINDINGS),
        owner_map(EW.PLACER_BINDINGS),
        Tree,
        OptionList,
        TextArea,
    ],
}
DEFAULT_WIDGETS = [OptionList]
# the painter's eyedropper `e` and the scenario's Entries `e`: the painter and the entries are never shown together
SHARED = {
    ("EditorApp", "e", "map_eyedrop"),
    # the world placer's group and place keys: the glyphs (map form) and the people (tournament form) never show with it
    ("EditorApp", "g", "wd_key('group')"),
    ("EditorApp", "p", "wd_key('place')"),
}


def bound_keys(cls: type) -> list[tuple[str, str]]:
    """(key, action) of the BINDINGS of `cls` and its bases, panel bindings left out."""
    out = []
    for c in cls.__mro__:
        for b in c.__dict__.get("BINDINGS", ()):
            if not isinstance(b, BINDINGS):
                continue
            if b.action.split("(")[0] in ("focus_panel", "focus_pane", "map"):
                continue
            out += [(k.strip(), b.action) for k in b.key.split(",")]
    return out


def test_every_screen_has_a_table_or_a_reason():
    names = {c.__name__ for c in classes()}
    assert set(ONE_PANEL) <= names, f"stale ONE_PANEL entries: {sorted(set(ONE_PANEL) - names)}"
    for c in classes():
        name = c.__name__
        if name in ("EditorApp",) or table(c):
            assert name not in ONE_PANEL, f"{name} has a PANELS table: take it out of ONE_PANEL"
        elif name in ("MatchApp", "FightApp"):
            continue
        else:
            assert name in ONE_PANEL, f"{name} has no PANELS table and is not in ONE_PANEL"


def test_the_tables_are_the_designed_ones():
    seen = {c.__name__: c for c in classes() if table(c) and "PANELS" in c.__dict__}
    assert set(seen) == set(TABLES)
    for name, cls in seen.items():
        assert {p.id: p.key for p in table(cls)} == TABLES[name], name
        assert all(isinstance(p, Panel) and p.title for p in table(cls))


def test_a_match_plays_with_the_fight_panels():
    assert FT.MatchApp.PANELS is F.FightApp.PANELS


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
        F.RosterScreen,
        F.ScenarioPickScreen,
        PS.FighterPick,
        PS.Menu,
        PS.TournamentPick,
        PS.SettingPick,
        FT.BracketScreen,
        E.EditorApp,
    ):
        panel_keys = {b.key for b in cls.BINDINGS if isinstance(b, BINDINGS) and "focus_panel" in b.action}
        assert panel_keys == {p.key for p in table(cls)}, cls.__name__
    fight_keys = {b.key for b in F.FightApp.BINDINGS if "focus_pane" in b.action}
    assert fight_keys | {"m"} == {p.key for p in F.FightApp.PANELS}  # `m` shows the map and focuses it (action `map`)
    assert next(b for b in F.FightApp.BINDINGS if b.key == "m").action == "map"


# ---------------------------------------------------------------------------- quit is ctrl+q


def quits(action: str) -> bool:
    return action.split("(")[0] in ("quit", "app.quit", "quit_safely")


def test_no_screen_binds_a_plain_q_to_quit():
    for c in classes():
        for b in c.__dict__.get("BINDINGS", ()):
            if isinstance(b, BINDINGS):
                assert not (b.key == "q" and quits(b.action)), f"{c.__name__} binds q to {b.action}"


@pytest.mark.parametrize(
    "cls", [F.FightApp, FT.MatchApp, FS.StartApp, F.ScenarioApp, PT.Bracket, E.EditorApp], ids=lambda c: c.__name__
)
def test_ctrl_q_quits_every_top_level_app(cls):
    """The bracket's ctrl+q is its presenter's (its app is a frame); the others' their app's."""
    found = [b for b in cls.BINDINGS if isinstance(b, BINDINGS) and b.key == "ctrl+q"]
    assert len(found) == 1 and found[0].priority and quits(found[0].action)


@pytest.mark.parametrize("cls", [FS.StartApp, PT.Bracket], ids=lambda c: c.__name__)
def test_the_start_menu_and_the_bracket_show_their_quit(cls):
    (b,) = [b for b in cls.BINDINGS if isinstance(b, BINDINGS) and b.key == "ctrl+q"]
    assert b.show and b.description == "Quit"
