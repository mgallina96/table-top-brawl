"""The Textual adapter: a presenter drawn with Textual's own widgets, so the look stays Textual's to the cell.

`PresenterScreen` mounts one native widget per kit component (by id: an `OptionList` for an option list, a `TickList`
for a selection list, a `Vertical` for a column...), its layout as a stylesheet generated from the components' styles
(rules keyed by id, scoped to the screen's class as a screen's CSS always was), and maps the presenter's bindings to
Textual bindings that send the key to it. The widgets' own messages become the kit's events (`OptionHighlighted` is
`Highlighted`, ...), and after every event the view is built again and only the widgets whose component changed are
touched (a value the widget already has is never set back). `PresenterApp` runs a `Program`; a native app can push a
`PresenterScreen` too and get its result. Shared by both apps; imports neither.
"""

from __future__ import annotations

import contextlib
import os
import re
import subprocess
import sys
from typing import TYPE_CHECKING, ClassVar

from rich.text import Text
from textual import events
from textual.actions import SkipAction
from textual.app import App, SuspendNotSupported
from textual.binding import Binding
from textual.containers import Grid, Horizontal, Vertical, VerticalScroll
from textual.geometry import Region
from textual.screen import ModalScreen, Screen
from textual.suggester import SuggestFromList
from textual.validation import Integer
from textual.widget import Widget
from textual.widgets import (
    Button,
    Collapsible,
    ContentSwitcher,
    Footer,
    Header,
    Input,
    OptionList,
    Select,
    SelectionList,
    Static,
    TabbedContent,
    TabPane,
    TextArea,
    Tree,
)
from textual.widgets._collapsible import CollapsibleTitle
from textual.widgets._tabbed_content import ContentTabs
from textual.widgets.option_list import Option
from textual.widgets.selection_list import Selection
from textual.worker import Worker, WorkerState

from fights.present import events as EV
from fights.present import keys as KY
from fights.present import kit as K
from fights.present import style as ST
from fights.present.presenter import INFO, KeysPresenter, Presenter, Program, sizes_reported
from fights.present.watch import REFRESH, Watches, call_worker
from fights.ui.mapview import MapView
from fights.ui.ticks import Tick, TickList
from fights.ui.widgets import SelectableLog, Selector

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Sequence

    from textual.timer import Timer
    from textual.widgets.tree import TreeNode as TextualTreeNode

    from fights.present.events import Event


def textual_binding(b: KY.Binding, action: str | None = None) -> Binding:
    """A kit binding as a Textual one (`action`: another action than its own)."""
    return Binding(
        b.key,
        b.action if action is None else action,
        b.description,
        show=b.show,
        key_display=b.key_display,
        priority=b.priority,
        tooltip=b.tooltip,
    )


def style_rules(selector: str, style: dict[str, str]) -> str:
    """One CSS rule: `selector { prop: value; ... }`."""
    return f"{selector} {{ " + " ".join(f"{k}: {v};" for k, v in style.items()) + " }\n"


# a part's selector after the component's `#id` (kit.PART_KEYS: the widget's component classes and children)
PART_SELECTORS: dict[str, str | dict[str, str]] = {
    "placeholder": " > .input--placeholder",
    "label": {"Select": " SelectCurrent Static#label", "Checkbox": " > .toggle--label"},
    "label-value": " SelectCurrent.-has-value Static#label",
    "arrow": " SelectCurrent .arrow",
    "overlay": " SelectOverlay",
    "current": " > SelectCurrent",
    "button": " > .toggle--button",
    "button-on": ".-on > .toggle--button",
    "label-on": ".-on > .toggle--label",
    "contents": " > Contents",
}


def part_selector(c: K.Component, part: str) -> str:
    """The CSS selector of component `c`'s part `part` (`#id > Contents`, ...)."""
    tail = PART_SELECTORS[part]
    if isinstance(tail, dict):
        tail = tail[type(c).__name__]
    return f"#{c.id}{tail}"


def stylesheet(root: K.Root, screen_name: str, *, inline: bool = False) -> str:
    """The CSS of a view: the root's style on the screen, every other component's (and its parts') on its id.

    `inline`: a component without an id is left to its widget's inline styles (`inline_css()`), else refused.
    """
    out = style_rules(screen_name, root.style) if root.style else ""
    for c in K.walk(root):
        if c is root or not (c.style or c.focus_style or c.parts):
            continue
        if c.id is None:
            if inline:
                continue
            msg = f"{screen_name}: a {type(c).__name__} with a style needs an id"
            raise ValueError(msg)
        if c.style:
            out += style_rules(f"#{c.id}", c.style)
        if c.focus_style:
            out += style_rules(f"#{c.id}:focus", c.focus_style)
        for part, style in c.parts.items():
            out += style_rules(part_selector(c, part), style)
    return out


ROW_LAYOUT = {K.Row: "horizontal", K.Column: "vertical"}  # a row turned column (or back) keeps its widget


def restyle(
    w: Widget, old: K.Component, new: K.Component, variables: dict[str, str] | None = None, *, focus: bool = False
) -> None:
    """The style keys that changed since the last view, inline on `w` (a key dropped: `initial`).

    The stylesheet is the first view's; a view whose sizes or display change with the state (the fight's columns
    for the terminal, its big map) gets the difference as inline styles, the widget left as it is otherwise. A row
    that became a column (or back) changes its layout. With `focus`, a component's focus style is part of its style
    (an inline component's: the view gives its focus style only while it has the focus).
    """
    if type(old) is not type(new) and type(new) in ROW_LAYOUT:
        w.styles.layout = ROW_LAYOUT[type(new)]  # type: ignore[index]
    was, now = (old.style | old.focus_style, new.style | new.focus_style) if focus else (old.style, new.style)
    if was == now:
        return
    changed = {k: v for k, v in now.items() if was.get(k) != v}
    changed |= dict.fromkeys(was.keys() - now.keys(), "initial")
    set_inline(w, changed, variables or {})


def set_inline(w: Widget, style: dict[str, str], variables: dict[str, str]) -> None:
    """`style` as `w`'s inline styles (`text-style` through its property: Textual 8.2 keeps an inline one a str)."""
    rest = dict(style)
    if (text := rest.pop("text-style", None)) is not None:
        if text == "initial":
            w.styles.clear_rule("text_style")
        else:
            w.styles.text_style = text  # type: ignore[assignment]
    if rest:
        w.set_styles(inline_css(rest, variables))


def same_text(a: Text | str, b: Text | str) -> bool:
    """Whether two texts draw alike (Rich's Text == leaves the base style out: a swatch's `on #rrggbb`)."""
    if isinstance(a, Text) and isinstance(b, Text):
        return a == b and a.style == b.style
    return a == b


def inline_css(style: dict[str, str], variables: dict[str, str]) -> str:
    """A component's style as a widget's inline CSS, its `$variables` written out (inline CSS has none)."""
    out = []
    for k, v in style.items():
        value = re.sub(r"\$([a-z0-9-]+)", lambda m: variables.get(m.group(1), m.group(0)), v)
        out.append(f"{k}: {value};")
    return " ".join(out)


def pane_titles(root: K.Root) -> dict[str, tuple[str, str]]:
    """The border title and subtitle each pane gives its widget, by the widget's id."""
    out = {}
    for c in K.walk(root):
        if isinstance(c, K.Pane):
            wid = c.body[0].id if c.is_list else c.id
            if wid is not None:
                out[wid] = (c.border_title, c.subtitle)
    return out


SCOPED = "scoped"  # the screen's action a pane's own binding runs: the presenter's action, by name
_PANE_CLASSES: dict[tuple[bool, tuple], type[Widget]] = {}
_STATIC_CLASSES: dict[tuple[bool, tuple, bool], type[Static]] = {}


def static_clicked(self: Static, event: events.Click) -> None:
    """A click on a clickable static: a `Click` for the presenter (its screen's deliver())."""
    deliver = getattr(self.screen, "deliver", None)
    if deliver is not None and self.id:
        event.stop()
        deliver(EV.Click(self.id))


def static_class(c: K.Static) -> type[Static]:
    """The Static a static is drawn as: Textual's, or one that takes the focus (`can_focus`) with its own bindings,
    and whose click is the presenter's (`clickable`).
    """  # noqa: D205  the summary is one sentence over two lines
    key = (c.can_focus, tuple(c.bindings), c.clickable)
    if key == (False, (), False):
        return Static
    if key not in _STATIC_CLASSES:
        bindings = [textual_binding(b, f"screen.{SCOPED}({b.action!r})") for b in c.bindings]
        name = f"FocusStatic{len(_STATIC_CLASSES)}"
        attrs = {"BINDINGS": bindings, "can_focus": c.can_focus, "__module__": __name__, "__qualname__": name}
        if c.clickable:
            attrs["on_click"] = static_clicked
        _STATIC_CLASSES[key] = type(name, (Static,), attrs)
    return _STATIC_CLASSES[key]


