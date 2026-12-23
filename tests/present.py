"""The presenter harness: a presenter (or a whole Program) run with no browser, for tests.

    h = Harness(StartMenu(...), size=(160, 45))   # or Harness(SomePresenter())
    h.press("n", "down", "enter")                  # keys go where the router sends them (fights.present.keys.route)
    h.click("home-resume")                         # a click on a component (option=...: on one of its options)
    h.click_node("tree", "group:map")              # a click on a tree's node (h.click_tab: on a tab)
    h.map_mouse("map", "down", 9, 3)               # the mouse on a map's cell, as the browser found it
    h.report("scn-body", 140, 30)                  # a component's size as a browser reports it (Sized, a page)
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
reads. A focused map's view keys are the browser's (web/client/src/view.ts): `press()` stands in for what of them the
host hears, the cursor's new cell and the level shown; a pan, a zoom, a fit do nothing. So are the fight screen's
switches (screen.ts): switch() tells what the page would, where the focus went and what is on the whole screen. A test on the harness starts no app and carries no `tui_*` marker. Nothing is laid out: a component's size is
what a test reports (`report()`, as a browser's would come), and a list's page (`pageup` / `pagedown`) its reported
height, else BH.DEFAULT_PAGE.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from fights.present import behave as BH
from fights.present import events as EV
from fights.present import keys as KY
from fights.present import kit as K
from fights.present import map as MD
from fights.present.presenter import INFO, KeysPresenter, Presenter, Program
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

    def press(self, keys) -> None:
        self.h.press(*keys)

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

    def scroll_to(self, cid, *, top=False, lines=None) -> None:
        self.h.scroll_to(self.presenter, cid, top=top, lines=lines)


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
    watch: object = None  # until()'s condition, tried after each progress a worker posts (what a screen would show)
    watched: object = None  # its first true value seen there
    return_value: object = None
    pages: dict = field(default_factory=dict)  # each component's reported height (a list's page), by id
    clipboard: list[str] = field(default_factory=list)  # every text copied (ctx.copy()), the latest last
    watches: dict = field(default_factory=dict)  # id(presenter) -> (presenter, Watches)
    worker_gens: dict = field(default_factory=dict)  # (id(presenter), name) -> the latest worker's generation
    jumped: dict = field(default_factory=dict)  # a map's id -> (its actor's cell, the last cell `[` or `]` went to)
    launched: list[list[str]] = field(default_factory=list)  # each ctx.launch()'s argv
    launcher: object = lambda _argv: True  # what answers ctx.launch() (the screen waited: True)
    scrolled: list = field(default_factory=list)  # each ctx.scroll_to() of the presenter on top: (id, top)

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

    def page(self) -> int:
        """The focused list's page in lines: its reported height (BH.DEFAULT_PAGE when none was reported)."""
        comp = self.presenter.focused_component()
        cid = comp.body[0].id if isinstance(comp, K.Pane) and comp.is_list else (comp.id if comp else None)
        return max(1, self.pages.get(cid or "", BH.DEFAULT_PAGE))

    def report(self, cid: str, width: int, height: int) -> None:
        """Component `cid`'s content size in cells as a browser reports it: Sized to the presenter (when it asks for
        it), and the page of a list, tree or log."""
        self.pages[cid] = height
        if getattr(self.presenter, "SIZED", False):
            self.presenter.report_sizes([(cid, width, height)])
        self.look()

    def press(self, *keys: str) -> None:
        """Press `keys` one after the other (an exited app takes no more); a map's motion finishes first."""
        for key in keys:
            if self.exited:
                raise AssertionError(f"the app has exited: {key!r} pressed after")
            if self.view_key(key) or self.switch(key):
                self.look()
                continue
            self.presenter.input_seen()
            if self.scroll_log(key):
                continue
            outcome = KY.route(self.presenter, self.program.BINDINGS, key, self.page())
            if outcome == "quit":
                self.end(None)
            elif outcome == "keys":
                if not isinstance(self.presenter, KeysPresenter):
                    self.show_keys()
            self.look()

    def scroll_to(
        self, presenter: Presenter, cid: str, *, top: bool = False, lines: tuple[int, int] | None = None
    ) -> None:
        """ctx.scroll_to(): recorded (`scrolled`: (id, top), with `lines` a third), as the web host sends it."""
        if presenter is self.presenter:
            self.scrolled.append((cid, top) if lines is None else (cid, top, tuple(lines)))

    def look(self) -> list[str]:
        """The watched files looked at: a FilesChanged to each presenter on the stack whose files changed."""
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

    def view_key(self, key: str) -> bool:
        """`key` answered by the focused map's browser (its `view_keys`), or by any map (its `free_keys`); whether it was."""
        focused = self.presenter.focused_component()
        maps = [c for c in K.walk(self.view()) if isinstance(c, K.Map)]
        free = next((m for m in maps if key in (m.free_keys or {})), None)
        if isinstance(focused, K.Map) and key in (focused.view_keys or {}):
            on, action = focused, focused.view_keys[key]
        elif isinstance(focused, (K.Input, K.CodeEditor)) or free is None:
            return False
        elif self.presenter.maps.get(free.id) is None:
            return True
        else:
            on, action = free, free.free_keys[key]
        name, args = KY.parse_action(action)
        state = self.presenter.maps[on.id]
        if name == "step":
            self.presenter.input_seen()
            if (cell := self.next_shaded(state, *(int(a) for a in args))) is not None and state.cursor_told(cell):
                state.redraw()
        elif name in {"recentre", "jump"}:
            cells = state.fighters or [None]
            was, at = self.jumped.get(state.id, (None, None))  # as view.ts: on from the last jumped to, one actor's
            at = state.actor if name == "recentre" or was != state.actor else at
            here = cells.index(at) if at in cells else -1
            to = (at or state.cursor) if name == "recentre" else cells[(here + int(args[0])) % len(cells)]
            self.jumped[state.id] = (state.actor, to)
            if to is not None:
                state.show_level(state.level_of(to))
                state.redraw()
        elif name == "level" and state.level is not None:
            order = MD.level_order(state.grid)
            if (at := order.index(state.level) + int(args[0])) in range(len(order)):
                state.show_level(order[at])
                state.redraw()
        self.presenter.drain_maps()
        return True

    def switch(self, key: str) -> bool:
        """`key` answered by the fight screen's browser (page_says()), the presenter told; whether it was."""
        said = page_says(self.presenter, self.view(), key)
        if said is not None:
            self.told(*said[1:])
        return said is not None and said[0]

    def told(self, focus: str, whole: str = "", hidden: Sequence[str] = ()) -> None:
        """The page's `focus` message: where the focus went, the role of the maximised pane, the panes hidden."""
        self.presenter.screen_told(whole, list(hidden))
        if focus != self.presenter.focused and K.find(self.view(), focus) is not None:
            self.presenter.handle(EV.Focused(focus))

    @staticmethod
    def next_shaded(state, dx: int, dy: int) -> tuple[int, int] | None:
        """The next shaded cell from the map's cursor that way on the level shown (None: none)."""
        if state.cursor is None:
            return None
        (x, y), (xs, ys) = state.cursor, state.shown.spans()
        while (x := x + dx) in xs and (y := y + dy) in ys:
            if (x, y) in state.shade:
                return x, y
        return None

    def scroll_log(self, key: str) -> bool:
        """A focused log's scroll key (RichLog's own bindings): the client scrolls it; whether `key` was one."""
        focused = self.presenter.focused_component()
        return isinstance(focused, K.Log) and key in BH.LOG_SCROLL_KEYS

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

    def click_node(self, cid: str, node: str, *, arrow: bool = False) -> None:
        """A click on tree `cid`'s node `node` (on its arrow: it opens or closes), as the web client sends it."""
        self.click(cid, (">" if arrow else "") + node)

    def click_tab(self, cid: str, tab: str) -> None:
        """A click on tab `tab` of tab set `cid`."""
        self.click(cid, tab)

    # ------------------------------------------------------------------ the mouse on a map

    def map_mouse(self, cid: str, action: str, x: int = 0, y: int = 0, **_mods: bool) -> None:
        """The mouse on map `cid`'s cell (x, y), as the web host answers it.

        `down` ends a running motion and focuses the map first; `up` on the map the press went down on is its click
        too; `move` leaves every other map's hovered cell; `leave` clears it.
        """
        state = self.presenter.maps[cid]
        at = None if action == "leave" else (x, y)
        events = []
        if action == "down":
            self.presenter.input_seen()
            self.pressed = cid
            comp = self.find(cid)
            if comp is not None and comp.focusable:
                self.presenter.handle(EV.Focused(cid))
        if action in {"move", "leave"}:
            for other, s in self.presenter.maps.items():
                if (other != cid or action == "leave") and s.hover is not None:
                    for event in BH.map_mouse(s, "leave", None):
                        self.presenter.handle(event)
        if action != "leave":
            events = BH.map_mouse(state, action, at)
        if action == "up":
            if getattr(self, "pressed", None) == cid:
                events += BH.map_mouse(state, "click", at)
            self.pressed = None
        for event in events:
            self.presenter.handle(event)
        self.look()

    def map_click(self, cid: str, cell: tuple[int, int], **mods: bool) -> None:
        """A press and release on map `cid`'s cell `cell`."""
        self.map_mouse(cid, "down", *cell, **mods)
        self.map_mouse(cid, "up", *cell, **mods)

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


