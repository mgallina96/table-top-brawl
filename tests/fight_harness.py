"""The fight on the presenter harness, for the fight's tests (web-fight).

The tests keep their shape: `fight_app(chars, env, seed, **FightSetup's keywords)` builds a `RecordingFight` (a
FightPresenter keeping what it logged and notified, as the old RecordingApp did) and `run_fight(app, test, size)`
puts it in a `tests/present.py` Harness at `size` and runs `await test(app, pilot)`, where `pilot` is a
`HarnessPilot`: `press()`, `settled()`, `until()` and `start()` here take it. In the harness nothing runs by itself: `settled()` runs the workers started (the AI's pick), `until()` runs
workers and then the clock, a timer at a time, until its condition holds (it fails when nothing is left to run).

The presenter is the app the tests read (`app.board`, `app.actions`, `app.order` ...). What a test read off a widget
it reads off the part or the component drawn under that id: `app.query_one("#detail").render()` is the part's text,
`app.query_one("#actions").highlighted = i` highlights as the list reports it, `app.screen` is the presenter on top
(a dialog's presenter: `app.screen.query_one("#envinput").value = "x"` types into its field), `app.focused` the
focused component's id.
"""

from __future__ import annotations

import asyncio
import contextlib
import time

from rich.text import Text

from fights.engine import fightfiles as FIGHTFILES
from fights.engine.narrator import ScriptedProvider
from fights.present import events as EV
from fights.present import kit as K
from fights.present.fight.screen import FightPresenter
from fights.present.fight.setup import FightSetup
from fights.present.presenter import Presenter, Program
from fights.web.host import key_of_char
from present import Harness

SIZE = (180, 60)  # the old tests' terminal


CURRENT: dict = {}  # the harness of the fight being run (a view reads its sizes through it)


class _Size:
    """A size: a reported one, or none (0 x 0)."""

    def __init__(self, width: int, height: int) -> None:
        self.width, self.height = width, height


def box_style(owner, cid: str) -> dict:
    """Component `cid`'s own box's style: its style over the panes' (`.pane`), a list pane's over its list's."""
    from fights.present.style import PANE_STYLE  # noqa: PLC0415

    view = owner.view()
    comp = K.find(view, cid)
    style = dict(getattr(comp, "style", {}) or {})
    if isinstance(comp, K.Pane) and K.PANE_CLASS in comp.classes.split():
        style = PANE_STYLE | style
    for c in K.walk(view):
        if isinstance(c, K.Pane) and c.is_list and c.body[0] is comp and K.PANE_CLASS in c.classes.split():
            style = PANE_STYLE | style
    return style


def styled_size(owner, comp: K.Component) -> tuple[int, int] | None:
    """The cells a component's own style gives it (the fight screen's panes carry fight_layout()'s sizes).

    Not a layout, the arithmetic of explicit sizes only: a size in cells is taken as it is; a fraction (or none)
    across a row or a column is the container's content; a fraction along a row or a column shares what the
    siblings' sizes in cells leave (a docked header or footer a line each); the screen is the presenter's size;
    anything else is unknown (None).
    """
    view = owner.view()
    up = K.parents(view)
    comp = K.find(view, comp.id) if comp.id else comp  # the component of this view (each view() is new)
    if comp is None:
        return None

    def own(c: K.Component, name: str) -> str:
        if isinstance(c, (K.Header, K.Footer)) and name == "height":
            return "1"
        return (box_style(owner, c.id) if c.id else c.style).get(name, "")

    def axis(c: K.Component, name: str, depth: int = 0) -> int | None:  # noqa: PLR0911  one answer per case
        if depth > 12:  # noqa: PLR2004  a deep enough tree
            return None
        value = own(c, name)
        if value.isdigit():
            return int(value)
        parent = up.get(id(c))
        if parent is None:
            size = getattr(owner, "size", None)
            return None if size is None or not isinstance(c, K.Root) else size[0 if name == "width" else 1]
        if value and not value.endswith("fr"):
            return None
        whole = axis(parent, name, depth + 1)
        if whole is None:
            return None
        el, et, er, eb = edges(owner, parent.id) if parent.id else (0, 0, 0, 0)
        inner = whole - (et + eb if name == "height" else el + er)
        along = (name == "width") == isinstance(parent, K.Row)
        if not along:
            return inner
        shown = [s for s in parent.children if s.shown]
        fixed = sum(int(own(s, name)) for s in shown if own(s, name).isdigit())
        shares = [float(own(s, name)[:-2] or 1) if own(s, name).endswith("fr") or not own(s, name) else 0 for s in shown]
        mine = float(value[:-2] or 1) if value else 1
        return int((inner - fixed) * mine / (sum(shares) or 1))

    w, h = axis(comp, "width"), axis(comp, "height")
    return None if w is None or h is None else (w, h)


