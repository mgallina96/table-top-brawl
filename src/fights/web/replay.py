"""The replay viewer as a presenter program: a fight folder's log as the fight screen draws it, one entry at a time.

`ReplayData.load(folder)` reads the folder once (nothing is ever written): the log's opening, then the state after
each entry (session.apply_entry(), the engine's replay), the narrator's line of each played turn and the fight's
settings (who the AI plays). `ReplayProgram` is what the web host runs for a tab; its one presenter, `Replay`, holds
the entry shown and the side colours given out (as FightApp gives them: the roster first, then the map, kept for the
session), and its view is the fight screen's panes as kit components with explicit sizes in cells (the layout engine
only places them): the header, the roster, the map (a `MapCells` region the client draws on its canvas), the turn
panel's border, the details, the log and the footer. `left` / `right` step one entry, `home` / `end` go to the
opening and the last one.

The layout is the fight screen's own arithmetic (screen_layout()), the roster is roster_text() (the Textual
RosterPane's function) and the map is map_text() for the window the layout gives: the same functions the Textual
screen calls, so the two can't drift.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from rich.text import Text

from fights.engine import dice as D
from fights.engine import narration as N
from fights.engine import resolve as R
from fights.engine import session as S
from fights.engine.state import Command, Defs, FightState
from fights.present import events as EV
from fights.present import keys as KY
from fights.present import kit as K
from fights.present.presenter import Presenter, Program
from fights.ui.fight.keys import ACTIONS, DETAILS, LOG, MAP, SIDE
from fights.ui.fight.layout import screen_layout
from fights.ui.fight.roster import roster_text
from fights.ui.fight.text import SUMMARY_STYLE
from fights.ui.mapview import Viewport, map_text, offscreen, offscreen_text, palette_of
from fights.ui.panels import title_with_key
from fights.web import spans as SP

TITLE = "Brawl"  # the header's title, as the fight screen's
TILESET = "dark"  # v3 has one theme: textual-dark with the dark tileset
DEFAULT_SIZE = (160, 45)  # the size a session is laid out for before the client sends its own
MIN_SIZE = (40, 12)  # a smaller window is laid out at this size (the panes need room for their borders)
SETTINGS = "fight.settings"  # the fight screen's settings file in the folder (read for who the AI plays)
LOG_KEEP = 200  # the log pane keeps the last lines, as the fight screen's strip does
DETAIL_SHARE = 0.4  # the details' share of the work row when stacked under the turn panel (fight.py's DETAIL_STACKED)
TURN_TOP = 1  # the turn panel's first row holds the target selector: the action list's border starts under it


@dataclass
class ReplayData:
    """A fight folder read once: the states per entry, the narrator's lines, the settings (shared by every tab)."""

    folder: Path
    entries: list[dict]
    states: list[FightState]  # the opening, then the state after each entry
    lines: list[list[Text]]  # the log lines each entry adds (the narrator's line of a played turn)
    auto: frozenset[str] = frozenset()

    @classmethod
    def load(cls, folder: str | Path) -> ReplayData:
        """Read the fight in `folder` (SystemExit "<folder>: no fight.commands" when there is no log)."""
        folder = Path(folder)
        path = folder / S.COMMANDS
        if not path.is_file():
            msg = f"{folder}: no {S.COMMANDS}"
            raise SystemExit(msg)
        head, *entries = (json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip())
        grid = R.load_map(head["map"]) if head.get("map") and Path(head["map"]).is_file() else R.default_grid()
        sheets = {i: R.load(p) for i, p in head.get("sheets", {}).items()}
        state = S.state_from_record(head["opening"], Defs(sheets, R.library(), grid), S.COMMANDS)
        states, lines = [state], [[]]
        for e in entries:
            lines.append(_entry_lines(state, e))
            state = S.apply_entry(state, e)
            states.append(state)
        return cls(folder, entries, states, lines, _auto(folder))

    @property
    def count(self) -> int:
        """The log's entries (the last entry's number)."""
        return len(self.entries)


