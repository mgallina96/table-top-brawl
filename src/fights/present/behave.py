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
field: a printable key is typed at the end, `backspace` takes the last character off; an integer field refuses what
would leave it outside Textual's integer pattern (the key is taken, nothing changes). A field focused by a key or by
the program has its whole text selected (Textual's `select_on_focus`; a click doesn't select): a printable key then
replaces the text, `backspace` empties it.

The editor's components (Textual 8.2): a tree answers `Tree.BINDINGS` and the scroll keys it inherits, its cursor a
line over the shown nodes clamped to them (`cursor_line`'s validator), a move to the hidden root or to no node landing
on the first line, `enter` selecting the cursor's node and opening or closing it (`auto_expand`), `space` toggling it;
a collapsible's title toggles on `enter`; the tab bar moves on `left` / `right`, wrapping; a closed choice opens on
`enter`, `down`, `space` or `up` with its value highlighted, and its open overlay is an option list whose `enter`
picks and closes and whose `escape` closes; a tick box toggles on `enter` or `space`; a code editor types as a field
does (`enter` a new line) and leaves `escape` to the bindings.
"""

from __future__ import annotations

import re
import unicodedata
from typing import TYPE_CHECKING

from fights.present import events as EV
from fights.present import kit as K

if TYPE_CHECKING:
    from collections.abc import Sequence

    from fights.present.events import Event
    from fights.present.map.state import MapState

DEFAULT_PAGE = 10  # a list's page in lines when the host can't measure it
INTEGER_PATTERN = re.compile(r"[-+]?(?:\d*|\d+_)*")  # textual.widgets._input._RESTRICT_TYPES["integer"], 8.2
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


def text_field(field: K.Input, key: str, *, selected: bool = False) -> list[Event] | None:  # noqa: PLR0911  one per key
    """A text field's answer: a printable key typed at the end, `backspace` the last character off.

    `selected`: its whole text is selected (focused by a key or the program: Textual's `select_on_focus`), so a
    printable key replaces it and `backspace` empties it.
    """
    selected = selected and bool(field.value)
    if key == "enter":  # Textual's Input binds it: Submitted, and no screen binding on Enter below a priority one
        return [EV.Submitted(field.id or "", field.value)]
    if key == "backspace":
        if not field.value:
            return []
        return changed(field, "" if selected else field.value[:-1])
    if key == "right" and not selected and len(field.suggestion) > len(field.value):
        return changed(field, field.suggestion)  # the cursor at the end: the suggestion taken (Input's cursor_right)
    char = key_char(key)
    if char is None:
        return None
    value = char if selected else field.value + char
    if field.type == K.INTEGER and INTEGER_PATTERN.fullmatch(value) is None:
        return []
    if field.max_length and len(value) > field.max_length:  # Input.max_length: the key refused
        return []
    return changed(field, value)


def changed(field: K.Input, value: str) -> list[Event]:
    """A text field's Changed for `value`, with whether it passes the field's range (Input.Changed's validation)."""
    return [EV.Changed(field.id or "", value, K.range_valid(value, field.valid_range))]


# ---------------------------------------------------------------------- the editor's components

TREE_SCROLL_ONLY = frozenset({"left", "right"})  # the tree takes them (it scrolls sideways): no cursor change
FIRST = "\x00first"  # sibling_target(): the cursor to the first line (a move to the hidden root, or to no node)
SIBLING_KEYS = frozenset({"shift+left", "shift+right", "shift+up", "shift+down"})


def cursor_line(tree: K.Tree) -> int:
    """The cursor's line among the shown nodes (-1: no cursor, or its node hidden)."""
    ids = [n.id for n, _ in tree.lines()]
    return ids.index(tree.cursor) if tree.cursor in ids else -1


def tree_line_after(tree: K.Tree, key: str, page: int) -> int | None:
    """The cursor's line after a move `key` (Textual's cursor actions, clamped), or None when `key` isn't a move."""
    last = len(tree.lines()) - 1
    cur = cursor_line(tree)
    if key in {"home", "end"}:
        return 0 if key == "home" else last
    if key in {"up", "down"}:
        if cur == -1:
            return last if key == "up" else 0
        return max(0, min(cur + (1 if key == "down" else -1), last))
    if key in {"pageup", "pagedown"}:
        if cur == -1:
            cur = last if key == "pageup" else 0
        step = page - 1 if key == "pagedown" else 1 - page
        return max(0, min(cur + step, last))
    return None


def sibling_target(tree: K.Tree, key: str) -> str | None:
    """Where shift+left / right / up / down move the cursor: a node id, FIRST, or None (no cursor: no move)."""
    parent_of = {n.id: p for n, p in tree.lines()}
    if tree.cursor not in parent_of:
        return None
    parent = parent_of[tree.cursor]
    siblings = [s.id for s in (parent.children if parent is not None else tree.nodes)]
    i = siblings.index(tree.cursor)
    if key == "shift+left":
        return parent.id if parent is not None else FIRST
    if key == "shift+up":
        return siblings[i - 1] if i > 0 else (parent.id if parent is not None else FIRST)
    if key == "shift+down" and i + 1 < len(siblings):
        return siblings[i + 1]
    if parent is None:  # the hidden root's next sibling: none
        return FIRST
    grand = parent_of[parent.id]
    ups = [s.id for s in (grand.children if grand is not None else tree.nodes)]
    j = ups.index(parent.id)
    return ups[j + 1] if j + 1 < len(ups) else FIRST


def tree_cursor_events(tree: K.Tree, line: int) -> list[Event]:
    """The cursor moved to `line`: a NodeHighlighted when its node changed."""
    lines = tree.lines()
    if not lines:
        return []
    node = lines[max(0, min(line, len(lines) - 1))][0]
    return [] if node.id == tree.cursor else [EV.NodeHighlighted(tree.id or "", node.id)]


def tree_holds(node: K.TreeNode, nid: str) -> bool:
    """Whether `nid` is a descendant of `node`."""
    return any(c.id == nid or tree_holds(c, nid) for c in node.children)


def tree_toggled(tree: K.Tree, node: K.TreeNode) -> list[Event]:
    """Node `node` opened or closed (nothing when it can't); a cursor it hides moves to the first line."""
    if not node.can_expand:
        return []
    out: list[Event] = [EV.NodeToggled(tree.id or "", node.id, expanded=not node.expanded)]
    if node.expanded and tree.cursor is not None and tree_holds(node, tree.cursor):
        out.append(EV.NodeHighlighted(tree.id or "", tree.lines()[0][0].id))
    return out


def tree_expand_all(tree: K.Tree) -> list[Event]:
    """shift+space: the cursor's siblings all opened when all are closed, else all closed; the cursor kept."""
    parent_of = {n.id: p for n, p in tree.lines()}
    if tree.cursor not in parent_of:
        return []
    parent = parent_of[tree.cursor]
    siblings = [s for s in (parent.children if parent is not None else tree.nodes) if s.can_expand]
    open_all = all(not s.expanded for s in siblings)
    return [EV.NodeToggled(tree.id or "", s.id, expanded=open_all) for s in siblings if s.expanded != open_all]


def tree_key(tree: K.Tree, key: str, page: int = DEFAULT_PAGE) -> list[Event] | None:
    """A tree's answer to `key` (Textual's Tree.BINDINGS and the scroll keys): its events, or None."""
    line = tree_line_after(tree, key, page)
    if line is not None:
        return tree_cursor_events(tree, line)
    lines = tree.lines()
    cur = cursor_line(tree)
    out: list[Event] | None = None
    if key == "enter":
        out = [] if cur < 0 else [EV.NodeSelected(tree.id or "", lines[cur][0].id), *tree_toggled(tree, lines[cur][0])]
    elif key == "space":
        out = tree_toggled(tree, lines[cur][0]) if lines else []  # line -1 is the last, as Textual indexes it
    elif key in SIBLING_KEYS:
        target = sibling_target(tree, key)
        ids = [n.id for n, _ in lines]
        out = [] if target is None else tree_cursor_events(tree, 0 if target == FIRST else ids.index(target))
    elif key == "shift+space":
        out = tree_expand_all(tree)
    elif key in TREE_SCROLL_ONLY:
        out = []
    return out


def tree_click(tree: K.Tree, node_id: str, *, toggle: bool = False) -> list[Event]:
    """A click on node `node_id`: on its arrow (`toggle`) it opens or closes.

    On its label the cursor moves there and the node is selected (and toggled: `auto_expand`).
    """
    node = tree.node(node_id)
    if node is None:
        return []
    if toggle:
        return tree_toggled(tree, node)
    moved: list[Event] = [] if node.id == tree.cursor else [EV.NodeHighlighted(tree.id or "", node.id)]
    moved_tree = K.Tree(nodes=tree.nodes, cursor=node.id, id=tree.id)
    return [*moved, EV.NodeSelected(tree.id or "", node.id), *tree_toggled(moved_tree, node)]


def collapsible_key(section: K.Collapsible, key: str) -> list[Event] | None:
    """A section's title: `enter` opens or closes it."""
    if key != "enter":
        return None
    return [EV.NodeToggled(section.id or "", "", expanded=section.collapsed)]


def tabs_key(tabs: K.Tabs, key: str) -> list[Event] | None:
    """The tab bar: `left` / `right` the previous / next tab, wrapping."""
    if key not in {"left", "right"} or not tabs.panes:
        return None
    ids = [p.id for p in tabs.panes]
    i = ids.index(tabs.active_id) if tabs.active_id in ids else 0
    j = (i + (1 if key == "right" else -1)) % len(ids)
    return [] if j == i else [EV.Highlighted(tabs.id or "", ids[j], j)]


def select_overlay(select: K.Select, highlighted: int | None) -> K.OptionList:
    """A choice's open overlay as an option list (its options, the highlight the presenter holds)."""
    return K.OptionList(options=select.overlay, highlighted=highlighted, id=select.id)


def select_opened(select: K.Select) -> list[Event]:
    """The choice's overlay opens with its value highlighted (else its first option)."""
    overlay = select.overlay
    index = next((i for i, o in enumerate(overlay) if o.id == select.value), 0)
    out: list[Event] = [EV.NodeToggled(select.id or "", "", expanded=True)]
    if overlay:
        out.append(EV.Highlighted(select.id or "", overlay[index].id, index))
    return out


def select_key(select: K.Select, key: str, highlighted: int | None, page: int = DEFAULT_PAGE) -> list[Event] | None:
    """A choice's answer: closed, the keys that open it; open, its overlay's list keys, `enter` and `escape`."""
    if not select.expanded:
        return select_opened(select) if key in {"enter", "down", "space", "up"} else None
    overlay = select_overlay(select, highlighted)
    if key == "escape":
        return [EV.NodeToggled(select.id or "", "", expanded=False)]
    if key == "enter":
        option = overlay.highlighted_option
        if option is None or option.disabled:
            return []
        return select_pick(select, option.id)
    if key in MOVES:
        return list_moved(overlay, key, page)
    return []  # the open overlay has the focus: nothing else reaches the bindings


def select_pick(select: K.Select, value: str) -> list[Event]:
    """Option `value` picked (a click on the overlay, or `enter`): the value set when it changed, the overlay closed."""
    picked: list[Event] = [] if value == select.value else [EV.Changed(select.id or "", value)]
    return [*picked, EV.NodeToggled(select.id or "", "", expanded=False)] if select.expanded else picked


def checkbox_key(box: K.Checkbox, key: str) -> list[Event] | None:
    """A tick box: `enter` or `space` toggles it."""
    if key not in {"enter", "space"}:
        return None
    return [EV.Toggled(box.id or "", box.id or "", on=not box.value)]


def selector_step(sel: K.Selector, step: int) -> list[Event]:
    """A selector stepped `step` items round (Selector.action_step()): a Changed with the new item's id."""
    if not sel.items:
        return []
    index = ((sel.index or 0) + step) % len(sel.items)
    return [EV.Changed(sel.id or "", sel.items[index][0])]


def selector_key(sel: K.Selector, key: str) -> list[Event] | None:
    """A focused selector: `left` steps back, `right` on (the fight's Selector.BINDINGS)."""
    if key not in {"left", "right"}:
        return None
    return selector_step(sel, -1 if key == "left" else 1)


def selector_half(x: int, width: int) -> str:
    """The half of a selector a click at content column `x` lands on (Selector.on_click()): LEFT_HALF or RIGHT_HALF."""
    return K.LEFT_HALF if x < width // 2 else K.RIGHT_HALF


LOG_SCROLL_KEYS = frozenset({"up", "down", "pageup", "pagedown", "home", "end"})  # a RichLog's (ScrollView's) own


def log_scroll(key: str, offset: int, most: int, page: int) -> int | None:
    """A focused log's scroll key: the new first line (between 0 and `most`), or None when `key` isn't one."""
    if key not in LOG_SCROLL_KEYS:
        return None
    new = {
        "up": offset - 1,
        "down": offset + 1,
        "pageup": offset - page,
        "pagedown": offset + page,
        "home": 0,
        "end": most,
    }[key]
    return max(0, min(most, new))


def log_follow(follow: str, *, was_at_bottom: bool, first_draw: bool) -> bool:
    """Whether new lines in a log scroll it to its end (RichLog.write()'s scroll_end, per kit.Log's `follow`)."""
    if follow == K.FOLLOW_NONE:
        return False
    return first_draw or follow == K.FOLLOW_END or was_at_bottom


def text_selection(lines: Sequence[str], start: tuple[int, int], end: tuple[int, int]) -> str:
    """The text between two cells of a log's lines (x, line), the cell under each end included.

    Textual's Selection.extract() over the lines joined by newlines (SelectableLog.get_selection()), the ends
    ordered by line then column.
    """
    (x0, y0), (x1, y1) = sorted((start, end), key=lambda c: (c[1], c[0]))
    if not lines or y0 >= len(lines):
        return ""
    y1 = min(y1, len(lines) - 1)
    if y0 == y1:
        return lines[y0][x0 : x1 + 1]
    return "\n".join([lines[y0][x0:], *lines[y0 + 1 : y1], lines[y1][: x1 + 1]])


def selection_span(start: tuple[int, int], end: tuple[int, int], y: int, length: int) -> tuple[int, int] | None:
    """The columns of line `y` (of `length` cells) inside the selection from `start` to `end` (end excluded)."""
    (x0, y0), (x1, y1) = sorted((start, end), key=lambda c: (c[1], c[0]))
    if y < y0 or y > y1:
        return None
    lo = x0 if y == y0 else 0
    hi = x1 + 1 if y == y1 else length
    hi = min(hi, length)
    lo = min(lo, hi)
    return (lo, hi) if lo < hi else None


def code_key(code: K.CodeEditor, key: str) -> list[Event] | None:
    """A code editor: a printable key typed at the end, `enter` a new line, `backspace` the last character off."""
    if key == "backspace":
        return [EV.Changed(code.id or "", code.text[:-1])] if code.text else []
    char = "\n" if key == "enter" else key_char(key)
    if char is None:
        return None
    return [EV.Changed(code.id or "", code.text + char)]


def editor_answer(component: K.Component, key: str, page: int, highlighted: int | None = None) -> list[Event] | None:
    """answer() for the editor's components (`highlighted`: an open choice's overlay highlight)."""
    out: list[Event] | None = None
    if isinstance(component, K.Tree):
        out = tree_key(component, key, page)
    elif isinstance(component, K.Collapsible):
        out = collapsible_key(component, key)
    elif isinstance(component, K.Tabs):
        out = tabs_key(component, key)
    elif isinstance(component, K.Checkbox):
        out = checkbox_key(component, key)
    elif isinstance(component, K.CodeEditor):
        out = code_key(component, key)
    elif isinstance(component, K.Select):
        out = select_key(component, key, highlighted, page)
    return out


def answer(
    component: K.Component,
    key: str,
    page: int = DEFAULT_PAGE,
    highlighted: int | None = None,
    *,
    selected: bool = False,
) -> list[Event] | None:
    """What the focused `component` does with `key`: its events, or None when the key isn't its own.

    `highlighted`: an open choice's overlay highlight (the presenter holds it); `selected`: a text field's whole text
    is selected.
    """
    if isinstance(component, K.OptionList):
        return option_list(component, key, page)
    if isinstance(component, K.Button):
        return [EV.Pressed(component.id or "")] if key == "enter" else None
    if isinstance(component, K.Input):
        return text_field(component, key, selected=selected)
    if isinstance(component, K.Selector):
        return selector_key(component, key)
    return editor_answer(component, key, page, highlighted)


def editor_click(component: K.Component, option: str | None) -> list[Event] | None:
    """click() on the editor's components, or None for another kind.

    A tree's `option` is a node id (with a leading `>`: its arrow), a tab bar's a pane id, an open choice's an
    overlay option's value; a click on a section's title toggles it, on a tick box ticks it, on a closed choice opens
    it (on an open one without an option, closes it); a click on a clickable static (a step's title) is its `Click`.
    """
    out: list[Event] | None = None
    if isinstance(component, K.Static) and component.clickable:
        out = [EV.Click(component.id or "")]
    elif isinstance(component, K.Tree):
        out = [] if option is None else tree_click(component, option.removeprefix(">"), toggle=option.startswith(">"))
    elif isinstance(component, K.Collapsible):
        out = [EV.NodeToggled(component.id or "", "", expanded=component.collapsed)]
    elif isinstance(component, K.Checkbox):
        out = [EV.Toggled(component.id or "", component.id or "", on=not component.value)]
    elif isinstance(component, K.Select):
        if not component.expanded:
            out = select_opened(component)
        else:
            out = (
                [EV.NodeToggled(component.id or "", "", expanded=False)]
                if option is None
                else select_pick(component, option)
            )
    elif isinstance(component, K.Tabs):
        ids = [p.id for p in component.panes]
        moved = option in ids and option != component.active_id
        out = [EV.Highlighted(component.id or "", option, ids.index(option))] if moved else []
    return out


def click(component: K.Component, option: str | None = None) -> list[Event]:
    """What a click on `component` (on its option `option`) produces: a press, or a highlight and a selection."""
    if isinstance(component, K.Button):
        return [EV.Pressed(component.id or "")]
    if isinstance(component, K.Selector):
        return [] if option is None else selector_step(component, -1 if option == K.LEFT_HALF else 1)
    if (out := editor_click(component, option)) is not None:
        return out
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


def map_key(state: MapState | None, key: str) -> list[Event] | None:
    """A focused map's answer to `key`: MapView's binding on it done by its MapState, the events it gave.

    None when the map binds no such key (it goes on to the presenter) or the presenter keeps no state for it.
    """
    from fights.present.map.state import MAP_BINDINGS  # noqa: PLC0415  map.state imports keys, which imports this

    if state is None:
        return None
    binding = next((b for b in MAP_BINDINGS if key in b.keys), None)
    if binding is None:
        return None
    state.act(binding.action)
    return state.take()


def map_mouse(
    state: MapState, action: str, at: tuple[int, int] | None, *, direction: int = 1, shift: bool = False
) -> list[Event]:
    """The mouse on a map, as MapView answers it: the events its MapState gave.

    `at`: the mouse's place in the map's content (characters, lines; None: off it), turned into a map cell as
    MapView.cell_at() does. `move` hovers the cell (CellHovered when it changed), `leave` clears it, `down` / `up` a
    press and its release (a drag marks a zone while the state's `drags`), `click` picks the cell (the click after a
    drag swallowed), `wheel` pans WHEEL rows (`shift`: columns) in `direction` (1 down, -1 up), `zoom` steps a
    zoomable map's zoom (`direction` -1, the wheel up: in).
    """
    from fights.present.map import draw as MD  # noqa: PLC0415  map.state imports keys, which imports this

    cell = state.cell_at(*at) if at is not None else None
    if action == "move":
        state.hover_at(cell)
    elif action == "leave":
        state.hover_at(None)
    elif action == "down":
        state.press(cell)
    elif action == "up":
        state.release(cell)
    elif action == "click" and not state.swallow():
        state.click(cell)
    elif action == "wheel":
        state.wheel(direction * MD.WHEEL, shift=shift)
    elif action == "zoom":
        state.zoom_step(-direction)
    return state.take()
