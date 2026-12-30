"""The fight screen's map pane: Board, what the map shows and what a pick on it does.

The map pane is the fight's part `map` (its MapState's fields, the drawn text, the titles, `focus()`, `display`); Board
draws it, once while nothing it shows changes (MapKey; refresh_map(): the fight, the selection's shading, the
destination, the path and the overlays), answers its hover and keys (describe_cell(), map_pick(), map_clear()) and holds
the turn's cells: the destination, the away cell and the move after the action (to_for(), then_for(), shade_cells(),
away_cells()) and the turn's motion and callouts. The fight's state (the fighters, the
selection, the cells picked) is the fight's.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, NamedTuple

from fights.engine import ai as AI
from fights.engine import marks as MK
from fights.engine import playout as PO
from fights.engine import resolve as R
from fights.engine import rips as RP
from fights.engine import settings as SET
from fights.engine.state import copy_status
from fights.engine.steps import query as Q
from fights.present.fight.keys import MAP
from fights.present.kit import LEVEL_MARK
from fights.present.map.describe import describe_cell
from fights.present.map.layers import calls_of, ground_layers, layered, remember_sides, solid_field
from fights.present.fight.text import is_self
from fights.present.map.draw import (
    OVERLAYS,
    callout_specs,
    fog_of,
    map_text,
    area_overlay,
    overlay_for,
    palette_of,
    Previews,
    push_cells,
    seen_below,
    seen_cells,
    side_color,
    sight_line,
    terrain_mark,
    Viewport,
    with_rows,
)
from fights.present.keys import title_with_key
from fights.present.map.state import FOLLOW, TURN

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

    from rich.text import Text

    from fights.engine.events import Outcome
    from fights.present.fight.owner import Fight
    from fights.present.map.draw import Frame, Look
    from fights.present.map.state import MapState


APART_CELLS = PO.APART_CELLS  # cells: fighters this far apart (or farther) are out of each other's reach

SIGHT_MEMO = 64  # sight overlays the map pane remembers (emptied when it holds more)


class Same:
    """A value a MapKey compares by identity, held so that no later one takes its place in memory.

    For what is replaced whole and never changed in place: the fight's state, the grid, a memo's result.
    """

    __slots__ = ("value",)

    def __init__(self, value: object) -> None:
        """Hold `value`."""
        self.value = value

    def __eq__(self, other: object) -> bool:
        """The very same value."""
        return isinstance(other, Same) and other.value is self.value

    def __hash__(self) -> int:
        """The value's identity."""
        return id(self.value)


class MapKey(NamedTuple):
    """Everything the map's text, its bare floor and its layers are drawn from (Board.map_key()).

    An equal key draws the same map, so nothing is drawn again. An input map_text() or ground_layers() gains goes here
    too: tests/test_map_draw.py ("Never stale") compares every map sent with one drawn afresh.
    """

    state: Same  # the fight's state: the fighters, the ground, the marks, the spills, the spent traps
    grid: Same
    before: Same  # the state before the last change: the fresh marks
    actor: str | None
    sides: tuple
    colors: tuple
    auto: frozenset
    shade: frozenset
    foot: int
    dest: tuple | None
    away: tuple | None
    previews: Previews
    controls: tuple
    overlays: tuple  # the O overlays on (the cells they tint and dim follow from the state and the actor)
    area: tuple | None  # the highlighted area's cells and whom it catches
    lying: tuple  # the side each one lying fell to
    layers: bool
    tileset: object
    fog_phase: float
    motion: int  # the motion playing (0: none): its effects, frames and the previews it was chosen with
    gore: tuple  # settings.json's gore settings, and the tears'


KEYS_KEPT = 2  # the MapKeys whose levels' keys are kept: the text's (no paths in it) and the layers'