def launch_editor(app: App, argv: Sequence[str]) -> bool:
    """The editor run as a child process with `argv`: the app suspended until it exits (True), or, where the terminal
    can't suspend, in a console of its own while the app goes on (False).
    """  # noqa: D205  the summary is one sentence over two lines
    cmd = [sys.executable, "-m", "fights.editor", *argv]
    try:
        with app.suspend():
            subprocess.run(cmd, check=False)  # noqa: S603  our own editor, our own arguments
    except SuspendNotSupported:
        flags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0) if os.name == "nt" else 0
        subprocess.Popen(cmd, creationflags=flags)  # noqa: S603  our own editor, our own arguments
        return False
    return True


def pane_class(c: K.Pane) -> type[Widget]:
    """The container a pane is drawn as: a Vertical (a VerticalScroll when it scrolls), with the pane's bindings.

    A pane's `bindings` act while the focus is inside it, as a widget's BINDINGS do; each runs the presenter's action
    through the screen (`screen.scoped(action)`). One class per set of bindings.
    """
    key = (c.scroll, tuple(c.bindings))
    if key not in _PANE_CLASSES:
        base = VerticalScroll if c.scroll else Vertical
        if not c.bindings:
            _PANE_CLASSES[key] = base
        else:
            bindings = [textual_binding(b, f"screen.{SCOPED}({b.action!r})") for b in c.bindings]
            name = f"Scoped{base.__name__}{len(_PANE_CLASSES)}"
            attrs = {"BINDINGS": bindings, "__module__": __name__, "__qualname__": name}
            _PANE_CLASSES[key] = type(name, (base,), attrs)
    return _PANE_CLASSES[key]


def scroll_lines(w: Widget, lines: tuple[int, int], *, top: bool = False) -> None:
    """Lines (first, count) of widget `w` brought into view in its nearest ancestor that scrolls (none: it fits)."""
    scroller = next((a for a in w.ancestors if isinstance(a, Widget) and a.allow_vertical_scroll), None)
    if scroller is None:
        return
    first, count = lines
    vr = w.virtual_region
    region = Region(vr.x, vr.y + first, vr.width, max(1, count))
    node = w.parent
    while node is not None and node is not scroller and isinstance(node, Widget):
        region = region.translate(node.virtual_region.offset)  # into the next container's coordinates
        node = node.parent
    scroller.scroll_to_region(region, animate=False, top=top, immediate=True)


class TextualContext:
    """The context a PresenterScreen gives its presenter: Textual's screen stack, timers and workers."""

    def __init__(self, screen: PresenterHost) -> None:
        """The context of `screen`."""
        self.screen = screen
        self.timers: dict[str, Timer] = {}
        self.workers: dict[str, int] = {}  # each worker name's generation (a newer one stops the older)
        self.watches = Watches()
        self.looking: Timer | None = None  # the look at the watched files every REFRESH second

    def push(self, presenter: Presenter, on_result: Callable[[object], None] | str | None = None) -> None:
        """Push `presenter`'s screen; its answer goes to `on_result`, then this screen redraws."""
        host = self.screen

        def answered(value: object) -> None:
            if isinstance(on_result, str):
                host.deliver(EV.Result(on_result, value))
                return
            if on_result is not None:
                on_result(value)
            host.redraw()

        app = host.app
        make = app.screen_of if isinstance(app, PresenterApp) else screen_for
        app.push_screen(make(presenter), answered)

    def pop(self, value: object = None) -> None:
        """Dismiss this screen with `value`."""
        self.screen.dismiss(value)  # not awaited: the caller is the screen's own handler

    def exit(self, value: object = None) -> None:
        """End the app with `value`."""
        self.screen.app.exit(value)

    def notify(self, text: str, severity: str = INFO, timeout: float | None = None) -> None:
        """A toast (`timeout`: its seconds; None: Textual's default)."""
        app = self.screen.app
        if timeout is None:
            app.notify(text, severity=severity)  # type: ignore[arg-type]  # the kit's names are Textual's
        else:
            app.notify(text, severity=severity, timeout=timeout)  # type: ignore[arg-type]

    def say(self, text: str) -> None:
        """The message line."""
        self.screen.presenter.message = text

    def set_timer(self, seconds: float, name: str) -> None:
        """A Timer(name) event in `seconds`, through the app's set_timer (tests/tui.py's ManualTimers sees it)."""
        self.cancel(name)
        host = self.screen

        def due() -> None:
            self.timers.pop(name, None)
            host.deliver(EV.Timer(name))

        self.timers[name] = host.app.set_timer(seconds, due)

    def cancel(self, name: str) -> None:
        """Stop the timer `name`."""
        if (timer := self.timers.pop(name, None)) is not None:
            timer.stop()

    def run_worker(self, fn: Callable[..., object], name: str, *, progress: bool = False) -> None:
        """`fn` in a thread worker of the screen; its end comes back as WorkerDone.

        With `progress`, `fn(post)`: each post reaches the presenter as WorkerProgress through `call_from_thread`,
        before the end.
        """
        host = self.screen
        gen = self.workers[name] = self.workers.get(name, 0) + 1
        work = fn
        if progress:

            def stopped() -> bool:
                return self.workers.get(name) != gen or not host.is_attached or not host.app.is_running  # type: ignore[attr-defined]

            def post(value: object) -> None:
                if not stopped():
                    with contextlib.suppress(RuntimeError):  # the app is gone
                        host.app.call_from_thread(host.deliver, EV.WorkerProgress(name, value))

            def work() -> object:
                return call_worker(fn, post, stopped)

        host.run_worker(work, name=name, thread=True, exit_on_error=False, group=name, exclusive=progress)  # type: ignore[attr-defined]

    def watch(self, paths: Iterable[str], name: str) -> None:
        """Watch `paths` as `name`: looked at every REFRESH second on the app's clock (ManualTimers holds it)."""
        self.watches.watch(paths, name)
        if self.looking is None:
            self.looking = self.screen.app.set_interval(REFRESH, self.look)

    def unwatch(self, name: str) -> None:
        """Stop watching `name`'s files."""
        self.watches.unwatch(name)

    def look(self) -> None:
        """The watched files looked at: a FilesChanged for each name whose files changed."""
        host = self.screen
        if not host.is_attached:  # type: ignore[attr-defined]
            return
        for name in self.watches.look():
            host.deliver(EV.FilesChanged(name))

    def launch(self, argv: Sequence[str]) -> bool:
        """The editor with the app suspended (launch_editor(): a console of its own where it can't suspend)."""
        return launch_editor(self.screen.app, argv)

    def scroll_to(self, cid: str, *, top: bool = False, lines: tuple[int, int] | None = None) -> None:
        """Component `cid`'s widget scrolled into view in its scroll pane (Textual's scroll_to_widget()).

        Once the view is drawn again and laid out: the presenter asks before it redraws (a form opened at a record).
        `lines`: (first, count) of the widget's lines, only those brought into view.
        """
        self.screen.scrolls.append((cid, top, lines))  # type: ignore[attr-defined]

    def copy(self, text: str) -> None:
        """`text` to the terminal's clipboard (App.copy_to_clipboard)."""
        self.screen.app.copy_to_clipboard(text)

    def show_keys(self) -> None:
        """The keys screen of the app (PresenterApp), else a KeysPresenter of this presenter's keys."""
        app = self.screen.app
        if isinstance(app, PresenterApp):
            app.action_keys()
        else:
            groups = KY.key_groups(self.screen.presenter, None, (), app.get_key_display)  # type: ignore[arg-type]
            app.push_screen(screen_for(KeysPresenter(groups)))


