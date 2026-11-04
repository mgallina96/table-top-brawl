"""The editor's map picker, as the tests read it: the presenter's (`fights.present.editor.mappick`, re-exported).

`MapPickScreen` is the presenter (`MapPickPresenter`), so `isinstance(app.screen, MapPickScreen)` holds; `Mark` and
its helpers number and describe a map's marks alike for the picker and the world placer.
"""

from __future__ import annotations

from fights.present.editor.mappick import (  # re-exported
    BROKEN,
    DIALOG,
    MARK_STYLE,
    MPBOX,
    MPHINT,
    MPMAP,
    MPMARKS,
    PICK_BINDINGS,
    PICK_MAP,
    XY,
    MapPickPresenter,
    Mark,
    as_marks,
    describe_marks,
    mark_cells,
    mark_numbers,
    marks_at,
    marks_text,
    pick_text,
    sorted_zone,
    zone_cells,
)

__all__ = [
    "BROKEN", "DIALOG", "MARK_STYLE", "MPBOX", "MPHINT", "MPMAP", "MPMARKS", "PICK_BINDINGS", "PICK_MAP", "XY",
    "MapPickPresenter", "MapPickScreen", "Mark", "as_marks", "describe_marks", "mark_cells", "mark_numbers",
    "marks_at", "marks_text", "pick_text", "sorted_zone", "zone_cells",
]  # fmt: skip

MapPickScreen = MapPickPresenter  # the map picker: the presenter (what app.screen is)
