"""Panel keys: the plain key that focuses each panel of a screen, and the border title that shows it.

A panel is a focusable widget that is more than one control (a list, a scroll area, a map, a text area, a record
form); the controls (CONTROLS) are reached with Tab inside their panel. Each screen with two or more panels declares
`PANELS`, a tuple of Panel rows, and binds each row's key with panel_bindings(). The keys are plain letters: a text
field takes printable keys before any binding sees them, so a panel key works whenever no text field has the focus
(Esc leaves a field first). Shared by both apps; imports neither.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, NamedTuple

from textual.binding import Binding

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


class Panel(NamedTuple):
    """One panel of a screen: the id of its widget (no `#`), its title and the key that focuses it."""

    id: str
    title: str
    key: str


def title_with_key(panel: Panel, extra: str = "", *, title: str | None = None) -> str:
    """The border title of `panel`: its title (or `title`) and its key in parentheses, then `extra`."""
    return f"{panel.title if title is None else title} ({panel.key}){extra}"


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


def hidden_message(panel: Panel, template: str = "The {} pane isn't shown now") -> str:
    """What to tell the user when `panel`'s key finds nothing to focus (`template`: the sentence, {} the title)."""
    return template.format(panel.title.lower())


class PanelKeys:
    """A mixin for a screen or app with `PANELS`: `focus_panel('id')` focuses the panel, or says it isn't shown."""

    PANELS: tuple[Panel, ...] = ()

    def action_focus_panel(self, pid: str) -> None:
        """Focus panel `pid`, or toast that it isn't shown."""
        if not focus_panel(self, pid):  # type: ignore[arg-type]
            panel = next((p for p in self.PANELS if p.id == pid), Panel(pid, pid, ""))
            self.notify(hidden_message(panel), severity="warning")  # type: ignore[attr-defined]