def _auto(folder: Path) -> frozenset[str]:
    """Who the AI plays, from the folder's fight.settings (none without one)."""
    try:
        data = json.loads((folder / SETTINGS).read_text(encoding="utf-8"))
    except OSError, ValueError:
        return frozenset()
    return frozenset(data.get("auto") or ())


def _entry_lines(before: FightState, e: dict) -> list[Text]:
    """The log lines entry `e` adds: a played turn's narrator line (a `say` entry goes to narration.txt, not here)."""
    if e["op"] != "act":
        return []
    command = Command.from_record(e["command"], before.defs.grid)
    dice = S.ReplayDice(e.get("dice", []), f"replay: entry {e.get('n')}")
    try:
        _state, out = (R.resolve if e.get("cleanup") is False else R.step)(before, command, dice)
    except KeyError, ValueError, S.ReplayError, D.UnscriptedRoll:
        return []
    return [Text(f"[{N.summary(out)}]", style=SUMMARY_STYLE)]


def _pane(width: int, height: int, border: str, padding: str) -> dict[str, str]:
    """A replay pane's style: its size in cells, its round border's colour and its padding."""
    return {"width": str(max(0, width)), "height": str(max(0, height)), "border": f"round {border}", "padding": padding}


class Replay(Presenter):
    """One tab's replay: the entry shown and the side colours given out so far (see the module's docstring)."""

    BINDINGS = (
        KY.Binding("left", "step(-1)", "Back"),
        KY.Binding("right", "step(1)", "Forward"),
        KY.Binding("home", "opening", "Opening"),
        KY.Binding("end", "last", "Last"),
    )

    def __init__(self, data: ReplayData, entry: int = -1, size: tuple[int, int] = DEFAULT_SIZE) -> None:
        """The replay of `data` at `entry` (-1: the last), laid out for `size` until the host says otherwise."""
        super().__init__()
        self.data = data
        self.entry = data.count if entry < 0 else entry
        self.size = size
        self.colors: dict = {}
        self.shown: tuple[tuple, K.Root] | None = None  # the last view, with the entry and size it shows
        self.give_colours()

    def handle(self, event: EV.Event) -> bool:
        """The base's handling; a size below MIN_SIZE is laid out at MIN_SIZE."""
        taken = super().handle(event)
        if isinstance(event, EV.Resized):
            self.resize(event.cols, event.rows)
        return taken

    def give_colours(self) -> None:
        """The side colours given out as the fight screen gives them at its start: the map, then the roster.

        The fight's start is the first state with a turn order (initiative rolled, everyone placed); a fight with
        none gives them out at the entry shown.
        """
        start = next((i for i, s in enumerate(self.data.states) if s.turns is not None and s.turns.order), self.entry)
        shown, self.entry = self.entry, start
        chars = self.state().scene()
        actor = self.actor(chars)
        self.map_text(chars, actor)
        self.roster(chars, actor, self.layout()["side"])
        self.entry = shown

    # ------------------------------------------------------------------ the fight at the entry shown

    def state(self) -> FightState:
        """The state at the entry shown."""
        return self.data.states[self.entry]

    def actor(self, chars: list) -> dict | None:
        """Whose turn it is at the entry shown (None before the first turn, as the fight screen's roster)."""
        turns = self.state().turns
        if turns is None or not turns.no or not 0 <= turns.at < len(turns.order):
            return None
        return next((c for c in chars if R.fid(c) == turns.order[turns.at]), None)

    def order(self, chars: list) -> list[str]:
        """The turn order (ids), the fighters not in it after it in join order."""
        turns = self.state().turns
        ids = [R.fid(c) for c in chars]
        order = [i for i in (turns.order if turns else ()) if i in ids]
        return order + [i for i in ids if i not in order]

    def layout(self) -> dict:
        """screen_layout() for the size in cells (the map pane shown, no rulers)."""
        cols, rows = self.size
        return screen_layout(cols, rows, pane=True, grid_h=self.state().defs.grid["h"], rulers=False)

    def window(self, actor: dict | None) -> Viewport:
        """The map's window: as many cells as the layout's window holds, centred on the actor (follow_actor())."""
        grid = self.state().defs.grid
        cols, rows = self.layout()["window"]
        win = Viewport.whole(grid).fit(grid, cols, rows)
        if actor is not None and R.on_grid(actor):
            win.centre_on(R.position(actor))
        return win

    def subtitle(self) -> str:
        """The header's sub-title: the folder's name and the entry shown ("fight · entry 3 of 4")."""
        return f"{self.data.folder.name} · entry {self.entry} of {self.data.count}"

    def roster(self, chars: list, actor: dict | None, width: int) -> Text:
        """The roster's text: roster_text() for the fight at the entry shown (no selection: a replay has none)."""
        state = self.state()
        return roster_text(
            chars,
            self.order(chars),
            actor,
            sides=state.sides,
            colors=self.colors,
            palette=palette_of(TILESET),
            width=width,
            grid=state.defs.grid,
            auto=self.data.auto,
        )

    def map_text(self, chars: list, actor: dict | None) -> tuple[Text, Viewport]:
        """The state shown drawn in the layout's window by mapview's map drawing, the actor's free move shaded."""
        state = self.state()
        grid = state.defs.grid
        win = self.window(actor)
        shade = R.reachable(actor, chars, grid, state.sides) if actor is not None and R.on_grid(actor) else ()
        with R.seen_traps({"spent": state.traps.spent, "revealed": state.traps.revealed}):
            text = map_text(
                grid,
                chars,
                sides=state.sides,
                colors=self.colors,
                actor=actor,
                auto=self.data.auto,
                shade=shade,
                objects=state.ground,
                window=win,
                tileset=TILESET,
            )
        return text, win

    def log_text(self, width: int, height: int) -> Text:
        """The log's last `height` lines, wrapped to `width` as the fight screen's log wraps them, at the bottom.

        Once the lines overflow the pane, its scrollbar takes a column and the log shows its end (RichLog).
        """
        log = [ln for e in range(self.entry + 1) for ln in self.data.lines[e]][-LOG_KEEP:]
        wrapped = [w for ln in log for w in ln.wrap(SP.CONSOLE, max(1, width))]
        if len(wrapped) > height:
            wrapped = [w for ln in log for w in ln.wrap(SP.CONSOLE, max(1, width - 1))][-max(0, height) :]
        out = Text("\n" * max(0, height - len(wrapped)))
        out.append_text(Text("\n").join(wrapped))
        return out

    def entry_words(self) -> str:
        """The details of the entry shown: its number and what it did (the opening before the first)."""
        if self.entry == 0:
            return "The opening: the fight as its log starts."
        e = self.data.entries[self.entry - 1]
        what = e["op"]
        if e["op"] == "act":
            names = {R.fid(c): c["name"] for c in self.data.states[self.entry - 1].scene()}
            cmd = e["command"]
            what += f": {names.get(cmd['actor'], cmd['actor'])}, {cmd['action']}"
        return f"Entry {self.entry} of {self.data.count}: {what}"

    # ------------------------------------------------------------------ the view

    def view(self) -> K.Root:
        """The fight screen's panes laid out by screen_layout(), each with its size in cells.

        Built once per entry and size: the host asks again for each event, and nothing else changes what it shows.
        """
        key = (self.entry, self.size)
        if self.shown is None or self.shown[0] != key:
            self.shown = (key, self.build())
        return self.shown[1]

    def build(self) -> K.Root:
        """The view of the entry shown at the size."""
        chars = self.state().scene()
        actor = self.actor(chars)
        sizes = self.layout()
        cols, _rows = self.size
        main, side = sizes["main"], sizes["side"]
        right = cols - side
        roster = K.Pane(
            title=title_with_key(SIDE),
            body=(K.Static(self.roster(chars, actor, side), id="sidetext", classes="exact"),),
            id="side",
            style=_pane(side, main, "$secondary", "0 1 0 1"),
        )
        column = K.Column(
            self._map(chars, actor, sizes, right),
            self._work(sizes, right),
            id="right",
            style={"width": str(right), "height": str(main)},
        )
        body = K.Column(
            K.Row(roster, column, id="top", style={"height": str(main)}), self._log(cols, sizes["log"]), id="body"
        )
        return K.Root(K.Header(title=TITLE, sub_title=self.subtitle()), body, K.Footer())

    def _map(self, chars: list, actor: dict | None, sizes: dict, width: int) -> K.Pane:
        """The map pane: its border and title, the window's cells and where they sit, the off-screen line."""
        text, win = self.map_text(chars, actor)
        cols, rows = sizes["window"]
        offset = (cols - win.cols, (rows - win.rows) // 2)  # a map smaller than the window, centred (fit_window())
        counts = offscreen(win, chars, self.state().sides, actor)
        foot = offscreen_text(counts, self.colors, 2 * cols) if counts else Text("")
        return K.Pane(
            title=title_with_key(MAP, title=self.state().defs.grid["name"]),
            body=(
                K.MapCells(cells=SP.cells(text), offset=offset, id="mapcells", style={"height": str(rows)}),
                K.Static(foot, id="mapfoot"),
            ),
            id="map",
            style=_pane(width, sizes["map"], "$primary", "0 1"),
        )

    def _work(self, sizes: dict, right: int) -> K.Component:
        """The turn panel (its action list's border) and the details, side by side or stacked, under the map."""
        work = sizes["work"]
        details_text = K.Static(Text(self.entry_words()), id="detailstext")
        margin = {"margin": f"{TURN_TOP} 0 0 0"}
        if sizes["stacked"]:
            details_h = int(work * DETAIL_SHARE)
            turn = _pane(right, work - details_h - TURN_TOP, "$primary", "0") | margin
            details = _pane(right, details_h, "$secondary", "0 1")
            box: type[K.Container] = K.Column
        else:
            turn = _pane(sizes["turn"], work - TURN_TOP, "$primary", "0") | margin
            details = _pane(right - sizes["turn"], work, "$secondary", "0 1")
            box = K.Row
        return box(
            K.Pane(title=title_with_key(ACTIONS), id="turn", style=turn),
            K.Pane(title=title_with_key(DETAILS), body=(details_text,), id="details", style=details),
            id="work",
            style={"height": str(work)},
        )

    def _log(self, width: int, height: int) -> K.Pane:
        """The log pane: the narrator's lines of the turns played so far, the last at the bottom."""
        text = self.log_text(max(1, width - 2), max(0, height - 2))
        return K.Pane(
            title=title_with_key(LOG),
            body=(K.Static(text, id="logtext"),),
            id="log",
            style=_pane(width, height, "$secondary", "0"),
        )

    # ------------------------------------------------------------------ keys

    def show(self, entry: int) -> None:
        """Show `entry` (clamped to the opening and the last entry)."""
        self.entry = max(0, min(self.data.count, entry))

    def resize(self, cols: int, rows: int) -> None:
        """Lay the screen out for `cols` x `rows` cells (at least MIN_SIZE)."""
        self.size = (max(MIN_SIZE[0], int(cols)), max(MIN_SIZE[1], int(rows)))

    def action_step(self, by: int) -> None:
        """← and →: one entry back or on."""
        self.show(self.entry + by)

    def action_opening(self) -> None:
        """Home: the opening."""
        self.show(0)

    def action_last(self) -> None:
        """End: the last entry."""
        self.show(self.data.count)


class ReplayProgram(Program):
    """The replay viewer as a program: the Replay of one fight folder (no app keys: a replay only steps)."""

    TITLE = TITLE
    BINDINGS = ()
    PALETTE = False

    def __init__(self, data: ReplayData) -> None:
        """The program replaying `data`."""
        self.data = data

    def first(self) -> Replay:
        """The replay at the last entry."""
        return Replay(self.data)