class Board:
    """The map pane's logic: drawing it, the cells of the turn, picks on it, the big map, motion and callouts."""

    def __init__(self, fight: Fight) -> None:
        """Set up the map pane's logic for `fight` (the app holds the fight and the selection)."""
        self.fight = fight
        self.dest_only = False  # shade_cells_for_dest(): the free move's reach, not an aim
        self.sides: dict[str, int] = {}  # web-lying-labels: {fighter id: the side they fell to}, while they lie
        self.turn_paths: tuple = ()  # the previews the turn playing was chosen with (Previews.paths(), do_action())
        self.drawn: dict[int, tuple] = {}  # {level: (its key, the text, the bare floor)}: the map as last drawn
        self.laid: dict[tuple, tuple] = {}  # {(a map's id, its level): (its key, map_layers())}: as last cut
        self.keyed: list[tuple] = []  # [(a MapKey, {level: level_key()})]: the levels' keys of the last KEYS_KEPT
        self.framed: tuple = (None, {})  # (the motion, {(level, frame_key()): drawn}): the frames drawn for it

    def setup_view(self) -> None:
        """The map pane on the fight's map, its hooks wired."""
        view = self.fight.part("map")
        view.grid = self.fight.grid
        view.map_id = str(self.fight.session.folder or id(self.fight.session))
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
        actor = self.turn_fighter(chars)
        shown = view.frame_now if view.playing and scene is None else None  # a turn being animated
        if shown is not None:
            scene = chars  # no selection, preview or shading while it plays: the turn is over
        self._map_home(view, actor, scene)
        if live and shown is None:
            self._draw_changed(view, chars, actor)
            view.draws = {z: self.drawn[z][1:] for z in view.levels}
        elif shown is not None:  # a motion's frame: a level it doesn't touch is drawn once for them all
            if self.framed[0] != view.motion:
                self.framed = (view.motion, {})
            kept = self.framed[1]
            for z in view.levels:
                of = (z, self.frame_key(shown, chars, z))
                if of not in kept:
                    kept[of] = self._map_drawn(view, chars, actor, z=z, scene=scene, shown=shown)
                view.draws[z] = kept[of]
        else:  # a dry run's scene: drawn for itself
            view.draws = {z: self._map_drawn(view, chars, actor, z=z, scene=scene, shown=shown) for z in view.levels}
        view.border_title = title_with_key(MAP, title=self.map_title(view))  # the map's name and its key (m)
        view.fog_clock(on=self.fog_shown())
        if live and (shown is not None or self.fight.roster_flashed):
            self.fight.roster.refresh_roster()  # the target's lines flash with the frame's flash on their cell
        view.border_subtitle = self._map_subtitle(view, note)

    def _draw_changed(self, view: MapState, chars: list, actor: dict | None) -> None:
        """refresh_map(): draw the levels whose text changed since they were last drawn (`drawn`)."""
        key = self.map_key(view, actor)
        if key.layers:  # the browser draws the previews' paths: the text has only a push's arrow
            key = key._replace(previews=Previews(arrow=key.previews.arrow))
        for z in view.levels:
            of = self.level_key(key, z, actor)
            if z in self.drawn and self.drawn[z][0] == of:
                continue
            rows = self.shaded_rows(of, z)
            text, floor = self._map_drawn(view, chars, actor, z=z, scene=None, shown=None, rows=rows)
            if rows is not None:
                _, old, old_floor = self.drawn[z]
                text = with_rows(old, text, rows.start)
                floor = floor and with_rows(old_floor, floor, rows.start)
            self.drawn[z] = (of, text, floor)

    def shaded_rows(self, key: object, z: int) -> range | None:
        """The rows to draw again when `key` differs from what level `z` was drawn from only by its shading.

        None: draw it all (another change, or a map with levels). A figure takes the look of any of its cells, so the
        rows go as far as the biggest one reaches past the cells changed.
        """
        old = self.drawn[z][0] if z in self.drawn else None
        if not isinstance(key, MapKey) or not isinstance(old, MapKey) or old._replace(shade=key.shade) != key:
            return None
        ys = [y for _, y in old.shade ^ key.shade]
        reach = max((R.foot(c) for c in self.fight.chars), default=1) - 1
        return range(max(0, min(ys) - reach), min(self.fight.grid["h"], max(ys) + reach + 1))

    def _map_drawn(
        self,
        view: MapState,
        chars: list,
        actor: dict | None,
        *,
        z: int,
        scene: list | None,
        shown: Frame | None,
        rows: range | None = None,
    ) -> tuple[Text, Text | None]:
        """refresh_map(): level `z`'s text, and the same drawn bare for the 3D view (its floor), None without layers.

        The floor has the frame's flashes and glyphs while a motion's frames are drawn (map-3d-motion). `rows`: only
        those rows of a map without levels (shaded_rows()).
        """
        with view.at_level(z):
            win = view.shown
            if rows is not None:
                win = Viewport(0, rows.start, win.w, len(rows), w=win.w, h=win.h)
            text = self._map_grid(view, chars, actor, scene=scene, shown=shown, window=win)
            floor = (
                self._map_grid(view, chars, actor, scene=scene, shown=shown, window=win, bare=True)
                if self.layers()
                else None
            )
        return text, floor

    def shows_on(self, z: int) -> Callable[[tuple[int, int]], bool]:
        """Whether an engine cell shows on level `z`: its own, one seen through open air, one hung over from above."""
        grid = self.fight.grid
        step = grid["h"] + 1

        def shows(cell: tuple[int, int]) -> bool:
            on = cell[1] // step
            if on == z:
                return True
            here = (cell[0], cell[1] + (z - on) * step)
            return here in grid["cells"] if on > z else seen_below(here, grid) == tuple(cell)

        return shows

    def level_key(self, key: MapKey, z: int, actor: dict | None) -> object:
        """What level `z` is drawn from, of all the map's (`key`): equal while nothing that shows on it changed.

        A map with one level has the whole key. With an overlay on, too: what it tints follows from everyone.
        """
        f = self.fight
        if not R.leveled(f.grid):
            return key
        kept = next((levels for made, levels in self.keyed if made == key), None)
        if kept is None:
            kept = {}
            self.keyed = [*self.keyed[1 - KEYS_KEPT :], (key, kept)]
        if z not in kept:
            kept[z] = key if key.overlays else self._level_key(key, z, actor)
        return kept[z]

    def _level_key(self, key: MapKey, z: int, actor: dict | None) -> tuple:
        """level_key() of a map with levels: the fields of `key` that aren't about cells, and what shows on `z`."""
        f, shows = self.fight, self.shows_on(z)
        state = f.session.state
        step = f.grid["h"] + 1

        def cells(some: Iterable | None) -> tuple:
            return tuple(sorted(tuple(x) for x in some or () if shows(tuple(x))))

        who = []
        for c in f.chars:
            at = R.cells_of(c) if R.on_grid(c) else [tuple(x) for x in [R.st(c).get("died_at")] if x]
            if not (here := cells(at)):
                continue
            above = all(x[1] // step > z for x in here)  # only the mark under them
            who.append((R.fid(c), here, R.dead(c) if above else copy_status(R.st(c))))
        near = [any(shows((x, y)) for x, y in path) for _, path in key.previews.paths()]
        before = f.session.marks_before()
        made = len(state.marks) if before is None else len(before)  # the ones past it are fresh
        marks = [(i >= made, m) for i, m in enumerate(state.marks) if m.get("at") and shows(tuple(m["at"]))]
        mine = {w[0] for w in who}
        return (
            key.grid,
            key.sides,
            key.colors,
            key.layers,
            key.tileset,
            key.fog_phase,
            key.motion,
            key.gore,
            tuple(c["name"] for c in f.chars),
            who,
            key.actor if key.actor in mine else None,
            key.auto & mine,
            tuple(x for x in key.lying if x[0] in mine),
            cells(key.shade),
            cells([x for x in (key.dest,) if x]),
            cells([x for x in (key.away,) if x]),
            key.foot if actor is not None and (key.dest or key.away) else 1,
            cells(key.controls),
            None if key.area is None else (cells(key.area[0]), [i for i in key.area[1] if i in mine]),
            key.previews if any(near) or (key.previews.arrow and cells(key.previews.arrow[0])) else None,
            [o for o in state.ground if o.get("at") and shows(tuple(o["at"]))],
            marks,
            [s for s in state.spills if s.get("at") and shows(tuple(s["at"]))],
            repr(f.traps),
            MK.round_of(state),
            [(R.fid(c), RP.rips_of(R.st(c))) for c in f.chars if layered(c)],  # a shoe may lie on another's level
        )

    def frame_key(self, frame: Frame, chars: list, z: int) -> tuple:
        """What of a motion's `frame` shows on level `z`: whom it moves there or away, its glyphs and flashes there."""
        if not R.leveled(self.fight.grid):
            return (id(frame),)
        shows = self.shows_on(z)
        own = {R.fid(c): R.position(c) for c in chars if R.on_grid(c)}
        moved = tuple(
            (i, tuple(at)) for i, at in frame.fighters.items() if shows(tuple(at)) or (i in own and shows(own[i]))
        )
        glyphs = tuple((x, v) for x, v in frame.glyphs.items() if shows(tuple(x)))
        return moved, glyphs, tuple((x, v) for x, v in frame.flash.items() if shows(tuple(x)))

    def map_key(self, view: MapState, actor: dict | None) -> MapKey:
        """What the map is drawn from now (MapKey)."""
        f = self.fight
        before, _ = f.session.last_change()
        area = self.area_preview() if actor is not None else None
        return MapKey(
            state=Same(f.session.state),
            grid=Same(f.grid),
            before=Same(before),
            actor=None if actor is None else R.fid(actor),
            sides=tuple(f.sides.items()) if f.sides else (),
            colors=tuple(f.side_colors.items()) if f.side_colors else (),
            auto=frozenset(f.auto),
            shade=frozenset(view.shade),
            foot=self.foot(actor),
            dest=f.dest,
            away=f.away,
            previews=self.previews(),
            controls=self.aim_controls(f.chars) if actor is not None and self.layers() else (),
            overlays=tuple(f.overlays),
            area=None if area is None else (tuple(area[0]), tuple(R.fid(c) for c in area[1])),
            lying=tuple(self.lying_sides(f.chars).items()) if self.layers() else (),
            layers=self.layers(),
            tileset=f.tileset if isinstance(f.tileset, str | None) else Same(f.tileset),
            fog_phase=view.fog_phase,
            motion=view.motion if view.playing else 0,
            gore=(
                *(SET.gore(), SET.gore_overkill(), SET.gore_most_covered(), SET.gore_spare_face()),
                *(SET.tearing(), SET.shoes_slip()),
            ),
        )

    def foot(self, actor: dict | None) -> int:
        """The side of the square the cursor and the destination cover: where a big mover lands, whole."""
        return R.foot(actor) if actor is not None and not self.aiming() else 1

    def map_fog(self) -> dict | None:
        """The fog the fight's map is drawn with (fog_of()): its scenario's over its map's."""
        return fog_of(self.fight.grid, self.fight.scenario_record())

    def fog_shown(self) -> bool:
        """The map has fog and shows (the pane or the big map): its clock runs.

        Never for a host that draws the fog itself (`layers`): its client moves it on its own clock.
        """
        if self.layers():
            return False
        return bool(self.map_fog())

    def layers(self) -> bool:
        """The host's client draws the marks and the fog as layers of its own (web-ground-layers)."""
        return bool(getattr(self.fight, "layers", False))

    def map_layers(self, view: MapState, chars: list) -> dict | None:
        """The ground layers (ground_layers()) of the level `view` is at, None for a host that doesn't draw them.

        (With no map picked, too.) Cut again only when what shows on that level changed (level_key()). Their `paths`
        are the turn's previews (previews()), none while a motion plays: the text then holds only a push's arrow of
        them (web-path-lines). While it plays, the previews the turn was chosen with go with its frames (`path_frames`).
        """
        shown = view.shown
        if not self.layers() or shown is None:
            return None
        actor = self.turn_fighter(chars)
        with R.seen_traps(self.fight.traps):
            of = (view.id, shown.level)
            key = self.level_key(self.map_key(view, actor), shown.level, actor)
            kept = self.laid.get(of)
            if kept is None or kept[0] != key:
                kept = self.laid[of] = (key, self._map_cut(view, chars, shown))
        calls = calls_of(view.shown_callouts(), (0, -shown.y0), (shown.y0, shown.y0 + shown.rows))
        return kept[1] | {"calls": calls}

    def turn_fighter(self, chars: list) -> dict | None:
        """The fighter of `chars` whose turn it is (None: nobody's)."""
        if self.fight.over or not self.fight.order or not self.fight.turn_no:
            return None
        return next((c for c in chars if R.fid(c) == self.fight.order[self.fight.turn]), None)

    def _map_cut(self, view: MapState, chars: list, shown: Viewport) -> dict:
        """map_layers(): the layers of the level `shown`, cut afresh (all but the held callouts)."""
        band = range(shown.y0, shown.y0 + shown.rows)

        def on(paths: Iterable) -> list:
            """The paths with a cell on the level (each sent whole)."""
            return [p for p in paths if shown.levels == 1 or any(y in band for _, y in p[1])]

        return {
            "solids": solid_field(self.fight.grid, self.fight.tileset, shown, (0, -shown.y0)),
            **ground_layers(
                self.fight.grid,
                chars,
                self.fight.session.state.marks,
                shown,
                fog=self.map_fog(),
                tileset=self.fight.tileset,
                anim=view.anim if view.playing else (),
                spills=self.fight.session.state.spills,
                before=self.fight.session.marks_before(),
                round_no=MK.round_of(self.fight.session.state),
                sides=self.lying_sides(chars),
                paths=() if view.playing else on(self.previews().paths()),
                turn_paths=on(self.turn_paths) if view.playing else (),
                look=(self.fight.sides, self.fight.side_colors, palette_of(self.fight.tileset)),
                actor=self.turn_actor() if view.playing else None,
            ),
        }

    def turn_actor(self) -> str | None:
        """The id of the actor of the change shown (the session's last: the turn a motion plays), None: no turn."""
        _, entry = self.fight.session.last_change()
        actor = (entry or {}).get("command", {}).get("actor")
        return actor if isinstance(actor, str) else None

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
        """The map pane's title: the map's name, where the browser adds the level shown ("Loft · the mezzanine")."""
        return self.fight.grid["name"] + ("" if view.level is None else LEVEL_MARK)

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
            here = view.level is None or view.level_of(view.home or (0, 0)) == view.level
            view.cursor = view.home if view.home in view.shade and here else None

    def _map_grid(
        self,
        view: MapState,
        chars: list,
        actor: dict | None,
        *,
        scene: list | None,
        shown: Frame | None,
        window: Viewport | None,
        bare: bool = False,
    ) -> Text:
        """refresh_map(): the cells of `window`, on the level shown (`bare`: the 3D view's floor)."""
        return map_text(
            self.fight.grid,
            chars,
            sides=self.fight.sides,
            colors=self.fight.side_colors,
            actor=actor,
            auto=self.fight.auto,
            shade=view.shade,
            dest=None if scene is not None else self.fight.dest,
            away=None if scene is not None else self.fight.away,
            objects=self.fight.session.state.ground,
            window=window,
            tileset=self.fight.tileset,
            overlay=self.map_overlay(actor, chars),
            marks=None if scene is not None else self.previews().marks(arrow_only=self.layers()),
            frame=shown,
            ground_marks=() if self.layers() else self.fight.session.state.marks,
            fog=None if self.layers() else self.map_fog(),
            fog_phase=view.fog_phase,
            floor_flag=self.layers(),
            foot=self.foot(actor),
            controls=self.aim_controls(chars) if scene is None and actor is not None and self.layers() else (),
            bare=bare,
        )

    def _map_subtitle(self, view: MapState, note: str) -> str:
        """refresh_map(): the line under the map: the note, the cursor's cell, the move."""
        if note:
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
        return sub

    def describe_cell(self, cell: tuple[int, int], *, short: bool = False) -> str | None:
        """The words for a cell of the map: the hover tooltip (`short`: the cursor's line), from the fight's fields."""
        f = self.fight
        return describe_cell(f.grid, cell, f.chars, f.session.state.ground, f.traps, f.side_label, short=short)

    def map_overlay(self, actor: dict | None, chars: list) -> Callable[[tuple[int, int]], Look | None] | None:
        """The map's overlay hook for the active overlays (ctrl+k o).

        The map's overlay hook for the active overlays (ctrl+k o): the threat tint of the actor's enemies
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
            self.fight.panes_back()
            return None
        if self.aiming():  # an area action highlighted: the cell is its aim (a spread one's: each shell's in turn)
            return self.aim_pick(tuple(cell))
        who = R.occupant(tuple(cell), self.fight.chars, besides=self.fight.actor)
        if who is None or not self.fight.actions.pick_hit(who):  # (a spread action's next blow goes to them)
            self.fight.dest = None if tuple(cell) == R.position(self.fight.actor) else tuple(cell)
            self.fight.away = None
            self.fight.actions.rebuild_actions()  # every action judged from there
            self.fight.panes_back()  # picked on the big map: back to the panes, the destination in view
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
        if not (Q.spread(a) and len(self.fight.shells) < Q.hits(a) - 1):
            self.fight.panes_back()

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
        self.fight.panes_back()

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

    def follow_actor(self) -> None:
        """At the start of a turn the window centres on the actor.

        At the start of a turn the window centres on the actor: always for a fighter the user plays (they must see
        them), for an AI-played one only while the map follows (c), which the browser knows, so a user looking
        elsewhere isn't pulled away.
        """
        view = self.map_view()
        if view is not None and R.on_grid(self.fight.actor):
            view.look(R.position(self.fight.actor), FOLLOW if R.fid(self.fight.actor) in self.fight.auto else TURN)

    def turn_callouts(self, ev: Outcome, actor: dict, a: dict | None = None) -> list:
        """The callouts of a played turn (mapview.callout_specs(), not yet placed).

        The callouts of a played turn (mapview.callout_specs(), not yet placed): with callouts on and the map
        showing; the actor's and the target's cells as they ended (a body where it fell), the hit in the actor's
        side colour.
        """
        view = self.map_view()
        if not self.fight.callouts or view is None or not self.fight.map_seen():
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
        return bool(self.fight.motion) and self.map_view() is not None and self.fight.map_seen()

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
            self.fight.board.refresh_map()

    def input_seen(self) -> None:
        """A key or a click (the host tells): a running animation finishes and the turn's callouts go."""
        if self.fight.board.motion_playing():
            self.fight.board.finish_motion()
        view = self.fight.board.map_view() if self.fight.is_running else None
        if view is not None and view.held:
            view.clear_callouts()  # any key or click clears the turn's callouts