def gutter(owner, cid: str) -> tuple[int, int]:
    """The cells before component `cid`'s content (its border and its padding, left and top), from its style alone.

    No layout: one box's own style (box_style()), what a test's offset from the component's corner needs.
    """
    left, top, _, _ = edges(owner, cid)
    return left, top


def edges(owner, cid: str) -> tuple[int, int, int, int]:
    """The cells a component's border and padding take on its left, top, right and bottom, from its style alone."""
    style = box_style(owner, cid)
    on = {e: False for e in ("top", "right", "bottom", "left")}
    for key, value in style.items():
        if key == "border" or key.removeprefix("border-") in on:
            kind = value.split()[0] if value.split() else "none"
            for e in on if key == "border" else (key.removeprefix("border-"),):
                on[e] = kind not in {"none", "hidden"}
    pad = [int(v) for v in style.get("padding", "0").split()]
    t, r, b, l = (pad * 4)[:4] if len(pad) == 1 else (pad * 2 if len(pad) == 2 else pad)[:4]  # noqa: E741, PLR2004
    return l + on["left"], t + on["top"], r + on["right"], b + on["bottom"]


class Opt:
    """An option as Textual's OptionList gives it: `id` and `prompt`."""

    def __init__(self, option: K.Option) -> None:
        self.id, self.prompt, self.disabled = option.id, option.label, option.disabled