class PresenterHost:
    """What PresenterScreen and PresenterModal share: drawing a presenter and forwarding to it."""

    presenter: Presenter

    def setup(self, presenter: Presenter) -> None:
        """Hold `presenter` and give it its context."""
        self.presenter = presenter
        self.last: K.Root | None = None
        self.widgets: dict[str, Widget] = {}
        self.tree_nodes: dict[str, dict[str, TextualTreeNode]] = {}  # each tree's Textual nodes by kit node id
        self.versions: dict[str, int] = {}  # each code editor's text version the TextArea shows
        self.scrolls: list[tuple[str, bool, tuple | None]] = []  # ctx.scroll_to()'s asks, done once laid out again
        self.tree_seen: dict[str, str] = {}  # each tree's last highlight taken (a late repeat of it is dropped)
        self.ctx = TextualContext(self)
        presenter.attach(self.ctx)

    # ------------------------------------------------------------------ building

    def compose(self) -> Iterable[Widget]:
        """The widgets of the presenter's view."""
        root = self.presenter.view()
        self.last = root
        self.sync_header(root)
        for c in root.children:
            if (w := self.build(c)) is not None:
                yield w

    def build(self, c: K.Component) -> Widget | None:  # noqa: PLR0912, PLR0915  one branch per kind
        """The native widget of component `c` (and of what it holds)."""
        w: Widget
        if isinstance(c, K.Header):
            return Header()
        if isinstance(c, K.Footer):
            return Footer()
        if isinstance(c, K.Pane):
            if c.is_list:
                w = self.build(c.body[0])  # type: ignore[assignment]
                if c.classes:
                    w.add_class(*c.classes.split())
            else:
                kids = [x for x in (self.build(b) for b in c.body) if x is not None]
                w = pane_class(c)(*kids, id=c.id, classes=c.classes)
                self.inline(c, w)
            w.border_title = c.border_title
            w.border_subtitle = c.subtitle or None
            setattr(w, KIT_KEY, child_key(c))
            setattr(w, KIT_COMP, c)
            if c.id is not None and not c.is_list:
                self.widgets[c.id] = w
            return w
        if isinstance(c, (K.Row, K.Column)):
            kids = [x for x in (self.build(b) for b in c.children) if x is not None]
            w = (Horizontal if isinstance(c, K.Row) else Vertical)(*kids, id=c.id, classes=c.classes)
            setattr(w, KIT_KEY, child_key(c))
        elif isinstance(c, K.Selector):
            w = PresenterSelector(self, c)
        elif isinstance(c, K.Static):
            w = static_class(c)(c.text, id=c.id, classes=c.classes)
        elif isinstance(c, K.Log):
            w = PresenterLog(c)
        elif isinstance(c, K.Button):
            w = Button(c.label, id=c.id, classes=c.classes, variant=c.variant, compact=c.compact)  # type: ignore[arg-type]
        elif isinstance(c, K.SelectionList):
            options = [Selection(o.label, o.id, o.id in c.selected, disabled=o.disabled) for o in c.options]
            w = TickList(*options, id=c.id, classes=c.classes)
        elif isinstance(c, K.OptionList):
            cls = TipList if any(o.tooltip for o in c.options) else OptionList
            w = cls(*(Option(o.label, id=o.id, disabled=o.disabled) for o in c.options), id=c.id, classes=c.classes)
            if isinstance(w, TipList):
                w.tips = [o.tooltip for o in c.options]
        elif isinstance(c, K.Input):
            w = Input(
                c.value,
                placeholder=c.placeholder,
                id=c.id,
                classes=c.classes,
                type=c.type,  # type: ignore[arg-type]
                compact=c.compact,
                max_length=c.max_length,
                suggester=SuggestFromList(c.suggestions, case_sensitive=False) if c.suggestions else None,
                validators=[Integer(*c.valid_range)] if c.valid_range is not None else None,
            )
            if c.valid_range is not None:
                w.validate(c.value)  # drawn invalid from the start too, as the kit draws it
        elif isinstance(c, K.Map):
            w = map_class(c)(self, c)
        elif (made := self.build_editor_kind(c)) is not None:
            w = made
        else:
            return None
        if c.tooltip is not None:
            w.tooltip = c.tooltip
        setattr(w, KIT_KEY, child_key(c))
        setattr(w, KIT_COMP, c)
        self.inline(c, w)
        if not c.shown:
            w.display = False
        if c.id is not None:
            self.widgets[c.id] = w
        return w

    def inline(self, c: K.Component, w: Widget) -> None:
        """A component the screen's stylesheet doesn't style (no id, or not in the first view): its inline styles.

        Only a presenter with `INLINE_STYLES` (the editor's forms change with the record) has such components; their
        parts are the app's stylesheet's, their focus style is inline while the view gives it (it does only while
        the component has the focus: an inline style beats the stylesheet's `:focus`).
        """
        if not self.inlined(c):
            return
        set_inline(w, c.style | c.focus_style, self.variables())

    def inlined(self, c: K.Component) -> bool:
        """Whether component `c`'s styles are inline (see inline())."""
        if not (c.style or c.focus_style) or not getattr(self.presenter, "INLINE_STYLES", False):
            return False
        return c.id is None or c.id not in getattr(self, "STYLED", frozenset())

    def variables(self) -> dict[str, str]:
        """The app's CSS variables (an inline style's `$name` written out), read once."""
        variables = getattr(self, "css_variables", None)
        if variables is None:
            variables = self.css_variables = self.app.get_css_variables()  # type: ignore[attr-defined]
        return variables

    def on_text_selected(self, _ev: events.TextSelected) -> None:
        """The mouse let go after selecting: the focused-or-not log's selection to its presenter (TextSelected)."""
        for cid, w in self.widgets.items():
            if isinstance(w, PresenterLog) and w.comp.selectable:
                text = w.selected_text()
                if self.presenter.text_selected.get(cid, "") != text:
                    self.deliver(EV.TextSelected(cid, text))

    def build_editor_kind(self, c: K.Component) -> Widget | None:  # noqa: PLR0911  one branch per kind
        """The native widget of one of the editor's components (`web-editor-records`), else None."""
        kids = lambda items: [x for x in (self.build(b) for b in items) if x is not None]  # noqa: E731  a one-line local helper
        if isinstance(c, K.Grid):
            return Grid(*kids(c.children), id=c.id, classes=c.classes)
        if isinstance(c, K.Switcher):
            return ContentSwitcher(*kids(c.body), id=c.id, classes=c.classes, initial=c.current)
        if isinstance(c, K.Collapsible):
            return Collapsible(*kids(c.body), title=c.title, collapsed=c.collapsed, id=c.id, classes=c.classes)
        if isinstance(c, K.Tabs):
            tabbed = TabbedContent(id=c.id, classes=c.classes, initial=c.active_id or "")
            for p in c.panes:
                tabbed.compose_add_child(TabPane(p.label, *kids(p.body), id=p.id))  # what `with TabbedContent()` does
            return tabbed
        if isinstance(c, K.CodeEditor):
            w = TextArea(
                c.text,
                id=c.id,
                classes=c.classes,
                tab_behavior=c.tab_behavior,  # type: ignore[arg-type]
                soft_wrap=c.soft_wrap,
            )
            if c.language is not None:
                w.language = c.language
            self.versions[c.id or ""] = c.version
            return w
        if isinstance(c, K.Select):
            return PresenterSelect(
                self,
                list(c.options),
                value=c.value if c.value != K.BLANK else Select.NULL,
                prompt=c.prompt,
                allow_blank=c.allow_blank,
                id=c.id,
                classes=c.classes,
                compact=c.compact,
            )
        if isinstance(c, K.Checkbox):
            return Tick(c.label, c.value, id=c.id, classes=c.classes, compact=c.compact)
        if isinstance(c, K.Tree):
            return self.build_tree(c)
        return None

    def build_tree(self, c: K.Tree) -> Tree:
        """A tree (root hidden) with a node per kit node, each node's data its kit id; the cursor put on its node."""
        w: Tree = Tree("root", id=c.id, classes=c.classes)
        w.show_root = False
        w.root.expand()
        self.tree_nodes[c.id or ""] = {}
        self.fill_tree(w, c)
        if c.cursor is not None:
            self.move_tree_cursor(w, c.cursor)
        return w

    def fill_tree(self, w: Tree, c: K.Tree) -> None:
        """(Re)build tree `w`'s nodes from `c` (the old ones dropped)."""
        index = self.tree_nodes.setdefault(c.id or "", {})
        index.clear()
        w.root.remove_children()

        def add(parent: TextualTreeNode, nodes: tuple[K.TreeNode, ...]) -> None:
            for n in nodes:
                if n.can_expand:
                    tn = parent.add(n.label, data=n.id, expand=n.expanded, allow_expand=True)
                    add(tn, n.children)
                else:
                    tn = parent.add_leaf(n.label, data=n.id)
                index[n.id] = tn

        add(w.root, c.nodes)

    def move_tree_cursor(self, w: Tree, nid: str) -> None:
        """Put tree `w`'s cursor on node `nid` once its lines are laid out (a new node's line isn't known before)."""
        tid = w.id or ""

        def move() -> None:
            last = K.find(self.last, tid) if self.last is not None else None
            want = last.cursor if isinstance(last, K.Tree) and last.cursor is not None else nid  # the latest one
            node = self.tree_nodes.get(tid, {}).get(want)
            if node is not None and (w.cursor_node is None or w.cursor_node.data != want):
                w.move_cursor(node)

        w.call_after_refresh(move)

    def on_mount(self) -> None:
        """The lists' highlights, then the presenter's start, then the view again and the focus."""
        for cid, comp in K.by_id(self.last).items():  # type: ignore[arg-type]
            w = self.widgets.get(cid)
            if isinstance(comp, K.OptionList) and isinstance(w, OptionList) and comp.highlighted is not None:
                w.highlighted = comp.highlighted
        self.presenter.mounted()
        self.redraw()
        app = self.app  # type: ignore[attr-defined]
        if isinstance(app, PresenterApp) and not app.ready:
            app.ready = True

    # ------------------------------------------------------------------ events in

    def deliver(self, event: Event) -> bool:
        """Hand `event` to the presenter, then redraw."""
        taken = self.presenter.handle(event)
        self.redraw()
        return taken

    def action_present(self, key: str) -> None:
        """A binding of the presenter's: the key to it (its action stepped aside: Textual's SkipAction)."""
        if not self.deliver(EV.Key(key)):
            raise SkipAction

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool | None:
        """A presenter's binding it doesn't list now (a round robin's matchdays on a knockout) is hidden and off."""
        if action == "present" and parameters and isinstance(self.presenter, Presenter):
            return KY.binding_for(self.presenter.BINDINGS, str(parameters[0])) is not None
        return super().check_action(action, parameters)  # type: ignore[misc]

    def action_focus_panel(self, pid: str) -> None:
        """A panel key: the presenter focuses the panel (or says it isn't shown)."""
        self.presenter.action_focus_panel(pid)
        self.redraw()

    def known(self, widget: Widget) -> str | None:
        """The component id of `widget` when it is one of this screen's, else None."""
        wid = widget.id
        return wid if wid is not None and self.widgets.get(wid) is widget else None

    def on_option_list_option_highlighted(self, ev: OptionList.OptionHighlighted) -> None:
        """A list's highlight moved (one queued before the list moved on, by the view or a key, is dropped)."""
        if ev.option_list.highlighted != ev.option_index:
            return
        if (wid := self.known(ev.option_list)) is not None:
            self.deliver(EV.Highlighted(wid, ev.option.id, ev.option_index))

    def on_option_list_option_selected(self, ev: OptionList.OptionSelected) -> None:
        """A list's option selected (Enter, a click)."""
        if (wid := self.known(ev.option_list)) is not None:
            self.deliver(EV.Selected(wid, ev.option.id or "", ev.option_index))

    def on_selection_list_selection_highlighted(self, ev: SelectionList.SelectionHighlighted) -> None:
        """A selection list's highlight moved."""
        if (wid := self.known(ev.selection_list)) is not None:
            self.deliver(EV.Highlighted(wid, str(ev.selection.value), ev.selection_index))

    def on_selection_list_selected_changed(self, ev: SelectionList.SelectedChanged) -> None:
        """A selection list's ticks changed: a Toggled for each option ticked or unticked since the view said."""
        wid = self.known(ev.selection_list)
        if wid is None:
            return
        comp = K.find(self.presenter.view(), wid)
        before = list(comp.selected) if isinstance(comp, K.SelectionList) else []
        now = [str(v) for v in ev.selection_list.selected]
        changes = [EV.Toggled(wid, o, on=False) for o in before if o not in now]
        changes += [EV.Toggled(wid, o, on=True) for o in now if o not in before]
        for change in changes:
            self.presenter.handle(change)
        if changes:
            self.redraw()

    def on_button_pressed(self, ev: Button.Pressed) -> None:
        """A button pressed."""
        if (wid := self.known(ev.button)) is not None:
            ev.stop()
            self.deliver(EV.Pressed(wid))

    def on_input_changed(self, ev: Input.Changed) -> None:
        """A field's value changed (with whether it passed its validator)."""
        if (wid := self.known(ev.input)) is not None and self.presenter.values.get(wid) != ev.value:
            comp = self.shown_now(wid)
            valid = ev.validation_result is None or ev.validation_result.is_valid
            self.deliver_new(EV.Changed(wid, ev.value, valid), isinstance(comp, K.Input) and comp.value == ev.value)

    def on_input_submitted(self, ev: Input.Submitted) -> None:
        """Enter in a field: Submitted (the presenter's own Enter binding by default, as on the web host)."""
        if (wid := self.known(ev.input)) is not None:
            ev.stop()
            self.deliver(EV.Submitted(wid, ev.value))

    def action_scoped(self, action: str) -> None:
        """A pane's own binding (pane_class()): the presenter runs `action`, then the view is drawn again."""
        self.presenter.run_action(action)
        self.redraw()

    def shown_now(self, wid: str) -> K.Component | None:
        """Component `wid` as the last view drew it."""
        return K.find(self.last, wid) if self.last is not None else None

    def deliver_new(self, event: Event, same: bool) -> None:  # noqa: FBT001  whether the view says it already
        """Deliver a native widget's event unless the view already says what it reports (the adapter set it)."""
        if not same:
            self.deliver(event)

    def tree_event(self, w: Tree, node: TextualTreeNode) -> tuple[str, str] | None:
        """(tree id, kit node id) of a native tree's event on `node`, or None when the tree isn't this screen's."""
        wid = self.known(w)
        return None if wid is None or node.data is None else (wid, str(node.data))

    def on_tree_node_highlighted(self, ev: Tree.NodeHighlighted) -> None:
        """A tree's cursor moved: NodeHighlighted (unless it is the cursor the view put there)."""
        if (hit := self.tree_event(ev.control, ev.node)) is not None:
            ev.stop()
            comp = self.shown_now(hit[0])
            here = isinstance(comp, K.Tree) and comp.cursor == hit[1]
            if not here and self.tree_seen.get(hit[0]) == hit[1]:  # the same node again, late, the view gone on
                return
            self.tree_seen[hit[0]] = hit[1]
            self.deliver_new(EV.NodeHighlighted(*hit), here)

    def on_tree_node_selected(self, ev: Tree.NodeSelected) -> None:
        """A tree's node selected (enter, a click on its label)."""
        if (hit := self.tree_event(ev.control, ev.node)) is not None:
            ev.stop()
            self.deliver(EV.NodeSelected(*hit))

    def tree_toggled(self, w: Tree, node: TextualTreeNode, *, expanded: bool) -> None:
        """A tree's node opened or closed: NodeToggled (unless the view says it so already)."""
        if (hit := self.tree_event(w, node)) is not None:
            comp = self.shown_now(hit[0])
            kit = comp.node(hit[1]) if isinstance(comp, K.Tree) else None
            self.deliver_new(EV.NodeToggled(*hit, expanded=expanded), kit is not None and kit.expanded == expanded)

    def on_tree_node_expanded(self, ev: Tree.NodeExpanded) -> None:
        """A tree's node opened."""
        ev.stop()
        self.tree_toggled(ev.control, ev.node, expanded=True)

    def on_tree_node_collapsed(self, ev: Tree.NodeCollapsed) -> None:
        """A tree's node closed."""
        ev.stop()
        self.tree_toggled(ev.control, ev.node, expanded=False)

    def on_select_changed(self, ev: Select.Changed) -> None:
        """A choice picked a value: Changed with the value (K.BLANK for none)."""
        if (wid := self.known(ev.select)) is not None:
            ev.stop()
            value = K.BLANK if ev.value is Select.NULL else str(ev.value)
            comp = self.shown_now(wid)
            self.deliver_new(EV.Changed(wid, value), isinstance(comp, K.Select) and comp.value == value)

    def on_checkbox_changed(self, ev: Tick.Changed) -> None:
        """A tick box ticked or unticked: Toggled(box, box, on)."""
        if (wid := self.known(ev.checkbox)) is not None:
            ev.stop()
            comp = self.shown_now(wid)
            same = isinstance(comp, K.Checkbox) and comp.value == ev.value
            self.deliver_new(EV.Toggled(wid, wid, on=ev.value), same)

    def section_toggled(self, w: Collapsible, *, expanded: bool) -> None:
        """A section opened or closed: NodeToggled(section, "", expanded) (unless the view says it so already)."""
        if (wid := self.known(w)) is not None:
            comp = self.shown_now(wid)
            same = isinstance(comp, K.Collapsible) and comp.collapsed != expanded
            self.deliver_new(EV.NodeToggled(wid, "", expanded=expanded), same)

    def on_collapsible_expanded(self, ev: Collapsible.Expanded) -> None:
        """A section opened."""
        ev.stop()
        self.section_toggled(ev.collapsible, expanded=True)

    def on_collapsible_collapsed(self, ev: Collapsible.Collapsed) -> None:
        """A section closed."""
        ev.stop()
        self.section_toggled(ev.collapsible, expanded=False)

    def on_tabbed_content_tab_activated(self, ev: TabbedContent.TabActivated) -> None:
        """A tab activated: Highlighted(tabs, pane id, index) (unless it is the tab the view shows)."""
        if (wid := self.known(ev.tabbed_content)) is not None and ev.pane is not None:
            ev.stop()
            comp = self.shown_now(wid)
            if not isinstance(comp, K.Tabs):
                return
            ids = [p.id for p in comp.panes]
            pid = ev.pane.id or ""
            if pid in ids:
                self.deliver_new(EV.Highlighted(wid, pid, ids.index(pid)), comp.active_id == pid)

    def on_text_area_changed(self, ev: TextArea.Changed) -> None:
        """A code editor's text changed: Changed(id, text) (unless it is the text the view set)."""
        if (wid := self.known(ev.text_area)) is not None:
            ev.stop()
            comp = self.shown_now(wid)
            text = ev.text_area.text
            same = self.presenter.values.get(wid, comp.text if isinstance(comp, K.CodeEditor) else None) == text
            self.deliver_new(EV.Changed(wid, text), same)

    def on_descendant_focus(self, ev: events.DescendantFocus) -> None:
        """A widget took the focus: the presenter is told (no redraw needed).

        A section's title and a tab bar stand for their component (the kit's Collapsible and Tabs take the focus).
        """
        w: Widget = ev.widget
        if isinstance(w, (CollapsibleTitle, ContentTabs)):
            kind = Collapsible if isinstance(w, CollapsibleTitle) else TabbedContent
            w = next((a for a in w.ancestors if isinstance(a, kind)), w)  # type: ignore[assignment]
        if (wid := self.known(w)) is not None:
            self.presenter.focused = wid
            self.focus_synced = wid  # the presenter knows: a move back to where it was is a move
            if getattr(self.presenter, "REDRAW_ON_FOCUS", False):  # its view follows the focus (a help line)
                self.redraw()

    def on_key(self, ev: events.Key) -> None:
        """Esc in a text field: the focus to the pane that holds it."""
        focused = self.focused  # type: ignore[attr-defined]
        if ev.key == KY.ESCAPE and isinstance(focused, Input) and self.known(focused) is not None:
            ev.stop()
            self.presenter.leave_field()
            self.redraw()

    def on_worker_state_changed(self, ev: Worker.StateChanged) -> None:
        """A worker of the presenter's finished: WorkerDone."""
        if ev.state == WorkerState.SUCCESS:
            self.deliver(EV.WorkerDone(ev.worker.name, ev.worker.result))
        elif ev.state == WorkerState.ERROR:
            self.deliver(EV.WorkerDone(ev.worker.name, None, ev.worker.error))

    # ------------------------------------------------------------------ drawing again

    def sync_header(self, root: K.Root) -> None:
        """The screen's sub-title from the view's header."""
        header = next((c for c in K.walk(root) if isinstance(c, K.Header)), None)
        app = self.app  # type: ignore[attr-defined]
        if (
            header is not None
            and header.title is not None
            and isinstance(self, PresenterScreen)
            and app.title != header.title
        ):
            app.title = header.title
        if header is not None and header.sub_title is not None and self.sub_title != header.sub_title:  # type: ignore[attr-defined]
            self.sub_title = header.sub_title  # type: ignore[attr-defined]

    def redraw(self) -> None:  # noqa: PLR0912  one step per thing a redraw brings
        """Build the view again and touch only the widgets whose component changed; then the focus."""
        if not self.is_attached:  # type: ignore[attr-defined]  # popped while handling the event
            return
        new = self.presenter.view()
        old = K.by_id(self.last) if self.last is not None else {}
        fresh = self.restructure(new, old)
        stale = getattr(self, "stale", set())
        waiting = set()
        for cid, comp in K.by_id(new).items():
            w = self.widgets.get(cid)
            if w is None or cid in fresh:
                continue
            if not w.is_mounted:  # built moments ago, not composed yet: brought whole once it is
                if w._closing or w._closed or any(a._pruning for a in w.ancestors_with_self):  # noqa: SLF001  gone
                    del self.widgets[cid]
                else:
                    waiting.add(cid)
                continue
            self.update(w, None if cid in stale else old.get(cid), comp)
        self.stale = waiting
        if waiting:
            self.retry()
        for wid, (title, subtitle) in pane_titles(new).items():
            w = self.widgets.get(wid) or next(iter(self.query(f"#{wid}")), None)  # type: ignore[attr-defined]
            if w is not None and w.border_title != title:
                w.border_title = title
            if w is not None and (w.border_subtitle or "") != subtitle:
                w.border_subtitle = subtitle or None
        self.sync_header(new)
        self.last = new
        if getattr(self.presenter, "SIZED", False) and self.presenter.size_ids():
            self.call_after_refresh(self.report_sizes)  # type: ignore[attr-defined]  # once laid out (Sized)
        self.sync_focus()
        live = tuple(b.action for b in self.presenter.BINDINGS)  # a presenter's live bindings (KY.LiveBindings)
        if live != getattr(self, "live_bindings", live):
            self.refresh_bindings()  # type: ignore[attr-defined]  # the footer asks check_action() again
        self.live_bindings = live
        if (after := getattr(self.app, "after_redraw", None)) is not None:  # type: ignore[attr-defined]
            after(self)
        if self.scrolls:
            asked, self.scrolls = self.scrolls, []
            self.call_after_refresh(self.scroll_asked, asked)  # type: ignore[attr-defined]

    def scroll_asked(self, asked: list[tuple[str, bool, tuple | None]]) -> None:
        """ctx.scroll_to()'s asks: each component's widget scrolled into view (Textual's scroll_to_widget()).

        With `lines` (first, count): that part of the widget, in the nearest pane that scrolls (scroll_lines()).
        """
        for cid, top, lines in asked:
            w = self.widgets.get(cid)
            if w is None or not w.is_mounted:
                continue
            if lines is None:
                self.scroll_to_widget(w, animate=False, top=top)  # type: ignore[attr-defined]
            else:
                scroll_lines(w, lines, top=top)

    def restructure(self, new: K.Root, old: dict[str, K.Component]) -> set[str]:
        """The containers whose children aren't the view's any more get their children reconciled.

        A container's mounted children are compared with the view's by key (`child_key()`: kind and id, an
        anonymous one's own shape, which build() leaves on each widget): the same keys are updated widget by
        widget, as before; other keys keep the children both have, remove the others and mount the new ones in
        their place. A new child whose id a widget still
        being removed holds waits for the next redraw. The ids of every component built anew, which need no update.
        """
        fresh: set[str] = set()
        if not old:
            return fresh

        def visit(c: K.Component) -> None:
            w = self.widgets.get(c.id) if c.id is not None else None
            if w is not None and not w.is_mounted:  # built moments ago with these children, not composed yet
                return
            if w is not None and isinstance(c, RESHAPED) and not (isinstance(c, K.Pane) and c.is_list):
                live = [k for k in self.mount_point(w).children if not k._pruning]  # noqa: SLF001  being removed
                if [getattr(k, KIT_KEY, None) for k in live] != [child_key(x) for x in c.children]:
                    if not all(k.is_mounted for k in live):  # removing a widget still mounting breaks it
                        self.retry()
                        return
                    for child in self.reconcile(w, live, c, fresh):
                        visit(child)
                    return
            for child in c.children:
                visit(child)

        visit(new)
        return fresh

    def reconcile(self, w: Widget, live: list[Widget], now: K.Component, fresh: set[str]) -> list[K.Component]:  # noqa: PLR0912  one case per child
        """Container widget `w`'s children (`live`) brought to `now`'s; the children kept (to look inside again).

        A child of both keeps its widget; a widget no child of `now` has is removed (its ids forgotten first); a
        child only in `now` is built and mounted before the next kept widget (or at the end), unless a widget being
        removed still holds its id (the next redraw mounts it). A switcher's new children other than the current
        one are hidden, as ContentSwitcher hides them.
        """
        target = self.mount_point(w)
        pool: dict[object, list[Widget]] = {}
        for kid in live:
            pool.setdefault(getattr(kid, KIT_KEY, None), []).append(kid)
        plan: list[tuple[K.Component, Widget | None]] = []
        for comp in now.children:
            hits = pool.get(child_key(comp))
            plan.append((comp, hits.pop(0) if hits else None))
        reused = {id(kid) for _, kid in plan if kid is not None}
        for kid in live:
            if id(kid) not in reused:
                self.forget_widget(kid)
                kid.remove()
        leaving = {k.id for k in target.children if k.id is not None and (k._pruning or id(k) not in reused)}  # noqa: SLF001
        kept: list[K.Component] = []
        for i, (comp, kid) in enumerate(plan):
            if kid is not None:
                kept.append(comp)
                continue
            if comp.id is not None and comp.id in leaving:
                self.retry()  # once the old one is gone
                continue
            nw = self.build(comp)
            if nw is None:
                continue
            if isinstance(now, K.Switcher) and comp.id != now.current:
                nw.display = False
            nxt = next((k for _, k in plan[i + 1 :] if k is not None), None)
            if nxt is not None:
                target.mount(nw, before=nxt)
            else:
                target.mount(nw)
            fresh.update(x.id for x in K.walk(comp) if x.id is not None)
        if isinstance(now, K.Switcher) and isinstance(w, ContentSwitcher) and now.current is not None:
            current = next((k for k in target.children if k.id == now.current and not k._pruning), None)  # noqa: SLF001
            if current is not None:
                w.current = now.current
        return kept

    def retry(self) -> None:
        """Draw again shortly: widgets just built aren't mounted yet (a timer, so their mounting gets the loop).

        Neither call_after_refresh() (the idle callbacks run until none is left) nor call_later() (the screen's
        queue never empties) lets the new widgets' own message loops run.
        """
        if getattr(self, "retrying", None) is None:

            def again() -> None:
                self.retrying = None
                self.redraw()

            self.retrying = self.set_timer(0.01, again)  # type: ignore[attr-defined]

    def forget_widget(self, w: Widget) -> None:
        """Widget `w` and what it holds are no longer drawn: their ids out of the table."""
        comp = getattr(w, KIT_COMP, None)
        ids = {x.id for x in K.walk(comp) if x.id is not None} if comp else set()
        ids |= {x.id for x in w.walk_children(with_self=True) if x.id is not None}
        for cid in ids:
            held = self.widgets.get(cid)
            if held is not None and (held is w or not held.is_mounted or w in held.ancestors):
                del self.widgets[cid]
                self.tree_nodes.pop(cid, None)

    @staticmethod
    def mount_point(w: Widget) -> Widget:
        """Where a container widget's children are mounted (a Collapsible's inside its Contents)."""
        if isinstance(w, Collapsible):
            return w.query_one(Collapsible.Contents)
        return w

    def sync_focus(self) -> None:
        """Focus the presenter's focused component when the widget focused is another.

        Only when the presenter moved its focus since the last time (or nothing has it): a widget focused from
        outside (a click, `widget.focus()`) is on its way to the presenter (DescendantFocus) and is left alone.
        """
        want = self.presenter.focused
        focused = self.focused  # type: ignore[attr-defined]
        moved, self.focus_synced = want != getattr(self, "focus_synced", None), want
        if want is None or (focused is not None and focused.id == want) or (focused is not None and not moved):
            return
        w = self.widgets.get(want) or next(iter(self.query(f"#{want}")), None)  # type: ignore[attr-defined]
        if isinstance(w, Collapsible):
            w = next(iter(w.query(CollapsibleTitle)), None)
        elif isinstance(w, TabbedContent):
            w = next(iter(w.query(ContentTabs)), None)
        if w is not None and w.focusable and w is not focused:
            w.focus()

    def update(self, w: Widget, old: K.Component | None, new: K.Component) -> None:
        """Bring widget `w` from component `old` to `new` (only what differs, only what the widget doesn't have)."""
        if old is not None and old.shown != new.shown:
            w.display = new.shown
        if old is not None:
            restyle(w, old, new, self.variables(), focus=self.inlined(new))
        if isinstance(w, (PresenterSelector, PresenterLog)):
            w.bring(new)  # type: ignore[arg-type]  # each widget's own component
        elif isinstance(new, K.Static) and isinstance(w, Static):
            if old is None or not isinstance(old, K.Static) or not same_text(old.text, new.text):
                w.update(new.text)
        elif isinstance(new, K.Button) and isinstance(w, Button):
            if str(w.label) != new.label:
                w.label = new.label
            if w.variant != new.variant:
                w.variant = new.variant  # type: ignore[assignment]
        elif isinstance(new, K.OptionList) and isinstance(w, OptionList):
            self.update_list(w, old if isinstance(old, K.OptionList) else None, new)
        elif isinstance(new, K.Input) and isinstance(w, Input):
            self.update_input(w, old if isinstance(old, K.Input) else None, new)
        elif isinstance(new, K.Map) and isinstance(w, PresenterMap):
            w.show(old if isinstance(old, K.Map) else None, new)
        else:
            self.update_editor_kind(w, old, new)

    def update_input(self, w: Input, old: K.Input | None, new: K.Input) -> None:
        """A field brought to `new`: its options, then its value (never one typed on since the view said it)."""
        if old is None or old.suggestions != new.suggestions:
            w.suggester = SuggestFromList(new.suggestions, case_sensitive=False) if new.suggestions else None
        if old is None or old.max_length != new.max_length:
            w.max_length = new.max_length
        if old is None or old.valid_range != new.valid_range:
            w.validators = [Integer(*new.valid_range)] if new.valid_range is not None else []
        if w.value != new.value and (old is None or w.value == old.value):  # typed on since: its Changed is coming
            with w.prevent(Input.Changed):  # the view's own value: nothing to report back
                w.value = new.value
        if new.valid_range is not None and w.is_valid != new.valid:
            w.validate(w.value)

    def report_sizes(self) -> None:
        """The size-reporting components' widgets' content sizes to the presenter (Sized), after a layout."""

        def laid() -> list[tuple[str, int, int]]:
            return [
                (cid, w.content_size.width, w.content_size.height)
                for cid, w in self.widgets.items()
                if w.is_mounted and w.size.width and w.size.height
            ]

        if sizes_reported(self.presenter, laid):
            self.redraw()

    def after_map(self) -> None:
        """A map acted: its events to the presenter, then the view again."""
        self.presenter.drain_maps()
        self.redraw()

    def update_editor_kind(self, w: Widget, old: K.Component | None, new: K.Component) -> None:  # noqa: PLR0912  one branch per kind
        """update() for the editor's components: only what the widget doesn't have already."""
        if isinstance(new, K.Tree) and isinstance(w, Tree):
            self.update_tree(w, old if isinstance(old, K.Tree) else None, new)
        elif isinstance(new, K.Select) and isinstance(w, Select):
            if old is None or not isinstance(old, K.Select) or old.options != new.options:
                with w.prevent(Select.Changed):
                    w.set_options(list(new.options))
            want = Select.NULL if new.value == K.BLANK else new.value
            if w.value != want:
                with w.prevent(Select.Changed):
                    w.value = want
            if isinstance(w, PresenterSelect) and w.expanded != new.expanded:
                w.quiet = True
                w.expanded = new.expanded
        elif isinstance(new, K.Checkbox) and isinstance(w, Tick):
            if w.value != new.value:
                with w.prevent(Tick.Changed):
                    w.value = new.value
            if str(w.label) != new.label:
                w.label = new.label
        elif isinstance(new, K.Collapsible) and isinstance(w, Collapsible):
            if w.collapsed != new.collapsed:
                w.collapsed = new.collapsed
            if w.title != new.title:
                w.title = new.title
        elif isinstance(new, K.Tabs) and isinstance(w, TabbedContent):
            if new.active_id is not None and w.active != new.active_id:
                w.active = new.active_id
        elif isinstance(new, K.Switcher) and isinstance(w, ContentSwitcher):
            if w.current != new.current and any(k.id == new.current and not k._pruning for k in w.children):  # noqa: SLF001
                w.current = new.current  # (a child still mounting: once it is, the next redraw shows it)
        elif isinstance(new, K.CodeEditor) and isinstance(w, TextArea):
            if self.versions.get(new.id or "") != new.version:
                self.versions[new.id or ""] = new.version
                if w.text != new.text:
                    w.load_text(new.text)
            if w.soft_wrap:
                w.call_after_refresh(rewrap, w)

    def update_tree(self, w: Tree, old: K.Tree | None, new: K.Tree) -> None:
        """A tree brought to `new`: rebuilt when its nodes' ids or places changed, else relabelled.

        Its nodes open and close as the view says; the cursor moves when the view moved it.
        """
        index = self.tree_nodes.setdefault(new.id or "", {})
        if old is None or tree_shape(old.nodes) != tree_shape(new.nodes):
            self.fill_tree(w, new)
        else:
            for n, _ in walk_tree(new.nodes):
                tn = index.get(n.id)
                if tn is None:
                    continue
                if tn.label != w.process_label(n.label):
                    tn.set_label(n.label)
                if n.can_expand and tn.is_expanded != n.expanded:
                    # quietly: a click's own NodeCollapsed may still be queued behind the event drawn now
                    with w.prevent(Tree.NodeExpanded, Tree.NodeCollapsed):
                        (tn.expand if n.expanded else tn.collapse)()
        if new.cursor is not None and (w.cursor_node is None or w.cursor_node.data != new.cursor):
            self.move_tree_cursor(w, new.cursor)

    def update_list(self, w: OptionList, old: K.OptionList | None, new: K.OptionList) -> None:  # noqa: PLR0912  one case per change
        """An option list (or selection list) brought to `new`: its options, its ticks, its highlight."""
        before = old.options if old is not None else ()
        if before != new.options:
            if [o.id for o in before] == [o.id for o in new.options] and not isinstance(w, SelectionList):
                for i, (a, b) in enumerate(zip(before, new.options, strict=True)):
                    if a.label != b.label:
                        w.replace_option_prompt_at_index(i, b.label)
                    if a.disabled != b.disabled:
                        (w.disable_option_at_index if b.disabled else w.enable_option_at_index)(i)
            else:
                w.clear_options()
                if isinstance(w, TipList):
                    w.tips = [o.tooltip for o in new.options]
                if isinstance(w, SelectionList) and isinstance(new, K.SelectionList):
                    w.add_options(
                        [Selection(o.label, o.id, o.id in new.selected, disabled=o.disabled) for o in new.options]
                    )
                else:
                    w.add_options([Option(o.label, id=o.id, disabled=o.disabled) for o in new.options])
        if isinstance(w, SelectionList) and isinstance(new, K.SelectionList):
            have = {str(v) for v in w.selected}
            for o in new.options:
                if (o.id in new.selected) != (o.id in have):
                    (w.select if o.id in new.selected else w.deselect)(o.id)
        moved = old is None or old.highlighted != new.highlighted or before != new.options
        if moved and new.highlighted != w.highlighted and new.highlighted is not None:
            w.highlighted = new.highlighted  # not set back when only the widget moved (its event is on its way)


