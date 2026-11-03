"""The map pane's widget (MapView), a Textual shell over the map's state; the map's drawing re-exported.

The drawing (map_text(), legend_text(), Viewport, overview_text(), offscreen(), build_animation(), the callouts) and
the widget's state and actions (MapState) live in the Textual-free package `fights.present.map`; this module
re-exports every name the drawing module holds (M.map_text, M.Viewport, M._mix ...), and fight.py re-exports them
again (F.map_text, F.MapView ...). MapView keeps its bindings, its callbacks and its behaviour: each action is done
by its MapState, whose events come back here as the owner's callbacks, whose timers are the widget's and whose
notices are toasts.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar

from textual.binding import Binding, BindingType
from textual.widgets import Static

from fights.present import events as PEV  # not EV: the drawing's EV (the engine's events) is re-exported
from fights.present.map import draw as _draw
from fights.present.map.state import MAP_BINDINGS, MapState

globals().update({k: v for k, v in vars(_draw).items() if not k.startswith("__")})  # every name it held before

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Sequence

    from textual import events

    from fights.present.map.draw import Frame

# the state's fields a MapView reads and writes as its own (view.cursor, view.window ...)
STATE_FIELDS = (
    "grid",
    "window",
    "budget",
    "frame",
    "pad",
    "ruler",
    "shade",
    "cursor",
    "home",
    "follow",
    "overview",
    "ov_cursor",
    "ov_saved",
    "ov_scale",
    "jumped",
    "hover",
    "playing",
    "frame_now",
    "anim",
    "anim_i",
    "anim_timer",
    "anim_done",
    "held",
    "hold_timer",
    "anchor",
    "pressed",
    "dragged",
)


def _field(name: str) -> property:
    """A property of MapView that is its state's field `name`."""
    return property(
        lambda self: getattr(self.state, name),
        lambda self, value: setattr(self.state, name, value),
        doc=f"The map state's `{name}`.",
    )


