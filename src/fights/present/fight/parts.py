"""The fight presenter's parts: what the areas draw to, each with the interface of the widget it stands for.

`fight.part(id)` gives the areas (fights.present.fight.owner) one of these, which hold what the widget would show (a
selector's items, the action list's options and highlight, a static's text, a button's state, a log's lines, the map's
text over its MapState) and which the presenter's view reads back. A part's `focus()` moves the presenter's focus to its
id.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from rich.text import Text

from fights.present import kit as K

if TYPE_CHECKING:
    from collections.abc import Callable

    from fights.present.map.state import MapState
    from fights.present.presenter import Presenter


class Part:
    """A part drawn under `id`: shown or not, its border's title and subtitle, the focus."""

    def __init__(self, owner: Presenter, pid: str) -> None:
        """The part `pid` of `owner`'s view."""
        self.owner = owner
        self.id = pid
        self.display = True
        self.border_title = ""
        self.border_subtitle = ""

    def focus(self) -> None:
        """The presenter's focus to this part."""
        self.owner.focused = self.id


class StaticPart(Part):
    """A static's text (`update()`)."""

    def __init__(self, owner: Presenter, pid: str, text: Text | str = "") -> None:
        """The static `pid`, showing `text`."""
        super().__init__(owner, pid)
        self.text: Text | str = text

    def update(self, text: Text | str = "") -> None:
        """Show `text`."""
        self.text = text


class CardsPart(Part):
    """The fighters' bar: its `cards`."""

    def __init__(self, owner: Presenter, pid: str) -> None:
        """The bar `pid`, with nobody in it."""
        super().__init__(owner, pid)
        self.cards: tuple[K.FighterCard, ...] = ()


class ButtonPart(Part):
    """A button: `disabled` or not."""

    def __init__(self, owner: Presenter, pid: str) -> None:
        """The button `pid`, enabled."""
        super().__init__(owner, pid)
        self.disabled = False


class SelectorPart(Part):
    """The fight's one-line choice (ui/widgets.py's Selector): its items, the current one, `changed(id)`."""

    def __init__(self, owner: Presenter, pid: str, title: str, key: str) -> None:
        """The selector `pid` titled `title`, stepped by `key`."""
        super().__init__(owner, pid)
        self.title, self.key = title, key
        self.items: list[tuple[str, Text]] = []
        self.index: int | None = None
        self.changed: Callable[[str | None], None] = lambda _value: None

    @property
    def value(self) -> str | None:
        """The id of the current choice, or None."""
        return self.items[self.index][0] if self.index is not None and self.items else None

    def set_items(self, items: list, current: str | None = None) -> None:
        """The choices, keeping `current` when it is one of them (else the first)."""
        self.items = list(items)
        ids = [i for i, _ in self.items]
        self.index = ids.index(current) if current in ids else 0 if self.items else None

    def action_step(self, d: int) -> None:
        """Step `d` choices along (wrapping round) and tell the owner."""
        if not self.items:
            return
        self.index = ((self.index or 0) + d) % len(self.items)
        self.changed(self.value)

    def pick(self, value: str) -> None:
        """The choice `value` (a step or a click the host reported), told to the owner."""
        ids = [i for i, _ in self.items]
        if value in ids:
            self.index = ids.index(value)
            self.changed(self.value)

    def component(self, style: dict[str, str] | None = None) -> K.Selector:
        """The kit's Selector of this part."""
        look = {**K.SELECTOR_STYLE, **(style or {})}
        if not self.display:
            look["display"] = "none"
        return K.Selector(
            title=self.title, key=self.key, items=tuple(self.items), index=self.index, id=self.id, style=look
        )


class ListPart(Part):
    """An option list: its options (kit Options) and the highlighted one."""

    def __init__(self, owner: Presenter, pid: str) -> None:
        """The empty list `pid`."""
        super().__init__(owner, pid)
        self.options: list[K.Option] = []
        self.highlighted: int | None = None

    def set_options(self, options: list[K.Option]) -> None:
        """The list's options, replaced by `options` (nothing highlighted, as OptionList.clear_options())."""
        self.options = list(options)
        self.highlighted = None


class LogPart(Part):
    """A RichLog: its lines in a LogBuffer the view's Log reads; the strip's rows and its following."""

    def __init__(self, owner: Presenter, pid: str, max_lines: int | None = None) -> None:
        """The empty log `pid` (`max_lines`: RichLog's)."""
        super().__init__(owner, pid)
        self.buffer = K.LogBuffer(max_lines=max_lines)
        self.rows: int | None = None
        self.bottom = True  # scrolled to its last line, as the host says (a host that scrolls it tells)

    def write(self, text: Text | str, scroll_end: bool | None = None) -> None:  # noqa: ARG002, FBT001  RichLog.write()'s signature
        """Append `text`."""
        self.buffer.write(text)

    def clear(self) -> None:
        """No lines."""
        self.buffer.clear()

    def scroll_end(self, **_kw: object) -> None:
        """To the last line (the host's Log follows the end)."""

    def at_bottom(self) -> bool:
        """At its last line (the hosts follow the end)."""
        return self.bottom

    def set_rows(self, rows: int) -> None:
        """The strip's height in rows (its border's included)."""
        self.rows = rows


class MapPart(Part):
    """The map pane: a MapView's interface over the presenter's MapState (its fields and actions are the state's).

    `update(text)` keeps the pane's text (the map, its legend and the off-screen line, as Board draws it); the
    callbacks Board sets (`pick`, `clear`, `blurred`, `redraw`, `describe`, `pick_fighter`, `actor_cell`,
    `fighter_cells`) are called by the presenter for the state's events.
    """

    OWN = frozenset(
        {
            "owner",
            "id",
            "display",
            "border_title",
            "border_subtitle",
            "state",
            "text",
            "grid_lines",
            "pick",
            "clear",
            "blurred",
            "redraw",
            "describe",
            "pick_fighter",
            "actor_cell",
            "fighter_cells",
            "on_z",
        }
    )

    def __init__(self, owner: Presenter, pid: str, state: MapState) -> None:
        """The map `pid` over `state` (the presenter's `maps[pid]`)."""
        object.__setattr__(self, "state", state)
        super().__init__(owner, pid)
        self.text: Text = Text()
        self.grid_lines: int | None = None  # the lines of `text` the map's cells take (the legend follows)
        self.pick: Callable[[tuple[int, int]], None] = lambda _cell: None
        self.clear: Callable[[], None] = lambda: None
        self.blurred: Callable[[], None] = lambda: None
        self.redraw: Callable[[], None] = lambda: None
        self.describe: Callable[[tuple[int, int]], str | None] | None = None
        self.pick_fighter: Callable[[tuple[int, int]], None] | None = None
        self.actor_cell: Callable[[], tuple | None] = lambda: None
        self.fighter_cells: Callable[[], list] = list
        self.on_z = None
        state.redraw = lambda: self.redraw()  # noqa: PLW0108  Board sets `redraw` later

    def __getattr__(self, name: str) -> object:
        """The state's field or action `name` (view.cursor, view.play(), ...)."""
        return getattr(object.__getattribute__(self, "state"), name)

    def __setattr__(self, name: str, value: object) -> None:
        """A part's own attribute, else the state's field."""
        if name in MapPart.OWN:
            object.__setattr__(self, name, value)
        else:
            setattr(self.state, name, value)

    def update(self, text: Text) -> None:
        """Show `text` (the map pane's whole content)."""
        self.text = text

    def render(self) -> Text:
        """What the pane shows (MapView.render()'s): the map, its legend and the off-screen line."""
        return self.text
