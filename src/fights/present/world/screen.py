"""The world screen and the DM app as presenters: `WorldScreen`, `DMWorld` and their programs.

`WorldScreen` holds what the TUI's `WorldApp` held (the chronicle, the cursor, the DM view and its overlay, the
danger results, the message line, `entering`, `encounter`) and shows the header, the world map (a focusable static
with the four arrows as its own bindings, in a scroll pane), the info, the party, the ways in, the log, the message
line and the footer. The arrows move the cursor (the cells the party reaches this turn shaded) and Enter moves there;
`e` enters the entry the party stands in (a place: the slot screen first, whose Enter ends the program with (scenario
path, sheet paths) and `entering` the entry; a peaceful place: ("peace",)) or takes the road whose end it stands in,
`x` leaves by the exit, `u` undoes, `A` hands the highlighted fighter to the AI or takes them back, `t` tends, `B`
trades, `j` opens the journal, `D` toggles the DM view (`M` the DM menu, ctrl+k `o` the overlay, `E` the editor: live
only there, `binding_live()`), the save keys save and load (`fights.present.saves.SaveKeys`), ctrl+q quits.

The chronicle is watched, not re-read on a timer: the log and the DM's heartbeat as "chronicle", the world file as
"world" (`ctx.watch()`); the DM's presence also goes stale with no file changing, so the "presence" timer looks every
`DM.BEAT` seconds. The danger overlay rates its jobs in the progress worker "danger"; `E` runs the editor through
`ctx.launch()` (an injected `launcher(presenter, argv)` in its place for tests).

`DMWorld` is the DM app's screen (`fight --dm`): the DM view locked on, the DM's keys only, the heartbeat
(`chronicle.dm`) written when it opens and every `DM.BEAT` seconds while a tab (or the terminal) is attached, removed
when it quits; it loads in place. `WorldProgram` and `DMProgram` are the programs a host runs for one of them.
"""

from __future__ import annotations

import copy
import time
from pathlib import Path
from typing import TYPE_CHECKING, ClassVar

from fights.engine import dm as DM
from fights.engine import resolve as R
from fights.engine import saves as SV
from fights.engine import tournament as T
from fights.engine import trade as TR
from fights.engine import world as W
from fights.present import keys as KY
from fights.present import kit as K
from fights.present import saves as PS
from fights.present.map.draw import load_tileset
from fights.present.presenter import Presenter, Program
from fights.present.scenario import Slots
from fights.present.world import text as TX
from fights.present.world.dm import DMMenu
from fights.present.world.screens import Journal, Tend
from fights.present.world.trade import PartnerPick, Trade

if TYPE_CHECKING:
    from collections.abc import Callable

    from fights.present import events as EV

REFRESH = 1.0  # seconds between two looks for entries another process appended (the hosts' watch)
MAP, PARTY, LOG = "worldmap", "party", "worldlog"
CHRONICLE, WORLD, PRESENCE, BEAT, DANGER = "chronicle", "world", "presence", "beat", "danger"
PANE = {"height": "auto"}
MAP_PANE = {
    "width": "1fr",
    "height": "1fr",
    "border": "round $primary",
    "padding": "0 1",
    "content-align": "center middle",
}
MESSAGE = {"height": "1", "color": "$warning", "padding": "0 1"}
ARROWS = (
    KY.Binding("up", "cursor(0, -1)", "Cursor up", show=False),
    KY.Binding("down", "cursor(0, 1)", "Cursor down", show=False),
    KY.Binding("left", "cursor(-1, 0)", "Cursor left", show=False),
    KY.Binding("right", "cursor(1, 0)", "Cursor right", show=False),
)
PANELS = (KY.Panel(MAP, "Map", "m"), KY.Panel(PARTY, "Party", "p"), KY.Panel(LOG, "Log", "l"))
DM_ONLY = ("dm_menu", "more", "overlay", "edit_world")  # the actions of the DM view only
NO_CONSOLE = "run `uv run editor {args}` in a terminal: the world is read again once saved"
EDITOR_TAB = "the editor opens in a new tab: the world is read again once saved"