class View:
    """A part or a drawn component under a widget's interface (the attributes the tests read and set)."""

    def __init__(self, owner, cid: str) -> None:
        object.__setattr__(self, "_owner", owner)
        object.__setattr__(self, "_cid", cid)

    # ------------------------------------------------------------------ where it comes from
    def _part(self):
        parts = getattr(self._owner, "parts", None) or {}
        return parts.get(self._cid)

    def _comp(self):
        return K.find(self._owner.view(), self._cid)

    def _state(self):
        return (getattr(self._owner, "maps", None) or {}).get(self._cid)

    def _thing(self):
        """The part, else the map's MapState (a dialog's map: cursor, shade, level), else the component."""
        part = self._part()
        if part is not None:
            return part
        return self._state() or self._comp()

    @property
    def border_title(self) -> str:
        """The title of the pane it is drawn in (a part's own)."""
        part = self._part()
        if part is not None:
            return part.border_title
        for c in K.walk(self._owner.view()):
            if isinstance(c, K.Pane) and (c.id == self._cid or any(b.id == self._cid for b in c.body)):
                return c.border_title
        return ""

    # ------------------------------------------------------------------ what a widget shows
    @property
    def id(self) -> str:
        return self._cid

    def render(self):
        thing = self._part() or self._comp()
        if isinstance(thing, K.Pane) and len(thing.body) == 1 and isinstance(thing.body[0], K.Static):
            thing = thing.body[0]  # a bordered text drawn as a pane around it (the world screen's info)
        if isinstance(thing, K.Checkbox):
            return Text(f"[{'x' if thing.value else ' '}] {thing.label}")
        if hasattr(thing, "render") and callable(thing.render):
            return thing.render()
        if not hasattr(thing, "text") and hasattr(thing, "component"):  # a selector's part: its drawn line
            comp = thing.component()
            return K.selector_text(comp.title, comp.key, comp.items, comp.index)
        text = getattr(thing, "text", "")
        return text if isinstance(text, Text) else Text(str(text))

    @property
    def content(self):
        return self.render()

    renderable = content

    @property
    def value(self):
        part = self._part()
        if part is not None and hasattr(part, "value"):
            return part.value
        comp = self._comp()
        if isinstance(comp, K.Checkbox):
            return comp.value
        if isinstance(comp, K.Select):
            return comp.value
        return getattr(comp, "value", None)

    @value.setter
    def value(self, value) -> None:
        comp = self._comp()
        if isinstance(comp, K.Checkbox):
            if comp.value != value:
                self._owner.handle(EV.Toggled(self._cid, self._cid, on=bool(value)))
        elif isinstance(comp, K.Select):
            if comp.value != value:
                self._owner.handle(EV.Changed(self._cid, value))
        elif getattr(comp, "value", None) != value:
            self._owner.handle(EV.Changed(self._cid, value))

    # ------------------------------------------------------------------ a list
    def _options(self) -> list:
        part = self._part()
        if part is not None and hasattr(part, "options"):
            return list(part.options)
        comp = self._comp()
        return list(getattr(comp, "options", ()))

    @property
    def option_count(self) -> int:
        return len(self._options())

    def get_option_at_index(self, i: int) -> Opt:
        return Opt(self._options()[i])

    def get_option(self, oid: str) -> Opt:
        return next(Opt(o) for o in self._options() if o.id == oid)

    def get_option_index(self, oid: str) -> int:
        ids = [o.id for o in self._options()]
        return ids.index(oid)

    @property
    def options(self) -> list:
        return [Opt(o) for o in self._options()]

    @property
    def highlighted(self):
        part = self._part()
        if part is not None and hasattr(part, "highlighted"):
            return part.highlighted
        return self._owner.highlighted.get(self._cid, getattr(self._comp(), "highlighted", None))

    @highlighted.setter
    def highlighted(self, index) -> None:
        opts = self._options()
        if index is None or not 0 <= index < len(opts):
            return
        # always reported: the TUI's list reported the highlight its rebuild set, which the presenter takes as the user's
        self._owner.handle(EV.Highlighted(self._cid, opts[index].id, index))

    # ------------------------------------------------------------------ its size (none is laid out: what was reported)
    def _reported(self):
        size = getattr(self._owner, "laid_sizes", {}).get(self._cid)
        return _Size(*size) if size is not None else None

    def _styled(self):
        """The size its style gives it in cells (the presenters give their panes fight_layout()'s), or None."""
        comp = self._comp()
        if comp is None:
            return None
        got = styled_size(self._owner, comp)
        return _Size(*got) if got is not None else None

    @property
    def outer_size(self):
        return self._styled() or self._reported() or _Size(0, 0)

    @property
    def size(self):
        got = self._reported()
        if got is not None:
            return got
        styled = self._styled()
        if styled is None or not self.display:
            return _Size(0, 0)
        el, et, er, eb = edges(self._owner, self._cid)
        return _Size(max(0, styled.width - el - er), max(0, styled.height - et - eb))

    @property
    def display(self) -> bool:
        part = self._part()
        if part is not None and not getattr(part, "display", True):
            return False
        return any(c.id == self._cid for c in K.shown_walk(self._owner.view()))

    @property
    def scroll_y(self) -> int:
        return 0  # the client's: nothing scrolls on the harness

    max_scroll_y = scroll_y

    # ------------------------------------------------------------------ anything else: the part's (or component's)
    def __getattr__(self, name: str):
        thing = self._thing()
        if thing is None:
            raise AttributeError(f"nothing drawn as #{self._cid}")
        return getattr(thing, name)

    def __setattr__(self, name: str, value) -> None:
        if isinstance(getattr(type(self), name, None), property):
            object.__setattr__(self, name, value)  # value, highlighted: as the widget reports them
        else:
            setattr(self._thing(), name, value)

    def focus(self) -> None:
        self._owner.handle(EV.Focused(self._cid))

    @property
    def name(self) -> str | None:
        """A sides row's widget: its fighter's id (the native screen named them so)."""
        ids = getattr(self._owner, "ids", None)
        digits = self._cid.lstrip("abcdefghijklmnopqrstuvwxyz")
        if ids is not None and digits.isdigit() and int(digits) < len(ids):
            return ids[int(digits)]
        return None

    def has_class(self, name: str) -> bool:
        """The native sides screen's `attitude` class: the attitude select."""
        return (name == "attitude" and self._cid.startswith("att")) or name in getattr(self._thing(), "classes", "")


