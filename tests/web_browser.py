"""The browser for the `web` tests and the UI benchmark (no test here): Playwright's Chromium, and a server in a thread.

`launch(p)` starts Playwright's own Chromium, or else the newest Chromium headless shell found in Playwright's
browsers folder (`PLAYWRIGHT_BROWSERS_PATH`, else `~/.cache/ms-playwright`), so a machine whose Chromium build is
another Playwright's still runs the `web` tests; None when neither starts (the test skips). `serving(app)` runs a
Starlette app on a free port in a thread and yields its address. `poll()` and `field_focused()` are the tests' waits
(the browser itself is conftest.py's session-wide `chromium` fixture).
"""

from __future__ import annotations

import asyncio
import contextlib
import os
import threading
import time
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable

SHELL = Path("chrome-headless-shell-linux64") / "chrome-headless-shell"
CHROME = Path("chrome-linux64") / "chrome"


def candidates() -> list[Path]:
    """Chromium executables in Playwright's browsers folder, the newest build first."""
    root = Path(os.environ.get("PLAYWRIGHT_BROWSERS_PATH") or Path.home() / ".cache" / "ms-playwright")
    if not root.is_dir():
        return []
    found = [d / SHELL for d in root.glob("chromium_headless_shell-*")] + [d / CHROME for d in root.glob("chromium-*")]
    return sorted((p for p in found if p.is_file()), key=lambda p: p.parent.parent.name, reverse=True)


def launch(p: object) -> tuple[object | None, str]:
    """A launched Chromium (or None) and why it couldn't start."""
    try:
        return p.chromium.launch(), ""  # type: ignore[attr-defined]
    except Exception as e:  # noqa: BLE001  any launch failure: try the browsers folder's
        why = str(e).splitlines()[0]
    for exe in candidates():
        with contextlib.suppress(Exception):
            return p.chromium.launch(executable_path=str(exe)), ""  # type: ignore[attr-defined]
    return None, f"Playwright's Chromium isn't installed (uv run playwright install chromium): {why}"


class Pages:
    """A browser lent to one test: `new_page()` as Browser.new_page() (each page in a context of its own, so no
    storage is shared), and close() closes every page it opened (a page left open would keep its socket and clock)."""

    def __init__(self, browser: object) -> None:
        self.browser = browser
        self.opened: list = []

    def new_page(self, **kw: object) -> object:
        """A new page (Browser.new_page()'s arguments)."""
        page = self.browser.new_page(**kw)  # type: ignore[attr-defined]
        self.opened.append(page)
        return page

    def close(self) -> None:
        """Close the pages opened (one already closed is left alone)."""
        for page in self.opened:
            with contextlib.suppress(Exception):
                page.close()
        self.opened.clear()


def poll(page: object, ok: object, timeout: float = 10.0) -> None:
    """Until `ok()` holds on the server's side (the page's messages are answered on the server's thread).

    The page's own clock turns between tries (Playwright's wait), so its messages go out while the test waits.
    """
    deadline = time.monotonic() + timeout
    while not ok():  # type: ignore[operator]
        if time.monotonic() > deadline:
            raise AssertionError("not reached in the browser")
        page.wait_for_timeout(20)  # type: ignore[attr-defined]


def on_server[T](session: object, call: Callable[[], T]) -> T:
    """`call()` run on the server's thread, its result: what a test does to a presenter by hand, never while the server
    answers the page's own message (two threads in one presenter break it, now and then)."""

    async def run() -> T:
        return call()

    return asyncio.run_coroutine_threadsafe(run(), session.loop).result(timeout=30)  # type: ignore[attr-defined]


FRAMES_JS = "n => new Promise(done => { const on = k => k ? requestAnimationFrame(() => on(k - 1)) : done(); on(n); })"


def frames(page: object, n: int = 2) -> None:
    """Until the page has run `n` more animation frames (what a message just received paints is on the canvas)."""
    page.evaluate(FRAMES_JS, n)  # type: ignore[attr-defined]


