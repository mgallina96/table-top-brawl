"""The presenter, the context its host gives it, and the program a host runs.

A `Presenter` is one screen: plain mutable state, `BINDINGS` and `PANELS` as data, `view()` returning the component
tree from that state, `handle(event)` for every key, component event, timer and finished worker. The host draws the
view, sends events, and redraws from `view()` after each one. The presenter keeps the interactive components' state
itself (`highlighted`, `selected`, `values`, `focused`): the base `handle()` records what a component reports before
the presenter's hook (`on_highlighted()`, ...) runs, and the view reads it back.

A presenter acts on the world only through its `Context` (`self.ctx`, given by the host when the screen is pushed):
push a screen, pop its own with a result, exit, notify, the message line, timers, workers, the keys screen. A
`Program` is what a host runs: the title, the app-level bindings (`quit`, `keys`) and the first presenter.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar, Protocol

from rich.text import Text

from fights.present import events as EV
from fights.present import focus as FO
from fights.present import keys as KY
from fights.present import kit as K

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Sequence
    from pathlib import Path

    from fights.present.events import Event
    from fights.present.map.state import MapState

MAP_TIMER = "map:"  # a map's timer is named "map:<id>:<kind>" (its Timer event goes to the map's MapState)

INFO, WARNING, ERROR = "information", "warning", "error"  # a notification's severity, as Textual names them


class Context(Protocol):
    """What a host lets a presenter do (each presenter is given its own)."""

    def push(self, presenter: Presenter, on_result: Callable[[object], None] | str | None = None) -> None:
        """Push `presenter`'s screen over this one; its pop's value goes to `on_result` (a str: a Result event)."""

    def pop(self, value: object = None) -> None:
        """Close this presenter's screen, answering `value` to whoever pushed it."""

    def exit(self, value: object = None) -> None:
        """End the app, which returns `value`."""

    def notify(self, text: str, severity: str = INFO, timeout: float | None = None) -> None:
        """A toast: `text`, with `severity` (INFO, WARNING or ERROR), for `timeout` s (None: the default)."""

    def say(self, text: str) -> None:
        """Put `text` on the screen's message line."""

    def set_timer(self, seconds: float, name: str) -> None:
        """A Timer(name) event in `seconds` (a timer of the same name is replaced)."""

    def cancel(self, name: str) -> None:
        """Drop the timer `name` (none: nothing happens)."""

    def run_worker(self, fn: Callable[..., object], name: str, *, progress: bool = False) -> None:
        """Run `fn` off the screen; its result (or error) comes back as a WorkerDone(name) event.

        With `progress`, `fn` is called with a `post(value)` function: each value comes back as a
        WorkerProgress(name, value) event, in order, before the WorkerDone.
        """

    def show_keys(self) -> None:
        """The keys screen: this presenter's keys, then the program's."""

    def press(self, keys: Sequence[str]) -> None:
        """Have `keys` pressed, one after the other, once the screen this one leaves shows (KeysPresenter's Enter)."""

    def copy(self, text: str) -> None:
        """Put `text` on the clipboard (the browser's on the web host)."""

    def watch(self, paths: Iterable[str | Path], name: str) -> None:
        """Watch `paths`: a FilesChanged(name) event when one's size or modification time changed since last looked."""

    def unwatch(self, name: str) -> None:
        """Stop watching the files watched as `name`."""

    def launch(self, argv: Sequence[str]) -> bool:
        """Run the editor (`python -m fights.editor argv`) as a child: whether the screen waited for it to end."""

    def scroll_to(self, cid: str, *, top: bool = False, lines: tuple[int, int] | None = None) -> None:
        """Scroll component `cid` into view in its scroll pane (`top`: at its top; Textual's scroll_to_widget()).

        `lines`: (first, count) of its text's lines, the part brought into view (the actor's rows of a long roster).
        """


