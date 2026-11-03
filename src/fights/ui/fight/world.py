"""A world on the fight screen: the world screen, a place's fight and the loop between them.

`fight.py --world NAME|PATH` (and the start menu's New world) calls `run_world()`: the party is picked (the campaign's
`PartyApp`), a chronicle starts in a new folder, then `play()` runs the world screen (`WorldApp`): the overworld map
with the party as one token, fog over what the party hasn't seen, the clock, the party, the entries, the log. Entering
a place picks its fighters on the campaign's slot screen; the place is played as a `PlaceApp` (the campaign's
`StepApp` reporting to the chronicle through `PlaceStep`), then the world screen again, one app at a time. `--resume`
on a chronicle's folder calls `resume_world()`: the world screen, or the place in progress. The chronicle is the
engine's `Chronicle` (src/fights/engine/world.py). `j` opens the journal (`JournalScreen`): the arcs started, their
story so far, what is pending where; the entries to a place with a pending arc step are marked on the map.

The DM's side (dm-tools): in the DM view `M` opens the DM menu (ui/fight/dm.py), `R` cycles the overlay (none, the
risk heat, the danger of each place and table for the party as it is, rated in a background worker) and `E` opens the
editor on the world (`launch_editor()`, injectable); the world is read again when its file changes. `fight --dm` runs
`DMApp`: the DM view locked on, the DM's keys only, a heartbeat file that keeps the players' `D` off.
"""

from __future__ import annotations

import contextlib
import copy
import datetime as dt
import os
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, ClassVar

from rich.text import Text
from textual.actions import SkipAction
from textual.app import App, ComposeResult, SuspendNotSupported
from textual.binding import Binding, BindingType
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Footer, Header, OptionList, Static
from textual.widgets.option_list import Option

from fights import fight as F
from fights.engine import arcs as AR
from fights.engine import dm as DM
from fights.engine import npcs as NP
from fights.engine import objectives as OB
from fights.engine import resolve as R
from fights.engine import rest as RS
from fights.engine import saves as SV
from fights.engine import tournament as T
from fights.engine import trade as TR
from fights.engine import world as W
from fights.ui import mapview as MV
from fights.ui.fight import campaign as FC
from fights.ui.fight import dm as FD
from fights.ui.fight import peace as FP
from fights.ui.fight import saves as FSV
from fights.ui.fight import trade as FTR
from fights.ui.panels import Panel, PanelKeys, panel_bindings, title_with_key

if TYPE_CHECKING:
    import argparse
    from collections.abc import Callable, Sequence

TITLE = "Brawl"
DM_TITLE = "Brawl · DM view"
DM_APP_TITLE = "Brawl · DM"
PRESENT_TITLE = "Brawl · DM present"
OVERLAYS = ("none", "risk", "danger")  # what `R` cycles in the DM view (it opens on the risk heat)
DANGER_TINT = {"trivial": None, "easy": "on #1d3a5c", "hard": "on #7a4810", "deadly": "on #a01818"}
TOKEN = ("@@", "bold reverse")  # the party on the map
GROUP_STYLE = "bold red"  # a roaming group's token on the map
GROUP_STYLE_OUT = "dim red"  # one the player doesn't see (the DM view: beaten, asleep)
STORY_MARK = ("!!", "bold magenta")  # an entry into a place where an arc's step is pending
REFRESH = 1.0  # seconds between two looks for entries another process appended
WORLD_CSS = """
#worldpanes { height: 1fr; }
#worldmap { width: 3fr; height: 1fr; }
#worldright { width: 2fr; height: 1fr; }
#worldinfo { height: auto; }
#party { height: auto; max-height: 12; }
#entries { height: auto; max-height: 10; }
#worldlog { height: 1fr; }
#wmsg { height: 1; color: $warning; padding: 0 1; }
TendScreen { align: center middle; }
#tendlist { width: 70; height: auto; max-height: 20; border: round $warning; }
JournalScreen { align: center middle; }
#journalbox { width: 90; height: auto; max-height: 90%; border: round $warning; background: $surface; padding: 0 1; }
"""


@dataclass
class PlaceStep:
    """What a place's fight reports to: the chronicle, the place's fight folder and its fighters (ids, slot order)."""

    chron: W.Chronicle
    folder: str
    names: list[str]
    recorded_text: str = "The place is recorded: it can't be taken back"
    first_side: str | None = None  # the side when the fight began (an encounter has no place to ask once recorded)

    def __post_init__(self) -> None:
        """The party's side kept from the place in progress."""
        cur = self.chron.state["current"]
        self.first_side = cur["side"] if cur is not None else None

    @property
    def side(self) -> str:
        """The party's side in the place's scenario."""
        cur = self.chron.state["current"]
        if cur is not None:
            return cur["side"]
        return self.first_side or self.chron.place()["side"]

    @property
    def title(self) -> str:
        """The world and the place."""
        cur = self.chron.state["current"] or {}
        return f"{self.chron.world['name']} · {cur.get('name', '')}"

    def name_of(self, fid: str) -> str:
        """The chronicle's name of fighter `fid`."""
        return self.chron.name_of(fid)

    def recorded(self) -> bool:
        """Its outcome is in the chronicle (it is no longer the place in progress)."""
        cur = self.chron.state["current"]
        return cur is None or cur["folder"] != self.folder

    def record_outcome(self, outcome: dict, statuses: dict[str, dict], fates: dict[str, str]) -> None:
        """The place's outcome in the chronicle, one `place_result` entry."""
        self.chron.record_place(outcome, statuses, fates)

    def set_control(self, fid: str, who: str) -> object:
        """A party fighter's control, saved in the chronicle."""
        return self.chron.set_control(fid, who)


class PlaceApp(FSV.FightSaves, FC.StepApp):
    """The fight screen for a place of a world: a campaign step's screen whose Enter goes back to the map.

    The save keys (FSV.SAVE_BINDINGS) save the chronicle with the fight as it stands, or end the screen to load one.
    """

    BINDINGS: ClassVar[list[BindingType]] = [
        *F.FightApp.BINDINGS,
        Binding("enter", "campaign", "Back to the map", show=False, priority=True),
        *FSV.SAVE_BINDINGS,
    ]
    OUTCOME_HINT = "Enter: back to the map."

    def record_step(self) -> None:
        """The place's outcome in the chronicle (once), with what became of the people of the place (npcs-and-shops)."""
        if self.step.recorded():
            return
        statuses = {n: R.st(self.party_fighter(n)) for n in self.step.names}
        fates = OB.preset_fates(self.sc, dict(self.session.state.fighters))
        chron = self.step.chron
        arc_step = (chron.state["current"] or {}).get("arc")  # an arc's step: the place's people aren't in it
        npcs = None if arc_step else chron.npc_facts(self.session.state, self.sc.refs, self.sc.fled, self.step.names)
        chron.record_place(self.sc.outcome, statuses, fates, npcs=npcs)


# ---------------------------------------------------------------------------- what the world screen shows


def party_line(chron: W.Chronicle, fid: str) -> Text:
    """A party fighter on the world screen (as on the campaign screen)."""
    return FC.fighter_line(chron, fid)


