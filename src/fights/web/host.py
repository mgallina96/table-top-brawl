"""The web host: a presenter `Program` run for a browser tab, drawn cell for cell as Textual draws it.

One `Session` per tab: the program, its stack of presenters (each with its drawing state: the hover, each list's and
scroll pane's offset), the toasts, the timers (on the server's event loop), the workers (on threads; their results
come back as `WorkerDone` on the loop), and the regions last sent. A client message (protocol v1: `key`, `text`,
`mouse`, `resize`) goes through the same code the harness runs (`fights.present.keys.route`, `behave`, `focus`);
after it the screen is laid out (`fights.present.layout`), drawn (`fights.present.render`) and cut into regions, and
the client gets a `view` (a new screen, a new size) or a `patch` of the rows that changed. A presenter acts through
its `WebContext`, the host's side of `fights.present.presenter.Context`.

Regions: the screen's own cells (`screen`, what no component covers), then each component the screen draws as a
unit (the header, the footer, a pane, a button, a text, a list, a field), each a rectangle with its lines of spans
cut from the drawn grid, and a map (`kit.MapCells`) as its cells for the client's canvas. A row of a region is sent
again only when one of its cells changed.

The mouse is answered as Textual answers it: a press and release on the same component is a click (an option
chosen, a button pressed, a pane focused), a move sets the hover the renderer draws (no event reaches the
presenter), a wheel turn over a list or a scroll pane scrolls it three lines without moving its highlight.

Free of Textual: it imports the presenters' package and Rich only (`tests/test_web_shell.py` checks it in a fresh
interpreter).
"""

from __future__ import annotations

import asyncio
import contextlib
import subprocess
import sys
import time
import unicodedata
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from fights.present import behave as BH
from fights.present import events as EV
from fights.present import keys as KY
from fights.present import kit as K
from fights.present import layout as L
from fights.present import render as RD
from fights.present.presenter import INFO, KeysPresenter, Presenter, Program, sizes_reported
from fights.present.watch import Watches, call_worker
from fights.web import spans as SP

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Sequence
    from concurrent.futures import ThreadPoolExecutor
    from pathlib import Path

PROTOCOL = "1.4"  # 1.1: `play` from the server, the mouse's shift / ctrl / alt from the client; 1.2: `copy`;
# 1.3: a code region (`code` on a region and in a patch; `edit` and `focus` from the client); 1.4: its `wrap`
WHEEL_LINES = 3  # a wheel turn scrolls three lines, as Textual's
IDLE_SECONDS = 3600.0  # a session nobody has used for an hour is dropped
DEFAULT_SIZE = (160, 45)
MIN_SIZE = (20, 6)
TOOLTIP = "tooltip"  # the region of a map's tooltip, painted over the map's canvas
MODIFIERS = ("shift", "ctrl", "alt")
REGION_KINDS = frozenset(
    {"header", "footer", "static", "button", "options", "selection", "input", "map", "log", "code"}
)
CODE_KEPT = ("escape",)  # the keys a code region sends on (with the program's priority bindings), not its editor's
SCREEN = "screen"  # the region of the screen's own cells
COVERED = RD.Cell(" ", "#000000", "#000000")  # a screen cell under a component's region (never seen)
EDIT_KEYS = frozenset({"left", "right", "home", "end", "delete", "backspace"})
PAGE_KEYS = frozenset({"pageup", "pagedown"})


def style_of(cell: RD.Cell) -> dict:
    """A cell's wire style: `{"fg", "bg"}` and the flags that are on (`b`, `i`, `u`, `s`)."""
    out: dict = {"fg": cell.fg, "bg": cell.bg}
    for key, bit in RD.FLAG_KEYS:
        if cell.flags & bit:
            out[key] = 1
    return out


def spans_of(cells: list[RD.Cell]) -> list[list]:
    """A row of cells as spans `[text, style]`, neighbours with the same look merged."""
    out: list[list] = []
    last: RD.Cell | None = None
    for c in cells:
        if out and last is not None and (c.fg, c.bg, c.flags) == (last.fg, last.bg, last.flags):
            out[-1][0] += c.char
        else:
            out.append([c.char, style_of(c)])
        last = c
    return out


@dataclass(frozen=True)
class Mouse:
    """A mouse message as the host read it: the action, the cell, the wheel's direction, the modifiers."""

    action: str
    cell: tuple[int, int]
    direction: int = 1
    shift: bool = False
    ctrl: bool = False
    alt: bool = False


@dataclass
class Frame:
    """A presenter on the stack: who pushed it, what its pop answers to, its drawing state."""

    presenter: Presenter
    on_result: Callable[[object], None] | str | None = None
    pusher: Presenter | None = None
    state: RD.ScreenState = field(default_factory=RD.ScreenState)
    highlights: dict[str, int | None] = field(default_factory=dict)  # each list's highlight last drawn
    cursors: dict[str, int] = field(default_factory=dict)  # each text field's cursor
    layouts: L.LayoutCache = field(default_factory=L.LayoutCache)  # its last layout, kept while nothing moves
    focus_seen: str | None = None  # the focus as the last frame found it (a new one by a key is scrolled to)


