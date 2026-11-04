"""The trade panel in Textual: the presenters of `fights.present.world.trade` drawn by the adapter.

`TradeScreen(deal, title, haggle)`, `CountScreen(name, most)` and `PartnerScreen(choices)` are the `Trade`, `Count`
and `PartnerPick` presenters' screens (`F.ViewModal`: built from the presenter or its arguments, as the native screens
were); an app's screen_of() draws those presenters with them (`F.DRAWN`). The panel's logic and every name of the old
module (`item_line`, `HINT`, `LISTS` ...) are the presenter module's, re-exported here.
"""

from __future__ import annotations

from typing import ClassVar

from fights import fight as F
from fights.present.world import trade as _moved
from fights.present.world.trade import Count, PartnerPick, Trade
from fights.ui import presenter_host as PH

globals().update({k: v for k, v in vars(_moved).items() if not k.startswith("__")})


class TradeScreen(F.ViewModal):
    """The trade panel (Trade) as Textual draws it."""

    PRESENTER = Trade
    HELP_GROUP = Trade.HELP_GROUP
    PANELS = Trade.PANELS
    BINDINGS: ClassVar[list] = PH.screen_bindings(Trade)


class CountScreen(F.ViewModal):
    """How many of a stack (Count) as Textual draws it."""

    PRESENTER = Count
    HELP_GROUP = Count.HELP_GROUP
    BINDINGS: ClassVar[list] = PH.screen_bindings(Count)


class PartnerScreen(F.ViewModal):
    """Whom to trade with (PartnerPick) as Textual draws it."""

    PRESENTER = PartnerPick
    HELP_GROUP = PartnerPick.HELP_GROUP
    BINDINGS: ClassVar[list] = PH.screen_bindings(PartnerPick)


F.DRAWN.update({Trade: TradeScreen, Count: CountScreen, PartnerPick: PartnerScreen})