class TipList(OptionList):
    """A kit list whose options carry tooltips: the row under the mouse shows its own (none off the rows).

    As the editor's PeopleList (ui/editor/tournaments.py) shows a row's file.
    """

    def __init__(self, *args: object, **kw: object) -> None:
        """An OptionList with one tooltip per row in `tips` (None: no tooltip)."""
        super().__init__(*args, **kw)  # type: ignore[arg-type]
        self.tips: list[str | None] = []

    def watch__mouse_hovering_over(self, index: int | None) -> None:
        """The hovered row's tooltip, none off the rows."""
        self.tooltip = self.tips[index] if index is not None and index < len(self.tips) else None


class PresenterSelect(Select):
    """A kit `Select`: its overlay opening and closing reported as NodeToggled(id, "", expanded)."""

    def __init__(self, host: PresenterHost, *args: object, **kw: object) -> None:
        """Textual's Select reporting to `host`."""
        super().__init__(*args, **kw)  # type: ignore[arg-type]
        self.host = host
        self.quiet = False  # the view opened or closed it: no report

    def _watch_expanded(self, expanded: bool) -> None:  # noqa: FBT001  Textual's watcher signature
        """Select's watcher, then the report (unless the view set it, or says it already)."""
        super()._watch_expanded(expanded)
        quiet, self.quiet = self.quiet, False
        comp = self.host.shown_now(self.id or "")
        if quiet or not isinstance(comp, K.Select) or comp.expanded == expanded:
            return
        self.host.deliver(EV.NodeToggled(self.id or "", "", expanded=expanded))


