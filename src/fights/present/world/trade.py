"""The trade panel as presenters (the trade change): two inventories side by side, items moved across.

`Trade` is a dialog over the peaceful place (`T`) and the world screen (`r`): the acting party fighter's side on the
left, the partner's on the right, each with their money on top and their held object and pack below, every item with
its price (none between companions). The arrow towards the other column (or space) moves the highlighted item; a
stack asks how many (`Count`, default all). An item that can't move is greyed, and the status line says why. Enter
closes and settles (pops with True when something went either way), Escape puts everything back (None). The panel
works on the engine's `Deal` (copies of the two statuses): the caller settles it. `PartnerPick` picks whom to trade
with when there are several.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from rich.text import Text

from fights.engine import resolve as R
from fights.engine import trade as TR
from fights.present import keys as KY
from fights.present import kit as K
from fights.present.presenter import Presenter

if TYPE_CHECKING:
    from collections.abc import Callable

    from fights.engine.npcs import Prices
    from fights.present import events as EV

LISTS = ("tradeleft", "traderight")
HINT = "→/← or space: move the item across · Enter: done · Esc: put everything back"
SHOP_HINT = HINT + " · h: haggle"
NO_SHOP = "only a shopkeeper haggles"
DIALOG = {"align": "center middle"}
BOX = {"height": "auto", "border": "round $warning", "background": "$surface", "padding": "0 1"}
TRADE_BOX = {"width": "96", "max-height": "30", **BOX}
COUNT_BOX = {"width": "50", **BOX}
LINE = {"height": "1", "padding": "0 1"}
MONEY = {**LINE, "color": "$warning"}
TRADE_LIST = {"height": "auto", "min-height": "3", "max-height": "18"}
PARTNERS = {"width": "60", "height": "auto", "max-height": "16", "border": "round $warning"}


def item_line(deal: TR.Deal, k: int, item: TR.Item) -> Text:
    """One item of side `k` as its column lists it, greyed when it can't move.

    Its label, "in hand" for the held one, and its price (none between companions; "not for sale" for a worthless one
    on someone else's side).
    """
    o = item.obj
    out = Text(R.held_label(o) or o["name"])
    if item.where == TR.HAND:
        out.append(" (in hand)", "italic")
    if not deal.free:
        if R.is_money(o):
            pass
        elif o.get("value") is None:
            out.append("  " + (TR.NOT_FOR_SALE if not deal.sides[k].party else "worthless"), "dim")
        else:
            out.append(f"  {R.money_label(deal.unit_price(k, o) * R.count_of(o))}", "yellow")
    if deal.problem(k, item, 1) is not None:
        out.stylize("dim")
    return out


class Trade(Presenter):
    """The trade panel of a `Deal`: moves on copies; Enter settles (True when something moved), Escape puts back."""

    HELP_GROUP = "Trade"
    MODAL = True
    PANELS = (KY.Panel("tradeleft", "Left", "a"), KY.Panel("traderight", "Right", "b"))
    BINDINGS = (
        KY.Binding("enter", "done", "Done: settle the trade", priority=True),
        KY.Binding("escape", "back", "Put everything back"),
        KY.Binding("right", "shift(1)", "Move to the right", show=False),
        KY.Binding("left", "shift(-1)", "Move to the left", show=False),
        KY.Binding("space", "move", "Move the item across"),
        KY.Binding("h", "haggle", "Haggle (a shopkeeper, once a visit)"),
        *KY.panel_bindings(PANELS),
    )

    def __init__(
        self, deal: TR.Deal, title: str | None = None, haggle: Callable[[], tuple[str, Prices | None]] | None = None
    ) -> None:
        """The panel for `deal` (side 0 on the left), titled `title` (default: the two names).

        `haggle` (a shop's): `h` calls it; it answers what to say and, when the haggle met, the visit's new prices.
        """
        super().__init__()
        self.deal = deal
        self.title_text = title or f"{deal.sides[0].name} trades with {deal.sides[1].name}"
        self.said = ""  # the haggle's words, kept on the status line while the item highlighted has no reason
        self.haggle = haggle
        for k, lid in enumerate(LISTS):
            self.highlighted[lid] = 0 if deal.items(k) else None
        self.focused = LISTS[0]

    def view(self) -> K.Root:
        """The two columns (money over items), the balance and the status line, in a box."""
        cols = []
        for k, (lid, p) in enumerate(zip(LISTS, self.PANELS, strict=True)):
            items = self.deal.items(k)
            high = self.highlighted.get(lid)
            if items:
                high = min(high or 0, len(items) - 1)
                self.highlighted[lid] = high
            else:
                high = self.highlighted[lid] = None
            options = tuple(K.Option(str(i), item_line(self.deal, k, x)) for i, x in enumerate(items))
            ol = K.OptionList(id=lid, options=options, highlighted=high, style=TRADE_LIST)
            money = K.Static(f"Money: {R.money_label(self.deal.money(k))}", id=f"trademoney{k}", style=MONEY)
            title = KY.title_with_key(p, title=self.deal.sides[k].name)
            cols.append(
                K.Column(
                    money,
                    K.Pane(title=title, body=(ol,), classes=""),
                    id=f"tradecol{k}",
                    classes="tradecol",
                    style={"width": "1fr", "height": "auto"},
                )
            )
        box = K.Pane(
            title=self.title_text,
            body=(
                K.Static(SHOP_HINT if self.haggle is not None else HINT, id="tradehint"),
                K.Row(*cols, id="tradecols", style={"height": "auto"}),
                K.Static(self.balance_text(), id="tradebal", style=LINE),
                K.Static(self.message, id="trademsg", style=MONEY),
            ),
            id="tradebox",
            classes="",
            style=TRADE_BOX,
        )
        return K.Root(box, style=DIALOG)

    def balance_text(self) -> str:
        """The running balance: free between companions, else what the left side pays or is paid."""
        if self.deal.free:
            return "Between companions: everything is free."
        cash, who = self.deal.balance(), self.deal.sides[0].name
        if cash < 0:
            return f"{who} pays {R.money_label(-cash)}"
        if cash > 0:
            return f"{who} is paid {R.money_label(cash)}"
        return "Nothing paid yet."

    def side_of_focus(self) -> int | None:
        """The column focused (0 left, 1 right), or None."""
        return LISTS.index(self.focused) if self.focused in LISTS else None

    def highlighted_item(self, k: int) -> TR.Item | None:
        """The item highlighted in column `k`, or None."""
        found = self.deal.items(k)
        i = self.highlighted.get(LISTS[k])
        return found[i] if i is not None and 0 <= i < len(found) else None

    def on_highlighted(self, event: EV.Highlighted) -> None:
        """A highlighted item that can't move: the reason on the status line."""
        k = LISTS.index(event.target) if event.target in LISTS else None
        item = self.highlighted_item(k) if k is not None else None
        self.say((self.deal.problem(k, item, 1) or self.said) if item is not None and k is not None else self.said)

    def action_shift(self, way: int) -> None:
        """An arrow: towards the other column moves the highlighted item there; away from it focuses that column."""
        k = self.side_of_focus()
        if k is None:
            return
        if (way > 0) == (k == 0):
            self.action_move()
        else:
            self.focused = LISTS[1 - k]

    def action_move(self) -> None:
        """Space: the highlighted item to the other side; a stack of more than one asks how many first."""
        k = self.side_of_focus()
        item = self.highlighted_item(k) if k is not None else None
        if item is None or k is None:
            return
        if (why := self.deal.problem(k, item, 1)) is not None:
            self.say(why)
            return
        n = R.count_of(item.obj)
        if n > 1 and self.ctx is not None:
            self.ctx.push(Count(item.obj["name"], n), lambda got: self.moved(k, item, got))  # type: ignore[arg-type]
            return
        self.moved(k, item, None)

    def moved(self, k: int, item: TR.Item, n: int | None) -> None:
        """`n` of `item` (None: all) moved from column `k`, or the reason it can't."""
        if n is not None and n < 1:
            return
        why = self.deal.move(k, item, n)
        self.said = ""
        self.say(why or "")

    def action_haggle(self) -> None:
        """`h`: haggle with the shopkeeper (the caller writes the roll); a good one lowers the prices for the visit."""
        if self.haggle is None:
            self.say(NO_SHOP)
            return
        said, prices = self.haggle()
        if prices is not None:
            self.deal.prices = prices
        self.said = said
        self.say(said)

    def action_done(self) -> None:
        """Enter: the panel closes; True when the trade has something to settle."""
        if self.ctx is not None:
            self.ctx.pop(self.deal.changed())

    def action_back(self) -> None:
        """Escape: everything put back, nothing written."""
        if self.ctx is not None:
            self.ctx.pop(None)


class Count(Presenter):
    """How many of a stack to move: Enter takes the number (default all), Escape moves nothing."""

    HELP_GROUP = "How many"
    MODAL = True
    BINDINGS = (KY.Binding("escape", "back", "Move nothing"),)
    FIELD = "countin"

    def __init__(self, name: str, most: int) -> None:
        """The question for a stack of `most` items called `name`."""
        super().__init__()
        self.what, self.most = name, most
        self.values[self.FIELD] = str(most)
        self.focused = self.FIELD

    def view(self) -> K.Root:
        """The question and the number, in a box."""
        box = K.Pane(
            title="How many",
            body=(
                K.Static(f"How many {TR.plural(self.what)}? (1 to {self.most})", id="countq"),
                K.Input(value=self.values.get(self.FIELD, ""), type=K.INTEGER, id=self.FIELD),
            ),
            id="countbox",
            classes="",
            style=COUNT_BOX,
        )
        return K.Root(box, style=DIALOG)

    def on_submitted(self, event: EV.Submitted) -> None:
        """Enter: the number, kept between 0 and the stack's count (none typed: all)."""
        try:
            n = int(event.value)
        except ValueError:
            n = self.most
        if self.ctx is not None:
            self.ctx.pop(max(0, min(n, self.most)))

    def leave_field(self) -> None:
        """Esc in the field: nothing moved (the screen's binding, as in Textual)."""
        self.action_back()

    def action_back(self) -> None:
        """Escape: nothing moved."""
        if self.ctx is not None:
            self.ctx.pop(None)


class PartnerPick(Presenter):
    """Whom to trade with, when there are several: Enter picks one (pops with their id), Escape nobody."""

    HELP_GROUP = "Trade with"
    MODAL = True
    BINDINGS = (KY.Binding("escape", "back", "Back"),)
    LIST = "partners"

    def __init__(self, choices: list[tuple[str, str]]) -> None:
        """The screen of `choices` ((label, id) pairs)."""
        super().__init__()
        self.choices = choices
        self.highlighted[self.LIST] = 0 if choices else None
        self.focused = self.LIST

    def view(self) -> K.Root:
        """One option per partner, in a list titled "Trade with"."""
        options = tuple(K.Option(pid, label) for label, pid in self.choices)
        ol = K.OptionList(id=self.LIST, options=options, highlighted=self.highlighted.get(self.LIST), style=PARTNERS)
        return K.Root(K.Pane(title="Trade with", body=(ol,), classes=""), style=DIALOG)

    def on_selected(self, event: EV.Selected) -> None:
        """A partner: their id handed back."""
        if event.target == self.LIST and self.ctx is not None:
            self.ctx.pop(event.option)

    def action_back(self) -> None:
        """Escape: nobody."""
        if self.ctx is not None:
            self.ctx.pop(None)