class WebContext:
    """The context a presenter gets on the web host (fights.present.presenter.Context)."""

    def __init__(self, session: Session, presenter: Presenter) -> None:
        """The context of `presenter` in `session`."""
        self.session = session
        self.presenter = presenter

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
        """The web editor on `argv` in a new tab (False: not waited for), else None (it couldn't be started).

        A tab can't be suspended: `editor --web` runs as a child process of its own and opens its page in the
        browser (web-editor-scenarios: every kind is in the web editor, `--open world:` too); when it can't be
        started the presenter says the command to run.
        """
        cmd = [sys.executable, "-m", "fights.editor", "--web", *argv]
        try:
            subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)  # noqa: S603  our own editor, our own arguments
        except OSError:
            return None
        return False

    def scroll_to(self, cid: str, *, top: bool = False) -> None:
        """Component `cid` scrolled into view in its scroll pane (`top`: at the pane's top)."""
        self.session.scroll_to(self.presenter, cid, top=top)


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
        self.toasts: list[RD.Toast] = []
        self.timers: dict[tuple[int, str], asyncio.TimerHandle] = {}
        self.exited = False
        self.value: object = None
        self.send: Callable[[dict], None] | None = None
        self.sent: dict | None = None  # the regions the client holds, by id, and the screen they belong to
        self.cut: dict[str, tuple[list, list[list[RD.Cell]]]] = {}  # each region's box and cells, as last cut
        self.screen_key: tuple | None = None
        self.used = clock()
        self.press_at: tuple[str, int | None] | None = None
        self.mouse_seen: Mouse | None = None  # the last mouse message, as read
        self.plays: list[dict] = []  # `play` and `copy` messages to send before the next frame's
        self.motions: dict[str, int] = {}  # each map region's motion last sent as a `play`
        self.played: dict[str, set[tuple[int, int]]] = {}  # the cells a region's frames touched, while they may show
        self.cut_short = False  # a key or a press ended a motion: the next patch sends the cells its frames touched
        self.watches: dict[int, tuple[Presenter, Watches]] = {}  # each presenter's watched files
        self.hub: object | None = None  # the server's ChronicleWatch (fights.web.watch): told after each event
        self.tabs = 0  # the tabs connected to the session now
        self.workers: dict[tuple[int, str], int] = {}  # each presenter's worker generations, by name
        self.clicked = False  # the event was the mouse's: a focus it moved isn't scrolled to (Textual's click)
        self.push(program.first(), None, None)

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
        presenter.mounted()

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
        """A toast that goes after `timeout` seconds (None: RD.TOAST_TIMEOUT)."""
        seconds = RD.TOAST_TIMEOUT if timeout is None else timeout
        toast = RD.Toast(text, severity, self.clock() + seconds)
        self.toasts.append(toast)
        loop = self.running_loop()
        if loop is not None:
            loop.call_later(seconds, self.toast_gone, toast)

    def toast_gone(self, toast: RD.Toast) -> None:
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
        future = loop.run_in_executor(self.pool, fn)

        def done(f: asyncio.Future) -> None:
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
        """Something changed with no message from the tab: what to draw goes out (when a tab is connected)."""
        if self.send is not None:
            main = self.frame()
            for play in self.take_plays():
                self.send(play)
            self.send(main)

    def take_plays(self) -> list[dict]:
        """The `play` messages the last frame made (they go out before it), and none kept."""
        out, self.plays = self.plays, []
        return out

    def playing(self) -> bool:
        """Whether a map of the top presenter is playing a motion."""
        return any(state.playing for state in self.presenter.maps.values())

    # ------------------------------------------------------------------ messages in

    def handle(self, msg: object) -> dict:
        """A client message answered: the next `view` or `patch`, `exit` once the program ended, or an `error`."""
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
        elif kind == "text" and isinstance(msg.get("text"), str):
            self.text(msg["text"])
        elif kind == "mouse" and isinstance(msg.get("cell"), list) and len(msg["cell"]) == 2:  # noqa: PLR2004  x, y
            changed = self.mouse(str(msg.get("action")), int(msg["cell"][0]), int(msg["cell"][1]), msg)
        elif kind == "resize":
            self.resize(msg.get("cols", self.size[0]), msg.get("rows", self.size[1]))
        elif kind in ("edit", "focus") and isinstance(msg.get("id"), str):
            changed = self.code_message(msg)
        else:
            return {"type": "error", "message": f"unknown message {kind!r}"}
        changed = self.look() or changed
        if self.hub is not None:
            self.hub.after_event(self)  # type: ignore[attr-defined]  # the others watching what this one wrote
        if not changed:
            return {"type": "patch", "rows": [], "regions": [], "remove": [], "cells": {}}
        return self.frame()

    def code_message(self, msg: dict) -> bool:
        """A code region's `edit` (its changes) or `focus` (a click into it); whether anything changed."""
        cid = msg["id"]
        if msg["type"] == "edit":
            changes = msg.get("changes")
            return isinstance(changes, list) and self.code_edit(cid, msg.get("version"), changes)
        if self.presenter.focused == cid or K.find(self.presenter.view(), cid) is None:
            return False
        self.presenter.handle(EV.Focused(cid))
        return True

    def code_edit(self, cid: str, version: object, changes: list) -> bool:
        """A code region's `edit`: its changes applied to the code editor's text (Changed), unless it is stale.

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

    def exit_message(self) -> dict:
        """What the tab is told once the program ended."""
        return {"type": "exit", "value": None if self.value is None else str(self.value)}

    def page(self) -> int:
        """The focused list's page: its laid-out height."""
        layout = self.layout()
        focused = layout.of(self.presenter.focused) if self.presenter.focused else None
        return max(1, focused.content.height) if focused is not None else BH.DEFAULT_PAGE

    def key(self, name: str) -> None:
        """A key, where Textual would send it (a text field's editing keys first)."""
        focused = self.presenter.focused_component()
        if isinstance(focused, K.Input) and name in EDIT_KEYS:
            self.edit(focused, name)
            return
        if isinstance(focused, K.Log) and name in BH.LOG_SCROLL_KEYS:
            self.scroll_log(focused.id or "", name)
            return
        page = self.page() if name in PAGE_KEYS else BH.DEFAULT_PAGE  # only a page key needs the layout
        outcome = KY.route(self.presenter, self.program.BINDINGS, name, page)
        if outcome == "quit":
            self.end(None)
        elif outcome == "keys":
            self.show_keys()

    def scroll_log(self, cid: str, name: str) -> None:
        """A focused log's scroll key (RichLog's own): its first line moved."""
        _, layout = self.draw()
        lay = layout.of(cid)
        if lay is None:
            return
        scroll = self.top.state.scroll
        most = max(0, lay.virtual_height - lay.content.height)
        scroll[cid] = BH.log_scroll(name, scroll.get(cid, 0), most, max(1, lay.content.height))  # type: ignore[assignment]

    def edit(self, field_: K.Input, name: str) -> None:
        """A text field's editing key: the cursor moved, or a character taken off (a selected text: all of it)."""
        cid = field_.id or ""
        value = field_.value
        at = min(self.top.cursors.get(cid, len(value)), len(value))
        if value and self.presenter.field_selected == cid:  # Input's selection: a move ends it, a deletion takes it
            self.presenter.field_selected = None
            at = 0 if name in {"left", "home", "backspace", "delete"} else len(value)
            if name in {"backspace", "delete"}:
                self.presenter.handle(changed(field_, ""))
            self.top.cursors[cid] = at
            return
        if name == "left":
            at = max(0, at - 1)
        elif name == "right" and at >= len(value) and len(field_.suggestion) > len(value):
            self.presenter.handle(changed(field_, field_.suggestion))  # Input's cursor_right takes the suggestion
            at = len(field_.suggestion)
        elif name == "right":
            at = min(len(value), at + 1)
        elif name == "home":
            at = 0
        elif name == "end":
            at = len(value)
        elif name == "backspace" and at > 0:
            self.presenter.handle(changed(field_, value[: at - 1] + value[at:]))
            at -= 1
        elif name == "delete" and at < len(value):
            self.presenter.handle(changed(field_, value[:at] + value[at + 1 :]))
        self.top.cursors[cid] = at

    def text(self, chars: str) -> None:
        """Characters typed: into the focused text field at its cursor (else each as its key)."""
        focused = self.presenter.focused_component()
        if not isinstance(focused, K.Input):
            for ch in chars:
                self.key(key_of_char(ch))
            return
        cid = focused.id or ""
        value = focused.value
        at = min(self.top.cursors.get(cid, len(value)), len(value))
        new = value[:at] + chars + value[at:]
        if value and self.presenter.field_selected == cid:  # the selected text replaced (Input's select_on_focus)
            at, new = 0, chars
        if focused.type == K.INTEGER and BH.INTEGER_PATTERN.fullmatch(new) is None:
            return  # refused, as Textual's integer Input refuses it (a selection stays)
        if focused.max_length and len(new) > focused.max_length:
            return  # refused, as Input.replace() refuses a value past max_length
        self.presenter.handle(changed(focused, new))
        self.top.cursors[cid] = at + len(chars)

    def resize(self, cols: object, rows: object) -> None:
        """The tab is now `cols` x `rows` cells."""
        self.size = self.clamp((int(cols), int(rows)))  # type: ignore[call-overload]
        for frame in self.stack:
            frame.presenter.handle(EV.Resized(*self.size))

    # ------------------------------------------------------------------ the mouse

    def hit(self, x: int, y: int) -> tuple[L.Laid, int | None] | None:
        """The topmost component under cell (x, y) that answers the mouse, and the option under it (a list's)."""
        _, layout = self.draw()
        for lay in layout.at(x, y):
            node = lay.node
            if node.name is None or node.kind in {"screen", "modal"}:
                continue
            if node.kind in {"options", "selection"} and lay.content.contains(x, y):
                rows = RD.option_rows(node, lay.content.width)
                at = y - lay.content.y + self.top.state.scroll.get(node.name, 0)
                return lay, rows[at][0] if 0 <= at < len(rows) else None
            if isinstance(node.comp, (K.Button, K.OptionList, K.Input, K.Footer, K.Map)) or (
                node.comp is not None and (node.comp.focusable or isinstance(node.comp, K.MapCells))
            ):
                return lay, None
        return None

    def map_mouse(self, lay: L.Laid, action: str, x: int, y: int, ev: Mouse) -> bool:
        """The mouse on a map (fights.present.behave.map_mouse()): its events to the presenter; whether any came."""
        state = self.presenter.maps.get(lay.node.name or "")
        if state is None:
            return False
        at = (x - lay.content.x, y - lay.content.y)
        events = BH.map_mouse(state, action, at, direction=ev.direction, shift=ev.shift)
        for event in events:
            self.presenter.handle(event)
        return bool(events) or action not in {"move", "leave"}

    def leave_maps(self, keep: str | None) -> bool:
        """The mouse left every map but `keep`: their hovered cells go (CellHovered None); whether one had one."""
        left = False
        for cid, state in self.presenter.maps.items():
            if cid != keep and state.hover is not None:
                for event in BH.map_mouse(state, "leave", None):
                    self.presenter.handle(event)
                left = True
        return left

    def mouse(self, action: str, x: int, y: int, msg: dict) -> bool:  # noqa: PLR0911, PLR0912  one answer per action
        """A mouse event at cell (x, y); whether the screen may have changed."""
        ev = Mouse(action, (x, y), 1 if msg.get("dy", 1) > 0 else -1, *(bool(msg.get(m)) for m in MODIFIERS))
        self.mouse_seen = ev
        if action == "down":
            self.cut_short = self.cut_short or self.playing()
            self.presenter.input_seen()  # a press ends a running motion first, as on the fight screen
        hit = self.hit(x, y)
        state = self.top.state
        self.clicked = self.clicked or action in {"down", "up", "click"}
        if self.select(action, x, y):
            return True
        if action in {"down", "up"} and (target := RD.editor_hit(self.layout(), state.scroll, x, y)) is not None:
            return self.editor_press(action, target)
        on_map = hit is not None and isinstance(hit[0].node.comp, K.Map)
        if action == "move":
            state.mouse = (x, y)
            moved = self.leave_maps(hit[0].node.name if on_map else None)
            if on_map:
                moved = self.map_mouse(hit[0], "move", x, y, ev) or moved
            if moved:
                return True
        if action == "wheel" and on_map:
            return self.map_mouse(hit[0], "wheel", x, y, ev)
        if action == "down" and on_map:
            name = hit[0].node.name or ""
            self.press_at = (name, None)
            if hit[0].node.comp.focusable:
                self.presenter.handle(EV.Focused(name))
            self.map_mouse(hit[0], "down", x, y, ev)
            return True
        if action == "up" and on_map:
            pressed, self.press_at = self.press_at, None
            self.map_mouse(hit[0], "up", x, y, ev)
            if pressed is not None and pressed[0] == (hit[0].node.name or ""):
                self.map_mouse(hit[0], "click", x, y, ev)
            return True
        if action == "move":
            hover = None
            if hit is not None and hit[0].node.kind in {"options", "selection", "button"}:
                hover = (hit[0].node.name or "", hit[1])
            if hover == state.hover:
                return False
            state.hover = hover
            return True
        if action == "wheel":
            return self.wheel(x, y, 1 if msg.get("dy", 1) > 0 else -1)
        if action == "down":
            self.press_at = (hit[0].node.name or "", hit[1]) if hit is not None else None
            return False
        if action == "up":
            pressed, self.press_at = self.press_at, None
            if hit is None or pressed is None or pressed[0] != (hit[0].node.name or ""):
                return False
            self.click(hit[0], hit[1], x, y)
            return True
        return False

    def editor_press(self, action: str, target: tuple[str, str | None]) -> bool:
        """A press or release on an editor widget (RD.editor_hit()): a release where it went down is its click."""
        if action == "down":
            self.press_at = ("@" + target[0], target[1])
            return False
        pressed, self.press_at = self.press_at, None
        comp = K.find(self.presenter.view(), target[0])
        if pressed != ("@" + target[0], target[1]) or comp is None:
            return False
        if comp.focusable:
            self.presenter.handle(EV.Focused(target[0]))
        for event in BH.click(comp, target[1]):
            self.presenter.handle(event)
        return True

    def select(self, action: str, x: int, y: int) -> bool:
        """The mouse selecting a log's text (a press, a drag, the release); whether it was that."""
        state = self.top.state
        if action == "down":
            RD.select_down(self.layout(), state, x, y)
            return False  # the press goes on as any press; the release decides: a click or the end of a drag
        if state.selecting is None:
            return False
        layout = self.layout()
        if action == "move":
            RD.select_move(layout, state, x, y)
            return True
        if action == "up":
            self.press_at = None
            for event in RD.select_up(layout, state, x, y):
                self.presenter.handle(event)
            return True
        return False

    def wheel(self, x: int, y: int, direction: int) -> bool:
        """A wheel turn over a list or a scroll pane: three lines, the highlight left where it is."""
        _, layout = self.draw()
        for lay in layout.at(x, y):
            if lay.scrollbar is not None and lay.node.name is not None:
                scroll = self.top.state.scroll
                most = max(0, lay.virtual_height - lay.content.height)
                new = max(0, min(most, scroll.get(lay.node.name, 0) + direction * WHEEL_LINES))
                if new == scroll.get(lay.node.name, 0):
                    return False
                scroll[lay.node.name] = new
                return True
        return False

    def click(self, lay: L.Laid, option: int | None, x: int, y: int) -> None:
        """A click on a component: the focus moves there, then its events (Textual's answers to a click)."""
        comp = lay.node.comp
        name = lay.node.name or ""
        if isinstance(comp, K.Footer):
            if (key := self.footer_key(lay, x)) is not None:
                self.key(key)
            return
        if comp is None:
            return
        if comp.focusable and not (isinstance(comp, K.Log) and comp.selectable):
            self.presenter.handle(EV.Focused(name))
        option_id = comp.options[option].id if isinstance(comp, K.OptionList) and option is not None else None
        if isinstance(comp, K.Selector):
            option_id = BH.selector_half(x - lay.content.x, lay.content.width)
        events = BH.click(comp, option_id)
        if not events and isinstance(comp, K.MapCells):
            events = [EV.Click(name, None, (x - lay.content.x, y - lay.content.y))]
        for event in events:
            self.presenter.handle(event)

    def footer_key(self, lay: L.Laid, x: int) -> str | None:
        """The key of the footer item at column `x` (Textual's FooterKey runs its binding when clicked)."""
        at = lay.region.x
        focused = self.presenter.focused
        _, layout = self.draw()
        node = layout.of(focused) if focused else None
        rows = RD.footer_bindings(self.presenter, self.program.BINDINGS, node.node.kind if node else None)
        for b in rows:
            width = len(KY.key_display(b)) + 2 + len(b.description) + 1
            if at <= x < at + width:
                return b.keys[0]
            at += width
        return None

    # ------------------------------------------------------------------ drawing

    def layout(self) -> L.Layout:
        """The top screen laid out at the session's size."""
        frame = self.top
        view = frame.presenter.view()
        return frame.layouts.lay_out(view, *self.size, modal=frame.presenter.MODAL, scroll=frame.state.scroll)

    def draw(self) -> tuple[RD.Grid, L.Layout]:
        """The screen drawn at the session's size, and its layout."""
        layout = self.layout()
        self.follow_highlights(layout)  # a list's offset: drawn from, not laid out by (the layout still holds)
        RD.follow_logs(layout, self.top.state)
        states = {id(f.presenter): f.state for f in self.stack}
        now = self.clock()
        self.toasts = [t for t in self.toasts if t.until > now]
        stack = [f.presenter for f in self.stack]
        return RD.draw_screen(stack, self.program, self.size, states, toasts=self.toasts, layout=layout)

    def follow_highlights(self, layout: L.Layout) -> None:
        """Each list of the top screen scrolled to keep its highlight in sight when it moved (OptionList does)."""
        frame = self.top
        for lay in layout.laid:
            comp = lay.node.comp
            name = lay.node.name
            if not isinstance(comp, K.OptionList) or name is None:
                continue
            if frame.highlights.get(name, -1) == comp.highlighted:
                continue
            frame.highlights[name] = comp.highlighted
            if comp.highlighted is None or lay.scrollbar is None:
                continue
            rows = RD.option_rows(lay.node, lay.content.width)
            lines = [i for i, (index, _) in enumerate(rows) if index == comp.highlighted]
            if not lines:
                continue
            top, height = frame.state.scroll.get(name, 0), lay.content.height
            if lines[0] < top:
                top = lines[0]
            elif lines[-1] >= top + height:
                top = min(lines[0], lines[-1] - height + 1)
            frame.state.scroll[name] = max(0, min(top, lay.virtual_height - height))

    def regions(self, grid: RD.Grid, layout: L.Layout) -> dict[str, dict]:
        """The screen cut into regions (see the module's docstring), by id, in painting order."""
        out: dict[str, dict] = {}
        boxes: list[tuple[str, L.Laid]] = []

        def visit(lay_node: L.Node) -> None:
            for child in lay_node.shown_children:
                lay = by_node.get(id(child))
                if lay is None:
                    continue
                if child.name is not None and (child.kind in REGION_KINDS or child.pane is not None):
                    boxes.append((child.name, lay))
                else:
                    visit(child)

        by_node = {id(lay.node): lay for lay in layout.laid}
        visit(layout.root)
        cut: dict[str, tuple[list, list[list[RD.Cell]]]] = {}
        screen = [list(row) for row in grid.cells]
        for _, lay in boxes:
            r = lay.region if lay.clip is None else lay.region.intersection(lay.clip)
            for y in range(max(0, r.y), min(grid.rows, r.bottom)):
                screen[y][max(0, r.x) : min(grid.cols, r.right)] = [COVERED] * (min(grid.cols, r.right) - max(0, r.x))
        out[SCREEN] = {
            "id": SCREEN,
            "box": [0, 0, grid.cols, grid.rows],
            "lines": self.lines(SCREEN, [0, 0, grid.cols, grid.rows], screen, cut),
        }
        for name, lay in boxes:
            r = lay.region if lay.clip is None else lay.region.intersection(lay.clip)
            cells = [grid.cells[y][r.x : r.right] for y in range(r.y, r.bottom)]
            region: dict = {"id": name, "box": list(r)}
            for inner in lay.node.walk():
                if inner.comp is not None and "exact" in inner.comp.classes.split():
                    region["exact"] = 1
                if isinstance(inner.comp, (K.MapCells, K.Map)) and (laid := by_node.get(id(inner))) is not None:
                    region["map"] = map_region(laid, r)
                    region["exact"] = 1
                    if isinstance(inner.comp, K.Map):  # the canvas paints the map: its rows never change for it
                        cells = under_canvas(cells, laid.content, r)
                if isinstance(inner.comp, K.CodeEditor) and (laid := by_node.get(id(inner))) is not None:
                    region["code"] = self.code_region(inner.comp, laid, r, cells)
                    cells = under_code(cells, laid.content, r)
            region["lines"] = self.lines(name, list(r), cells, cut)
            out[name] = region
        tip = RD.tooltip_at(layout, self.top.state.mouse, (grid.cols, grid.rows), self.top.state.scroll)
        if tip is not None:
            r = tip[0]
            rows = self.lines(TOOLTIP, list(r), [grid.cells[y][r.x : r.right] for y in range(r.y, r.bottom)], cut)
            out[TOOLTIP] = {"id": TOOLTIP, "box": list(r), "lines": rows}
        self.cut = cut
        return out

    def code_region(self, comp: K.CodeEditor, lay: L.Laid, region: L.Rect, cells: list[list[RD.Cell]]) -> dict:
        """A code region's `code`: where its text goes in the region, its text and version, its focus, its colours.

        The colours are the drawn cells' (the cursor line's on the first row, the text's on the others), so the
        client's editor looks as Textual's TextArea; `keep`: the keys it sends on (Esc, the priority bindings);
        `wrap` (a soft-wrapped editor's): the width in cells its lines wrap at, Textual's (`render.wrap_width()`).
        """
        c = lay.content
        at = [c.x - region.x, c.y - region.y]
        first = cells[at[1]][at[0]] if 0 <= at[1] < len(cells) and 0 <= at[0] < len(cells[at[1]]) else COVERED
        y2 = at[1] + 1
        plain = cells[y2][at[0]] if y2 < len(cells) and 0 <= at[0] < len(cells[y2]) else first
        priority = [b.key for b in (*self.program.BINDINGS, *self.presenter.BINDINGS) if b.priority]
        text = self.presenter.values.get(comp.id or "", comp.text)
        return {
            "id": comp.id,
            "at": at,
            "size": [c.width, c.height],
            "text": text if isinstance(text, str) else comp.text,
            "version": comp.version,
            "focus": 1 if self.presenter.focused == comp.id else 0,
            "keep": sorted({*CODE_KEPT, *(k for b in priority for k in b.split(","))}),
            "fg": plain.fg,
            "bg": plain.bg,
            "line": first.bg,
        } | ({"wrap": RD.wrap_width(c.width)} if comp.soft_wrap else {})

    def lines(self, rid: str, box: list, rows: list[list[RD.Cell]], cut: dict) -> list[list]:
        """A region's rows as spans, a row the same as last frame's taking its spans again (no new strings)."""
        before = self.cut.get(rid)
        old = self.sent.get(rid) if self.sent is not None else None
        out = []
        for y, row in enumerate(rows):
            if (
                before is not None
                and old is not None
                and before[0] == box
                and y < len(before[1])
                and before[1][y] == row
            ):
                out.append(old["lines"][y])
            else:
                out.append(spans_of(row))
        cut[rid] = (box, rows)
        return out

    def settle(self) -> None:
        """Before a frame: the sizes laid out to the presenter (Sized, two layouts at most), a focus moved by a key
        scrolled into view as Textual's set_focus() scrolls it.
        """  # noqa: D205  the summary runs over two lines
        frame = self.top
        presenter = frame.presenter
        for _ in range(2):
            if not sizes_reported(presenter, lambda: L.content_sizes(self.layout())):
                break
        focused = presenter.focused
        if focused != frame.focus_seen:
            if focused and not self.clicked:
                L.scroll_into_view(self.layout(), frame.state.scroll, focused, center=True)
            frame.focus_seen = focused
        self.clicked = False

    def scroll_to(self, presenter: Presenter, cid: str, *, top: bool = False) -> None:
        """ctx.scroll_to() of `presenter` (the top one's only): `cid` scrolled into view in its pane."""
        if presenter is not self.presenter:
            return
        L.scroll_into_view(self.layout(), self.top.state.scroll, cid, top=top)

    def frame(self) -> dict:
        """The next message: a `view` for a new screen or size, else a `patch` of what changed (or `exit`)."""
        if self.exited:
            return self.exit_message()
        self.settle()
        grid, layout = self.draw()
        regions = self.regions(grid, layout)
        key = (id(self.presenter), len(self.stack), self.size)
        old, self.sent = self.sent, regions
        if old is None or key != self.screen_key:
            self.screen_key = key
            self.motions = {rid: r["map"].get("motion", 0) for rid, r in regions.items() if "map" in r}
            self.played.clear()
            drop_frames(regions)
            return self.view_message(regions)
        patch = diff(old, regions)
        self.motion_messages(old, regions, patch)
        drop_frames(regions)
        return patch

    def motion_messages(self, old: dict[str, dict], new: dict[str, dict], patch: dict) -> None:
        """A map region's new motion as a `play` (its after-cells moved out of `patch`); a motion over: its cells.

        The frames' cells are the ones each frame changes from the one before (the first from the cells the client
        holds); `after` the cells that differ from the last frame. A motion cut short (a key, a press) leaves the
        client maybe on a frame: the next patch holds every cell its frames touched.
        """
        for rid, region in new.items():
            m = region.get("map")
            if m is None:
                continue
            motion = m.get("motion", 0)
            if motion and motion != self.motions.get(rid) and "frames" in m and old.get(rid, {}).get("map"):
                start = old[rid]["map"]["cells"]
                self.plays.append(play_message(rid, start, m["frames"], m["cells"]))
                self.played[rid] = {(x, y) for f in self.plays[-1]["frames"] for x, y, *_ in f["cells"]}
                patch["cells"].pop(rid, None)  # the play's `after` holds them
            elif not motion and (touched := self.played.pop(rid, None)) and self.cut_short:
                have = {(c[0], c[1]) for c in patch["cells"].get(rid, [])}
                extra = [
                    [x, y, *m["cells"][y][x]]
                    for x, y in sorted(touched, key=lambda c: (c[1], c[0]))
                    if (x, y) not in have and y < len(m["cells"]) and x < len(m["cells"][y])
                ]
                if extra and rid not in {r["id"] for r in patch["regions"]}:
                    patch["cells"].setdefault(rid, []).extend(extra)
            self.motions[rid] = motion
        self.cut_short = False

    def view_message(self, regions: dict[str, dict] | None = None) -> dict:
        """A whole `view` (the regions drawn now)."""
        if regions is None:
            grid, layout = self.draw()
            regions = self.regions(grid, layout)
            self.sent = regions
            self.screen_key = (id(self.presenter), len(self.stack), self.size)
        return {"type": "view", "version": PROTOCOL, "size": list(self.size), "regions": list(regions.values())}