def query_one(owner, selector, _kind=None) -> View:
    """The view of `#id` on `owner` (a presenter): its part, else its component in the view."""
    if not isinstance(selector, str) or not selector.startswith("#"):
        raise TypeError(f"query_one() here takes '#id', not {selector!r}")
    cid = selector[1:]
    view = View(owner, cid)
    if view._thing() is None:  # noqa: SLF001
        raise LookupError(f"no #{cid} on {type(owner).__name__}")
    return view


KINDS = {
    "Header": K.Header,
    "Footer": K.Footer,
    "Input": K.Input,
    "Select": K.Select,
    "Tick": K.Checkbox,
    "Checkbox": K.Checkbox,
    "OptionList": K.OptionList,
    "Static": K.Static,
    "Button": K.Button,
}


def query(owner, kind) -> list[View]:
    """The views of `owner`'s components of a widget kind `kind` (by its TUI class name: Input, Select, Tick ...).

    A `.name` selector: the components whose id starts with it (the keys screen's `.keygroup`).
    """
    if isinstance(kind, str) and kind.startswith("#"):  # an id: its view, when it is drawn
        return [View(owner, kind[1:])] if K.find(owner.view(), kind[1:]) is not None else []
    if isinstance(kind, str) and kind.startswith("."):
        return [View(owner, c.id) for c in K.walk(owner.view()) if c.id and c.id.startswith(kind[1:])]
    want = KINDS.get(getattr(kind, "__name__", str(kind)))
    return [View(owner, c.id) for c in K.walk(owner.view()) if c.id and want is not None and type(c) is want]


# the dialogs' presenters answer query_one() and query() too (the tests read `app.screen.query_one("#rosterlist")`)
Presenter.query_one = query_one
Presenter.query = query


class HarnessFight(FightPresenter):
    """FightPresenter built from FightSetup's arguments, with what the tests read off the app (a test's own subclass).

    A motion's frames are drawn one by one on the harness's clock (`whole_motion` off).
    """

    def __init__(self, chars, env="", seed=None, log_path=None, creature_dir=None, **kw) -> None:
        self.harness: Harness | None = None
        if kw.get("delay") is None:
            kw["delay"] = FIGHTFILES.DELAY  # read now: tests patch it
        setup = FightSetup(chars=chars, env=env, seed=seed, log_path=log_path, creature_dir=creature_dir, **kw)
        super().__init__(setup)
        self.maps["map"].whole_motion = False
        self.narrator = ScriptedProvider()  # `l` never reaches Claude; a test gives it answers (narrator.answers)

    # ------------------------------------------------------------------ what the tests read off the app
    @property
    def clipboard(self) -> str:
        """The text copied last (App.clipboard's place: the harness's clipboard)."""
        h = self.harness
        return h.clipboard[-1] if h is not None and h.clipboard else ""

    @property
    def screen(self):
        """The presenter on top (a dialog's, or this one)."""
        return self.harness.presenter if self.harness is not None else self

    @property
    def screen_stack(self) -> list:
        return self.harness.screens if self.harness is not None else [self]

    def run(self) -> None:
        """App.run()'s place: the fight started on a Harness (main()'s tests read it after)."""
        harness_for(self).run_workers()

    @contextlib.asynccontextmanager
    async def run_test(self, size=SIZE, **_kw):  # noqa: ANN201
        """App.run_test()'s shape: the fight pushed on a Harness of `size`, its pilot yielded."""
        h = harness_for(self, size)  # its workers wait for the test's start() (or settled())
        try:
            yield HarnessPilot(self, h)
        finally:
            if self.is_running:  # the app's unmount: the round to the narration log, the log file closed
                self.close()


