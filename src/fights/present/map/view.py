"""A presenter's map as a `kit.Map`: its MapState drawn by the presenter's own drawing functions."""

from __future__ import annotations

from typing import TYPE_CHECKING

from fights.present import kit as K

if TYPE_CHECKING:
    from collections.abc import Callable

    from rich.text import Text

    from fights.present.map.draw import Frame
    from fights.present.map.state import MapState

MS = 1000  # milliseconds a second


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
