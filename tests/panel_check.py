"""What the panel-key tests ask of a running app (ui/panels.py): no waiting logic, only reads.

`panels_of(app)` are the displayed focusable widgets of the current screen that are more than one control;
`table_of(app)` is the screen's `PANELS` (else the app's); `problems(app)` lists what is wrong with the screen as it is
now, so a test opens a screen and asserts `problems(app) == []`.
"""

from __future__ import annotations

from textual.binding import Binding
from textual.screen import ModalScreen

from fights.ui import panels as P

# an app-level binding that is the panel's own key (the fight's `m` shows the map and focuses it)
OWN_ACTIONS = ("focus_panel", "focus_pane", "map")


def is_control(widget) -> bool:
    """The widget is one of the single controls (ui/panels.CONTROLS), Tab reaches it inside its panel."""
    return any(c.__name__ in P.CONTROLS for c in type(widget).__mro__)


def panels_of(app) -> list:
    """The displayed focusable widgets of the current screen that are not controls."""
    return [w for w in app.screen.walk_children() if w.can_focus and P.shown(w) and not is_control(w)]


def table_of(app) -> tuple:
    """The current screen's PANELS, else the app's."""
    return tuple(getattr(app.screen, "PANELS", ()) or getattr(app, "PANELS", ()))


def ids_of(panel) -> list[str]:
    """The widget ids a row stands for (`a|b`: whichever is shown)."""
    return panel.id.split("|")


def row_of(panel_table, widget):
    """The row of `panel_table` for `widget`, or None."""
    return next((p for p in panel_table if widget.id in ids_of(p)), None)


def widget_of(app, panel):
    """The displayed widget a row is for, or None."""
    for one in ids_of(panel):
        for w in app.screen.query(f"#{one}"):
            if P.shown(w):
                return w
    return None


def shown_rows(app) -> list:
    """The rows of the table whose panel is on screen now (a tab's label counts for the form and JSON rows)."""
    return [p for p in table_of(app) if widget_of(app, p) is not None or tab_of(app, p) is not None]


def tab_of(app, panel):
    """The tab whose label carries the row's key (the editor's Form and JSON), or None."""
    if panel.title not in ("Form", "JSON"):
        return None
    tabs = app.screen.query("#tabs")
    if not tabs:
        return None
    return tabs.first().get_tab("formtab" if panel.title == "Form" else "jsontab")


def title_of(app, panel) -> str:
    """What the panel shows as its title: the border title, or the tab's label."""
    if (tab := tab_of(app, panel)) is not None:
        return str(tab.label)
    w = widget_of(app, panel)
    if w is None:
        return ""
    # a presenter's map or log draws its border (and title) on the pane that holds it
    return str(w.border_title or (w.parent.border_title if w.parent is not None else "") or "")


def keys_of(binding) -> list[str]:
    """The keys of a binding (a comma-separated string, or a Binding)."""
    return [k.strip() for k in (binding.key if isinstance(binding, Binding) else binding[0]).split(",")]


def action_of(binding) -> str:
    """The action name of a binding, without its arguments."""
    return (binding.action if isinstance(binding, Binding) else binding[1]).split("(")[0].removeprefix("app.")


def bound_by(app) -> list[tuple[str, str, str]]:
    """(key, action, owner) of every binding of the app, the screen and the displayed widgets, class chains included."""
    out = []
    modal = isinstance(app.screen, ModalScreen)  # the app's keys do not reach a modal screen
    nodes = [*([] if modal else [app]), app.screen, *(w for w in app.screen.walk_children() if P.shown(w))]
    seen = set()
    for node in nodes:
        for cls in type(node).__mro__:
            if "BINDINGS" not in cls.__dict__ or (cls.__name__, id(cls)) in seen:
                continue
            seen.add((cls.__name__, id(cls)))
            out += [(k, action_of(b), cls.__name__) for b in cls.BINDINGS for k in keys_of(b)]
    return out


def problems(app) -> list[str]:
    """What is wrong with the panel keys of the current screen (empty: nothing)."""
    table, widgets = table_of(app), panels_of(app)
    if len(widgets) <= 1 and not table:
        return []  # a screen with one panel needs no key
    found = []
    for w in widgets:
        if row_of(table, w) is None:
            found.append(f"{type(w).__name__}#{w.id} has no row in PANELS")
    rows = shown_rows(app)
    for p in rows:
        if f"({p.key})" not in title_of(app, p):
            found.append(f"{p.id}: the title {title_of(app, p)!r} does not show ({p.key})")
        if len(p.key) != 1 or not p.key.isalpha():
            found.append(f"{p.id}: the key {p.key!r} is not a plain letter")
    keys = [p.key for p in rows]
    found += [f"the key {k!r} is on two panels shown together" for k in sorted(set(keys)) if keys.count(k) > 1]
    for key, action, owner in bound_by(app):
        if key in keys and not action.startswith(OWN_ACTIONS):
            found.append(f"the key {key!r} is also bound by {owner} to {action}")
    return found