class Presenter:
    """One screen's state, keys and view; see the module's docstring."""

    BINDINGS: ClassVar[tuple[KY.Binding, ...] | list[KY.Binding]] = ()
    PANELS: ClassVar[tuple[KY.Panel, ...]] = ()
    HELP_GROUP: ClassVar[str | None] = None
    MORE_STEPS: ClassVar[frozenset[str]] = frozenset()  # the actions of its ctrl+k list that leave the list open
    MODAL: ClassVar[bool] = False  # drawn over the screen below it (a dialog)
    SIZED: ClassVar[bool] = False  # its view may hold components that report their size (the hosts look only then)

    def __init__(self) -> None:
        """No context until a host pushes it; nothing highlighted, ticked, typed or focused."""
        self.ctx: Context | None = None
        self.message = ""  # the message line (ctx.say() sets it)
        self.maps: dict[str, MapState] = {}  # each map's state, by the id of its `kit.Map`
        self._focused: str | None = None
        self.field_selected: str | None = None  # the text field whose whole text is selected (Input's select_on_focus)
        self.validated: set[str] = set()  # the fields whose validators have run (changed, or left)
        self.highlighted: dict[str, int | None] = {}
        self.selected: dict[str, list[str]] = {}
        self.values: dict[str, str] = {}
        self.cursors: dict[str, str | None] = {}  # each tree's cursor node
        self.expanded: dict[str, set[str]] = {}  # each tree's open nodes
        self.opened: dict[str, bool] = {}  # each section's (open: True) and choice's overlay (open: True)
        self.text_selected: dict[str, str] = {}  # each selectable log's text the mouse selected ("": none)
        self.size: tuple[int, int] | None = None
        self.laid_sizes: dict[str, tuple[int, int]] = {}  # each size-reporting component's content size (`Sized`)

    # ------------------------------------------------------------------ the focus and the maps

    @property
    def focused(self) -> str | None:
        """The id of the focused component (None: none)."""
        return getattr(self, "_focused", None)

    @focused.setter
    def focused(self, target: str | None) -> None:
        """Move the focus to `target`: a map left loses its cursor, a map reached puts it on its home (MapView's)."""
        old = getattr(self, "_focused", None)
        self._focused = target
        if old == target:
            return
        self.field_selected = target  # a text field focused selects its text (Textual's select_on_focus)
        if old is not None and hasattr(self, "validated"):
            self.validated.add(old)  # a field left is validated (Input's validate_on blur)
        maps = getattr(self, "maps", {})
        if old in maps:
            maps[old].blur()
        if target in maps:
            maps[target].focus()
        self.drain_maps()

    def add_map(self, cid: str, state: MapState) -> MapState:
        """Keep `state` as the state of the map `cid`: its notices as toasts, its timers on the context's clock.

        Its motion runs on one timer for the whole (`whole_motion`: the host plays the frames, or none are drawn).
        """
        state.id = cid
        state.notice = self.notify
        state.whole_motion = True

        def timer(seconds: float, kind: str) -> _MapTimer:
            name = f"{MAP_TIMER}{cid}:{kind}"
            if self.ctx is not None:
                self.ctx.set_timer(seconds, name)
            return _MapTimer(self, name)

        state.set_timer = timer
        self.maps[cid] = state
        return state

    def drain_maps(self) -> None:
        """Hand the events the maps gave to `handle()` (MapPicked, MotionDone ...), until none are left."""
        for _ in range(100):  # an event's hook may act on a map again; never forever
            events = [e for m in getattr(self, "maps", {}).values() for e in m.take()]
            if not events:
                return
            for event in events:
                self.handle(event)

    def input_seen(self) -> None:
        """A key or a mouse press: every map's motion finishes (MotionDone first) and its held callouts go.

        The hosts call it before they answer the input, as the fight screen's input_seen() does.
        """
        maps = list(getattr(self, "maps", {}).values())
        for state in maps:
            state.finish_motion()
        self.drain_maps()  # MotionDone: the presenter may hold the turn's callouts now ...
        for state in maps:
            state.clear_callouts()  # ... which the input clears, as on the fight screen
        self.drain_maps()

    def map_timer(self, name: str) -> bool:
        """A Timer event named for a map: its MapState's timer fell due (True), else False."""
        if not name.startswith(MAP_TIMER):
            return False
        cid, _, kind = name.removeprefix(MAP_TIMER).rpartition(":")
        if (state := self.maps.get(cid)) is not None:
            state.on_timer(kind)
            self.drain_maps()
        return True

    # ------------------------------------------------------------------ the host's side

    def attach(self, ctx: Context) -> None:
        """Take the context the host gives (before `mounted()`)."""
        self.ctx = ctx

    @property
    def layers(self) -> bool:
        """Whether the host's client draws a map's ground marks and fog as layers of its own (web-ground-layers).

        Its maps are then drawn with neither, and carry them as fields (fights.present.map.layers). A context that
        doesn't say (the harness's) draws them in the cells.
        """
        return bool(getattr(self.ctx, "layers", False))

    def mounted(self) -> None:
        """The screen is up: what needs the context at the start (a note on the message line, a timer)."""

    def view(self) -> K.Root:
        """The component tree, from the state."""
        raise NotImplementedError

    def handle(self, event: Event) -> bool:  # noqa: PLR0912, PLR0915  one case per kind of event
        """Answer `event`: whether it was taken (a Key with no binding of this presenter isn't)."""
        match event:
            case EV.Key(name):
                return self.press(name)
            case EV.Highlighted(target, _, index):
                self.highlighted[target] = index
                self.on_highlighted(event)
            case EV.Selected():
                self.on_selected(event)
            case EV.Toggled(target, option, on):
                ticked = self.selected.setdefault(target, [])
                if on and option not in ticked:
                    ticked.append(option)
                elif not on and option in ticked:
                    ticked.remove(option)
                self.on_toggled(event)
            case EV.Pressed():
                self.on_pressed(event)
            case EV.Changed(target, value):
                self.values[target] = value
                self.validated.add(target)
                if target == getattr(self, "field_selected", None):
                    self.field_selected = None  # typed over: the cursor at the end, nothing selected
                self.on_changed(event)
            case EV.Focused(target):
                self.focused = target
                self.field_selected = None  # a click: the cursor where it went down, nothing selected (Input's)
            case EV.Timer(name):
                if not self.map_timer(name):
                    self.on_timer(event)
            case EV.WorkerDone():
                self.on_worker_done(event)
            case EV.WorkerProgress():
                self.on_worker_progress(event)
            case EV.NodeHighlighted(target, node):
                self.cursors[target] = node
                self.on_node_highlighted(event)
            case EV.NodeSelected():
                self.on_node_selected(event)
            case EV.NodeToggled(target, node, expanded):
                self.record_toggle(target, node, expanded=expanded)
                self.on_node_toggled(event)
            case EV.Resized(cols, rows):
                self.size = (cols, rows)
            case EV.Sized(target, width, height):
                self.laid_sizes[target] = (width, height)
                self.on_sized(event)
            case EV.Result():
                self.on_result(event)
            case EV.TextSelected(target, text):
                self.text_selected[target] = text
            case EV.Submitted():
                self.on_submitted(event)
            case EV.FilesChanged():
                self.on_files_changed(event)
            case EV.Attached():
                self.on_attached(event)
            case EV.Click():
                self.on_click(event)
            case (
                EV.MapPicked()
                | EV.MapCleared()
                | EV.FighterClicked()
                | EV.ZoneMarked()
                | EV.CellHovered()
                | EV.MotionDone()
            ):
                self.on_map(event)
        return True

    # ------------------------------------------------------------------ hooks

    def on_highlighted(self, event: EV.Highlighted) -> None:
        """A list highlighted another option (already recorded in `highlighted`)."""

    def on_selected(self, event: EV.Selected) -> None:
        """A list's option was selected (Enter or a click)."""

    def on_toggled(self, event: EV.Toggled) -> None:
        """A selection list's option was ticked or unticked (already recorded in `selected`)."""

    def on_pressed(self, event: EV.Pressed) -> None:
        """A button was pressed."""

    def on_changed(self, event: EV.Changed) -> None:
        """A field's value changed (already recorded in `values`)."""

    def on_timer(self, event: EV.Timer) -> None:
        """A timer fell due."""

    def on_worker_done(self, event: EV.WorkerDone) -> None:
        """A worker finished."""

    def on_worker_progress(self, event: EV.WorkerProgress) -> None:
        """A worker run with progress posted a value."""

    def on_node_highlighted(self, event: EV.NodeHighlighted) -> None:
        """A tree's cursor moved (already recorded in `cursors`)."""

    def on_node_selected(self, event: EV.NodeSelected) -> None:
        """A tree's node was selected."""

    def on_node_toggled(self, event: EV.NodeToggled) -> None:
        """A tree's node, a section or a choice's overlay opened or closed (already recorded)."""

    def record_toggle(self, target: str, node: str, *, expanded: bool) -> None:
        """Record a NodeToggled: a tree's node in `expanded`, a section's or a choice's state in `opened`."""
        if node:
            opened = self.expanded.setdefault(target, set())
            if expanded:
                opened.add(node)
            else:
                opened.discard(node)
        else:
            self.opened[target] = expanded

    def ticked(self, cid: str) -> bool:
        """Whether tick box `cid` is ticked (its Toggled events recorded in `selected`)."""
        return cid in self.selected.get(cid, ())

    def on_result(self, event: EV.Result) -> None:
        """A pushed screen answered (pushed with a token)."""

    def on_sized(self, event: EV.Sized) -> None:
        """A size-reporting component was laid out at a new content size (already recorded in `laid_sizes`)."""

    def report_sizes(self, laid: Iterable[tuple[str, int, int]]) -> bool:
        """The hosts' side of `Sized`: (id, width, height) of each component laid out; whether one was new.

        A component that reports its size (`report_size`) and whose content size differs from the one
        last reported gets a Sized event. A host calls it after a layout and lays out again when it says True, at
        most twice for one event.
        """
        wanted = self.size_ids()
        news = [(cid, w, h) for cid, w, h in laid if cid in wanted and self.laid_sizes.get(cid) != (w, h)]
        for cid, w, h in news:
            self.handle(EV.Sized(cid, w, h))
        return bool(news)

    def size_ids(self) -> set[str]:
        """The ids of the view's components that report their size (a host lays out for them only; kept per view)."""
        root = self.view()
        kept = self.__dict__.get("_size_ids")
        if kept is None or kept[0] is not root:
            kept = self.__dict__["_size_ids"] = (
                root,
                {c.id for c in K.walk(root) if c.id is not None and K.reports_size(c)},
            )
        return kept[1]

    def scroll_to(self, cid: str, *, top: bool = False, lines: tuple[int, int] | None = None) -> None:
        """Scroll component `cid` into view in its scroll pane (`top`: at the pane's top), through the context.

        `lines`: (first, count) of its text's lines, only those brought into view (the nearest way).
        """
        if self.ctx is not None and hasattr(self.ctx, "scroll_to"):
            if lines is None:
                self.ctx.scroll_to(cid, top=top)
            else:
                self.ctx.scroll_to(cid, top=top, lines=lines)

    def on_click(self, event: EV.Click) -> None:
        """A click on a component the host has no behaviour for (a map's cell)."""

    def on_map(self, event: EV.MapEvent) -> None:
        """A map's event (MapPicked, MapCleared, FighterClicked, ZoneMarked, CellHovered, MotionDone)."""

    def on_submitted(self, event: EV.Submitted) -> None:
        """Enter in a text field: by default the presenter's own binding on `enter`, as before `Submitted` existed."""
        del event
        self.press("enter")

    def on_files_changed(self, event: EV.FilesChanged) -> None:
        """Files watched (`ctx.watch()`) changed."""

    def on_attached(self, event: EV.Attached) -> None:
        """The web host: the session's last tab went, or one came back."""

    def more_value(self, action: str) -> str:  # noqa: ARG002  a presenter with a ctrl+k list reads it
        """What the setting that `action` changes is now, as the ctrl+k list says it ("": nothing to say)."""
        return ""

    def keeps_switch(self, key: str) -> bool:  # noqa: ARG002  the fight screen reads it
        """Whether `key`, one the page answers (kit.Panes' `switches`), is the presenter's while the focus is here."""
        return False

    def binding_live(self, action: str) -> bool:  # noqa: ARG002  a presenter with LiveBindings reads it
        """Whether the binding of `action` is live now (KY.LiveBindings reads it; Textual's check_action())."""
        return True

    # ------------------------------------------------------------------ keys and focus

    def press(self, key: str) -> bool:
        """Run this presenter's binding on `key`; False when it has none, or its action stepped aside (KY.Skip)."""
        binding = KY.binding_for(self.BINDINGS, key)
        if binding is None:
            return False
        try:
            self.run_action(binding.action)
        except KY.Skip:
            return False
        return True

    def map_action(self, cid: str, action: str) -> None:
        """An owner binding of map `cid`: its MapState's action (`map.<action>`), else the presenter's."""
        if action.startswith(KY.MAP_ACTION):
            if (state := self.maps.get(cid)) is not None:
                state.act(action.removeprefix(KY.MAP_ACTION))
                self.drain_maps()
            return
        self.run_action(action)

    def key_seen(self, key: str) -> None:
        """A key reached the screen, before it is routed (a binding or not): the bracket's pause while armed."""

    def run_action(self, action: str) -> None:
        """Run `action` (`name(args)`): this presenter's `action_<name>`; a `map.<action>` is the browser's."""
        if action.startswith(KY.MAP_ACTION):
            return
        name, args = KY.parse_action(action)
        getattr(self, f"action_{name}")(*args)

    def focused_component(self) -> K.Component | None:
        """The component with the focus, or None."""
        return K.find(self.view(), self.focused) if self.focused else None

    def move_focus(self, direction: int) -> None:
        """Tab (1) or shift+Tab (-1): the next focusable component in view order."""
        self.focused = FO.step(self.view(), self.focused, direction)

    def leave_field(self) -> None:
        """Esc in a text field: the focus to the pane that holds it (none: it stays)."""
        if self.focused and (pane := FO.field_pane(self.view(), self.focused)) is not None:
            self.focused = pane

    def action_more(self) -> None:
        """ctrl+k: the list of the settings with no key of their own (MorePresenter)."""
        if self.ctx is not None:
            self.ctx.push(MorePresenter(self))

    def action_focus_next(self) -> None:
        """The next focusable component."""
        self.move_focus(1)

    def action_focus_previous(self) -> None:
        """The previous focusable component."""
        self.move_focus(-1)

    def action_focus_panel(self, pid: str) -> None:
        """A panel key: focus panel `pid`, or say that it isn't shown."""
        target = FO.panel_target(self.view(), pid)
        if target is not None:
            self.focused = target
            return
        panel = next((p for p in self.PANELS if p.id == pid), KY.Panel(pid, pid, ""))
        self.notify(KY.hidden_message(panel), WARNING)

    # ------------------------------------------------------------------ the context, shortened

    def say(self, text: str) -> None:
        """The message line."""
        if self.ctx is None:
            self.message = text
        else:
            self.ctx.say(text)

    def notify(self, text: str, severity: str = INFO, timeout: float | None = None) -> None:
        """A toast (`timeout`: its seconds on screen; None: the host's default)."""
        if self.ctx is not None:
            if timeout is None:
                self.ctx.notify(text, severity)
            else:
                self.ctx.notify(text, severity, timeout)