# Textual's names for the characters whose Unicode names it shortens (textual.keys.KEY_NAME_REPLACEMENTS)
KEY_NAME_REPLACEMENTS = {
    "solidus": "slash",
    "reverse_solidus": "backslash",
    "commercial_at": "at",
    "hyphen_minus": "minus",
    "plus_sign": "plus",
    "low_line": "underscore",
}


def changed(field_: K.Input, value: str) -> EV.Changed:
    """Text field `field_`'s Changed for `value`, with whether it passes its range (BH.changed()'s)."""
    return BH.changed(field_, value)[0]  # type: ignore[return-value]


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


def map_region(lay: L.Laid, region: L.Rect) -> dict:
    """A map's cells for the client's canvas, by row.

    `at`: where the canvas's frame starts in `region` (characters, lines); `offset`: the first cell's place in the
    frame; `frame`: its width in characters and height in lines; `width`: a cell's characters (2, or 1 in the
    overview). A `kit.Map` playing a motion adds `motion` and its `frames` (each `[ms, cells]`).
    """
    comp = lay.node.comp
    c = lay.content
    out: dict = {"at": [c.x - region.x, c.y - region.y], "frame": [c.width, c.height]}
    if isinstance(comp, K.Map):
        out |= {"offset": list(comp.offset), "width": comp.cell_width, "cells": map_cells(comp.text, comp.cell_width)}
        if comp.frames:
            out["motion"] = comp.motion
            out["frames"] = [[ms, map_cells(text, comp.cell_width)] for text, ms in comp.frames]
        return out
    return out | {
        "offset": list(comp.offset) if isinstance(comp, K.MapCells) else [0, 0],
        "cells": comp.cells if isinstance(comp, K.MapCells) else [],
    }