class WorldScreen(PS.SaveKeys, Presenter):
    """The world screen; see the module's docstring."""

    HELP_GROUP = "World"
    PANELS = PANELS
    BINDINGS = KY.LiveBindings(
        (
            KY.Binding("ctrl+q", "quit", "Quit", priority=True),  # first, where the TUI's App put its own ctrl+q
            KY.Binding("enter", "move", "Move there", priority=True),
            KY.Binding("e", "enter_entry", "Enter"),
            KY.Binding("x", "leave", "Leave"),
            KY.Binding("w", "wait", "Wait"),
            KY.Binding("s", "sleep", "Sleep"),
            KY.Binding("t", "tend", "Tend"),
            KY.Binding("B", "trade", "Trade"),
            KY.Binding("u", "undo", "Undo"),
            KY.Binding("A", "toggle", "AI or you"),
            KY.Binding("j", "journal", "Journal"),
            KY.Binding("D", "dm", "DM view"),
            KY.Binding("M", "dm_menu", "DM menu"),
            KY.Binding(KY.MORE, "more", "More", tooltip="A list of the rarer settings: the DM view's overlay"),
            KY.Binding(f"{KY.MORE} o", "overlay", "Overlay", show=False),
            KY.Binding("E", "edit_world", "Edit the world"),
            *PS.SAVE_BINDINGS,
            KY.Binding("question_mark", "keys", "Keys"),
            *KY.panel_bindings(PANELS),
        )
    )

    def __init__(
        self,
        chron: W.Chronicle,
        *,
        tiles: str | None = None,
        launcher: Callable[[Presenter, list[str]], bool | None] | None = None,
        rater: Callable[..., dict | None] | None = None,
        notice: str = "",
    ) -> None:
        """The world screen of `chron` (`tiles`: the map's and the slot screen's tileset; `notice`: its first line).

        `launcher(presenter, argv)` runs the editor with `argv` in place of `ctx.launch()`; `rater(job, party,
        statuses, *, stop, progress)` rates one danger job (default dm.rate()). Tests inject both.
        """
        super().__init__()
        self.chron = chron
        self.notice = notice
        self.polled = time.time()  # when the chronicle was last looked at (a DM's load since is said)
        self.tiles = tiles
        self.tileset = load_tileset(tiles or "dark")
        self.launcher = launcher
        self.rater = rater or DM.rate
        self.dm = False
        self.overlay = "risk"  # the DM view's overlay (OVERLAYS)
        self.danger: dict = {}  # the danger overlay: {key, jobs, results}
        self.danger_gen = 0  # the danger worker's generation (a newer one drops the older's results)
        self.world_stamp = chron.world_stamp()
        self.dm_present = False  # a DM app is open on the chronicle (its heartbeat is fresh)
        self.cursor: tuple[int, int] = W.cell_of(chron.state["at"]["cell"])
        self.entering: str | None = None  # the entry of the place whose slot screen is open
        self.encounter = False  # True when a command met an encounter: the screen ends and the loop opens its fight
        self.dialogs = 0  # the dialogs open over the screen (the slot screen, the trade panel ...)
        self.pending_exit: tuple | None = None  # an exit a dialog's command asked for, once the dialog is gone
        self.reads = 0  # how many times the chronicle's log was read again (tests: nothing changed, nothing read)
        self.highlighted[PARTY] = 0 if chron.state["party"] else None
        self.focused = MAP
        self.drawn: dict[str, tuple[tuple, object]] = {}  # the view's texts by name, with what they were drawn from

    # ------------------------------------------------------------------ the host's side
    def mounted(self) -> None:
        """The DM's presence, the watches and the presence timer, the first line."""
        self.dm_present = DM.present(self.chron.folder)
        if self.ctx is not None:
            self.ctx.watch([self.chron.folder / W.LOG_FILE, DM.heartbeat(self.chron.folder)], CHRONICLE)
            self.ctx.watch([self.chron.world_path()], WORLD)
            self.ctx.set_timer(DM.BEAT, PRESENCE)
        if self.chron.warnings:
            self.say(self.chron.warnings[0])
        elif self.notice:
            self.say(self.notice)

    @property
    def title(self) -> str:
        """The title: the DM view's, "DM present" while a DM app is open, else the game's."""
        return self.title_now()

    def title_now(self) -> str:
        """The title: the DM view's, "DM present" while a DM app is open, else the game's."""
        if self.dm:
            return TX.DM_TITLE
        return TX.PRESENT_TITLE if self.dm_present else TX.TITLE

    @property
    def sub_title(self) -> str:
        """The world, the map and the clock."""
        chron = self.chron
        mid = chron.state["at"]["map"]
        return f"{chron.world['name']} · {W.map_name(chron.world, mid)} · {W.clock_text(chron.state['clock'])}"

    def binding_live(self, action: str) -> bool:
        """The DM view's keys (M, R, E) only in the DM view."""
        return self.dm if action in DM_ONLY else True

    # ------------------------------------------------------------------ drawing
    def reach(self) -> dict[tuple[int, int], int]:
        """The cells the party reaches this move turn (none while it can't move)."""
        s = self.chron.state
        if s["over"] or s["current"] is not None or s["at"]["map"] not in self.chron.world["maps"]:
            return {}
        return W.reachable(W.grid_of(self.chron.world, s["at"]["map"]), s["at"]["cell"], self.chron.pace())

    def chron_key(self) -> tuple:
        """What the chronicle's texts are drawn from: its state, its world, its log (each replaced, not changed)."""
        chron = self.chron
        return (
            chron.state,
            chron.world,
            self.world_stamp,
            len(chron.entries),
            chron.entries[-1] if chron.entries else None,
        )

    def memo(self, name: str, key: tuple, make: Callable[[], object]) -> object:
        """`make()`, or what it gave last for `name` when `key` is the same (the view is asked for several times a key).

        A key's parts are compared as tuples are: the same object first, so a state or a world not replaced costs
        nothing to compare.
        """
        got = self.drawn.get(name)
        if got is not None and got[0] == key:
            return got[1]
        out = make()
        self.drawn[name] = (key, out)
        return out

    def sheets_stamp(self, fids: list[str]) -> tuple:
        """When the party's own sheets were last written (their lines read the sheets: an editor may change one)."""
        out = []
        for fid in fids:
            sheet = self.chron.fighter(fid).get("sheet")
            try:
                out.append(Path(sheet).stat().st_mtime_ns if sheet else None)
            except OSError:
                out.append(None)
        return tuple(out)

    def danger_bands(self) -> tuple:
        """The danger overlay's rated bands (what its tint draws), in the DM view's danger overlay only."""
        if not (self.dm and self.overlay == "danger"):
            return ()
        results = self.danger.get("results") or {}
        return (self.danger.get("key"), tuple(sorted((k, r.get("band")) for k, r in results.items())))

    def map_now(self) -> object:
        """The party's map as the view draws it, but its cursor (world_map_text(), the reach shaded, the overlay)."""
        chron = self.chron
        shade = set(self.reach()) - {W.cell_of(chron.state["at"]["cell"])}
        return TX.world_map_text(
            chron, dm=self.dm, shade=shade, tileset=self.tileset, overlay=self.overlay, tint=self.danger_tint()
        )

    def view(self) -> K.Root:
        """The header, the map beside the info, party, entries and log, the message line, the footer."""
        chron = self.chron
        here = self.chron_key()
        base = self.memo("map", (*here, self.dm, self.overlay, self.danger_bands()), self.map_now)
        world_map = self.memo(
            "cursor", (base, self.cursor), lambda: TX.with_cursor(chron, base, self.cursor, dm=self.dm)
        )
        party = chron.state["party"]
        high = self.highlighted.get(PARTY)
        if party:
            high = self.highlighted[PARTY] = min(high or 0, len(party) - 1)
        mp, pp, lp = self.PANELS
        right = K.Column(
            K.Pane(
                title=chron.world["name"],
                body=(
                    K.Static(
                        self.memo(
                            "info",
                            (*here, self.dm, self.cursor, look := self.cursor_look()),
                            lambda: TX.info_text(chron, dm=self.dm, cursor=self.cursor, look=look),
                        ),
                        id="worldinfotext",
                    ),
                ),
                id="worldinfo",
                style=PANE,
            ),
            K.Pane(
                title=pp.title,
                key=pp.key,
                body=(
                    K.OptionList(
                        id=PARTY,
                        options=self.memo(
                            "party",
                            (*here, self.sheets_stamp(party)),
                            lambda: tuple(K.Option(n, TX.party_line(chron, n)) for n in party),
                        ),
                        highlighted=high,
                        style={"height": "auto", "max-height": "12"},
                    ),
                ),
            ),
            K.Pane(
                title="Ways in",
                body=(
                    K.Static(
                        self.memo("entries", (*here, self.dm), lambda: TX.entries_text(chron, dm=self.dm)),
                        id="entriestext",
                    ),
                ),
                id="entries",
                style={"height": "auto", "max-height": "10"},
            ),
            K.Pane(
                title=lp.title,
                key=lp.key,
                body=(
                    K.Static(self.memo("log", (*here, self.dm), lambda: TX.log_text(chron, dm=self.dm)), id="logtext"),
                ),
                id=LOG,
                scroll=True,
                style={"height": "1fr"},
            ),
            id="worldright",
            style={"width": "2fr", "height": "1fr"},
        )
        panes = K.Row(
            K.Pane(
                title=mp.title,
                key=mp.key,
                body=(
                    K.Static(
                        world_map, id=MAP, can_focus=True, bindings=ARROWS, style={"width": "3fr", "height": "1fr"}
                    ),
                ),
                id="worldmapbox",
                scroll=True,
                classes="mappane",
                style=MAP_PANE,
            ),
            right,
            id="worldpanes",
            style={"height": "1fr"},
        )
        msg = K.Static(self.message, id="wmsg", style=MESSAGE)
        return K.Root(K.Header(title=self.title_now(), sub_title=self.sub_title), panes, msg, K.Footer())

    def draw(self) -> None:
        """What follows a change the screen didn't hear as an event (a test's old call): the danger worker's start."""
        self.after_event()

    def handle(self, event: EV.Event) -> bool:
        """The base handling, then what follows any change (after_event())."""
        taken = super().handle(event)
        self.after_event()
        return taken

    def after_event(self) -> None:
        """After every event: the danger overlay's ratings started anew when they are stale."""
        if self.dm and self.overlay == "danger":
            self.start_danger()

    # ------------------------------------------------------------------ the chronicle changed
    def on_files_changed(self, event: EV.FilesChanged) -> None:
        """The log or the heartbeat (`chronicle`), or the world file (`world`), changed: read again."""
        if event.name == WORLD:
            self.watch_world()
        else:
            self.poll()

    def on_timer(self, event: EV.Timer) -> None:
        """The presence timer: the DM's heartbeat may have gone stale (no file changes for that)."""
        if event.name == PRESENCE:
            self.dm_present = DM.present(self.chron.folder)
            if self.ctx is not None:
                self.ctx.set_timer(DM.BEAT, PRESENCE)

    def poll(self) -> None:
        """Entries another process appended, the DM's presence.

        An encounter the DM began (a spawn from another terminal) ends the world screen: its fight comes first. A save
        the DM loaded (the log rewound, the backup written since the last poll) is said, and when it holds a place in
        progress, the world screen ends for the loop to open it.
        """
        since, self.polled = self.polled, time.time()
        self.reads += 1
        changed = bool(self.chron.refresh())
        if self.chron.rewound:
            self.chron.rewound = False
            changed = True
            self.cursor = W.cell_of(self.chron.state["at"]["cell"])
            if SV.backup_after(self.chron.folder, since - 1):
                self.say(SV.DM_LOADED)
            if self.chron.state["current"] is not None and not self.chron.is_encounter():
                self.exit_with((PS.LOADED,))
                return
        self.dm_present = DM.present(self.chron.folder)
        if changed and self.chron.is_encounter() and not self.dialogs and self.ends_for_encounters():
            self.encounter = True
            self.exit_with(("encounter",))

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

    def exit_with(self, value: object) -> None:
        """End the screen with `value` (the loop reads it)."""
        if self.ctx is not None:
            self.ctx.exit(value)

    def open(self, presenter: Presenter, done: Callable[[object], None] | None = None) -> None:
        """A dialog over the screen; `done(its answer)`, then an exit a command in it asked for."""
        if self.ctx is None:
            return
        self.dialogs += 1

        def answered(value: object) -> None:
            self.dialogs -= 1
            if done is not None:
                done(value)
            if self.pending_exit is not None and not self.dialogs:
                value, self.pending_exit = self.pending_exit, None
                self.exit_with(value)

        self.ctx.push(presenter, answered)

    # ------------------------------------------------------------------ saves (SaveKeys)
    def save_folder(self) -> Path:
        """The chronicle's folder."""
        return self.chron.folder

    def save_world(self) -> dict | None:
        """The chronicle's world."""
        return self.chron.world

    def save_say(self, text: str) -> None:
        """The message line."""
        self.say(text)

    # ------------------------------------------------------------------ keys
    def action_cursor(self, dx: int, dy: int) -> None:
        """An arrow: the cursor one cell over (kept on the map)."""
        grid = W.grid_of(self.chron.world, self.chron.state["at"]["map"])
        x = min(max(self.cursor[0] + dx, 0), grid["w"] - 1)
        y = min(max(self.cursor[1] + dy, 0), grid["h"] - 1)
        self.cursor = (x, y)

    def command(self, command: dict, by: str = W.PLAYER) -> bool:
        """Give `command` to the chronicle (by `by`); a refusal said; whether it was applied."""
        why = self.chron.do(command, by=by)
        if why is not None:
            self.say(why)
            return False
        self.say("")
        self.cursor = W.cell_of(self.chron.state["at"]["cell"])
        if self.chron.is_encounter():  # a sleep or a long turn met something: its fight comes first
            self.encounter = True
            if self.dialogs:
                self.pending_exit = ("encounter",)
            else:
                self.exit_with(("encounter",))
        return True

    def action_move(self) -> None:
        """Enter: the party to the cursor's cell."""
        self.command({"op": W.MOVE, "to": list(self.cursor)})

    def action_enter_entry(self) -> None:
        """`e`: down into the map the party stands at the way into, the slot screen for a place, or along a road."""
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
        slots = None if peaceful else self.slot_screen(here["to"]["place"])
        if (slots is None and not peaceful) or not any(self.chron.sheets_found().values()):
            self.say("nobody of the party can go in")
            return
        self.entering = here["id"]
        if peaceful:  # the whole party walks in: no slot screen
            self.exit_with(("peace",))
            return
        self.open(slots)  # type: ignore[arg-type]

    def take_road(self) -> None:
        """`e` outside every entry's zone: the road whose end the party stands in, else why not."""
        road = W.road_at(self.chron.state, self.chron.world)
        if road is None:
            self.say("not at a way in: stand in an entry's zone or at a road's end")
        else:
            self.command({"op": W.ROAD, "road": road[0]["id"]})

    def slot_screen(self, pid: str) -> Slots | None:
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
        return Slots(sc | {"slots": mine}, options, given, back=True, tileset=self.tileset, quit_keys=True)

    def action_leave(self) -> None:
        """`x`: up to the parent map by the exit the party stands on."""
        self.command({"op": W.LEAVE})

    def action_wait(self) -> None:
        """`w`: the party stays where it is for one map turn (a short rest when it is ready)."""
        self.command({"op": W.WAIT})

    def action_sleep(self) -> None:
        """`s`: the party sleeps where it stands (a short-turn map only)."""
        self.command({"op": W.SLEEP})

    def highlighted_fighter(self) -> str | None:
        """The party fighter highlighted, or None."""
        i, party = self.highlighted.get(PARTY), self.chron.state["party"]
        return party[i] if i is not None and 0 <= i < len(party) else None

    def action_tend(self) -> None:
        """`t`: the highlighted fighter plays a limited recovery action on the party (the tend screen)."""
        fid = self.highlighted_fighter()
        if fid is None:
            return
        choices = TX.tend_choices(self.chron, fid) if fid in self.chron.living() else []
        if not choices:
            self.say("nothing to tend with")
            return
        self.open(Tend(choices), lambda command: self.command(command) if command is not None else None)  # type: ignore[arg-type]

    def action_trade(self) -> None:
        """`B`: the highlighted living fighter trades with a companion (picked when there are several)."""
        fid = self.highlighted_fighter()
        if fid is None:
            return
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
        self.open(PartnerPick(choices), lambda other: self.open_trade(fid, str(other)) if other else None)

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

        self.open(Trade(deal), closed)

    def action_undo(self) -> None:
        """`u`: the last move, enter or leave taken back."""
        why = self.chron.undo()
        self.say(why or "undone")
        self.cursor = W.cell_of(self.chron.state["at"]["cell"])

    def action_toggle(self) -> None:
        """`A`: the highlighted living fighter to the AI, or back to the player (saved at once)."""
        fid = self.highlighted_fighter()
        if fid is None or fid in self.chron.state["dead"]:
            return
        self.chron.set_control(fid, T.PLAYER if self.chron.control.get(fid) == T.AI else T.AI)

    def action_journal(self) -> None:
        """`j`: the journal (the arcs started, their story so far, what is pending where)."""
        self.open(Journal(TX.journal_text(self.chron, dm=self.dm)))

    def action_dm(self) -> None:
        """`D`: the DM view (every cell, every entry with its ids) on or off; refused while the DM app is open."""
        if not self.dm and DM.present(self.chron.folder):
            self.dm_present = True
            self.say(DM.AT_TABLE)
            return
        self.dm = not self.dm
        self.overlay = "risk"
        self.say("DM view: everything shown" if self.dm else "")

    def action_quit(self) -> None:
        """ctrl+q: the world screen closes (the chronicle is saved as it goes), the loop ends."""
        self.exit_with(None)

    def action_keys(self) -> None:
        """`?`: the keys screen."""
        if self.ctx is not None:
            self.ctx.show_keys()

    # ------------------------------------------------------------------ the DM
    def action_dm_menu(self) -> None:
        """`M` (the DM view): the DM menu."""
        if self.dm:
            self.open(DMMenu(self))

    def dm_command(self, command: dict) -> str | None:
        """A DM command from the menu, appended by the DM: None, or its refusal (the menu shows it)."""
        why = self.chron.do(command, by=W.DM)
        if why is None:
            self.say(DM.entry_text(self.chron.entries[-1]))
            self.cursor = W.cell_of(self.chron.state["at"]["cell"])
            if self.chron.is_encounter() and self.ends_for_encounters():
                self.encounter = True
                self.pending_exit = ("encounter",)
        return why

    def ends_for_encounters(self) -> bool:
        """Whether an encounter ends this screen (the players' screen: yes; the DM app: never)."""
        return True

    def dm_undo(self) -> None:
        """The menu's "Undo DM entry": the DM's last entry taken back, or why not."""
        why = self.chron.undo(by=W.DM)
        self.say(why or "DM entry undone")
        self.cursor = W.cell_of(self.chron.state["at"]["cell"])

    def more_value(self, action: str) -> str:
        """The overlay now, for the ctrl+k list."""
        return self.overlay if action == "overlay" else ""

    def action_overlay(self) -> None:
        """ctrl+k o (the DM view): the overlay cycled: none, risk, danger."""
        if not self.dm:
            return
        self.overlay = TX.OVERLAYS[(TX.OVERLAYS.index(self.overlay) + 1) % len(TX.OVERLAYS)]
        self.say(f"overlay: {self.overlay}")
        self.after_event()  # from the ctrl+k list no event of this screen follows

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
        if not jobs or self.ctx is None:
            return
        party, statuses = DM.party_of(self.chron)
        gen, rater = self.danger_gen, self.rater

        def work(post: Callable[[object], None], stopped: Callable[[], bool]) -> None:
            for k, job in enumerate(jobs):
                if stopped():
                    return

                def batch(partial: dict, k: int = k) -> None:
                    post((gen, k, dict(partial)))

                got = rater(job, party, statuses, stop=stopped, progress=batch)
                if got is None:
                    return
                post((gen, k, dict(got)))

        self.ctx.run_worker(work, DANGER, progress=True)

    def on_worker_progress(self, event: EV.WorkerProgress) -> None:
        """A danger job's (partial) result."""
        if event.name == DANGER:
            gen, k, result = event.value  # type: ignore[misc]
            self.got_danger(gen, k, result)

    def got_danger(self, gen: int, k: int, result: dict) -> None:
        """Job `k`'s result kept (unless a newer worker started)."""
        if gen != self.danger_gen:
            return
        self.danger.setdefault("results", {})[k] = result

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
            return TX.DANGER_TINT.get(r.get("band")) if r and "band" in r else None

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

    def edit_argv(self) -> list[str]:
        """The editor's arguments for the world, at the place (or entry) under the cursor, with the setting."""
        chron = self.chron
        target = f"world:{chron.world['name']}"
        m = chron.world["maps"].get(chron.state["at"]["map"])
        here = next((e for e in (m or {}).get("entries", []) if W.in_zone(self.cursor, e["zone"])), None)
        if here is not None:
            target += "/" + here["to"].get("place", here["id"])
        argv = ["--open", target, "--setting", chron.state.get("setting") or chron.header.get("setting") or ""]
        return argv if argv[-1] else argv[:-2]

    def action_edit_world(self) -> None:
        """`E` (the DM view): the editor on the world, at the place (or entry) under the cursor; read again after.

        Where the host can't wait for it (a console of its own) it says so; where it starts nothing (a browser on
        Linux or macOS) it says the command to run and copies it.
        """
        if not self.dm:
            return
        argv = self.edit_argv()
        if self.launcher is not None:
            waited = self.launcher(self, argv)
        else:
            waited = self.ctx.launch(argv) if self.ctx is not None else None
        if waited is None:
            command = "uv run editor " + " ".join(argv[:2])
            self.say(NO_CONSOLE.format(args=" ".join(argv[:2])))
            if self.ctx is not None:
                self.ctx.copy(command)
        elif not waited:
            self.say(EDITOR_TAB)
        self.watch_world()