def sizes_reported(presenter: object, laid: Callable[[], Iterable[tuple[str, int, int]]]) -> bool:
    """A host's side of `Sized`: `laid()` (id, width, height) given to a presenter whose view asks for sizes.

    Whether a size was new (the host lays out again then); a presenter that isn't a `Presenter` asks for none.
    """
    ids = getattr(presenter, "size_ids", None)
    if ids is None or not getattr(presenter, "SIZED", False) or not ids():
        return False
    return presenter.report_sizes(laid())  # type: ignore[attr-defined]


class _MapTimer:
    """A map's timer on a presenter's context: `stop()` cancels it."""

    def __init__(self, presenter: Presenter, name: str) -> None:
        """The timer `name` of `presenter`."""
        self.presenter, self.name = presenter, name

    def stop(self) -> None:
        """Cancel it."""
        if self.presenter.ctx is not None:
            self.presenter.ctx.cancel(self.name)


class Program:
    """What a host runs: its title and sub-title, the app-level keys and their group, and the first presenter.

    The app-level actions are the hosts' own: `quit` (exit with None) and `keys` (the keys screen).
    """

    TITLE: ClassVar[str] = ""
    SUB_TITLE: ClassVar[str] = ""
    HELP_GROUP: ClassVar[str | None] = None
    BINDINGS: ClassVar[tuple[KY.Binding, ...]] = (
        KY.Binding("ctrl+q", "quit", "Quit", priority=True),
        KY.Binding("question_mark", "keys", "Keys"),
    )

    def first(self) -> Presenter:
        """The presenter the app opens on."""
        raise NotImplementedError

    def next(self, value: object) -> Presenter | None:  # noqa: ARG002  a program that goes on reads it
        """What follows once the program's screens ended with `value` (a host asks on every exit); None: the end.

        A program that goes on (the web's play loop: the menu, its fight, the menu again) answers its next screen.
        """
        return None


