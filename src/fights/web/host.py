"""The web host: a presenter `Program` run for a browser tab, its screens sent as their component trees (protocol v2).

One `Session` per tab: the program, its stack of presenters, the toasts, the timers (on the server's event loop),
the workers (on threads; their results come back as `WorkerDone` on the loop) and the trees last sent. A client
message (`key`, `text`, `click`, `input`, `map`, `sizes`, `select`, `resize`, and a code editor's `edit` and
`focus`), and the page's own focus and settings (`focus` with a number, `setting`) go
through the same code the harness runs (`fights.present.keys.route`, `behave`, `focus`); after it the top screen's
view is turned into its tree (`fights.web.tree`) and the client gets a `view` (a new screen, a new size, a
reconnect) or a `patch` of the nodes that changed. A presenter acts through its `WebContext`, the host's side of
`fights.present.presenter.Context`.

The host lays nothing out and draws nothing: the browser builds the components, places them by CSS and reports the
sizes a presenter asks for (`sizes`: `Sized` to the presenter, a list's page). A click comes as the component (and
its option); the mouse on a map as the map cell under it. A map's window, zoom and cursor steps are the browser's
(web/client/src/view.ts): it says where the cursor went, and a view key that reached the host goes back to it. So are
the fight screen's switches (kit.Panes): it says where the focus went and what shows.

Free of Textual: it imports the presenters' package and Rich only (`tests/test_web_shell.py` checks it in a fresh
interpreter).
"""

from __future__ import annotations

import asyncio
import contextlib
import itertools
import subprocess
import sys
import time
import unicodedata
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from fights.engine import settings as SET
from fights.present import behave as BH
from fights.present import events as EV
from fights.present import keys as KY
from fights.present import kit as K
from fights.present.presenter import INFO, KeysPresenter, Presenter, Program
from fights.present.style import TOAST_TIMEOUT
from fights.present.watch import Watches, call_worker
from fights.web import tree as T

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Sequence
    from concurrent.futures import ThreadPoolExecutor
    from pathlib import Path

    from fights.present.map.state import MapState

PROTOCOL = "2.0"  # the component tree and its patches (v1: regions of cells)
IDLE_SECONDS = 3600.0  # a session nobody has used for an hour is dropped
DEFAULT_SIZE = (160, 45)
MIN_SIZE = (20, 6)
PAGE_KEYS = frozenset({"pageup", "pagedown"})
MAP_ACTIONS = frozenset({"down", "up", "move", "leave", "cursor"})
BESIDE_FIELDS = ("text", "cards")  # what a motion's frames change on another component (tree.beside_field())
# held back while its motion plays (hold_ground()): the spills too, so a puddle lands as the spray ends
FALLEN = ("living", "lying", "covered", "falls", "lost", "twitches")  # the fields that lay a body (falling_ops())
HELD_LAYERS = frozenset({"ground", "round", "fresh_from", "lying", "covered", "falls", "lost", "twitches", "spills"})
# the GIL's switch interval while a worker runs (Python's is 0.005): a CPU-bound worker (a scenario's rating) kept
# the GIL for the whole interval each time the loop's thread gave it up for a system call, so a frame of a few
# hundred path lookups took seconds (a click opening a choice on the scenario form: 13 s)
WORKER_SWITCH = 0.0002
WORKER_GRACE = 0.15  # seconds a frame waits for a worker just started (a quick AI pick: one update, not two)


@dataclass
class Toast:
    """A notification on screen: its text, severity and when it goes (the host's clock), and its number."""

    text: str
    severity: str = INFO
    until: float = 0.0
    number: int = 0


@dataclass
class Frame:
    """A presenter on the stack: who pushed it and what its pop answers to."""

    presenter: Presenter
    on_result: Callable[[object], None] | str | None = None
    pusher: Presenter | None = None


SETTINGS = ("map_3d", "hide_log")  # the flags of settings.json the browser's switches keep


def _held_out(ops: list[dict], fields: dict[str, Sequence[str]]) -> None:
    """The `set`s in `ops` without the `fields` ({node: names}) held back; one left empty goes."""
    for op in [op for op in ops if op["op"] == "set" and fields.get(op["id"])]:
        for name in fields[op["id"]]:
            op["f"].pop(name, None)
        if not op["f"] and not op.get("del"):
            ops.remove(op)


def empty_patch(msg: dict, focus: str | None) -> bool:
    """Whether `msg` is a patch that changes nothing on a client whose focus is `focus`."""
    return msg.get("type") == "patch" and not msg.get("ops") and msg.get("focus") == focus and "toasts" not in msg


@dataclass
class Sent:
    """What the client holds: the trees of the screens shown (the top one last), the focus, the toasts."""

    key: tuple
    screens: list[dict] = field(default_factory=list)
    focus: str | None = None
    toasts: list = field(default_factory=list)


class WebContext:
    """The context a presenter gets on the web host (fights.present.presenter.Context)."""

    def __init__(self, session: Session, presenter: Presenter) -> None:
        """The context of `presenter` in `session`."""
        self.session = session
        self.presenter = presenter

    @property
    def layers(self) -> bool:
        """The tab's client draws the maps' ground marks and fog itself (its hello's `layers`)."""
        return self.session.layers

    def push(self, presenter: Presenter, on_result: Callable[[object], None] | str | None = None) -> None:
        """Push `presenter`'s screen over this one."""
        self.session.push(presenter, on_result, self.presenter)

    def pop(self, value: object = None) -> None:
        """Close this presenter's screen, answering `value`."""
        self.session.pop(self.presenter, value)

    def exit(self, value: object = None) -> None:
        """End the program with `value`."""
        self.session.end(value)

    def notify(self, text: str, severity: str = INFO, timeout: float | None = None) -> None:
        """A toast, for `timeout` seconds (None: TOAST_TIMEOUT)."""
        self.session.notify(text, severity, timeout)

    def say(self, text: str) -> None:
        """The message line."""
        self.presenter.message = text

    def set_timer(self, seconds: float, name: str) -> None:
        """A Timer(name) event in `seconds`, on the session's loop."""
        self.session.set_timer(self.presenter, seconds, name)

    def cancel(self, name: str) -> None:
        """Drop the timer `name`."""
        self.session.cancel(self.presenter, name)

    def run_worker(self, fn: Callable[..., object], name: str, *, progress: bool = False) -> None:
        """`fn` on a thread; its result comes back as WorkerDone(name) (with `progress`: its posts first)."""
        self.session.run_worker(self.presenter, fn, name, progress=progress)

    def show_keys(self) -> None:
        """The keys screen."""
        self.session.show_keys()

    def press(self, keys: Sequence[str]) -> None:
        """`keys` pressed by the page, as if typed there: a `press` message, which it answers once the next frame is in.

        So the page's own switches, the presenter's keys and those it ignores do as they do from the keyboard.
        """
        self.session.plays.append({"type": "press", "keys": list(keys)})

    def copy(self, text: str) -> None:
        """`text` to the browser's clipboard: a `copy` message, sent before the next frame."""
        self.session.plays.append({"type": "copy", "text": text})

    def watch(self, paths: Iterable[str | Path], name: str) -> None:
        """Watch `paths` as `name` (looked at after each event and by the server's watch every second)."""
        self.session.watches.setdefault(id(self.presenter), (self.presenter, Watches()))[1].watch(paths, name)

    def unwatch(self, name: str) -> None:
        """Stop watching `name`'s files."""
        if (got := self.session.watches.get(id(self.presenter))) is not None:
            got[1].unwatch(name)

    def launch(self, argv: Sequence[str]) -> bool | None:
        """The editor on `argv` in a new tab (False: not waited for), else None (it couldn't be started).

        A tab can't be suspended: `editor` runs as a detached child process that serves the editor on a free port
        and opens its own tab with the browser of the machine the server runs on; when it can't be started the
        presenter says the command to run.
        """
        cmd = [sys.executable, "-m", "fights.editor", *argv]
        try:
            detached = (
                {"creationflags": subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP}
                if sys.platform == "win32"
                else {"start_new_session": True}
            )  # a group of its own: the server's ctrl+c or closed console leaves it open
            subprocess.Popen(  # noqa: S603  our own editor, our own arguments
                cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **detached
            )
        except OSError:
            return None
        return False

    def scroll_to(self, cid: str, *, top: bool = False, lines: tuple[int, int] | None = None) -> None:
        """Component `cid` scrolled into view in its scroll pane (`top`: at the pane's top): a `scroll` message.

        `lines`: (first, count) of its text's lines, the part brought into view.
        """
        self.session.scroll_to(self.presenter, cid, top=top, lines=lines)