class PresenterSelector(Selector):
    """A kit `Selector` drawn by the fight's Selector widget; a step is a Changed with the item's id."""

    def __init__(self, host: PresenterHost, comp: K.Selector) -> None:
        """The widget of `comp`, reporting to `host`."""
        super().__init__(comp.title, comp.key, id=comp.id, classes=comp.classes)
        self.comp = comp
        self.set_items(list(comp.items), comp.value)
        self.changed = lambda value: host.deliver(EV.Changed(comp.id or "", value or ""))

    def bring(self, comp: K.Selector) -> None:
        """Its items and current one brought to `comp`'s (nothing set when it has them)."""
        if (self.title, self.key, self.items, self.value) != (comp.title, comp.key, list(comp.items), comp.value):
            self.title, self.key = comp.title, comp.key
            self.set_items(list(comp.items), comp.value)
        self.comp = comp


FOLLOW_SCROLL = {K.FOLLOW_END: None, K.FOLLOW_NONE: False}  # RichLog.write()'s scroll_end per kit.Log follow


class PresenterLog(SelectableLog):
    """A kit `Log` drawn by a RichLog: the texts its buffer gained written as they come (none copied twice)."""

    def __init__(self, comp: K.Log) -> None:
        """The widget of `comp` (its lines written on mount)."""
        super().__init__(
            id=comp.id,
            classes=comp.classes,
            wrap=comp.wrap,
            markup=False,
            min_width=comp.min_width,
            max_lines=comp.buffer.max_lines,
        )
        self.comp = comp
        self.seen = 0  # the buffer's texts written so far

    @property
    def allow_select(self) -> bool:
        """Only a selectable log's text is selected by the mouse."""
        return self.comp.selectable

    def focus_on_click(self) -> bool:
        """A selectable log keeps the focus where it was on a click."""
        return not self.comp.selectable

    def on_mount(self) -> None:
        """The lines the buffer already holds."""
        self.bring(self.comp)

    def bring(self, comp: K.Log) -> None:
        """The texts written to the buffer since the last time, scrolled as its `follow` says."""
        self.comp = comp
        buf = comp.buffer
        new = buf.written - self.seen
        if new <= 0:
            return
        at_bottom = self.scroll_y >= self.max_scroll_y
        scroll_end = FOLLOW_SCROLL.get(comp.follow, at_bottom)
        for text in buf.lines[max(0, len(buf.lines) - new) :]:
            self.write(text, scroll_end=scroll_end)
        self.seen = buf.written

    def selected_text(self) -> str:
        """The text the mouse selected in it ("" for none)."""
        selection = self.text_selection
        if selection is None:
            return ""
        got = self.get_selection(selection)
        return got[0] if got else ""


