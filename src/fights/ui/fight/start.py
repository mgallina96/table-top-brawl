"""The start menu: what bare `fight` opens (the home: New, a fight, scenario, tournament, campaign or world; Resume).

`fight.main()` with nothing on the command line saying what to play runs `menu()`: the `StartApp` runs and returns
a `Choice` (or None: quit), the choice is turned into the command line's arguments (`--resume`, sheets and
`--creature`, the scenario picker, `--tournament`, `--campaign`, `--world`) and run through `fight.run_target()` (the
same paths the command line takes), then the menu runs again with its lists read again, one app at a time. An error of
the path that ran (a fight already over, a sheet gone) comes back as a line on the menu instead of ending the program.
"""

from __future__ import annotations

import argparse
import contextlib
import copy
import datetime as dt
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, ClassVar, NoReturn

from rich.text import Text
from textual.actions import SkipAction
from textual.app import App, ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import Screen
from textual.widgets import Button, Footer, Header, OptionList, SelectionList, Static
from textual.widgets.option_list import Option
from textual.widgets.selection_list import Selection

from fights import fight as F
from fights.engine import campaign as C
from fights.engine import resolve as R
from fights.engine import saves as SV
from fights.engine import schema as S
from fights.engine import settings as SET
from fights.engine import tournament as T
from fights.engine import world as W
from fights.ui.fight import saves as FSV
from fights.ui.panels import Panel, PanelKeys, panel_bindings, title_with_key
from fights.ui.ticks import TickList

if TYPE_CHECKING:
    from collections.abc import Iterator

RESUME, FIGHT, SCENARIO, TOURNAMENT, CAMPAIGN = "resume", "fight", "scenario", "tournament", "campaign"  # Choices
WORLD, CHRONICLE = "world", "chronicle"  # a world's Choice; a saved chronicle's kind
NEW_MENU, RESUME_MENU = "new", "resume"  # the home's two lists (MenuScreen)
TITLE_ART = "\n".join(  # the home's title, "TTBrawl"
    (
        r" _____ _____ ____                     _",
        r"|_   _|_   _| __ ) _ __ __ ___      _| |",
        r"  | |   | | |  _ \| '__/ _` \ \ /\ / / |",
        r"  | |   | | | |_) | | | (_| |\ V  V /| |",
        r"  |_|   |_| |____/|_|  \__,_| \_/\_/ |_|",
    )
)
CLI_FOLDER = "cli"  # the fights-resolve CLI's fight in the logs folder: never listed
STAMP = "%Y-%m-%d_%H%M%S"  # how a fight's or tournament's folder name starts
STAMP_LEN = 17  # the characters of STAMP's output
NEW = {  # the menu's first entries: id -> (label, the line under it, what the detail pane says)
    "new_fight": (
        "New fight",
        "pick fighters and creatures",
        (
            "Pick two or more fighters from the fighters folder and any common creatures, then the map, the sides "
            "and the placement."
        ),
    ),
    "new_scenario": (
        "New scenario",
        "a scenario and its slots",
        "Pick a scenario of the scenarios folder, then a fighter for each of its slots.",
    ),
    "new_tournament": (
        "New tournament",
        "a cup of the tournaments folder",
        "Pick a tournament of the tournaments folder: its bracket opens, auto-play paused.",
    ),
    "new_campaign": (
        "New campaign",
        "a party through a string of scenarios",
        "Pick a campaign of the campaigns folder, then its party: the campaign screen opens on its first step.",
    ),
    "new_world": (
        "New world",
        "a party walks a world",
        "Pick a world of the worlds folder, then its party: the world screen opens at its start, on the first day.",
    ),
}


@dataclass
class Choice:
    """What the start menu hands main(): `kind` (RESUME, FIGHT, SCENARIO, TOURNAMENT, CAMPAIGN or WORLD).

    `path`: the folder to resume, or the tournament, campaign or world file; `sheets` and `creatures` (ids, one per
    creature): a fight's.
    """

    kind: str
    path: str | None = None
    sheets: list[str] = field(default_factory=list)
    creatures: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------- settings


def known_settings() -> dict[str, SET.Setting]:
    """Every setting of the data root ({} when one can't be read: the menu goes on in the active one)."""
    try:
        return SET.read_settings()
    except SystemExit:
        return {}


def chain_text(setting: SET.Setting, known: dict[str, SET.Setting]) -> str:
    """What a setting extends, for its line in the settings list: "extends Base" ("" for none)."""
    try:
        line = SET.chain(setting, known)[1:]
    except SystemExit as e:
        return str(e)
    return ("extends " + " > ".join(s.name for s in line)) if line else ""


def setting_name(setting_id: str | None, known: dict[str, SET.Setting]) -> str:
    """A setting's display name by id (None: the default one's), else the id itself."""
    if setting_id is None:
        try:
            return SET.choose(env=False).name
        except SystemExit:
            return ""
    return known[setting_id].name if setting_id in known else setting_id


# ---------------------------------------------------------------------------- what can be resumed


def started_text(folder_name: str) -> str:
    """When a run started, from its folder's name: "27 Oct 09:52" ("" when the name isn't a date and time)."""
    try:
        when = dt.datetime.strptime(folder_name[:STAMP_LEN], STAMP)  # noqa: DTZ007  a local time, shown as one
    except ValueError:
        return ""
    return f"{when.day} {when:%b %H:%M}"


def _run(folder: Path, kind: str, name: str, **rest: object) -> dict:
    """A saved run's entry: {path, kind, name, setting, started, progress, fighters, map, error}."""
    entry = {"path": str(folder), "kind": kind, "name": name, "started": started_text(folder.name)}
    return entry | {"setting": "", "progress": "", "fighters": [], "map": None, "error": None} | rest


def with_setting(run: dict, known: dict[str, SET.Setting]) -> dict:
    """A saved run's entry with its setting's name; a setting that doesn't exist makes it unusable."""
    try:
        saved = SET.run_setting(run["path"])
    except SystemExit as e:
        return run if run["error"] else {**run, "error": str(e)}
    if saved is not None and known and saved not in known:
        return {**run, "setting": saved, "error": f"unknown setting {saved!r}"}
    return {**run, "setting": setting_name(saved, known)}


