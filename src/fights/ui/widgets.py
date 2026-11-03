"""Textual widgets the fight screen drew and the adapter now draws the kit's `Selector` and `Log` with.

`Selector` (the turn panel's one-line choice) and `SelectableLog` (a RichLog whose text the mouse selects) moved here
from `ui/fight/actions.py` and `ui/fight/log.py`, which re-export them. Shared by both apps; imports neither.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar

from rich.segment import Segment
from rich.style import Style
from textual.binding import Binding, BindingType
from textual.strip import Strip
from textual.widgets import RichLog, Static

from fights.present import kit as K

if TYPE_CHECKING:
    from rich.text import Text
    from textual import events
    from textual.selection import Selection


class Selector(Static, can_focus=True):
    """One choice among several on one line: "Target ◂ Aida Grassi · 2 ▸  1/4 (t)".

    ← and → (focused) or a click on its left or right half step through `items` ([(id, label Text)]); the owner's
    `changed(id)` hears it.
    """

    HELP_GROUP = "Turn"
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("left", "step(-1)", "Previous choice", show=False),
        Binding("right", "step(1)", "Next choice", show=False),
    ]

    def __init__(self, title: str, key: str, **kw: object) -> None:
        """Set up the selector titled `title`, with `key` the key that cycles it."""
        super().__init__(**kw)  # type: ignore[arg-type]
        self.title, self.key = title, key
        self.items: list[tuple[str, Text]] = []
        self.index: int | None = None
        self.changed = lambda _value: None

    @property
    def value(self) -> str | None:
        """The id of the current choice, or None."""
        return self.items[self.index][0] if self.index is not None else None

    def set_items(self, items: list, current: str | None = None) -> None:
        """The choices, keeping `current` when it is one of them (else the first)."""
        self.items = items
        ids = [i for i, _ in items]
        self.index = ids.index(current) if current in ids else 0 if items else None
        self.show()

    def show(self) -> None:
        """Draw the current choice with its position among the items (kit.selector_text())."""
        self.update(K.selector_text(self.title, self.key, self.items, self.index))

    def action_step(self, d: int) -> None:
        """Step `d` choices along (wrapping round) and tell the owner."""
        if not self.items:
            return
        self.index = ((self.index or 0) + d) % len(self.items)
        self.show()
        self.changed(self.value)

    def on_click(self, ev: events.Click) -> None:
        """A click on the left half steps back, on the right half forward."""
        off = ev.get_content_offset(self)
        if off is not None:
            self.action_step(-1 if off.x < self.size.width // 2 else 1)


class SelectableLog(RichLog):
    """A RichLog whose text can be selected with the mouse and copied (ctrl+c).

    A RichLog whose text can be selected with the mouse and copied (ctrl+c), like Textual's plain Log, which
    can't color lines. A message wrapped over several rows copies as several lines.
    """

    ALLOW_SELECT = True

    def focus_on_click(self) -> bool:
        """A click selects text and leaves the focus where it was; only N or Tab focuses the log."""
        return False

    def get_selection(self, selection: Selection) -> tuple[str, str] | None:
        """The selected text of the log, and the line separator for the copy."""
        return selection.extract("\n".join(line.text for line in self.lines)), "\n"

    def selection_updated(self, _selection: Selection | None) -> None:
        """The selection changed: the lines are drawn again with the new highlight."""
        self._line_cache.clear()
        self.refresh()

    def _render_line(self, y: int, scroll_x: int, width: int) -> Strip:
        if y >= len(self.lines):
            return Strip.blank(width, self.rich_style)
        line = self.lines[y]
        selection = self.text_selection
        if selection is None:
            line = super()._render_line(y, scroll_x, width)
        else:
            if (span := selection.get_span(y)) is not None:
                start, end = span
                end = line.cell_length if end == -1 else min(end, line.cell_length)
                start = min(start, end)  # a selection may start past the end of a short line
                if start < end:
                    # only the highlight: the theme's selection color for text is "transparent", which comes out
                    # as the background color and hides the text, so the text keeps its own color
                    style = Style(bgcolor=self.screen.get_component_rich_style("screen--selection").bgcolor)
                    picked = line.crop(start, end)
                    picked = Strip(Segment.apply_style(picked, post_style=style), picked.cell_length)
                    line = Strip.join([line.crop(0, start), picked, line.crop(end)])
            line = line.crop_extend(scroll_x, scroll_x + width, self.rich_style)
        return line.apply_offsets(scroll_x, y)  # lets the mouse map screen cells back to log text