def padded(comp: K.Map) -> Text:
    """A Map's text as MapView shows it: its offset's blank lines and characters before it."""
    ox, oy = comp.offset
    out = Text("\n" * oy)
    lines = ST.as_text(comp.text).split("\n", allow_blank=True)
    out.append_text(Text("\n").join(Text(" " * ox) + line for line in lines))
    return out


class PresenterMap(MapView):
    """A presenter's `kit.Map`: a MapView over the presenter's MapState, its events handed to the presenter."""

    def __init__(self, host: PresenterHost, comp: K.Map) -> None:
        """The map `comp` of `host`'s presenter (its MapState: `presenter.maps[comp.id]`)."""
        super().__init__(id=comp.id, classes=comp.classes)
        self.host = host
        cid = comp.id or ""
        state = host.presenter.maps.get(cid) or host.presenter.add_map(cid, self.state)
        self.state = state
        outbox = state.outbox

        def emit(event: Event) -> None:
            outbox.append(event)
            host.after_map()

        state.emit = emit
        drawn = state.redraw  # the presenter's own drawing of the map (the fight's Board), first

        def redraw() -> None:
            if drawn is not None:
                drawn()
            host.after_map()

        state.redraw = redraw
        self.can_focus = comp.can_focus
        self.describe = self.tooltip_of
        self.actor_cell = lambda: state.actor  # `c` and `[` / `]` go where the presenter's view put them
        self.fighter_cells = lambda: list(state.fighters or ())
        self.shown: K.Map | None = None
        self.show(None, comp)

    def drags(self) -> bool:
        """Whether a mouse drag marks a zone: the presenter's say (its MapState's `drags`, set by its view)."""
        return bool(self.state.drags)

    def tooltip_of(self, _cell: tuple) -> str | None:
        """The tooltip the presenter set for the hovered cell (CellHovered has been handled by now)."""
        return self.shown.tooltip if self.shown is not None else None

    def action_owner(self, action: str) -> None:
        """An owner binding (map_class()): the presenter's action, or the map's own (`map.<action>`)."""
        self.host.presenter.map_action(self.state.id, action)
        self.host.redraw()

    def on_resize(self, _ev: events.Resize) -> None:
        """A new size: a fitted map's window follows it (Sized to the presenter)."""
        if self.shown is not None and K.reports_size(self.shown):
            self.host.report_sizes()

    def show(self, old: K.Map | None, new: K.Map) -> None:
        """Draw `new` (only what changed from `old`)."""
        self.shown = new
        if old is None or not same_text(old.text, new.text) or old.offset != new.offset:
            self.update(padded(new))
        if old is None or old.tooltip != new.tooltip:
            self.tooltip = new.tooltip


