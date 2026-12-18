"""The widget kinds the harnesses' queries take, by name (v3-cutover: Textual is gone, its names stay in the tests).

The fight's and the editor's tests were written against Textual's widgets: `app.query_one("#cost", Input)`. The
harnesses (`tests/fight_harness.py`, `tests/editor_harness.py`) answer such a query with the kit's component drawn
under that id, matching the kind by its class's name (their `KINDS` tables). These classes are those names and
nothing else: a test imports them from here as it imported Textual's.
"""

from __future__ import annotations

from typing import NamedTuple


class NoMatches(LookupError):  # noqa: N818  Textual's name, which the tests catch
    """A query that matched nothing."""


class Region(NamedTuple):
    """A rectangle in cells (what the harness answers for a widget's region)."""

    x: int
    y: int
    width: int
    height: int


class Button:
    """A button."""


class Checkbox:
    """A checkbox."""


class Collapsible:
    """A collapsible section."""


class ContentSwitcher:
    """A content switcher (the editor's forms)."""


class DataTable:
    """A table (the fight's status table)."""


class Input:
    """A text field."""


class Label:
    """A label."""


class OptionList:
    """An option list."""


class RichLog:
    """A log."""


class Select:
    """A select."""

    NULL = ""  # nothing picked (the kit's BLANK: what a blank choice reads as on the harness)


class SelectionList:
    """A selection list."""


class Static:
    """A static text."""


class TabbedContent:
    """Tabs."""


class TextArea:
    """A code editor."""


class Tree:
    """A tree."""


class MapView:
    """A map (the fight's and the editor's)."""


class Selector:
    """The fight's target and object selectors."""


class Tick:
    """A tick box (a checkbox on one line)."""
