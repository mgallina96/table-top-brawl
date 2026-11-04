"""The editor's world form, as the tests and the recipes read it: views over the presenter's world area.

The form itself is the editor presenter's (`fights.present.editor.wdform.WorldArea`, drawn by the adapter in
Textual and by the web host in a browser); its model is `fights.present.editor.worlds` (re-exported here). What is
left are the old calls (`app.world_form`: `WorldFormView`, its `placer`) and the pickers' names (the presenters, so
`isinstance(app.screen, MapFilePickScreen)` holds).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar

from fights.present.editor import wdform as WF
from fights.present.editor.worlds import (  # re-exported: the world form's model (fights.present.editor)
    BROKEN,
    ENTRY_FIELDS,
    FAR_MAP_PICK,
    KEEP_BLANK,
    KEYS_HELP,
    MAP_FILE_PICK,
    MARKING,
    NO_FILE,
    NUMBER_FIELDS,
    PARTICIPANT_PICK,
    PICKS,
    PLACE_FIELDS,
    PLACER_HELP,
    PLACER_MAX_H,
    ROAD_ENDS,
    ROAD_FIELDS,
    ROAD_NUMBERS,
    SIDE_W,
    STEP_SCENARIO_PICK,
    TEXT_FIELDS,
    XY,
    ZONE_LEN,
    cells_text,
    check_new,
    entries_of,
    entry_label,
    free_id,
    groups_of,
    link_of,
    map_doc,
    map_file_rows,
    map_name,
    marks_on,
    name_taken,
    number,
    objects_of,
    parse_cells,
    person_label,
    scenario_doc,
    scenario_name,
    scenario_rows,
    sheet_owner,
    summary_text,
    to_value,
    unplaced,
    valid_zone,
    world_ids,
    world_named,
    world_problems,
)
from fights.ui.editor.views import AreaView, MapStateView

if TYPE_CHECKING:
    from collections.abc import Callable

__all__ = [
    "BROKEN", "ENTRY_FIELDS", "FAR_MAP_PICK", "KEEP_BLANK", "KEYS_HELP", "MAP_FILE_PICK", "MARKING", "NO_FILE",
    "NUMBER_FIELDS", "PARTICIPANT_PICK", "PICKS", "PLACER_HELP", "PLACER_MAX_H", "PLACE_FIELDS", "ROAD_ENDS",
    "ROAD_FIELDS", "ROAD_NUMBERS", "SIDE_W", "STEP_SCENARIO_PICK", "TEXT_FIELDS", "XY", "ZONE_LEN", "FarMapPickScreen",
    "MapFilePickScreen", "WorldFormView", "WorldPlacerView", "cells_text", "check_new", "entries_of", "entry_label",
    "free_id", "groups_of", "link_of", "map_doc", "map_file_rows", "map_name", "marks_on", "name_taken", "number",
    "objects_of", "parse_cells", "person_label", "scenario_doc", "scenario_name", "scenario_rows", "sheet_owner",
    "summary_text", "to_value", "unplaced", "valid_zone", "world_ids", "world_named", "world_problems",
]  # fmt: skip

MapFilePickScreen = WF.MapFilePickPresenter  # an overworld map's file: the presenter (what app.screen is)
FarMapPickScreen = WF.FarMapPickPresenter  # a road's far map


class WorldPlacerView(MapStateView):
    """The world placer (`app.world_form.placer`) as the old WorldPlacer was read: its MapState and the form's.

    `marks`, `start`, `selected`, `marking`, `rows` and `empty` are the world area's (what it draws); the rest
    (cursor, anchor, grid, window, ...) the placer's MapState.
    """

    AREA: ClassVar[tuple[str, ...]] = ("marks", "start", "selected", "marking", "rows", "empty")

    def __init__(self, app: object) -> None:
        """The placer of `app`'s world form."""
        super().__init__(app, app.ed, WF.PLACER)  # type: ignore[attr-defined]

    @property
    def area(self) -> WF.WorldArea:
        """The world form."""
        return self.app.ed.world_area  # type: ignore[attr-defined]

    def __getattr__(self, name: str) -> object:
        """The form's layers, else the map's state."""
        if name in self.AREA:
            return getattr(self.area, name)
        return getattr(self.state, name)

    def __setattr__(self, name: str, value: object) -> None:
        """The form's layer or the map's state set, drawn again."""
        if name in self.AREA:
            setattr(self.area, name, value)
            self.app.redraw()  # type: ignore[attr-defined]
            return
        super().__setattr__(name, value)

    def hint(self) -> str:
        """The hint line above the placer."""
        s = self.state
        return WF.WP.placer_hint(s.cursor, s.anchor, self.area.marking)  # type: ignore[attr-defined]


class WorldFormView(AreaView):
    """The world form's old calls (`app.world_form`) on the presenter's world area (wdform)."""

    KIND = "world"
    ALIASES: ClassVar[dict[str, str]] = {
        "on_map": "on_map_",
        "apply_world_json": "apply_json",
        "world_changed": "changed",
        "show_world_problems": "changed",
    }

    def select_world(self, doc: object) -> None:
        """Open world `doc`, the tree's cursor on it."""
        AreaView.select(self, doc)

    def select(self, sel: tuple | None) -> None:  # type: ignore[override]  the old form's select(): on the placer
        """Select `sel` on the placer (None: nothing) and show it."""
        self.area.select(sel)
        self.redraw()

    @property
    def placer(self) -> WorldPlacerView:
        """The world placer."""
        return WorldPlacerView(self.app)

    def query_one(self, selector: object, kind: object = None) -> object:
        """A widget of the form (the editor's screen's)."""
        return self.app.main.query_one(selector, kind)  # type: ignore[attr-defined]

    def query(self, selector: object = None) -> object:
        """The form's widgets matching `selector`."""
        return self.app.main.query(selector)  # type: ignore[attr-defined]

    def scroll_to_widget(self, widget: object, *, animate: bool = False, top: bool = False) -> None:
        """Scroll `widget` (a view, or the placer) into view in the form, as Textual's own method does."""
        del animate
        self.app.ed.scroll_to(getattr(widget, "id", widget), top=top)  # type: ignore[attr-defined]
        self.redraw()

    def call_after_refresh(self, fn: Callable, *args: object, **kw: object) -> None:
        """Run `fn` once the screen is drawn again (in Textual, after its refresh; on the harness, now)."""
        later = getattr(self.app, "call_after_refresh", None)
        if later is None:
            fn(*args, **kw)
        else:
            later(fn, *args, **kw)