def world_map_text(
    chron: W.Chronicle,
    *,
    dm: bool = False,
    cursor: tuple[int, int] | None = None,
    shade: frozenset | set = frozenset(),
    tileset: str | dict | None = None,
    overlay: str = "risk",
    tint: Callable[[tuple[int, int]], str | None] | None = None,
) -> Text:
    """The party's map, the party a token on its cell; in the player view the cells not seen yet blank.

    The DM view draws `overlay`: "risk" (the risk heat), "danger" (`tint`: the danger overlay's), or "none".
    """
    mid = chron.state["at"]["map"]
    grid = W.grid_of(chron.world, mid)
    party = W.cell_of(chron.state["at"]["cell"])
    overlay_fn = {"risk": MV.heat_overlay(grid), "danger": tint}.get(overlay) if dm else None
    marks = {**story_marks(chron, dm=dm), **group_marks(chron, dm=dm), party: TOKEN}
    homes = {c for g in W.groups_of(chron.world, mid) for c in W.zone_cells(g["home"])} if dm else ()
    drawn = MV.map_text(
        grid, [], shade=shade, cursor=cursor, marks=marks, tileset=tileset, overlay=overlay_fn, zone=homes
    )
    if dm:
        return drawn
    seen = W.seen_of(chron.state, mid) | set(marks)  # a group in sight is drawn even where the fog was
    out = Text(no_wrap=True, end="")
    for y, line in enumerate(drawn.split("\n", include_separator=False)):
        if y:
            out.append("\n")
        for x in range(grid["w"]):
            out.append_text(line[2 * x : 2 * x + 2] if (x, y) in seen else Text("  "))
    return out


def story_marks(chron: W.Chronicle, *, dm: bool = False) -> dict[tuple[int, int], tuple[str, str]]:
    """The entries of the party's map into a place with an arc step pending: their first cell (when seen) marked."""
    s = chron.state
    m = chron.world["maps"].get(s["at"]["map"])
    places = AR.pending_places(s, chron.world)
    seen = W.seen_of(s, s["at"]["map"])
    out = {}
    for e in m["entries"] if m else []:
        if e["to"].get("place") in places:
            cell = W.zone_cells(e["zone"])[0]
            if dm or cell in seen:
                out[cell] = STORY_MARK
    return out


def group_glyph(group: dict | None) -> str:
    """A group's token on the map: the first letter of its name's last word, twice ("the wolves": WW)."""
    words = (group or {}).get("name", "").split() or ["?"]
    return words[-1][:1].upper() * 2


def group_marks(chron: W.Chronicle, *, dm: bool = False) -> dict[tuple[int, int], tuple[str, str]]:
    """The group tokens drawn on the party's map: those the player sees, or every one in the DM view (dim when out)."""
    s = chron.state
    mid = s["at"]["map"]
    seen = W.visible_tokens(s, chron.world)
    out = {}
    for tid, t in W.tokens_of(s, mid).items():
        if tid in seen or dm:
            style = GROUP_STYLE if tid in seen or t.get("state") == "active" else GROUP_STYLE_OUT
            out[W.cell_of(t["cell"])] = (group_glyph(W.group_of(chron.world, mid, t)), style)
    return out


def cursor_group(chron: W.Chronicle, cursor: tuple[int, int], *, dm: bool = False) -> str | None:
    """The group whose token is under the cursor, as the info pane says it (the DM: its id and state), or None."""
    s = chron.state
    mid = s["at"]["map"]
    shown = W.tokens_of(s, mid) if dm else W.visible_tokens(s, chron.world)
    for tid, t in shown.items():
        if W.cell_of(t["cell"]) == cursor:
            group = W.group_of(chron.world, mid, t)
            name = group["name"] if group else t["group"]
            return f"{name} ({tid}, {W.token_state(t, group, s['clock'])})" if dm else name
    return None


def groups_text(chron: W.Chronicle) -> Text:
    """The DM view's roaming groups of the party's map: each token's id, cell and state."""
    s = chron.state
    mid = s["at"]["map"]
    out = Text()
    for tid, t in W.tokens_of(s, mid).items():
        group = W.group_of(chron.world, mid, t)
        x, y = t["cell"]
        out.append(f"  {tid}", "bold red")
        out.append(f"  {x},{y}  {W.token_state(t, group, s['clock'])}\n", "magenta")
    return out


def cursor_risk(chron: W.Chronicle, cursor: tuple[int, int]) -> str:
    """The DM's look at the cursor's cell: its area's name (if any) and its chance ("the docks, 50%")."""
    grid = W.grid_of(chron.world, chron.state["at"]["map"])
    area = RS.area_at(grid, cursor)
    chance = f"{RS.cell_risk(grid, cursor)}%"
    return f"{area['name']}, {chance}" if area else chance


def info_text(
    chron: W.Chronicle, *, dm: bool = False, cursor: tuple[int, int] | None = None, look: str | None = None
) -> Text:
    """The map's name, the clock, the pace, the short rest, the place in progress or the end; the DM's cursor line.

    `look`: what the DM's overlay says of the cursor's cell (None: the risk there; "": nothing).
    """
    s = chron.state
    out = Text(W.map_name(chron.world, s["at"]["map"]), style="bold")
    x, y = s["at"]["cell"]
    out.append(f"  at {x},{y}\n", "dim")
    out.append(W.clock_text(s["clock"]), "bold cyan")
    out.append(f"   pace {chron.pace()}", "dim")
    if s.get("short_rest", True):
        out.append("   short rest ready", "green")
    out.append(f"\n{purse_text(chron)}", "yellow")
    if dm and cursor is not None and look is None:
        out.append(f"\nrisk at {cursor[0]},{cursor[1]}: {cursor_risk(chron, cursor)}", "magenta")
    elif dm and look:
        out.append(f"\n{look}", "magenta")
    if cursor is not None and (group := cursor_group(chron, cursor, dm=dm)) is not None:
        out.append(f"\n{group}", "bold red")
    if dm and (people := dm_people_text(chron)):
        out.append(f"\n{people}", "magenta")
    if s["over"]:
        out.append(f"\n\n{W.OVER_TEXT}", "bold red")
    elif s["current"] is not None:
        out.append(f"\nIn {s['current']['name']}", "yellow")
    return out


def dm_people_text(chron: W.Chronicle) -> str:
    """The DM's view of the world's people (npcs-and-shops): the flags set, each NPC's fate ("" when neither)."""
    s, out = chron.state, []
    if s.get("flags"):
        out.append("flags: " + ", ".join(s["flags"]))
    for nid, npc in NP.by_id(chron.world).items():
        out.append(f"{npc['name']}: {NP.fate(s, nid) or 'at home'}")
    return "\n".join(out)


def purse_text(chron: W.Chronicle) -> str:
    """The purse line: the money the living party carries, in the setting's currency ("Purse: 42 dollars")."""
    total = 0
    for fid in chron.living():
        try:
            total += R.money_carried(chron.fresh(fid))
        except OSError, ValueError, KeyError:  # a sheet gone: the load check says so
            continue
    return f"Purse: {R.money_label(total)}"


def zone_words(zone: list[int]) -> str:
    """A zone as the ways-in pane says it: "3,2" for one cell, "19,4-19,6" for more."""
    x1, y1, x2, y2 = zone
    return f"{x1},{y1}" + (f"-{x2},{y2}" if (x1, y1) != (x2, y2) else "")


def roads_text(chron: W.Chronicle, *, dm: bool = False) -> Text:
    """The road ends on the party's map: those with a seen cell (DM view: all, labelled `<road id> → <other map>`)."""
    s = chron.state
    mid = s["at"]["map"]
    seen = W.seen_of(s, mid)
    here = W.road_at(s, chron.world)
    out = Text()
    for r in chron.world.get("roads", {}).values():
        for k, end in enumerate(r["ends"]):
            if end["map"] != mid or (not dm and not any(c in seen for c in W.zone_cells(end["zone"]))):
                continue
            out.append("> " if here == (r, k) else "  ", "bold yellow")
            out.append(r["name"], "bold")
            out.append(f"  {zone_words(end['zone'])}", "dim")
            if dm:
                out.append(f"\n    {r['id']} → {r['ends'][1 - k]['map']}", "magenta")
            out.append("\n")
    return out


