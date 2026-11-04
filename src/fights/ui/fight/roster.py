"""The fight screen's roster widgets: the sidebar (RosterPane, #side) and its list (Roster, #status).

The roster's drawing (roster_text(), the bars, the orders) and its logic (RosterPanel, `app.roster`) are
`fights.present.fight.roster`, re-exported here.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from textual.containers import VerticalScroll
from textual.widgets import Static

from fights.present.fight import roster as _moved

globals().update({k: v for k, v in vars(_moved).items() if not k.startswith("__")})  # the old names, privates too

if TYPE_CHECKING:
    from textual import events
    from textual.app import ComposeResult


class Roster(Static):
    """The sidebar's list of fighters (RosterPanel draws it); a click on a fighter makes them the target."""

    def on_click(self, ev: events.Click) -> None:
        """A click on a fighter's line makes them the target."""
        off = ev.get_content_offset(self)
        if off is not None:
            self.app.fight.roster.roster_click(off.y)  # type: ignore[attr-defined]  FightApp's presenter


class RosterPane(VerticalScroll):
    """The sidebar (#side): the roster of fighters (#status), drawn by the fight's RosterPanel."""

    def compose(self) -> ComposeResult:
        """The roster."""
        yield Roster(id="status")