KEYS_HINT = "Keys: type to filter, Enter does what the row does, Esc or ? closes"
KEYS_BOX = {
    "width": "100",
    "max-width": "90%",
    "height": "85%",
    "border": "round $primary",
    "background": "$surface",
    "padding": "0 1",
}


class KeysPresenter(Presenter):
    """The keys screen: the groups' rows, filtered by what is typed; Enter does what the highlighted one's key does.

    It closes first, then the host has the row's keys pressed (`ctx.press()`), so there is one path to a command, its
    key's. Esc, or `?` with nothing typed, closes it and changes nothing.
    """

    MODAL = True
    BINDINGS = (
        KY.Binding("escape", "close", "Close"),
        KY.Binding("question_mark", "close", "Close"),
        KY.Binding("up", "move(-1)", "Previous key", show=False),
        KY.Binding("down", "move(1)", "Next key", show=False),
        KY.Binding("enter", "run", "Do it", show=False),
    )
    FIELD, LIST = "keysfilter", "keyslist"

    def __init__(self, groups: list[tuple[str, list[KY.KeyRow]]]) -> None:
        """The keys screen of `groups` (keys.key_groups())."""
        super().__init__()
        self.groups = groups
        self.values[self.FIELD] = ""
        self.lines: list[tuple[str, KY.KeyRow | None]] = []  # the list's: a group's name, or a row of it
        self.fill("")
        self.focused = self.FIELD

    @staticmethod
    def found(row: KY.KeyRow, text: str) -> bool:
        """Whether `row` is about `text`: in its words (any case), or in its keys as shown."""
        return text.lower() in (row.words or row.description).lower() or text in row.keys

    def fill(self, text: str) -> None:
        """The rows about `text`, under their groups; the first highlighted, or the one whose key is `text`."""
        text = text.strip()
        self.lines = []
        for name, rows in self.groups:
            shown = [r for r in rows if (self.found(r, text) if r.press else not text)]
            if shown:
                self.lines += [(name, None), *((name, r) for r in shown)]
        able = self.able()
        exact = [i for i in able if text and text in self.lines[i][1].keys.split(" ")]  # type: ignore[union-attr]
        self.highlighted[self.LIST] = next(iter([*exact, *able]), None)

    def able(self) -> list[int]:
        """The lines that do something."""
        return [i for i, (_, row) in enumerate(self.lines) if row is not None and row.press]

    def view(self) -> K.Root:
        """The hint, the filter and the list: each group's name over its rows."""
        width = max((len(r.keys) for _, rows in self.groups for r in rows), default=0)
        options = []
        for i, (name, row) in enumerate(self.lines):
            if row is None:
                label = Text(name, "bold underline")
            elif row.press:
                label = Text.assemble((f"  {row.keys:<{width}}  ", "bold"), row.description)
            else:
                label = Text(f"  {row.description}", "dim italic")
            options.append(K.Option(f"key{i}", label, disabled=row is None or not row.press))
        return K.Root(
            K.Column(
                K.Static(KEYS_HINT, id="keyshint", style={"color": "$text-muted"}),
                K.Input(id=self.FIELD, value=self.values[self.FIELD], placeholder="undo, zoom, ^k"),
                K.OptionList(
                    id=self.LIST,
                    options=tuple(options),
                    highlighted=self.highlighted.get(self.LIST),
                    style={"height": "1fr"},
                ),
                id="keysbox",
                style=KEYS_BOX,
            ),
            style={"align": "center middle"},
        )

    def on_changed(self, event: EV.Changed) -> None:
        """The filter changed: the rows follow it (`?` alone closes)."""
        if event.target != self.FIELD:
            return
        if event.value == "?":
            self.action_close()
            return
        self.fill(event.value)

    def action_move(self, step: int) -> None:
        """`up` and `down`, in the filter too: the next row that does something."""
        able, at = self.able(), self.highlighted.get(self.LIST)
        if able and at is not None:
            self.highlighted[self.LIST] = able[max(0, min(len(able) - 1, able.index(at) + step))]

    def action_run(self) -> None:
        """Enter: closed, then the highlighted row's first key pressed."""
        at = self.highlighted.get(self.LIST)
        row = self.lines[at][1] if at is not None else None
        if row is None or self.ctx is None:
            return
        self.ctx.pop()
        self.ctx.press(row.press)

    def on_selected(self, event: EV.Selected) -> None:
        """Enter in the list, or a click on a row."""
        if event.target == self.LIST:
            self.highlighted[self.LIST] = event.index
            self.action_run()

    def leave_field(self) -> None:
        """Esc in the filter: closed (the field is all there is to leave)."""
        self.action_close()

    def action_close(self) -> None:
        """Close it."""
        if self.ctx is not None:
            self.ctx.pop()