class Session:
    """One tab's run of a program: see the module's docstring.

    `send`: where messages go that no client message asked for (a timer, a worker, a toast going): the server sets
    it while a tab is connected. `loop`: the event loop timers and workers report on (the running one by default).
    """

    def __init__(
        self,
        program: Program,
        size: tuple[int, int] = DEFAULT_SIZE,
        *,
        loop: asyncio.AbstractEventLoop | None = None,
        pool: ThreadPoolExecutor | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """A session of `program` at `size` (its first presenter pushed)."""
        self.program = program
        self.size = self.clamp(size)
        self.loop = loop
        self.pool = pool
        self.clock = clock
        self.stack: list[Frame] = []
        self.toasts: list[Toast] = []
        self.numbers = itertools.count(1)
        self.timers: dict[tuple[int, str], asyncio.TimerHandle] = {}
        self.exited = False
        self.value: object = None
        self.send: Callable[[dict], None] | None = None
        self.sent: Sent | None = None  # what the client holds
        self.used = clock()
        self.versions: dict[str, int] = {}  # each text field's version (raised when the presenter sets its value)
        self.held: dict[str, str] = {}  # each text field's value as the client holds it
        self.serializer = T.Serializer(program, self.versions, self.held)
        self.pages: dict[str, int] = {}  # each list's, tree's and log's shown height, as the client reported it
        self.press_at: str | None = None  # the map a press went down on
        self.plays: list[dict] = []  # `play`, `copy` and `scroll` messages to send before the next frame's
        self.motions: dict[str, int] = {}  # each map's motion last sent as a `play`
        self.played: dict[str, set[tuple[int, int]]] = {}  # the cells a map's frames touched, while they may show
        self.cut_short = False  # a key or a press ended a motion: the next patch sends the cells its frames touched
        self.watches: dict[int, tuple[Presenter, Watches]] = {}  # each presenter's watched files
        self.hub: object | None = None  # the server's ChronicleWatch (fights.web.watch): told after each event
        self.tabs = 0  # the tabs connected to the session now
        self.workers: dict[tuple[int, str], int] = {}  # each presenter's worker generations, by name
        self.running: set[asyncio.Future] = set()  # the workers on the pool now
        self.fresh_until = 0.0  # the loop's time until which a frame waits for them (WORKER_GRACE after a start)
        self.hold: asyncio.TimerHandle | None = None  # a frame held for a worker: sent when it lands, or at this
        self.focus_n = 0  # the number of the page's last focus or setting taken: every answer carries it
        self.layers = False  # the tab's client draws the maps' ground marks and fog itself (web-ground-layers)
        self.push(program.first(), None, None)

    def set_layers(self, *, on: bool) -> None:
        """Whether the tab's client draws the maps' ground marks and fog itself (its hello's `layers`).

        A change draws every screen's maps again: they were drawn for the other kind of client.
        """
        if on == self.layers:
            return
        self.layers = on
        for frame in self.stack:
            for state in frame.presenter.maps.values():
                state.redraw()

    @staticmethod
    def clamp(size: tuple[int, int]) -> tuple[int, int]:
        """A size no smaller than MIN_SIZE."""
        return max(MIN_SIZE[0], int(size[0])), max(MIN_SIZE[1], int(size[1]))

    # ------------------------------------------------------------------ the stack

    @property
    def top(self) -> Frame:
        """The frame on top."""
        return self.stack[-1]

    @property
    def presenter(self) -> Presenter:
        """The presenter on top."""
        return self.top.presenter

    def push(
        self, presenter: Presenter, on_result: Callable[[object], None] | str | None, pusher: Presenter | None
    ) -> None:
        """Push `presenter`, attach its context and start it."""
        presenter.attach(WebContext(self, presenter))
        presenter.handle(EV.Resized(*self.size))
        self.stack.append(Frame(presenter, on_result, pusher))
        self.stage(presenter)
        presenter.mounted()
        self.stage(presenter)  # ... and the maps it made there

    @staticmethod
    def stage(presenter: Presenter) -> None:
        """`presenter`'s maps not seen yet are drawn and sent the level shown first, the others by rest()."""
        for state in presenter.maps.values():
            if not state.staged:
                state.staged, state.whole = True, False

    def pop(self, presenter: Presenter, value: object) -> None:
        """Pop `presenter` (on top) and answer `value` to whoever pushed it."""
        if not self.stack or self.presenter is not presenter:
            return
        frame = self.stack.pop()
        for key in [k for k in self.timers if k[0] == id(presenter)]:
            self.timers.pop(key).cancel()
        if isinstance(frame.on_result, str) and frame.pusher is not None:
            frame.pusher.handle(EV.Result(frame.on_result, value))
        elif callable(frame.on_result):
            frame.on_result(value)

    def end(self, value: object) -> None:
        """The screens ended with `value`: the program's next screen (Program.next()), else the program ended."""
        nxt = self.program.next(value)
        if nxt is None:
            self.exited, self.value = True, value
            return
        for handle in self.timers.values():
            handle.cancel()
        self.timers.clear()
        self.stack.clear()
        self.push(nxt, None, None)

    def show_keys(self) -> None:
        """The keys screen of the presenter on top (not over another keys screen)."""
        if isinstance(self.presenter, KeysPresenter):
            return
        groups = KY.key_groups(self.presenter, self.program.HELP_GROUP, self.program.BINDINGS)
        self.push(KeysPresenter(groups), None, self.presenter)

    # ------------------------------------------------------------------ toasts, timers and workers

    def notify(self, text: str, severity: str = INFO, timeout: float | None = None) -> None:
        """A toast that goes after `timeout` seconds (None: TOAST_TIMEOUT)."""
        seconds = TOAST_TIMEOUT if timeout is None else timeout
        toast = Toast(text, severity, self.clock() + seconds, next(self.numbers))
        self.toasts.append(toast)
        loop = self.running_loop()
        if loop is not None:
            loop.call_later(seconds, self.toast_gone, toast)

    def toast_gone(self, toast: Toast) -> None:
        """A toast's time is up: it goes, and the tab is told."""
        if toast in self.toasts:
            self.toasts.remove(toast)
            self.changed()

    def running_loop(self) -> asyncio.AbstractEventLoop | None:
        """The loop timers run on (the session's, else the running one, else None)."""
        if self.loop is not None:
            return self.loop
        with contextlib.suppress(RuntimeError):
            return asyncio.get_running_loop()
        return None

    def set_timer(self, presenter: Presenter, seconds: float, name: str) -> None:
        """A Timer(name) for `presenter` in `seconds` (a timer of the same name replaced)."""
        self.cancel(presenter, name)
        loop = self.running_loop()
        if loop is None:
            return
        self.timers[(id(presenter), name)] = loop.call_later(seconds, self.timer_due, presenter, name)

    def cancel(self, presenter: Presenter, name: str) -> None:
        """Drop `presenter`'s timer `name`."""
        if (handle := self.timers.pop((id(presenter), name), None)) is not None:
            handle.cancel()

    def timer_due(self, presenter: Presenter, name: str) -> None:
        """A timer fell due: its event to its presenter, then the screen again."""
        self.timers.pop((id(presenter), name), None)
        presenter.handle(EV.Timer(name))
        self.changed()

    def run_worker(
        self, presenter: Presenter, fn: Callable[..., object], name: str, *, progress: bool = False
    ) -> asyncio.Future | None:
        """`fn` on the pool's thread; its result (or error) to `presenter` as WorkerDone on the loop.

        With `progress`, `fn(post)` or `fn(post, stopped)`: each `post(value)` reaches `presenter` as WorkerProgress
        on the loop, in order, before the WorkerDone (the loop runs callbacks in the order they were scheduled);
        `stopped()` is true once another worker of that name started for it, or it left the stack.
        """
        loop = self.running_loop()
        key = (id(presenter), name)
        gen = self.workers[key] = self.workers.get(key, 0) + 1

        def stopped() -> bool:
            return self.workers.get(key) != gen or all(f.presenter is not presenter for f in self.stack)

        def progressed(value: object) -> None:
            presenter.handle(EV.WorkerProgress(name, value))
            self.changed()

        if progress:
            plain = fn

            def fn() -> object:
                if loop is None:
                    return call_worker(plain, progressed, stopped)
                return call_worker(plain, lambda value: loop.call_soon_threadsafe(progressed, value), stopped)

        if loop is None:
            try:
                result, error = fn(), None
            except Exception as e:  # noqa: BLE001  a worker's error is its event
                result, error = None, e
            presenter.handle(EV.WorkerDone(name, result, error))
            return None
        if sys.getswitchinterval() > WORKER_SWITCH:
            sys.setswitchinterval(WORKER_SWITCH)
        future = loop.run_in_executor(self.pool, fn)
        self.running.add(future)
        self.fresh_until = loop.time() + WORKER_GRACE

        def done(f: asyncio.Future) -> None:
            self.running.discard(f)
            error = f.exception()
            presenter.handle(EV.WorkerDone(name, None if error else f.result(), error))
            self.changed()

        future.add_done_callback(done)  # scheduled after the posts the thread made (call_soon_threadsafe, in order)
        return future

    # ------------------------------------------------------------------ watched files and tabs

    def look(self) -> bool:
        """The watched files looked at: a FilesChanged to each presenter on the stack whose files changed; any?"""
        on_stack = {id(f.presenter) for f in self.stack}
        changed = False
        for pid, (presenter, w) in list(self.watches.items()):
            if pid not in on_stack:
                del self.watches[pid]
                continue
            for name in w.look():
                presenter.handle(EV.FilesChanged(name))
                changed = True
        return changed

    def watched_paths(self) -> set[str]:
        """Every file this session's presenters watch."""
        return {p for _, w in self.watches.values() for p in w.all_paths()}

    def tab_attached(self, *, on: bool) -> None:
        """A tab connected (`on`) or went: Attached to the stack's presenters when the first comes or the last goes."""
        before = self.tabs
        self.tabs = max(0, self.tabs + (1 if on else -1))
        if (before == 0) != (self.tabs == 0):
            for frame in list(self.stack):
                frame.presenter.handle(EV.Attached(on=on))

    def changed(self) -> None:
        """Something changed with no message from the tab: what to draw goes out (when a tab is connected).

        Within WORKER_GRACE of a worker's start, while it runs, the frame waits for it: a quick result (an AI pick
        in a few milliseconds) goes out with it as one update, not a frame of the state between for a moment.
        """
        if self.send is None:
            return
        loop = self.running_loop()
        if loop is not None and self.running and (wait := self.fresh_until - loop.time()) > 0:
            if self.hold is None:
                self.hold = loop.call_later(wait, self.flush)
            return
        self.flush()

    def flush(self) -> None:
        """The frame (and the plays before it) to the tab now; one held for a worker goes with it.

        A patch that changes nothing (no ops, the same focus, no toasts) stays here: a timer that drew nothing new
        (the icon preview's watch every quarter second) sends nothing.
        """
        if self.hold is not None:
            self.hold.cancel()
            self.hold = None
        if self.send is not None:
            focus = self.sent.focus if self.sent is not None else None
            main = self.frame()
            for play in self.take_plays():
                self.send(play)
            if not empty_patch(main, focus):
                self.send(main)
            if (more := self.rest()) is not None:
                self.send(more)

    def rest(self) -> dict | None:
        """The patch with the levels a map's first view left out (MapState.whole), None when none is waiting."""
        if self.exited:
            return None
        waiting = [m for p, _ in self.screens() for m in p.maps.values() if not m.whole]
        for state in waiting:
            state.whole = True
            if state.level is not None:
                state.redraw()
        return self.frame() if any(m.level is not None for m in waiting) else None

    def take_plays(self) -> list[dict]:
        """The `play`, `copy` and `scroll` messages the last frame made (they go out before it), and none kept."""
        out, self.plays = self.plays, []
        return out

    def playing(self) -> bool:
        """Whether a map of the top presenter is playing a motion."""
        return any(state.playing for state in self.presenter.maps.values())

    def scroll_to(
        self, presenter: Presenter, cid: str, *, top: bool = False, lines: tuple[int, int] | None = None
    ) -> None:
        """ctx.scroll_to() of `presenter` (the top one's only): the client scrolls `cid` (its `lines`) into view."""
        if presenter is self.presenter:
            msg: dict = {"type": "scroll", "id": cid, "top": 1 if top else 0}
            if lines is not None:
                msg["lines"] = [int(lines[0]), int(lines[1])]
            self.plays.append(msg)

    # ------------------------------------------------------------------ messages in

    def handle(self, msg: object) -> dict:  # noqa: PLR0912  one case per message
        """A client message's answer: the next `view` or `patch`, `exit` once the program ended, or an `error`."""
        self.used = self.clock()
        if not isinstance(msg, dict):
            return {"type": "error", "message": "not a JSON object"}
        kind = msg.get("type")
        if self.exited and kind != "resize":
            return self.exit_message()
        changed = True
        if kind == "key" and isinstance(msg.get("key"), str):
            self.cut_short = self.cut_short or self.playing()
            self.presenter.input_seen()  # a running motion ends (MotionDone) before the key is answered
            self.key(msg["key"])
            if isinstance(msg.get("n"), int):  # one that opens a dialog: the page waits for this answer (Panes.opens)
                self.focus_n = max(self.focus_n, msg["n"])
        elif kind == "text" and isinstance(msg.get("text"), str):
            self.text(msg["text"])
            if isinstance(msg.get("n"), int):
                self.focus_n = max(self.focus_n, msg["n"])
        elif kind == "click" and isinstance(msg.get("id"), str):
            changed = self.click(msg["id"], msg.get("option"))
        elif kind == "input" and isinstance(msg.get("id"), str) and isinstance(msg.get("value"), str):
            changed = self.field_edit(msg["id"], msg.get("v"), msg["value"])
        elif kind == "map" and isinstance(msg.get("id"), str) and msg.get("action") in MAP_ACTIONS:
            changed = self.map_mouse(msg)
        elif kind == "sizes" and isinstance(msg.get("sizes"), dict):
            changed = self.sizes(msg["sizes"])
        elif kind == "select" and isinstance(msg.get("id"), str) and isinstance(msg.get("text"), str):
            self.presenter.handle(EV.TextSelected(msg["id"], msg["text"]))  # what the browser selected in a log
        elif kind == "resize":
            self.resize(msg.get("cols", self.size[0]), msg.get("rows", self.size[1]))
        elif kind == "played" and isinstance(msg.get("id"), str):
            changed = self.motion_played(msg["id"], msg.get("motion"))
        elif kind == "focus" and isinstance(msg.get("n"), int):
            self.focus_told(msg)
        elif kind == "setting" and msg.get("key") in SETTINGS and isinstance(msg.get("value"), bool):
            SET.set_flag(msg["key"], msg["value"])
            self.focus_n = max(self.focus_n, msg["n"] if isinstance(msg.get("n"), int) else 0)
        elif kind == "setting":
            return {"type": "error", "message": f"no setting {msg.get('key')!r} to write"}
        elif kind in ("edit", "focus") and isinstance(msg.get("id"), str):
            changed = self.code_message(msg)
        else:
            return {"type": "error", "message": f"unknown message {kind!r}"}
        changed = self.look() or changed
        if self.hub is not None:
            self.hub.after_event(self)  # type: ignore[attr-defined]  # the others watching what this one wrote
        if not changed and self.sent is not None:
            return {"type": "patch", "ops": []}
        return self.frame()

    def focus_told(self, msg: dict) -> None:
        """The page's own focus (a panel key, Esc, a click), its number `n`, and what of the fight's panes shows there.

        Dropped when the component isn't there any more (a dialog came up): the answer carries the host's focus.
        """
        self.focus_n = max(self.focus_n, msg["n"])
        p, cid = self.presenter, msg.get("id")
        if (told := getattr(p, "screen_told", None)) is not None:
            hidden = msg.get("hidden")
            told(str(msg.get("whole") or ""), [str(x) for x in hidden] if isinstance(hidden, list) else [])
        if isinstance(cid, str) and cid != p.focused and K.find(p.view(), cid) is not None:
            p.handle(EV.Focused(cid))

    def exit_message(self) -> dict:
        """What the tab is told once the program ended."""
        return {"type": "exit", "value": None if self.value is None else str(self.value)}

    def page(self) -> int:
        """The focused list's page: its shown height as the client reported it (else BH.DEFAULT_PAGE)."""
        comp = self.presenter.focused_component()
        cid = comp.body[0].id if isinstance(comp, K.Pane) and comp.is_list else (comp.id if comp else None)
        return max(1, self.pages.get(cid or "", BH.DEFAULT_PAGE))

    def key(self, name: str) -> None:
        """A key, where Textual would send it (a focused log's scroll keys and a map's view keys are the client's)."""
        focused = self.presenter.focused_component()
        if (cid := self.switch_of(focused, name)) is not None:
            self.plays.append({"type": "map_key", "id": cid, "key": name})
            return
        if isinstance(focused, K.Log) and name in BH.LOG_SCROLL_KEYS:
            self.plays.append({"type": "scroll", "id": focused.id or "", "key": name})
            return
        if (cid := self.view_key_of(focused, name)) is not None:
            self.plays.append({"type": "map_key", "id": cid, "key": name})
            return
        page = self.page() if name in PAGE_KEYS else BH.DEFAULT_PAGE
        outcome = KY.route(self.presenter, self.program.BINDINGS, name, page)
        if outcome == "quit":
            self.end(None)
        elif outcome == "keys":
            self.show_keys()

    def switch_of(self, focused: K.Component | None, key: str) -> str | None:
        """The panes whose browser answers `key` (kit.Panes' switches, pressed before the page knew), else None."""
        if isinstance(focused, (K.Input, K.CodeEditor)) or self.sent is None:
            return None
        if self.presenter.keeps_switch(key):  # z, q in the story, which is the presenter's
            return None
        nodes = (n for n in T.walk(self.sent.screens[-1]) if n["k"] == "Panes" and key in n["switches"])
        return next((n["id"] for n in nodes), None)

    def view_key_of(self, focused: K.Component | None, key: str) -> str | None:
        """The map whose view answers `key` in the browser (it was pressed before the page knew), else None."""
        if isinstance(focused, K.Map) and key in (focused.view_keys or {}):
            return focused.id
        if isinstance(focused, (K.Input, K.CodeEditor)) or self.sent is None:
            return None
        nodes = (n for n in T.walk(self.sent.screens[-1]) if n["k"] == "Map" and key in n["free_keys"])
        return next((n["id"] for n in nodes), None)

    def text(self, chars: str) -> None:
        """Characters typed with no field holding the browser's focus: into the server's focused field, else keys."""
        focused = self.presenter.focused_component()
        if not isinstance(focused, K.Input):
            for ch in chars:
                self.key(key_of_char(ch))
            return
        selected = bool(focused.value) and self.presenter.field_selected == focused.id
        self.field_edit(focused.id or "", None, chars if selected else focused.value + chars)

    def field_edit(self, cid: str, version: object, value: str) -> bool:
        """A text field's new value from the browser (`version`: the one it edited; None: the current one).

        Applied as typing into Textual's Input applies it: refused past `max_length` or outside an integer field's
        pattern (the field's version raised, so the client shows the presenter's value again), else a Changed with
        its validity. An edit of an older version (the presenter set the value since) is dropped. A value typed on the
        server (`text`, no version) raises the version too: the client didn't type it. Whether it changed.
        """
        comp = K.find(self.presenter.view(), cid)
        if not isinstance(comp, K.Input):
            return False
        if version is not None and version != self.versions.get(cid, 0):
            return False
        if (comp.type == K.INTEGER and BH.INTEGER_PATTERN.fullmatch(value) is None) or (
            comp.max_length and len(value) > comp.max_length
        ):
            self.held[cid] = "\x00refused"  # the client's value isn't the presenter's: a new version goes back
            return True
        if version is not None:
            self.held[cid] = value  # the client's own edit: it shows this value already
        if value != comp.value:
            self.presenter.handle(BH.changed(comp, value)[0])
        return True

    def resize(self, cols: object, rows: object) -> None:
        """The tab is now `cols` x `rows` cells."""
        self.size = self.clamp((int(cols), int(rows)))  # type: ignore[call-overload]
        for frame in self.stack:
            frame.presenter.handle(EV.Resized(*self.size))

    def sizes(self, sizes: dict) -> bool:
        """The sizes in cells the client measured, by id: the pages kept, a reporting component's to its presenter."""
        laid = []
        for cid, wh in sizes.items():
            if isinstance(wh, list) and len(wh) == 2:  # noqa: PLR2004  width, height
                w, h = max(0, int(wh[0])), max(0, int(wh[1]))
                self.pages[cid] = h
                laid.append((cid, w, h))
        presenter = self.presenter
        if not getattr(presenter, "SIZED", False):
            return False
        return presenter.report_sizes(laid)

    # ------------------------------------------------------------------ the mouse

    def close_choices(self, view: K.Component, cid: str) -> bool:
        """A press away from an open choice closes it, as its overlay losing the focus does in Textual; whether any.

        A click on another component, or a press on a map, used to leave the list open over the screen.
        """
        open_ = [c.id for c in K.walk(view) if isinstance(c, K.Select) and c.expanded and c.id and c.id != cid]
        for sid in open_:
            self.presenter.handle(EV.NodeToggled(sid, "", expanded=False))
        return bool(open_)

    def click(self, cid: str, option: object) -> bool:
        """A click on component `cid` (on its option): the focus moves there, then its events (Textual's answers).

        A footer's key comes as a `key`, not a click.
        """
        view = self.presenter.view()
        comp = K.find(view, cid)
        if comp is None:
            return False
        if self.close_choices(view, cid):
            view = self.presenter.view()
            comp = K.find(view, cid)
            if comp is None:
                return True
        if comp.focusable and not (isinstance(comp, K.Log) and comp.selectable):
            self.presenter.handle(EV.Focused(cid))
        opt = None if option is None else str(option)
        if isinstance(comp, K.OptionList) and isinstance(option, int):
            opt = comp.options[option].id if 0 <= option < len(comp.options) else None
        events = BH.click(comp, opt)
        for event in events:
            self.presenter.handle(event)
        return True

    def map_mouse(self, msg: dict) -> bool:
        """The mouse or the cursor on a map, at the map cell `x`, `y` (none: off its cells).

        A press first ends a running motion and focuses the map; a release on the map the press went down on is its
        click; a move leaves every other map's hovered cell; `cursor`: the browser's cursor went there, or nowhere on
        the `level` it now shows (`look`: only a level shown or a fighter looked at, so a motion plays on). Whether
        anything changed.
        """
        cid, action = msg["id"], msg["action"]
        state = self.presenter.maps.get(cid)
        cell = (msg["x"], msg["y"]) if isinstance(msg.get("x"), int) and isinstance(msg.get("y"), int) else None
        if action == "down" or (action == "cursor" and not msg.get("look")):
            self.cut_short = self.cut_short or self.playing()
            self.presenter.input_seen()  # a running motion ends first, as on the fight screen
        if action == "cursor":
            return state is not None and self.map_told(state, cell, msg.get("level"))
        if action == "down":
            self.press_at = cid
            view = self.presenter.view()
            if self.close_choices(view, cid):
                view = self.presenter.view()
            comp = K.find(view, cid)
            if comp is not None and comp.focusable:
                self.presenter.handle(EV.Focused(cid))
        moved = self.leave_maps(cid if action != "leave" else None) if action in {"move", "leave"} else False
        if state is None:
            return moved or action == "down"
        events = BH.map_mouse(state, action, cell)
        if action == "up":
            pressed, self.press_at = self.press_at, None
            if pressed == cid:
                events += BH.map_mouse(state, "click", cell)
        for event in events:
            self.presenter.handle(event)
        return bool(events) or moved or action in {"down", "up"}

    def map_told(self, state: MapState, cell: tuple[int, int] | None, level: object) -> bool:
        """The browser's cursor on `cell` (dropped where it can't be), `level` the level its view went to."""
        level = level if isinstance(level, int) and not isinstance(level, bool) else None
        if state.grid is None or (cell is None and level is None):
            return False
        mine = self.presenter.focused == state.id or state.keep_cursor
        if (cell is not None and cell not in state.grid["cells"]) or (level is None and not mine):
            return False
        if state.cursor_told(cell if mine else None, level):
            state.redraw()
        self.presenter.drain_maps()
        return True

    def leave_maps(self, keep: str | None) -> bool:
        """The mouse left every map but `keep`: their hovered cells go (CellHovered None); whether one had one."""
        left = False
        for cid, state in self.presenter.maps.items():
            if cid != keep and state.hover is not None:
                for event in BH.map_mouse(state, "leave", None):
                    self.presenter.handle(event)
                left = True
        return left

    def code_message(self, msg: dict) -> bool:
        """A code editor's `edit` (its changes) or `focus` (a click into it); whether anything changed."""
        cid = msg["id"]
        if msg["type"] == "edit":
            changes = msg.get("changes")
            return isinstance(changes, list) and self.code_edit(cid, msg.get("version"), changes)
        if self.presenter.focused == cid or K.find(self.presenter.view(), cid) is None:
            return False
        self.presenter.handle(EV.Focused(cid))
        return True

    def code_edit(self, cid: str, version: object, changes: list) -> bool:
        """A code editor's `edit`: its changes applied to the code editor's text (Changed), unless it is stale.

        `changes` are `[from, to, inserted]` in the text the client edited (CodeMirror's, in the order it gives
        them, each against the text before the edit); an edit of an older version (the presenter set a new text
        since) is dropped. Whether anything was applied.
        """
        comp = K.find(self.presenter.view(), cid)
        if not isinstance(comp, K.CodeEditor) or version != comp.version:
            return False
        text = self.presenter.values.get(cid, comp.text)
        text = text if isinstance(text, str) else comp.text
        try:
            text = apply_changes(text, changes)
        except TypeError, ValueError:
            return False
        self.presenter.handle(EV.Changed(cid, text))
        return True

    # ------------------------------------------------------------------ the trees

    def screens(self) -> list[tuple[Presenter, bool]]:
        """The presenters shown, bottom first: the top one, and those beneath while the one above is a dialog."""
        shown = [self.stack[-1].presenter]
        for frame in reversed(self.stack[:-1]):
            if not shown[-1].MODAL:
                break
            shown.append(frame.presenter)
        return [(p, p.MODAL) for p in reversed(shown)]

    def toast_list(self) -> list:
        """The toasts showing (those whose time is up gone): `[number, severity, lines]` each."""
        now = self.clock()
        self.toasts = [t for t in self.toasts if t.until > now]
        return [[t.number, t.severity, T.text(t.text)] for t in self.toasts]

    def frame(self) -> dict:
        """The next message: a `view` for a new screen or size, else a `patch` of what changed (or `exit`)."""
        if self.exited:
            return self.exit_message()
        shown = self.screens()
        key = (tuple(id(p) for p, _ in shown), self.size)
        trees = [self.serializer.screen(p) for p, _ in shown]
        focus = self.presenter.focused
        toasts = self.toast_list()
        old, self.sent = self.sent, Sent(key, trees, focus, toasts)
        ops: list[dict] | None = None
        if old is not None and old.key == key:
            ops = []
            for i, (a, b) in enumerate(zip(old.screens, trees, strict=True)):
                got = T.diff(a, b, i)
                if got is None:
                    ops = None
                    break
                ops += got
        self.motion_messages(trees[-1], old.screens[-1] if ops is not None and old else None, ops)
        if ops is None:
            return self.view_message()
        patch: dict = {"type": "patch", "ops": ops, "focus": focus, "n": self.focus_n}
        if toasts != old.toasts:  # type: ignore[union-attr]
            patch["toasts"] = toasts
        return patch

    def motion_messages(self, new: dict, old: dict | None, ops: list[dict] | None) -> None:
        """A map's new motion as a `play` (its cells taken out of the patch); a motion cut short: its cells again.

        The frames' cells are the ones each frame changes from the one before (the first from the cells the client
        holds); `after` is empty: the client keeps the last frame until the next patch, which the motion's end always
        brings (MotionDone, the turn going on). The cells drawn now are what the turn left with the selection it was
        played with: painted at the frames' end they showed the turn just played again for a moment, before the
        next one's. The tree held for the client takes the last frame's cells, so that patch holds every cell that
        differs. A motion cut short (a key, a press) leaves the client on the last frame too (it paints what was
        left at once): the next patch holds every cell its frames touched.

        A map with levels plays on every one: a frame then holds its cells and strikes by level (`levels`, {the level
        node's id: {"cells", "strike", "flash"}}), and an effect says whose cells it is in (`level`).
        """
        top = self.serializer.view  # the view the top screen's tree was just made from
        comps = [c for c in K.walk(top) if isinstance(c, K.Map) and c.id]
        held = {n["id"]: n for n in T.walk(old)} if old is not None else {}
        for comp in comps:
            cid = comp.id or ""
            parts = [p for p in comp.levels or (comp,) if p.id]  # what draws the cells: the map, or each level of it
            motion = max((p.motion for p in parts), default=0)
            nodes = {p.id: n for p in parts if (n := T.find(new, p.id)) is not None}
            if len(nodes) != len(parts):
                continue
            known = ops is not None and all("cells" in held.get(p.id, ()) for p in parts)
            laying: list[dict] = []  # a new motion's frames, to lay its marks hit by hit in (web-hit-by-hit)
            if motion and motion != self.motions.get(cid) and known and all(p.frames for p in parts):
                laying = self.play_frames(comp, parts, new, held, ops)
            elif motion and motion == self.motions.get(cid) and known:
                self.hold_beside(comp, new, held, ops)
                for p in parts:
                    self.hold_playing(p, nodes[p.id], held, ops)
            elif not motion and ops is not None:
                for p in parts:
                    self.touched_again(p.id or "", nodes[p.id], ops)
            for p in parts:
                if p.frames and p.ground is not None and p.id in held and ops is not None:
                    self.hold_ground(p.id, nodes[p.id], held[p.id], ops)
                    if laying:
                        self.laying_ground(p, nodes[p.id], laying)
            self.motions[cid] = motion
        self.cut_short = False

    def play_frames(
        self, comp: K.Map, parts: Sequence[K.MapLayers], new: dict, held: dict, ops: list[dict]
    ) -> list[dict]:
        """motion_messages(): the `play` of map `comp`'s new motion, its frames on each of `parts` (its levels)."""
        out: list[dict] = [{"ms": ms, "cells": []} for _, ms in parts[0].frames]
        rest = self.falling_ops(parts, new, held)  # before the nodes take what the client holds
        self.beside(comp, new, held, out, ops)
        effects: list[dict] = []
        for p in parts:
            pid, node = p.id or "", T.find(new, p.id or "")
            before, mine = held[pid]["cells"], held[pid]
            touched: set[tuple[int, int]] = set()
            for i, (frame, (text, _ms)) in enumerate(zip(out, p.frames, strict=True)):
                cells = T.map_cells(text)
                changed = T.grid_diff(before, cells) if cells is not before else []
                before = cells
                touched |= {(x, y) for x, y, *_ in changed}
                strike = p.strikes[i] if len(p.strikes) == len(out) else {}  # map-3d-motion: for the 3D view
                if p is comp:
                    frame.update({"cells": changed, **strike})
                elif changed or strike:
                    frame.setdefault("levels", {})[pid] = {"cells": changed, **strike}
            self.moving_figures(p, node, mine, out, ops)
            self.moving_paths(p, node, mine, out, ops)
            living = [[list(x) for x in f] for f in p.living_frames]
            self.moving_field("living", living, mine, node=node, out=out, ops=ops)
            calls = [T.calls_json(f) for f in p.call_frames]
            self.moving_field("calls", calls, mine, node=node, out=out, ops=ops)
            self.moving_floor(p, node, mine, out, ops)
            effects += [dict(e) if p is comp else {**e, "level": pid} for e in p.effects]
            node["cells"] = before  # what the client holds once the frames are painted
            self.played[pid] = touched
            ops[:] = [op for op in ops if not (op["op"] == "cells" and op["id"] == pid)]
        play = self.play_message(comp.id or "", max(p.motion for p in parts), out, rest)
        if effects:  # web-fire-areas: a layers client's flames, on the motion's own clock
            play["effects"] = effects
        self.plays.append(play)
        return out

    def touched_again(self, pid: str, node: dict, ops: list[dict]) -> None:
        """motion_messages(): the cells the frames of a motion cut short touched, all of them in the patch."""
        touched = self.played.pop(pid, None)
        if not touched or not self.cut_short:
            return
        have = next((op for op in ops if op["op"] == "cells" and op["id"] == pid), None)
        if have is None:
            have = {"op": "cells", "s": len(self.sent.screens) - 1 if self.sent else 0, "id": pid, "cells": []}
            ops.append(have)
        seen = {(c[0], c[1]) for c in have["cells"]}
        cells = node["cells"]
        have["cells"] += [
            [x, y, *cells[y][x]]
            for x, y in sorted(touched, key=lambda c: (c[1], c[0]))
            if (x, y) not in seen and y < len(cells) and x < len(cells[y])
        ]
        if not have["cells"]:
            ops.remove(have)

    def falling_ops(self, parts: Sequence[K.MapLayers], new: dict, held: dict) -> list[dict]:
        """The `set`s that lay the bodies a motion's turn threw (map-3d-ragdoll), when one falls that didn't before.

        The motion's end brings them anyway (hold_ground()); a client in 3D takes them at the last frame, so that the
        turn goes on only once the bodies lie still.
        """
        s = len(self.sent.screens) - 1 if self.sent else 0
        nodes = [(p.id or "", T.find(new, p.id or "") or {}) for p in parts]
        known = [e for pid, _ in nodes for e in (held[pid].get("falls") or {}).items()]
        if all(e in known for _, node in nodes for e in (node.get("falls") or {}).items()):
            return []
        sets = [(pid, {k: node[k] for k in FALLEN if k in node}) for pid, node in nodes]
        return [{"op": "set", "s": s, "id": pid, "f": f} for pid, f in sets if f]

    def play_message(self, cid: str, motion: int, frames: list[dict], rest: Sequence[dict] = ()) -> dict:
        """Map `cid`'s `play` of motion number `motion`: its frames, the speed they were made at (when not 1).

        The client ends the motion (client_paced()); the speed scales the effects' own durations on the client.
        `focus`: what its camera keeps in view at each frame (follow-camera); `rest`: falling_ops().
        """
        play: dict = {"type": "play", "id": cid, "motion": motion, "frames": frames, "after": []}
        if rest:
            play["rest"] = list(rest)
        if (state := self.presenter.maps.get(cid)) is not None:
            if len(state.anim_focus) == len(frames):
                play["focus"] = [box and list(box) for box in state.anim_focus]
            state.falling = bool(rest)
            self.client_paced(state)
            if state.anim_speed != 1:
                play["speed"] = state.anim_speed
        return play

    def client_paced(self, state: MapState) -> None:
        """A map whose motion goes to a client: the client ends it (`played`), the clock only a fallback from now.

        Only with a client to send to (`send`): a session with none (a test's) keeps the clock's end.
        """
        if self.send is None:
            return
        state.host_paced = True
        state.clock_from_now()  # the fallback counted from the frames sent (MOTION_SLACK past their total)

    def motion_played(self, cid: str, motion: object) -> bool:
        """The client's `played`: map `cid` painted motion number `motion` to its end; the motion ends if it plays."""
        state = self.presenter.maps.get(cid)
        if state is None or not isinstance(motion, int) or isinstance(motion, bool):
            return False
        if not state.motion_played(motion):
            return False
        self.presenter.drain_maps()  # MotionDone: the turn goes on
        return True

    @staticmethod
    def hold_playing(comp: K.MapLayers, node: dict, held: dict, ops: list[dict]) -> None:
        """A frame drawn while a motion already sent plays: what its `play` paints held back, as at its start.

        Its cells, figures and paths stay the last frame's in the tree held for the client, their ops out: a `cells`
        op ends the client's frames at once, and a patch made mid-motion (a worker's post: the AI turn stream's picks,
        computed while turns animate) cut the motion short. The patch the motion's end brings holds them all.
        """
        cid = comp.id
        mine = held[cid]
        node["cells"] = mine["cells"]
        ops[:] = [op for op in ops if not (op["op"] == "cells" and op["id"] == cid)]
        moving = (
            ("figures", comp.figure_frames),
            ("paths", comp.path_frames),
            ("living", comp.living_frames),
            ("calls", comp.call_frames),
        )
        fields = [f for f, frames in moving if frames]
        for name in fields:
            if name in mine:
                node[name] = mine[name]
        if comp.floor_frames and "floor" in mine:  # map-3d-motion: the 3D view's floor, held as the cells are
            node["floor"] = mine["floor"]
            ops[:] = [op for op in ops if not (op["op"] == "floor" and op["id"] == cid)]
        _held_out(ops, {cid: fields})

    @staticmethod
    def hold_beside(comp: K.Map, new: dict, held: dict, ops: list[dict]) -> None:
        """hold_playing() for the texts painted with the frames (`comp.beside`: the roster's)."""
        texts = {oid for oid, _ in comp.beside if oid in held}
        for oid in texts:
            for name in BESIDE_FIELDS:
                if (other := T.find(new, oid)) is not None and name in held[oid]:
                    other[name] = held[oid][name]
        _held_out(ops, dict.fromkeys(texts, BESIDE_FIELDS))

    @staticmethod
    def hold_ground(cid: str, node: dict, held: dict, ops: list[dict]) -> None:
        """A playing map's `ground` and `lying` held back (web-ground-layers): the client's kept, their `set` out.

        The marks a turn left land in the patch the motion's end brings, after the walk, and a fighter it laid tips over
        then, after the blow (web-lying-labels; `falls`, `lost` and `twitches` with `lying`): the tree held for the
        client keeps the fields it has, so that patch holds the change. A `ground` op (marks appended,
        tree.ground_op()) is held like the field: that patch is diffed against the `ground` the client holds, so it
        brings the op when that is a prefix, else a `set`. The node's `round` and `fresh_from` (stacking-marks) are held
        with it, so they land with the marks they describe.
        """
        for name in HELD_LAYERS:
            if name in held:
                node[name] = held[name]
            else:
                node.pop(name, None)
        ops[:] = [op for op in ops if not (op["op"] == "ground" and op["id"] == cid)]
        for op in [op for op in ops if op["op"] == "set" and op["id"] == cid and HELD_LAYERS & set(op["f"])]:
            for name in HELD_LAYERS & set(op["f"]):
                del op["f"][name]
            if not op["f"] and not op.get("del"):
                ops.remove(op)

    def laying_ground(self, comp: K.MapLayers, node: dict, out: list[dict]) -> None:
        """A motion's marks laid hit by hit (web-hit-by-hit: `comp.ground_frames`) in its frames, held back no more.

        A `ground` op in each frame where more of the node's entries show (with a `set` of its `fresh_from` and
        `round` before the first), so a hit's scorch and blood land with its flash; the tree held for the client
        takes what the frames laid, and the patch the motion's end brings the rest. Nothing when the held marks aren't
        the start of the new ones (a pan, a level).
        """
        entries = [list(m) for m in comp.ground or ()]
        have = node.get("ground") or []
        if not comp.ground_frames or len(comp.ground_frames) != len(out) or entries[: len(have)] != have:
            return
        s = len(self.sent.screens) - 1 if self.sent else 0
        shown, first = len(have), True
        for frame, n in zip(out, comp.ground_frames, strict=True):
            if n <= shown:
                continue
            laid = frame.setdefault("ops", [])
            if first:
                look = {"fresh_from": int(comp.fresh_from), "round": int(comp.round)}
                laid.append({"op": "set", "s": s, "id": comp.id, "f": look})
                node.update(look)
                first = False
            laid.append({"op": "ground", "s": s, "id": comp.id, "add": entries[shown:n]})
            shown = n
        node["ground"] = entries[:shown]

    def beside(self, comp: K.Map, new: dict, held: dict, out: list[dict], ops: list[dict]) -> None:
        """A motion's other texts (`comp.beside`) into its frames: a `set` of each where it changes, in `ops` there.

        Painted with the frame (the roster's flash with the map's); the patch's own `set` of that text goes (it would
        paint the end at once) and the tree held for the client takes the last frame's, as the map's cells do.
        """
        s = len(self.sent.screens) - 1 if self.sent else 0
        for oid, texts in comp.beside:
            node = T.find(new, oid)
            if node is None or oid not in held or len(texts) != len(out):
                continue
            name = T.beside_field(texts[0])[0]
            last = held[oid].get(name)
            for frame, value in zip(out, texts, strict=True):
                now = T.beside_field(value)[1]
                if now != last:
                    frame.setdefault("ops", []).append({"op": "set", "s": s, "id": oid, "f": {name: now}})
                    last = now
            node[name] = last
            for op in [op for op in ops if op["op"] == "set" and op["id"] == oid and name in op["f"]]:
                del op["f"][name]
                if not op["f"] and not op.get("del"):
                    ops.remove(op)

    def moving_figures(self, comp: K.MapLayers, node: dict, held: dict, out: list[dict], ops: list[dict]) -> None:
        """A motion's figures (creature-icons: `comp.figure_frames`) into its frames, as beside() does the texts.

        A `set` of the map's `figures` in each frame where they change, painted with its cells (a walking dragon
        walks); the patch's own `set` of them goes and the tree held for the client takes the last frame's.
        """
        if not comp.figure_frames or len(comp.figure_frames) != len(out) or not comp.id:
            return
        s = len(self.sent.screens) - 1 if self.sent else 0
        last = held.get("figures")
        for frame, figures in zip(out, comp.figure_frames, strict=True):
            now = [list(f) for f in figures]
            if now != last:
                frame.setdefault("ops", []).append({"op": "set", "s": s, "id": comp.id, "f": {"figures": now}})
                last = now
        node["figures"] = last
        for op in [op for op in ops if op["op"] == "set" and op["id"] == comp.id and "figures" in op["f"]]:
            del op["f"]["figures"]
            if not op["f"] and not op.get("del"):
                ops.remove(op)

    def moving_paths(self, comp: K.MapLayers, node: dict, held: dict, out: list[dict], ops: list[dict]) -> None:
        """A motion's paths (web-path-lines: `comp.path_frames`) into its frames, as moving_figures() does the figures.

        A `set` of the map's `paths` in each frame where they change: the moves' lines stay until the turn ends, the
        aim's only while the action plays. The patch's own `set` of them goes and the tree held for the client takes
        the last frame's, so the patch the motion's end brings holds the paths after it.
        """
        if not comp.path_frames or len(comp.path_frames) != len(out) or not comp.id:
            return
        s = len(self.sent.screens) - 1 if self.sent else 0
        last = held.get("paths")
        for frame, paths in zip(out, comp.path_frames, strict=True):
            now = [{"kind": k, "cells": [list(x) for x in cells]} for k, cells in paths]
            if now != last:
                frame.setdefault("ops", []).append({"op": "set", "s": s, "id": comp.id, "f": {"paths": now}})
                last = now
        node["paths"] = last
        for op in [op for op in ops if op["op"] == "set" and op["id"] == comp.id and "paths" in op["f"]]:
            del op["f"]["paths"]
            if not op["f"] and not op.get("del"):
                ops.remove(op)

    def moving_field(
        self, name: str, frames: Sequence[list], held: dict, *, node: dict, out: list[dict], ops: list[dict]
    ) -> None:
        """A motion's field `name` (`living`, `calls`: the 3D view's) into its frames, as moving_figures() does.

        `frames`: its value at each. A `set` of it in each frame where it changes (the 3D view's cards and callouts go
        with the frames); the patch's own `set` of it goes and the tree held for the client takes the last frame's.
        """
        if not frames or len(frames) != len(out) or name not in held:
            return
        s = len(self.sent.screens) - 1 if self.sent else 0
        last = held[name]
        for frame, now in zip(out, frames, strict=True):
            if now != last:
                frame.setdefault("ops", []).append({"op": "set", "s": s, "id": node["id"], "f": {name: now}})
                last = now
        node[name] = last
        for op in [op for op in ops if op["op"] == "set" and op["id"] == node["id"] and name in op["f"]]:
            del op["f"][name]
            if not op["f"] and not op.get("del"):
                ops.remove(op)

    def moving_floor(self, comp: K.MapLayers, node: dict, held: dict, out: list[dict], ops: list[dict]) -> None:
        """A motion's floor (map-3d-motion: `comp.floor_frames`) into its frames: a `floor` op of the cells it changes.

        Each frame's op holds the floor's cells that differ from the frame before (the first from the floor the client
        holds), painted with the frame's cells; the patch's own `floor` op goes and the tree held for the client takes
        the last frame's floor. Nothing when the client holds no floor of the same size (3D just turned on).
        """
        if not comp.floor_frames or len(comp.floor_frames) != len(out) or not comp.id or "floor" not in held:
            return
        s = len(self.sent.screens) - 1 if self.sent else 0
        floors = [T.map_cells(text) for text in comp.floor_frames]
        before = held["floor"]
        if any(T.cell_diff(before, now) is None for now in floors):
            return  # another shape (a pan): the patch's own op stands
        for frame, now in zip(out, floors, strict=True):
            if cells := T.cell_diff(before, now):
                frame.setdefault("ops", []).append({"op": "floor", "s": s, "id": comp.id, "cells": cells})
            before = now
        node["floor"] = [list(row) for row in before]
        ops[:] = [op for op in ops if not (op["op"] == "floor" and op["id"] == comp.id)]

    def view_message(self) -> dict:
        """A whole `view` of the screens shown now (the trees last made, or made now)."""
        if self.sent is None:
            shown = self.screens()
            trees = [self.serializer.screen(p) for p, _ in shown]
            self.sent = Sent(
                (tuple(id(p) for p, _ in shown), self.size), trees, self.presenter.focused, self.toast_list()
            )
            for comp in K.walk(self.serializer.view):
                if isinstance(comp, K.Map) and comp.id:
                    self.motions[comp.id] = max((p.motion for p in comp.levels or (comp,)), default=0)
        modal = [p.MODAL for p, _ in self.screens()]
        return {
            "type": "view",
            "version": PROTOCOL,
            "size": list(self.size),
            "screens": [{"modal": 1 if m else 0, "root": t} for m, t in zip(modal, self.sent.screens, strict=False)],
            "focus": self.sent.focus,
            "n": self.focus_n,
            "settings": {k: getattr(SET, k)() for k in SETTINGS},
            "toasts": self.sent.toasts,
        }

    def resend(self) -> dict:
        """A whole `view` drawn afresh (a tab reconnecting): the page's own numbers start again."""
        self.sent, self.focus_n = None, 0
        return self.view_message()


# Textual's names for the characters whose Unicode names it shortens (textual.keys.KEY_NAME_REPLACEMENTS)
KEY_NAME_REPLACEMENTS = {
    "solidus": "slash",
    "reverse_solidus": "backslash",
    "commercial_at": "at",
    "hyphen_minus": "minus",
    "plus_sign": "plus",
    "low_line": "underscore",
}


def key_of_char(ch: str) -> str:
    """A typed character's key as Textual names it (`>`: `greater_than_sign`, `[`: `left_square_bracket`).

    Letters and digits are themselves; any other character is its Unicode name in lower case with underscores, as
    textual.keys._character_to_key() makes it, so a binding on `<`, `>`, `[` or `]` is found.
    """
    if ch.isalnum():
        return ch
    try:
        name = unicodedata.name(ch).lower().replace("-", "_").replace(" ", "_")
    except ValueError:
        return "tab" if ch == "\t" else ch
    return KEY_NAME_REPLACEMENTS.get(name, name)


def apply_changes(text: str, changes: list) -> str:
    """`text` with a client's changes `[from, to, inserted]` made (each against `text` as it was; none overlap)."""
    spans = sorted(((int(a), int(b), str(ins)) for a, b, ins in changes), key=lambda c: c[0], reverse=True)
    for a, b, ins in spans:
        if not 0 <= a <= b <= len(text):
            msg = f"a change {a}..{b} outside the text"
            raise ValueError(msg)
        text = text[:a] + ins + text[b:]
    return text


def apply(view: dict, patch: dict) -> dict:
    """The view a client holds after `patch` (what the client's store does; for tests). `view` is changed in place."""
    for op in patch.get("ops", ()):
        T.apply(view["screens"][op.get("s", 0)]["root"], [op])
    if "focus" in patch:
        view["focus"] = patch["focus"]
    if "toasts" in patch:
        view["toasts"] = patch["toasts"]
    return view


class Sessions:
    """The server's sessions by id, each kept while it is used (IDLE_SECONDS without a message drops it)."""

    def __init__(self, make: Callable[[tuple[int, int]], Session], clock: Callable[[], float] = time.monotonic) -> None:
        """Sessions made by `make(size)`."""
        self.make = make
        self.clock = clock
        self.by_id: dict[str, Session] = {}

    def get(self, sid: str, size: tuple[int, int]) -> Session:
        """Session `sid` as it was (a new one when unknown or gone idle); idle ones dropped."""
        now = self.clock()
        for old in [k for k, s in self.by_id.items() if now - s.used > IDLE_SECONDS]:
            del self.by_id[old]
        if sid not in self.by_id:
            self.by_id[sid] = self.make(size)
        session = self.by_id[sid]
        session.used = now
        return session