def drop_frames(regions: dict[str, dict]) -> None:
    """A motion's frames off the regions (a `play` carries them; the regions keep the motion's number)."""
    for region in regions.values():
        if "map" in region:
            region["map"].pop("frames", None)


def map_cells(text: object, width: int) -> list:
    """A map's drawn text as rows of `[glyph, fg, bg, flags]` (spans.cells())."""
    return SP.cells(L.as_text(text), width=width)  # type: ignore[arg-type]


def under_canvas(rows: list[list[RD.Cell]], content: L.Rect, region: L.Rect) -> list[list[RD.Cell]]:
    """A region's rows with the map's content blanked (the canvas covers it), so a map's change touches no row."""
    out = []
    for y, row in enumerate(rows):
        if content.y <= region.y + y < content.bottom:
            a, b = max(0, content.x - region.x), max(0, min(len(row), content.right - region.x))
            row = [*row[:a], *[COVERED] * (b - a), *row[b:]]  # noqa: PLW2901  the row as sent
        out.append(row)
    return out


def under_code(rows: list[list[RD.Cell]], content: L.Rect, region: L.Rect) -> list[list[RD.Cell]]:
    """A region's rows with a code editor's text blanked (the client's editor draws it), the background kept.

    Each blanked cell takes the background of the text's own colour (the second row's), so a typed character
    touches no row; the client's editor draws the cursor line.
    """
    out = []
    plain = None
    y2 = content.y - region.y + 1
    if 0 <= y2 < len(rows) and 0 <= content.x - region.x < len(rows[y2]):
        plain = rows[y2][content.x - region.x]
    for y, row in enumerate(rows):
        if content.y <= region.y + y < content.bottom:
            a, b = max(0, content.x - region.x), max(0, min(len(row), content.right - region.x))
            fill = [RD.Cell(" ", (plain or c).fg, (plain or c).bg) for c in row[a:b]]
            row = [*row[:a], *fill, *row[b:]]  # noqa: PLW2901  the row as sent
        out.append(row)
    return out


