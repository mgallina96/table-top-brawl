"""A presenter's map as a `kit.Map`: its MapState drawn by the presenter's own drawing functions, whole.

What of it shows is the browser's (web/client/src/view.ts), from map_view()'s fields.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from fights.engine import resolve as R
from fights.present import kit as K
from fights.present import keys as KY
from fights.present.map.draw import CURSOR_BG, Viewport, level_rows
from fights.present.map.state import view_keys

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

    from rich.text import Text

    from fights.present.map.draw import Frame
    from fights.present.map.state import MapState

MS = 1000  # milliseconds a second
PICTURE_ZOOMS = (0.1, 2.0)  # how small and how big map_picture() draws a map to fit its room
FREE_KEYS = {"ctrl+plus": "zoom(1)", "ctrl+minus": "zoom(-1)"}  # the zoom keys: they need no focus on the map
LEVEL_GAP = 2  # the characters between two levels of a picture


def map_picture(
    grid: dict,
    room: tuple[int, int],
    draw: Callable[[Viewport], Text],
    *,
    cid: str,
    layers: Callable[[Viewport], dict] | None = None,
) -> K.Component:
    """The whole of `grid` as the fight's 2D view draws it, scaled to `room` (characters, lines): a still picture.

    `draw(window)` gives the text of a window on the map, `layers(window)` its ground layers (ground_layers(), for a
    host that draws them). A map with levels: one map a level side by side, each under its name. It takes no focus.
    """
    n = grid.get("levels", 1)
    leveled = R.leveled(grid)
    cols, rows = room[0] - LEVEL_GAP * (n - 1), room[1] - leveled
    lo, hi = PICTURE_ZOOMS
    zoom = max(lo, min(hi, cols / (2 * grid["w"] * n), rows / grid["h"]))
    maps = []
    for z in range(n):
        window = Viewport.whole(grid, z)
        maps.append(
            K.Map(
                text=draw(window),
                origin=(window.x0, window.y0),
                id=cid if z == 0 else f"{cid}-{z}",
                zoom=int(zoom * 1000) / 1000,  # down: never a hair over the room
                fixed_zoom=True,
                can_focus=False,
                style={"width": "auto", "height": "auto"},
                **(layers(window) if layers is not None else {}),
            )
        )
    if not leveled:
        return maps[0]
    named = [
        K.Column(
            K.Static(R.level_name(z, grid), style={"width": "auto", "height": "1"}),
            m,
            style={"width": "auto", "height": "auto", "margin": f"0 {LEVEL_GAP if z < n - 1 else 0} 0 0"},
        )
        for z, m in enumerate(maps)
    ]
    return K.Row(*named, id=f"{cid}-levels", style={"width": "auto", "height": "auto"})


def map_view(
    state: MapState,
    *,
    focused: bool,
    tooltip: str | None = None,
    bindings: Iterable[KY.Binding] = (),
    free: Iterable[KY.Binding] = (),
    foot: int = 1,
    ghost: str = "",
    name: str = "",
) -> dict:
    """The `kit.Map` fields the browser makes its view of `state` from: the cells a cursor may take, what to look at.

    `tooltip`: the words for the cell under the mouse; `bindings`: the owner's keys on the map, `free` the screen's own
    that are the map's (`map.<action>`, taken without the focus on it); `foot`: the side of the square the cursor
    covers; `ghost`: a label it carries; `name`: whose cell `actor` is.
    """
    shown = state.shown
    if shown is None:
        return {}
    shade = state.shade
    if len(shade) == len(state.grid["cells"]):
        shade = "all"
    elif state.level is not None:
        band = level_rows(state.grid, state.level)
        shade = {c for c in shade if c[1] in band}
    cursor = state.cursor if focused or state.keep_cursor else None
    look = {"bg": CURSOR_BG.removeprefix("on "), "foot": foot}
    return {
        "origin": (shown.x0, shown.y0),
        "map_id": state.map_id,
        "shade": shade,
        "home": state.home,
        "actor": state.actor,
        "name": name,
        "jumps": tuple(state.fighters),
        "cursor": None if cursor is None else (state.placed, *cursor),
        "cursor_look": look | ({"ghost": ghost} if ghost else {}),
        "look": state.asked,
        "view_keys": view_keys(tuple(bindings)),
        "free_keys": FREE_KEYS
        | {k: b.action.removeprefix(KY.MAP_ACTION) for b in free if b.action.startswith(KY.MAP_ACTION) for k in b.keys},
        "tip": None if tooltip is None or state.hover is None else (*state.hover, tooltip),
    }


def map_component(
    state: MapState,
    detail: Callable[[Frame | None], Text],
    *,
    focused: bool,
    key: object = None,
    layers: Callable[[], dict] | None = None,
    style: dict[str, str] | None = None,
    can_focus: bool = True,
    bindings: tuple = (),
    opens: str = "",
    offscreen: bool = False,
    elsewhere: tuple = (),
    **view: object,
) -> K.Map:
    """The `kit.Map` of `state` (its id), the whole level shown.

    `detail(frame)` draws it (None: the real state; a Frame: that frame of a motion), `layers()` cuts its ground layers
    (fights.present.map.layers.ground_layers(), for a host that draws them). `key`: everything the two draw from (as
    the fight's MapKey); while it stays the same the map drawn last is given again (None: drawn each time). While a
    motion plays its frames are drawn once each (kept on the state for that motion) with their milliseconds.
    `bindings`: the owner's keys, tried before the map's; `opens`, `offscreen`, `elsewhere`: kit.Map's; `view`:
    map_view()'s.
    """
    frames: tuple[tuple[Text, int], ...] = ()
    if state.playing and state.anim:
        kept = state.drawn_frames
        if kept is None or kept[0] != state.motion:
            kept = (state.motion, tuple((detail(f), round(f.duration * MS)) for f in state.anim))
            state.drawn_frames = kept
        frames = kept[1]
    if key is None or state.drawn is None or state.drawn[0] != key:
        state.drawn = (key, detail(None), layers() if layers is not None else {})
    _, text, cut = state.drawn
    return K.Map(
        text=text,
        frames=frames,
        motion=state.motion if frames else 0,
        id=state.id,
        style=dict(style or {}),
        can_focus=can_focus,
        bindings=bindings,
        opens=opens,
        offscreen=offscreen,
        elsewhere=elsewhere,
        **map_view(state, focused=focused, bindings=bindings, **view),
        **cut,
    )