def entries_text(chron: W.Chronicle, *, dm: bool = False) -> Text:
    """The entries and road ends of the party's map: those with a seen cell (DM view: all, with their ids)."""
    s = chron.state
    m = chron.world["maps"].get(s["at"]["map"])
    seen = W.seen_of(s, s["at"]["map"])
    out = Text()
    here = W.entry_at(s, chron.world)
    stories = AR.pending_places(s, chron.world)
    for e in m["entries"] if m else []:
        if not dm and not any(c in seen for c in W.zone_cells(e["zone"])):
            continue
        out.append("> " if e is here else "  ", "bold yellow")
        out.append(e["name"], "bold")
        out.append(f"  {zone_words(e['zone'])}", "dim")
        pid = e["to"].get("place")
        if pid in stories:
            out.append(f"  {STORY_MARK[0]} {AR.arc_of(chron.world, stories[pid][0])['name']}", STORY_MARK[1])
        if dm:
            target = f"place {pid}" if pid else f"map {e['to']['map']}"
            done = "  done" if pid in s["done"] else ""
            out.append(f"\n    {e['id']} → {target}{done}", "magenta")
        elif pid in s["done"]:
            out.append("  done", "dim")
        out.append("\n")
    out.append_text(roads_text(chron, dm=dm))
    if dm and W.tokens_of(s, s["at"]["map"]):
        out.append("Groups\n", "bold")
        out.append_text(groups_text(chron))
    return out or Text("No way in seen on this map.", style="dim")


def entry_line(chron: W.Chronicle, row: dict, *, dm: bool = False) -> Text | None:  # noqa: PLR0911  one line per kind
    """One log entry as the world screen's log says it (None: nothing to say).

    A DM command is said by its words only, but in the DM view: there its command and note (greyed when hidden).
    """
    op = row["op"]
    if op in DM.OPS:
        if not dm:
            return None
        return Text(
            f"DM{' (hidden)' if DM.hidden(row) else ''}: {DM.entry_text(row)}", "dim" if DM.hidden(row) else "magenta"
        )
    who = "DM: " if row.get("by") == W.DM and op != W.RECONCILE else ""
    plain = {W.LEAVE: "left by the exit", W.WAIT: "waited", W.SLEEP: "slept", W.ROAD: f"took {row.get('name')}"}
    if op in plain:
        return Text(who + plain[op])
    if op == W.MOVE:
        return Text(f"{who}moved to {row['to'][0]},{row['to'][1]}")
    if op == W.ENTER:
        found = chron.world["entries"].get(row["entry"])
        return Text(f"{who}entered {found[1]['name'] if found else row['entry']}")
    if op in (W.USE, W.TRADE):
        return party_entry_line(chron, row, who)
    if op == W.RECONCILE:
        notes = row.get("notes") or []
        return Text("\n".join(f"load check: {n}" for n in notes), "yellow") if notes else None
    return None


def party_entry_line(chron: W.Chronicle, row: dict, who: str) -> Text | None:
    """A tending (`use`) or a trade on the map as the log says it (a peaceful place's trade is told with its visit)."""
    if row["op"] == W.USE:
        what = row["action"].replace("_", " ")
        return Text(f"{who}{chron.name_of(row['actor'])}: {what} on {chron.name_of(row['target'])}")
    return None if row.get("place") else Text(who + " ".join(TR.told(row)))


def log_text(chron: W.Chronicle, *, dm: bool = False) -> Text:
    """The log: the briefing, each entry, each place's result, then the load check's warnings.

    A hidden DM entry is in the DM view's log only (`dm`).
    """
    out = Text()
    if chron.world.get("briefing"):
        out.append(chron.world["briefing"] + "\n\n", "italic")
    results = iter(chron.state["history"])
    owed = None
    for row in chron.entries:
        told, owed = W.told(row, owed)
        if DM.hidden(row) and not dm:
            continue
        if row["op"] == W.PLACE_RESULT:
            h = next(results, None)
            if h is not None:
                won = h["result"] == "win"
                out.append(f"{h['name']}: {'won' if won else 'lost'}", "bold green" if won else "bold red")
                out.append(f"  ({W.clock_text(h['clock'])})\n", "dim")
                if h.get("text") and not h.get("arc"):  # an arc step's text is in its words below
                    out.append(f"   {h['text']}\n")
        else:
            line = entry_line(chron, row, dm=dm)
            if line is not None:
                out.append_text(line)
                out.append("\n")
        for words in told:
            out.append(f"   {words}\n", "italic")
    for w in chron.warnings:
        out.append(f"{w}\n", "bold yellow")
    return out or Text("Nothing has happened yet.", style="dim")


# ---------------------------------------------------------------------------- the world screen


class MapPane(Static, can_focus=True):
    """The world map: the arrows move the cursor (the app's)."""

    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("up", "app.cursor(0, -1)", "Cursor up", show=False),
        Binding("down", "app.cursor(0, 1)", "Cursor down", show=False),
        Binding("left", "app.cursor(-1, 0)", "Cursor left", show=False),
        Binding("right", "app.cursor(1, 0)", "Cursor right", show=False),
    ]