def apply_changes(text: str, changes: list) -> str:
    """`text` with a client's changes `[from, to, inserted]` made (each against `text` as it was; none overlap)."""
    spans = sorted(((int(a), int(b), str(ins)) for a, b, ins in changes), key=lambda c: c[0], reverse=True)
    for a, b, ins in spans:
        if not 0 <= a <= b <= len(text):
            msg = f"a change {a}..{b} outside the text"
            raise ValueError(msg)
        text = text[:a] + ins + text[b:]
    return text


def play_message(rid: str, start: list, frames: list, after: list) -> dict:
    """A `play` message: the frames as the cells each changes, their milliseconds, the cells after the last.

    Each frame as the cells it changes from the one before (`start`: what the client shows), its ms,
    and `after`: the cells that differ from the last frame.
    """
    out = []
    before = start
    for ms, cells in frames:
        out.append({"ms": ms, "cells": grid_diff(before, cells)})
        before = cells
    return {"type": "play", "region": rid, "frames": out, "after": grid_diff(before, after)}


def grid_diff(a: list, b: list) -> list[list]:
    """The cells of `b` that differ from `a` (the same shape), as `[x, y, glyph, fg, bg, flags]`."""
    return [
        [x, y, *cell]
        for y, row in enumerate(b)
        for x, cell in enumerate(row)
        if y >= len(a) or x >= len(a[y]) or a[y][x] != cell
    ]