def tournament_run(folder: Path) -> dict:
    """The tournament saved in `folder` as a saved run (progress: its next match, or its winner)."""
    try:
        state = T.TournamentState.load(folder)
        nxt = state.next_match()
        if state.winner:
            progress = f"won by {state.winner}"
        elif nxt is not None:
            a, b = state.match(*nxt)["slots"]
            progress = f"next: {a} vs {b} ({state.stage_label(nxt[0])})"
        else:
            progress = "not drawn yet"
        return _run(folder, TOURNAMENT, state.record["name"], progress=progress, fighters=state.entrant_names())
    except (SystemExit, KeyError, TypeError, ValueError, AttributeError, IndexError, StopIteration) as e:
        return _run(folder, TOURNAMENT, folder.name, error=str(e) or type(e).__name__)


def campaign_run(folder: Path) -> dict:
    """The campaign saved in `folder` as a saved run (progress: its next step's scenario, or how it ended)."""
    try:
        state = C.CampaignState.load(folder)
        if state.over:
            won = state.ending_record(state.ending)["result"] == "win"
            progress = "the end: " + ("a win" if won else "a loss")
        else:
            progress = f"next: {state.step(state.next)['scenario_name']}"
        return _run(
            folder,
            CAMPAIGN,
            state.record["name"],
            progress=progress,
            fighters=[state.name_of(n) + (" (dead)" if n in state.dead else "") for n in state.party],
        )
    except (SystemExit, KeyError, TypeError, ValueError, AttributeError, IndexError, StopIteration) as e:
        return _run(folder, CAMPAIGN, folder.name, error=str(e) or type(e).__name__)


def chronicle_run(folder: Path) -> dict:
    """The chronicle saved in `folder` as a saved run (progress: the party's map and the clock, or "over").

    Only the log's header and the state file are read (and the world, for its map's name): nothing is written.
    """
    try:
        header, _ = W.read_log(folder)
        state = json.loads((folder / W.STATE_FILE).read_text(encoding="utf-8"))
        names = {f["id"]: f["name"] for f in state["fighters"]}
        fighters = [names[n] + (" (dead)" if n in state["dead"] else "") for n in state["party"]]
        if state.get("over"):
            progress = "over"
        else:
            where = state["at"]["map"]
            with contextlib.suppress(SystemExit, KeyError, OSError, ValueError):
                where = W.map_name(W.load_world(W.world_file(header)), where)
            clock = W.clock_text(state["clock"])
            progress = f"{where}, {clock[:1].lower()}{clock[1:]}"
        return _run(folder, CHRONICLE, header.get("world_name", folder.name), progress=progress, fighters=fighters)
    except (SystemExit, KeyError, TypeError, ValueError, AttributeError, IndexError, OSError) as e:
        return _run(folder, CHRONICLE, folder.name, error=str(e) or type(e).__name__)


def fight_run(folder: Path) -> dict:
    """The fight saved in `folder` as a saved run (a scenario's, or one of sheets; progress: its round)."""
    try:
        saved = F.load_settings(folder)
    except (SystemExit, AttributeError, TypeError, ValueError) as e:
        return _run(folder, FIGHT, folder.name, error=str(e) or type(e).__name__)
    names = [F.sheet_name(s) or Path(s).stem for s in saved["sheets"]]
    state = saved["scenario_state"] or {}
    round_no = state.get("round") if isinstance(state.get("round"), int) else saved["round"]
    kind = SCENARIO if saved["scenario"] else FIGHT
    name = saved["scenario_name"] or ", ".join(names) or folder.name
    where = _file_name(saved["map"] or str(R.default_map_path()))  # the map's name
    return _run(folder, kind, name, progress=f"round {round_no}", fighters=names, map=where)


def saved_runs(logs: str | Path) -> list[dict]:
    """The runs of the logs folder that can be resumed, newest first (by folder name).

    Each top-level folder holding a chronicle (W.STATE_FILE), a campaign (C.STATE_FILE), a tournament (T.STATE_FILE)
    or a fight (F.SETTINGS), the CLI's `cli` folder left out: {path, kind (CHRONICLE, CAMPAIGN, TOURNAMENT, SCENARIO
    or FIGHT), name, started,
    progress, fighters, map, error (why it can't be read, else None)}. Only the small settings and state files are read.
    """
    root = Path(logs)
    if not root.is_dir():
        return []
    known = known_settings()
    out = []
    for folder in sorted((d for d in root.iterdir() if d.is_dir() and d.name != CLI_FOLDER), reverse=True):
        if (folder / W.STATE_FILE).is_file():
            out.append(chronicle_run(folder))
        elif (folder / C.STATE_FILE).is_file():
            out.append(campaign_run(folder))
        elif (folder / T.STATE_FILE).is_file():
            out.append(tournament_run(folder))
        elif (folder / F.SETTINGS).is_file():
            out.append(fight_run(folder))
        else:
            continue
        out[-1] = with_setting(out[-1], known)
    return out


def run_label(run: dict) -> Text:
    """A saved run's two lines in the menu: its name, then its kind, start and progress (a broken one dimmed)."""
    if run["error"]:
        return Text(f"{run['name']}\nunusable · {run['started']}", style="dim")
    out = Text(run["name"], style="bold")
    line = (run["kind"], run["setting"], run["started"], run["progress"])
    out.append("\n" + " · ".join(x for x in line if x), style="dim")
    return out


def run_detail(run: dict) -> Text:
    """The detail pane for a saved run: what it is, who is in it, where, how far it got."""
    out = Text(run["name"], style="bold")
    if run["error"]:
        out.append(f"\n\ncan't read {Path(run['path']).name}\n{run['error']}")
        return out
    out.append(f"\n{run['kind']}, started {run['started'] or '(unknown)'}\n{run['progress']}\n")
    out.append("Setting: ", "bold")
    out.append(f"{run['setting']}\n\n")
    team = {TOURNAMENT: "Entrants", CAMPAIGN: "Party", CHRONICLE: "Party"}.get(run["kind"], "Fighters")
    out.append(team + ": ", "bold")
    out.append(", ".join(run["fighters"]) or "(none)")
    if run["map"]:
        out.append("\nMap: ", "bold")
        out.append(run["map"])
    out.append(f"\nFolder: {Path(run['path']).name}\n\nEnter goes on with it.", "dim")
    if run["kind"] == CHRONICLE:
        out.append("\nl: its saves (the Load screen).", "dim")
    return out


