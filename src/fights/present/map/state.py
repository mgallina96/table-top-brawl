"""What a presenter and its map share, as plain Python: `MapState`, one implementation for every host.

`MapState` holds what is the presenter's (the grid, the shading, the level shown, the motion and the held callouts) and
what it asks the browser for (`look()`: a cell to show; a cursor it placed). The window, the zoom, following and the
cursor's steps are the browser's (web/client/src/view.ts), which tells the state where the cursor is (`cursor_told()`).
Its answers are events (`fights.present.events`: `MapPicked`, `MapCleared`, `FighterClicked`, `ZoneMarked`,
`CellHovered`, `MotionDone`) given to `emit` (by default kept in `outbox` for the host to hand to the presenter). What
it needs from its host comes through hooks: `redraw()`, `notice(text, severity)` (a toast), `set_timer(seconds, kind)`
(a handle with `stop()`; the host calls `on_timer(kind)` when it is due). The owner's data (`actor`, `fighters`, `home`)
is set on the state before its view is built.

A presenter keeps one per map (`Presenter.add_map()`), the host hands it the mouse events and timers, and the router
sends a focused map its keys first (`fights.present.behave.map_key()`).
"""

from __future__ import annotations

from contextlib import contextmanager
from itertools import count
from typing import TYPE_CHECKING

from fights.engine import resolve as R
from fights.present import events as EV
from fights.present import keys as KY
from fights.present.map import draw as MD

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Iterator, Sequence

WARNING, INFO = "warning", "information"  # a notice's severity, as Textual names them
MOTION, FRAME, HOLD = "motion", "frame", "hold"  # the timers a map asks for: the whole motion, one frame, the hold
FOG = "fog"  # ... and the fog's clock
FOG_STEP = 0.4  # how far the fog drifts (cells of the noise) at each tick ...
FOG_TICK_S = 1.0  # ... every this many seconds, while a map with fog shows (whatever the OS says of reduced motion)
MOTION_SLACK = 3.0  # seconds a host-paced motion waits past its frames' total for the client's `played` (a silent tab)
FALL_SLACK = 6.0  # ... and this much more when the client waits for a body to stop falling (map-3d-ragdoll)
TURN, FOLLOW, SHOW, LEVEL = "turn", "follow", "show", "level"  # MapState.look()'s kinds
# the actions of a map's keys the browser does (view.ts), nothing of them the presenter's
VIEW_ACTIONS = frozenset(("step", "pan", "page", "recentre", "jump", "fit", "zoom", "level"))

_asked = count(1)  # numbers every look and every cursor placed, one count for all maps: a new map never repeats one

# the map's keys: the keys screen's Map group and the manual's key reference read them; the arrows first, then the
# letters (the keys screen shows one row in this order)
MAP_BINDINGS: tuple[KY.Binding, ...] = (
    *(
        KY.Binding(keys[i], f"step({dx},{dy})", "Move the cursor", show=False)
        for i in (0, 1)
        for keys, dx, dy in (
            (("left", "h"), -1, 0),
            (("right", "l"), 1, 0),
            (("up", "k"), 0, -1),
            (("down", "j"), 0, 1),
        )
    ),
    *(
        KY.Binding(keys[i], f"pan({dx},{dy})", "Pan the window", show=False)
        for i in (0, 1)
        for keys, dx, dy in (
            (("shift+left", "H"), -MD.PAN, 0),
            (("shift+right", "L"), MD.PAN, 0),
            (("shift+up", "K"), 0, -MD.PAN),
            (("shift+down", "J"), 0, MD.PAN),
        )
    ),
    KY.Binding("pageup", "page(-1)", "Page up", show=False),
    KY.Binding("pagedown", "page(1)", "Page down", show=False),
    KY.Binding("enter", "pick", "Go there"),
    KY.Binding("escape", "clear", "Stay"),
    KY.Binding("c", "recentre", "Recentre"),
    KY.Binding("left_square_bracket", "jump(-1)", "Previous fighter", show=False),
    KY.Binding("right_square_bracket", "jump(1)", "Next fighter", show=False),
    KY.Binding("less_than_sign", "level(-1)", "Previous level (the tab on the left)", show=False),
    KY.Binding("greater_than_sign", "level(1)", "Next level (the tab on the right)", show=False),
)


