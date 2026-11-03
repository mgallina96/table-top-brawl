"""The presenter harness: a presenter (or a whole Program) run with no Textual app, for tests.

    h = Harness(StartMenu(...), size=(160, 45))   # or Harness(SomePresenter())
    h.press("n", "down", "enter")                  # keys go where Textual would send them (fights.present.keys.route)
    h.click("home-resume")                         # a click on a component (option=...: on one of its options)
    h.find("menu").highlighted                     # the view, a component by id
    h.message, h.notifications, h.presenter        # the message line, the toasts, the presenter on top
    h.advance(1.5)                                 # the clock: timers fall due only here
    h.run_workers()                                # workers run only here, their results as events
    h.exited, h.return_value                       # what the app ended with

The screen stack is a list: a push attaches the new presenter and calls its `mounted()`, a pop hands its value to the
callback the push gave. `quit` (ctrl+q) exits with None, `keys` (`?`) pushes a KeysPresenter whose `groups` a test
reads. A test on the harness starts no app and carries no `tui_*` marker. A list's page (`pageup` / `pagedown`) is
the size's rows less the header, footer, message line and the pane's border, until `web-shell` brings a layout engine.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from fights.present import behave as BH
from fights.present import events as EV
from fights.present import keys as KY
from fights.present import kit as K
from fights.present.presenter import INFO, KeysPresenter, Presenter, Program

CHROME = 5  # the rows a full screen's list doesn't get: header, footer, message line, the pane's two border lines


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


class HarnessContext:
    """The context the harness gives one presenter."""

    def __init__(self, harness: Harness, presenter: Presenter) -> None:
        self.h, self.presenter = harness, presenter

    def push(self, presenter, on_result=None) -> None:
        self.h.push(presenter, on_result, self.presenter)

    def pop(self, value=None) -> None:
        self.h.pop(self.presenter, value)

    def exit(self, value=None) -> None:
        self.h.exited, self.h.return_value = True, value

    def notify(self, text, severity=INFO) -> None:
        self.h.notifications.append((text, severity))

    def say(self, text) -> None:
        self.presenter.message = text

    def set_timer(self, seconds, name) -> None:
        self.cancel(name)
        self.h.timers.append(_Timer(name, self.h.now + seconds, self.presenter))

    def cancel(self, name) -> None:
        self.h.timers = [t for t in self.h.timers if not (t.name == name and t.owner is self.presenter)]

    def run_worker(self, fn, name) -> None:
        self.h.workers.append(_Worker(name, fn, self.presenter))

    def show_keys(self) -> None:
        self.h.show_keys()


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
    timers: list[_Timer] = field(default_factory=list)
    workers: list[_Worker] = field(default_factory=list)
    now: float = 0.0
    exited: bool = False
    return_value: object = None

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

    def show_keys(self) -> None:
        groups = KY.key_groups(self.presenter, self.program.HELP_GROUP, self.program.BINDINGS)
        self.push(KeysPresenter(groups), None, self.presenter)

    # ------------------------------------------------------------------ input

    def page(self) -> int:
        """A list's page in lines at this size."""
        return max(1, self.size[1] - CHROME)

    def press(self, *keys: str) -> None:
        """Press `keys` one after the other (an exited app takes no more)."""
        for key in keys:
            if self.exited:
                raise AssertionError(f"the app has exited: {key!r} pressed after")
            outcome = KY.route(self.presenter, self.program.BINDINGS, key, self.page())
            if outcome == "quit":
                self.exited, self.return_value = True, None
            elif outcome == "keys":
                if not isinstance(self.presenter, KeysPresenter):
                    self.show_keys()

    def click(self, target: str, option: str | None = None) -> None:
        """A click on component `target` (on its option `option`): the focus moves there, then its events."""
        comp = self.find(target)
        if comp is None:
            raise AssertionError(f"no component {target!r} in the view")
        if comp.focusable:
            self.presenter.handle(EV.Focused(target))
        events = BH.click(comp, option)
        if not events and not isinstance(comp, (K.Button, K.OptionList)):
            events = [EV.Click(target, option)]
        for event in events:
            self.presenter.handle(event)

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

    def title(self, cid: str) -> str | None:
        """The border title of the pane drawn as (or with id) `cid`."""
        for c in K.walk(self.view()):
            if isinstance(c, K.Pane) and (c.id == cid or (c.is_list and c.body[0].id == cid)):
                return c.border_title
        return None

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
        self.now = target

    def run_workers(self) -> int:
        """Run the workers started so far, each result (or error) a WorkerDone to its owner; how many ran."""
        ran = 0
        while self.workers:
            w = self.workers.pop(0)
            try:
                result, error = w.fn(), None
            except Exception as e:  # noqa: BLE001  a worker's error is its event
                result, error = None, e
            w.owner.handle(EV.WorkerDone(w.name, result, error))
            ran += 1
        return ran
