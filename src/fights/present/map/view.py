"""A presenter's map as a `kit.Map`: its MapState drawn by the presenter's own drawing functions."""

from __future__ import annotations

from typing import TYPE_CHECKING

from fights.engine import resolve as R
from fights.present import kit as K
from fights.present.map.draw import Viewport, level_window

if TYPE_CHECKING:
    from collections.abc import Callable

    from rich.text import Text

    from fights.present.map.draw import Frame
    from fights.present.map.state import MapState

MS = 1000  # milliseconds a second
PICTURE_ZOOMS = (0.1, 2.0)  # how small and how big map_picture() draws a map to fit its room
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
        window = Viewport.whole(grid)
        window.show_level(z)
        window = level_window(window) or window
        maps.append(
            K.Map(
                text=draw(window),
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


def map_component(
    state: MapState,
    detail: Callable[[Frame | None], Text],
    overview: Callable[[], tuple[Text, int]],
    *,
    focused: bool,
    tooltip: str | None = None,
    style: dict[str, str] | None = None,
    can_focus: bool = True,
    bindings: tuple = (),
    fit: bool = False,
    layers: dict | None = None,
) -> K.Map:
    """The `kit.Map` of `state` (its id): the overview while it is open and the map focused, else the detail view.

    `detail(frame)` draws the window (None: the real state; a Frame: that frame of a motion), `overview()` the whole
    map and its scale (kept on the state, MapView's `ov_scale`). While a motion plays its frames are drawn once each
    (kept on the state for that motion) with their milliseconds. `bindings`: the owner's keys, tried before
    MapView's; `fit`: the window fitted to the map's content size (the state's `fitted`). `layers`: the detail
    view's ground layers (fights.present.map.layers.ground_layers(), for a host that draws them; the overview has none).
    """
    state.fitted = state.fitted or fit
    if state.overview and focused:
        text, state.ov_scale = overview()
        return K.Map(
            text=text,
            cell_width=1,
            tooltip=tooltip,
            id=state.id,
            style=dict(style or {}),
            can_focus=can_focus,
            bindings=bindings,
            fit=fit,
        )
    frames: tuple[tuple[Text, int], ...] = ()
    if state.playing and state.anim:
        kept = state.drawn_frames
        if kept is None or kept[0] != state.motion:
            kept = (state.motion, tuple((detail(f), round(f.duration * MS)) for f in state.anim))
            state.drawn_frames = kept
        frames = kept[1]
    return K.Map(
        text=detail(None),
        cell_width=2,
        offset=(state.pad[0], state.pad[1]),
        window=None if state.window is None else (state.window.x0, state.window.y0),
        reach=None if state.window is None else state.window.reach(),
        tooltip=tooltip,
        frames=frames,
        motion=state.motion if frames else 0,
        id=state.id,
        style=dict(style or {}),
        can_focus=can_focus,
        bindings=bindings,
        fit=fit,
        **(layers or {}),
    )
