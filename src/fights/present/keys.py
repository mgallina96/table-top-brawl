"""Keys: binding rows as data, panel keys, how a key is shown, and the router that sends a key where it goes.

A presenter's `BINDINGS` are `Binding` rows (the TUI's Textual fields: key, action, description, show, priority), so
the screens' tables carried over unchanged. `Panel` rows are a screen's panel keys: a plain letter that focuses a pane,
shown in the pane's border (`title_with_key()`).

`route()` is the order the TUI (Textual) sent a key in, kept by every host: the priority bindings (the program's,
then the presenter's), the focused component's own keys (`fights.present.behave`; a text field takes every printable
key, and Esc leaves it for its pane), the bindings of the panes holding it (`Pane.bindings`, the innermost first), the
presenter's bindings, the program's, then Tab and shift+Tab.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, NamedTuple

from fights.present import behave as BH
from fights.present import events as EV
from fights.present import kit as K

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Iterator

    from fights.present.presenter import Presenter

# how Textual shows a key (textual.keys.KEY_DISPLAY_ALIASES, 8.2): the parity test compares key_display() with it
DISPLAY = {
    "up": "↑",
    "down": "↓",
    "left": "←",
    "right": "→",
    "backspace": "⌫",
    "escape": "esc",
    "enter": "⏎",
    "minus": "-",
    "space": "space",
    "pagedown": "pgdn",
    "pageup": "pgup",
    "delete": "del",
}
TAB, SHIFT_TAB, ESCAPE = "tab", "shift+tab", "escape"
MORE = "ctrl+k"  # opens the list of a screen's rarer settings: a binding on `ctrl+k o` is the list's `o`


@dataclass(frozen=True)
class Binding:
    """A key binding as data (Textual's Binding fields): the router, the footer and the keys screen read it.

    `key` may name several keys joined by commas; one pressed after another is written with a space (`ctrl+k o`): it
    never matches a single key, the ctrl+k list answers it (presenter.MorePresenter). `action` is a presenter's
    `action_<name>` with literal arguments (`count(1)`, `focus_panel('menu')`), or a program's (`quit`, `keys`).
    """

    key: str
    action: str
    description: str = ""
    show: bool = True
    priority: bool = False
    key_display: str | None = None
    tooltip: str = ""

    @property
    def keys(self) -> tuple[str, ...]:
        """The keys it binds."""
        return tuple(k.strip() for k in self.key.split(","))

    def parse_key(self) -> tuple[list[str], str]:
        """Its (first) key as Textual parses one: (modifiers, key)."""
        *modifiers, key = self.keys[0].split("+")
        return modifiers, key


class Panel(NamedTuple):
    """One panel of a screen: the id of its widget (no `#`), its title and the key that focuses it."""

    id: str
    title: str
    key: str


def title_with_key(panel: Panel, extra: str = "", *, title: str | None = None) -> str:
    """The border title of `panel`: its title (or `title`) and its key in parentheses, then `extra`."""
    return f"{panel.title if title is None else title} ({panel.key}){extra}"


def hidden_message(panel: Panel, template: str = "The {} pane isn't shown now") -> str:
    """What to tell the user when `panel`'s key finds nothing to focus (`template`: the sentence, {} the title)."""
    return template.format(panel.title.lower())


def panel_bindings(panels: Iterable[Panel]) -> list[Binding]:
    """The bindings of `panels`: each key calls `focus_panel('id')` (hidden from the footer)."""
    return [Binding(p.key, f"focus_panel('{p.id}')", f"Focus {p.title}", show=False) for p in panels]


def parse_action(action: str) -> tuple[str, tuple]:
    """An action string's name and its literal arguments: `count(-1)` gives ("count", (-1,))."""
    name, paren, rest = action.partition("(")
    if not paren:
        return name.strip(), ()
    args = ast.literal_eval(f"({rest.removesuffix(')')},)") if rest.strip(") ") else ()
    return name.strip(), tuple(args)


def format_key(key: str) -> str:
    """A key without its modifiers as Textual shows it: an alias, the character its name names, else the name."""
    if key in DISPLAY:
        return DISPLAY[key]
    return BH.unicode_char(key) or key


def key_display(binding: Binding) -> str:
    """How the keys screen and the footer show a binding's key (Textual's App.get_key_display())."""
    if binding.key_display:
        return binding.key_display
    first, *then = binding.keys[0].split(" ")
    if then:
        return " ".join(key_display(Binding(k, binding.action)) for k in (first, *then))
    modifiers, key = binding.parse_key()
    shown = format_key(key)
    if "ctrl" in modifiers:
        modifiers = [m for m in modifiers if m != "ctrl"]
        shown = f"^{shown}"
    return "+".join([*modifiers, shown])


class KeyRow(NamedTuple):
    """A row of the keys screen: its keys as shown, what they do, the keys Enter presses, the words a filter finds."""

    keys: str
    description: str
    press: tuple[str, ...] = ()  # none: a line of text, which does nothing
    words: str = ""


def binding_rows(
    bindings: Iterable[Binding], display: Callable[[Binding], str] = key_display, before: tuple[str, ...] = ()
) -> list[KeyRow]:
    """Bindings as the keys screen's rows: those with the same description share a row, keys in declaration order.

    Enter on a row presses its first key, `before` pressed first (the panel's whose keys they are).
    """
    merged: dict[str, list[Binding]] = {}
    for b in bindings:
        merged.setdefault(b.tooltip or b.description, []).append(b)
    return [
        KeyRow(
            " ".join(display(b) for b in same),
            desc,
            (*before, *same[0].keys[0].split(" ")),
            f"{same[0].description} {desc}",
        )
        for desc, same in merged.items()
    ]


def more_bindings(bindings: Iterable[Binding]) -> list[Binding]:
    """The bindings of the ctrl+k list among `bindings`, each on the key it has there (`o` for `ctrl+k o`)."""
    prefix = f"{MORE} "
    return [replace(b, key=b.key.removeprefix(prefix)) for b in bindings if b.key.startswith(prefix)]


def key_groups(
    presenter: Presenter,
    app_group: str | None,
    app_bindings: Iterable[Binding],
    display: Callable[[Binding], str] = key_display,
) -> list[tuple[str, list[KeyRow]]]:
    """The keys screen's groups: the presenter's keys (when it has a HELP_GROUP), then the program's (if any)."""
    app_bindings = tuple(app_bindings)
    groups = [(app_group or "", binding_rows(app_bindings, display))] if app_bindings else []
    if presenter.HELP_GROUP:
        groups.insert(0, (presenter.HELP_GROUP, binding_rows(presenter.BINDINGS, display)))
    return groups


def binding_for(bindings: Iterable[Binding], key: str, *, priority: bool | None = None) -> Binding | None:
    """The first of `bindings` on `key` (`priority`: only those with that priority; None: any)."""
    return next((b for b in bindings if key in b.keys and (priority is None or b.priority == priority)), None)


def scoped_chain(presenter: Presenter, root: K.Component | None = None) -> list[list[Binding]]:
    """The bindings of the panes holding the focused component, the innermost first (what Textual's chain holds).

    `root`: the presenter's view when the caller has it.
    """
    cid = presenter.focused
    if not cid:
        return []
    root = presenter.view() if root is None else root
    up = K.parents(root)
    node = K.find(root, cid)
    out = []
    while node is not None:
        if isinstance(node, (K.Pane, K.Static)) and getattr(node, "bindings", ()):
            out.append(list(node.bindings))
        node = up.get(id(node))
    return out


def scoped_binding(
    presenter: Presenter, component: K.Component, key: str, root: K.Component | None = None
) -> Binding | None:
    """The binding on `key` of the innermost pane holding `component` that binds it, or None.

    A pane's bindings act while the focus is inside it, the innermost first (a Textual widget's own BINDINGS).
    `root`: the presenter's view when the caller has it.
    """
    root = presenter.view() if root is None else root
    up = K.parents(root)
    node = K.find(root, component.id) if component.id else None
    while node is not None:
        if isinstance(node, (K.Pane, K.Static)) and (b := binding_for(getattr(node, "bindings", ()), key)) is not None:
            return b
        node = up.get(id(node))
    return None


class LiveBindings:
    """A presenter's `BINDINGS` that follow its state: the class reads every row, an instance the live ones.

    `BINDINGS = KY.LiveBindings(rows)`: `Presenter.binding_live(action)` says whether a row's action is live now (the
    world screen's DM keys only in the DM view), so the router, the footer and the keys screen (all reading the
    instance's BINDINGS) follow it, as Textual's check_action() did.
    """

    def __init__(self, rows: Iterable[Binding]) -> None:
        """The rows, in order."""
        self.rows = tuple(rows)

    def __get__(self, obj: object, cls: type | None = None) -> tuple[Binding, ...]:
        """Every row (on the class), else the rows whose action the presenter has live now."""
        if obj is None:
            return self.rows
        live = obj.binding_live  # type: ignore[attr-defined]
        return tuple(b for b in self.rows if live(parse_action(b.action)[0]))

    def __iter__(self) -> Iterator[Binding]:
        """Every row (the descriptor read off a class's __dict__ is a table too)."""
        return iter(self.rows)

    def __len__(self) -> int:
        """How many rows."""
        return len(self.rows)

    def __getitem__(self, k: int | slice) -> Binding | tuple[Binding, ...]:
        """A row, or a slice of the rows."""
        return self.rows[k]


class Skip(Exception):  # noqa: N818  Textual's name for it is SkipAction
    """An action steps aside (Textual's SkipAction): the key goes on as if the binding weren't there."""


def merged_bindings(base: Iterable[Binding], own: Iterable[Binding]) -> list[Binding]:
    """A subclass's bindings over its base's, as Textual merges them: a key `own` rebinds keeps its place.

    (DOMNode._merge_bindings(): the base's keys in order, each rebound key replaced where it was, then the new keys.)
    """
    keys: dict[str, Binding] = {}
    for b in (*base, *own):
        for key in b.keys:
            keys[key] = b
    out: list[Binding] = []
    for b in keys.values():
        if not out or out[-1] is not b:
            out.append(b)
    return out


MAP_ACTION = "map."  # a `kit.Map`'s owner binding whose action is the map's own (`map.fit`), not the presenter's


def route(  # noqa: PLR0911, PLR0912  one return per step of Textual's order
    presenter: Presenter, app_bindings: Iterable[Binding], key: str, page: int = BH.DEFAULT_PAGE
) -> str | bool:
    """Send `key` where Textual would: True when the presenter took it, else the program's action, else False.

    `page`: the focused list's page in lines (its `pageup` / `pagedown`).
    """
    app_bindings = tuple(app_bindings)
    presenter.key_seen(key)
    if (b := binding_for(app_bindings, key, priority=True)) is not None:
        return b.action
    if binding_for(presenter.BINDINGS, key, priority=True) is not None and presenter.handle(EV.Key(key)):
        return True
    component = presenter.focused_component()
    if component is not None:
        if isinstance(component, K.Input) and key == ESCAPE:
            presenter.leave_field()
            return True
        if isinstance(component, K.Map) and (own := binding_for(component.bindings, key)) is not None:
            try:  # the map's owner's keys first (a MapView subclass's BINDINGS before MapView's)
                presenter.map_action(component.id or "", own.action)
            except Skip:
                pass
            else:
                return True
        if isinstance(component, K.Map):  # a focused map's keys come first, as MapView's bindings do in Textual
            answer = BH.map_key(presenter.maps.get(component.id or ""), key)
        else:
            selected = component.id is not None and component.id == getattr(presenter, "field_selected", None)
            answer = BH.answer(component, key, page, presenter.highlighted.get(component.id or ""), selected=selected)
        if answer is not None:
            for event in answer:
                presenter.handle(event)
            return True
        if (scoped := scoped_binding(presenter, component, key)) is not None:
            presenter.run_action(scoped.action)
            return True
    if binding_for(presenter.BINDINGS, key) is not None and presenter.handle(EV.Key(key)):
        return True
    if (b := binding_for(app_bindings, key)) is not None:
        return b.action
    if key in {TAB, SHIFT_TAB}:
        presenter.move_focus(1 if key == TAB else -1)
        return True
    return False
