"""Waiting helpers for the Textual tests (editor.py, fight.py driven with App.run_test()).

A TUI test never asserts right after a bare `pilot.pause()`: a handler may run a round later (a `Changed` message
posted by setting an Input's value, a `call_later` / `call_after_refresh`, a worker), and under load one pause doesn't
always cover it. Instead it awaits what it asserts:

- `await until(pilot, lambda: <the assertion>)` pauses until the condition holds, bounded by time;
- `await settled(pilot)` pauses until nothing is pending, for "after this, everything has happened" places.

Both fail after `timeout` seconds with a message naming what they waited for.

Nor does a test wait real time for an app's timer (a countdown, a delay before something happens by itself), or wait
a while to see that something did NOT happen: how long a machine takes would decide the result. `ManualTimers` puts
an app's timers and clock in the test's hand (`advance()` runs what falls due); "it won't happen" is asserted on the
state that rules it out (no timer armed, a condition false). `tests/test_layout.py` refuses a timed `pilot.pause()`.
"""

from __future__ import annotations

import asyncio
import inspect
import time

TIMEOUT = 5.0


class _ManualTimer:
    """A timer ManualTimers holds: due at `when`, every `interval` seconds when repeating; stop() drops it."""

    def __init__(self, when: float, interval: float | None, callback) -> None:
        self.when, self.interval, self.callback, self.live = when, interval, callback, True

    def stop(self) -> None:
        self.live = False


class ManualTimers:
    """An app's set_timer / set_interval and its `clock` under the test's hand: nothing fires by itself.

    Install it before the app runs (`ManualTimers(app, monkeypatch)`); `now` is the clock, `armed()` the timers still
    pending, and `advance(seconds)` moves the clock, running each callback that falls due, in order."""

    def __init__(self, app, monkeypatch, start: float = 1000.0) -> None:
        self.now = start
        self.timers: list[_ManualTimer] = []
        monkeypatch.setattr(app, "set_timer", self.set_timer)
        monkeypatch.setattr(app, "set_interval", self.set_interval)
        if hasattr(app, "clock"):
            monkeypatch.setattr(app, "clock", self.clock)

    def clock(self) -> float:
        return self.now

    def set_timer(self, delay, callback=None, **_kw) -> _ManualTimer:
        return self._add(delay, None, callback)

    def set_interval(self, interval, callback=None, **_kw) -> _ManualTimer:
        return self._add(interval, interval, callback)

    def _add(self, delay, interval, callback) -> _ManualTimer:
        timer = _ManualTimer(self.now + delay, interval, callback)
        self.timers.append(timer)
        return timer

    def armed(self) -> list[_ManualTimer]:
        return [t for t in self.timers if t.live]

    def advance(self, seconds: float) -> None:
        """Move the clock `seconds` on, running every callback due by then (a repeating one each time it is due)."""
        target = self.now + seconds
        while due := sorted((t for t in self.armed() if t.when <= target), key=lambda t: t.when):
            timer = due[0]
            self.now = timer.when
            if timer.interval:
                timer.when += timer.interval
            else:
                timer.live = False
            if timer.callback is not None:
                timer.callback()
        self.now = target


def _describe(cond) -> str:
    try:
        return inspect.getsource(cond).strip()
    except OSError, TypeError:
        return repr(cond)


async def until(pilot, cond, timeout: float = TIMEOUT, what: str | None = None):
    """Pause until `cond()` holds; fail after `timeout` seconds naming `what` (else the condition's source line).

    Returns the condition's (truthy) value."""
    deadline = time.monotonic() + timeout
    while True:
        value = cond()
        if value:
            return value
        if time.monotonic() >= deadline:
            raise AssertionError(f"timed out after {timeout:g} s waiting for {what or _describe(cond)}")
        await pilot.pause()
        await asyncio.sleep(0.002)  # pause() can return at once: let worker threads and timers run


def _nodes(app):
    """The app, every screen on the stack (modal screens and what's under them) and every widget on them."""
    seen = [app]
    for screen in list(app.screen_stack):
        seen.extend(screen.walk_children(with_self=True))
    return seen


def pending(app, workers: bool = True) -> list[str]:
    """What is still to happen: queued messages (posted messages, `call_later`), `call_next` callbacks, the screen's
    `call_after_refresh` callbacks and layout/repaint work, running workers. Empty when nothing is pending.

    The callback list and the screen's update flags are Textual internals (8.2): read with getattr, so an upgrade that
    renames them makes this see less, not crash (the stress run catches that)."""
    out = []
    for node in _nodes(app):
        queue = getattr(node, "_message_queue", None)
        if queue is not None and queue.qsize():
            out.append(f"{node!r}: {queue.qsize()} queued")
        if getattr(node, "_next_callbacks", None):
            out.append(f"{node!r}: call_next callbacks")
    for screen in list(app.screen_stack):
        if getattr(screen, "_callbacks", None):
            out.append(f"{screen!r}: call_after_refresh callbacks")
    screen = app.screen
    for s in list(app.screen_stack):
        if getattr(s, "stale", None) or getattr(s, "retrying", None) is not None:
            out.append(f"{s!r}: presenter widgets still mounting")
    for flag in ("_layout_required", "_repaint_required", "_scroll_required", "_dirty_widgets"):
        if getattr(screen, flag, None):
            out.append(f"{screen!r}: {flag}")
    if workers:
        from textual.worker import WorkerState

        busy = [w for w in app.workers if w.state in (WorkerState.PENDING, WorkerState.RUNNING)]
        if busy:
            out.append(f"workers {[w.name for w in busy]}")
    return out