# ---------------------------------------------------------------------------- tournaments


def _file_name(path: str | None) -> str:
    """The `name` in a JSON file (a scenario's, a map's), else its stem."""
    if not path:
        return "(not found)"
    with contextlib.suppress(OSError, ValueError, AttributeError):
        return str(json.loads(Path(path).read_text(encoding="utf-8"))["name"])
    return Path(path).stem


def _entrant_lines(rec: dict) -> Text:
    """A tournament summary's entrants: the participants, or each team with its members."""
    out = Text()
    entrants = rec["entrants"]
    if rec["team_size"] > 1:
        out.append(f"Entrants ({len(entrants)} teams of {rec['team_size']}):", "bold")
        for e in entrants:
            out.append(f"\n  {e['name']}: {', '.join(e['members'])}")
    else:
        out.append(f"Entrants ({len(entrants)}): ", "bold")
        out.append(", ".join(e["name"] for e in entrants))
    return out


def tournament_summary(rec: dict) -> Text:
    """The summary of a loaded tournament: format, entrants, who the AI plays, rounds, recovery and playoff."""
    out = Text(rec["name"], style="bold")
    fmt = "round robin" if rec["format"] == S.ROUND_ROBIN else "knockout"
    if rec["playoff"]:
        fmt += f", then a playoff of the top {rec['playoff']}"
    out.append("\n\nFormat: ", "bold")
    out.append(fmt + "\n")
    out.append_text(_entrant_lines(rec))
    ai = [f["name"] for f in rec["fighters"] if f["auto"]]
    out.append("\nAI at the start: ", "bold")
    out.append(", ".join(ai) or "nobody (you play everyone)")
    lists = (
        ("Rounds", rec["rounds"], rec["high_risk_rounds"]),
        ("Playoff rounds", rec["playoff_rounds"], rec["high_risk_playoff_rounds"]),
    )
    for title, rounds, risky in lists:
        if rounds:
            out.append(f"\n{title}:", "bold")
            for i, (path, high) in enumerate(zip(rounds, risky, strict=True), 1):
                out.append(f"\n  {i}. {_file_name(path)}" + S.high_risk_note(int(high)))
    out.append("\nRecovery: ", "bold")
    out.append("full between rounds" if rec["full_recovery"] else "wounds carry over, one heals between rounds")
    return out


def tournament_label(entry: dict, folder: str | Path | None) -> Text:
    """A tournament's two lines in the list: its name, then format and size (an unusable one: its first error)."""
    rec = entry["tournament"]
    if rec is None:
        return Text(f"{F.map_file(entry['path'], folder)}\nunusable: {entry['error']}", style="dim")
    out = Text(rec["name"], style="bold")
    fmt = "round robin" if rec["format"] == S.ROUND_ROBIN else "knockout"
    out.append(f"\n{fmt} · {len(rec['entrants'])} entrants · {len(rec['rounds'])} rounds", style="dim")
    return out


def tournament_entries(folder: str | Path, scenarios: str | Path) -> list[dict]:
    """T.tournament_catalog() of `folder`, each error without the file's path in front."""
    out = []
    for e in T.tournament_catalog(folder, scenarios):
        error = e["error"]
        if error:
            error = error.removeprefix(f"{Path(e['path']).resolve()}: ")
        out.append({**e, "error": error})
    return out


# ---------------------------------------------------------------------------- the screens


class PickFrame:
    """What the pushed screens share: the message line and Esc back to the menu."""

    message = ""
    MSG = ""  # the message line's id

    def say(self, text: str) -> None:
        """Show `text` on the message line."""
        self.message = text
        self.query_one(f"#{self.MSG}", Static).update(text)

    def action_back(self) -> None:
        """Esc: back to the screen before (the home, or New's list)."""
        self.app.pop_screen()


