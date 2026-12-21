"""The map widget's state and keys as plain Python: `MapState`, one implementation for every host.

`MapState` holds what the TUI's MapView held (the grid, the window, the shading, the cursor, the overview,
the levels, the hover, the motion and the held callouts) and does each of its actions (`step()`, `pan()`, `page()`,
`recentre()`, `jump()`, `level_step()`, `z()`, `pick()`, `clear()`, `focus()`, `blur()`, the mouse's `click()`,
`wheel()`, `hover()`, `press()` / `release()`, the motion's `play()` / `finish_motion()`, the callouts'
`hold_callouts()` / `clear_callouts()`). Its answers are events (`fights.present.events`: `MapPicked`, `MapCleared`,
`FighterClicked`, `ZoneMarked`, `CellHovered`, `MotionDone`) given to `emit` (by default kept in `outbox` for the
host to hand to the presenter). What it needs from its host comes through hooks: `redraw()`, `notice(text,
severity)` (a toast), `set_timer(seconds, kind)` (a handle with `stop()`; the host calls `on_timer(kind)` when it is
due). The owner's data the widget asked for through callbacks (`actor_cell()`, `fighter_cells()`) is set on the state
before an action needs it: `actor`, `fighters`.

A presenter keeps one per map (`Presenter.add_map()`), the host hands it the mouse events and timers, and the router
sends a focused map its keys first (`fights.present.behave.map_key()`).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

from fights.engine import resolve as R
from fights.present import events as EV
from fights.present import keys as KY
from fights.present.map import draw as MD

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Sequence

    from rich.text import Text

WARNING, INFO = "warning", "information"  # a notice's severity, as Textual names them
MOTION, FRAME, HOLD = "motion", "frame", "hold"  # the timers a map asks for: the whole motion, one frame, the hold
FOG = "fog"  # ... and the fog's clock
FOG_STEP = 0.4  # how far the fog drifts (cells of the noise) at each tick ...
FOG_TICK_S = 1.0  # ... every this many seconds, while a map with fog shows (whatever the OS says of reduced motion)
MOTION_SLACK = 3.0  # seconds a host-paced motion waits past its frames' total for the client's `played` (a silent tab)
ZOOMS = (0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 3.0)  # a zoomable map's zooms (ctrl+plus / minus on the web), 1 the terminal's

# the map's keys: the keys screen's Map group and the manual's key reference read them; the arrows first, then the
# letters (the keys screen shows one row in this order)
MAP_BINDINGS: tuple[KY.Binding, ...] = (
    *(
        KY.Binding(keys[i], f"step({dx},{dy})", "Move the cursor (overview: move the window)", show=False)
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
    KY.Binding("z", "z", "Overview"),
)


class MapState:
    """The map with a cursor, seen through a window (`window`, a Viewport; None = the whole map).

    Its owner sets `grid`, `shade` (the cells the cursor may go to), `home` (where the cursor goes on focus),
    `actor` (where `c` recentres; None: the cursor) and `fighters` (the cells `[` and `]` go through, in initiative
    order). The state moves the window itself: the cursor keeps it around it (Viewport.reveal()), H J K L /
    shift+arrows pan, PgUp/PgDn page, the wheel scrolls, and any of those (and the jumps) turn `follow` off; `c` turns
    it on. In the overview (`overview`) the arrows move `ov_cursor`, Enter or a click centre the detail view there,
    `z` or Esc come back. On a map with levels the window shows one level (`level`): `<` / `>` go up / down (following
    off), and centring on a cell goes to its level. `keep_cursor`: the cursor stays where it was on blur (the
    editor's maps); `drags`: a press on one cell and its release on another mark a zone (both corners).
    `whole_motion`: a motion runs on one timer for its total (a host that plays the frames itself, the web's client)
    instead of a timer per frame. `host_paced`: the host's client reports the motion's end (`motion_played()`), and
    the timer is only a fallback, MOTION_SLACK past the frames' total.
    """

    def __init__(self, target: str = "map") -> None:
        """A map with no grid, window or cursor yet, its hooks doing nothing (its events kept in `outbox`)."""
        self.id = target
        self.grid: dict | None = None
        self.window: MD.Viewport | None = None
        self.budget: tuple | None = None  # (columns, rows) of text the overview may take
        self.frame: tuple | None = None  # (cols, rows) cells of a fixed pane (the fight screen); None: as big as needed
        self.pad: tuple = (0, 0)  # characters and lines before the map's first cell (a small map centred in the frame)
        self.ruler: tuple = (0, 0)  # characters and lines the rulers take before the first cell (ruled(); 0: none)
        self.shade: set = set()
        self.cursor: tuple | None = None
        self.home: tuple | None = None  # where the cursor goes when the map gets the focus
        self.actor: tuple | None = None  # where `c` recentres (None: the cursor)
        self.fighters: list = []  # the cells `[` / `]` go through, in initiative order
        self.follow = True  # the window centres on the actor at the start of AI turns too
        self.overview = False
        self.ov_cursor: tuple | None = None
        self.ov_saved: tuple | None = None  # the window's corner when the overview opened
        self.ov_scale = 1
        self.jumped: int | None = None  # the fighter `[` / `]` last went to (index in `fighters`)
        self.hover: tuple | None = None  # the cell under the mouse
        self.playing = False  # an Animation is running (play()); `frame_now` is the Frame to draw
        self.frame_now: MD.Frame | None = None
        self.anim: list = []
        self.anim_i, self.anim_speed = 0, 1.0  # the frame playing; the speed it was built at (MD.Animation.speed)
        self.anim_timer: object | None = None
        self.anim_done: Callable[[], None] | None = None
        self.motion = 0  # how many motions were started (a host sees a new one by it)
        self.drawn_frames: tuple | None = None  # (motion, its frames drawn): fights.present.map.view keeps them
        self.held: tuple = ()  # callouts (callout_specs() entries) held over the real state after a turn
        self.hold_timer: object | None = None
        self.fog_phase = 0.0  # how far the fog has drifted (map_text(fog_phase=))
        # web-map-3d: `floor`, the drawn window bare (map_text(bare=True)), while 3D shows (set with `scene` below)
        # web-map-3d: `scene`, the window drawn while the 3D view shows (the whole level shown: its camera looks at
        # `window`), None: `window` itself; `no3d`: the client can't draw the 3D view (no WebGL2), the flat map stays
        self.scene, self.no3d, self.floor = cast("MD.Viewport | None", None), False, cast("Text | None", None)
        self.fog_timer: object | None = None  # the fog's clock, while it runs (fog_clock())
        self.keep_cursor = False
        self.drags = False
        self.anchor: tuple | None = None  # where a shape or a zone being drawn starts (dropped on a level change)
        self.pressed: tuple | None = None  # the cell the mouse went down on, while a drag marks a zone
        self.dragged = False  # a drag was just applied: the click after its release is swallowed
        # whole_motion: one timer for a motion; host_paced: the client ends it (motion_played()), the timer a fallback
        self.whole_motion = self.host_paced = False
        self.zoom = 1.0  # how big a host that can scale draws the cells (ZOOMS; the owner fits the window to it)
        self.zoomable = False  # its owner fits the window to `zoom` (MapZoomed): ctrl+plus / minus zoom it
        self.fitted = False  # the zoom is the owner's fit of the whole map (or level) to the pane, kept on a resize
        self.outbox: list[EV.Event] = []
        self.emit: Callable[[EV.Event], None] = self.outbox.append
        self.redraw: Callable[[], None] = lambda: None
        self.notice: Callable[[str, str], None] = lambda _text, _severity: None
        self.set_timer: Callable[[float, str], object] | None = None
        self.on_z: Callable[[], None] | None = None  # `z`: the owner's instead of the overview (placement's zone)
        self.fitted = False  # the window is fitted to the map's content size (`fit_to()`, a `kit.Map` with `fit`)
        self.fit_size: tuple[int, int] | None = None  # the content size last fitted to (characters, lines)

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
        """The level shown (None on a map without levels)."""
        if self.grid is None or self.window is None or not R.leveled(self.grid):
            return None
        return self.window.level

    def show_level(self, z: int) -> bool:
        """Show level `z`: the cursor to the shaded cell of that level nearest it (None: none). True when it changed.

        A shape or a zone begun on the level left is dropped (`anchor`).
        """
        if self.window is None or not self.window.show_level(z):
            return False
        z = self.window.level
        if self.cursor is not None and self.window.level_of(self.cursor) != z:
            x, y = self.cursor[0], self.cursor[1] + (z - self.window.level_of(self.cursor)) * (self.grid["h"] + 1)
            band = MD.level_rows(self.grid, z)
            here = [c for c in self.shade if c[1] in band]
            self.cursor = min(here, key=lambda c: (max(abs(c[0] - x), abs(c[1] - y)), c[1], c[0]), default=None)
        self.anchor = None
        return True

    def level_step(self, step: int) -> None:
        """`<` / `>`: the tab on the left / right along level_order() (following off); one level says so."""
        if self.grid is None or self.window is None:
            return
        if not R.leveled(self.grid):
            self.notice("This map has one level", WARNING)
            return
        order = MD.level_order(self.grid)
        place = order.index(self.window.level) + step
        if not 0 <= place < len(order):
            here = R.level_name(self.window.level, self.grid)
            self.notice(f"No level {'above' if step > 0 else 'below'} {here}", INFO)
            return
        self.show_level(order[place])
        self.follow, self.overview = False, False
        self.redraw()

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
        """How long the whole-motion timer runs: the frames' total, plus MOTION_SLACK when the client ends it."""
        return self.duration + (MOTION_SLACK if self.host_paced else 0.0)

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

    @property
    def drawn(self) -> MD.Viewport | None:
        """The window the map's text is drawn through: the 3D view's whole level (`scene`), else `window`."""
        return self.scene if self.scene is not None else self.window

    @property
    def drawn_pad(self) -> tuple:
        """The padding before the drawn text's first cell: none in the 3D view's whole level, else `pad`."""
        return (0, 0) if self.scene is not None else self.pad

    @property
    def drawn_ruler(self) -> tuple:
        """The rulers before the drawn text's first cell: none in the 3D view's whole level, else `ruler`."""
        return (0, 0) if self.scene is not None else self.ruler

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

    def fit_to(self, width: int, height: int) -> None:
        """The window fitted to a content of `width` x `height` characters, the cursor kept in view (FittedMap.fit()).

        Kept for the next grid too (`refit()`); nothing before the map has a grid.
        """
        self.fit_size = (width, height)
        self.refit()

    def refit(self) -> None:
        """The window fitted again to the last content size (a new grid), the cursor kept in view."""
        if self.grid is None or self.fit_size is None or not self.fit_size[0] or not self.fit_size[1]:
            return
        if self.window is None:
            self.window = MD.Viewport()
        self.window.fit(self.grid, max(1, self.fit_size[0] // 2), max(1, self.fit_size[1]))
        self.reveal(self.cursor)

    # ------------------------------------------------------------------ focus

    def reveal(self, cell: Sequence[int] | None) -> None:
        """Scroll the window so `cell` shows with a margin (None: nothing)."""
        if self.window is not None and cell is not None:
            self.window.reveal(cell)

    def focus(self) -> None:
        """The map gets the focus: the cursor on a shaded cell (the home one first), the window around it."""
        if self.cursor not in self.shade:
            self.cursor = self.focus_cell()
        self.reveal(self.cursor)
        self.redraw()

    def focus_cell(self) -> tuple | None:
        """Where the cursor goes on focus: the home cell, else the first shaded cell, on the level shown if it has one.

        On a map with levels the level shown wins (a level picked from outside the map, e.g. the editor's level bar,
        must not be left for the ground's home cell).
        """
        cells = self.shade
        if self.window is not None and self.grid is not None and R.leveled(self.grid):
            band = MD.level_rows(self.grid, self.window.level)
            cells = [c for c in self.shade if c[1] in band] or self.shade
        return self.home if self.home in cells else next(iter(sorted(cells)), None)

    def blur(self) -> None:
        """The map loses the focus: out of the overview, no cursor (unless `keep_cursor`); not redrawn."""
        if not self.keep_cursor:
            self.cursor = None
        self.overview = False

    # ------------------------------------------------------------------ keys

    def step(self, dx: int, dy: int) -> None:
        """Move the cursor to the next shaded cell that way (along the row or column); none: it stays.

        The window follows the cursor. In the overview: move the overview's cursor by one character.
        """
        if self.grid is None:
            return
        if self.overview:
            x, y = self.ov_cursor or (0, 0)
            s = self.ov_scale
            cw, ch = getattr(s, "cw", s), getattr(s, "ch", 2 * s)  # the cells one character stands for
            w, h = MD.ov_size(self.grid)
            self.ov_cursor = (max(0, min(w - 1, x + dx * cw)), max(0, min(h - 1, y + dy * ch)))
            cell = MD.ov_unspot(self.ov_cursor, self.grid)
            if self.window is not None and cell is not None:  # the window moves with it (Esc or z puts it back)
                self.window.centre_on(cell)
            self.redraw()
            return
        if self.cursor is None:
            return
        x, y = self.cursor
        for i in range(1, max(self.grid["w"], R.tall(self.grid))):  # a separator row (not a cell) stops it
            n = (x + dx * i, y + dy * i)
            if n not in self.grid["cells"]:
                break
            if n in self.shade:
                self.cursor = n
                break
        self.reveal(self.cursor)
        self.redraw()

    def pan(self, dx: int, dy: int) -> None:
        """H J K L / shift+arrows: pan the window (clamped to the map), following off."""
        if self.window is None:
            return
        self.window.pan(dx, dy)
        self.follow = False
        self.redraw()

    def page(self, direction: int) -> None:
        """PgUp / PgDn: pan the window a page up or down."""
        if self.window is not None:
            self.pan(0, direction * self.window.rows)

    def recentre(self) -> None:
        """c: the window back on the actor (the cursor when there is none), following them again."""
        cell = self.actor or self.cursor
        if self.window is not None and cell is not None:
            self.window.centre_on(cell)
        self.follow, self.overview = True, False
        self.redraw()

    def jump(self, step: int) -> None:
        """[ / ]: centre the previous / next fighter (initiative order, starting from the actor)."""
        cells = list(self.fighters)
        if not cells or self.window is None:
            return
        if self.jumped is None or self.jumped >= len(cells):
            here = self.actor
            self.jumped = cells.index(here) if here in cells else (-1 if step > 0 else 0)
        self.jumped = (self.jumped + step) % len(cells)
        self.window.centre_on(cells[self.jumped])
        self.follow, self.overview = False, False
        self.redraw()

    def z(self) -> None:
        """`z`: the owner's `on_z` when there is one, else into or out of the overview."""
        if self.on_z is not None:
            self.on_z()
            return
        self.toggle_overview()

    def toggle_overview(self) -> None:
        """Into the overview, or out of it (`z`, or an owner's key for it: the placers' `v`, `map.overview`)."""
        if self.overview:
            self.leave_overview()
            return
        self.overview = True
        self.ov_saved = None if self.window is None else (self.window.x0, self.window.y0, self.window.y_min)
        self.ov_cursor = MD.ov_spot(self.window.centre(), self.grid) if self.window is not None else (0, 0)
        self.redraw()

    def leave_overview(self) -> None:
        """`z` or Esc in the overview: back to the detail view, the window where it was before (its level too)."""
        self.overview = False
        if self.window is not None and self.ov_saved is not None:
            self.window.x0, self.window.y0, self.window.y_min = self.ov_saved
            self.window.clamp()
        self.redraw()

    def jump_to(self, cell: Sequence[int]) -> None:
        """Leave the overview with the detail view centred on `cell` (following off)."""
        if self.window is not None:
            self.window.centre_on(cell)
        self.overview, self.follow = False, False
        self.redraw()

    def pick(self) -> None:
        """Enter: MapPicked for the cursor's shaded cell; in the overview, centre the detail view there."""
        if self.overview:
            cell = MD.ov_unspot(self.ov_cursor or (0, 0), self.grid)
            if cell is not None:
                self.jump_to(cell)
            return
        if self.cursor in self.shade:
            self.emit(EV.MapPicked(self.id, self.cursor))

    def clear(self) -> None:
        """Esc: MapCleared; in the overview, back to the detail view."""
        if self.overview:
            self.leave_overview()
            return
        self.emit(EV.MapCleared(self.id))

    def act(self, action: str) -> None:
        """Run a binding's action (`step(1,0)`, `pick`, ...) on the state."""
        name, args = KY.parse_action(action)
        {
            "step": self.step,
            "pan": self.pan,
            "page": self.page,
            "pick": self.pick,
            "clear": self.clear,
            "recentre": self.recentre,
            "jump": self.jump,
            "level": self.level_step,
            "z": self.z,
            "overview": self.toggle_overview,
        }[name](*args)

    # ------------------------------------------------------------------ the mouse

    def cell_at(self, x: int, y: int) -> tuple | None:
        """The map cell at (x, y) of the map's content (characters, lines; borders left out), through the window.

        The padding and the rulers come off first; two characters a cell in the detail view; in the overview, the cell
        in the middle of the character's block (below the level names' line on a map with levels). None outside
        the map's cells.
        """
        if self.grid is None:
            return None
        if self.overview:  # a map with levels: their names take the first line
            leveled = R.leveled(self.grid)
            if y < leveled:
                return None
            cell = MD.ov_unspot(MD.overview_cell(self.ov_scale, x, y - leveled), self.grid)
        elif self.drawn is not None:
            win, (px, py), (rx, ry) = self.drawn, self.drawn_pad, self.drawn_ruler
            x, y = x - px - rx, y - py - ry
            if x < 0 or y < 0 or x // 2 >= win.cols or y >= win.rows:
                return None  # the padding round a centred map, or under it
            cell = win.to_cell(x // 2, y)
        else:
            cell = (x // 2, y)
        return cell if cell in self.grid["cells"] else None

    def hover_at(self, cell: tuple | None) -> bool:
        """The mouse is over `cell` (None: off the map): CellHovered when it changed; whether it did."""
        if cell == self.hover:
            return False
        self.hover = cell
        self.emit(EV.CellHovered(self.id, cell))
        return True

    def click(self, cell: tuple | None) -> None:
        """A click on `cell`: MapPicked on a shaded cell (the cursor there), else FighterClicked; overview: go there."""
        if cell is None:
            return
        if self.overview:
            self.jump_to(cell)
            return
        if cell in self.shade:
            self.cursor = cell
            self.emit(EV.MapPicked(self.id, cell))
        else:
            self.emit(EV.FighterClicked(self.id, cell))

    def wheel(self, step: int, *, shift: bool = False) -> None:
        """The wheel: pan the window `step` rows (shift: columns), following off."""
        if self.window is None:
            return
        if shift:
            self.window.pan(step, 0)
        else:
            self.window.pan(0, step)
        self.follow = False
        self.redraw()

    def drag(self, dx: int, dy: int) -> None:
        """A middle-button drag: the window moved `dx` columns and `dy` rows (clamped to the map), following off."""
        if not self.overview:
            self.pan(dx, dy)

    def zoom_step(self, step: int) -> bool:
        """One ZOOMS step in (`step` 1) or out (-1) on a zoomable map, MapZoomed to its owner; False: none."""
        if not self.zoomable or self.overview:
            return False
        i = min(range(len(ZOOMS)), key=lambda k: abs(ZOOMS[k] - self.zoom))
        if self.fitted and (ZOOMS[i] - self.zoom) * step > 0:  # from a fit between two steps: the next one that way
            i -= 1 if step > 0 else -1
        j = max(0, min(len(ZOOMS) - 1, i + (1 if step > 0 else -1)))
        if j == i:
            return False
        self.zoom = ZOOMS[j]
        self.fitted = False
        self.emit(EV.MapZoomed(self.id, self.zoom))
        return True

    def press(self, cell: tuple | None) -> None:
        """The mouse down on `cell`: the first corner of a zone, kept until the release, while `drags`."""
        self.dragged = False
        self.pressed = cell if self.drags and not self.overview else None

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
