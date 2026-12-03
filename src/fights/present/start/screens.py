"""The start menu's presenters.

The home, the New and Resume lists, the setting and fighter pickers, the tournament, campaign and world pickers.

`StartMenu` is the program: the folders, the settings, the saved runs and the note the menu opens with; each
presenter is given it. A presenter ends the app with a `Choice` (`ctx.exit()`), which `fights.ui.fight.start.menu()`
runs through the command line's paths. The Textual app is `fights.ui.fight.start.StartApp`; a test runs these in
`tests/present.py`'s harness.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import TYPE_CHECKING

from rich.text import Text

from fights.engine import fightfiles as F
from fights.engine import resolve as R
from fights.engine import saverepo as SR
from fights.engine import saves as SV
from fights.engine import settings as SET
from fights.present import events as EV
from fights.present import keys as KY
from fights.present import kit as K
from fights.present import saves as PSV
from fights.present.presenter import WARNING, Presenter, Program
from fights.present.start import runs as RN
from fights.present.start.runs import Choice

if TYPE_CHECKING:
    from collections.abc import Callable

NOT_HERE = "{} isn't in the web version yet: run `uv run fight` for it"
LEAVING = {  # what a Choice that leaves the menu is called in NOT_HERE
    RN.FIGHT: "New fight",
    RN.SCENARIO: "New scenario",
    RN.TOURNAMENT: "New tournament",
    RN.CAMPAIGN: "New campaign",
    RN.WORLD: "New world",
    RN.RESUME: "Resume",
}
FILL = {"width": "1fr", "height": "1fr"}
MESSAGE = {"height": "1", "color": "$warning", "padding": "0 1"}  # a picker's message line
PANES = {"height": "1fr"}  # the row of panes between the header and the message line


class StartMenu(Program):
    """The start menu as a program: its folders, settings and saved runs; it opens on the home."""

    TITLE = "TTBrawl"
    SUB_TITLE = "start"
    HELP_GROUP = "Start menu"

    def __init__(
        self,
        *,
        logs: str | Path,
        fighters: str | Path,
        scenarios: str | Path,
        tournaments: str | Path,
        campaigns: str | Path | None = None,
        worlds: str | Path | None = None,
        note: str = "",
        given: set[str] | frozenset[str] = frozenset(),
        only_menu: bool = False,
        refuse: Callable[[Choice], str | None] | None = None,
    ) -> None:
        """The menu over the folders given (--logs, --fighters, ...); `note` on the home's message line.

        Without a note, the hint to migrate when the saves are still in data/logs (saverepo.old_saves_note()).

        `given`: the folders the command line gave (fight.FOLDER_OPTIONS' keys): another setting picked keeps them.
        `only_menu`: the host shows the menu's own screens only (the web host, until the other screens move):
        choosing something that would leave the menu says so (NOT_HERE) and leaves the menu as it was. `refuse`:
        the host plays some choices (the web's play loop): what a choice opens that it can't, else None.
        """
        self.only_menu = only_menu
        self.refuse = refuse
        self.settings = RN.known_settings()
        self.given = set(given)
        self.folders: dict[str, str | Path] = {
            "logs": logs,
            "fighters": fighters,
            "scenarios": scenarios,
            "tournaments": tournaments,
            "campaigns": R.CAMPAIGNS_PATH if campaigns is None else campaigns,
            "worlds": R.WORLDS_PATH if worlds is None else worlds,
        }
        self.runs = RN.saved_runs(logs)
        self.note = note or SR.old_saves_note(logs)  # a sync warning first, else the saves still in data/logs

    def first(self) -> Home:
        """The home."""
        return Home(self)

    def setting_line(self) -> str:
        """The home's line under the buttons: the active setting's name."""
        active = SET.active()
        if active is None:
            try:
                active = SET.choose()
            except SystemExit:
                return ""
        return f"setting: {active.name}"

    def only_menu_here(self, presenter: Presenter, what: str) -> bool:
        """With `only_menu`: tell the user `what` isn't in this host yet (a warning) and answer True; else False."""
        if not self.only_menu:
            return False
        presenter.notify(NOT_HERE.format(what), WARNING)
        return True

    def not_here(self, presenter: Presenter, choice: Choice) -> bool:
        """`choice` opens what this host can't play yet: say so (a warning) and answer True; else False.

        With `only_menu` nothing leaves the menu; with `refuse`, what it names.
        """
        what = LEAVING.get(choice.kind, choice.kind) if self.only_menu else None
        if what is None and self.refuse is not None:
            what = self.refuse(choice)
        if what is None:
            return False
        presenter.notify(NOT_HERE.format(what), WARNING)
        return True

    def use_setting(self, setting: SET.Setting) -> None:
        """Make `setting` active for the rest of the run: its library, and its folders for those not given."""
        SET.activate(setting, self.settings or None)
        for key, (module, attr) in F.FOLDER_OPTIONS.items():
            if key in self.folders and key not in self.given:
                self.folders[key] = getattr(sys.modules[module], attr)


class Picker(Presenter):
    """What the start menu's screens share: their program, the message line's id, Esc back."""

    MSG = ""  # the message line's id

    def __init__(self, menu: StartMenu) -> None:
        """A screen of `menu`."""
        super().__init__()
        self.menu = menu

    def message_line(self) -> K.Static:
        """The message line."""
        return K.Static(self.message, id=self.MSG, style=MESSAGE)

    def action_back(self) -> None:
        """Esc: back to the screen before (the home, or New's list)."""
        if self.ctx is not None:
            self.ctx.pop()

    def exit(self, choice: Choice) -> None:
        """End the app with `choice` (a host with the menu only: says it isn't there yet, and stays)."""
        if self.menu.not_here(self, choice):
            return
        if self.ctx is not None:
            self.ctx.exit(choice)

    def push(self, presenter: Presenter, on_result: Callable[[object], None] | None = None) -> None:
        """Push `presenter`'s screen."""
        if self.ctx is not None:
            self.ctx.push(presenter, on_result)


class Home(Picker):
    """The home: the title and two buttons, New (a fight, a scenario, a tournament...) and Resume (a saved run).

    Enter (or a click) presses the focused button, `n` and `r` press them from anywhere on the screen, left and right
    move between them, `s` picks the setting. Resume with nothing saved says so. The menu's note is shown on the
    message line (what went wrong last time).
    """

    HELP_GROUP = "Home"
    BINDINGS = (
        KY.Binding("n", "new", "New"),
        KY.Binding("r", "resume", "Resume"),
        KY.Binding("s", "settings", "Setting"),
        KY.Binding("left", "focus_previous", "Previous button", show=False),
        KY.Binding("right", "focus_next", "Next button", show=False),
    )
    MSG = "homemsg"

    def __init__(self, menu: StartMenu) -> None:
        """The home of `menu`, New focused, its note on the message line."""
        super().__init__(menu)
        self.focused = "home-new"
        self.message = menu.note
        self.picked_setting: str | None = None  # the setting the picker answered last

    def view(self) -> K.Root:
        """The header, the title above the two buttons, the setting and message lines, the footer."""
        line = {"width": "100%", "height": "1", "margin": "1 0 0 0", "text-align": "center"}
        button = {"margin": "0 2", "min-width": "14"}
        home = K.Column(
            K.Static(RN.TITLE_ART, id="hometitle", style={"width": "auto", "color": "$warning", "text-style": "bold"}),
            K.Row(
                *(  # the focused button alone in the primary colour (a fixed primary New read as a second focus)
                    K.Button(id=bid, label=label, variant="primary" if self.focused == bid else "default", style=button)
                    for bid, label in (("home-new", "New"), ("home-resume", "Resume"))
                ),
                id="homebuttons",
                style={"width": "100%", "height": "auto", "margin": "2 0 0 0", "align": "center top"},
            ),
            K.Static(self.menu.setting_line(), id="homesetting", style=line | {"color": "$text-muted"}),
            K.Static(self.message, id=self.MSG, style=line | {"color": "$warning"}),
            id="home",
            style={"width": "auto", "height": "auto", "align": "center top"},
        )
        return K.Root(K.Header(), home, K.Footer(), style={"align": "center middle"})

    def on_pressed(self, event: EV.Pressed) -> None:
        """New or Resume pressed."""
        if event.target == "home-new":
            self.action_new()
        else:
            self.action_resume()

    def action_new(self) -> None:
        """New: the list of what can be started."""
        self.say("")
        self.push(Menu(self.menu, RN.NEW_MENU))

    def action_resume(self) -> None:
        """Resume: the saved runs (none: says so)."""
        if not self.menu.runs:
            self.say("nothing to resume yet")
            return
        self.say("")
        self.push(Menu(self.menu, RN.RESUME_MENU))

    def action_settings(self) -> None:
        """`s`: the settings list (none to pick from: says so)."""
        if not self.menu.settings:
            self.say("no setting to pick")
            return
        self.say("")
        self.push(SettingPick(self.menu), self.setting_picked)

    def setting_picked(self, sid: object) -> None:
        """The setting picker's answer: the id of the setting now active (None: Esc, nothing changed)."""
        if sid is not None:
            self.picked_setting = str(sid)


class SettingPick(Picker):
    """`s` on the home: the settings, each with what it extends, the active one highlighted.

    Enter makes the highlighted one active for the rest of the run (New lists its library) and pops with its id; Esc
    goes back unchanged.
    """

    HELP_GROUP = "Settings"
    PANELS = (KY.Panel("settinglist", "Settings", "l"),)
    BINDINGS = (
        KY.Binding("enter", "pick", "Use this setting", priority=True),
        KY.Binding("escape", "back", "Back"),
        *KY.panel_bindings(PANELS),
    )
    MSG = "settingmsg"
    LIST = "settinglist"

    def __init__(self, menu: StartMenu) -> None:
        """The list of the menu's settings, the active one highlighted."""
        super().__init__(menu)
        ids = list(menu.settings)
        active = SET.active()
        self.highlighted[self.LIST] = ids.index(active.id) if active is not None and active.id in ids else 0
        self.focused = self.LIST

    def view(self) -> K.Root:
        """The header, the list, the message line, the footer."""
        known = self.menu.settings
        options = []
        for s in known.values():
            label = Text(s.name, style="bold")
            if extends := RN.chain_text(s, known):
                label.append(f"\n{extends}", "dim")
            options.append(K.Option(s.id, label))
        ol = K.OptionList(
            id=self.LIST, options=tuple(options), highlighted=self.highlighted[self.LIST], style={"height": "1fr"}
        )
        pane = K.Pane(title=self.PANELS[0].title, key=self.PANELS[0].key, body=(ol,))
        return K.Root(K.Header(sub_title="setting"), pane, self.message_line(), K.Footer())

    def on_selected(self, _event: EV.Selected) -> None:
        """A click (or Enter) on a setting: use it."""
        self.action_pick()

    def action_pick(self) -> None:
        """Enter: the highlighted setting active, back to the home with its id."""
        h = self.highlighted.get(self.LIST)
        ids = list(self.menu.settings)
        if h is None or not 0 <= h < len(ids):
            return
        try:
            self.menu.use_setting(self.menu.settings[ids[h]])
        except SystemExit as e:
            self.say(str(e))
            return
        if self.ctx is not None:
            self.ctx.pop(ids[h])


class FighterPick(Picker):
    """New fight: the fighters folder's sheets (each ticked at most once) and the common creatures (any number).

    Space ticks the highlighted sheet, + and - add or remove one of the highlighted creature, Enter starts the fight
    once two or more fighters are chosen (else "pick at least two fighters"): the app exits with a FIGHT Choice.
    """

    HELP_GROUP = "New fight"
    PANELS = (
        KY.Panel("picksheets", "Fighters", "f"),
        KY.Panel("pickcreatures", "Creatures", "c"),
        KY.Panel("pickcard", "Fighter", "s"),
    )
    BINDINGS = (
        KY.Binding("enter", "start", "Start the fight", priority=True),
        KY.Binding("space", "tick", "Tick or untick the sheet"),
        KY.Binding("plus", "count(1)", "One more creature"),
        KY.Binding("minus", "count(-1)", "One fewer creature"),
        KY.Binding("escape", "back", "Back"),
        *KY.panel_bindings(PANELS),
    )
    MSG = "pickmsg"
    SHEETS, CREATURES = "picksheets", "pickcreatures"

    def __init__(self, menu: StartMenu, sheets: list[tuple[str, str]], creatures: list[dict]) -> None:
        """The sheets `sheets` ((name, path), F.sheet_options()) and the creature templates `creatures`."""
        super().__init__(menu)
        self.sheets = list(sheets)
        self.names = {path: name for name, path in self.sheets}
        self.creatures = [t for t in creatures if t.get("id")]
        self.counts = {t["id"]: 0 for t in self.creatures}
        self.selected[self.SHEETS] = []  # the ticked sheets, in the order they were ticked
        self.highlighted[self.SHEETS] = 0 if self.sheets else None  # a list built with options starts on the first
        self.highlighted[self.CREATURES] = 0 if self.creatures else None
        self.focused = self.SHEETS

    @property
    def picked(self) -> list[str]:
        """The ticked sheets, in the order they were ticked."""
        return self.selected[self.SHEETS]

    def creature_label(self, t: dict) -> Text:
        """A creature's line: its name, and how many are in (×N)."""
        out = Text(str(t.get("name", t["id"])))
        if n := self.counts[t["id"]]:
            out.append(f"  ×{n}", "bold")
        return out

    def card(self) -> Text | str:
        """The highlighted sheet's card ("(highlight a sheet)" before one is)."""
        h = self.highlighted.get(self.SHEETS)
        if h is None or not 0 <= h < len(self.sheets):
            return "(highlight a sheet)"
        return F.sheet_card(self.sheets[h][1])

    def view(self) -> K.Root:
        """The header, the sheets, the creatures and the highlighted sheet's card, the message line, the footer."""
        twice = {n for n, _ in self.sheets if [m for m, _ in self.sheets].count(n) > 1}
        sheets = K.SelectionList(
            id=self.SHEETS,
            options=tuple(
                K.Option(p, Text(n).append(f"  {Path(p).name}", "dim") if n in twice else Text(n))
                for n, p in self.sheets
            ),
            highlighted=self.highlighted.get(self.SHEETS),
            selected=tuple(self.picked),
            style=FILL,
        )
        creatures = K.OptionList(
            id=self.CREATURES,
            options=tuple(K.Option(t["id"], self.creature_label(t)) for t in self.creatures),
            highlighted=self.highlighted.get(self.CREATURES),
            style=FILL,
        )
        f, c, s = self.PANELS
        panes = K.Row(
            K.Pane(title=f.title, key=f.key, body=(sheets,)),
            K.Pane(title=c.title, key=c.key, body=(creatures,)),
            K.Pane(
                title=s.title,
                key=s.key,
                body=(K.Static(self.card(), id="pickcardtext"),),
                id="pickcard",
                scroll=True,
                style=FILL,
            ),
            id="pickpanes",
            style=PANES,
        )
        return K.Root(K.Header(sub_title="new fight: pick the fighters"), panes, self.message_line(), K.Footer())

    def on_toggled(self, event: EV.Toggled) -> None:
        """A sheet ticked: unticked again when its fighter is already picked."""
        if event.target != self.SHEETS or not event.on:
            return
        name = self.names.get(event.option)
        if name in {self.names.get(p) for p in self.picked if p != event.option}:
            self.picked.remove(event.option)
            self.say(f"{name} is already picked")

    def action_tick(self) -> None:
        """Space (in the creatures list): tick or untick the sheet highlighted in the fighters list."""
        h = self.highlighted.get(self.SHEETS)
        if h is None or not 0 <= h < len(self.sheets):
            return
        path = self.sheets[h][1]
        self.handle(EV.Toggled(self.SHEETS, path, path not in self.picked))

    def action_count(self, step: int) -> None:
        """+ / -: one more, or one fewer, of the highlighted creature."""
        h = self.highlighted.get(self.CREATURES)
        if h is None or not 0 <= h < len(self.creatures):
            return
        cid = self.creatures[h]["id"]
        self.counts[cid] = max(0, self.counts[cid] + step)

    def fighters(self) -> int:
        """How many fighters are chosen (a trap doesn't count)."""
        return len(self.picked) + sum(self.counts[t["id"]] for t in self.creatures if not R.fixed(t))

    def action_start(self) -> None:
        """Enter: the fight, with two or more fighters."""
        if self.fighters() < F.MIN_FIGHTERS:
            self.say("pick at least two fighters")
            return
        creatures = [t["id"] for t in self.creatures for _ in range(self.counts[t["id"]])]
        self.exit(Choice(RN.FIGHT, sheets=list(self.picked), creatures=creatures))


class TournamentPick(Picker):
    """New tournament: the tournaments folder's tournaments beside a summary of the highlighted one.

    An unusable one is dimmed with its first lint error, and Enter on it says why; Enter on a usable one exits the
    app with a TOURNAMENT Choice (its file).
    """

    HELP_GROUP = "New tournament"
    PANELS = (KY.Panel("tourlist", "Tournaments", "t"), KY.Panel("toursum", "Summary", "s"))
    BINDINGS = (
        KY.Binding("enter", "start", "Start the tournament", priority=True),
        KY.Binding("escape", "back", "Back"),
        *KY.panel_bindings(PANELS),
    )
    MSG = "tourmsg"
    KEY = "tournament"  # the catalog entries' record key
    SUB_TITLE = "new tournament"
    LIST = "tourlist"

    def __init__(self, menu: StartMenu, entries: list[dict], folder: str | Path | None = None) -> None:
        """The catalog `entries` (tournament_entries()), files shown relative to `folder`."""
        super().__init__(menu)
        self.entries = list(entries)
        self.folder = folder
        usable = [i for i, e in enumerate(self.entries) if e[self.KEY] is not None]
        self.highlighted[self.LIST] = (usable[0] if usable else 0) if self.entries else None
        self.focused = self.LIST

    @property
    def current(self) -> dict | None:
        """The highlighted entry, or None."""
        i = self.highlighted.get(self.LIST)
        return self.entries[i] if i is not None and 0 <= i < len(self.entries) else None

    def entry_label(self, e: dict) -> Text:
        """A tournament's lines in the list."""
        return RN.tournament_label(e, self.folder)

    def entry_summary(self, rec: dict) -> Text:
        """A tournament's summary."""
        return RN.tournament_summary(rec)

    def choice(self, e: dict) -> Choice:
        """The Choice that starts tournament `e`."""
        return Choice(RN.TOURNAMENT, path=e["path"])

    @property
    def summary(self) -> Text:
        """The highlighted entry's summary (an unusable one: why)."""
        e = self.current
        if e is None:
            return Text(f"(no {self.KEY})")
        if e[self.KEY] is None:
            return Text(f"{F.map_file(e['path'], self.folder)}: can't use this {self.KEY}\n{e['error']}")
        return self.entry_summary(e[self.KEY])

    def view(self) -> K.Root:
        """The header, the list beside the summary, the message line, the footer."""
        ol = K.OptionList(
            id=self.LIST,
            options=tuple(K.Option(f"entry{i}", self.entry_label(e)) for i, e in enumerate(self.entries)),
            highlighted=self.highlighted.get(self.LIST),
            style={"width": "2fr", "height": "1fr"},
        )
        lst, summ = self.PANELS
        panes = K.Row(
            K.Pane(title=lst.title, key=lst.key, body=(ol,)),
            K.Pane(
                title=summ.title,
                key=summ.key,
                body=(K.Static(self.summary, id="toursumtext"),),
                id="toursum",
                scroll=True,
                style={"width": "3fr", "height": "1fr"},
            ),
            id="tourpanes",
            style=PANES,
        )
        return K.Root(K.Header(sub_title=self.SUB_TITLE), panes, self.message_line(), K.Footer())

    def on_highlighted(self, _event: EV.Highlighted) -> None:
        """Another entry highlighted: the message line cleared (the summary follows)."""
        self.say("")

    def action_start(self) -> None:
        """Enter: the highlighted entry starts (an unusable one says why)."""
        e = self.current
        if e is None:
            return
        if e[self.KEY] is None:
            self.say(f"can't use {F.map_file(e['path'], self.folder)}: {e['error']}")
            return
        self.exit(self.choice(e))


class CampaignPick(TournamentPick):
    """New campaign: the campaigns folder's campaigns beside a summary of the highlighted one.

    An unusable one is dimmed with its first lint error, and Enter on it says why; Enter on a usable one exits the
    app with a CAMPAIGN Choice (its file).
    """

    HELP_GROUP = "New campaign"
    PANELS = (KY.Panel("tourlist", "Campaigns", "c"), KY.Panel("toursum", "Summary", "s"))
    BINDINGS = (
        KY.Binding("enter", "start", "Start the campaign", priority=True),
        KY.Binding("escape", "back", "Back"),
        *KY.panel_bindings(PANELS),
    )
    KEY = "campaign"
    SUB_TITLE = "new campaign"

    def entry_label(self, e: dict) -> Text:
        """A campaign's lines in the list."""
        return RN.campaign_label(e, self.folder)

    def entry_summary(self, rec: dict) -> Text:
        """A campaign's summary."""
        return RN.campaign_summary(rec)

    def choice(self, e: dict) -> Choice:
        """The Choice that starts campaign `e`."""
        return Choice(RN.CAMPAIGN, path=e["path"])


class WorldPick(TournamentPick):
    """New world: the worlds folder's worlds beside a summary of the highlighted one.

    An unusable one is dimmed with its first lint error, and Enter on it says why; Enter on a usable one exits the
    app with a WORLD Choice (its file).
    """

    HELP_GROUP = "New world"
    PANELS = (KY.Panel("tourlist", "Worlds", "w"), KY.Panel("toursum", "Summary", "s"))
    BINDINGS = (
        KY.Binding("enter", "start", "Start the world", priority=True),
        KY.Binding("escape", "back", "Back"),
        *KY.panel_bindings(PANELS),
    )
    KEY = "world"
    SUB_TITLE = "new world"

    def entry_label(self, e: dict) -> Text:
        """A world's lines in the list."""
        return RN.world_label(e, self.folder)

    def entry_summary(self, rec: dict) -> Text:
        """A world's summary."""
        return RN.world_summary(rec)

    def choice(self, e: dict) -> Choice:
        """The Choice that starts world `e`."""
        return Choice(RN.WORLD, path=e["path"])


class Menu(Picker):
    """New's or Resume's list beside a pane that says what the highlighted entry is; Esc back to the home.

    New lists New fight, New scenario, New tournament, New campaign and New world; Resume the logs folder's runs
    (saved_runs()). Enter (or a click) opens the highlighted entry: New fight, New tournament, New campaign and New
    world push their pickers, New scenario and a saved run end the app with their Choice (a run that can't be read
    says why and stays). `l` on a chronicle opens its Load screen (PSV.LoadSaves): the save picked is loaded, then
    the chronicle resumed.
    """

    HELP_GROUP = "New and Resume"
    PANELS = (KY.Panel("menu", "New", "m"), KY.Panel("detail", "Details", "d"))
    BINDINGS = (
        KY.Binding("enter", "open", "Open or start"),
        KY.Binding("l", "load_saves", "A chronicle's saves", show=False),
        KY.Binding("escape", "back", "Back"),
        *KY.panel_bindings(PANELS),
    )
    MSG = "startmsg"
    LIST = "menu"

    def __init__(self, menu: StartMenu, kind: str) -> None:
        """The list of `kind` (NEW_MENU or RESUME_MENU), its first entry highlighted."""
        super().__init__(menu)
        self.kind = kind
        self.highlighted[self.LIST] = 0
        self.focused = self.LIST

    def ids(self) -> list[str]:
        """The entries' ids: NEW's keys, or run0, run1... for the saved runs."""
        return list(RN.NEW) if self.kind == RN.NEW_MENU else [f"run{i}" for i in range(len(self.menu.runs))]

    def highlighted_id(self) -> str | None:
        """The id of the highlighted entry."""
        h = self.highlighted.get(self.LIST)
        ids = self.ids()
        return ids[h] if h is not None and 0 <= h < len(ids) else None

    def current_run(self) -> dict | None:
        """The highlighted saved run, or None (a new entry)."""
        key = self.highlighted_id() or ""
        return self.menu.runs[int(key[3:])] if key.startswith("run") else None

    @property
    def detail(self) -> Text:
        """The detail pane for the highlighted entry."""
        key = self.highlighted_id()
        run = self.current_run()
        if run is not None:
            return RN.run_detail(run)
        if key in RN.NEW:
            label, _, text = RN.NEW[key]
            return Text(label, style="bold").append(f"\n\n{text}")
        return Text("")

    def view(self) -> K.Root:
        """The header, the list beside the detail pane, the message line, the footer."""
        if self.kind == RN.NEW_MENU:
            options = [
                K.Option(key, Text(label, style="bold").append(f"\n{line}", "dim"))
                for key, (label, line, _) in RN.NEW.items()
            ]
        else:
            options = [K.Option(f"run{i}", RN.run_label(r)) for i, r in enumerate(self.menu.runs)]
        ol = K.OptionList(
            id=self.LIST,
            options=tuple(options),
            highlighted=self.highlighted.get(self.LIST),
            style={"width": "2fr", "height": "1fr"},
        )
        menu, detail = self.PANELS
        panes = K.Row(
            K.Pane(title="New" if self.kind == RN.NEW_MENU else "Resume", key=menu.key, body=(ol,)),
            K.Pane(
                title=detail.title,
                key=detail.key,
                body=(K.Static(self.detail, id="detailtext"),),
                id="detail",
                scroll=True,
                style={"width": "3fr", "height": "1fr"},
            ),
            id="startpanes",
            style=PANES,
        )
        sub = "new" if self.kind == RN.NEW_MENU else "resume"
        return K.Root(K.Header(sub_title=sub), panes, self.message_line(), K.Footer())

    def on_selected(self, event: EV.Selected) -> None:
        """Enter (or a click) on an entry: open it."""
        if event.target == self.LIST:
            self.action_open()

    def action_open(self) -> None:
        """Enter: open or start the highlighted entry."""
        self.say("")
        key = self.highlighted_id()
        if key in RN.NEW and self.menu.only_menu_here(self, RN.NEW[key][0]):
            return
        if key == "new_fight":
            sheets = F.sheet_options(self.menu.folders["fighters"])
            self.push(FighterPick(self.menu, sheets, R.common_creatures()))
        elif key == "new_scenario":
            self.open_scenario()
        elif key in OPENERS:
            self.open_catalog(*OPENERS[key])
        elif (run := self.current_run()) is not None:
            if run["error"]:
                self.say(f"can't read {Path(run['path']).name}: {run['error']}")
            else:
                self.exit(Choice(RN.RESUME, path=run["path"]))

    def open_scenario(self) -> None:
        """New scenario: on to the picker, unless the scenarios folder has no usable scenario."""
        try:
            entries = F.scenario_entries(self.menu.folders["scenarios"])
        except SystemExit:
            entries = []
        if any(e["scenario"] is not None and not e["error"] for e in entries):
            self.exit(Choice(RN.SCENARIO))
        else:
            self.say(f"no usable scenario in {self.menu.folders['scenarios']}")

    def open_catalog(
        self, folder_key: str, word: str, entries: Callable[..., list[dict]], picker: type[TournamentPick]
    ) -> None:
        """New tournament, campaign or world: the folder's list (a missing or empty folder says so)."""
        folder = self.menu.folders[folder_key]
        try:
            found = entries(folder, self.menu.folders["scenarios"])
        except SystemExit as e:
            self.say(str(e))
            return
        if not found:
            self.say(f"no {word} in {folder}")
            return
        self.push(picker(self.menu, found, folder))

    def action_load_saves(self) -> None:
        """`l` on a chronicle in Resume: its Load screen; the save picked loaded, then the chronicle resumed at it."""
        run = self.current_run()
        if self.kind != RN.RESUME_MENU or run is None or run["kind"] != RN.CHRONICLE or run["error"]:
            return
        folder = Path(run["path"])

        def picked(sid: object) -> None:
            if not sid:
                return
            try:
                SV.load(folder, str(sid))
            except (ValueError, OSError, SystemExit) as e:
                self.say(str(e))
                return
            self.exit(Choice(RN.RESUME, path=run["path"]))

        self.say("")
        self.push(PSV.LoadSaves(folder, lambda: SV.load_refusal(folder)), picked)


OPENERS: dict[str, tuple[str, str, Callable[..., list[dict]], type[TournamentPick]]] = {
    "new_tournament": ("tournaments", "tournament", RN.tournament_entries, TournamentPick),
    "new_campaign": ("campaigns", "campaign", RN.campaign_entries, CampaignPick),
    "new_world": ("worlds", "world", RN.world_entries, WorldPick),
}
