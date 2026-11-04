"""What the fight screen's areas are given: the fight they serve, whichever host runs it.

The areas (`TurnPanel`, `Board`, `AutoPlay`, `LogStrip`, `Undo`, the roster's) are plain controllers built with the
fight (`FightApp` in Textual, the fight's presenter elsewhere) and reach its state as attributes. What they draw goes
to its parts: `part(id)` gives the thing drawn under that id with the widget's interface (a selector's `set_items()`,
`value` and `display`; the action list's `set_options()`, `highlighted` and titles; a static's `update()`; a
button's `disabled`; the map's state and its `update()`; `focus()`), or None while it isn't there. The clock and the
workers are the fight's too: `later()` and `in_worker()`.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from collections.abc import Callable


class Timer(Protocol):
    """A pending call of `Fight.later()`."""

    def stop(self) -> None:
        """It won't be called."""


class Fight(Protocol):
    """The fight an area serves (its state is read and written as attributes; see the module's docstring)."""

    def part(self, pid: str) -> object | None:
        """The part drawn under the id `pid` (None while it isn't there)."""

    def later(self, seconds: float, name: str, fn: Callable[[], None]) -> Timer:
        """`fn()` in `seconds` on the fight's clock (`name`: the timer's, as the context names it)."""

    def in_worker(self, name: str, job: Callable[[], object], done: Callable[[object], None]) -> None:
        """`job()` off the screen's thread; `done(result)` back on it when it ends."""

    def scroll_to(self, cid: str, *, top: bool = False, lines: tuple[int, int] | None = None) -> None:
        """Component `cid` (only its `lines`, (first, count)) scrolled into view in its pane (Presenter's)."""