class FighterPickScreen(PanelKeys, PickFrame, Screen):
    """New fight: the fighters folder's sheets (each ticked at most once) and the common creatures (any number).

    Space ticks the highlighted sheet, + and - add or remove one of the highlighted creature, Enter starts the fight
    once two or more fighters are chosen (else "pick at least two fighters"): the app exits with a FIGHT Choice.
    """

    HELP_GROUP = "New fight"
    PANELS = (
        Panel("picksheets", "Fighters", "f"),
        Panel("pickcreatures", "Creatures", "c"),
        Panel("pickcard", "Fighter", "s"),
    )
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("enter", "start", "Start the fight", priority=True),
        Binding("space", "tick", "Tick or untick the sheet"),
        Binding("plus", "count(1)", "One more creature"),
        Binding("minus", "count(-1)", "One fewer creature"),
        Binding("escape", "back", "Back"),
        *panel_bindings(PANELS),
    ]
    MSG = "pickmsg"
    CSS = """
    #pickpanes { height: 1fr; }
    #picksheets { width: 1fr; height: 1fr; }
    #pickcreatures { width: 1fr; height: 1fr; }
    #pickcard { width: 1fr; height: 1fr; }
    #pickmsg { height: 1; color: $warning; padding: 0 1; }
    """

    def __init__(self, sheets: list[tuple[str, str]], creatures: list[dict]) -> None:
        """The sheets `sheets` ((name, path), F.sheet_options()) and the creature templates `creatures`."""
        super().__init__()
        self.sheets = list(sheets)
        self.names = {path: name for name, path in self.sheets}
        self.creatures = [t for t in creatures if t.get("id")]
        self.counts = {t["id"]: 0 for t in self.creatures}
        self.picked: list[str] = []  # the ticked sheets, in the order they were ticked
        self.sub_title = "new fight: pick the fighters"

    def compose(self) -> ComposeResult:
        """The header, the sheets, the creatures and the highlighted sheet's card, the message line, the footer."""
        yield Header()
        twice = {n for n, _ in self.sheets if [m for m, _ in self.sheets].count(n) > 1}
        with Horizontal(id="pickpanes"):
            options = [
                Selection(Text(n).append(f"  {Path(p).name}", "dim") if n in twice else Text(n), p)
                for n, p in self.sheets
            ]
            sheets = TickList(*options, id="picksheets", classes="pane")
            sheets.border_title = title_with_key(self.PANELS[0])
            yield sheets
            creatures = OptionList(
                *(Option(self.creature_label(t), id=t["id"]) for t in self.creatures),
                id="pickcreatures",
                classes="pane",
            )
            creatures.border_title = title_with_key(self.PANELS[1])
            yield creatures
            with VerticalScroll(id="pickcard", classes="pane") as card:
                card.border_title = title_with_key(self.PANELS[2])
                yield Static("(highlight a sheet)", id="pickcardtext")
        yield Static("", id="pickmsg")
        yield Footer()

    def on_mount(self) -> None:
        """The sheets focused."""
        self.query_one("#picksheets").focus()

    def creature_label(self, t: dict) -> Text:
        """A creature's line: its name, and how many are in (×N)."""
        out = Text(str(t.get("name", t["id"])))
        if n := self.counts[t["id"]]:
            out.append(f"  ×{n}", "bold")
        return out

    def on_selection_list_selection_highlighted(self, ev: SelectionList.SelectionHighlighted) -> None:
        """A sheet highlighted: its card."""
        self.query_one("#pickcardtext", Static).update(F.sheet_card(ev.selection.value))

    def on_selection_list_selected_changed(self, ev: SelectionList.SelectedChanged) -> None:
        """Ticks changed: a sheet whose fighter is already picked is unticked again."""
        selected = list(ev.selection_list.selected)
        self.picked = [p for p in self.picked if p in selected]
        for path in selected:
            if path in self.picked:
                continue
            name = self.names.get(path)
            if name in {self.names.get(p) for p in self.picked}:
                ev.selection_list.deselect(path)
                self.say(f"{name} is already picked")
            else:
                self.picked.append(path)

    def action_tick(self) -> None:
        """Space (in the creatures list): tick or untick the sheet highlighted in the fighters list."""
        sheets = self.query_one("#picksheets", SelectionList)
        if sheets.highlighted is not None:
            sheets.toggle(sheets.get_option_at_index(sheets.highlighted).value)

    def action_count(self, step: int) -> None:
        """+ / -: one more, or one fewer, of the highlighted creature."""
        ol = self.query_one("#pickcreatures", OptionList)
        if ol.highlighted is None:
            return
        cid = ol.get_option_at_index(ol.highlighted).id
        self.counts[cid] = max(0, self.counts[cid] + step)
        ol.replace_option_prompt(cid, self.creature_label(next(t for t in self.creatures if t["id"] == cid)))

    def fighters(self) -> int:
        """How many fighters are chosen (a trap doesn't count)."""
        return len(self.picked) + sum(self.counts[t["id"]] for t in self.creatures if not R.fixed(t))

    def action_start(self) -> None:
        """Enter: the fight, with two or more fighters."""
        if self.fighters() < F.MIN_FIGHTERS:
            self.say("pick at least two fighters")
            return
        creatures = [t["id"] for t in self.creatures for _ in range(self.counts[t["id"]])]
        self.app.exit(Choice(FIGHT, sheets=list(self.picked), creatures=creatures))


class TournamentPickScreen(PanelKeys, PickFrame, Screen):
    """New tournament: the tournaments folder's tournaments beside a summary of the highlighted one.

    An unusable one is dimmed with its first lint error, and Enter on it says why; Enter on a usable one exits the
    app with a TOURNAMENT Choice (its file).
    """

    HELP_GROUP = "New tournament"
    PANELS = (Panel("tourlist", "Tournaments", "t"), Panel("toursum", "Summary", "s"))
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("enter", "start", "Start the tournament", priority=True),
        Binding("escape", "back", "Back"),
        *panel_bindings(PANELS),
    ]
    MSG = "tourmsg"
    KEY = "tournament"  # the catalog entries' record key
    CSS = """
    #tourpanes { height: 1fr; }
    #tourlist { width: 2fr; height: 1fr; }
    #toursum { width: 3fr; height: 1fr; }
    #tourmsg { height: 1; color: $warning; padding: 0 1; }
    """

    def __init__(self, entries: list[dict], folder: str | Path | None = None) -> None:
        """The catalog `entries` (tournament_entries()), files shown relative to `folder`."""
        super().__init__()
        self.entries = list(entries)
        self.folder = folder
        self.summary = Text("")
        self.sub_title = "new tournament"

    def compose(self) -> ComposeResult:
        """The header, the list beside the summary, the message line, the footer."""
        yield Header()
        with Horizontal(id="tourpanes"):
            ol = OptionList(*(self.entry_label(e) for e in self.entries), id="tourlist", classes="pane")
            ol.border_title = title_with_key(self.PANELS[0])
            yield ol
            with VerticalScroll(id="toursum", classes="pane") as pane:
                pane.border_title = title_with_key(self.PANELS[1])
                yield Static(id="toursumtext")
        yield Static("", id="tourmsg")
        yield Footer()

    def on_mount(self) -> None:
        """The first usable tournament highlighted, the list focused."""
        ol = self.query_one("#tourlist", OptionList)
        usable = [i for i, e in enumerate(self.entries) if e[self.KEY] is not None]
        if self.entries:
            ol.highlighted = usable[0] if usable else 0
        ol.focus()
        self.show()

    @property
    def current(self) -> dict | None:
        """The highlighted entry, or None."""
        i = self.query_one("#tourlist", OptionList).highlighted
        return self.entries[i] if i is not None and 0 <= i < len(self.entries) else None

    def entry_label(self, e: dict) -> Text:
        """A tournament's lines in the list."""
        return tournament_label(e, self.folder)

    def entry_summary(self, rec: dict) -> Text:
        """A tournament's summary."""
        return tournament_summary(rec)

    def choice(self, e: dict) -> Choice:
        """The Choice that starts tournament `e`."""
        return Choice(TOURNAMENT, path=e["path"])

    def show(self) -> None:
        """The highlighted entry's summary (an unusable one: why)."""
        e = self.current
        if e is None:
            self.summary = Text(f"(no {self.KEY})")
        elif e[self.KEY] is None:
            self.summary = Text(f"{F.map_file(e['path'], self.folder)}: can't use this {self.KEY}\n{e['error']}")
        else:
            self.summary = self.entry_summary(e[self.KEY])
        self.query_one("#toursumtext", Static).update(self.summary)

    def on_option_list_option_highlighted(self, _ev: OptionList.OptionHighlighted) -> None:
        """Another tournament highlighted: its summary."""
        self.say("")
        self.show()

    def action_start(self) -> None:
        """Enter: the highlighted tournament starts (an unusable one says why)."""
        e = self.current
        if e is None:
            return
        if e[self.KEY] is None:
            self.say(f"can't use {F.map_file(e['path'], self.folder)}: {e['error']}")
            return
        self.app.exit(self.choice(e))