def view_keys(bindings: Sequence[KY.Binding] = (), own: Sequence[KY.Binding] = MAP_BINDINGS) -> dict[str, str]:
    """{key: action}: the keys a focused map's browser answers itself (VIEW_ACTIONS), the owner's `bindings` first.

    `own`: the map's own keys (MapState.keys).
    """
    out: dict[str, str] = {}
    taken: set[str] = set()
    for rows, prefix in ((bindings, KY.MAP_ACTION), (own, "")):
        for b in rows:
            action = b.action.removeprefix(prefix) if b.action.startswith(prefix) else ""
            if action and KY.parse_action(action)[0] in VIEW_ACTIONS:
                out.update({k: action for k in b.keys if k not in taken})
            taken.update(b.keys)
    return out


class MapState:
    """A map with a cursor, the browser's window on it apart.

    Its owner sets `grid`, `shade` (the cells the cursor may go to), `home` (where the cursor goes on focus), `actor`
    (where `c` recentres; None: the cursor) and `fighters` (the cells `[` and `]` go through, in initiative order). On a
    map with levels the browser shows one and holds them all: `level` is the one it was last asked for or said it shows
    (`at_level()` turns it for a drawing), `whole` whether every level is drawn (`staged`: a host that sends the one
    shown first, then the others). `keep_cursor`: the cursor stays where it
    was on blur (the editor's maps); `drags`: a press on one cell and its release on another mark a zone (both
    corners). `whole_motion`: a motion runs on one timer for its total (a host that plays the frames itself, the web's
    client) instead of a timer per frame. `host_paced`: the host's client reports the motion's end (`motion_played()`),
    and the timer is only a fallback, MOTION_SLACK past the frames' total.
    """

    def __init__(self, target: str = "map") -> None:
        """A map with no grid or cursor yet, its hooks doing nothing (its events kept in `outbox`)."""
        self.id = target
        self.keys: tuple[KY.Binding, ...] = MAP_BINDINGS  # its own keys while focused (a fight's has fewer)
        self._grid: dict | None = None
        self._map_id = ""
        self._level = 0
        self.whole = True  # every level is drawn and sent; False: only the one shown yet
        self.staged = False  # the host sends a new map's shown level first (it turns `whole` on for the rest)
        self.shade: set = set()
        self._cursor: tuple | None = None
        self.placed = 0  # the number of the last cursor put here (the browser's own steps don't count)
        self.asked: tuple | None = None  # look()'s last: (its number, x, y, kind)
        self.home: tuple | None = None  # where the cursor goes when the map gets the focus
        self.actor: tuple | None = None  # where `c` recentres (None: the cursor)
        self.fighters: list = []  # the cells `[` / `]` go through, in initiative order
        self.hover: tuple | None = None  # the cell under the mouse
        self.playing = False  # an Animation is running (play()); `frame_now` is the Frame to draw
        self.frame_now: MD.Frame | None = None
        self.anim: list = []
        self.anim_i, self.anim_speed = 0, 1.0  # the frame playing; the speed it was built at (MD.Animation.speed)
        self.anim_focus: tuple = ()  # what the camera keeps in view at each frame (MD.Animation.focus)
        self.falling = False  # the host's client waits, past the last frame, for a body that falls
        self.anim_timer: object | None = None
        self.anim_done: Callable[[], None] | None = None
        self.motion = 0  # how many motions were started (a host sees a new one by it)
        self.drawn_frames: tuple | None = None  # (key, its frames drawn): fights.present.map.view keeps them
        self.drawn: tuple | None = None  # (key, the map's text, its layers): map_component()'s last drawing
        self.held: tuple = ()  # callouts (callout_specs() entries) held over the real state after a turn
        self.hold_timer: object | None = None
        self.fog_phase = 0.0  # how far the fog has drifted (map_text(fog_phase=))
        self.fog_timer: object | None = None  # the fog's clock, while it runs (fog_clock())
        self.keep_cursor = False
        self.drags = False
        self.anchor: tuple | None = None  # where a shape or a zone being drawn starts (dropped on a level change)
        self.pressed: tuple | None = None  # the cell the mouse went down on, while a drag marks a zone
        self.dragged = False  # a drag was just applied: the click after its release is swallowed
        # whole_motion: one timer for a motion; host_paced: the client ends it (motion_played()), the timer a fallback
        self.whole_motion = self.host_paced = False
        self.outbox: list[EV.Event] = []
        self.emit: Callable[[EV.Event], None] = self.outbox.append
        self.redraw: Callable[[], None] = lambda: None
        self.notice: Callable[[str, str], None] = lambda _text, _severity: None
        self.set_timer: Callable[[float, str], object] | None = None

    # ------------------------------------------------------------------ what the browser is asked for

    @property
    def grid(self) -> dict | None:
        """The map (None: none yet)."""
        return self._grid

    @grid.setter
    def grid(self, grid: dict | None) -> None:
        self._grid = grid
        if grid is None or self._level >= grid.get("levels", 1):
            self._level = 0

    @property
    def map_id(self) -> str:
        """Which map it is: the browser starts its view afresh on a new one, and so does the level shown."""
        return self._map_id

    @map_id.setter
    def map_id(self, name: str) -> None:
        if name != self._map_id:
            self._map_id, self._level, self.whole = name, 0, not self.staged

    @property
    def cursor(self) -> tuple | None:
        """The cursor's cell (None: none drawn), the last the browser told or the owner placed."""
        return self._cursor

    @cursor.setter
    def cursor(self, cell: tuple | None) -> None:
        if cell != self._cursor:
            self.placed = next(_asked)
        self._cursor = cell

    def cursor_told(self, cell: Sequence[int] | None, level: int | None = None) -> bool:
        """The browser's cursor is on `cell`; a cell it can't take is dropped (False) and ours sent back.

        `level`: the level it shows, told when it changed (a shape or a zone begun on the one left is dropped); with
        no `cell` nothing there takes the cursor.
        """
        if level is not None and level != self._level and 0 <= level < (self.grid or {}).get("levels", 1):
            self._level, self.anchor = level, None
        if cell is None:
            self._cursor = None
            return True
        cell = tuple(cell)
        if cell not in self.shade:
            self.placed = next(_asked)
            return False
        self._cursor = cell
        return True

    def look(self, cell: Sequence[int] | None, kind: str = TURN) -> None:
        """Ask the browser to show `cell`, once: TURN centres it, FOLLOW only while it follows, SHOW scrolls the least.

        Each shows the cell's level too, and LEVEL nothing else (the window stays). For FOLLOW the browser tells the
        level it went to (cursor_told()), as only it knows whether it follows.
        """
        if self.grid is None or cell is None:
            return
        self.asked = (next(_asked), int(cell[0]), int(cell[1]), kind)
        if kind != FOLLOW:
            self.show_level(self.level_of(cell))

    # ------------------------------------------------------------------ the host's side

    def take(self) -> list[EV.Event]:
        """The events kept since the last call (and none kept after)."""
        out, self.outbox[:] = list(self.outbox), []
        return out

    def timer(self, seconds: float, kind: str) -> object | None:
        """A timer of `kind` in `seconds` through the host's hook (None: the host has no clock)."""
        return None if self.set_timer is None else self.set_timer(max(seconds, MD.FRAME_MIN), kind)

    def on_timer(self, kind: str) -> None:
        """The host's timer of `kind` fell due."""
        if kind == FRAME:
            self.next_frame()
        elif kind == MOTION:
            self.anim_timer = None
            self.finish_motion()
        elif kind == HOLD:
            self.hold_timer = None
            self.clear_callouts()
        elif kind == FOG:
            self.fog_timer = None
            self.fog_phase = round(self.fog_phase + FOG_STEP, 6)
            self.redraw()  # the owner's drawing runs fog_clock() again while the fog still shows

    def fog_clock(self, *, on: bool) -> None:
        """Run the fog's clock while `on` (a map with fog showing: one tick of FOG_STEP every FOG_TICK_S), else stop it.

        The owner calls it each time it draws the map; a tick redraws, so the clock goes on while the fog shows.
        """
        if on and self.fog_timer is None:
            self.fog_timer = self.timer(FOG_TICK_S, FOG)
        elif not on and self.fog_timer is not None:
            self.stop(self.fog_timer)
            self.fog_timer = None

    @staticmethod
    def stop(handle: object | None) -> None:
        """Stop a timer handle (one with `stop()`)."""
        if handle is not None:
            handle.stop()  # type: ignore[attr-defined]

    # ------------------------------------------------------------------ levels

    @property
    def level(self) -> int | None:
        """The level the browser was last asked for or said it shows (None on a map without levels)."""
        return self._level if self.grid is not None and R.leveled(self.grid) else None

    @property
    def shown(self) -> MD.Viewport | None:
        """The cells drawn: the whole map, or the whole of the level shown (None without a map)."""
        return None if self.grid is None else MD.Viewport.whole(self.grid, self._level)

    @property
    def levels(self) -> list[int]:
        """The levels to draw now, in level_order(): every one, or the one shown while the rest waits (`whole`)."""
        if self.grid is None:
            return []
        return MD.level_order(self.grid) if self.whole else [self._level]

    @contextmanager
    def at_level(self, z: int) -> Iterator[None]:
        """`level` and `shown` are level `z`'s inside (each level is drawn by the same code)."""
        was, self._level = self._level, z
        try:
            yield
        finally:
            self._level = was

    def level_of(self, cell: Sequence[int]) -> int:
        """The level of `cell` (0 on a map without levels)."""
        return R.level_of(cell, self.grid) if self.grid is not None and R.leveled(self.grid) else 0

    def show_level(self, z: int) -> bool:
        """Show level `z`: the cursor to the shaded cell of that level nearest it (None: none). True when it changed.

        A shape or a zone begun on the level left is dropped (`anchor`).
        """
        if self.grid is None:
            return False
        z = max(0, min(z, self.grid.get("levels", 1) - 1))
        if z == self._level:
            return False
        self._level = z
        if self.cursor is not None and self.level_of(self.cursor) != z:
            x, y = self.cursor[0], self.cursor[1] + (z - self.level_of(self.cursor)) * (self.grid["h"] + 1)
            band = MD.level_rows(self.grid, z)
            here = [c for c in self.shade if c[1] in band]
            self.cursor = min(here, key=lambda c: (max(abs(c[0] - x), abs(c[1] - y)), c[1], c[0]), default=None)
        self.anchor = None
        return True

    # ------------------------------------------------------------------ callouts and motion

    def shown_callouts(self) -> tuple:
        """The callouts to draw now: the playing frame's, else the ones held after the turn."""
        if self.playing and self.frame_now is not None:
            return self.frame_now.calls
        return self.held

    def hold_callouts(self, specs: Iterable[tuple], seconds: float | None = None) -> None:
        """Show `specs` over the real state for `seconds` (CALLOUT_HOLD), then clear them.

        Show `specs` over the real state for `seconds` (CALLOUT_HOLD), then clear them (a newer hold replaces them,
        clear_callouts() ends them at once).
        """
        self.stop_hold()
        self.held = tuple(specs)
        if self.held:
            self.hold_timer = self.timer(MD.CALLOUT_HOLD if seconds is None else seconds, HOLD)
        self.redraw()

    def stop_hold(self) -> None:
        """Stop the timer that clears the held callouts, if one runs."""
        self.stop(self.hold_timer)
        self.hold_timer = None

    def clear_callouts(self) -> bool:
        """Drop the held callouts (the map redrawn). False when none were held."""
        self.stop_hold()
        if not self.held:
            return False
        self.held = ()
        self.redraw()
        return True

    @property
    def duration(self) -> float:
        """The running animation's total time in seconds (0 when none runs)."""
        return sum(max(f.duration, MD.FRAME_MIN) for f in self.anim)

    def play(self, anim: list[MD.Frame], done: Callable[[], None] | None = None) -> None:
        """Run `anim`'s frames, then the real state, `done()` and MotionDone.

        Run `anim`'s frames on a timer, redrawing (redraw(), which draws `frame_now`) at each, then the real state,
        `done()` and MotionDone; with `whole_motion`, one timer for the whole (the host plays the frames). One already
        running is finished first (its `done()` called); held callouts are dropped.
        """
        self.finish_motion()
        self.stop_hold()
        self.held = ()
        if not anim:
            if done is not None:
                done()
            self.emit(EV.MotionDone(self.id))
            return
        self.anim, self.anim_i, self.anim_done, self.playing = list(anim), -1, done, True
        self.anim_speed = float(getattr(anim, "speed", 1.0))  # build_animation()'s speed (a host's own effects)
        self.anim_focus, self.falling = tuple(getattr(anim, "focus", ())), False
        self.motion += 1
        if self.whole_motion:
            self.anim_timer = self.timer(self.motion_time, MOTION)
            self.redraw()
            return
        self.next_frame()

    def clock_from_now(self) -> None:
        """With `whole_motion`, the running motion's timer started again for its whole (web-shot-lines).

        The host calls it once it has drawn the frames to send: drawing a long motion takes a while, and a clock
        started at play() ended the motion while the client was still playing it (a long shot cut short).
        """
        if not (self.playing and self.whole_motion):
            return
        self.stop(self.anim_timer)
        self.anim_timer = self.timer(self.motion_time, MOTION)

    @property
    def motion_time(self) -> float:
        """How long the whole-motion timer runs: the frames' total, plus MOTION_SLACK when the client ends it.

        FALL_SLACK more when it waits for a body to stop falling first (`falling`).
        """
        slack = MOTION_SLACK + (FALL_SLACK if self.falling else 0.0)
        return self.duration + (slack if self.host_paced else 0.0)

    def motion_played(self, motion: int) -> bool:
        """The client reports motion number `motion` played to its end: finish it if it is the one playing.

        A stale report (a motion a key already finished, an older one) does nothing. False: nothing finished.
        """
        if not self.playing or motion != self.motion:
            return False
        return self.finish_motion()

    def next_frame(self) -> None:
        """The animation's timer: draw the next frame, or finish after the last one."""
        self.anim_timer = None
        if not self.playing:
            return
        self.anim_i += 1
        if self.anim_i >= len(self.anim):
            self.finish_motion()
            return
        self.frame_now = self.anim[self.anim_i]
        self.redraw()
        self.anim_timer = self.timer(self.frame_now.duration, FRAME)

    def finish_motion(self) -> bool:
        """Stop a running animation at once: the real state drawn, then its `done()` and MotionDone. False: none ran."""
        if not self.playing:
            return False
        self.stop(self.anim_timer)
        self.anim_timer = None
        self.playing, self.frame_now, self.anim = False, None, []
        done, self.anim_done = self.anim_done, None
        self.redraw()
        if done is not None:
            done()
        self.emit(EV.MotionDone(self.id))
        return True

    # ------------------------------------------------------------------ focus

    def focus(self) -> None:
        """The map gets the focus: the cursor on a shaded cell (the home one first)."""
        if self.cursor not in self.shade:
            self.cursor = self.focus_cell()
        self.redraw()

    def focus_cell(self) -> tuple | None:
        """Where the cursor goes on focus: the home cell, else the first shaded cell, on the level shown if it has one.

        On a map with levels the level shown wins (a level picked from outside the map, e.g. the editor's level bar,
        must not be left for the ground's home cell).
        """
        cells = self.shade
        if self.level is not None:
            band = MD.level_rows(self.grid, self._level)
            cells = [c for c in self.shade if c[1] in band] or self.shade
        return self.home if self.home in cells else next(iter(sorted(cells)), None)

    def blur(self) -> None:
        """The map loses the focus: no cursor (unless `keep_cursor`); not redrawn."""
        if not self.keep_cursor:
            self.cursor = None

    # ------------------------------------------------------------------ keys

    def pick(self) -> None:
        """Enter: MapPicked for the cursor's shaded cell."""
        if self.cursor in self.shade:
            self.emit(EV.MapPicked(self.id, self.cursor))

    def clear(self) -> None:
        """Esc: MapCleared."""
        self.emit(EV.MapCleared(self.id))

    def act(self, action: str) -> None:
        """Run a binding's action (`pick`, `clear`, ...) on the state; one of VIEW_ACTIONS is the browser's."""
        name, args = KY.parse_action(action)
        if name not in VIEW_ACTIONS:
            {"pick": self.pick, "clear": self.clear}[name](*args)

    # ------------------------------------------------------------------ the mouse

    def hover_at(self, cell: tuple | None) -> bool:
        """The mouse is over `cell` (None: off the map): CellHovered when it changed; whether it did."""
        if cell == self.hover:
            return False
        self.hover = cell
        self.emit(EV.CellHovered(self.id, cell))
        return True

    def click(self, cell: tuple | None) -> None:
        """A click on `cell`: MapPicked on a shaded cell (the cursor there), else FighterClicked."""
        if cell is None:
            return
        if cell in self.shade:
            self.cursor = cell
            self.emit(EV.MapPicked(self.id, cell))
        else:
            self.emit(EV.FighterClicked(self.id, cell))

    def press(self, cell: tuple | None) -> None:
        """The mouse down on `cell`: the first corner of a zone, kept until the release, while `drags`."""
        self.dragged = False
        self.pressed = cell if self.drags else None

    def release(self, cell: tuple | None) -> bool:
        """The release on `cell`: on another cell than the one pressed, ZoneMarked with both corners; True then.

        A corner Enter took before the drag is dropped (`anchor`): the drag gives both. The click that follows is
        swallowed (`swallow()`).
        """
        start, self.pressed = self.pressed, None
        if start is None or cell is None or cell == start:
            return False
        self.dragged = True
        self.anchor = None
        self.emit(EV.ZoneMarked(self.id, start, cell))
        return True

    def swallow(self) -> bool:
        """The click after a drag's release: True (and forgotten) when a drag was just applied."""
        if self.dragged:
            self.dragged = False
            return True
        return False
