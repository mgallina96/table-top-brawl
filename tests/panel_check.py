"""What the panel-key tests ask of a presenter as it is drawn (test-suite, "Every focusable panel has a key and a
label"): no waiting logic, only reads of its view.

`panels_of(view)` are the shown focusable components that are more than one control (a list, a scroll pane, a map,
a code editor, a log, a tree, a focusable text such as the world map); `problems(presenter)` lists what is wrong with
the presenter's panel keys as it is drawn now, so a test opens a screen on the harness and asserts
`problems(h.presenter) == []`. The editor's own check (its Form and JSON tabs) is `editor_harness.problems()`.
"""

from __future__ import annotations

from fights.present import keys as KY
from fights.present import kit as K

# the single controls: Tab reaches them inside their panel (the kit's Selector is the turn panel's choice line)
CONTROLS = (K.Button, K.Input, K.Select, K.Checkbox, K.Selector, K.Collapsible, K.Tabs)
# an action that is the panel's own key (the fight's `s` opens the story and focuses it)
OWN_ACTIONS = ("focus_panel", "focus_pane", "story")


def panels_of(view: K.Component) -> list[K.Component]:
    """The shown focusable components of `view` that are not single controls."""
    return [c for c in K.shown_walk(view) if c.focusable and c.id and not isinstance(c, CONTROLS)]


def ids_of(panel) -> list[str]:
    """The component ids a row stands for (`a|b`: whichever is shown)."""
    return panel.id.split("|")


def title_of(view: K.Component, cid: str) -> str:
    """The border title shown for component `cid`: its own pane's, or the nearest pane holding it."""
    by_id, up = K.by_id(view), K.parents(view)
    c = by_id.get(cid)
    while c is not None and not isinstance(c, K.Pane):
        c = up.get(id(c))
    return c.border_title if c is not None else ""


def bound_by(presenter, view: K.Component, program_bindings=()) -> list[tuple[str, str, str]]:
    """(key, action, owner) of the presenter's bindings, its program's (unless it is modal) and its shown components'."""
    out = [(k, b.action, type(presenter).__name__) for b in presenter.BINDINGS for k in b.keys]
    if not presenter.MODAL:
        out += [(k, b.action, "the program") for b in program_bindings for k in b.keys]
    for c in K.shown_walk(view):
        own = list(getattr(c, "bindings", ()) or ())
        if isinstance(c, K.Map):  # what its view answers in the browser among them (the fight's `v`)
            state = presenter.maps.get(c.id)
            theirs = () if state is None else state.keys
            theirs += tuple(KY.Binding(k, a) for k, a in (c.view_keys or {}).items())
            own += [b for b in theirs if not any(set(b.keys) & set(o.keys) for o in own)]
        out += [(k, b.action, f"{type(c).__name__}#{c.id}") for b in own for k in b.keys]
    return out


def problems(presenter, program_bindings=()) -> list[str]:
    """What is wrong with the presenter's panel keys as it is drawn now (empty: nothing)."""
    view = presenter.view()
    table, panels = tuple(getattr(presenter, "PANELS", ())), panels_of(view)
    if len(panels) <= 1 and not table:
        return []  # a screen with one panel needs no key
    found = [
        f"{type(c).__name__}#{c.id} has no row in PANELS"
        for c in panels
        if not any(c.id in ids_of(p) for p in table)
    ]
    shown = {c.id for c in K.shown_walk(view) if c.id}
    rows = [p for p in table if any(one in shown for one in ids_of(p))]
    for p in rows:
        title = next((title_of(view, one) for one in ids_of(p) if one in shown), "")
        if f"({p.key})" not in title:
            found.append(f"{p.id}: the title {title!r} does not show ({p.key})")
        if len(p.key) != 1 or not p.key.isalpha():
            found.append(f"{p.id}: the key {p.key!r} is not a plain letter")
    keys = [p.key for p in rows]
    found += [f"the key {k!r} is on two panels shown together" for k in sorted(set(keys)) if keys.count(k) > 1]
    for key, action, owner in bound_by(presenter, view, program_bindings):
        if key in keys and not action.split("(")[0].startswith(OWN_ACTIONS):
            found.append(f"the key {key!r} is also bound by {owner} to {action}")
    return found


def lettered(presenter) -> list[str]:
    """The letters a shown component of a fight binds for itself, but the map's `v`: none may (keyboard)."""
    view = presenter.view()
    own = [(k, a, o) for k, a, o in bound_by(presenter, view) if "#" in o]
    return [f"{o} binds {k!r} to {a}" for k, a, o in own if len(k) == 1 and k.isalpha() and a != "view_3d"]


def shown_rows_of(presenter) -> list:
    """The presenter's PANELS rows whose panel is drawn now."""
    shown = {c.id for c in K.shown_walk(presenter.view()) if c.id}
    return [p for p in getattr(presenter, "PANELS", ()) if any(one in shown for one in ids_of(p))]
