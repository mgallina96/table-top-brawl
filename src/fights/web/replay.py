"""The replay presenter (web spike): a fight folder's command log as the fight screen draws it, one entry at a time.

`ReplayData.load(folder)` reads the folder once (nothing is ever written): the log's opening, then the state after
each entry (session.apply_entry(), the engine's replay), the narrator's line of each played turn and the fight's
settings (who the AI plays). A `Replay` is one tab's view of it: the entry shown, the size in cells, the side colours
given out (as FightApp gives them: the roster first, then the map, kept for the session). `view()` returns the whole
screen as plain data (protocol v0's `view`); `handle(event)` answers a key, a resize or a click with the next view or
a patch (only the panes that changed and, for the map, only the cells that changed).

The layout is the fight screen's own arithmetic (screen_layout()), the roster is roster_text() (the Textual
RosterPane's function) and the map is map_text() for the window the layout gives: the same functions the Textual
screen calls, so the two can't drift. It is the seed of `ui-presenters-core`, not its design: waves 1 to 3 reshape it.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from rich.text import Text

from fights.engine import dice as D
from fights.engine import narration as N
from fights.engine import resolve as R
from fights.engine import session as S
from fights.engine.state import Command, Defs, FightState
from fights.ui.fight.keys import ACTIONS, DETAILS, LOG, MAP, SIDE
from fights.ui.fight.layout import screen_layout
from fights.ui.fight.roster import roster_text
from fights.ui.fight.text import SUMMARY_STYLE
from fights.ui.mapview import Viewport, map_text, offscreen, offscreen_text, palette_of
from fights.ui.panels import title_with_key
from fights.web import spans as SP

PROTOCOL = 0  # the protocol's version (view messages carry it)
TITLE = "Brawl"  # the header's title, as the fight screen's
TILESET = "dark"  # v3 has one theme: textual-dark with the dark tileset
DEFAULT_SIZE = (160, 45)  # the size a session is laid out for before the client sends its own
MIN_SIZE = (40, 12)  # a smaller window is laid out at this size (the panes need room for their borders)
SETTINGS = "fight.settings"  # the fight screen's settings file in the folder (read for who the AI plays)
LOG_KEEP = 200  # the log pane keeps the last lines, as the fight screen's strip does
HEADER_ICON = 8  # the header's icon column (Textual's HeaderIcon: padding 0 1, width 8)
HEADER_CLOCK = 10  # the header's right column (Textual's HeaderClockSpace)
KEYS = (("←", "Back"), ("→", "Forward"), ("home", "Opening"), ("end", "Last"))  # the footer
STEPS = {"left": -1, "right": 1}  # a key that steps one entry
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


def _box(x: int, y: int, w: int, h: int) -> list[int]:
    """A pane's place in cells: [x, y, width, height], never negative."""
    return [x, y, max(0, w), max(0, h)]


