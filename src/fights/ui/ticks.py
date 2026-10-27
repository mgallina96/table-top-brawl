"""Tick boxes drawn as `[x]` / `[ ]`: the only checkbox and selection list the apps use.

Textual's Checkbox and SelectionList draw their box as a block with an X that is always there, on or off, and only
change its colour: off looks ticked. `Tick` (a Checkbox) and `TickList` (a SelectionList) draw `[x]` when on and
`[ ]` when off, in the same three cells, so clicks and layout are unchanged. `tests/test_layout.py` fails when a
module builds a raw Checkbox or SelectionList instead.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from rich.segment import Segment
from rich.style import Style
from textual.content import Content
from textual.strip import Strip
from textual.widgets import Checkbox, SelectionList
from textual.widgets.option_list import OptionDoesNotExist

if TYPE_CHECKING:
    from typing import Any

BOX = 3  # cells of a box: Textual's left side, inner and right side, or "[x]"


def box_text(on: bool) -> str:  # noqa: FBT001  the one value it draws
    """A box's text: `[x]` when on, `[ ]` when off."""
    return "[x]" if on else "[ ]"


class Tick(Checkbox):
    """A checkbox drawn as [x] / [ ], so off never looks ticked."""

    @property
    def _button(self) -> Content:
        return Content.assemble((box_text(self.value), self.get_visual_style("toggle--button")))


class TickList(SelectionList["Any"]):
    """A selection list whose boxes are drawn as [x] / [ ] (bold when on), so an unticked line never looks ticked."""

    def render_line(self, y: int) -> Strip:
        """SelectionList's line, its three box segments replaced by the box's text in the line's own style."""
        strip = super().render_line(y)
        segments = list(strip)
        if len(segments) <= BOX or segments[1].text != Checkbox.BUTTON_INNER:
            return strip
        index = self.scroll_offset.y + y
        try:
            on = self.get_option_at_index(index).value in self._selected
        except OptionDoesNotExist:
            return strip
        base = segments[BOX].style or Style()
        box = Segment(box_text(on), base + Style(bold=on, meta={"option": index}))
        return Strip([box, *segments[BOX:]], strip.cell_length)