class RecordingFight(HarnessFight):
    """HarnessFight that keeps what it logged and notified (`logged`, `notes`), as the old RecordingApp did."""

    def __init__(self, *args, **kw) -> None:
        self.logged: list[str] = []
        self.notes: list[tuple[str, str]] = []
        super().__init__(*args, **kw)

    def log_line(self, text, style=""):
        self.logged.append(text)
        super().log_line(text, style)

    def notify(self, text, severity="information", timeout=None):
        self.notes.append((text, severity))
        super().notify(text, severity, timeout)


def fight_app(chars, env="", seed=None, **kw) -> RecordingFight:
    """A RecordingFight of `chars` with FightSetup's arguments (not started: run_fight() puts it in the harness)."""
    return RecordingFight(chars, env, seed, **kw)


def served_fights(monkeypatch, apps: list, answers: list | None = None, seen: list | None = None) -> list:
    """`fight`'s main() serves no fight: the fight it would serve is a RecordingFight appended to `apps`, not started.

    With --scenario and slots to fill, the slot screen is appended to `seen` and `answers.pop(0)` is what it ends with
    (None: quit, nothing played), as ScenarioFight takes it. Returns `apps`.
    """
    from fights.present import loop as LP  # noqa: PLC0415
    from fights.present.fight.setup import SlotsToFill  # noqa: PLC0415
    from fights.web import server as WEB  # noqa: PLC0415

    def serve_fight(_args, first, _again) -> int:
        if not isinstance(first, SlotsToFill):
            apps.append(RecordingFight(**first))
            return 0
        program = LP.ScenarioFight(first)
        seen.append(program.first())
        fight = program.next(answers.pop(0))
        if fight is not None:
            apps.append(fight)
        return 0

    monkeypatch.setattr(WEB, "serve_fight", serve_fight)
    monkeypatch.setattr(LP, "FightPresenter", lambda setup: RecordingFight(**setup))
    return apps


def key_name(key: str) -> str:
    """A key as the harness takes it: a punctuation character pressed as its name (`.`: `full_stop`)."""
    return key_of_char(key) if len(key) == 1 and key != " " else key


class HarnessPilot:
    """What the old tests' pilot did, on the harness: `app`, `harness`, `press()`, `pause()`, `resize_terminal()`."""

    def __init__(self, app: RecordingFight, harness: Harness) -> None:
        self.app, self.harness = app, harness

    async def press(self, *keys: str) -> None:
        self.harness.press(*(key_name(k) for k in keys))

    def _map_of(self, widget) -> str:
        if isinstance(widget, str):
            return widget.removeprefix("#")
        return widget.id

    async def mouse_down(self, widget=None, offset=(0, 0), **kw) -> bool:
        return self._map_mouse("down", widget, offset, **kw)

    async def mouse_up(self, widget=None, offset=(0, 0), **kw) -> bool:
        return self._map_mouse("up", widget, offset, **kw)

    async def hover(self, widget=None, offset=(0, 0)) -> bool:
        return self._map_mouse("move", widget, offset)

    def _map_mouse(self, action: str, widget, offset, **kw) -> bool:
        """The mouse on a map at `offset` from its corner (its border's): the cell there, the level drawn whole."""
        cid = self._map_of(widget)
        gx, gy = gutter(self.harness.presenter, cid)
        self.harness.map_mouse(cid, action, *text_cell(self.harness, cid, offset[0] - gx, offset[1] - gy), **kw)
        return True

    async def click(self, widget=None, offset=(0, 0), **_kw) -> bool:
        return await click(self, widget if isinstance(widget, str) else f"#{widget.id}", offset)

    async def pause(self, *_args) -> None:
        self.harness.run_workers()

    async def resize_terminal(self, cols: int, rows: int) -> None:
        h = self.harness
        h.size = (cols, rows)
        for p in h.screens:
            p.handle(EV.Resized(cols, rows))