def campaign_summary(rec: dict) -> Text:
    """The summary of a loaded campaign: its briefing, the party and its roster, how many steps and endings."""
    out = Text(rec["name"], style="bold")
    if rec.get("briefing"):
        out.append(f"\n\n{rec['briefing']}")
    party = rec["party"]
    out.append("\n\nParty: ", "bold")
    out.append(f"{party['size']} fighter{'' if party['size'] == 1 else 's'}")
    roster = party["roster"]
    out.append("\nFrom: ", "bold")
    out.append(", ".join(r["name"] for r in roster) if roster is not None else "any fighter or creature")
    steps, endings = len(rec["steps"]), len(rec["endings"])
    out.append("\nSteps: ", "bold")
    out.append(f"{steps}, with {endings} ending{'' if endings == 1 else 's'}")
    out.append("\nFirst: ", "bold")
    out.append(next(st["scenario_name"] for st in rec["steps"] if st["id"] == rec["start"]))
    return out


def campaign_label(entry: dict, folder: str | Path | None) -> Text:
    """A campaign's two lines in the list: its name, then party size and steps (an unusable one: its first error)."""
    rec = entry["campaign"]
    if rec is None:
        return Text(f"{F.map_file(entry['path'], folder)}\nunusable: {entry['error']}", style="dim")
    out = Text(rec["name"], style="bold")
    out.append(f"\nparty of {rec['party']['size']} · {len(rec['steps'])} steps", style="dim")
    return out


def campaign_entries(folder: str | Path, scenarios: str | Path) -> list[dict]:
    """C.campaign_catalog() of `folder`, each error without the file's path in front."""
    out = []
    for e in C.campaign_catalog(folder, scenarios):
        error = e["error"]
        if error:
            error = error.removeprefix(f"{Path(e['path']).resolve()}: ")
        out.append({**e, "error": error})
    return out


class CampaignPickScreen(TournamentPickScreen):
    """New campaign: the campaigns folder's campaigns beside a summary of the highlighted one.

    An unusable one is dimmed with its first lint error, and Enter on it says why; Enter on a usable one exits the
    app with a CAMPAIGN Choice (its file).
    """

    HELP_GROUP = "New campaign"
    PANELS = (Panel("tourlist", "Campaigns", "c"), Panel("toursum", "Summary", "s"))
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("enter", "start", "Start the campaign", priority=True),
        Binding("escape", "back", "Back"),
        *panel_bindings(PANELS),
    ]
    KEY = "campaign"

    def __init__(self, entries: list[dict], folder: str | Path | None = None) -> None:
        """The catalog `entries` (campaign_entries()), files shown relative to `folder`."""
        super().__init__(entries, folder)
        self.sub_title = "new campaign"

    def entry_label(self, e: dict) -> Text:
        """A campaign's lines in the list."""
        return campaign_label(e, self.folder)

    def entry_summary(self, rec: dict) -> Text:
        """A campaign's summary."""
        return campaign_summary(rec)

    def choice(self, e: dict) -> Choice:
        """The Choice that starts campaign `e`."""
        return Choice(CAMPAIGN, path=e["path"])


def world_summary(rec: dict) -> Text:
    """The summary of a loaded world: its briefing, the party and its roster, its maps and places, its start map."""
    out = Text(rec["name"], style="bold")
    if rec.get("briefing"):
        out.append(f"\n\n{rec['briefing']}")
    party = rec["party"]
    out.append("\n\nParty: ", "bold")
    out.append(f"{party['size']} fighter{'' if party['size'] == 1 else 's'}")
    roster = party["roster"]
    out.append("\nFrom: ", "bold")
    out.append(", ".join(r["name"] for r in roster) if roster is not None else "any fighter or creature")
    maps, places = len(rec["maps"]), len(rec["places"])
    out.append("\nMaps: ", "bold")
    out.append(f"{maps}, with {places} place{'' if places == 1 else 's'}")
    out.append("\nStart: ", "bold")
    out.append(W.map_name(rec, rec["start"]["map"]))
    return out


def world_label(entry: dict, folder: str | Path | None) -> Text:
    """A world's two lines in the list: its name, then party size, maps and places (an unusable one: its error)."""
    rec = entry["world"]
    if rec is None:
        return Text(f"{F.map_file(entry['path'], folder)}\nunusable: {entry['error']}", style="dim")
    out = Text(rec["name"], style="bold")
    out.append(f"\nparty of {rec['party']['size']} · {len(rec['maps'])} maps · {len(rec['places'])} places", "dim")
    return out


def world_entries(folder: str | Path, scenarios: str | Path) -> list[dict]:
    """W.world_catalog() of `folder`, each error without the file's path in front."""
    out = []
    for e in W.world_catalog(folder, scenarios):
        error = e["error"]
        if error:
            error = error.removeprefix(f"{Path(e['path']).resolve()}: ")
        out.append({**e, "error": error})
    return out