async def settled(pilot, timeout: float = TIMEOUT, workers: bool = True):
    """Pause until two pauses in a row find nothing pending (see `pending()`); fail after `timeout` seconds naming
    what was still pending. Timers aren't waited for (debounces, the AI's delay): wait for their effect with
    `until()`. `workers=False` doesn't wait for running workers (a test that checks the app while it thinks)."""
    deadline = time.monotonic() + timeout
    quiet = 0
    while True:
        if getattr(pilot.app, "_exit", False) or not pilot.app.is_running:
            return  # the app is quitting: it won't lay out or refresh any more
        await pilot.pause()
        await asyncio.sleep(0)
        left = pending(pilot.app, workers)
        if not left:
            quiet += 1
            if quiet >= 2:
                return
            continue
        quiet = 0
        if time.monotonic() >= deadline:
            raise AssertionError(f"not settled after {timeout:g} s: {'; '.join(left[:5])}")
        await asyncio.sleep(0.002)


async def start(app, pilot, timeout: float = TIMEOUT, screen=None, workers: bool = True):
    """Wait for the app's own start-up signal (`app.ready`), then for whatever it left pending (`workers=False`:
    not for its workers, when the test looks at an AI that is still thinking). With `screen` (a Screen class), a
    start that stops on that screen counts too: a FightApp with a map catalog is ready only once its map picker
    has closed."""

    def up():
        return app.ready or (screen is not None and isinstance(app.screen, screen))

    name = type(app).__name__
    await until(pilot, up, timeout, what=f"{name}.ready" + (f" or {screen.__name__}" if screen else ""))
    await settled(pilot, timeout, workers)


async def press(pilot, *keys: str, workers: bool = True):
    """`pilot.press(*keys)`, then `settled()`: what the keys started has happened before the test goes on."""
    await pilot.press(*keys)
    await settled(pilot, workers=workers)


async def click(pilot, *args, **kw):
    """`pilot.click(...)`, then `settled()`; returns the click's result."""
    done = await pilot.click(*args, **kw)
    await settled(pilot)
    return done


# --------------------------------------------------------------------------- the editor's tree, by node id
#
# The editor's tree is the editor presenter's (`fights.present.editor.tree`: ids such as `group:sheet`,
# `folder:fighter:act_one`, `owner:<key>`, `action:<key>:<id>`, `map:<path>`), drawn by the adapter's Tree, whose
# nodes carry their kit id as data.


def node_id(app, rec, kind: str | None = None) -> str:
    """The tree node id of a record: an owner (its node), an object, or a one-file record of `kind` (map, ...)."""
    from fights.present.editor import tree as TR

    if getattr(rec, "scope", None) is not None:
        return TR.owner_id(rec)
    if getattr(rec, "obj", None) is not None:
        return f"object:{rec.source.path}:{rec.name}"
    return TR.doc_id(kind or app.folders.kind_of(rec), rec)


def tree_node(app, nid: str):
    """The Textual node of kit node `nid` in the editor's tree (None when it isn't drawn); on the harness its view."""
    if hasattr(app, "kit_node"):  # tests/editor_harness.py's HarnessEditor
        return app.tree_node(nid)
    return app.main.tree_nodes.get("tree", {}).get(nid)


def tree_labels(app, nid: str) -> list[str]:
    """The labels of node `nid`'s children as the presenter's tree has them."""
    from present import tree_path

    path = tree_path(app.ed.tree().nodes, nid)
    assert path is not None, f"no node {nid!r}"
    return [str(n.label) for n in path[-1].children]


def tree_label(app, nid: str) -> str:
    """Node `nid`'s label as the presenter's tree has it."""
    from present import tree_path

    path = tree_path(app.ed.tree().nodes, nid)
    assert path is not None, f"no node {nid!r}"
    return str(path[-1].label)


async def tree_to(app, pilot, nid: str):
    """The tree focused and its cursor on node `nid` (its parents opened first): what the user does with the
    arrows. `nid` may be a record (node_id()). On the harness: tests/editor_harness.py's tree_to()."""
    from textual.widgets import Tree

    if hasattr(app, "kit_node"):
        import editor_harness as EH

        return await EH.tree_to(app, pilot, nid)

    from fights.present import events as EV
    from present import tree_path

    if not isinstance(nid, str):
        nid = node_id(app, nid)
    path = tree_path(app.ed.tree().nodes, nid)
    assert path is not None, f"no node {nid!r} in the tree"
    for anc in path[:-1]:
        if not anc.expanded:
            app.ed.handle(EV.NodeToggled("tree", anc.id, expanded=True))
    app.redraw()
    tree = app.main.query_one("#tree", Tree)
    tree.focus()
    await settled(pilot)
    node = tree_node(app, nid)
    assert node is not None, f"node {nid!r} isn't drawn"
    tree.move_cursor(node)
    await until(pilot, lambda: app.ed.cursors.get("tree") == nid, what=f"the cursor on {nid}")
    await settled(pilot)
    return tree


def cell_offset(view, cell) -> tuple[int, int]:
    """Where a map cell of a MapView is, from the widget's top-left corner (the pilot's mouse `offset`): its border,
    padding, rulers and window taken into account (MapView.cell_at() read backwards)."""
    region, content = view.region, view.content_region
    col, row = view.window.from_cell(cell)
    return (
        content.x - region.x + view.pad[0] + view.ruler[0] + 2 * col,
        content.y - region.y + view.pad[1] + view.ruler[1] + row,
    )


async def drag(pilot, view, a, b):
    """A mouse drag on a map view: the button down on cell `a`, up on cell `b`, then `settled()`."""
    await pilot.mouse_down(view, offset=cell_offset(view, a))
    await pilot.mouse_up(view, offset=cell_offset(view, b))
    await settled(pilot)