MORE_HINT = "Esc closes"
NOW_STYLE = "#fea62b"  # what a setting is now: the theme's $accent


class MorePresenter(Presenter):
    """The ctrl+k list of `owner`'s screen: its bindings on `ctrl+k <key>`, each with what it is now.

    A key runs its action on the owner and closes the list, but for the owner's MORE_STEPS, which leave it open; Esc or
    ctrl+k closes it, any other key does nothing.
    """

    MODAL = True
    HELP_GROUP = "More"

    def __init__(self, owner: Presenter) -> None:
        """The list over `owner`, from its live bindings."""
        super().__init__()
        self.owner = owner
        self.rows = KY.more_bindings(owner.BINDINGS)
        self.BINDINGS = (
            KY.Binding("escape", "close", "Close"),
            KY.Binding(KY.MORE, "close", "Close"),
            *(KY.Binding(b.key, f"pick({i})", b.description) for i, b in enumerate(self.rows)),
        )

    def view(self) -> K.Root:
        """A line for each setting: its key, what it does, what it is now."""
        width = max((len(b.description) for b in self.rows), default=0)
        lines = []
        for i, b in enumerate(self.rows):
            now = self.owner.more_value(KY.parse_action(b.action)[0])
            text = Text.assemble((f" {KY.key_display(b)}  ", "bold"), f"{b.description:<{width}}  ", (now, NOW_STYLE))
            lines.append(K.Static(text, id=f"more{i}", clickable=True, style={"width": "auto"}))
        return K.Root(
            K.Pane(
                title="More",
                subtitle=MORE_HINT,
                body=tuple(lines),
                id="morebox",
                classes="",
                style={
                    "width": "auto",
                    "height": "auto",
                    "border": "round $primary",
                    "background": "$surface",
                    "padding": "0 1",
                },
            ),
            style={"align": "center middle"},
        )

    def on_click(self, event: EV.Click) -> None:
        """A click on a line: as its key."""
        if event.target.startswith("more") and event.target[4:].isdecimal():
            self.action_pick(int(event.target[4:]))

    def action_pick(self, at: int) -> None:
        """The setting on line `at` changed."""
        action = self.rows[at].action
        if KY.parse_action(action)[0] not in self.owner.MORE_STEPS and self.ctx is not None:
            self.ctx.pop()
        self.owner.run_action(action)

    def action_close(self) -> None:
        """Close it."""
        if self.ctx is not None:
            self.ctx.pop()
