"""The interactive components' own keys, as Textual's widgets answer them, for the hosts without Textual's widgets.

`answer(component, key, page)` is what a focused component does with a key: `None` when the key isn't one of its
own (the router offers it to the bindings next), else the events it produces (an empty list: the key is taken and
nothing changes, as Textual's `home` on the first option). The Textual adapter never calls this: the native widgets
answer and report. `tests/test_presenters.py` drives both with the same keys and finds the same state after each one.

An option list (Textual 8.2's OptionList): `up` / `down` move to the previous / next enabled option, wrapping as
Textual does; `home` / `end` the first / last enabled one; `pageup` / `pagedown` a page of `page` lines from the
highlighted option's first line, then the nearest enabled option in that direction (no wrap); with nothing
highlighted, `down` and `pageup` take the first enabled option, `up` and `pagedown` the last; `enter` selects the
highlighted option unless it's disabled.
A selection list adds `space` (and `enter`) toggling the highlighted option. A button: `enter` presses it. A text
field: a printable key is typed at the end, `backspace` takes the last character off.
"""

from __future__ import annotations

import unicodedata
from typing import TYPE_CHECKING

from fights.present import events as EV
from fights.present import kit as K

if TYPE_CHECKING:
    from collections.abc import Sequence

    from fights.present.events import Event

DEFAULT_PAGE = 10  # a list's page in lines when the host can't measure it
# the Unicode names of the keys whose name isn't their character's words joined by underscores (textual.keys, 8.2)
KEY_NAMES = {
    "slash": "SOLIDUS",
    "backslash": "REVERSE SOLIDUS",
    "at": "COMMERCIAL AT",
    "minus": "HYPHEN-MINUS",
    "hyphen_minus": "HYPHEN-MINUS",
    "plus": "PLUS SIGN",
    "underscore": "LOW LINE",
    "less_than_sign": "LESS-THAN SIGN",
    "greater_than_sign": "GREATER-THAN SIGN",
}


def unicode_char(key: str) -> str | None:
    """The printable character a key's name names (`question_mark`, `plus`), or None."""
    try:
        char = unicodedata.lookup(KEY_NAMES.get(key, key.replace("_", " ")))
    except KeyError:
        return None
    return char if len(char) == 1 and char.isprintable() else None


def first_enabled(options: Sequence[K.Option]) -> int | None:
    """The first enabled option's index, or None."""
    return next((i for i, o in enumerate(options) if not o.disabled), None)


def last_enabled(options: Sequence[K.Option]) -> int | None:
    """The last enabled option's index, or None."""
    return next((i for i in range(len(options) - 1, -1, -1) if not options[i].disabled), None)


def next_enabled(options: Sequence[K.Option], anchor: int | None, direction: int) -> int | None:
    """The next enabled option from `anchor` in `direction`, wrapping (none enabled: the anchor)."""
    if anchor is None:
        return (first_enabled(options) if direction == 1 else last_enabled(options)) if options else None
    count = len(options)
    index = anchor
    for _ in range(count):
        index = (index + direction) % count
        if not options[index].disabled:
            return index
    return anchor


def next_enabled_no_wrap(options: Sequence[K.Option], anchor: int, direction: int) -> int | None:
    """The nearest enabled option from `anchor` (itself included) in `direction`, without wrapping, or None."""
    index = anchor
    while 0 <= index < len(options):
        if not options[index].disabled:
            return index
        index += direction
    return None


def page_move(options: Sequence[K.Option], highlighted: int, direction: int, page: int) -> int | None:
    """Where `pageup` (-1) / `pagedown` (1) lands from `highlighted`, a page being `page` lines."""
    lines = [i for i, o in enumerate(options) for _ in range(o.lines)]  # each line's option
    first_line = lines.index(highlighted)
    y = max(0, min(first_line + direction * page, len(lines) - 1))
    return next_enabled_no_wrap(options, lines[y], direction)


def list_move(ol: K.OptionList, key: str, page: int) -> int | None:
    """The highlighted index after `key` (one of the moves)."""
    opts, h = ol.options, ol.highlighted
    if key in {"up", "down"}:
        return next_enabled(opts, h, -1 if key == "up" else 1)
    if key in {"home", "end"}:
        return first_enabled(opts) if key == "home" else last_enabled(opts)
    if h is None:
        return first_enabled(opts) if key == "pageup" else last_enabled(opts)
    return page_move(opts, h, -1 if key == "pageup" else 1, page)


MOVES = frozenset({"up", "down", "home", "end", "pageup", "pagedown"})


def list_moved(ol: K.OptionList, key: str, page: int) -> list[Event]:
    """A move's events: the new highlight, or none (Textual reports one only when it changes, never a disabled one)."""
    new = list_move(ol, key, page) if ol.options else None
    if new == ol.highlighted or new is None or ol.options[new].disabled:
        return []
    return [EV.Highlighted(ol.id or "", ol.options[new].id, new)]


def list_picked(ol: K.OptionList) -> list[Event]:
    """Enter (and a selection list's space): the highlighted option selected, or toggled; none when disabled."""
    option = ol.highlighted_option
    if option is None or option.disabled:
        return []
    if isinstance(ol, K.SelectionList):
        return [EV.Toggled(ol.id or "", option.id, option.id not in ol.selected)]
    return [EV.Selected(ol.id or "", option.id, ol.highlighted or 0)]


def option_list(ol: K.OptionList, key: str, page: int) -> list[Event] | None:
    """An option list's answer to `key` (see the module's docstring)."""
    if key in MOVES:
        return list_moved(ol, key, page)
    if key == "enter" or (isinstance(ol, K.SelectionList) and key == "space"):
        return list_picked(ol)
    return None


def key_char(key: str) -> str | None:
    """The character a key types (a letter, `space`, `question_mark`), or None for a key that types nothing."""
    if len(key) == 1:
        return key
    if key == "space":
        return " "
    if "+" in key:
        return None
    return unicode_char(key)


def text_field(field: K.Input, key: str) -> list[Event] | None:
    """A text field's answer: a printable key typed at the end, `backspace` the last character off."""
    if key == "backspace":
        return [EV.Changed(field.id or "", field.value[:-1])] if field.value else []
    char = key_char(key)
    if char is None:
        return None
    return [EV.Changed(field.id or "", field.value + char)]


def answer(component: K.Component, key: str, page: int = DEFAULT_PAGE) -> list[Event] | None:
    """What the focused `component` does with `key`: its events, or None when the key isn't its own."""
    if isinstance(component, K.OptionList):
        return option_list(component, key, page)
    if isinstance(component, K.Button):
        return [EV.Pressed(component.id or "")] if key == "enter" else None
    if isinstance(component, K.Input):
        return text_field(component, key)
    return None


def click(component: K.Component, option: str | None = None) -> list[Event]:
    """What a click on `component` (on its option `option`) produces: a press, or a highlight and a selection."""
    if isinstance(component, K.Button):
        return [EV.Pressed(component.id or "")]
    if isinstance(component, K.OptionList) and option is not None:
        index = component.index_of(option)
        if index is None or component.options[index].disabled:
            return []
        out: list[Event] = []
        if index != component.highlighted:
            out.append(EV.Highlighted(component.id or "", option, index))
        if isinstance(component, K.SelectionList):
            out.append(EV.Toggled(component.id or "", option, option not in component.selected))
        else:
            out.append(EV.Selected(component.id or "", option, index))
        return out
    return []
