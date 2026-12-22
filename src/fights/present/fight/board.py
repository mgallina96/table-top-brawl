"""The fight screen's map pane: Board, what the map shows and what a pick on it does.

The map pane is the fight's part `map` (its MapState's fields, `update()`, the titles, `focus()`, `display`); Board
draws it (refresh_map(): the fight, the selection's shading, the destination, the path and the overlays), answers its
hover and keys (describe_cell(), map_pick(), map_clear()) and holds the turn's cells: the destination, the away cell and
the move after the action (to_for(), then_for(), shade_cells(), away_cells()), the big map (set_expanded()) and the
turn's motion and callouts. The fight's state (the fighters, the selection, the cells picked) is the fight's.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from rich.text import Text

from fights.engine import ai as AI
from fights.engine import marks as MK
from fights.engine import playout as PO
from fights.engine import resolve as R
from fights.engine.steps import query as Q
from fights.present.fight.keys import MAP
from fights.present.map.describe import describe_cell
from fights.present.map.layers import ground_layers, remember_sides, solid_field
from fights.present.fight.text import is_self
from fights.present.map.draw import (
    OVERLAYS,
    Viewport,
    callout_specs,
    fog_of,
    framed,
    legend_text,
    level_window,
    map_text,
    offscreen,
    offscreen_text,
    area_overlay,
    overlay_for,
    overview_text,
    palette_of,
    place_callouts,
    Previews,
    push_cells,
    ruled,
    seen_cells,
    side_color,
    sight_line,
    terrain_mark,
)
from fights.present.fight.layout import LEGEND_LINES  # re-exported (the layout reads it)
from fights.present.keys import title_with_key
from fights.present.map.state import ZOOMS

if TYPE_CHECKING:
    from collections.abc import Callable

    from fights.engine.events import Outcome
    from fights.present.fight.owner import Fight
    from fights.present.map.draw import Frame, Look
    from fights.present.map.state import MapState


APART_CELLS = PO.APART_CELLS  # cells: fighters this far apart (or farther) are out of each other's reach

SIGHT_MEMO = 64  # sight overlays the map pane remembers (emptied when it holds more)

FIT_MIN = 0.25  # the smallest zoom z (fit) goes to: a map bigger than the pane even there is drawn at it, scrolled
FIT_STEP = 0.05  # the zooms a fit tries, in steps of this
RULER_MIN = (12, 8)  # the smallest window (cells) the rulers (R) are drawn on


class Board:
    """The map pane's logic: drawing it, the cells of the turn, picks on it, the big map, motion and callouts."""

    def __init__(self, fight: Fight) -> None:
        """Set up the map pane's logic for `fight` (the app holds the fight and the selection)."""
        self.fight = fight
        self.dest_only = False  # shade_cells_for_dest(): the free move's reach, not an aim
        self.sides: dict[str, int] = {}  # web-lying-labels: {fighter id: the side they fell to}, while they lie
        self.turn_paths: tuple = ()  # the previews the turn playing was chosen with (Previews.paths(), do_action())

    def setup_view(self) -> None:
        """The map pane on the fight's map, its window whole (fit_window() sizes it), its hooks wired."""
        view = self.fight.part("map")
        view.grid = self.fight.grid
        view.window = Viewport.whole(self.fight.grid)  # sized by fit_window() from the terminal
        view.describe, view.pick_fighter = self.describe_cell, self.fight.actions.map_target
        view.redraw, view.pick, view.clear, view.blurred = (
            self.refresh_map,
            self.map_pick,
            self.map_clear,
            self.map_blurred,
        )
        view.actor_cell, view.fighter_cells = self.actor_cell, self.fighter_cells

    def to_for(self, a: dict | None) -> tuple | None:  # noqa: ARG002  then_for()'s signature; tests pass the action
        """The `to` for why_not()/resolve().

        The `to` for why_not()/resolve(): the destination, unless it is where the actor stands (stay; for a
        movement action, the engine's default destination).
        """
        if (
            self.fight.dest is None
            or self.fight.over
            or not self.fight.order
            or self.fight.dest == R.position(self.fight.actor)
        ):
            return None
        return self.fight.dest

    def then_for(self, a: dict | None) -> tuple | None:
        """The `then` for why_not()/resolve().

        The `then` for why_not()/resolve(): the second destination, for an action that splits (one that carries
        the whole move goes without it).
        """
        if self.fight.then is None or self.fight.over or not self.fight.order or a is None or not Q.splits(a):
            return None
        return self.fight.then

    def then_cells(self) -> set:
        """The cells the selected action accepts as its second destination.

        The cells the selected action accepts as its second destination (R.then_reach(): what may be asked before
        the roll, not what will be open after it).
        """
        a = self.fight.selected_action()
        if self.fight.over or not a or not R.on_grid(self.fight.actor) or not Q.splits(a):
            return set()
        t = None if is_self(a) else self.fight.selected_target()
        return R.then_reach(
            a,
            self.fight.actor,
            t,
            self.to_for(a),
            self.fight.chars,
            sides=self.fight.sides,
            grid=self.fight.grid,
            aim=self.fight.aim if Q.jumps(a) else None,
        )

    def action_cell(self, a: dict | None) -> tuple | None:
        """Where the action is made from: the destination, else where the actor stands."""
        return self.to_for(a) or R.position(self.fight.actor)

    def then_now(self, a: dict) -> tuple:
        """The move after `a` as the scene stands, on copies with the actor on the action cell.

        The move after `a` as the scene stands, on copies with the actor on the action cell: (the copies, the
        actor's copy, the speed left, why the move isn't open now (R.then_block(), None when it is)).
        """
        to = self.to_for(a)
        jump_to = self.fight.aim if Q.jumps(a) else None
        left, caught, moved = R.then_budget(
            self.fight.actor, to, self.fight.chars, self.fight.grid, self.fight.sides, jump_to=jump_to
        )
        copies = R.copy_fighters(self.fight.chars)
        me = next(c for c in copies if R.fid(c) == R.fid(self.fight.actor))
        if jump_to is not None or to is not None:
            R.move_to(me, jump_to if jump_to is not None else to)
        why = R.then_block(
            me, self.fight.then, copies, self.fight.grid, self.fight.sides, budget=left, caught=caught, moved=moved
        )
        return copies, me, left, why

    def shade_cells(self) -> set:
        """Where the map cursor may go.

        Where the map cursor may go: the away cells while picking one (w), the second destination's cells while
        picking it (W), a movement action's own reach (dash: twice the speed; disengage: free of the starting zone
        of control), else the free move's reach. None while the AI is still picking an AI-played actor's move: the
        panes' selection then is the last turn's, and its reach would show for a moment before the pick's.
        """
        if self.fight.over or not self.fight.order or not self.fight.turn_no or not R.on_grid(self.fight.actor):
            return set()
        if self.fight.ai_choosing():
            return set()
        a = self.fight.selected_action()
        if (picking := self._picking_cells(a)) is not None:
            return picking
        if a and Q.move(a):
            return set(R.move_cells(a, self.fight.actor, self.fight.chars, self.fight.grid, self.fight.sides))
        if a and Q.drag(a):  # a drag: where the actor can haul the clinched defender to
            t = self.fight.selected_target()
            if t is not None and R.on_grid(t):
                return set(R.drag_paths(self.fight.actor, t, self.fight.chars, self.fight.grid, Q.drag(a)))
        return set(self.fight.move_reach())

    def _picking_cells(self, a: dict | None) -> set | None:
        """shade_cells() while a cell other than the destination is picked; None otherwise.

        The away cell, the second destination, an area's aim (never the aim when the free move's reach is asked for:
        shade_cells_for_dest()).
        """
        if self.fight.away_mode:
            return set(self.away_cells())
        if self.fight.then_mode:
            return self.then_cells()
        if a and Q.aims(a) and not self.dest_only:  # aiming an area: where the aim may go
            return self.aim_cells(a)
        return None

    def aim_cells(self, a: dict) -> set:
        """Where the cursor may aim area action `a`, from the action's cell (the actor's own cells left out).

        A burst within its aim_range and a size beyond (so "too far to aim" can be seen), a line or a cone the cells
        within its size, on the actor's level. A jump: the cells it can land on from its take-off (R.jump_cells()).
        """
        actor, grid = self.fight.actor, self.fight.grid
        if Q.jumps(a):
            return R.jump_cells(actor, self.fight.chars, grid, self.fight.sides, to=self.to_for(a))
        spec = Q.area(a)
        me = R.ghost(actor, self.to_for(a)) if self.to_for(a) else actor
        mine = set(R.cells_of(me))
        if not mine:
            return set()
        reach = spec["aim_range"] + spec["size"] if spec["shape"] == "burst" else spec["size"]
        z = R.level_of(next(iter(mine)), grid)
        return {
            c
            for c, e in grid["cells"].items()
            if c not in mine
            and not e["blocks"]
            and R.level_of(c, grid) == z
            and min(R.cell_dist(m, c) for m in mine) <= reach
        }

    def area_preview(self) -> tuple[tuple, list] | None:
        """The highlighted area action as it would come down now: (its cells, whom it catches), None for no area.

        From the action's cell (the destination, else where the actor stands); an aimed one at the fight's aim (None
        until one is picked); an around at once.
        """
        a = self.fight.selected_action()
        if self.fight.over or not a or not Q.area(a) or not self.fight.order or not R.on_grid(self.fight.actor):
            return None
        aim = self.fight.aim if Q.aims(a) else None
        if Q.aims(a) and aim is None:
            return None
        actor, chars = self.fight.actor, self.fight.chars
        if (to := self.to_for(a)) is not None:
            copies = R.copy_fighters(chars)
            actor = next(c for c in copies if R.fid(c) == R.fid(actor))
            R.move_to(actor, to)
            chars = copies
        cells = R.area_cells(actor, a, aim, self.fight.grid)
        caught = R.caught_in(actor, cells, R.area_origin(actor, a, aim), chars)
        by = {R.fid(c): c for c in self.fight.chars}
        return cells, [by.get(R.fid(c), c) for c in caught]

    def away_cells(self) -> list:
        """The cells the selected slipping-away action can end on.

        The cells the selected slipping-away action can end on (or a throw can land the defender on), seen from
        the destination (on copies).
        """
        a, t = self.fight.selected_action(), self.fight.selected_target()
        if (
            self.fight.over
            or not a
            or not (Q.slipping(a) or Q.landing(a))
            or t is None
            or not R.on_grid(t)
            or not R.on_grid(self.fight.actor)
        ):
            return []
        copies = R.copy_fighters(self.fight.chars)
        by = {R.fid(c): c for c in copies}
        me = by[R.fid(self.fight.actor)]
        if (to := self.to_for(a)) is not None:
            R.move_to(me, to)
        if Q.landing(a):
            return R.land_cells(me, by[R.fid(t)], copies, self.fight.grid)
        return R.slip_cells(me, by[R.fid(t)], copies, self.fight.grid, self.fight.sides)

    def fit_dest(self) -> bool:
        """Drop a destination the selection can't reach any more (and an away cell that's no longer one).

        True when the destination changed (the actions' legality with it).
        """
        changed = False
        if self.fight.dest is not None and self.fight.dest not in self.shade_cells_for_dest():
            self.fight.dest, changed = None, True
        if self.fight.away is not None and self.fight.away not in self.away_cells():
            self.fight.away = None
        if self.fight.away_mode and not self.away_cells():
            self.fight.away_mode = False
        if self.fight.then is not None and self.fight.then not in self.then_cells():
            self.fight.then = None
        if self.fight.then_mode and not self.then_cells():
            self.fight.then_mode = False
        return changed

    def shade_cells_for_dest(self) -> set:
        """The free move's reach, whatever is being picked (the away cell, the second destination, an aim)."""
        mode, self.fight.away_mode = self.fight.away_mode, False
        then_mode, self.fight.then_mode = self.fight.then_mode, False
        self.dest_only = True
        try:
            return self.shade_cells()
        finally:
            self.fight.away_mode, self.fight.then_mode = mode, then_mode
            self.dest_only = False

    def map_view(self) -> MapState | None:
        """The map pane, or None when the panes are not up."""
        return self.fight.part("map") if self.fight.panes_up() else None

    def refresh_map(self, scene: list | None = None, note: str = "") -> None:
        """Draw the map pane: the fight, or `scene` (a dry run's copies) with `note` under it."""
        with R.seen_traps(self.fight.traps):  # the room as the fight's traps leave it
            self._refresh_map(scene, note)

    def _refresh_map(self, scene: list | None, note: str) -> None:
        """refresh_map() with the traps in view."""
        view = self.map_view()
        if view is None:
            return
        chars = self.fight.chars if scene is None else scene
        live = scene is None  # the fight itself, not a dry run's copies
        actor = None
        if not self.fight.over and self.fight.order and self.fight.turn_no:
            actor = next((c for c in chars if R.fid(c) == self.fight.order[self.fight.turn]), None)
        shown = view.frame_now if view.playing and scene is None else None  # a turn being animated
        if shown is not None:
            scene = chars  # no selection, preview or shading while it plays: the turn is over
        self._map_home(view, actor, scene)
        overview = view.overview and self.fight.has_focus("map")
        if view.window is not None and view.window.loose != self.shows_3d():
            self.fit_window()  # the view switched: the 3D view's window is loose, the flat map's inside the map
        # web-map-3d: the 3D view draws the whole level shown, its camera looking at the window
        view.scene = level_window(view.window) if self.shows_3d() and not overview else None
        win = view.drawn
        frame = None if view.scene is not None else view.frame  # the pane's fixed window (the flat map's)
        hint = Text("overview: arrows move the window, Enter or a click goes there, z or Esc back", style="dim")
        if overview:
            text = self._map_overview(view, chars, actor, win)
            if frame is None:
                text.append("\n")
                text.append_text(hint)
        else:
            text = self._map_grid(view, chars, actor, win, scene=scene, shown=shown)
        # web-map-3d: the window drawn bare, the 3D view's floor (only while it shows: a second drawing of the map),
        # with the frame's flashes, glyphs and callouts while a motion's frames are drawn (map-3d-motion)
        view.floor = (
            self._map_grid(view, chars, actor, win, scene=scene, shown=shown, bare=True)
            if self.shows_3d() and not overview
            else None
        )
        if frame is not None:
            px, py = (0, 0) if overview else view.pad
            text = framed(text, px, py, frame[1])
        view.grid_lines = text.plain.count("\n") + 1  # the map's own lines (a presenter's host draws them as cells)
        width = 2 * frame[0] if frame else max(2 * (win.cols if win else self.fight.grid["w"]), 24)
        self._map_legend(text, chars, actor, width, frame, level=view.level)
        self._map_offscreen(text, view, chars, actor, win=win, frame=frame, overview=overview, hint=hint, width=width)
        view.update(text)
        view.border_title = title_with_key(MAP, title=self.map_title(view))  # the map's name and its key (m)
        view.fog_clock(on=self.fog_shown(view))
        if live and (shown is not None or self.fight.roster_flashed):
            self.fight.roster.refresh_roster()  # the target's lines flash with the frame's flash on their cell
        view.border_subtitle = self._map_subtitle(view, actor, win, note)

    def map_fog(self) -> dict | None:
        """The fog the fight's map is drawn with (fog_of()): its scenario's over its map's."""
        return fog_of(self.fight.grid, self.fight.scenario_record())

    def fog_shown(self, view: MapState) -> bool:
        """The map has fog and shows (the pane or the big map): its clock runs.

        Never for a host that draws the fog itself (`layers`): its client moves it on its own clock.
        """
        if self.layers():
            return False
        return bool(self.map_fog()) and view.display and (self.fight.expanded or self.fight.pane_shown())

    def layers(self) -> bool:
        """The host's client draws the marks and the fog as layers of its own (web-ground-layers)."""
        return bool(getattr(self.fight, "layers", False))

    def map_layers(self, view: MapState, chars: list) -> dict | None:
        """The map's ground layers (ground_layers()) for a host that draws them, else None.

        Their `paths` are the turn's previews (previews()), none while a motion plays: the text then holds only a
        push's arrow of them (web-path-lines). While it plays, the previews the turn was chosen with go with its
        frames (`path_frames`).
        """
        if not self.layers():
            return None
        return (
            self.map_3d(view)
            | {"view_key": self.view_key()}
            | ground_layers(
                self.fight.grid,
                chars,
                self.fight.session.state.marks,
                view.drawn,
                fog=self.map_fog(),
                tileset=self.fight.tileset,
                ruler=view.drawn_ruler,
                anim=view.anim if view.playing else (),
                spills=self.fight.session.state.spills,
                before=self.fight.session.marks_before(),
                round_no=MK.round_of(self.fight.session.state),
                sides=self.lying_sides(chars),
                paths=() if view.playing else self.previews().paths(),
                turn_paths=self.turn_paths if view.playing else (),
                look=(self.fight.sides, self.fight.side_colors, palette_of(self.fight.tileset)),
                side_overlay=self.side_overlay_shown(),
                actor=self.turn_actor() if view.playing else None,
            )
        )

    def turn_actor(self) -> str | None:
        """The id of the actor of the change shown (the session's last: the turn a motion plays), None: no turn."""
        _, entry = self.fight.session.last_change()
        actor = (entry or {}).get("command", {}).get("actor")
        return actor if isinstance(actor, str) else None

    def shows_3d(self) -> bool:
        """The map's 3D view is on (`3`, web-map-3d) for a host that draws the layers (its overview stays flat).

        Not where the client said it can't draw one (MapState.no3d: no WebGL2): the flat map stays as it is.
        """
        view = self.fight.parts.get("map")
        return bool(getattr(self.fight, "view3d", False)) and self.layers() and not getattr(view, "no3d", False)

    def map_3d(self, view: MapState) -> dict:
        """The 3D view's `floor` and `solids` (web-map-3d) while it is on, else nothing."""
        if not self.shows_3d() or view.floor is None:
            return {}
        win, eye = view.drawn, view.window
        shift = (
            view.drawn_ruler[0] // 2 - (win.x0 if win else 0),
            view.drawn_ruler[1] - (win.y0 if win else 0),
        )  # ground_layers()'
        with R.seen_traps(self.fight.traps):
            solids = solid_field(self.fight.grid, self.fight.tileset, win, shift)
        camera, flat = (
            None if v is None else (v.x0 + shift[0], v.y0 + shift[1], v.cols, v.rows)
            for v in (eye, eye and eye.strict())
        )
        # map-3d-tactical-transition: `flat`, the window the flat map would show, and where its text puts its first cell
        tactical = (view.pad[0] + view.ruler[0], view.pad[1] + view.ruler[1])
        return {"floor": view.floor, "solids": solids, "camera": camera, "tactical": tactical, "flat": flat}

    def view_key(self) -> str:
        """The key of the view switch (the `view_3d` binding's, map-3d-tactical-transition), from the screen's keys."""
        return next((b.key for b in self.fight.BINDINGS if b.action == "view_3d"), "")

    def side_overlay_shown(self) -> bool:
        """The side overlay shows (side-overlay): `S` turned it on, or the player picks a target (picking())."""
        return self.fight.side_overlay or self.picking()

    def picking(self) -> bool:
        """A pick under way on a turn the player plays (side-overlay).

        An aim (aiming()), the target list open, or the highlighted action taking an opponent. Never on a turn the AI
        plays (the actor in the fight's `auto`).
        """
        f = self.fight
        if f.over or not f.order or not f.turn_no or not R.on_grid(f.actor) or R.fid(f.actor) in f.auto:
            return False
        if f.target_list_open or self.aiming():
            return True
        a = f.selected_action()
        return bool(a and a.get("target", "opponent") == "opponent")

    def aim_controls(self, chars: list) -> tuple:
        """The highlighted area's cells (area_preview()) but the other fighters' (side-overlay: drawn on top).

        A fighter caught keeps their side overlay's label: only the actor's cells are a control among the fighters'.
        """
        prev = self.area_preview()
        if prev is None:
            return ()
        taken = {x for c in chars if c is not self.fight.actor and R.on_grid(c) for x in R.cells_of(c)}
        return tuple(x for x in prev[0] if x not in taken)

    def lying_sides(self, chars: list) -> dict[str, int]:
        """The side each lying fighter falls to (layers.remember_sides()), kept for as long as the screen shows.

        The change shown is the session's last (Session.last_change()): its actor the command's, when it played one.
        """
        before, entry = self.fight.session.last_change()
        actor = (entry or {}).get("command", {}).get("actor")
        self.sides = remember_sides(self.sides, chars, lambda: before.scene() if before is not None else None, actor)
        return self.sides

    def map_title(self, view: MapState) -> str:
        """The map pane's title: the map's name, and on a map with levels the level shown ("Loft · the mezzanine")."""
        name = self.fight.grid["name"]
        return name if view.level is None else f"{name} · {R.level_name(view.level, self.fight.grid)}"

    def _map_home(self, view: MapState, actor: dict | None, scene: list | None) -> None:
        """refresh_map(): the shaded cells, the cell the map's cursor comes home to, and the cursor."""
        view.shade = set() if scene is not None else self.shade_cells()
        view.home = (
            self.fight.away if self.fight.away_mode else self.fight.dest or (R.position(actor) if actor else None)
        )
        if self.aiming() and actor is not None:  # aiming: the aim, else the nearest cell it may go
            view.home = self.fight.aim or min(
                view.shade, key=lambda c: (R.dist_to_cell(actor, c), c[1], c[0]), default=None
            )
        if self.fight.away_mode and view.home is None and view.shade:
            view.home = self.away_cells()[0]
        if self.fight.then_mode and actor is not None:
            view.home = self.fight.then or self.action_cell(self.fight.selected_action())
        if self.fight.has_focus("map") and view.cursor not in view.shade:  # back home, if home is on the level shown
            shown = view.window is None or view.window.level_of(view.home or (0, 0)) == view.window.level
            view.cursor = view.home if view.home in view.shade and shown else None

    def _map_overview(self, view: MapState, chars: list, actor: dict | None, win: Viewport | None) -> Text:
        """refresh_map(): the overview of the whole map (its scale kept on the view)."""
        cols, rows = view.budget or (2 * self.fight.grid["w"], R.tall(self.fight.grid))
        text, view.ov_scale = overview_text(
            self.fight.grid,
            chars,
            sides=self.fight.sides,
            colors=self.fight.side_colors,
            actor=actor,
            window=win,
            cursor=view.ov_cursor,
            cols=cols,
            rows=rows,
            tileset=self.fight.tileset,
        )
        return text

    def _map_grid(
        self,
        view: MapState,
        chars: list,
        actor: dict | None,
        win: Viewport | None,
        *,
        scene: list | None,
        shown: Frame | None,
        bare: bool = False,
    ) -> Text:
        """refresh_map(): the map's window, cell by cell, with its ruler (`bare`: the 3D view's floor, no ruler)."""
        text = map_text(
            self.fight.grid,
            chars,
            sides=self.fight.sides,
            colors=self.fight.side_colors,
            actor=actor,
            auto=self.fight.auto,
            shade=view.shade,
            cursor=view.cursor if self.fight.has_focus("map") else None,
            dest=None if scene is not None else self.fight.dest,
            away=None if scene is not None else self.fight.away,
            objects=self.fight.session.state.ground,
            window=win,
            tileset=self.fight.tileset,
            overlay=self.map_overlay(actor, chars),
            marks=None if scene is not None else self.previews().marks(arrow_only=self.layers()),
            frame=shown,
            callouts=place_callouts(view.shown_callouts(), self.fight.grid, win)
            if (scene is None or shown is not None) and not bare  # the 3D view floats them as tags (web-map-3d)
            else None,
            ground_marks=() if self.layers() else self.fight.session.state.marks,
            fog=None if self.layers() else self.map_fog(),
            fog_phase=view.fog_phase,
            floor_flag=self.layers(),
            foot=R.foot(actor) if actor is not None and not self.aiming() else 1,  # where a big mover lands, whole
            controls=self.aim_controls(chars) if scene is None and actor is not None and self.layers() else (),
            bare=bare,
        )
        if view.drawn_ruler != (0, 0) and win is not None and not bare:
            text = ruled(text, win)
        return text

    def _map_legend(
        self, text: Text, chars: list, actor: dict | None, width: int, frame: tuple | None, *, level: int | None
    ) -> None:
        """refresh_map(): the legend after the map (the features of the `level` shown)."""
        if frame is None or LEGEND_LINES:  # the legend after the map: the map gives the sides' colors out first
            text.append("\n")
            legend = legend_text(
                self.fight.grid,
                chars,
                self.fight.sides,
                self.fight.side_colors,
                width,
                objects=self.fight.session.state.ground,
                max_lines=LEGEND_LINES if frame else None,
                tileset=self.fight.tileset,
                overlays=self.fight.overlays if actor is not None else (),
                level=level,
            )
            if frame is not None:  # exactly LEGEND_LINES lines
                legend.append("\n" * (LEGEND_LINES - 1 - legend.plain.count("\n")))
            text.append_text(legend)

    def _map_offscreen(
        self,
        text: Text,
        view: MapState,
        chars: list,
        actor: dict | None,
        *,
        win: Viewport | None,
        frame: tuple | None,
        overview: bool,
        hint: Text,
        width: int,
    ) -> None:
        """refresh_map(): the off-screen line (or the overview's hint) under the legend."""
        counts = None if view.overview else offscreen(win, chars, self.fight.sides, actor)
        if frame is not None:  # the off-screen line, blank when everyone is in the window; the overview's hint
            text.append("\n")
            if overview:
                hint.truncate(width, overflow="ellipsis")
                text.append_text(hint)
            elif counts:
                text.append_text(offscreen_text(counts, self.fight.side_colors, width))
        elif counts:
            text.append("\n")
            text.append_text(offscreen_text(counts, self.fight.side_colors))

    def _map_subtitle(self, view: MapState, actor: dict | None, win: Viewport | None, note: str) -> str:
        """refresh_map(): the line under the map: the overview's scale, the note, the cursor's cell, the move."""
        if view.overview and self.fight.has_focus("map"):
            s = view.ov_scale
            sub = f"overview, 1 character = {getattr(s, 'cw', s)}x{getattr(s, 'ch', 2 * s)} cells" + (
                " (braille)" if getattr(s, "mode", "half") == "braille" else ""
            )
        elif note:
            sub = note
        elif self.fight.has_focus("map") and view.cursor is not None:
            sub = (
                "slip away to "
                if self.fight.away_mode
                else "then to "
                if self.fight.then_mode
                else "aim at "
                if self.aiming()
                else "go to "
            ) + R.fmt_cell(view.cursor)
            if what := self.describe_cell(view.cursor, short=True):
                sub += f" · {what}"
        elif self.fight.dest is not None:
            sub = f"to {R.fmt_cell(self.fight.dest)}" + (
                f", then {R.fmt_cell(self.fight.then)}" if self.fight.then else ""
            )
        elif self.fight.then is not None:
            sub = f"then {R.fmt_cell(self.fight.then)}"
        else:
            sub = ""
        if actor is not None and win is not None and R.on_grid(actor) and not win.contains(R.position(actor)):
            sub = f"{actor['name']} off screen (c)" + (f" · {sub}" if sub else "")
        if view.fitted and not view.overview:
            sub = f"zoom fit {round(view.zoom * 100)}%" + (f" · {sub}" if sub else "")
        elif view.zoom != 1 and not view.overview:
            sub = f"zoom {round(view.zoom * 100)}%" + (f" · {sub}" if sub else "")
        return sub

    def describe_cell(self, cell: tuple[int, int], *, short: bool = False) -> str | None:
        """The words for a cell of the map: the hover tooltip (`short`: the cursor's line), from the fight's fields."""
        f = self.fight
        return describe_cell(f.grid, cell, f.chars, f.session.state.ground, f.traps, f.side_label, short=short)

    def map_overlay(self, actor: dict | None, chars: list) -> Callable[[tuple[int, int]], Look | None] | None:
        """The map's overlay hook for the active overlays (O).

        The map's overlay hook for the active overlays (O): the threat tint of the actor's enemies
        (ai.threat_cells(), kept while the situation doesn't change: everyone's cell, whether they can act and move,
        the sides) and the dimming of what the actor can't see (mapview.seen_cells(), kept per actor cell). None
        when no overlay is on or nobody's turn.
        """
        base = self._o_overlay(actor, chars)
        prev = self.area_preview() if actor is not None else None
        if prev is None:
            return base
        cells, caught = prev
        sides = self.fight.sides
        foes = [x for c in caught if not R.fixed(c) and not R.allied(actor, c, sides) for x in R.cells_of(c)]
        warn = [x for c in caught if R.fixed(c) or R.allied(actor, c, sides) for x in R.cells_of(c)]
        return area_overlay(base, cells, foes, warn)

    def _o_overlay(self, actor: dict | None, chars: list) -> Callable[[tuple[int, int]], Look | None] | None:
        """map_overlay() of the O overlays alone (threat, sight)."""
        if not self.fight.overlays or actor is None or not R.on_grid(actor):
            return None
        threat = seen = None
        if "threat" in self.fight.overlays:
            key = (
                id(self.fight.grid),
                R.fid(actor),
                tuple(sorted(self.fight.sides.items())) if self.fight.sides else (),
                tuple(
                    (R.fid(c), R.position(c), R.can_act(c), R.move_block(c, chars), R.speed(c))
                    for c in chars
                    if R.on_grid(c)
                ),
            )
            if self.fight.threat_memo is None or self.fight.threat_memo[0] != key:
                self.fight.threat_memo = (key, AI.threat_cells(actor, chars, self.fight.grid, self.fight.sides))
            threat = self.fight.threat_memo[1]
        if "sight" in self.fight.overlays:
            k = (id(self.fight.grid), R.position(actor))
            if k not in self.fight.sight_memo:
                if len(self.fight.sight_memo) > SIGHT_MEMO:
                    self.fight.sight_memo.clear()
                self.fight.sight_memo[k] = {}
            seen = seen_cells(R.position(actor), self.fight.grid, self.fight.sight_memo[k])
        return overlay_for(self.fight.overlays, threat, seen)

    def previews(self) -> Previews:
        """What the map previews of the turn as selected, each path from its start cell (draw.Previews).

        What the map previews of the turn as selected: the path to the destination (the
        free move's, a movement action's or a drag's, the way the engine walks it), the line to
        the target of an action used from 2+ cells away (not a move or a closing step, which go there), stopping at
        what blocks sight, and a push's arrow on the cells it drives the defender over (on the cell beyond them
        when it can't move them: into the wall). None while the AI is still picking an AI-played actor's move (as
        shade_cells()): the panes' selection then is the last turn's, and its path or line would show for a moment,
        from the new actor, before the pick's.
        """
        f = self.fight
        if f.over or not f.order or not f.turn_no or not R.on_grid(f.actor) or f.ai_choosing():
            return Previews()
        actor, a, t = self.fight.actor, self.fight.selected_action(), self.fight.selected_target()
        start = R.position(actor)
        t_ok = t is not None and t is not actor and R.on_grid(t)
        path: list = []
        if self.fight.dest is not None and self.fight.dest != start:
            if a and Q.drag(a):
                if t_ok:
                    path = R.path_to(
                        R.drag_paths(actor, t, self.fight.chars, self.fight.grid, Q.drag(a)), self.fight.dest
                    )
            else:  # the way the move will take (R.move_way(): the straightest of the cheapest)
                path = R.move_way(a, actor, self.fight.dest, self.fight.chars, self.fight.grid, sides=self.fight.sides)
        line: list = []
        line_from = line_to = arrow = None
        more: list = []
        if a and t_ok and not is_self(a) and not Q.move(a) and not Q.drag(a):
            end = self.to_for(a) or start
            tp = R.position(t)
            if not Q.closing(a) and R.cell_dist(end, tp) >= APART_CELLS:
                line, line_from, line_to = self.shot_line(actor, end, t)
                for other in self.other_targets(a, t):  # a spread action's other hits: a line to each
                    cells, frm, to = self.shot_line(actor, end, other)
                    if to is not None and R.cell_dist(frm, R.position(other)) >= APART_CELLS:
                        line += cells
                        more.append((frm, to))
            if Q.push(a) and end != tp:
                others = [c for c in self.fight.chars if c is not actor] if end != start else self.fight.chars
                cells = push_cells(end, t, others, self.fight.grid, Q.push(a))
                d = R.snap(tp[0] - end[0], tp[1] - end[1])
                if not cells and not R.fixed(t) and (tp[0] + d[0], tp[1] + d[1]) in self.fight.grid["cells"]:
                    cells = [(tp[0] + d[0], tp[1] + d[1])]
                arrow = (cells, d) if cells else None
        then_path: list = []
        if a and (then := self.then_for(a)) is not None and then != self.action_cell(a):
            copies, me, left, _ = self.then_now(a)  # the way after the action, from the action cell
            then_path = R.move_path(me, then, copies, self.fight.grid, self.fight.sides, budget=left) or []
        return Previews(
            move=(start, *path) if path else (),
            then=(self.action_cell(a), *then_path) if then_path else (),
            line=tuple(line),
            line_from=line_from if line_to is not None else None,
            line_to=line_to,
            arrow=arrow,
            more=tuple(more),
        )

    def shot_line(self, actor: dict, end: tuple, t: dict) -> tuple[list, tuple | None, tuple | None]:
        """The line of a shot or a throw from `end` (where `actor` acts) at `t`: (cells, from, to).

        Between the cells the rules judge it on (R.sight_pair(): the nearest pair of the two footprints that see each
        other, the actor's footprint taken at `end`), so a big fighter's line goes from and to the cells that see; the
        cells strictly between (sight_line()), and drawn to `t`'s cell, or to where it stops at what blocks sight
        (web-path-lines).
        """
        grid = self.fight.grid
        n = R.foot(actor)
        mine = (tuple(end),) if n == 1 else R.square(tuple(end), n)
        pairs = sorted(((p, q) for p in mine for q in R.cells_of(t)), key=lambda pq: R.reach_dist(*pq, grid))
        frm, to = next((pq for pq in pairs if R.sees(*pq, grid)), pairs[0])
        cells = sight_line(frm, to, grid)
        return cells, frm, (to if R.sees(frm, to, grid) else (cells[-1] if cells else None))

    def other_targets(self, a: dict, t: dict) -> list[dict]:
        """The fighters a spread action's later hits are set on (the fight's `hit_ids`), the selected `t` left out."""
        if not Q.spread(a):
            return []
        by_id = {R.fid(c): c for c in self.fight.chars}
        out = []
        for fid in dict.fromkeys(self.fight.hit_ids.values()):
            c = by_id.get(fid)
            if c is not None and c is not t and R.on_grid(c):
                out.append(c)
        return out

    def aiming(self) -> bool:
        """The map picks an aim: an aimed area action is highlighted (no away cell or second destination picked)."""
        a = self.fight.selected_action() if self.fight.order else None
        return bool(a and Q.aims(a) and not self.fight.away_mode and not self.fight.then_mode and not self.fight.over)

    def ruler_room(self) -> bool:
        """The map pane has room for the rulers: the big map, or the pane at a window bigger than the smallest."""
        cols, rows = self.window_size()
        return self.fight.expanded or (cols >= RULER_MIN[0] and rows >= RULER_MIN[1])

    def map_pick(self, cell: tuple[int, int]) -> None:
        """Enter or a click on the map: the cell becomes the destination (or the away cell with w)."""
        if self.fight.over or not self.fight.panes_up():
            return None
        if self.fight.map_picked(tuple(cell)):  # the app's own use of the cell (a peaceful place: a free move)
            return None
        if self.fight.away_mode:
            self.fight.away, self.fight.away_mode = tuple(cell), False
            self.refresh_map()
            return self.fight.actions.update_detail()
        if self.fight.then_mode:
            a = self.fight.selected_action()
            self.fight.then = None if tuple(cell) == self.action_cell(a) else tuple(cell)
            self.fight.then_mode = False
            self.fight.actions.rebuild_actions()
            if self.fight.expanded:
                self.set_expanded(on=False)
            return None
        if self.aiming():  # an area action highlighted: the cell is its aim (a spread one's: each shell's in turn)
            return self.aim_pick(tuple(cell))
        who = R.occupant(tuple(cell), self.fight.chars, besides=self.fight.actor)
        if who is None or not self.fight.actions.pick_hit(who):  # (a spread action's next blow goes to them)
            self.fight.dest = None if tuple(cell) == R.position(self.fight.actor) else tuple(cell)
            self.fight.away = None
            self.fight.actions.rebuild_actions()  # every action judged from there
            if self.fight.expanded:  # picked on the big map: back to the panes, the window showing the destination
                self.set_expanded(on=False)
        return None

    def aim_pick(self, cell: tuple) -> None:
        """map_pick() while aiming: the cell is the aim, or for a `spread` area the next shell's until each has one.

        A pick after the last shell's aims the first again (the shells start over).
        """
        a = self.fight.selected_action()
        if Q.spread(a) and self.fight.aim is not None and len(self.fight.shells) < Q.hits(a) - 1:
            self.fight.shells.append(cell)
        else:
            self.fight.aim, self.fight.shells = cell, []
        self.fight.actions.rebuild_actions()
        if self.fight.expanded and not (Q.spread(a) and len(self.fight.shells) < Q.hits(a) - 1):
            self.set_expanded(on=False)

    def map_clear(self) -> None:
        """Esc on the map: stay (or let the engine pick where to slip away to)."""
        if self.fight.over or not self.fight.panes_up():
            return
        view = self.map_view()
        if self.fight.away_mode:
            self.fight.away_mode, self.fight.away = False, None
        elif self.fight.then_mode:
            self.fight.then_mode, self.fight.then = False, None
        elif self.aiming():
            self.fight.aim, self.fight.shells = None, []
        else:
            self.fight.dest, self.fight.away = None, None
        view.cursor = R.position(self.fight.actor)
        self.fight.actions.rebuild_actions()
        if self.fight.expanded:
            self.set_expanded(on=False)

    def map_blurred(self) -> None:
        """The map lost the focus: picking the away cell or the second destination ends."""
        if self.fight.away_mode:  # leaving the map ends picking the away cell
            self.fight.away_mode = False
        self.fight.then_mode = False  # ... and the second destination

    def actor_cell(self) -> tuple | None:
        """Where the map's c recentres: the actor (nobody's turn yet: None)."""
        if self.fight.over or not self.fight.order or not self.fight.turn_no:
            return None
        return R.position(self.fight.actor)

    def fighter_cells(self) -> list:
        """The cells [ and ] go through: everyone on the map, in initiative order."""
        return [R.position(self.fight.by_id(n)) for n in self.fight.order if R.on_grid(self.fight.by_id(n))]

    def set_expanded(self, *, on: bool) -> None:
        """`M`: the map takes the whole screen, or comes back to its pane.

        M: the map takes the whole screen (the panes, controls, log and table hidden; the map focused), or comes
        back to its pane. The window is fitted again, around the cursor going in and the destination coming out.
        """
        view = self.map_view()
        if view is None or self.fight.expanded == on:
            return
        self.fight.expanded = on
        self.fight.show_expanded(on=on)
        self.fight.fit_map()
        self.fit_window()
        if on:
            view.focus()
            self.fight.after_refresh(
                self.fight.log_strip.redraw_strip
            )  # the strip comes in at the bottom of the newest lines
            cell = view.cursor or self.fight.dest or self.actor_cell()
            if cell is not None:
                view.window.centre_on(cell)
        else:
            view.overview = False
            if (cell := self.fight.dest or view.cursor or self.actor_cell()) is not None:
                view.reveal(cell)
            if not view.display and self.fight.has_focus("map"):
                self.fight.part("actions").focus()
        self.refresh_map()

    def show_map(self, *, on: bool) -> None:
        """m: the map pane shown or hidden; the layout follows (without it the panels share the width).

        Hidden, it isn't tall any more: shown again it comes back in its pane, beside the panels.
        """
        self.fight.map_shown = on
        if not on:
            self.fight.map_tall = False
        self.fight.fit_map()

    def set_tall(self, *, on: bool) -> None:
        """M's step: the map takes the turn panel's and the details' columns (both hidden), or gives them back.

        The window is fitted to the bigger pane, the destination or the cursor kept in view.
        """
        view = self.map_view()
        if view is None or self.fight.map_tall == on:
            return
        self.fight.map_tall = on
        self.fight.fit_map()
        if view.window is not None and (cell := self.fight.dest or view.cursor or self.actor_cell()) is not None:
            view.reveal(cell)
        self.refresh_map()

    def follow_actor(self) -> None:
        """At the start of a turn the window centres on the actor.

        At the start of a turn the window centres on the actor: always for a fighter the user plays (they must see
        them), for an AI-played one only while the map follows (c), so a user looking elsewhere isn't pulled away.
        """
        view = self.map_view()
        if view is None or view.window is None or not R.on_grid(self.fight.actor):
            return
        if R.fid(self.fight.actor) not in self.fight.auto or view.follow:
            view.window.centre_on(R.position(self.fight.actor))

    def turn_callouts(self, ev: Outcome, actor: dict, a: dict | None = None) -> list:
        """The callouts of a played turn (mapview.callout_specs(), not yet placed).

        The callouts of a played turn (mapview.callout_specs(), not yet placed): with callouts on and the map
        showing; the actor's and the target's cells as they ended (a body where it fell), the hit in the actor's
        side colour.
        """
        view = self.map_view()
        if (
            not self.fight.callouts
            or view is None
            or not view.display
            or self.fight.covered()
            or not (self.fight.expanded or self.fight.pane_shown())
        ):
            return []

        def cell(fid: str | None) -> tuple | None:
            c = next((x for x in self.fight.chars if R.fid(x) == fid), None)
            if c is None:
                return None
            return R.position(c) or (tuple(R.st(c)["died_at"]) if R.st(c).get("died_at") else None)

        colour = side_color(actor, self.fight.sides, self.fight.side_colors, palette_of(self.fight.tileset))
        cells = {R.fid(c): cell(R.fid(c)) for c in self.fight.chars}  # every other one the turn struck
        return callout_specs(ev, cell(R.fid(actor)), cell(ev.target), colour, a, cells=cells)

    def animates(self) -> bool:
        """A played turn is animated: motion on (Z, --motion) and the map pane showing."""
        if not self.fight.motion or self.fight.covered():
            return False
        view = self.map_view()
        return view is not None and view.display and (self.fight.expanded or self.fight.pane_shown())

    def motion_playing(self) -> bool:
        """A turn is being animated on the map."""
        view = self.map_view() if self.fight.is_running else None
        return view is not None and view.playing

    def finish_motion(self) -> bool:
        """Finish a running animation at once (the real state drawn, the turn going on). False when none runs."""
        view = self.map_view() if self.fight.is_running else None
        return view is not None and view.finish_motion()

    def cycle_overlays(self) -> None:
        """The map's next overlays (OVERLAYS), said in a toast and the sub-title, and drawn."""
        self.fight.overlays = OVERLAYS[(OVERLAYS.index(self.fight.overlays) + 1) % len(OVERLAYS)]
        self.fight.notify("Map overlays: " + (" + ".join(self.fight.overlays) or "off"))
        self.fight.update_subtitle()
        if self.fight.panes_up():
            self.fit_window()
            self.fight.board.refresh_map()

    def window_size(self) -> tuple[int, int]:
        """The map pane's window (cols, rows of cells): as many as the pane's content holds."""
        return self.fight.layout()["window"]

    def fit_window(self) -> bool:
        """The map's window: in the pane, or the whole screen with M.

        The map's window: in the pane, the fixed cols x rows of window_size() (a map smaller than that drawn whole,
        centred in the frame through `pad`; the overview gets the frame's characters); the whole screen with M (the
        full legend and the off-screen line come out of its rows). True when the window changed.
        """
        view = self.fight.board.map_view()
        if view is None or view.grid is None or view.window is None or not self.fight.screen_size()[0]:
            return False
        view.window.loosen(on=self.shows_3d())
        if self.opening and view.window.loose:  # a fight opened in 3D: a map that fits the pane fills it
            self.opening = False
            view.fitted = self.whole_at(view, view.zoom)
        if view.fitted and not self.fitting:
            view.zoom = self.fit_zoom(view)
        w, h = self.fight.screen_size()
        before = (view.window.key(), view.frame, view.pad, view.ruler)
        rw = int(
            self.fight.rulers and self.fight.board.ruler_room()
        )  # the rulers take a cell column (2 characters) and a line
        view.ruler = (2 * rw, rw)
        z = view.zoom  # a zoomed map: fewer, bigger cells in the same room (the web draws them `z` times bigger)
        if self.fight.expanded:
            cols, rows = (
                max(1, int((w - 4) // 2 / z)),
                max(1, int((h - 4 - self.fight.log_strip.strip_rows()) / z)),
            )  # header, footer, border, strip
            width = max(2 * min(cols, self.fight.grid["w"]), 24)
            lines = legend_text(
                self.fight.grid,
                self.fight.chars,
                self.fight.sides,
                dict(self.fight.side_colors),
                width,
                objects=self.fight.session.state.ground,
                tileset=self.fight.tileset,
                overlays=self.fight.overlays,
                level=view.level,
            ).plain
            spare = lines.count("\n") + 1 + 1  # the legend, and a line for the fighters off screen
            view.window.fit(self.fight.grid, max(1, cols - rw), max(1, rows - spare - rw))
            view.budget = (2 * cols, max(1, rows - 1 - (lines.count("\n") + 1)))  # the overview's hint, the legend
            view.frame, view.pad = None, (0, 0)
        else:
            cols, rows = self.window_size()
            cols, rows = max(1, int(cols / z)), max(1, int(rows / z))
            view.window.fit(self.fight.grid, cols - rw, rows - rw)
            view.budget = (2 * cols, rows)
            view.frame = (cols, rows)
            flat = view.window.strict()
            view.pad = (cols - flat.cols - rw, (rows - flat.rows - rw) // 2)
        return (view.window.key(), view.frame, view.pad, view.ruler) != before

    fitting = False  # whole_at() is trying a zoom through fit_window()
    opening = True  # no view or zoom chosen yet: a fight opened in 3D fits its map (fit_window())

    def whole_at(self, view: MapState, zoom: float) -> bool:
        """At `zoom` the window has room for the whole map (or level); the view's zoom is put back."""
        was, self.fitting = view.zoom, True
        view.zoom = zoom
        try:
            self.fit_window()
            return view.window.cols >= view.grid["w"] and view.window.rows >= view.window.h
        finally:
            view.zoom, self.fitting = was, False

    def fit_zoom(self, view: MapState) -> float:
        """The biggest zoom (FIT_MIN to ZOOMS' last, in FIT_STEP) at which the window holds the whole map (or level)."""

        def whole(z: float) -> bool:
            return self.whole_at(view, z)

        def at(k: int) -> float:
            return round(k * FIT_STEP, 2)

        lo, hi = round(FIT_MIN / FIT_STEP), round(ZOOMS[-1] / FIT_STEP)
        if whole(at(hi)):
            return at(hi)
        while hi - lo > 1:  # whole(lo) is taken as true: a map too big even at FIT_MIN is drawn at FIT_MIN
            mid = (lo + hi) // 2
            lo, hi = (mid, hi) if whole(at(mid)) else (lo, mid)
        return at(lo)

    def zoomed(self) -> None:
        """The map's zoom changed (MapZoomed): its window fitted again, the cursor (else the actor) kept in view."""
        view = self.map_view()
        if view is None or view.window is None:
            return
        self.opening = False
        self.fit_window()
        kept = view.window.loose and not view.follow and not view.fitted  # 3D, panned by the player: zoomed in place
        if not kept and (cell := view.cursor or self.fight.dest or self.actor_cell()) is not None:
            view.window.centre_on(cell)
        self.refresh_map()

    def input_seen(self) -> None:
        """A key or a click (the host tells): a running animation finishes and the turn's callouts go."""
        if self.fight.board.motion_playing():
            self.fight.board.finish_motion()
        view = self.fight.board.map_view() if self.fight.is_running else None
        if view is not None and view.held:
            view.clear_callouts()  # any key or click clears the turn's callouts
