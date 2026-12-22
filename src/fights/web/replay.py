"""The replay viewer as a presenter program: a fight folder's log as the fight screen draws it, one entry at a time.

`ReplayData.load(folder)` reads the folder once (nothing is ever written): the log's opening, then the state after each
entry (session.apply_entry(), the engine's replay), the narrator's line of each played turn and the fight's settings
(who the AI plays). `ReplayProgram` is what the web host runs for a tab; its one presenter, `Replay`, holds the entry
shown and the side colours given out (as the fight screen gives them: the roster first, then the map, kept for the
session), and its view is the fight screen's panes as kit components with explicit sizes in cells (the layout engine
only places them): the header, the roster, the map (a `kit.Map` the client draws on its canvas), the turn panel's
border, the details, the log and the footer. `left` / `right` step one entry, `home` / `end` go to the opening and the
last one; `S` turns the side overlay on and off (side-overlay).

The map is interactive: `m` or a click focuses it, and its MapState then takes the map's keys (the cursor over the
actor's free move, the pans, `z` the overview, `<` / `>` the levels), the pane's subtitle says the cursor's cell
and what is there, hovering a cell shows its words as a tooltip; Esc gives the keys back. `right` onto a played turn
plays its animation (build_animation() from the state before the entry to the state after, the outcome re-resolved
from the recorded dice) and then holds its callouts, as the fight screen does with callouts on.

The layout is the fight screen's own arithmetic (screen_layout()), the roster is roster_text() (the roster's
function) and the map is map_text() for the window the layout gives: the same functions the fight screen calls, so
the two can't drift.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from rich.text import Text

from fights.engine import marks as M
from fights.engine import narration as N
from fights.engine import resolve as R
from fights.engine import session as S
from fights.engine import settings as SET
from fights.engine.state import Command, Defs, FightState
from fights.present import events as EV
from fights.present import keys as KY
from fights.present import kit as K
from fights.present.map import (
    MapState,
    Viewport,
    build_animation,
    callout_frames,
    callout_specs,
    describe_cell,
    fog_of,
    map_text,
    offscreen,
    offscreen_text,
    overview_text,
    palette_of,
    place_callouts,
    side_color,
)
from fights.present.map.layers import ground_layers, remember_sides
from fights.present.map.view import map_component
from fights.present.presenter import Presenter, Program
from fights.present.fight.keys import ACTIONS, DETAILS, LOG, MAP, SIDE
from fights.present.fight.layout import screen_layout
from fights.present.fight.roster import roster_text, side_words
from fights.present.fight.text import SUMMARY_STYLE, TELL_STYLE
from fights.present.keys import title_with_key
from fights.web import spans as SP

TITLE = "Brawl"  # the header's title, as the fight screen's
TILESET = "dark"  # v3 has one theme (the TUI's textual-dark, frozen) with the dark tileset
DEFAULT_SIZE = (160, 45)  # the size a session is laid out for before the client sends its own
MIN_SIZE = (40, 12)  # a smaller window is laid out at this size (the panes need room for their borders)
SETTINGS = "fight.settings"  # the fight screen's settings file in the folder (read for who the AI plays)
LOG_KEEP = 200  # the log pane keeps the last lines, as the fight screen's strip does
DETAIL_SHARE = 0.4  # the details' share of the work row when stacked under the turn panel (fight.py's DETAIL_STACKED)
TURN_TOP = 1  # the turn panel's first row holds the target selector: the action list's border starts under it
REPLAY_MAP_BINDINGS = (KY.Binding("z", "map.overview", "Overview"),)  # over the map's own (no zoom to see it whole)
MAP_ID = "mapcells"  # the map component's id (the pane's is MAP's, "map")


@dataclass
class ReplayData:
    """A fight folder read once: the states per entry, the narrator's lines, the settings (shared by every tab)."""

    folder: Path
    entries: list[dict]
    states: list[FightState]  # the opening, then the state after each entry
    lines: list[list[Text]]  # the log lines each entry adds (the narrator's line of a played turn)
    auto: frozenset[str] = frozenset()
    outcomes: list = field(default_factory=list)  # each entry's re-resolved outcome (None: not a played turn)

    @classmethod
    def load(cls, folder: str | Path) -> ReplayData:
        """Read the fight in `folder` (SystemExit "<folder>: no fight.commands" when there is no log)."""
        folder = Path(folder)
        path = folder / S.COMMANDS
        if not path.is_file():
            msg = f"{folder}: no {S.COMMANDS}"
            raise SystemExit(msg)
        head, entries = S.read_log(folder)
        grid = R.load_map(head["map"]) if head.get("map") and Path(head["map"]).is_file() else R.default_grid()
        sheets = {i: R.load(p) for i, p in head.get("sheets", {}).items()}
        state = S.state_from_record(head["opening"], Defs(sheets, R.library(), grid), S.COMMANDS)
        states, lines, outcomes = [state], [[]], [None]
        for e in entries:
            out = _outcome(state, e)
            outcomes.append(out)
            if e["op"] in {S.TELL_OP, S.SHELVED_OP} and not S.is_hidden(e):  # a narrated line, at its place in the log
                lines.append([Text(str(e.get("text", "")), style=TELL_STYLE)])
            else:
                lines.append([Text(f"[{N.summary(out)}]", style=SUMMARY_STYLE)] if out is not None else [])
            state = S.apply_entry(state, e)
            states.append(state)
        return cls(folder, entries, states, lines, _auto(folder), outcomes)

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