class WorldPickScreen(TournamentPickScreen):
    """New world: the worlds folder's worlds beside a summary of the highlighted one.

    An unusable one is dimmed with its first lint error, and Enter on it says why; Enter on a usable one exits the
    app with a WORLD Choice (its file).
    """

    HELP_GROUP = "New world"
    PANELS = (Panel("tourlist", "Worlds", "w"), Panel("toursum", "Summary", "s"))
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("enter", "start", "Start the world", priority=True),
        Binding("escape", "back", "Back"),
        *panel_bindings(PANELS),
    ]
    KEY = "world"

    def __init__(self, entries: list[dict], folder: str | Path | None = None) -> None:
        """The catalog `entries` (world_entries()), files shown relative to `folder`."""
        super().__init__(entries, folder)
        self.sub_title = "new world"

    def entry_label(self, e: dict) -> Text:
        """A world's lines in the list."""
        return world_label(e, self.folder)

    def entry_summary(self, rec: dict) -> Text:
        """A world's summary."""
        return world_summary(rec)

    def choice(self, e: dict) -> Choice:
        """The Choice that starts world `e`."""
        return Choice(WORLD, path=e["path"])


class HomeScreen(PickFrame, Screen):
    """The home: the title and two buttons, New (a fight, a scenario or a tournament) and Resume (a saved run).

    Enter (or a click) presses the focused button, `n` and `r` press them from anywhere on the screen, left and right
    move between them. Resume with nothing saved says so. `note` is shown on the message line (what went wrong last
    time).
    """

    HELP_GROUP = "Home"
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("n", "new", "New"),
        Binding("r", "resume", "Resume"),
        Binding("s", "settings", "Setting"),
        Binding("left", "app.focus_previous", "Previous button", show=False),
        Binding("right", "app.focus_next", "Next button", show=False),
    ]
    MSG = "homemsg"
    CSS = """
    HomeScreen { align: center middle; }
    #home { width: auto; height: auto; align-horizontal: center; }
    #hometitle { width: auto; color: $warning; text-style: bold; }
    #homebuttons { width: 100%; height: auto; margin-top: 2; align-horizontal: center; }
    #homebuttons Button { margin: 0 2; min-width: 14; }
    #homesetting { width: 100%; height: 1; margin-top: 1; text-align: center; color: $text-muted; }
    #homemsg { width: 100%; height: 1; margin-top: 1; color: $warning; text-align: center; }
    """

    def __init__(self, note: str = "") -> None:
        """The home, `note` on its message line."""
        super().__init__()
        self.note = note

    def compose(self) -> ComposeResult:
        """The header, the title above the two buttons and the message line, the footer."""
        yield Header()
        with Vertical(id="home"):
            yield Static(TITLE_ART, id="hometitle")
            with Horizontal(id="homebuttons"):
                yield Button("New", id="home-new", variant="primary")
                yield Button("Resume", id="home-resume")
            yield Static(self.app.setting_line(), id="homesetting")
            yield Static("", id="homemsg")
        yield Footer()

    def on_mount(self) -> None:
        """New focused, the note shown."""
        self.query_one("#home-new", Button).focus()
        self.say(self.note)
        self.app.ready = True

    def on_button_pressed(self, ev: Button.Pressed) -> None:
        """New or Resume pressed."""
        ev.stop()
        if ev.button.id == "home-new":
            self.action_new()
        else:
            self.action_resume()

    def action_new(self) -> None:
        """New: the list of what can be started."""
        self.say("")
        self.app.push_screen(MenuScreen(NEW_MENU))

    def action_resume(self) -> None:
        """Resume: the saved runs (none: says so)."""
        if not self.app.runs:
            self.say("nothing to resume yet")
            return
        self.say("")
        self.app.push_screen(MenuScreen(RESUME_MENU))

    def action_settings(self) -> None:
        """`s`: the settings list (none to pick from: says so)."""
        if not self.app.settings:
            self.say("no setting to pick")
            return
        self.say("")
        self.app.push_screen(SettingScreen())

    def show_setting(self) -> None:
        """The active setting's line again (another one was picked)."""
        self.query_one("#homesetting", Static).update(self.app.setting_line())


class SettingScreen(PanelKeys, PickFrame, Screen):
    """`s` on the home: the settings, each with what it extends, the active one highlighted.

    Enter makes the highlighted one active for the rest of the run (New lists its library), Esc goes back unchanged.
    """

    HELP_GROUP = "Settings"
    PANELS = (Panel("settinglist", "Settings", "l"),)
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("enter", "pick", "Use this setting", priority=True),
        Binding("escape", "back", "Back"),
        *panel_bindings(PANELS),
    ]
    MSG = "settingmsg"
    CSS = """
    #settinglist { height: 1fr; }
    #settingmsg { height: 1; color: $warning; padding: 0 1; }
    """

    def __init__(self) -> None:
        """The list of the app's settings."""
        super().__init__()
        self.sub_title = "setting"

    def compose(self) -> ComposeResult:
        """The header, the list, the message line, the footer."""
        yield Header()
        known = self.app.settings
        options = []
        for s in known.values():
            label = Text(s.name, style="bold")
            if extends := chain_text(s, known):
                label.append(f"\n{extends}", "dim")
            options.append(Option(label, id=s.id))
        ol = OptionList(*options, id="settinglist", classes="pane")
        ol.border_title = title_with_key(self.PANELS[0])
        yield ol
        yield Static("", id="settingmsg")
        yield Footer()

    def on_mount(self) -> None:
        """The active setting highlighted, the list focused."""
        ol = self.query_one("#settinglist", OptionList)
        ids = list(self.app.settings)
        active = SET.active()
        ol.highlighted = ids.index(active.id) if active is not None and active.id in ids else 0
        ol.focus()

    def on_option_list_option_selected(self, ev: OptionList.OptionSelected) -> None:
        """A click (or Enter) on a setting: use it."""
        ev.stop()
        self.action_pick()

    def action_pick(self) -> None:
        """Enter: the highlighted setting active, back to the home."""
        option = self.query_one("#settinglist", OptionList).highlighted_option
        if option is None:
            return
        try:
            self.app.use_setting(self.app.settings[option.id])
        except SystemExit as e:
            self.say(str(e))
            return
        self.app.pop_screen()
        if isinstance(self.app.screen, HomeScreen):
            self.app.screen.show_setting()


