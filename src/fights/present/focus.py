"""Focus as Textual moves it: the focusable components in view order, Tab and shift+Tab, panel keys, Esc out of a field.

The focusable components are the shown buttons, lists and fields, and the panes that scroll (a pane drawn as its list
is focused through the list). Tab goes to the next one in view order and wraps, as Textual's focus chain does.
"""

from __future__ import annotations

from fights.present import kit as K


def focusables(root: K.Component) -> list[str]:
    """The ids of the components that can take the focus now, in view order."""
    return [c.id for c in K.shown_walk(root) if c.focusable and c.id is not None]


def step(root: K.Component, current: str | None, direction: int) -> str | None:
    """The id Tab (`direction` 1) or shift+Tab (-1) moves the focus to from `current` (wrapping), or None."""
    ids = focusables(root)
    if not ids:
        return None
    if current not in ids:
        return ids[0] if direction == 1 else ids[-1]
    return ids[(ids.index(current) + direction) % len(ids)]


def panel_target(root: K.Component, pid: str) -> str | None:
    """The id a panel key focuses: the first of `pid`'s ids (`a|b`) that is shown and focusable, or None."""
    ids = focusables(root)
    return next((one for one in pid.split("|") if one in ids), None)


def field_pane(root: K.Component, field_id: str) -> str | None:
    """The focusable id of the pane holding field `field_id` (Esc leaves the field for it), or None."""
    up = K.parents(root)
    node = K.find(root, field_id)
    while node is not None:
        node = up.get(id(node))
        if isinstance(node, K.Pane) and node.focus_id is not None:
            return node.focus_id
    return None