def _outcome(before: FightState, e: dict) -> object | None:
    """A played turn's outcome, re-resolved from its recorded dice (None: not an `act`, or it doesn't resolve).

    Its narrator's line is the log line the entry adds (a `say` entry goes to narration.txt, not here; a `tell`
    entry's recorded text is its own line).
    """
    return S.entry_outcome(before, e) if e["op"] == "act" else None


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
        KY.Binding("m", f"focus_panel({MAP_ID!r})", "Map", show=False),
        KY.Binding("S", "side_overlay", "Sides", tooltip="Every fighter's side, above everything", show=False),
    )

    def __init__(self, data: ReplayData, entry: int = -1, size: tuple[int, int] = DEFAULT_SIZE) -> None:
        """The replay of `data` at `entry` (-1: the last), laid out for `size` until the host says otherwise."""
        super().__init__()
        self.data = data
        self.entry = data.count if entry < 0 else entry
        self.size = size
        self.colors: dict = {}
        self.shown: tuple[tuple, dict] | None = None  # the last view's panes but the map, with the entry and size
        self.tooltip: str | None = None  # the hovered cell's words
        self.calls: list = []  # the callouts of the turn being animated (held once its motion is done)
        self.frame_shade: set = set()  # the shading the client shows when a motion starts (its frames keep it)
        self.map_at: tuple | None = None  # the entry and size the map's state was set for
        self.sides: dict[str, int] = {}  # web-lying-labels: {fighter id: the side they fell to}, while they lie
        self.side_overlay = False  # `S` (side-overlay): every fighter's side drawn above the map's layers
        self.add_map(MAP_ID, MapState())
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
        """The header's sub-title: the folder's name and the entry shown ("fight · entry 3 of 4"), "sides" with `S`."""
        sides = " · sides" if self.side_overlay else ""
        return f"{self.data.folder.name} · entry {self.entry} of {self.data.count}{sides}"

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

    def traps(self) -> dict:
        """The fight's traps at the entry shown, as the map's drawing sees them."""
        traps = self.state().traps
        return {"spent": traps.spent, "revealed": traps.revealed}

    def shade(self, chars: list, actor: dict | None) -> set:
        """The actor's free move (the cells the map's cursor may go to)."""
        state = self.state()
        if actor is None or not R.on_grid(actor):
            return set()
        return set(R.reachable(actor, chars, state.defs.grid, state.sides))

    def map_text(
        self, chars: list, actor: dict | None, win: Viewport | None = None, frame: object = None
    ) -> tuple[Text, Viewport]:
        """The state shown drawn in the window (the layout's, by default), the actor's free move shaded.

        With the map focused, its cursor; a motion's `frame`: that frame, without the shading, with its callouts. The
        state's ground marks and the map's fog (still: the viewer runs no fog clock), unless the client draws them.
        """
        state = self.state()
        grid = state.defs.grid
        win = self.window(actor) if win is None else win
        m = self.maps[MAP_ID]
        shade = self.frame_shade if frame is not None else self.shade(chars, actor)  # frames: the shading shown
        calls = frame.calls if frame is not None else m.held  # type: ignore[attr-defined]
        with R.seen_traps(self.traps()):
            text = map_text(
                grid,
                chars,
                sides=state.sides,
                colors=self.colors,
                actor=actor,
                auto=self.data.auto,
                shade=shade,
                cursor=m.cursor if self.focused == MAP_ID and frame is None else None,
                objects=state.ground,
                window=win,
                tileset=TILESET,
                frame=frame,  # type: ignore[arg-type]
                callouts=place_callouts(calls, grid, win) if calls else None,
                ground_marks=() if self.layers else state.marks,
                fog=None if self.layers else fog_of(grid),
                floor_flag=self.layers,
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
        parts = self.shown[1]
        chars, actor, sizes = parts["chars"], parts["actor"], parts["sizes"]
        column = K.Column(
            self._map(chars, actor, sizes, parts["right"]),
            parts["work"],
            id="right",
            style={"width": str(parts["right"]), "height": str(sizes["main"])},
        )
        body = K.Column(
            K.Row(parts["roster"], column, id="top", style={"height": str(sizes["main"])}), parts["log"], id="body"
        )
        return K.Root(K.Header(title=TITLE, sub_title=self.subtitle()), body, K.Footer())

    def build(self) -> dict:
        """The panes of the entry shown at the size but the map (built for each view: its state moves)."""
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
        return {
            "chars": chars,
            "actor": actor,
            "sizes": sizes,
            "right": right,
            "roster": roster,
            "work": self._work(sizes, right),
            "log": self._log(cols, sizes["log"]),
        }

    def sync_map(self, chars: list, actor: dict | None) -> MapState:
        """The map's state for the entry shown and the size: its window on the actor, the free move, the fighters.

        Set again only when the entry or the size changed (the window the map's keys moved is kept till then).
        """
        m = self.maps[MAP_ID]
        if self.map_at == (self.entry, self.size):
            return m
        self.map_at = (self.entry, self.size)
        grid = self.state().defs.grid
        cols, rows = self.layout()["window"]
        m.grid = grid
        m.window = self.window(actor)
        m.pad = (cols - m.window.cols, (rows - m.window.rows) // 2)  # a map smaller than the window, centred
        m.shade = self.shade(chars, actor)
        m.home = m.actor = R.position(actor) if actor is not None and R.on_grid(actor) else None
        by_id = {R.fid(c): c for c in chars}
        m.fighters = [R.position(by_id[i]) for i in self.order(chars) if i in by_id and R.on_grid(by_id[i])]
        m.jumped = None
        m.cursor = None
        if self.focused == MAP_ID:
            m.focus()
        return m

    def _map(self, chars: list, actor: dict | None, sizes: dict, width: int) -> K.Pane:
        """The map pane: its border, title and subtitle (the cursor's cell), the map, the off-screen line."""
        m = self.sync_map(chars, actor)
        cols, rows = sizes["window"]
        focused = self.focused == MAP_ID

        def detail(frame: object) -> Text:
            return self.map_text(chars, actor, m.window, frame)[0]

        def overview() -> tuple[Text, int]:
            state = self.state()
            return overview_text(
                state.defs.grid,
                chars,
                sides=state.sides,
                colors=self.colors,
                actor=actor,
                window=m.window,
                cursor=m.ov_cursor,
                cols=2 * cols,
                rows=rows,
                tileset=TILESET,
            )

        state = self.state()
        layers = (
            ground_layers(
                state.defs.grid,
                chars,
                state.marks,
                m.window,
                fog=fog_of(state.defs.grid),
                tileset=TILESET,
                anim=m.anim if m.playing else (),
                spills=state.spills,
                before=self.data.states[self.entry - 1].marks if self.entry else None,  # fresh: the step's marks
                round_no=M.round_of(state),
                sides=self.lying_sides(chars),
                look=(state.sides, self.colors, palette_of(TILESET)),
                side_overlay=self.side_overlay,
            )
            if self.layers
            else None
        )
        comp = map_component(
            m,
            detail,
            overview,
            focused=focused,
            tooltip=self.tooltip,
            style={"height": str(rows)},
            bindings=REPLAY_MAP_BINDINGS,
            layers=layers,
        )
        counts = offscreen(m.window, chars, self.state().sides, actor)
        foot = offscreen_text(counts, self.colors, 2 * cols) if counts else Text("")
        return K.Pane(
            title=title_with_key(MAP, title=self.state().defs.grid["name"]),
            body=(comp, K.Static(foot, id="mapfoot")),
            id="map",
            style=_pane(width, sizes["map"], "$primary", "0 1"),
            subtitle=self.map_subtitle(chars) if focused else "",
        )

    def map_subtitle(self, chars: list) -> str:
        """The map pane's subtitle while it is focused: the cursor's cell and what is there (the fight screen's)."""
        m = self.maps[MAP_ID]
        if m.overview:
            s = m.ov_scale
            return f"overview, 1 character = {getattr(s, 'cw', s)}x{getattr(s, 'ch', 2 * s)} cells" + (
                " (braille)" if getattr(s, "mode", "half") == "braille" else ""
            )
        if m.cursor is None:
            return ""
        sub = "go to " + R.fmt_cell(m.cursor)
        if what := self.describe(chars, m.cursor, short=True):
            sub += f" · {what}"
        return sub

    def describe(self, chars: list, cell: tuple, *, short: bool = False) -> str | None:
        """What a cell of the map is (describe_cell(), the fight screen's words)."""
        state = self.state()
        sides = state.sides
        with R.seen_traps(self.traps()):
            return describe_cell(
                state.defs.grid, cell, chars, state.ground, self.traps(), lambda c: side_words(c, sides), short=short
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
        """Show `entry` (clamped to the opening and the last entry).

        A jump past the next or the previous entry starts with no remembered sides (web-lying-labels: whoever lies
        there lies on the default side).
        """
        was, self.entry = self.entry, max(0, min(self.data.count, entry))
        if abs(self.entry - was) > 1:
            self.sides = {}

    def lying_sides(self, chars: list) -> dict[str, int]:
        """The side each lying fighter falls to at the entry shown (layers.remember_sides(), from the step's actor)."""
        n = self.entry
        actor = self.data.entries[n - 1].get("command", {}).get("actor") if n else None
        self.sides = remember_sides(self.sides, chars, lambda: self.data.states[n - 1].scene() if n else None, actor)
        return self.sides

    def resize(self, cols: int, rows: int) -> None:
        """Lay the screen out for `cols` x `rows` cells (at least MIN_SIZE)."""
        self.size = (max(MIN_SIZE[0], int(cols)), max(MIN_SIZE[1], int(rows)))

    def action_step(self, by: int) -> None:
        """← and →: one entry back or on; on onto a played turn plays its animation (then holds its callouts)."""
        was = self.entry
        self.show(self.entry + by)
        if by == 1 and self.entry == was + 1:
            self.animate()

    def animate(self) -> None:
        """The animation of the entry just stepped onto, when it played a turn (none otherwise)."""
        out = self.data.outcomes[self.entry] if self.entry < len(self.data.outcomes) else None
        if out is None:
            return
        before = self.data.states[self.entry - 1].scene()
        chars = self.state().scene()
        grid = self.state().defs.grid
        m = self.sync_map(chars, self.actor(chars))
        entry = self.data.entries[self.entry - 1]
        fire = (
            M.fire_areas(self.data.states[self.entry - 1], out, Command.from_record(entry["command"], grid))
            if self.layers
            else ()
        )
        spray = (
            M.spill_areas(self.data.states[self.entry - 1], out, Command.from_record(entry["command"], grid))
            if self.layers
            else ()
        )
        gore = M.bursts(self.data.states[self.entry - 1], out) if self.layers and SET.gore() else ()
        hits = (
            M.mark_hits(
                self.data.states[self.entry - 1], self.state(), out, Command.from_record(entry["command"], grid)
            )
            if self.layers
            else ()
        )
        anim = build_animation(
            out,
            before,
            chars,
            grid,
            tileset=TILESET,
            objects=self.state().ground,
            fire=fire,
            gore=gore,
            fly=self.layers,
            mark_hits=hits,
            spray=spray,
        )
        self.calls = self.turn_callouts(out, before, chars)
        self.entry -= 1  # the shading the entry before showed: the frames keep it, so each changes the movers only
        self.frame_shade = self.shade(before, self.actor(before))
        self.entry += 1
        self.calls = callout_frames(anim, self.calls, out.actor, out.target)  # a move after: shown before it
        m.play(anim)

    def turn_callouts(self, out: object, before: list, chars: list) -> list:
        """The callouts of the played turn shown, as the fight screen gives them.

        callout_specs(): the actor's and the target's cells as they ended, the hit in the actor's side colour.
        """
        entry = self.data.entries[self.entry - 1]
        actor_id = entry["command"]["actor"]
        actor = next((c for c in before if R.fid(c) == actor_id), None)
        if actor is None:
            return []

        def cell(fid: str | None) -> tuple | None:
            c = next((x for x in chars if R.fid(x) == fid), None)
            if c is None:
                return None
            return R.position(c) or (tuple(R.st(c)["died_at"]) if R.st(c).get("died_at") else None)

        try:
            action = R.find_action(actor, entry["command"]["action"])
        except KeyError, ValueError:
            action = None
        colour = side_color(actor, self.state().sides, self.colors, palette_of(TILESET))
        cells = {R.fid(c): cell(R.fid(c)) for c in chars}
        return callout_specs(out, cell(actor_id), cell(getattr(out, "target", None)), colour, action, cells=cells)  # type: ignore[arg-type]

    def on_map(self, event: EV.MapEvent) -> None:
        """The map's events: a hovered cell's words, Esc giving the keys back, the held callouts after a motion."""
        m = self.maps[MAP_ID]
        if isinstance(event, EV.CellHovered):
            chars = self.state().scene()
            self.tooltip = None if event.cell is None else self.describe(chars, event.cell)
        elif isinstance(event, EV.MapCleared):
            self.focused = None  # Esc: the keys back to the viewer (← and → step again)
        elif isinstance(event, EV.MotionDone) and self.calls:
            calls, self.calls = self.calls, []
            m.hold_callouts(calls)

    def action_side_overlay(self) -> None:
        """S: the side overlay on or off (side-overlay; no pick happens here, so the key alone decides)."""
        self.side_overlay = not self.side_overlay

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

    def __init__(self, data: ReplayData) -> None:
        """The program replaying `data`."""
        self.data = data

    def first(self) -> Replay:
        """The replay at the last entry."""
        return Replay(self.data)
