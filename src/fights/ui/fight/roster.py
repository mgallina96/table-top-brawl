"""The fight screen's roster widgets: the sidebar (RosterPane, #side) and its list (Roster, #status).

The roster's drawing (roster_text(), the bars, the orders) is `fights.present.fight.roster`, re-exported here.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from textual.containers import VerticalScroll
from textual.widgets import Static

from fights.present.fight import roster as _moved

from fights.present.map.draw import palette_of
from fights.present.fight.roster import BIG_FIGHT, SIDE, STATUS_ORDERS, R, roster_text, title_with_key

globals().update({k: v for k, v in vars(_moved).items() if not k.startswith("__")})  # the old names, privates too

if TYPE_CHECKING:
    from textual import events
    from textual.app import ComposeResult

    from fights.fight import FightApp


class Roster(Static):
    """The sidebar's list of fighters (FightApp.refresh_roster_text()); a click on a fighter makes them the target."""

    def on_click(self, ev: events.Click) -> None:
        """A click on a fighter's line makes them the target."""
        off = ev.get_content_offset(self)
        if off is not None:
            self.app.roster.roster_click(off.y)


class RosterPane(VerticalScroll):
    """The sidebar (#side): the roster of fighters, drawn from the fight; a click on an opponent targets them."""

    def __init__(self, fight: FightApp, **kw: object) -> None:
        """Set up the sidebar of `fight` (made with the app, composed by it)."""
        super().__init__(**kw)
        self.fight = fight

    def compose(self) -> ComposeResult:
        """The roster."""
        yield Roster(id="status")

    def refresh_roster_text(self) -> None:
        """The roster (the sidebar), drawn by roster_text() from what the app holds, and its title.

        Big fights: the title says the order v picks.
        """
        if not self.fight.panes_up() or not self.fight.order:
            return
        box = self.fight.query_one("#side")
        actor = (
            self.fight.actor if not self.fight.over and self.fight.turn_no else None
        )  # nobody's turn before the first one
        big = len(self.fight.order) > BIG_FIGHT
        box.border_title = self.fight.status_title = title_with_key(
            SIDE, f" · by {self.fight.status_mode} (v)" if big else ""
        )
        lines: list = []
        out = roster_text(
            self.fight.chars,
            self.fight.order,
            actor,
            sides=self.fight.sides,
            colors=self.fight.side_colors,
            palette=palette_of(self.fight.tileset),
            width=self.fight.layout()["side"],
            grid=self.fight.grid,
            mode=self.fight.status_mode,
            target=self.fight.target_id,
            auto=self.fight.auto,
            dark=self.fight.current_theme.dark if self.fight.current_theme else True,
            lines=lines,
        )
        self.fight.roster_lines, self.fight.roster_text = lines, out
        self.fight.query_one("#status", Static).update(out)

    def roster_click(self, line: int) -> None:
        """A click on a fighter's lines in the roster: an opponent becomes the target."""
        ids = getattr(self.fight, "roster_lines", [])
        if self.fight.over or not 0 <= line < len(ids) or ids[line] is None:
            return
        if ids[line] in [R.fid(c) for c in self.fight.opponents()]:
            self.fight.actions.set_target(ids[line])

    def next_status_order(self) -> None:
        """The roster's next order for a big fight (STATUS_ORDERS), said when the fight isn't big yet."""
        self.fight.status_mode = STATUS_ORDERS[(STATUS_ORDERS.index(self.fight.status_mode) + 1) % len(STATUS_ORDERS)]
        if len(self.fight.order) <= BIG_FIGHT:
            self.fight.notify(
                f"Fighters ordered by {self.fight.status_mode} once more than {BIG_FIGHT} are in the fight"
            )
        self.fight.refresh_status()