class MapView(Static, can_focus=True):
    """The map with a cursor, seen through a window (`window`, a Viewport; None = the whole map).

    Its owner (the fight screen, the placement screen) draws it and sets `grid`, `shade` (the cells the cursor may go
    to) and the callbacks: `redraw()`, `pick(cell)` (Enter or a click on a shaded cell), `clear()` (Esc), `blurred()`,
    `actor_cell()` (where `c` recentres; None: the cursor), `fighter_cells()` (the cells `[` and `]` go through, in
    initiative order) and `on_z` (None: `z` toggles the overview). What the keys and the mouse do is MapState's (see
    fights.present.map.state); its fields are this widget's (`view.cursor`, `view.window`, `view.overview` ...).
    """

    HELP_GROUP = "Map"  # the fight screen's keys screen lists these under Map, "on the focused map"
    BINDINGS: ClassVar[list[BindingType]] = [Binding(b.key, b.action, b.description, show=b.show) for b in MAP_BINDINGS]

    def __init__(self, *args: object, **kw: object) -> None:
        """Set up the map pane: a fresh MapState (no grid, window or cursor yet), the callbacks doing nothing."""
        super().__init__(*args, **kw)
        self.state = MapState(self.id or "map")
        self.state.emit = self.answer
        self.state.redraw = lambda: self.redraw()  # noqa: PLW0108  the owner sets view.redraw later
        self.state.notice = lambda text, severity: self.notify(text, severity=severity)  # type: ignore[arg-type]
        self.state.set_timer = self.state_timer
        self.redraw = lambda: None
        self.pick = lambda _cell: None
        self.clear = lambda: None
        self.blurred = lambda: None
        self.actor_cell = lambda: None
        self.fighter_cells = list
        self.on_z = None
        self.describe = None  # cell -> the hover tooltip's text (None: no tooltip)
        self.pick_fighter = None  # cell -> None: a click on a cell the cursor can't go to (a fighter there)

    for _name in STATE_FIELDS:
        locals()[_name] = _field(_name)
    del _name

    # ------------------------------------------------------------------ the state's hooks

    def state_timer(self, seconds: float, kind: str) -> object:
        """A timer for the state (the widget's, so tests/tui.py's ManualTimers holds it)."""
        return self.set_timer(seconds, lambda: self.state.on_timer(kind))

    def answer(self, event: PEV.Event) -> None:
        """The state's events as the owner's callbacks."""
        match event:
            case PEV.MapPicked(_, cell):
                self.pick(cell)
            case PEV.MapCleared():
                self.clear()
            case PEV.FighterClicked(_, cell):
                if self.pick_fighter is not None:
                    self.pick_fighter(cell)
            case PEV.ZoneMarked(_, a, b):
                for corner in (a, b):  # both corners picked, as Enter on each
                    self.state.cursor = corner
                    self.pick(corner)

    def drags(self) -> bool:
        """Whether a mouse drag marks a zone now (by default never)."""
        return False

    # ------------------------------------------------------------------ the state's actions, as MapView named them

    @property
    def level(self) -> int | None:
        """The level shown (None on a map without levels)."""
        return self.state.level

    def show_level(self, z: int) -> bool:
        """Show level `z` (MapState.show_level()). True when it changed."""
        return self.state.show_level(z)

    def action_level(self, step: int) -> None:
        """`<` / `>`: the tab on the left / right along level_order() (following off); one level says so."""
        self.state.level_step(step)

    def shown_callouts(self) -> tuple:
        """The callouts to draw now: the playing frame's, else the ones held after the turn."""
        return self.state.shown_callouts()

    def hold_callouts(self, specs: Iterable[tuple], seconds: float | None = None) -> None:
        """Show `specs` over the real state for `seconds` (CALLOUT_HOLD), then clear them."""
        self.state.hold_callouts(specs, seconds)

    def stop_hold(self) -> None:
        """Stop the timer that clears the held callouts, if one runs."""
        self.state.stop_hold()

    def clear_callouts(self) -> bool:
        """Drop the held callouts (the map redrawn). False when none were held."""
        return self.state.clear_callouts()

    def play(self, anim: list[Frame], done: Callable[[], None] | None = None) -> None:
        """Run `anim`'s frames on a timer, redrawing at each, then the real state and `done()`."""
        self.state.play(anim, done)

    def next_frame(self) -> None:
        """The animation's timer: draw the next frame, or finish after the last one."""
        self.state.next_frame()

    def finish_motion(self) -> bool:
        """Stop a running animation at once: the real state drawn, then its `done()`. False when none runs."""
        return self.state.finish_motion()

    def reveal(self, cell: Sequence[int] | None) -> None:
        """Scroll the window so `cell` shows with a margin (None: nothing)."""
        self.state.reveal(cell)

    def on_focus(self) -> None:
        """The map gets the focus: the cursor on a shaded cell (the home one first), the window around it."""
        self.state.focus()

    def focus_cell(self) -> tuple | None:
        """Where the cursor goes on focus (MapState.focus_cell())."""
        return self.state.focus_cell()

    def on_blur(self) -> None:
        """The map loses the focus: out of the overview, no cursor (unless the state keeps it), the owner told."""
        self.state.blur()
        if not self.state.keep_cursor:
            self.blurred()
        self.redraw()

    def action_step(self, dx: int, dy: int) -> None:
        """Move the cursor to the next shaded cell that way; in the overview, the overview's cursor."""
        self.state.step(dx, dy)

    def action_pan(self, dx: int, dy: int) -> None:
        """H J K L / shift+arrows: pan the window (clamped to the map), following off."""
        self.state.pan(dx, dy)

    def action_page(self, direction: int) -> None:
        """PgUp / PgDn: pan the window a page up or down."""
        self.state.page(direction)

    def action_recentre(self) -> None:
        """c: the window back on the actor (the cursor when there is none), following them again."""
        self.state.actor = self.actor_cell()
        self.state.recentre()

    def action_jump(self, step: int) -> None:
        """[ / ]: centre the previous / next fighter (initiative order, starting from the actor)."""
        self.state.fighters = list(self.fighter_cells())
        self.state.actor = self.actor_cell()
        self.state.jump(step)

    def action_z(self) -> None:
        """`z`: the owner's `on_z` when there is one, else into or out of the overview."""
        if self.on_z is not None:
            return self.on_z()
        self.state.z()
        return None

    def leave_overview(self) -> None:
        """`z` or Esc in the overview: back to the detail view, the window where it was before (its level too)."""
        self.state.leave_overview()

    def jump_to(self, cell: Sequence[int]) -> None:
        """Leave the overview with the detail view centred on `cell` (following off)."""
        self.state.jump_to(cell)

    def action_pick(self) -> None:
        """Enter: pick() the cursor's shaded cell; in the overview, centre the detail view there."""
        self.state.pick()

    def action_clear(self) -> None:
        """Esc: the owner's clear(); in the overview, back to the detail view."""
        self.state.clear()

    # ------------------------------------------------------------------ the mouse

    def cell_at(self, ev: events.MouseEvent) -> tuple | None:
        """The map cell under a mouse event (from the content region, borders left out), MapState.cell_at()."""
        off = ev.get_content_offset(self)
        return None if off is None else self.state.cell_at(off.x, off.y)

    def on_mouse_move(self, ev: events.MouseMove) -> None:
        """Hovering a cell: its tooltip says what it is (`describe(cell)`, the owner's; None: no tooltip)."""
        if self.describe is None:
            return
        cell = self.cell_at(ev)
        if self.state.hover_at(cell):
            self.tooltip = self.describe(cell) if cell is not None else None

    def on_leave(self, _ev: events.Leave) -> None:
        """The mouse leaves the map: no hovered cell, no tooltip."""
        self.state.hover = None
        self.tooltip = None

    def on_mouse_down(self, ev: events.MouseDown) -> None:
        """The mouse down on a cell while a drag marks a zone (drags()): the first corner, kept until the release."""
        self.state.drags = self.drags()
        self.state.press(self.cell_at(ev))

    def on_mouse_up(self, ev: events.MouseUp) -> None:
        """The release on another cell than the one pressed: both corners picked, as Enter on each (pick())."""
        self.state.release(self.cell_at(ev))

    def on_click(self, ev: events.Click) -> None:
        """A click: pick a shaded cell, else pick_fighter(); in the overview, centre the detail view there.

        The click after a drag's release is swallowed (the drag picked already).
        """
        if self.state.swallow():
            ev.prevent_default()
            ev.stop()
            return
        self.state.click(self.cell_at(ev))

    def scroll_by(self, ev: events.MouseEvent, step: int) -> None:
        """The wheel: pan the window `step` rows (shift: columns), following off."""
        ev.stop()
        self.state.wheel(step, shift=ev.shift)

    def on_mouse_scroll_down(self, ev: events.MouseScrollDown) -> None:
        """The wheel down: the window WHEEL rows down (shift: right)."""
        self.scroll_by(ev, _draw.WHEEL)

    def on_mouse_scroll_up(self, ev: events.MouseScrollUp) -> None:
        """The wheel up: the window WHEEL rows up (shift: left)."""
        self.scroll_by(ev, -_draw.WHEEL)
