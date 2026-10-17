"""Waiting helpers for the Textual tests (editor.py, fight.py driven with App.run_test()).

A TUI test never asserts right after a bare `pilot.pause()`: a handler may run a round later (a `Changed` message
posted by setting an Input's value, a `call_later` / `call_after_refresh`, a worker), and under load one pause doesn't
always cover it. Instead it awaits what it asserts:

- `await until(pilot, lambda: <the assertion>)` pauses until the condition holds, bounded by time;
- `await settled(pilot)` pauses until nothing is pending, for "after this, everything has happened" places.

Both fail after `timeout` seconds with a message naming what they waited for.
"""

from __future__ import annotations

import asyncio
import inspect
import time

TIMEOUT = 5.0


def _describe(cond) -> str:
    try:
        return inspect.getsource(cond).strip()
    except (OSError, TypeError):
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