def role_of(view: K.Root, panes: K.Panes, cid: str | None) -> str | None:
    """The role of the pane of the fight screen holding component `cid`, None for one elsewhere (screen.ts's holds())."""
    up, node = K.parents(view), K.by_id(view).get(cid or "")
    while node is not None and up.get(id(node)) is not panes:
        node = up.get(id(node))
    return None if node is None else panes.roles.get(node.id)


def page_says(p: Presenter, view: K.Root, key: str) -> tuple[bool, str, str, list[str]] | None:
    """What the fight screen's browser tells the presenter of `key` (kit.Panes; web/client/src/screen.ts): whether the
    key ends there, the focus, the role of the maximised pane, the panes hidden. None: nothing.

    Only what the presenter hears of. The sides, the 3D view and `hide_log` are the page's own (its tests:
    web/client/test/screen.test.ts).
    """
    panes = next((c for c in K.walk(view) if isinstance(c, K.Panes)), None)
    if panes is None or isinstance(p.focused_component(), (K.Input, K.CodeEditor)) or not hasattr(p, "screen_told"):
        return None
    at, whole = role_of(view, panes, p.focused), role_of(view, panes, p.whole) or ""
    hidden = {role for cid, role in panes.roles.items() if cid in p.unseen} if not whole else set()

    def said(focus: str, full: str, off: set[str]) -> tuple[bool, str, str, list[str]]:
        return True, focus, full, sorted(cid for cid, role in panes.roles.items() if role in off)

    if key in panes.acts:  # the panes back, then the key
        return (False, p.focused if at in {"turn", "map", None} else "actions", "", []) if whole else None
    if key == "escape" and whole not in {"", "map"} and at is not None:
        return said("actions", "", set())
    if key not in panes.switches or p.keeps_switch(key):
        return None
    name, args = KY.parse_action(panes.switches[key])
    if name == "focus_pane":
        to = role_of(view, panes, args[0])
        return said(args[0], whole if whole == to else "", hidden - {to})
    if name == "maximise" and at is not None:
        return said(p.focused, "" if whole == at else at, hidden)
    if name == "hide_panel" and at not in {None, "turn"}:
        return said("actions", "", hidden | {at})
    return said(p.focused, whole, hidden)


def tree_path(nodes: tuple[K.TreeNode, ...], nid: str) -> list[K.TreeNode] | None:
    """The nodes from a top node down to `nid`, or None."""
    for n in nodes:
        if n.id == nid:
            return [n]
        if (below := tree_path(n.children, nid)) is not None:
            return [n, *below]
    return None