@dataclass
class Replay:
    """One tab's replay: the entry shown, the size in cells and the side colours given out so far."""

    data: ReplayData
    entry: int = -1  # -1: the last entry
    size: tuple[int, int] = DEFAULT_SIZE
    colors: dict = field(default_factory=dict)
    last: dict | None = None  # the view last sent (patches are made against it)

    def __post_init__(self) -> None:
        """A replay opens at the fight's last entry, its side colours given out as at the fight's start."""
        if self.entry < 0:
            self.entry = self.data.count
        self.give_colours()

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
        self._roster(chars, actor, self.layout()["side"])
        self.entry = shown

    # ------------------------------------------------------------------ the view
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

    def view(self) -> dict:
        """The whole screen (protocol v0's `view`): the header, the panes, the footer, laid out in cells."""
        state = self.state()
        chars = state.scene()
        actor = self.actor(chars)
        sizes = self.layout()
        cols, rows = self.size
        main, side = sizes["main"], sizes["side"]
        right = cols - side
        panes = {"header": self._header(cols)}
        panes["side"] = {
            "box": _box(0, 1, side, main),
            "border": SP.theme()["secondary"],
            "bg": SP.theme()["background"],
            "title": title_with_key(SIDE),
            "pad": [0, 0, 0, 1],
            "gutter": 1,
            "spans": SP.spans(self._roster(chars, actor, side)),
        }
        panes["map"] = self._map(chars, actor, sizes, _box(side, 1, right, sizes["map"]))
        panes.update(self._work(sizes, side, right))
        log = [ln for e in range(self.entry + 1) for ln in self.data.lines[e]][-LOG_KEEP:]
        panes["log"] = {
            "box": _box(0, 1 + main, cols, sizes["log"]),
            "border": SP.theme()["secondary"],
            "bg": SP.theme()["background"],
            "title": title_with_key(LOG),
            "pad": [0, 0, 0, 0],
            "bottom": True,
            "spans": SP.spans(Text("\n").join(log)),
        }
        panes["footer"] = self._footer(cols, rows)
        return {
            "type": "view",
            "version": PROTOCOL,
            "entry": self.entry,
            "count": self.data.count,
            "size": [cols, rows],
            "panes": panes,
        }

    def _log(self, width: int, height: int) -> Text:
        """The log's last `height` lines, wrapped to `width` as the fight screen's log wraps them.

        Once the lines overflow the pane, its scrollbar takes a column and the log shows its end (RichLog).
        """
        log = [ln for e in range(self.entry + 1) for ln in self.data.lines[e]][-LOG_KEEP:]
        wrapped = [w for ln in log for w in ln.wrap(SP.CONSOLE, max(1, width))]
        if len(wrapped) > height:
            wrapped = [w for ln in log for w in ln.wrap(SP.CONSOLE, max(1, width - 1))][-max(0, height) :]
        return Text("\n").join(wrapped)

    def subtitle(self) -> str:
        """The header's sub-title: the folder's name and the entry shown ("fight · entry 3 of 4")."""
        return f"{self.data.folder.name} · entry {self.entry} of {self.data.count}"

    def _header(self, cols: int) -> dict:
        """The header line as Textual's Header draws it: the icon, then the title and sub-title centred."""
        t = SP.theme()
        title = Text(TITLE)
        title.append(" — ", style="dim")
        title.append(self.subtitle(), style="dim")
        middle = max(0, cols - HEADER_ICON - HEADER_CLOCK)
        title.truncate(middle, overflow="ellipsis")
        left = (middle - title.cell_len) // 2
        line = Text(" ⭘".ljust(HEADER_ICON))
        line.append(" " * left)
        line.append_text(title)
        line.append(" " * (cols - line.cell_len))
        return {"box": _box(0, 0, cols, 1), "spans": SP.spans(line, t["foreground"], t["panel"])}

    def _footer(self, cols: int, rows: int) -> dict:
        """The footer line as Textual's Footer draws it: each key in bold, then what it does."""
        t = SP.theme()
        line = Text()
        for key, what in KEYS:
            line.append(f" {key} ", style=f"bold {t['footer-key-foreground']}")
            line.append(f"{what} ", style=t["footer-description-foreground"])
        line.truncate(cols)
        line.append(" " * (cols - line.cell_len))
        return {
            "box": _box(0, rows - 1, cols, 1),
            "spans": SP.spans(line, t["footer-foreground"], t["footer-background"]),
        }

    def _roster(self, chars: list, actor: dict | None, width: int) -> Text:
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

    def _map(self, chars: list, actor: dict | None, sizes: dict, box: list[int]) -> dict:
        """The map pane: its border and title, the window's cells and where they sit, the off-screen line."""
        text, win = self.map_text(chars, actor)
        cols, rows = sizes["window"]
        pad = [cols - win.cols, (rows - win.rows) // 2]  # a map smaller than the window, centred (fit_window())
        counts = offscreen(win, chars, self.state().sides, actor)
        foot = offscreen_text(counts, self.colors, 2 * cols) if counts else Text("")
        return {
            "box": box,
            "border": SP.theme()["primary"],
            "bg": SP.theme()["background"],
            "title": title_with_key(MAP, title=self.state().defs.grid["name"]),
            "pad": [0, 1, 0, 1],
            "frame": [cols, rows],
            "offset": pad,
            "cells": SP.cells(text),
            "foot": SP.spans(foot),
        }

    def _work(self, sizes: dict, side: int, right: int) -> dict:
        """The turn panel (its action list's border) and the details, side by side or stacked, under the map."""
        t = SP.theme()
        top, work = 1 + sizes["map"], sizes["work"]
        if sizes["stacked"]:
            details_h = int(work * DETAIL_SHARE)
            turn_box = _box(side, top + TURN_TOP, right, work - details_h - TURN_TOP)
            details_box = _box(side, top + work - details_h, right, details_h)
        else:
            turn_box = _box(side, top + TURN_TOP, sizes["turn"], work - TURN_TOP)
            details_box = _box(side + sizes["turn"], top, right - sizes["turn"], work)
        detail = Text(self._entry_words(), style="")
        return {
            "turn": {
                "box": turn_box,
                "border": t["primary"],
                "bg": t["background"],
                "title": title_with_key(ACTIONS),
                "spans": [],
            },
            "details": {
                "box": details_box,
                "border": t["secondary"],
                "bg": t["background"],
                "title": title_with_key(DETAILS),
                "pad": [0, 1, 0, 1],
                "spans": SP.spans(detail),
            },
        }

    def _entry_words(self) -> str:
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

    # ------------------------------------------------------------------ events
    def show(self, entry: int) -> None:
        """Show `entry` (clamped to the opening and the last entry)."""
        self.entry = max(0, min(self.data.count, entry))

    def resize(self, cols: int, rows: int) -> None:
        """Lay the screen out for `cols` x `rows` cells (at least MIN_SIZE)."""
        self.size = (max(MIN_SIZE[0], int(cols)), max(MIN_SIZE[1], int(rows)))

    def handle(self, event: dict) -> dict:
        """Answer a client event: a whole view after a resize, a patch after a key or a click.

        `{"type": "key", "key": "left" | "right" | "home" | "end"}` steps through the log (another key changes
        nothing); `{"type": "resize", "cols", "rows"}` lays the screen out again; `{"type": "click", "pane", "cell"}`
        changes nothing in a replay. Anything else is an `error`.
        """
        kind = event.get("type")
        if kind == "resize":
            self.resize(event.get("cols", DEFAULT_SIZE[0]), event.get("rows", DEFAULT_SIZE[1]))
            return self.send(self.view())
        if kind == "key":
            key = event.get("key")
            if key in STEPS:
                self.show(self.entry + STEPS[key])
            elif key == "home":
                self.show(0)
            elif key == "end":
                self.show(self.data.count)
            return self.patch()
        if kind == "click":
            return self.patch()
        return {"type": "error", "message": f"unknown message {kind!r}"}

    def send(self, view: dict) -> dict:
        """`view`, remembered as the one the client holds."""
        self.last = view
        return view

    def patch(self) -> dict:
        """The patch from the view last sent to the one now (the whole view when none was sent)."""
        new = self.view()
        old, self.last = self.last, new
        if old is None or old["size"] != new["size"]:
            return new
        return diff(old, new)


def diff(old: dict, new: dict) -> dict:
    """A patch from view `old` to view `new`: the panes that changed and, for the map, the cells that changed.

    The map pane goes whole when anything but its cells changed (its place, its window, its title, its foot);
    otherwise only its changed cells go, as `[x, y, glyph, fg, bg, flags]` (x, y in the window's cells).
    """
    panes = {k: v for k, v in new["panes"].items() if k != "map" and old["panes"].get(k) != v}
    cells: list[list] = []
    om, nm = old["panes"]["map"], new["panes"]["map"]
    if {k: v for k, v in om.items() if k != "cells"} != {k: v for k, v in nm.items() if k != "cells"} or len(
        om["cells"]
    ) != len(nm["cells"]):
        panes["map"] = nm
    else:
        for y, (a, b) in enumerate(zip(om["cells"], nm["cells"], strict=True)):
            if len(a) != len(b):
                panes["map"] = nm
                cells = []
                break
            cells += [[x, y, *cb] for x, (ca, cb) in enumerate(zip(a, b, strict=True)) if ca != cb]
    return {"type": "patch", "entry": new["entry"], "count": new["count"], "panes": panes, "cells": cells}
