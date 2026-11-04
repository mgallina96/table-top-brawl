"""The browser for the `web` tests and the UI benchmark (no test here): Playwright's Chromium, and a server in a thread.

`launch(p)` starts Playwright's own Chromium, or else the newest Chromium headless shell found in Playwright's
browsers folder (`PLAYWRIGHT_BROWSERS_PATH`, else `~/.cache/ms-playwright`), so a machine whose Chromium build is
another Playwright's still runs the `web` tests; None when neither starts (the test skips). `serving(app)` runs a
Starlette app on a free port in a thread and yields its address.
"""

from __future__ import annotations

import contextlib
import os
import threading
import time
from pathlib import Path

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