_MAP_CLASSES: dict[tuple, type[PresenterMap]] = {}


def rewrap(w: TextArea) -> None:
    """A soft-wrapped TextArea wrapped again when its wrap width moved without a Resize (an inline border added)."""
    if w.is_mounted and w.wrapped_document._width != w.wrap_width:  # noqa: SLF001  Textual keeps no public width
        w._rewrap_and_refresh_virtual_size()  # noqa: SLF001  what its own Resize handler runs


def map_class(c: K.Map) -> type[PresenterMap]:
    """The MapView a map is drawn as: PresenterMap, or a subclass whose BINDINGS are the map's owner's.

    A MapView subclass's BINDINGS act before MapView's (the painter's Enter and Esc, its tools): each owner binding
    runs `action_owner()`. One class per set of bindings.
    """
    key = tuple(c.bindings)
    if not key:
        return PresenterMap
    if key not in _MAP_CLASSES:
        bindings = [textual_binding(b, f"owner({b.action!r})") for b in c.bindings]
        name = f"OwnedMap{len(_MAP_CLASSES)}"
        attrs = {"BINDINGS": bindings, "__module__": __name__, "__qualname__": name}
        _MAP_CLASSES[key] = type(name, (PresenterMap,), attrs)
    return _MAP_CLASSES[key]


