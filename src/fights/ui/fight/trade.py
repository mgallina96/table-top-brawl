"""The trade panel (the trade change): two inventories side by side, items moved from one to the other.

`TradeScreen` is a modal screen over the peaceful place (`PeaceApp`, `T`) and the world screen (`WorldApp`, `r`): the
acting party fighter's side on the left, the partner's on the right, each with their money on top and their held
object and pack below, every item with its price (none between companions). The arrow towards the other column (or
space) moves the highlighted item; a stack asks how many (`CountScreen`, default all). An item that can't move is
greyed, and the status line says why. Enter closes and settles (dismissed with True when something went either way),
Escape puts everything back (None). The screen works on the engine's `Deal` (copies of the two statuses): the caller
settles it. `PartnerScreen` picks whom to trade with when there are several.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar

from rich.text import Text
from textual.binding import Binding, BindingType
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Input, OptionList, Static
from textual.widgets.option_list import Option

from fights.engine import resolve as R
from fights.engine import trade as TR
from fights.ui.panels import Panel, PanelKeys, panel_bindings, title_with_key

if TYPE_CHECKING:
    from collections.abc import Callable

    from textual.app import ComposeResult

    from fights.engine.npcs import Prices

LISTS = ("tradeleft", "traderight")
TRADE_CSS = """
TradeScreen { align: center middle; }
#tradebox { width: 96; height: auto; max-height: 30; border: round $warning; background: $surface; padding: 0 1; }
#tradecols { height: auto; }
.tradecol { width: 1fr; height: auto; }
.trademoney { height: 1; padding: 0 1; color: $warning; }
#tradeleft, #traderight { height: auto; min-height: 3; max-height: 18; }
#tradebal { height: 1; padding: 0 1; }
#trademsg { height: 1; padding: 0 1; color: $warning; }
CountScreen, PartnerScreen { align: center middle; }
#countbox { width: 50; height: auto; border: round $warning; background: $surface; padding: 0 1; }
#partners { width: 60; height: auto; max-height: 16; border: round $warning; }
"""
HINT = "→/← or space: move the item across · Enter: done · Esc: put everything back"
SHOP_HINT = HINT + " · h: haggle"
NO_SHOP = "only a shopkeeper haggles"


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


class TradeScreen(PanelKeys, ModalScreen):
    """The trade panel of a `Deal`: moves on copies; Enter settles (True when something moved), Escape puts back."""

    HELP_GROUP = "Trade"
    PANELS = (Panel("tradeleft", "Left", "a"), Panel("traderight", "Right", "b"))
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("enter", "done", "Done: settle the trade", priority=True),
        Binding("escape", "back", "Put everything back"),
        Binding("right", "shift(1)", "Move to the right", show=False),
        Binding("left", "shift(-1)", "Move to the left", show=False),
        Binding("space", "move", "Move the item across"),
        Binding("h", "haggle", "Haggle (a shopkeeper, once a visit)"),
        *panel_bindings(PANELS),
    ]
    CSS = TRADE_CSS

    def __init__(
        self,
        deal: TR.Deal,
        title: str | None = None,
        haggle: Callable[[], tuple[str, Prices | None]] | None = None,
    ) -> None:
        """The panel for `deal` (side 0 on the left), titled `title` (default: the two names).

        `haggle` (a shop's): `h` calls it; it answers what to say and, when the haggle met, the visit's new prices.
        """
        super().__init__()
        self.deal = deal
        self.title_text = title or f"{deal.sides[0].name} trades with {deal.sides[1].name}"
        self.message = ""
        self.said = ""  # the haggle's words, kept on the status line while the item highlighted has no reason
        self.haggle = haggle

    def compose(self) -> ComposeResult:
        """The two columns (money over items), the balance and the status line."""
        with Vertical(id="tradebox"):
            yield Static(SHOP_HINT if self.haggle is not None else HINT, classes="dim")
            with Horizontal(id="tradecols"):
                for k, lid in enumerate(LISTS):
                    with Vertical(classes="tradecol"):
                        yield Static(id=f"trademoney{k}", classes="trademoney")
                        yield OptionList(id=lid)
            yield Static(id="tradebal")
            yield Static(id="trademsg")

    def on_mount(self) -> None:
        """Titled, drawn, the left column focused."""
        self.query_one("#tradebox").border_title = self.title_text
        for p, side in zip(self.PANELS, self.deal.sides, strict=True):
            self.query_one(f"#{p.id}").border_title = title_with_key(p, title=side.name)
        self.draw()
        self.query_one("#tradeleft", OptionList).focus()

    # ------------------------------------------------------------------ drawing
    def draw(self) -> None:
        """Both columns, the money, the balance (highlights kept)."""
        for k, lid in enumerate(LISTS):
            ol = self.query_one(f"#{lid}", OptionList)
            keep = ol.highlighted
            ol.clear_options()
            ol.add_options([Option(item_line(self.deal, k, x), id=str(i)) for i, x in enumerate(self.deal.items(k))])
            if ol.option_count:
                ol.highlighted = min(keep or 0, ol.option_count - 1)
            money = R.money_label(self.deal.money(k))
            self.query_one(f"#trademoney{k}", Static).update(f"Money: {money}")
        self.query_one("#tradebal", Static).update(self.balance_text())
        self.say(self.message)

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

    def say(self, text: str) -> None:
        """The status line."""
        self.message = text
        self.query_one("#trademsg", Static).update(text)

    def side_of_focus(self) -> int | None:
        """The column focused (0 left, 1 right), or None."""
        focused = self.focused
        return LISTS.index(focused.id) if focused is not None and focused.id in LISTS else None

    def highlighted_item(self, k: int) -> TR.Item | None:
        """The item highlighted in column `k`, or None."""
        ol = self.query_one(f"#{LISTS[k]}", OptionList)
        found = self.deal.items(k)
        return found[ol.highlighted] if ol.highlighted is not None and ol.highlighted < len(found) else None

    def on_option_list_option_highlighted(self, ev: OptionList.OptionHighlighted) -> None:
        """A highlighted item that can't move: the reason on the status line."""
        ev.stop()
        k = LISTS.index(ev.option_list.id) if ev.option_list.id in LISTS else None
        item = self.highlighted_item(k) if k is not None else None
        self.say((self.deal.problem(k, item, 1) or self.said) if item is not None else self.said)

    def on_option_list_option_selected(self, ev: OptionList.OptionSelected) -> None:
        """OptionList's own Enter is the screen's Done (a priority binding): nothing here."""
        ev.stop()

    # ------------------------------------------------------------------ keys
    def action_shift(self, way: int) -> None:
        """An arrow: towards the other column moves the highlighted item there; away from it focuses that column."""
        k = self.side_of_focus()
        if k is None:
            return
        if (way > 0) == (k == 0):
            self.action_move()
        else:
            self.query_one(f"#{LISTS[1 - k]}", OptionList).focus()

    def action_move(self) -> None:
        """Space: the highlighted item to the other side; a stack of more than one asks how many first."""
        k = self.side_of_focus()
        item = self.highlighted_item(k) if k is not None else None
        if item is None:
            return
        if (why := self.deal.problem(k, item, 1)) is not None:
            self.say(why)
            return
        n = R.count_of(item.obj)
        if n > 1:
            self.app.push_screen(CountScreen(item.obj["name"], n), lambda got: self.moved(k, item, got))
            return
        self.moved(k, item, None)

    def moved(self, k: int, item: TR.Item, n: int | None) -> None:
        """`n` of `item` (None: all) moved from column `k`, or the reason it can't; redrawn."""
        if n is not None and n < 1:
            return
        why = self.deal.move(k, item, n)
        self.message, self.said = why or "", ""
        self.draw()

    def action_haggle(self) -> None:
        """`h`: haggle with the shopkeeper (the caller writes the roll); a good one lowers the prices for the visit."""
        if self.haggle is None:
            self.say(NO_SHOP)
            return
        said, prices = self.haggle()
        self.message = said
        if prices is not None:
            self.deal.prices = prices
        self.said = said
        self.draw()

    def action_done(self) -> None:
        """Enter: the panel closes; True when the trade has something to settle."""
        self.dismiss(self.deal.changed())

    def action_back(self) -> None:
        """Escape: everything put back, nothing written."""
        self.dismiss(None)


class CountScreen(ModalScreen):
    """How many of a stack to move: Enter takes the number (default all), Escape moves nothing."""

    HELP_GROUP = "How many"
    BINDINGS: ClassVar[list[BindingType]] = [Binding("escape", "back", "Move nothing")]
    CSS = TRADE_CSS

    def __init__(self, name: str, most: int) -> None:
        """The question for a stack of `most` items called `name`."""
        super().__init__()
        self.what, self.most = name, most

    def compose(self) -> ComposeResult:
        """The question and the number."""
        with Vertical(id="countbox"):
            yield Static(f"How many {TR.plural(self.what)}? (1 to {self.most})")
            yield Input(str(self.most), type="integer", id="countin")

    def on_mount(self) -> None:
        """The number focused, titled."""
        self.query_one("#countbox").border_title = "How many"
        self.query_one("#countin", Input).focus()

    def on_input_submitted(self, ev: Input.Submitted) -> None:
        """Enter: the number, kept between 1 and the stack's count."""
        ev.stop()
        try:
            n = int(ev.value)
        except ValueError:
            n = self.most
        self.dismiss(max(0, min(n, self.most)))

    def action_back(self) -> None:
        """Escape: nothing moved."""
        self.dismiss(None)


class PartnerScreen(ModalScreen):
    """Whom to trade with, when there are several: Enter picks one (its id handed back), Escape nobody."""

    HELP_GROUP = "Trade with"
    BINDINGS: ClassVar[list[BindingType]] = [Binding("escape", "back", "Back")]
    CSS = TRADE_CSS

    def __init__(self, choices: list[tuple[str, str]]) -> None:
        """The screen of `choices` ((label, id) pairs)."""
        super().__init__()
        self.choices = choices

    def compose(self) -> ComposeResult:
        """One option per partner."""
        yield OptionList(*(Option(label, id=pid) for label, pid in self.choices), id="partners")

    def on_mount(self) -> None:
        """The list focused, titled."""
        ol = self.query_one("#partners", OptionList)
        ol.border_title = "Trade with"
        ol.focus()

    def on_option_list_option_selected(self, ev: OptionList.OptionSelected) -> None:
        """A partner: their id handed back."""
        ev.stop()
        self.dismiss(ev.option.id)

    def action_back(self) -> None:
        """Escape: nobody."""
        self.dismiss(None)