class OneFight(Program):
    """The harness's program of one fight: no keys of its own (the fight's ctrl+q closes it, as FightProgram's)."""

    BINDINGS = ()

    def __init__(self, fight: RecordingFight) -> None:
        self.fight = fight

    def first(self) -> RecordingFight:
        return self.fight


def harness_for(app: RecordingFight, size=SIZE) -> Harness:
    """`app` pushed on a Harness of `size` (the fight's start: its map picker or placement, or its first turn)."""
    h = Harness(OneFight(app), size)
    app.harness = h
    CURRENT["harness"] = h
    return h


def run_fight(app: RecordingFight, test, size=SIZE) -> RecordingFight:
    """Put `app` in a Harness at `size` and run `await test(app, pilot)` (workers started at the start run first)."""
    h = harness_for(app, size)
    h.run_workers()
    asyncio.run(test(app, HarnessPilot(app, h)))
    return app


# ---------------------------------------------------------------------------- the waits, on the harness


def _harness(pilot) -> Harness:
    return pilot.harness if isinstance(pilot, HarnessPilot) else pilot


async def settled(pilot, timeout: float = 5.0, workers: bool = True) -> None:
    """What the last input started has happened: the workers run (unless `workers=False`)."""
    if workers:
        _harness(pilot).run_workers()


async def press(pilot, *keys: str, workers: bool = True) -> None:
    """The keys pressed, then settled()."""
    h = _harness(pilot)
    h.press(*(key_name(k) for k in keys))
    await settled(pilot, workers=workers)


async def start(app, pilot, timeout: float = 5.0, screen=None, workers: bool = True) -> None:  # noqa: ARG001
    """The harness started the fight when it was pushed: only its workers are left to run."""
    await settled(pilot, workers=workers)


def step(h: Harness) -> bool:
    """One thing that would happen by itself: the workers run, else the next timer falls due; False: nothing left."""
    if h.run_workers():
        return True
    if h.timers:
        nxt = min(t.due for t in h.timers)
        h.advance(max(0.0, nxt - h.now))
        return True
    return False


async def until(pilot, cond, timeout: float = 5.0, what: str | None = None, tries: int = 500):  # noqa: ARG001
    """Run workers and the clock until `cond()` holds; fail when nothing is left to run (naming `what`)."""
    h = _harness(pilot)
    deadline = time.monotonic() + 60
    h.watch, h.watched = cond, None  # a worker's progress that meets it counts, as a screen would show it
    try:
        for _ in range(tries):
            value = cond()
            if value:
                return value
            ran = step(h)
            if h.watched is not None:
                return h.watched
            if not ran or time.monotonic() > deadline:
                break
    finally:
        h.watch = h.watched = None
    value = cond()
    if value:
        return value
    raise AssertionError(f"never reached on the harness: {what or cond}")


def text_cell(h: Harness, cid: str, x: int, y: int) -> tuple[int, int]:
    """The cell of map `cid` at a place on its text (characters, lines): the whole level, from its corner."""
    shown = h.presenter.maps[cid].shown
    return shown.x0 + x // 2, shown.y0 + y