class WorldApp(FSV.SaveKeys, PanelKeys, App):
    """The world screen: the party's map with the party and fog, the clock and pace, the party, the entries, the log.

    The arrows move the cursor over the map (the cells the party reaches this turn shaded) and Enter moves there; `e`
    enters the entry the party stands in (a place: the slot screen first, whose Enter ends the app with (scenario path,
    sheet paths) and `entering` the entry) or takes the road whose end it stands in, `x` leaves by the exit, `u`
    undoes the last move, enter, road or leave, `a` hands the highlighted fighter to the AI or takes them back, `D`
    toggles the DM view, ctrl+q quits (saved). F5, F9, ctrl+s and ctrl+l save and load (FSV.SaveKeys): a load ends
    the app with (FSV.LOAD, id) and play() rewinds the chronicle.
    """

    HELP_GROUP = "World"
    PANELS = (Panel("worldmap", "Map", "m"), Panel("party", "Party", "p"), Panel("worldlog", "Log", "l"))
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("enter", "move", "Move there", priority=True),
        Binding("e", "enter_entry", "Enter"),
        Binding("x", "leave", "Leave"),
        Binding("w", "wait", "Wait"),
        Binding("s", "sleep", "Sleep"),
        Binding("t", "tend", "Tend"),
        Binding("r", "trade", "Trade"),
        Binding("u", "undo", "Undo"),
        Binding("a", "toggle", "AI or you"),
        Binding("j", "journal", "Journal"),
        Binding("D", "dm", "DM view"),
        Binding("M", "dm_menu", "DM menu"),
        Binding("R", "overlay", "Overlay"),
        Binding("E", "edit_world", "Edit the world"),
        *FSV.SAVE_BINDINGS,
        Binding("ctrl+q", "quit", "Quit", priority=True),
        Binding("question_mark", "keys", "Keys"),
        *panel_bindings(PANELS),
    ]
    CSS = FC.CAMPAIGN_CSS + WORLD_CSS
    DM_ONLY = ("dm_menu", "overlay", "edit_world")  # the actions of the DM view only

    def __init__(
        self,
        chron: W.Chronicle,
        *,
        tiles: str | None = None,
        launcher: Callable[[App, list[str]], bool] | None = None,
        rater: Callable[..., dict | None] | None = None,
        notice: str = "",
    ) -> None:
        """The world screen of `chron` (`tiles`: the map's and the slot screen's tileset; `notice`: its first line).

        `launcher(app, argv)` runs the editor with `argv` (default launch_editor()); `rater(job, party, statuses, *,
        stop, progress)` rates one danger job (default dm.rate()). Tests inject both.
        """
        super().__init__()
        self.chron = chron
        self.notice = notice
        self.polled = time.time()  # when the chronicle was last looked at (a DM's load since is said)
        self.tiles = tiles
        self.tileset = F.load_tileset(tiles or "dark")
        self.launcher = launcher or launch_editor
        self.rater = rater or DM.rate
        self.dm = False
        self.overlay = "risk"  # the DM view's overlay (OVERLAYS)
        self.danger: dict = {}  # the danger overlay: {key, jobs, results}
        self.danger_gen = 0  # the danger worker's generation (a newer one drops the older's results)
        self.world_stamp = chron.world_stamp()
        self.dm_present = False  # a DM app is open on the chronicle (its heartbeat is fresh)
        self.cursor: tuple[int, int] = W.cell_of(chron.state["at"]["cell"])
        self.message = ""
        self.entering: str | None = None  # the entry of the place whose slot screen is open
        self.encounter = False  # True when a command met an encounter: the app ends and play() opens its fight
        self.ready = False  # True once the screen is up (for tests; the app never reads it)

    def compose(self) -> ComposeResult:
        """The header, the map beside the info, party, entries and log, the message line, the footer."""
        yield Header()
        with Horizontal(id="worldpanes"):
            with VerticalScroll(id="worldmapbox", classes="mappane"):
                yield MapPane(id="worldmap")
            with Vertical(id="worldright"):
                yield Static(id="worldinfo", classes="pane")
                yield OptionList(id="party", classes="pane")
                yield Static(id="entries", classes="pane")
                with VerticalScroll(id="worldlog", classes="pane"):
                    yield Static(id="logtext")
        yield Static("", id="wmsg")
        yield Footer()

    def on_mount(self) -> None:
        """The titles, everything drawn, the map focused, the refresh timer."""
        self.title = TITLE
        for p in self.PANELS:
            self.query_one(f"#{p.id}").border_title = title_with_key(p)
        self.query_one("#worldmapbox").border_title = title_with_key(self.PANELS[0])
        self.query_one("#entries").border_title = "Ways in"
        self.query_one("#worldinfo").border_title = self.chron.world["name"]
        self.dm_present = DM.present(self.chron.folder)
        self.draw()
        self.query_one("#worldmap").focus()
        self.set_interval(REFRESH, self.poll)
        if self.chron.warnings:
            self.say(self.chron.warnings[0])
        elif self.notice:
            self.say(self.notice)
        self.ready = True

    # ------------------------------------------------------------------ drawing
    def reach(self) -> dict[tuple[int, int], int]:
        """The cells the party reaches this move turn (none while it can't move)."""
        s = self.chron.state
        if s["over"] or s["current"] is not None or s["at"]["map"] not in self.chron.world["maps"]:
            return {}
        return W.reachable(W.grid_of(self.chron.world, s["at"]["map"]), s["at"]["cell"], self.chron.pace())

    def draw(self) -> None:
        """Everything, from the chronicle."""
        chron = self.chron
        self.title = self.title_now()
        mid = chron.state["at"]["map"]
        self.sub_title = (
            f"{chron.world['name']} · {W.map_name(chron.world, mid)} · {W.clock_text(chron.state['clock'])}"
        )
        shade = set(self.reach()) - {W.cell_of(chron.state["at"]["cell"])}
        if self.dm and self.overlay == "danger":
            self.start_danger()
        self.query_one("#worldmap", MapPane).update(
            world_map_text(
                chron,
                dm=self.dm,
                cursor=self.cursor,
                shade=shade,
                tileset=self.tileset,
                overlay=self.overlay,
                tint=self.danger_tint(),
            )
        )
        self.query_one("#worldinfo", Static).update(
            info_text(chron, dm=self.dm, cursor=self.cursor, look=self.cursor_look())
        )
        party = self.query_one("#party", OptionList)
        keep = party.highlighted
        party.clear_options()
        party.add_options([Option(party_line(chron, n), id=n) for n in chron.state["party"]])
        if party.option_count:
            party.highlighted = min(keep or 0, party.option_count - 1)
        self.query_one("#entries", Static).update(entries_text(chron, dm=self.dm))
        self.query_one("#logtext", Static).update(log_text(chron, dm=self.dm))

    def title_now(self) -> str:
        """The title: the DM view's, "DM present" while a DM app is open, else the game's."""
        if self.dm:
            return DM_TITLE
        return PRESENT_TITLE if self.dm_present else TITLE

    def say(self, text: str) -> None:
        """A line under the panes."""
        self.message = text
        self.query_one("#wmsg", Static).update(text)

    def poll(self) -> None:
        """The timer: entries another process appended, an edit of the world file, the DM's presence; drawn.

        An encounter the DM began (a spawn from another terminal) ends the world screen: its fight comes first. A save
        the DM loaded (the log rewound, the backup written since the last poll) is said, and when it holds a place in
        progress, the world screen ends for play() to open it.
        """
        since, self.polled = self.polled, time.time()
        changed = bool(self.chron.refresh())
        if self.chron.rewound:
            self.chron.rewound = False
            changed = True
            self.cursor = W.cell_of(self.chron.state["at"]["cell"])
            if SV.backup_after(self.chron.folder, since - 1):
                self.say(SV.DM_LOADED)
            if self.chron.state["current"] is not None and not self.chron.is_encounter():
                self.exit((FSV.LOADED,))
                return
        changed |= self.watch_world()
        present = DM.present(self.chron.folder)
        changed |= present != self.dm_present
        self.dm_present = present
        if changed:
            self.draw()
        if changed and self.chron.is_encounter() and not self.busy():
            self.encounter = True
            self.exit(("encounter",))

    def watch_world(self) -> bool:
        """The world read again when its file changed since (an edit during play), with the load check; whether it was.

        The load check's fixes are a `reconcile` entry by the DM, its warnings in the log; a world that no longer loads
        is said and the old one kept.
        """
        stamp = self.chron.world_stamp()
        if stamp == self.world_stamp:
            return False
        self.world_stamp = stamp
        try:
            warnings = self.chron.reload_world()
        except SystemExit as e:
            self.say(f"the world doesn't load: {e}")
            return True
        self.say(warnings[0] if warnings else "the world was read again")
        return True

    # ------------------------------------------------------------------ saves (FSV.SaveKeys)
    def save_folder(self) -> Path:
        """The chronicle's folder."""
        return self.chron.folder

    def save_world(self) -> dict | None:
        """The chronicle's world."""
        return self.chron.world

    def save_say(self, text: str) -> None:
        """The message line."""
        self.say(text)

    def busy(self) -> bool:
        """A screen over the world screen (the slot screen, the keys) has the keys."""
        return len(self.screen_stack) > 1

    # ------------------------------------------------------------------ keys
    def action_cursor(self, dx: int, dy: int) -> None:
        """An arrow: the cursor one cell over (kept on the map)."""
        grid = W.grid_of(self.chron.world, self.chron.state["at"]["map"])
        x = min(max(self.cursor[0] + dx, 0), grid["w"] - 1)
        y = min(max(self.cursor[1] + dy, 0), grid["h"] - 1)
        self.cursor = (x, y)
        self.draw()

    def command(self, command: dict, by: str = W.PLAYER) -> bool:
        """Give `command` to the chronicle (by `by`); a refusal said, the screen drawn; whether it was applied."""
        why = self.chron.do(command, by=by)
        if why is not None:
            self.say(why)
            self.draw()
            return False
        self.say("")
        self.cursor = W.cell_of(self.chron.state["at"]["cell"])
        self.draw()
        if self.chron.is_encounter():  # a sleep or a long turn met something: its fight comes first
            self.encounter = True
            self.exit(("encounter",))
        return True

    def action_move(self) -> None:
        """Enter: the party to the cursor's cell."""
        if self.busy():
            raise SkipAction  # the slot screen's (or the keys screen's) own Enter
        self.command({"op": W.MOVE, "to": list(self.cursor)})

    def action_enter_entry(self) -> None:
        """`e`: down into the map the party stands at the way into, the slot screen for a place, or along a road."""
        if self.busy():
            return
        here = W.entry_at(self.chron.state, self.chron.world)
        if here is None:
            self.take_road()
            return
        if "map" in here["to"]:
            self.command({"op": W.ENTER, "entry": here["id"]})
            return
        why = self.chron.why_not({"op": W.ENTER, "entry": here["id"]})
        if why is not None:
            self.say(why)
            return
        peaceful = self.chron.fight_at(here["to"]["place"])["peace"]  # an arc's step there: a straight fight
        screen = None if peaceful else self.slot_screen(here["to"]["place"])
        if (screen is None and not peaceful) or not any(self.chron.sheets_found().values()):
            self.say("nobody of the party can go in")
            return
        if peaceful:  # the whole party walks in: no slot screen
            self.entering = here["id"]
            self.exit(("peace",))
            return
        self.entering = here["id"]
        self.push_screen(screen)

    def take_road(self) -> None:
        """`e` outside every entry's zone: the road whose end the party stands in, else why not."""
        road = W.road_at(self.chron.state, self.chron.world)
        if road is None:
            self.say("not at a way in: stand in an entry's zone or at a road's end")
        else:
            self.command({"op": W.ROAD, "road": road[0]["id"]})

    def slot_screen(self, pid: str) -> F.SlotScreen | None:
        """The slot screen for place `pid`: its party slots (as many as the living party fills), the living party."""
        chron = self.chron
        found = chron.sheets_found()
        living = [n for n in chron.living() if found.get(n)]
        if not living:
            return None
        fight = chron.fight_at(pid)  # the place's own scenario, or the arc step pending there
        sc = R.load_scenario(fight["scenario"])
        mine = [s for s in sc["slots"] if s.get("side") == fight["side"]][: len(living)]
        options = [(chron.name_of(n), str(Path(chron.sheet_for(n)).resolve())) for n in living]
        given = [p for _, p in options[: len(mine)]]
        return F.SlotScreen(sc | {"slots": mine}, options, given, back=True)

    def action_leave(self) -> None:
        """`x`: up to the parent map by the exit the party stands on."""
        if not self.busy():
            self.command({"op": W.LEAVE})

    def action_wait(self) -> None:
        """`w`: the party stays where it is for one map turn (a short rest when it is ready)."""
        if not self.busy():
            self.command({"op": W.WAIT})

    def action_sleep(self) -> None:
        """`s`: the party sleeps where it stands (a short-turn map only)."""
        if not self.busy():
            self.command({"op": W.SLEEP})

    def action_tend(self) -> None:
        """`t`: the highlighted fighter plays a limited recovery action on the party (the tend screen)."""
        party = self.query_one("#party", OptionList)
        if self.busy() or party.highlighted is None:
            return
        fid = party.get_option_at_index(party.highlighted).id
        choices = tend_choices(self.chron, fid) if fid in self.chron.living() else []
        if not choices:
            self.say("nothing to tend with")
            return

        def chosen(command: dict | None) -> None:
            if command is not None:
                self.command(command)

        self.push_screen(TendScreen(choices), chosen)

    def action_trade(self) -> None:
        """`r`: the highlighted living fighter trades with a companion (picked when there are several)."""
        party = self.query_one("#party", OptionList)
        if self.busy() or party.highlighted is None:
            return
        fid = party.get_option_at_index(party.highlighted).id
        chron = self.chron
        if chron.state["current"] is not None or chron.state["over"]:
            self.say(W.IN_PLACE if chron.state["current"] is not None else W.OVER_TEXT)
            return
        kinds = {n: R.creature_type(chron.sheet(n)) for n in chron.living()}
        found = TR.world_partners(fid, chron.living(), kinds)
        if not found:
            self.say("nobody to trade with")
            return
        if len(found) == 1:
            self.open_trade(fid, found[0])
            return
        choices = [(chron.name_of(n), n) for n in found]
        self.push_screen(FTR.PartnerScreen(choices), lambda other: other and self.open_trade(fid, other))

    def open_trade(self, fid: str, other: str) -> None:
        """The trade panel between companions `fid` and `other`; a `trade` entry when it settles."""
        chron = self.chron
        a = TR.Trader(chron.sheet(fid), copy.deepcopy(chron.fresh(fid)), party=True)
        b = TR.Trader(chron.sheet(other), copy.deepcopy(chron.fresh(other)), party=True)
        deal = TR.Deal(a, b)

        def closed(done: object) -> None:
            if not done:
                return
            mine, theirs = deal.statuses()
            fields = TR.entry_fields(deal, a.sheet, b.sheet, other)
            self.command({"op": W.TRADE, **fields, "statuses": {fid: mine, other: theirs}})

        self.push_screen(FTR.TradeScreen(deal), closed)

    def action_undo(self) -> None:
        """`u`: the last move, enter or leave taken back."""
        if self.busy():
            return
        why = self.chron.undo()
        self.say(why or "undone")
        self.cursor = W.cell_of(self.chron.state["at"]["cell"])
        self.draw()

    def action_toggle(self) -> None:
        """`a`: the highlighted living fighter to the AI, or back to the player (saved at once)."""
        party = self.query_one("#party", OptionList)
        if self.busy() or party.highlighted is None:
            return
        fid = party.get_option_at_index(party.highlighted).id
        if fid is None or fid in self.chron.state["dead"]:
            return
        self.chron.set_control(fid, T.PLAYER if self.chron.control.get(fid) == T.AI else T.AI)
        self.draw()

    def action_journal(self) -> None:
        """`j`: the journal (the arcs started, their story so far, what is pending where)."""
        if not self.busy():
            self.push_screen(JournalScreen(journal_text(self.chron, dm=self.dm)))

    def action_dm(self) -> None:
        """`D`: the DM view (every cell, every entry with its ids) on or off; refused while the DM app is open."""
        if self.busy():
            return
        if not self.dm and DM.present(self.chron.folder):
            self.dm_present = True
            self.say(DM.AT_TABLE)
            self.draw()
            return
        self.dm = not self.dm
        self.overlay = "risk"
        self.say("DM view: everything shown" if self.dm else "")
        self.draw()

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool | None:  # noqa: ARG002  Textual's
        """The DM view's keys (M, R, E) only in the DM view."""
        return self.dm if action in self.DM_ONLY else True

    # ------------------------------------------------------------------ the DM
    def action_dm_menu(self) -> None:
        """`M` (the DM view): the DM menu."""
        if self.dm and not self.busy():
            self.push_screen(FD.DMMenuScreen())

    def dm_command(self, command: dict) -> str | None:
        """A DM command from the menu, appended by the DM: None, or its refusal (the menu shows it)."""
        why = self.chron.do(command, by=W.DM)
        if why is None:
            self.say(DM.entry_text(self.chron.entries[-1]))
            self.cursor = W.cell_of(self.chron.state["at"]["cell"])
            self.draw()
            if self.chron.is_encounter() and self.ends_for_encounters():
                self.encounter = True
                self.call_later(self.exit, ("encounter",))
        return why

    def ends_for_encounters(self) -> bool:
        """Whether an encounter ends this screen (the players' screen: yes; the DM app: never)."""
        return True

    def dm_undo(self) -> None:
        """The menu's "Undo DM entry": the DM's last entry taken back, or why not."""
        why = self.chron.undo(by=W.DM)
        self.say(why or "DM entry undone")
        self.cursor = W.cell_of(self.chron.state["at"]["cell"])
        self.draw()

    def action_overlay(self) -> None:
        """`R` (the DM view): the overlay cycled: none, risk, danger."""
        if not self.dm or self.busy():
            return
        self.overlay = OVERLAYS[(OVERLAYS.index(self.overlay) + 1) % len(OVERLAYS)]
        self.say(f"overlay: {self.overlay}")
        self.draw()

    def danger_key(self) -> tuple:
        """What the danger results hold for: the chronicle's last entry, the world file, the party's map."""
        return (self.chron.seq, self.world_stamp, self.chron.state["at"]["map"])

    def start_danger(self) -> None:
        """The danger worker started anew when the results are stale (a new entry, a world edit, another map)."""
        key = self.danger_key()
        if self.danger.get("key") == key:
            return
        jobs = DM.danger_jobs(self.chron, self.cursor)
        self.danger = {"key": key, "jobs": jobs, "results": {}}
        self.danger_gen += 1
        if not jobs:
            return
        party, statuses = DM.party_of(self.chron)
        gen = self.danger_gen
        self.run_worker(
            lambda: self.danger_worker(gen, jobs, party, statuses),
            thread=True,
            group="danger",
            exclusive=True,
            exit_on_error=False,
        )

    def danger_worker(self, gen: int, jobs: list[dict], party: list[dict], statuses: dict[int, dict]) -> None:
        """The worker: each job rated in turn (nearest first), every batch posted; dropped when a newer one started."""

        def stop() -> bool:
            return gen != self.danger_gen or not self.is_running

        for k, job in enumerate(jobs):
            if stop():
                return

            def batch(partial: dict, k: int = k) -> None:
                self.post_danger(gen, k, partial)

            got = self.rater(job, party, statuses, stop=stop, progress=batch)
            if got is None:
                return
            self.post_danger(gen, k, got)

    def post_danger(self, gen: int, k: int, result: dict) -> None:
        """From the worker: job `k`'s result handed to the app's thread."""
        with contextlib.suppress(RuntimeError):
            self.call_from_thread(self.got_danger, gen, k, dict(result))

    def got_danger(self, gen: int, k: int, result: dict) -> None:
        """Job `k`'s result kept (unless a newer worker started) and the map drawn with it."""
        if gen != self.danger_gen:
            return
        self.danger.setdefault("results", {})[k] = result
        if self.dm and self.overlay == "danger":
            self.draw()

    def danger_cells(self) -> dict[tuple[int, int], int]:
        """Each cell of a danger job and the job it shows (an entry over an area over the map's table)."""
        out: dict[tuple[int, int], int] = {}
        order = {"table": 0, "area": 1, "entry": 2}
        jobs = self.danger.get("jobs") or []
        for k in sorted(range(len(jobs)), key=lambda i: order[jobs[i]["kind"]]):
            for c in jobs[k]["cells"]:
                out[tuple(c)] = k
        return out

    def danger_tint(self) -> Callable[[tuple[int, int]], str | None] | None:
        """The danger overlay's tint (a cell's band, once rated), or None outside it."""
        if not (self.dm and self.overlay == "danger"):
            return None
        cells, results = self.danger_cells(), self.danger.get("results") or {}

        def tint(cell: tuple[int, int]) -> str | None:
            r = results.get(cells.get(cell, -1))
            return DANGER_TINT.get(r.get("band")) if r and "band" in r else None

        return tint

    def cursor_look(self) -> str | None:
        """What the DM's overlay says of the cursor's cell: the risk (None), the band and its range, or nothing."""
        if not self.dm or self.overlay == "risk":
            return None
        if self.overlay == "none":
            return ""
        k = self.danger_cells().get(self.cursor)
        if k is None:
            return f"danger at {self.cursor[0]},{self.cursor[1]}: nothing to meet"
        return DM.band_line(self.danger["jobs"][k], (self.danger.get("results") or {}).get(k))

    def action_edit_world(self) -> None:
        """`E` (the DM view): the editor on the world, at the place (or entry) under the cursor; read again after."""
        if not self.dm or self.busy():
            return
        chron = self.chron
        target = f"world:{chron.world['name']}"
        m = chron.world["maps"].get(chron.state["at"]["map"])
        here = next((e for e in (m or {}).get("entries", []) if W.in_zone(self.cursor, e["zone"])), None)
        if here is not None:
            target += "/" + here["to"].get("place", here["id"])
        argv = ["--open", target, "--setting", chron.state.get("setting") or chron.header.get("setting") or ""]
        if not argv[-1]:
            argv = argv[:-2]
        if not self.launcher(self, argv):
            self.say("editing the world... (it is read again once saved)")
        if self.watch_world():
            self.draw()

    def action_keys(self) -> None:
        """`?`: the keys screen."""
        if isinstance(self.screen, F.KeysScreen):
            raise SkipAction
        groups = [(self.HELP_GROUP, F.binding_rows(self, self.BINDINGS))]
        if getattr(self.screen, "HELP_GROUP", None) and self.screen is not self.screen_stack[0]:
            groups.insert(0, (self.screen.HELP_GROUP, F.binding_rows(self, type(self.screen).BINDINGS)))
        self.push_screen(F.KeysScreen(groups))


