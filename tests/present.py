"""The presenter harness: a presenter (or a whole Program) run with no Textual app, for tests.

    h = Harness(StartMenu(...), size=(160, 45))   # or Harness(SomePresenter())
    h.press("n", "down", "enter")                  # keys go where Textual would send them (fights.present.keys.route)
    h.click("home-resume")                         # a click on a component (option=...: on one of its options)
    h.click_at(70, 23)                             # a click at a cell, on what the layout engine puts there
    h.rect("home-new")                             # a component's rectangle (fights.present.layout)
    h.find("menu").highlighted                     # the view, a component by id
    h.message, h.notifications, h.presenter        # the message line, the toasts, the presenter on top
    h.advance(1.5)                                 # the clock: timers fall due only here
    h.run_workers()                                # workers run only here: their progress, then their results
    h.set_field("cost", "4"); h.pick("stat", "STR") # a field's value, a choice's option, as their widgets report them
    h.tree_to("tree", "action:common:jab")         # a tree's cursor to a node by id (its ancestors opened first)
    h.edit_code("json", 10, 11, "2")               # a code editor's text edited as the web client's edits are
    h.exited, h.return_value                       # what the app ended with
    h.look()                                       # the watched files looked at (after every key and advance too)
    h.detach(); h.attach()                         # the session's tab gone and back (Attached events)
    h.launched, h.launcher                         # the editor's runs (ctx.launch()), what answers them

The screen stack is a list: a push attaches the new presenter and calls its `mounted()`, a pop hands its value to the
callback the push gave. `quit` (ctrl+q) exits with None, `keys` (`?`) pushes a KeysPresenter whose `groups` a test
reads. A test on the harness starts no app and carries no `tui_*` marker. A list's page (`pageup` / `pagedown`) is
its laid-out height (the layout engine's content rectangle for it at the harness's size).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from fights.present import behave as BH
from fights.present import events as EV
from fights.present import keys as KY
from fights.present import kit as K
from fights.present import layout as L
from fights.present import render as RD
from fights.present.presenter import INFO, KeysPresenter, Presenter, Program, sizes_reported
from fights.present.watch import Watches, call_worker


class _Single(Program):
    """A Program around one presenter (Harness(presenter))."""

    def __init__(self, presenter: Presenter) -> None:
        self.presenter = presenter

    def first(self) -> Presenter:
        return self.presenter


@dataclass
class _Timer:
    name: str
    due: float
    owner: Presenter


@dataclass
class _Worker:
    name: str
    fn: object
    owner: Presenter
    progress: bool = False
    gen: int = 0  # its generation among the owner's workers of that name (a newer one stops it)


class HarnessContext:
    """The context the harness gives one presenter."""

    def __init__(self, harness: Harness, presenter: Presenter) -> None:
        self.h, self.presenter = harness, presenter

    def push(self, presenter, on_result=None) -> None:
        self.h.push(presenter, on_result, self.presenter)

    def pop(self, value=None) -> None:
        self.h.pop(self.presenter, value)

    def exit(self, value=None) -> None:
        self.h.end(value)

    def notify(self, text, severity=INFO, timeout=None) -> None:
        self.h.notifications.append((text, severity))
        self.h.timeouts.append(timeout)

    def say(self, text) -> None:
        self.presenter.message = text

    def set_timer(self, seconds, name) -> None:
        self.cancel(name)
        self.h.timers.append(_Timer(name, self.h.now + seconds, self.presenter))

    def cancel(self, name) -> None:
        self.h.timers = [t for t in self.h.timers if not (t.name == name and t.owner is self.presenter)]

    def run_worker(self, fn, name, *, progress=False) -> None:
        key = (id(self.presenter), name)
        self.h.worker_gens[key] = self.h.worker_gens.get(key, 0) + 1
        self.h.workers.append(_Worker(name, fn, self.presenter, progress, self.h.worker_gens[key]))

    def show_keys(self) -> None:
        self.h.show_keys()

    def copy(self, text) -> None:
        self.h.clipboard.append(text)

    def watch(self, paths, name) -> None:
        self.h.watches.setdefault(id(self.presenter), (self.presenter, Watches()))[1].watch(paths, name)

    def unwatch(self, name) -> None:
        if (got := self.h.watches.get(id(self.presenter))) is not None:
            got[1].unwatch(name)

    def launch(self, argv) -> bool:
        self.h.launched.append(list(argv))
        return self.h.launcher(list(argv))

    def scroll_to(self, cid, *, top=False) -> None:
        self.h.scroll_to(self.presenter, cid, top=top)


@dataclass
class _Frame:
    presenter: Presenter
    on_result: object = None
    pusher: Presenter | None = None


@dataclass
class Harness:
    """A Program (or one presenter) under a test's hand; see the module's docstring."""

    target: Program | Presenter
    size: tuple[int, int] = (160, 45)
    stack: list[_Frame] = field(default_factory=list)
    notifications: list[tuple[str, str]] = field(default_factory=list)
    timeouts: list[float | None] = field(default_factory=list)  # each notification's timeout (None: the default)
    timers: list[_Timer] = field(default_factory=list)
    workers: list[_Worker] = field(default_factory=list)
    now: float = 0.0
    exited: bool = False
    watch: object = None  # until()'s condition, tried after each progress a worker posts (what Textual would show)
    watched: object = None  # its first true value seen there
    return_value: object = None
    draw_states: dict = field(default_factory=dict)  # each presenter's render.ScreenState, by id()
    clipboard: list[str] = field(default_factory=list)  # every text copied (ctx.copy()), the latest last
    watches: dict = field(default_factory=dict)  # id(presenter) -> (presenter, Watches)
    worker_gens: dict = field(default_factory=dict)  # (id(presenter), name) -> the latest worker's generation
    launched: list[list[str]] = field(default_factory=list)  # each ctx.launch()'s argv
    launcher: object = lambda _argv: True  # what answers ctx.launch() (the screen waited: True)

    def __post_init__(self) -> None:
        self.program = self.target if isinstance(self.target, Program) else _Single(self.target)
        self.push(self.program.first(), None, None)

    # ------------------------------------------------------------------ the stack

    @property
    def presenter(self) -> Presenter:
        """The presenter on top."""
        return self.stack[-1].presenter

    @property
    def screens(self) -> list[Presenter]:
        """The presenters on the stack, bottom first."""
        return [f.presenter for f in self.stack]

    def push(self, presenter: Presenter, on_result, pusher: Presenter | None) -> None:
        presenter.attach(HarnessContext(self, presenter))
        presenter.handle(EV.Resized(*self.size))
        self.stack.append(_Frame(presenter, on_result, pusher))
        presenter.mounted()
        self.settle()

    def pop(self, presenter: Presenter, value) -> None:
        if not self.stack or self.stack[-1].presenter is not presenter:
            raise AssertionError(f"{type(presenter).__name__} popped but isn't on top")
        frame = self.stack.pop()
        if isinstance(frame.on_result, str) and frame.pusher is not None:
            frame.pusher.handle(EV.Result(frame.on_result, value))
        elif callable(frame.on_result):
            frame.on_result(value)

    def end(self, value) -> None:
        """The screens ended with `value`: the program's next screen (Program.next()), else it exited."""
        nxt = self.program.next(value)
        if nxt is None:
            self.exited, self.return_value = True, value
            return
        self.stack.clear()
        self.timers.clear()
        self.push(nxt, None, None)

    def show_keys(self) -> None:
        groups = KY.key_groups(self.presenter, self.program.HELP_GROUP, self.program.BINDINGS)
        self.push(KeysPresenter(groups), None, self.presenter)

    # ------------------------------------------------------------------ input

    def layout(self) -> L.Layout:
        """The top presenter's view laid out at the harness's size (its logs following their new lines)."""
        top = self.presenter
        state = self.draw_state()
        layout = L.lay_out(top.view(), *self.size, modal=top.MODAL, scroll=state.scroll)
        RD.follow_logs(layout, state)
        return layout

    def rect(self, cid: str) -> L.Rect:
        """Component `cid`'s rectangle on the screen."""
        laid = self.layout().of(cid)
        if laid is None:
            raise AssertionError(f"no component {cid!r} laid out")
        return laid.region

    def page(self) -> int:
        """The focused list's page in lines: its laid-out height (BH.DEFAULT_PAGE when nothing is focused)."""
        focused = self.presenter.focused
        laid = self.layout().of(focused) if focused else None
        return max(1, laid.content.height) if laid is not None else BH.DEFAULT_PAGE

    def press(self, *keys: str) -> None:
        """Press `keys` one after the other (an exited app takes no more); a map's motion finishes first."""
        for key in keys:
            if self.exited:
                raise AssertionError(f"the app has exited: {key!r} pressed after")
            self.presenter.input_seen()
            if self.scroll_log(key):
                continue
            before = self.presenter.focused
            outcome = KY.route(self.presenter, self.program.BINDINGS, key, self.page())
            if outcome == "quit":
                self.end(None)
            elif outcome == "keys":
                if not isinstance(self.presenter, KeysPresenter):
                    self.show_keys()
            if not self.exited and self.stack and self.presenter.focused != before and self.presenter.focused:
                L.scroll_into_view(self.layout(), self.draw_state().scroll, self.presenter.focused, center=True)
            self.look()

    def settle(self) -> None:
        """After an event: each size-reporting component's new size to the presenter (Sized), two layouts at most."""
        if self.exited or not self.stack:
            return
        for _ in range(2):
            if not sizes_reported(self.presenter, lambda: L.content_sizes(self.layout())):
                return

    def scroll_to(self, presenter: Presenter, cid: str, *, top: bool = False) -> None:
        """ctx.scroll_to(): component `cid` scrolled into view in its pane (`top`: at the pane's top)."""
        if presenter is not self.presenter:
            return
        self.settle()
        L.scroll_into_view(self.layout(), self.draw_state().scroll, cid, top=top)

    def look(self) -> list[str]:
        """The watched files looked at: a FilesChanged to each presenter on the stack whose files changed."""
        self.settle()
        names = []
        on_stack = {id(f.presenter) for f in self.stack}
        for pid, (presenter, w) in list(self.watches.items()):
            if pid not in on_stack:
                del self.watches[pid]
                continue
            for name in w.look():
                names.append(name)
                presenter.handle(EV.FilesChanged(name))
        return names

    def detach(self) -> None:
        """The session's last tab went: Attached(False) to the presenter on top."""
        self.presenter.handle(EV.Attached(on=False))

    def attach(self) -> None:
        """A tab came back: Attached(True) to the presenter on top."""
        self.presenter.handle(EV.Attached(on=True))

    def scroll_log(self, key: str) -> bool:
        """A focused log's scroll key (RichLog's own bindings): its offset moved; whether `key` was one."""
        focused = self.presenter.focused_component()
        if not isinstance(focused, K.Log) or key not in BH.LOG_SCROLL_KEYS:
            return False
        lay = self.layout().of(focused.id or "")
        if lay is None:
            return False
        scroll = self.draw_state().scroll
        most = max(0, lay.virtual_height - lay.content.height)
        new = BH.log_scroll(key, scroll.get(focused.id or "", 0), most, max(1, lay.content.height))
        scroll[focused.id or ""] = new
        return True

    def click(self, target: str, option: str | None = None) -> None:
        """A click on component `target` (on its option `option`; a selector's: K.LEFT_HALF or K.RIGHT_HALF).

        The focus moves there (not to a selectable log), then its events.
        """
        comp = self.find(target)
        if comp is None:
            raise AssertionError(f"no component {target!r} in the view")
        if comp.focusable and not (isinstance(comp, K.Log) and comp.selectable):
            self.presenter.handle(EV.Focused(target))
        events = BH.click(comp, option)
        if not events and not isinstance(comp, (K.Button, K.OptionList, K.Selector, K.Log)):
            events = [EV.Click(target, option)]
        for event in events:
            self.presenter.handle(event)
        self.look()

    # ------------------------------------------------------------------ the mouse on a map

    def draw_state(self) -> RD.ScreenState:
        """The top presenter's drawing state (made on first use)."""
        return self.draw_states.setdefault(id(self.presenter), RD.ScreenState())

    def map_at(self, x: int, y: int) -> tuple[str, tuple[int, int]] | None:
        """The map (its id) under screen cell (x, y), and the cell's place in its content; None: no map there."""
        for lay in self.layout().at(x, y):
            if isinstance(lay.node.comp, K.Map) and lay.node.name:
                return lay.node.name, (x - lay.content.x, y - lay.content.y)
        return None

    def map_mouse(self, action: str, x: int, y: int, **kw) -> None:
        """The mouse `action` at screen cell (x, y) on the map there: its state's answer handed to the presenter."""
        hit = self.map_at(x, y)
        if hit is None:
            return
        state = self.presenter.maps[hit[0]]
        for event in BH.map_mouse(state, action, hit[1], **kw):
            self.presenter.handle(event)

    def mouse_down(self, x: int, y: int, *, shift: bool = False, ctrl: bool = False, alt: bool = False) -> None:
        """The mouse goes down at (x, y): a motion finishes, the map there takes the focus, the press starts."""
        del shift, ctrl, alt  # a press reads none of them yet
        self.presenter.input_seen()
        RD.select_down(self.layout(), self.draw_state(), x, y)
        hit = self.map_at(x, y)
        self.pressed = hit[0] if hit is not None else None
        if hit is not None and self.find(hit[0]).focusable:
            self.presenter.handle(EV.Focused(hit[0]))
        self.map_mouse("down", x, y)

    def mouse_up(self, x: int, y: int, *, shift: bool = False, ctrl: bool = False, alt: bool = False) -> None:
        """The mouse goes up at (x, y): the release, then a click when it is on the map it went down on."""
        del shift, ctrl, alt
        for event in RD.select_up(self.layout(), self.draw_state(), x, y):
            self.presenter.handle(event)
        self.map_mouse("up", x, y)
        hit = self.map_at(x, y)
        if hit is not None and hit[0] == getattr(self, "pressed", None):
            self.map_mouse("click", x, y)
        self.pressed = None

    def mouse_move(self, x: int, y: int, *, shift: bool = False, ctrl: bool = False, alt: bool = False) -> None:
        """The mouse moves to (x, y): the map there hovers its cell; a map left loses its hovered cell."""
        del shift, ctrl, alt
        self.draw_state().mouse = (x, y)
        RD.select_move(self.layout(), self.draw_state(), x, y)
        hit = self.map_at(x, y)
        for cid, state in self.presenter.maps.items():
            if (hit is None or hit[0] != cid) and state.hover is not None:
                for event in BH.map_mouse(state, "leave", None):
                    self.presenter.handle(event)
        self.map_mouse("move", x, y)

    def wheel(
        self, x: int, y: int, direction: int = 1, *, shift: bool = False, ctrl: bool = False, alt: bool = False
    ) -> None:
        """The wheel turns at (x, y) (1 down, -1 up; `shift`: sideways on a map)."""
        del ctrl, alt
        if self.map_at(x, y) is not None:
            self.map_mouse("wheel", x, y, direction=direction, shift=shift)
            return
        for lay in self.layout().at(x, y):  # a list, a log or a scroll pane: three lines (the web host's wheel())
            if lay.scrollbar is not None and lay.node.name is not None:
                scroll = self.draw_state().scroll
                most = max(0, lay.virtual_height - lay.content.height)
                scroll[lay.node.name] = max(0, min(most, scroll.get(lay.node.name, 0) + direction * 3))
                return

    def map_cell(self, cid: str, x: int, y: int) -> tuple[int, int]:
        """The screen cell of character `x`, line `y` of map `cid`'s content."""
        laid = self.layout().of(cid)
        if laid is None:
            raise AssertionError(f"no map {cid!r} laid out")
        return laid.content.x + x, laid.content.y + y

    def click_at(self, x: int, y: int) -> None:
        """A click at cell (x, y): on the topmost component there that takes clicks (a list's option under it)."""
        if self.map_at(x, y) is not None:
            self.mouse_down(x, y)
            self.mouse_up(x, y)
            return
        layout = self.layout()
        if (hit := RD.editor_hit(layout, self.draw_state().scroll, x, y)) is not None:
            self.click(*hit)  # a tree's node or arrow, a tab, a section's title, a choice, a tick box
            return
        for lay in layout.at(x, y):
            node = lay.node
            if node.name is None or node.comp is None or node.kind in {"screen", "modal"}:
                continue
            if isinstance(node.comp, K.OptionList):
                if not lay.content.contains(x, y):
                    return
                rows = RD.option_rows(node, lay.content.width)
                scroll = self.draw_states.get(id(self.presenter), RD.ScreenState()).scroll.get(node.name, 0)
                at = y - lay.content.y + scroll
                self.click(node.name, node.comp.options[rows[at][0]].id if 0 <= at < len(rows) else None)
                return
            if isinstance(node.comp, K.Selector):
                self.click(node.name, BH.selector_half(x - lay.content.x, lay.content.width))
                return
            if isinstance(node.comp, K.Log):
                self.mouse_down(x, y)
                self.mouse_up(x, y)
                if not node.comp.selectable:
                    self.presenter.handle(EV.Focused(node.name))
                return
            if node.comp.focusable or isinstance(node.comp, K.Button):
                self.click(node.name)
                return
        raise AssertionError(f"nothing takes a click at {x},{y}")

    # ------------------------------------------------------------------ reading

    def view(self) -> K.Root:
        """The top presenter's view."""
        return self.presenter.view()

    def find(self, cid: str) -> K.Component | None:
        """The component `cid` of the top presenter's view, or None."""
        return K.find(self.view(), cid)

    def text(self, cid: str) -> str:
        """The plain text of Static `cid`."""
        comp = self.find(cid)
        assert isinstance(comp, K.Static), f"{cid!r} is not a Static"
        return comp.text if isinstance(comp.text, str) else comp.text.plain

    def options(self, cid: str) -> list[str]:
        """The plain labels of list `cid`."""
        comp = self.find(cid)
        assert isinstance(comp, K.OptionList), f"{cid!r} is not a list"
        return [o.label if isinstance(o.label, str) else o.label.plain for o in comp.options]

    def option_ids(self, cid: str) -> list[str]:
        """The option ids of list `cid`."""
        comp = self.find(cid)
        assert isinstance(comp, K.OptionList), f"{cid!r} is not a list"
        return [o.id for o in comp.options]

    def highlight(self, cid: str, option: str) -> None:
        """Highlight option `option` of list `cid`, as the list reports it."""
        comp = self.find(cid)
        assert isinstance(comp, K.OptionList), f"{cid!r} is not a list"
        index = comp.index_of(option)
        assert index is not None, f"no option {option!r} in {cid!r}"
        if index != comp.highlighted:
            self.presenter.handle(EV.Highlighted(cid, option, index))

    def set_field(self, cid: str, value: str) -> None:
        """Set field (or code editor) `cid` to `value`, as its widget reports a change (none when it holds it)."""
        comp = self.find(cid)
        assert isinstance(comp, (K.Input, K.CodeEditor)), f"{cid!r} is not a field"
        if (comp.value if isinstance(comp, K.Input) else comp.text) != value:
            self.presenter.handle(EV.Changed(cid, value))

    def pick(self, cid: str, value: str) -> None:
        """Pick option `value` of choice `cid` (K.BLANK: clear it), as Textual's Select reports it."""
        comp = self.find(cid)
        assert isinstance(comp, K.Select), f"{cid!r} is not a choice"
        assert value == K.BLANK or value in [v for _, v in comp.options], f"no option {value!r} in {cid!r}"
        if comp.value != value:
            self.presenter.handle(EV.Changed(cid, value))

    def tick(self, cid: str, *, on: bool = True) -> None:
        """Tick (or untick) tick box `cid`."""
        comp = self.find(cid)
        assert isinstance(comp, K.Checkbox), f"{cid!r} is not a tick box"
        if comp.value != on:
            self.presenter.handle(EV.Toggled(cid, cid, on))

    def tree_to(self, cid: str, node: str) -> None:
        """Move tree `cid`'s cursor onto `node` (its closed ancestors opened first), as Textual's Tree reports it."""
        comp = self.find(cid)
        assert isinstance(comp, K.Tree), f"{cid!r} is not a tree"
        path = tree_path(comp.nodes, node)
        assert path is not None, f"no node {node!r} in {cid!r}"
        for anc in path[:-1]:
            if not anc.expanded:
                self.presenter.handle(EV.NodeToggled(cid, anc.id, expanded=True))
        if comp.cursor != node:
            self.presenter.handle(EV.NodeHighlighted(cid, node))

    def edit_code(self, cid: str, start: int, end: int, insert: str) -> None:
        """Replace characters `start`..`end` of code editor `cid`'s text with `insert` (the client's `edit`)."""
        comp = self.find(cid)
        assert isinstance(comp, K.CodeEditor), f"{cid!r} is not a code editor"
        self.presenter.handle(EV.Changed(cid, comp.text[:start] + insert + comp.text[end:]))

    def title(self, cid: str) -> str | None:
        """The border title of the pane drawn as (or with id) `cid`."""
        for c in K.walk(self.view()):
            if isinstance(c, K.Pane) and (c.id == cid or (c.is_list and c.body[0].id == cid)):
                return c.border_title
        return None

    def log_lines(self, cid: str) -> list[str]:
        """The texts written to log `cid`, as plain strings."""
        comp = self.find(cid)
        if not isinstance(comp, K.Log):
            raise AssertionError(f"{cid!r} is not a log")
        return comp.buffer.plain

    def log_scroll(self, cid: str) -> int:
        """Log `cid`'s first line in view (its lines followed first, as a draw would)."""
        self.layout()
        return self.draw_state().scroll.get(cid, 0)

    def selection(self, cid: str) -> str:
        """The text selected in log `cid` with the mouse, as its presenter heard it ("": none)."""
        return self.presenter.text_selected.get(cid, "")

    @property
    def message(self) -> str:
        """The top presenter's message line."""
        return self.presenter.message

    @property
    def focused(self) -> str | None:
        """The id of the focused component."""
        return self.presenter.focused

    # ------------------------------------------------------------------ time and workers

    def advance(self, seconds: float) -> None:
        """Move the clock `seconds` on: every timer due by then falls due, in order, as a Timer event to its owner."""
        target = self.now + seconds
        while due := sorted((t for t in self.timers if t.due <= target + 1e-9), key=lambda t: t.due):
            timer = due[0]
            self.timers.remove(timer)
            self.now = timer.due
            timer.owner.handle(EV.Timer(timer.name))
            self.look()
        self.now = target
        self.look()

    def run_workers(self) -> int:
        """Run the workers started so far, each result (or error) a WorkerDone to its owner; how many ran."""
        ran = 0
        while self.workers:
            w = self.workers.pop(0)

            def post(value, w=w) -> None:
                w.owner.handle(EV.WorkerProgress(w.name, value))
                if self.watch is not None and self.watched is None:
                    self.watched = self.watch() or None
                    if self.watched is not None:
                        raise WatchMet  # the rest of the worker's run isn't waited for (a test's until() is met)

            def stopped(w=w) -> bool:
                gone = all(f.presenter is not w.owner for f in self.stack)
                return gone or self.worker_gens.get((id(w.owner), w.name)) != w.gen

            try:
                result, error = (call_worker(w.fn, post, stopped) if w.progress else w.fn()), None
            except WatchMet:
                ran += 1
                continue
            except Exception as e:  # noqa: BLE001  a worker's error is its event
                result, error = None, e
            w.owner.handle(EV.WorkerDone(w.name, result, error))
            ran += 1
        return ran


class WatchMet(BaseException):  # noqa: N818  not an error (nor caught as one by the worker): until() is met
    """until()'s condition held after a worker's progress: the worker stops there, its result never delivered."""


def tree_path(nodes: tuple[K.TreeNode, ...], nid: str) -> list[K.TreeNode] | None:
    """The nodes from a top node down to `nid`, or None."""
    for n in nodes:
        if n.id == nid:
            return [n]
        if (below := tree_path(n.children, nid)) is not None:
            return [n, *below]
    return None