class MenuScreen(PanelKeys, PickFrame, Screen):
    """New's or Resume's list beside a pane that says what the highlighted entry is; Esc back to the home.

    New lists New fight, New scenario, New tournament and New campaign; Resume the logs folder's runs (saved_runs()).
    Enter (or a click) opens the highlighted entry: New fight, New tournament and New campaign push their screens, New
    scenario and a saved run end the app with their Choice (a run that can't be read says why and stays). `l` on a
    chronicle opens its Load screen (FSV.LoadScreen): the save picked is loaded, then the chronicle resumed.
    """

    HELP_GROUP = "New and Resume"
    PANELS = (Panel("menu", "New", "m"), Panel("detail", "Details", "d"))
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("enter", "open", "Open or start"),
        Binding("l", "load_saves", "A chronicle's saves", show=False),
        Binding("escape", "back", "Back"),
        *panel_bindings(PANELS),
    ]
    MSG = "startmsg"
    CSS = """
    #startpanes { height: 1fr; }
    #menu { width: 2fr; height: 1fr; }
    #detail { width: 3fr; height: 1fr; }
    #startmsg { height: 1; color: $warning; padding: 0 1; }
    """

    def __init__(self, kind: str) -> None:
        """The list of `kind` (NEW_MENU or RESUME_MENU)."""
        super().__init__()
        self.kind = kind
        self.detail = Text("")
        self.sub_title = "new" if kind == NEW_MENU else "resume"

    def compose(self) -> ComposeResult:
        """The header, the list beside the detail pane, the message line, the footer."""
        yield Header()
        with Horizontal(id="startpanes"):
            if self.kind == NEW_MENU:
                options = [
                    Option(Text(label, style="bold").append(f"\n{line}", "dim"), id=key)
                    for key, (label, line, _) in NEW.items()
                ]
            else:
                options = [Option(run_label(r), id=f"run{i}") for i, r in enumerate(self.app.runs)]
            menu = OptionList(*options, id="menu", classes="pane")
            menu.border_title = title_with_key(self.PANELS[0], title="New" if self.kind == NEW_MENU else "Resume")
            yield menu
            with VerticalScroll(id="detail", classes="pane") as pane:
                pane.border_title = title_with_key(self.PANELS[1])
                yield Static(id="detailtext")
        yield Static("", id="startmsg")
        yield Footer()

    def on_mount(self) -> None:
        """The first entry highlighted, the list focused."""
        menu = self.query_one("#menu", OptionList)
        menu.highlighted = 0
        menu.focus()
        self.show()

    def highlighted_id(self) -> str | None:
        """The id of the highlighted entry."""
        option = self.query_one("#menu", OptionList).highlighted_option
        return option.id if option is not None else None

    def current_run(self) -> dict | None:
        """The highlighted saved run, or None (a new entry)."""
        key = self.highlighted_id() or ""
        return self.app.runs[int(key[3:])] if key.startswith("run") else None

    def show(self) -> None:
        """The detail pane for the highlighted entry."""
        key = self.highlighted_id()
        run = self.current_run()
        if run is not None:
            self.detail = run_detail(run)
        elif key in NEW:
            label, _, text = NEW[key]
            self.detail = Text(label, style="bold").append(f"\n\n{text}")
        else:
            self.detail = Text("")
        self.query_one("#detailtext", Static).update(self.detail)

    def on_option_list_option_highlighted(self, ev: OptionList.OptionHighlighted) -> None:
        """Another entry highlighted: the detail pane follows."""
        if ev.option_list.id == "menu":
            self.show()

    def on_option_list_option_selected(self, ev: OptionList.OptionSelected) -> None:
        """Enter (or a click) on an entry: open it."""
        if ev.option_list.id == "menu":
            self.action_open()

    def action_open(self) -> None:
        """Enter: open or start the highlighted entry."""
        self.say("")
        key = self.highlighted_id()
        app = self.app
        if key == "new_fight":
            app.push_screen(FighterPickScreen(F.sheet_options(app.folders["fighters"]), R.common_creatures()))
        elif key == "new_scenario":
            app.open_scenario()
        elif key == "new_tournament":
            app.open_tournament()
        elif key == "new_campaign":
            app.open_campaign()
        elif key == "new_world":
            app.open_world()
        elif (run := self.current_run()) is not None:
            if run["error"]:
                self.say(f"can't read {Path(run['path']).name}: {run['error']}")
            else:
                app.exit(Choice(RESUME, path=run["path"]))

    def action_load_saves(self) -> None:
        """`l` on a chronicle in Resume: its Load screen; the save picked loaded, then the chronicle resumed at it."""
        run = self.current_run()
        if self.kind != RESUME_MENU or run is None or run["kind"] != CHRONICLE or run["error"]:
            return
        folder = Path(run["path"])

        def picked(sid: str | None) -> None:
            if not sid:
                return
            try:
                SV.load(folder, sid)
            except (ValueError, OSError, SystemExit) as e:
                self.say(str(e))
                return
            self.app.exit(Choice(RESUME, path=run["path"]))

        self.say("")
        self.app.push_screen(FSV.LoadScreen(folder, lambda: SV.load_refusal(folder)), picked)