def launch_editor(app: App, argv: Sequence[str]) -> bool:
    """The editor run as a child process with `argv`: the game suspended until it exits (True), or, where the terminal
    can't suspend, in a console of its own while the game goes on (False). The world screen reads the world again
    when its file changes.
    """  # noqa: D205  the summary is one sentence over two lines
    cmd = [sys.executable, "-m", "fights.editor", *argv]
    try:
        with app.suspend():
            subprocess.run(cmd, check=False)  # noqa: S603  our own editor, our own arguments
    except SuspendNotSupported:
        flags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0) if os.name == "nt" else 0
        subprocess.Popen(cmd, creationflags=flags)  # noqa: S603  our own editor, our own arguments
        return False
    return True


class DMApp(WorldApp, inherit_bindings=False):
    """The DM app (`fight --dm FOLDER`): the world screen in the DM view, locked on, with the DM's keys only.

    No player command is bound (move, enter, leave, wait, sleep, tend, trade, undo, the AI toggle, `D`). While it is
    open it keeps the heartbeat file `chronicle.dm` (every dm.BEAT seconds; removed when it closes), so the players'
    world screen keeps its DM view off. A fight the players are in is theirs: the DM sees "the party is in <place>",
    and the commands that touch the party wait for its end. The save keys work here too: the DM loads in place (the
    players' screens refuse to while the DM is here, and follow on their next poll), but not while the party is in a
    place.
    """

    HELP_GROUP = "DM"
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("M", "dm_menu", "DM menu"),
        Binding("R", "overlay", "Overlay"),
        Binding("E", "edit_world", "Edit the world"),
        Binding("j", "journal", "Journal"),
        *FSV.SAVE_BINDINGS,
        Binding("ctrl+q", "quit", "Quit", priority=True),
        Binding("question_mark", "keys", "Keys"),
        *panel_bindings(WorldApp.PANELS),
    ]

    def __init__(self, chron: W.Chronicle, **kw: object) -> None:
        """The DM app of `chron` (WorldApp's options)."""
        super().__init__(chron, **kw)  # type: ignore[arg-type]
        self.dm = True

    def on_mount(self) -> None:
        """The world screen's, then the heartbeat written and kept."""
        self.chron.refresh()
        DM.beat(self.chron.folder)
        self.set_interval(DM.BEAT, lambda: DM.beat(self.chron.folder))
        super().on_mount()

    def on_unmount(self) -> None:
        """The heartbeat removed: the players' DM view is theirs again."""
        DM.leave(self.chron.folder)

    def title_now(self) -> str:
        """The DM app's title."""
        return DM_APP_TITLE

    def draw(self) -> None:
        """The world screen's, and the party's fight said."""
        super().draw()
        cur = self.chron.state["current"]
        if cur is not None and not self.message:
            self.say(f"the party is in {cur['name']}")

    def poll(self) -> None:
        """The world screen's refresh (the DM app never ends for an encounter: it is the players')."""
        changed = bool(self.chron.refresh()) | self.watch_world()
        self.chron.rewound = False
        if changed:
            self.draw()

    def load_refusal(self) -> str | None:
        """The DM loads while the party is on the map (a place's fight folder is the players' fight screen's)."""
        self.chron.refresh()
        return SV.IN_PLACE if self.chron.state["current"] is not None else None

    def load_save(self, sid: str) -> None:
        """The DM's load, in place: the chronicle rewound to the save and read again (the players' screens follow)."""
        if (why := self.load_refusal()) is not None:
            self.say(why)
            return
        try:
            meta = SV.load(self.chron.folder, sid, world=self.chron.world)
        except ValueError as e:
            self.say(str(e))
            return
        self.chron.refresh()
        self.chron.rewound = False
        self.cursor = W.cell_of(self.chron.state["at"]["cell"])
        self.say(SV.loaded_words(meta))
        self.draw()

    def ends_for_encounters(self) -> bool:
        """The DM app stays open whatever the party meets."""
        return False

    def action_dm(self) -> None:
        """The DM view can't be turned off in the DM app."""

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool | None:  # noqa: ARG002  Textual's
        """Every DM key, always."""
        return True


