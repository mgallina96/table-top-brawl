"""Panel keys: the plain key that focuses each panel of a screen, and the border title that shows it.

A panel is a focusable widget that is more than one control (a list, a scroll area, a map, a text area, a record
form); the controls (CONTROLS) are reached with Tab inside their panel. Each screen with two or more panels declares
`PANELS`, a tuple of Panel rows, and binds each row's key with panel_bindings(). The keys are plain letters: a text
field takes printable keys before any binding sees them, so a panel key works whenever no text field has the focus
(Esc leaves a field first). Shared by both apps; imports neither. `Panel`, `title_with_key()` and
`hidden_message()` live in `fights.present.keys` (the presenters' panel keys) and are re-exported here.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from textual.binding import Binding

from fights.present.keys import Panel, hidden_message, title_with_key

__all__ = [
    "CONTROLS",
    "Panel",
    "PanelKeys",
    "focus_panel",
    "hidden_message",
    "panel_bindings",
    "shown",
    "title_with_key",
]

if TYPE_CHECKING:
    from collections.abc import Iterable

    from textual.dom import DOMNode
    from textual.widget import Widget

# the focusable widgets that are one control each: Tab reaches them, no key (by class name, subclasses included)
CONTROLS = frozenset(
    {
        "Button",
        "Input",
        "Select",
        "SelectCurrent",
        "Tick",
        "Checkbox",
        "Switch",
        "Selector",
        "CollapsibleTitle",
        "ContentTabs",
    }
)


def panel_bindings(panels: Iterable[Panel]) -> list[Binding]:
    """The bindings of `panels`: each key calls `focus_panel('id')` (hidden from the footer)."""
    return [Binding(p.key, f"focus_panel('{p.id}')", f"Focus {p.title}", show=False) for p in panels]


def shown(widget: Widget) -> bool:
    """`widget` and every ancestor are displayed."""
    return all(w.display for w in widget.ancestors_with_self)


def focus_panel(root: DOMNode, pid: str) -> bool:
    """Focus the first displayed widget of `root` with id `pid`; False when there is none (the caller says so).

    `pid` may name several ids joined by `|` (a key that serves whichever of them is shown).
    """
    for one in pid.split("|"):
        for w in root.query(f"#{one}"):
            if w.can_focus and shown(w):
                w.focus()
                return True
    return False


class PanelKeys:
    """A mixin for a screen or app with `PANELS`: `focus_panel('id')` focuses the panel, or says it isn't shown."""

    PANELS: tuple[Panel, ...] = ()

    def action_focus_panel(self, pid: str) -> None:
        """Focus panel `pid`, or toast that it isn't shown."""
        if not focus_panel(self, pid):  # type: ignore[arg-type]
            panel = next((p for p in self.PANELS if p.id == pid), Panel(pid, pid, ""))
            self.notify(hidden_message(panel), severity="warning")  # type: ignore[attr-defined]