def diff(old: dict[str, dict], new: dict[str, dict]) -> dict:
    """A patch from regions `old` to `new`: the rows that changed, the regions new or moved, those gone."""
    rows: list[list] = []
    whole: list[dict] = []
    cells: dict[str, list[list]] = {}
    code: dict[str, dict] = {}
    for rid, region in new.items():
        before = old.get(rid)
        if before is None or before["box"] != region["box"] or before.get("exact") != region.get("exact"):
            whole.append(region)
            continue
        for y, (a, b) in enumerate(zip(before["lines"], region["lines"], strict=True)):
            if a != b:
                rows.append([rid, y, b])
        if "code" in region and before.get("code") != region["code"]:
            code[rid] = region["code"]
        if "map" in region:
            cells[rid] = map_diff(before.get("map"), region["map"])
            if cells[rid] is None:
                whole.append(region)
                del cells[rid]
    remove = [rid for rid in old if rid not in new]
    out = {"type": "patch", "rows": rows, "regions": whole, "remove": remove, "cells": cells}
    if code:
        out["code"] = code
    return out


def map_diff(old: dict | None, new: dict) -> list[list] | None:
    """The map cells that changed, as `[x, y, glyph, fg, bg, flags]` (None: send the map whole)."""
    same = ("at", "offset", "frame", "width")
    if old is None or any(old.get(k) != new.get(k) for k in same) or len(old["cells"]) != len(new["cells"]):
        return None
    out = []
    for y, (a, b) in enumerate(zip(old["cells"], new["cells"], strict=True)):
        if len(a) != len(b):
            return None
        out += [[x, y, *cb] for x, (ca, cb) in enumerate(zip(a, b, strict=True)) if ca != cb]
    return out


def apply(view: dict, patch: dict) -> dict:
    """The view a client holds after `patch` (what the client's painter does, for tests and the benchmark)."""
    regions = {r["id"]: {**r, "lines": [list(map(list, ln)) for ln in r["lines"]]} for r in view["regions"]}
    for rid in patch.get("remove", ()):
        regions.pop(rid, None)
    for r in patch.get("regions", ()):
        regions[r["id"]] = r
    for rid, y, line in patch.get("rows", ()):
        regions[rid]["lines"][y] = line
    for rid, code in patch.get("code", {}).items():
        regions[rid] = {**regions[rid], "code": code}
    for rid, changed in patch.get("cells", {}).items():
        grid = regions[rid]["map"]["cells"]
        for x, y, *cell in changed:
            grid[y][x] = cell
    return {**view, "regions": list(regions.values())}


def region_text(region: dict) -> list[str]:
    """A region's lines as plain text."""
    return ["".join(t for t, _ in line) for line in region["lines"]]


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