class DMWorld(WorldScreen):
    """The DM app's screen (`fight --dm FOLDER`): the world screen in the DM view, locked on, with the DM's keys only.

    No player command is bound (move, enter, leave, wait, sleep, tend, trade, undo, the AI toggle, `D`). While it is
    open and attached it keeps the heartbeat file `chronicle.dm` (every DM.BEAT seconds; removed when it quits), so
    the players' world screen keeps its DM view off. A fight the players are in is theirs: the DM sees "the party is
    in <place>", and the commands that touch the party wait for its end. The save keys work here too: the DM loads
    in place (the players' screens refuse to while the DM is here, and follow on their next look), but not while the
    party is in a place.
    """

    HELP_GROUP = "DM"
    BINDINGS = KY.LiveBindings(
        (
            KY.Binding("M", "dm_menu", "DM menu"),
            KY.Binding(KY.MORE, "more", "More", tooltip="A list of the rarer settings: the DM view's overlay"),
            KY.Binding(f"{KY.MORE} o", "overlay", "Overlay", show=False),
            KY.Binding("E", "edit_world", "Edit the world"),
            KY.Binding("j", "journal", "Journal"),
            *PS.SAVE_BINDINGS,
            KY.Binding("ctrl+q", "quit", "Quit", priority=True),
            KY.Binding("question_mark", "keys", "Keys"),
            *KY.panel_bindings(PANELS),
        )
    )

    def __init__(self, chron: W.Chronicle, **kw: object) -> None:
        """The DM app of `chron` (WorldScreen's options)."""
        super().__init__(chron, **kw)  # type: ignore[arg-type]
        self.dm = True
        self.attached = True  # a tab (or the terminal) shows it: the heartbeat is kept

    def mounted(self) -> None:
        """The chronicle read, the heartbeat written and kept, then the world screen's start."""
        self.chron.refresh()
        DM.beat(self.chron.folder)
        if self.ctx is not None:
            self.ctx.set_timer(DM.BEAT, BEAT)
        super().mounted()
        self.after_event()

    def on_timer(self, event: EV.Timer) -> None:
        """The heartbeat's timer: written again while attached."""
        if event.name == BEAT:
            if self.attached:
                DM.beat(self.chron.folder)
                if self.ctx is not None:
                    self.ctx.set_timer(DM.BEAT, BEAT)
            return
        super().on_timer(event)

    def on_attached(self, event: EV.Attached) -> None:
        """The last tab went: no more heartbeat (a closed terminal); one came back: beaten at once, and kept."""
        self.attached = event.on
        if self.ctx is None:
            return
        if event.on:
            DM.beat(self.chron.folder)
            self.ctx.set_timer(DM.BEAT, BEAT)
        else:
            self.ctx.cancel(BEAT)

    def leave(self) -> None:
        """The heartbeat removed: the players' DM view is theirs again."""
        DM.leave(self.chron.folder)

    def action_quit(self) -> None:
        """ctrl+q: the heartbeat removed, the DM app closes."""
        self.leave()
        super().action_quit()

    def title_now(self) -> str:
        """The DM app's title."""
        return TX.DM_APP_TITLE

    def after_event(self) -> None:
        """The world screen's, and the party's fight said on the message line."""
        super().after_event()
        cur = self.chron.state["current"]
        if cur is not None and not self.message:
            self.message = f"the party is in {cur['name']}"

    def poll(self) -> None:
        """The world screen's look (the DM app never ends for an encounter: it is the players')."""
        self.reads += 1
        self.chron.refresh()
        self.chron.rewound = False
        self.dm_present = DM.present(self.chron.folder)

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

    def ends_for_encounters(self) -> bool:
        """The DM app stays open whatever the party meets."""
        return False

    def action_dm(self) -> None:
        """The DM view can't be turned off in the DM app."""

    def binding_live(self, action: str) -> bool:  # noqa: ARG002  every DM key, always
        """Every DM key, always."""
        return True


class WorldProgram(Program):
    """The program of one world screen (a host runs it; the world's loop gives a new one per screen)."""

    TITLE = TX.TITLE
    BINDINGS: ClassVar[tuple[KY.Binding, ...]] = ()  # the screen's own ctrl+q and `?`

    def __init__(self, screen: WorldScreen) -> None:
        """The program of `screen`."""
        self.screen = screen

    def first(self) -> WorldScreen:
        """The world screen."""
        return self.screen


class DMProgram(Program):
    """`fight --web --dm DIR`: every session runs the DM app on the chronicle in `DIR` (its own `Chronicle`)."""

    TITLE = TX.DM_APP_TITLE
    BINDINGS: ClassVar[tuple[KY.Binding, ...]] = ()

    def __init__(self, folder: str | Path, *, tiles: str | None = None) -> None:
        """The DM app of the chronicle in `folder` (loaded for this session)."""
        self.screen = DMWorld(W.Chronicle.load(folder), tiles=tiles)

    def first(self) -> DMWorld:
        """The DM app."""
        return self.screen

    def server_stopped(self) -> None:
        """The server stops: the heartbeat removed (a terminal closed)."""
        self.screen.leave()