async def click(pilot, selector: str, offset: tuple[int, int] = (0, 0)) -> bool:
    """A click on `#id` at `offset` from its top-left corner (its border's), then settled().

    On the harness nothing is laid out: the offset less the component's border and padding (gutter()) is the place
    in its content. A map's place is its text's (the cell under it clicked); a list's line picks its option; a
    selector's half is the side of its reported width the place is on; a text (the roster, the reset line) hears a
    Click with the place; any other component is clicked.
    """
    h = _harness(pilot)
    cid = selector.removeprefix("#") if isinstance(selector, str) else selector.id  # a selector, or a component's view
    comp = h.find(cid)
    assert comp is not None, f"no {selector} in the view"
    gx, gy = gutter(h.presenter, cid)
    x, y = offset[0] - gx, offset[1] - gy
    if isinstance(comp, K.Pane) and not comp.is_list:  # a click inside a pane: on the map (or the one thing) in it
        inner = next((c for c in comp.body if isinstance(c, K.Map)), comp.body[0] if len(comp.body) == 1 else None)
        if inner is not None and inner.id:
            cid, comp = inner.id, inner
            ix, iy = gutter(h.presenter, cid)
            x, y = x - ix, y - iy
    if isinstance(comp, K.Map):
        h.map_click(cid, text_cell(h, cid, x, y))
    elif isinstance(comp, K.Selector):
        styled = styled_size(h.presenter, comp)
        width = h.presenter.laid_sizes.get(cid, (0, 0))[0] or (styled[0] - 2 * gx if styled else 2 * max(1, x + 1))
        h.click(cid, K.LEFT_HALF if x < width // 2 else K.RIGHT_HALF)
    elif isinstance(comp, K.OptionList):
        lines = [o.id for o in comp.options for _ in range(o.lines)]
        h.click(cid, lines[y] if 0 <= y < len(lines) else None)
    elif isinstance(comp, K.Static):
        h.presenter.input_seen()
        h.presenter.handle(EV.Click(cid, None, (x, y)))
    else:
        h.click(cid)
    await settled(pilot)
    return True


class ScenarioRun:
    """ScenarioApp's place on the harness: the scenario picker and the slot screen (ScenarioProgram) at a size.

    `run_test(size)` yields the pilot; `screen` is the presenter on top, `return_value` what the program ended with.
    """

    title = "Brawl"

    def __init__(self, entries=None, fighters=(), scenario=None, given=(), folder=None, *, tiles=None) -> None:
        from fights.present.map.draw import load_tileset  # noqa: PLC0415
        from fights.present.scenario import ScenarioProgram  # noqa: PLC0415

        self.tileset = load_tileset(tiles or "dark")
        self.program = ScenarioProgram(entries, fighters, scenario, given, folder, tileset=self.tileset)
        self.harness: Harness | None = None

    @contextlib.asynccontextmanager
    async def run_test(self, size=(160, 45), **_kw):
        self.harness = Harness(self.program, size)
        CURRENT["harness"] = self.harness
        yield HarnessPilot(self, self.harness)

    @property
    def screen(self):
        return self.harness.presenter

    @property
    def focused(self) -> str | None:
        return self.harness.focused

    @property
    def return_value(self):
        return self.harness.return_value if self.harness is not None else None

    @property
    def ready(self) -> bool:
        return self.harness is not None


def scenario_app(*args, **kw) -> ScenarioRun:
    """ScenarioApp's arguments, run on the harness (ScenarioRun)."""
    return ScenarioRun(*args, **kw)


def footer_keys(app) -> set[str]:
    """The keys the footer shows: the top presenter's shown bindings and the program's."""
    h = app.harness
    return {b.key for b in (*h.presenter.BINDINGS, *h.program.BINDINGS) if b.show}


class ManualTimers:
    """The harness's clock as a test moves it: `now`, `armed()`, `advance(seconds)`."""

    def __init__(self, app, monkeypatch=None, start: float = 0.0) -> None:  # noqa: ARG002  the old signature
        self.app = app

    @property
    def h(self) -> Harness:
        return self.app.harness

    @property
    def now(self) -> float:
        return self.h.now

    def armed(self) -> list:
        return list(self.h.timers)

    def advance(self, seconds: float) -> None:
        self.h.advance(seconds)