class StartApp(App):
    """The start menu, in the fight screen's frame: the home (HomeScreen: the title, New and Resume), then their lists.

    run() returns the Choice made on one of its screens, or None when quit (ctrl+q). `note`: a line to show on the
    home at the start (what went wrong last time).
    """

    HELP_GROUP = "Start menu"
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("ctrl+q", "quit", "Quit", priority=True),
        Binding("question_mark", "keys", "Keys"),
    ]
    CSS = """
    .pane { border: round $secondary; padding: 0 1; }
    .pane:focus, .pane:focus-within { border: round $warning; }
    * { scrollbar-size-vertical: 1; }
    """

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
    ) -> None:
        """The menu over the folders given (--logs, --fighters, --scenarios, --tournaments, --campaigns); `note`.

        `given`: the folders the command line gave (fight.FOLDER_OPTIONS' keys): another setting picked keeps them.
        """
        super().__init__()
        self.settings = known_settings()
        self.given = set(given)
        self.folders = {
            "logs": logs,
            "fighters": fighters,
            "scenarios": scenarios,
            "tournaments": tournaments,
            "campaigns": R.CAMPAIGNS_PATH if campaigns is None else campaigns,
            "worlds": R.WORLDS_PATH if worlds is None else worlds,
        }
        self.runs = saved_runs(logs)
        self.note = note
        self.ready = False  # True once the home is up (for tests; the app never reads it)

    def on_mount(self) -> None:
        """The title, then the home."""
        self.title = "TTBrawl"
        self.sub_title = "start"
        self.push_screen(HomeScreen(self.note))

    def setting_line(self) -> str:
        """The home's line under the buttons: the active setting's name."""
        active = SET.active()
        if active is None:
            try:
                active = SET.choose()
            except SystemExit:
                return ""
        return f"setting: {active.name}"

    def use_setting(self, setting: SET.Setting) -> None:
        """Make `setting` active for the rest of the run: its library, and its folders for those not given."""
        SET.activate(setting, self.settings or None)
        for key, (module, attr) in F.FOLDER_OPTIONS.items():
            if key in self.folders and key not in self.given:
                self.folders[key] = getattr(sys.modules[module], attr)

    @property
    def message(self) -> str:
        """The current screen's message line."""
        return getattr(self.screen, "message", "")

    def say(self, text: str) -> None:
        """Show `text` on the current screen's message line."""
        if isinstance(self.screen, PickFrame):
            self.screen.say(text)

    def open_scenario(self) -> None:
        """New scenario: on to the picker, unless the scenarios folder has no usable scenario."""
        try:
            entries = F.scenario_entries(self.folders["scenarios"])
        except SystemExit:
            entries = []
        if any(e["scenario"] is not None and not e["error"] for e in entries):
            self.exit(Choice(SCENARIO))
        else:
            self.say(f"no usable scenario in {self.folders['scenarios']}")

    def open_tournament(self) -> None:
        """New tournament: the tournaments folder's list (a missing folder says so)."""
        folder = self.folders["tournaments"]
        try:
            entries = tournament_entries(folder, self.folders["scenarios"])
        except SystemExit as e:
            self.say(str(e))
            return
        if not entries:
            self.say(f"no tournament in {folder}")
            return
        self.push_screen(TournamentPickScreen(entries, folder))

    def open_campaign(self) -> None:
        """New campaign: the campaigns folder's list (a missing folder says so)."""
        folder = self.folders["campaigns"]
        try:
            entries = campaign_entries(folder, self.folders["scenarios"])
        except SystemExit as e:
            self.say(str(e))
            return
        if not entries:
            self.say(f"no campaign in {folder}")
            return
        self.push_screen(CampaignPickScreen(entries, folder))

    def open_world(self) -> None:
        """New world: the worlds folder's list (a missing folder says so)."""
        folder = self.folders["worlds"]
        try:
            entries = world_entries(folder, self.folders["scenarios"])
        except SystemExit as e:
            self.say(str(e))
            return
        if not entries:
            self.say(f"no world in {folder}")
            return
        self.push_screen(WorldPickScreen(entries, folder))

    def action_keys(self) -> None:
        """`?`: the keys screen, the current screen's keys first."""
        if isinstance(self.screen, F.KeysScreen):
            raise SkipAction
        groups = [(self.HELP_GROUP, F.binding_rows(self, self.BINDINGS))]
        if getattr(self.screen, "HELP_GROUP", None):
            groups.insert(0, (self.screen.HELP_GROUP, F.binding_rows(self, type(self.screen).BINDINGS)))
        self.push_screen(F.KeysScreen(groups))


# ---------------------------------------------------------------------------- the loop


def choice_args(args: argparse.Namespace, choice: Choice) -> argparse.Namespace:
    """The command line's arguments for `choice`.

    A copy of `args` with --resume, the sheets and --creature, --tournament or --campaign set (the paths change what
    they get, so the menu's own are never touched).
    """
    run = argparse.Namespace(**{k: copy.copy(v) for k, v in vars(args).items()})
    if choice.kind == RESUME:
        run.resume = choice.path
    elif choice.kind == FIGHT:
        run.files = list(choice.sheets)
        run.creature = [*run.creature, *choice.creatures]
    elif choice.kind == TOURNAMENT:
        run.tournament = choice.path
    elif choice.kind == CAMPAIGN:
        run.campaign = choice.path
    elif choice.kind == WORLD:
        run.world = choice.path
    return run


@contextlib.contextmanager
def errors_raised(p: argparse.ArgumentParser) -> Iterator[None]:
    """While it lasts, `p.error()` raises SystemExit with its message (no usage printed, no exit status 2)."""

    def error(message: str) -> NoReturn:
        raise SystemExit(message)

    p.error = error
    try:
        yield
    finally:
        del p.error


def run_choice(p: argparse.ArgumentParser, args: argparse.Namespace, choice: Choice) -> str:
    """Run what the menu chose through the command line's paths; "" or what went wrong, for the menu."""
    run = choice_args(args, choice)
    try:
        with errors_raised(p):
            if choice.kind == RESUME:  # in the run's own setting
                SET.activate(SET.for_run(choice.path))
            if choice.kind == SCENARIO:
                if F.main_picker(p, run) is None:
                    return f"no usable scenario in {run.scenarios}"
            else:
                F.run_target(p, run)
    except SystemExit as e:
        return e.code if isinstance(e.code, str) else ""
    return ""


def menu(p: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    """fight.main() with nothing to play on the command line: the start menu, what it chose, the menu again."""
    note = ""
    while True:
        app = StartApp(
            logs=args.logs,
            fighters=args.fighters,
            scenarios=args.scenarios,
            tournaments=args.tournaments,
            campaigns=args.campaigns,
            worlds=getattr(args, "worlds", None),
            note=note,
            given=getattr(args, "given_folders", set()),
        )
        choice = app.run()
        if choice is None:
            return 0
        current = SET.active()  # the menu's setting (picked with `s`): the paths run in it, a resume in its own
        if current is not None and hasattr(args, "given_folders"):
            F.apply_setting(p, args, current)
        note = run_choice(p, args, choice)
        if current is not None and SET.active() != current:
            F.apply_setting(p, args, current)
