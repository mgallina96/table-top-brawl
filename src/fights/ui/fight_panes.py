"""The fight screen's right column (fight.py): the map pane, the big map's log strip, the turn panel and the details.

RightPane (#right) composes the map (MapView, #map), the log strip (#strip) and its note (#stripnote), and the work
row (#work): the turn panel (TurnPanel, made with the pane: the app reaches it as app.actions) and the details
(#detailbox). The log under everything is the app's (fight_log.log_pane()).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Static

from fights.ui.fight_actions import TurnPanel
from fights.ui.fight_log import STRIP_KEEP, StripLog
from fights.ui.mapview import MapView

if TYPE_CHECKING:
    from textual.app import ComposeResult

    from fights.fight import FightApp


class RightPane(Vertical):
    """The right column (#right): the map, the log strip and its note, the turn panel and the details."""

    def __init__(self, fight: FightApp, **kw: object) -> None:
        """Set up the column of `fight`, with its turn panel."""
        super().__init__(**kw)
        self.fight = fight
        self.turn = TurnPanel(fight, id="turn")

    def compose(self) -> ComposeResult:
        """The map, the strip and its note, then the turn panel beside the details."""
        yield MapView(id="map")
        yield StripLog(id="strip", wrap=True, markup=False, max_lines=2 * STRIP_KEEP)
        yield Static(id="stripnote")
        with Horizontal(id="work"):
            yield self.turn
            yield self.details_box()

    @staticmethod
    def details_box() -> VerticalScroll:
        """The details pane, beside the turn panel under the map."""
        return VerticalScroll(Static(id="detail"), id="detailbox")