RESHAPED = (K.Row, K.Column, K.Grid, K.Pane, K.Switcher, K.Collapsible)  # the containers rebuilt on a new shape


KIT_KEY = "_kit_key"  # the attribute build() leaves on a widget: its component's child_key()
KIT_COMP = "_kit_comp"  # ... and the component it was built from


def child_key(c: K.Component) -> tuple:
    """A child's key in its container: its kind and id, an anonymous one's own shape."""
    return (type(c).__name__, c.id if c.id is not None else shape(c))


def shape(c: K.Component) -> tuple:
    """A container's children's shape: each child's kind and id, an anonymous child's own children's shape inside.

    Two views of the same shape are drawn by updating the widgets; a change of shape rebuilds the children.
    """
    out = []
    for child in c.children:
        if child.id is not None:
            out.append((type(child).__name__, child.id))
        else:
            out.append((type(child).__name__, shape(child)))
    return tuple(out)


def walk_tree(nodes: tuple[K.TreeNode, ...]) -> Iterable[tuple[K.TreeNode, K.TreeNode | None]]:
    """Every kit tree node under `nodes` (shown or not), with its parent, in order."""
    stack: list[tuple[K.TreeNode, K.TreeNode | None]] = [(n, None) for n in reversed(nodes)]
    while stack:
        n, parent = stack.pop()
        yield n, parent
        stack.extend((c, n) for c in reversed(n.children))


def tree_shape(nodes: tuple[K.TreeNode, ...]) -> list[tuple[str, str | None, bool]]:
    """A tree's shape: each node's id, its parent's and whether it can open (labels and open states aside)."""
    return [(n.id, p.id if p is not None else None, n.can_expand) for n, p in walk_tree(nodes)]


PANEL_ACTION = "focus_panel"  # a panel key keeps its action: the panel-key checks read it as one


def screen_bindings(presenter_cls: type[Presenter]) -> list[Binding]:
    """The presenter's bindings as Textual's, each sending its (first) key to the presenter (a panel key: its own)."""
    return [
        textual_binding(b, None if KY.parse_action(b.action)[0] == PANEL_ACTION else f"present({b.keys[0]!r})")
        for b in presenter_cls.BINDINGS
    ]


class PresenterScreen(PresenterHost, Screen):
    """A presenter's screen (see the module's docstring); `screen_for()` gives the right class for a presenter."""

    def __init__(self, presenter: Presenter) -> None:
        """The screen of `presenter`."""
        super().__init__()
        self.setup(presenter)


class PresenterModal(PresenterHost, ModalScreen):
    """A dialog presenter's screen (MODAL): drawn over the screen below, dimmed."""

    def __init__(self, presenter: Presenter) -> None:
        """The screen of `presenter`."""
        super().__init__()
        self.setup(presenter)


_CLASSES: dict[tuple[type[Presenter], str], type[PresenterHost]] = {}


def screen_class(presenter: Presenter) -> type[PresenterHost]:
    """The screen class of `presenter`'s class: its bindings and its generated stylesheet (made once per stylesheet).

    Named after the presenter (`Menu` gives `MenuScreen`): Textual scopes a screen's CSS to its class name. A
    presenter whose ids depend on its data (a slot per scenario slot) gets a class for each stylesheet it makes.
    """
    cls = type(presenter)
    name = f"{cls.__name__}Screen"
    first = presenter.view()
    css = stylesheet(first, name, inline=getattr(cls, "INLINE_STYLES", False))
    if (cls, css) not in _CLASSES:
        base = PresenterModal if cls.MODAL else PresenterScreen
        attrs = {
            "CSS": css,
            "STYLED": frozenset(c.id for c in K.walk(first) if c.id is not None and c.style),
            "BINDINGS": screen_bindings(cls),
            "PANELS": cls.PANELS,
            "HELP_GROUP": cls.HELP_GROUP,
            "__module__": __name__,
            "__qualname__": name,
        }
        _CLASSES[cls, css] = type(name, (base,), attrs)
    return _CLASSES[cls, css]


def screen_for(presenter: Presenter) -> Screen:
    """A new screen drawing `presenter`."""
    return screen_class(presenter)(presenter)  # type: ignore[call-arg, return-value]


class PresenterApp(App):
    """A Textual app running a `Program`: its title, its first presenter's screen, its `quit` and `keys`.

    Subclasses give the program's bindings as Textual's (`BINDINGS = [textual_binding(b) for b in ...]`) and their
    CSS (the panes' border, say). `run()` returns what a presenter exits with.
    """

    HELP_GROUP: ClassVar[str | None] = None

    def __init__(self, program: Program) -> None:
        """The app of `program`."""
        super().__init__()
        self.program = program
        self.ready = False  # True once the first screen is up (for tests; the app never reads it)

    def on_mount(self) -> None:
        """The title, then the first presenter's screen."""
        self.title = self.program.TITLE
        self.sub_title = self.program.SUB_TITLE
        if getattr(self.screen, "presenter", None) is None:  # unless the default screen is the presenter's
            self.push_screen(self.screen_of(self.program.first()))

    def screen_of(self, presenter: Presenter) -> Screen:
        """The screen drawing `presenter` (a subclass may draw some with its own screen classes)."""
        return screen_for(presenter)

    @property
    def presenter(self) -> Presenter | None:
        """The presenter on top, or None (a native screen is)."""
        return getattr(self.screen, "presenter", None)

    async def on_event(self, event: events.Event) -> None:
        """A key, before anything answers it: the top presenter's key_seen() (the bracket's pause while armed)."""
        if isinstance(event, events.Key) and self.screen_stack and isinstance(self.screen, PresenterHost):
            presenter = self.screen.presenter
            if type(presenter).key_seen is not Presenter.key_seen:
                presenter.key_seen(event.key)
                self.screen.redraw()
        await super().on_event(event)

    def keys_screen(self, groups: list[tuple[str, list[tuple[str, str]]]]) -> Screen:
        """The keys screen of `groups` (a subclass may draw its own)."""
        return screen_for(KeysPresenter(groups))

    def action_keys(self) -> None:
        """`?`: the keys screen, the top presenter's keys first."""
        presenter = self.presenter
        if presenter is None or isinstance(presenter, KeysPresenter):
            return
        groups = KY.key_groups(presenter, self.program.HELP_GROUP, self.program.BINDINGS, self.get_key_display)  # type: ignore[arg-type]
        self.push_screen(self.keys_screen(groups))


def run_flow(flow: Program, app_for: Callable[[Presenter, Program], App]) -> object:
    """A flow (a program that goes on: `first()`, then `next(value)` until None) run one Textual app per screen.

    `app_for(presenter, flow)` is the app drawing that screen (a fight presenter in its FightApp class, any other in
    a PresenterApp); its run() value goes to the flow. Returns the last screen's value.
    """
    presenter: Presenter | None = flow.first()
    value: object = None
    while presenter is not None:
        value = app_for(presenter, flow).run()
        presenter = flow.next(value)
    return value


class OneScreen(Program):
    """The program of one presenter a flow gave, with the flow's app-level keys and their group at that point."""

    def __init__(self, presenter: Presenter, flow: Program | None = None, *, title: str = "") -> None:
        """`presenter`, under `flow`'s title, bindings and help group (no flow: `title` and the defaults)."""
        self.presenter = presenter
        self.TITLE = title
        self.BINDINGS = ()  # the presenter's own keys only (its ctrl+q)
        if flow is not None:
            self.TITLE = flow.TITLE
            self.BINDINGS = tuple(flow.BINDINGS)
            self.HELP_GROUP = flow.HELP_GROUP

    def first(self) -> Presenter:
        """The presenter."""
        return self.presenter