def settled[T](page: object, read: Callable[[], T], quiet: float = 0.25, timeout: float = 15.0) -> T:
    """`read()` once it has read the same for `quiet` seconds: an animation on the page (a motion's last frames, a
    label tipping over) has ended. Fails after `timeout`."""
    deadline = time.monotonic() + timeout
    last, since = read(), time.monotonic()
    while time.monotonic() - since < quiet:
        if time.monotonic() > deadline:
            raise AssertionError("the page never settled")
        frames(page, 1)
        now = read()
        if now != last:
            last, since = now, time.monotonic()
    return last


def window_of(page: object, mid: str = "map") -> tuple[list[float], float]:
    """The cells of map `mid`'s level the browser shows (column, row, columns, rows: whole but during a drag) and its
    zoom."""
    got = page.evaluate(  # type: ignore[attr-defined]
        "id => { const d = document.querySelector(`canvas[data-map=${id}]`).dataset; return [d.window, d.zoom]; }", mid
    )
    return [float(v) if "." in v else int(v) for v in got[0].split(",")], float(got[1])


def cell_box(page: object, cell: tuple[int, int], mid: str = "map") -> tuple[float, float, float, float]:
    """Where map `mid` shows `cell` (of the level's own columns and rows) on its flat canvas: left, top, width, height
    in CSS pixels."""
    (x0, y0, *_), zoom = window_of(page, mid)
    root = "getComputedStyle(document.documentElement).getPropertyValue"
    w, h = page.evaluate(f"[2 * parseFloat({root}('--cell')), parseFloat({root}('--line'))]")  # type: ignore[attr-defined]
    return (cell[0] - x0) * w * zoom, (cell[1] - y0) * h * zoom, w * zoom, h * zoom


def cell_on(page: object, cell: tuple[int, int], mid: str = "map") -> tuple[float, float]:
    """The middle of `cell` of map `mid` on the page, for the mouse."""
    box = page.locator(f"canvas[data-map={mid}]").bounding_box()  # type: ignore[attr-defined]
    x, y, w, h = cell_box(page, cell, mid)
    return box["x"] + x + w / 2, box["y"] + y + h / 2


def key_window(page: object, key: str, mid: str = "map") -> list[int]:
    """`key` pressed and the window it moved to, on the frames that follow (no answer waited for)."""
    page.keyboard.press(key)  # type: ignore[attr-defined]
    frames(page)
    return window_of(page, mid)[0]


@contextlib.contextmanager
def silent(page: object, session: object, monkeypatch: object):
    """The server doesn't answer while the block runs (its messages wait their turn): yields what they were once it
    answers again at the end, each the map's action (a mouse's, `cursor`) or the message's type."""
    gate, handle, asked = threading.Event(), session.handle, []  # type: ignore[attr-defined]

    def slow(msg: object) -> object:
        gate.wait(30)
        asked.append(msg.get("action") or msg.get("type"))  # type: ignore[attr-defined]
        return handle(msg)

    monkeypatch.setattr(session, "handle", slow)  # type: ignore[attr-defined]
    try:
        yield asked
    finally:
        gate.set()
    settled(page, lambda: len(asked))


def field_focused(page: object, fid: str) -> None:
    """Until text field `fid`'s <input> holds the browser's focus (the caret a player sees before typing)."""
    page.wait_for_function(f"document.activeElement?.dataset?.field === {fid!r}", timeout=15000)  # type: ignore[attr-defined]


@contextlib.contextmanager
def serving(app: object):
    """`app` served on a free port of 127.0.0.1 in a thread: yields "http://127.0.0.1:<port>/"."""
    import uvicorn  # noqa: PLC0415  only the browser tests serve

    from fights.web import server as SV  # noqa: PLC0415

    port = SV.free_port()
    config = uvicorn.Config(app, port=port, log_level="warning", ws="websockets-sansio", timeout_graceful_shutdown=1)
    server = uvicorn.Server(config)  # a tab still open closes a second after the test: no wait for it
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started:
        assert time.monotonic() < deadline, "the server didn't start"
        time.sleep(0.01)
    try:
        yield f"http://127.0.0.1:{port}/"
    finally:
        server.should_exit = True
        thread.join(timeout=10)