def dm_world(p: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    """main() with --dm on a chronicle's folder: the DM app on it until quit."""
    try:
        chron = W.Chronicle.load(args.dm)
    except SystemExit as e:
        p.error(f"--dm: {e}")
    DMApp(chron, tiles=args.tiles).run()
    return 0


def journal_text(chron: W.Chronicle, *, dm: bool = False) -> Text:
    """The journal: per arc started (the world's order), its name, its story so far, then what is next or its end.

    What is next: the pending step's briefing, its place's name and, with a deadline, the night it is due; a stalled
    arc says so. The DM view adds the arc's and the steps' ids.
    """
    s, world = chron.state, chron.world
    have = AR.states(s)
    order = [a["id"] for a in AR.arcs_of(world) if a["id"] in have] + [a for a in have if AR.arc_of(world, a) is None]
    out = Text()
    for aid in order:
        st, arc = have[aid], AR.arc_of(world, aid)
        out.append((arc or {}).get("name", aid), "bold underline")
        out.append(f"  [{aid}]\n" if dm else "\n", "magenta")
        for h in st.get("history") or []:
            out.append_text(journal_row(world, h, dm=dm))
        out.append_text(journal_next(chron, arc, st, dm=dm))
        out.append("\n")
    return out or Text("No story has started yet.", style="dim")


def journal_row(world: dict, h: dict, *, dm: bool = False) -> Text:
    """One step of an arc's story in the journal: its place, how it went, its text (a skipped join's note)."""
    place = world["places"].get(h.get("place") or "", {}).get("name") or h.get("place") or "?"
    how = {"win": ("won", "green"), "lose": ("lost", "red")}.get(h.get("result"), ("too late", "yellow"))
    out = Text("  ")
    out.append(place, "bold").append(f": {how[0]}", how[1])
    out.append(f"  ({W.clock_text(h['clock'])})" if h.get("clock") is not None else "", "dim")
    out.append(f"  [{h['step']}]" if dm else "", "magenta")
    out.append("\n")
    if h.get("text"):
        out.append(f"    {h['text']}\n", "italic")
    if h.get("note"):
        out.append(f"    {h['note']}\n", "yellow")
    return out


def journal_next(chron: W.Chronicle, arc: dict | None, st: dict, *, dm: bool = False) -> Text:
    """What an arc's journal says after its story: its end, stalled, or the next step, its place and its deadline."""
    out = Text()
    if st.get("ending") is not None:
        won = st.get("result") == "win"
        out.append("  Over: " + ("won" if won else "lost"), "bold green" if won else "bold red")
        out.append(f"  [{st['ending']}]\n" if dm else "\n", "magenta")
        if st.get("text"):
            out.append(f"    {st['text']}\n", "italic")
        return out
    if st.get("stalled") or arc is None:
        out.append("  Stalled: the story can't go on until the world has it again", "bold yellow")
        out.append(f"  [step {st.get('step')}]\n" if dm else "\n", "magenta")
        return out
    step = AR.step_of(arc, st["step"]) or {}
    pid = arc["places"].get(st["step"])
    out.append("  Next: ", "bold").append(step.get("briefing") or "the story goes on")
    out.append(f"  [{st['step']}]\n" if dm else "\n", "magenta")
    out.append("    At ", "dim").append(chron.world["places"].get(pid, {}).get("name", pid or "?"), "bold")
    due = AR.due(arc, st)
    if due is not None:
        out.append(f", until the night of day {W.day_of(due - 1)}", "yellow")
    out.append("\n")
    return out


class JournalScreen(ModalScreen):
    """The journal: the world's stories as the party knows them; Escape or `j` closes it."""

    BINDINGS: ClassVar[list[BindingType]] = [Binding("escape", "dismiss", "Close"), Binding("j", "dismiss", "Close")]
    HELP_GROUP = "Journal"

    def __init__(self, text: Text) -> None:
        """The screen of the journal's `text` (journal_text())."""
        super().__init__()
        self.text = text

    def compose(self) -> ComposeResult:
        """One scroll area around the journal."""
        with VerticalScroll(id="journalbox"):
            yield Static(self.text, id="journaltext")

    def on_mount(self) -> None:
        """The box titled and focused."""
        box = self.query_one("#journalbox", VerticalScroll)
        box.border_title = "Journal"
        box.focus()


def tend_choices(chron: W.Chronicle, fid: str) -> list[tuple[str, dict]]:
    """What `fid` can do for the party on the map: (label, `use` command), each limited action on each living fighter.

    An action from the pack, once per pack item with a `use`; one for oneself, on `fid` only.
    """
    out = []
    pack = chron.fresh(fid).get("pack") or []
    for a in chron.use_options(fid):
        targets = [fid] if a.get("target") == "self" else chron.living()
        from_pack = any(s.get("from") == "pack" for s in a.get("on_hit") or [] if s.get("step") == "use_held")
        items = [(k, o) for k, o in enumerate(pack) if o.get("use")] if from_pack else [(None, None)]
        for k, o in items:
            for t in targets:
                what = a["name"] + (f" ({o['name']})" if o else "")
                command = {"op": W.USE, "actor": fid, "action": a["id"], "target": t}
                if k is not None:
                    command["item"] = k
                out.append((f"{what} on {chron.name_of(t)}", command))
    return out


class TendScreen(ModalScreen):
    """The tend screen: what the highlighted fighter can do for the party; Enter picks, Escape goes back."""

    BINDINGS: ClassVar[list[BindingType]] = [Binding("escape", "back", "Back")]
    HELP_GROUP = "Tend"

    def __init__(self, choices: list[tuple[str, dict]]) -> None:
        """The screen of `choices` ((label, command) pairs)."""
        super().__init__()
        self.choices = choices

    def compose(self) -> ComposeResult:
        """One option per choice."""
        yield OptionList(*(Option(label, id=str(k)) for k, (label, _) in enumerate(self.choices)), id="tendlist")

    def on_mount(self) -> None:
        """The list focused, titled."""
        ol = self.query_one("#tendlist", OptionList)
        ol.border_title = "Tend the party"
        ol.focus()

    def on_option_list_option_selected(self, ev: OptionList.OptionSelected) -> None:
        """A choice: its command handed back."""
        ev.stop()
        self.dismiss(self.choices[int(ev.option.id or 0)][1])

    def action_back(self) -> None:
        """Escape: nothing done."""
        self.dismiss(None)


# ---------------------------------------------------------------------------- the loop


def place_app(chron: W.Chronicle, args: argparse.Namespace) -> FC.StepApp:
    """The place in progress set up as a scenario fight in its own folder (a peaceful place: in peace, or a grudge)."""
    m = chron.open_place()
    place = chron.place()
    cur = chron.state["current"]
    briefing = place.get("briefing")
    if cur.get("arc"):  # an arc's step: its story's name and its own briefing
        arc = AR.arc_of(chron.world, cur["arc"]) or {}
        briefing = (AR.step_of(arc, cur["step"]) or {}).get("briefing")
        place = place | {"name": f"{place['name']} ({arc.get('name', cur['arc'])})"}
    head = [f"{chron.world['name']}: {place['name']}"] + ([briefing] if briefing else [])
    step = PlaceStep(chron, cur["folder"], m["names"])
    if not m.get("peace"):
        return FC.fight_app(m, step, head, args, cls=PlaceApp)
    app = FC.fight_app(
        m, step, head, args, cls=FP.PeaceApp, scenario_state={"peace": True} if m["grudge"] is None else None
    )
    app.grudge = m["grudge"]  # someone remembers the party: the visit starts in a fight (its `brawl` at the start)
    return app


def resumed_place_app(chron: W.Chronicle, args: argparse.Namespace) -> FC.StepApp:
    """The place in progress going on from its fight folder (a peaceful place in whichever state it was)."""
    cur = chron.state["current"]
    step = PlaceStep(chron, cur["folder"], list(cur["fighters"]))
    cls = FP.PeaceApp if cur.get("peace") else PlaceApp
    return FC.resumed_app(chron.place_folder(), step, chron.control, args, cls=cls)


def encounter_app(chron: W.Chronicle, args: argparse.Namespace) -> PlaceApp:
    """The encounter in progress as a scenario fight in its own folder, the party on its rolled cells."""
    m = chron.open_encounter()
    cur = chron.state["current"]
    if cur.get("spawned"):  # the DM's: out of nowhere
        words = DM.WORDS["spawn"]
    elif cur.get("group"):  # a roaming group met: the words of how
        met = next((e["met"] for e in reversed(chron.entries) if e.get("met")), {"name": cur.get("met")})
        words = W.met_words(met)
    elif (chron.state.get("pending") or {}).get("kind") == "sleep":
        words = W.TOLD["ambushed"]
    else:
        words = W.TOLD["encountered"]
    head = [f"{chron.world['name']}: {cur['name']}", words]
    return FC.fight_app(m, PlaceStep(chron, cur["folder"], m["names"]), head, args, cls=PlaceApp)


def unfinished(chron: W.Chronicle) -> bool:
    """A place in progress whose fight folder holds a fight to go on with (one never begun is taken back)."""
    if chron.state["current"] is None:
        return False
    if chron.place_begun():
        return True
    chron.undo()
    return False


def play(chron: W.Chronicle, args: argparse.Namespace) -> int:
    """The loop: the world screen, then the place it hands over, then the world screen again, until quit.

    A screen that ends with (FSV.LOAD, id) rewinds the chronicle to that save (load_save()) and the loop opens what it
    holds: the world screen, the peaceful place or the fight at its turn; (FSV.LOADED,) is a save loaded elsewhere.
    """
    notice = ""
    while True:
        if chron.is_encounter():  # a sleep's or a long turn's fight: never taken back, opened or gone on with
            app = resumed_place_app(chron, args) if chron.place_begun() else encounter_app(chron, args)
        elif unfinished(chron):
            app = resumed_place_app(chron, args)
        elif chron.state["current"] is not None:  # an enter that can't be taken back with no fight: the world screen
            return 0
        else:
            world_app = WorldApp(chron, tiles=args.tiles, notice=notice)
            notice = ""
            picked = world_app.run()
            if (sid := FSV.load_command(picked)) is not None:
                chron, notice = load_save(chron, sid)
                continue
            if world_app.encounter or picked == (FSV.LOADED,):
                continue
            if not picked or world_app.entering is None:
                return 0
            why = chron.do(enter_command(chron, world_app.entering, picked))
            if why is not None:
                continue
            app = place_app(chron, args)
        if notice:
            app.pending_log.append(notice)
            notice = ""
        result = app.run()
        if (sid := FSV.load_command(result)) is not None:
            chron, notice = load_save(chron, sid)
            continue
        if result != "campaign":
            return 0


def load_save(chron: W.Chronicle, sid: str) -> tuple[W.Chronicle, str]:
    """The chronicle rewound to the save `sid` and reopened from disk, with the screen's line ("Loaded: day 5, ...")."""
    try:
        meta = SV.load(chron.folder, sid, world=chron.world)
    except ValueError as e:
        return chron, str(e)
    return W.Chronicle.load(chron.folder, chron.world), SV.loaded_words(meta)


def enter_command(chron: W.Chronicle, entry: str, picked: tuple) -> dict:
    """The `enter` of a place: the slot screen's picks, or for a peaceful place the whole living party."""
    if picked == ("peace",):
        found = chron.sheets_found()
        place = chron.world["places"][chron.world["entries"][entry][1]["to"]["place"]]
        if not chron.fight_at(place["id"])["peace"]:  # an arc's step pending there now: everyone, in a fight
            return {"op": W.ENTER, "entry": entry, "fighters": [n for n in chron.living() if found.get(n)]}
        fighters = [n for n in chron.living() if found.get(n)]
        return {"op": W.ENTER, "entry": entry, "fighters": fighters, "peace": True, "name": place["name"]}
    by_sheet = {str(Path(chron.sheet_for(n)).resolve()): n for n in chron.living()}
    fighters = [by_sheet[str(Path(p).resolve())] for p in picked[1] if p]
    return {"op": W.ENTER, "entry": entry, "fighters": fighters}


def chronicle_folder(logs: str | Path) -> Path:
    """A new chronicle's folder under `logs`: `<date>_<time>_chronicle`."""
    return Path(logs) / f"{dt.datetime.now().astimezone():%Y-%m-%d_%H%M%S}_chronicle"


def set_auto(p: argparse.ArgumentParser, chron: W.Chronicle, names: list[str]) -> None:
    """--auto NAME: each party fighter named goes to the AI (a name that isn't one: an error)."""
    for name in names:
        if (fid := chron.find(name)) is None:
            p.error(f"--auto {name!r}: not the name of a party fighter")
        chron.set_control(fid, T.AI)


def run_world(p: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    """main() with --world: the file found and loaded, the party picked, the chronicle started, then play()."""
    path = W.find_world(args.world, args.worlds)
    if path is None:
        p.error(f"--world {args.world!r}: no such file, nor a world of that name in {args.worlds}")
    try:
        world = W.load_world(path, maps=args.maps, scenarios=args.scenarios)
    except SystemExit as e:
        p.error(f"--world: {e}")
    picks = FC.PartyApp(world, args.fighters).run()
    if not picks:
        return 0
    chron = W.Chronicle.start(chronicle_folder(args.logs), world, picks, seed=args.seed)
    set_auto(p, chron, args.auto)
    return play(chron, args)


def resume_world(p: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    """main() with --resume on a chronicle's folder: its world screen, or its place in progress."""
    try:
        chron = W.Chronicle.load(args.resume)
    except SystemExit as e:
        p.error(f"--resume: {e}")
    set_auto(p, chron, args.auto)
    return play(chron, args)
