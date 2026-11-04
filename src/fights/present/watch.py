"""What a host keeps for a presenter's file watches (`ctx.watch(paths, name)`) and its progress workers.

`Watches` is one presenter's watches: each name's paths with the size and modification time last seen; `look()`
stats them and answers the names whose files changed since. Every host keeps one per presenter and looks when its
clock says (the Textual adapter every `REFRESH` second, the web host once a second and after each event, the harness
after every event and on every advance). `stamp()` is the look itself, shared with the web server's watch.

`call_worker()` calls a progress worker as the context's `run_worker(fn, name, progress=True)` promises: `fn(post)`,
or `fn(post, stopped)` when it takes two arguments.
"""

from __future__ import annotations

import inspect
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

REFRESH = 1.0  # seconds between two looks at the watched files (a host's clock)
Stamp = tuple[int, int] | None  # a file's (size, modification time in ns), None when it isn't there


def stamp(path: str | Path) -> Stamp:
    """`path`'s size and modification time (None: no such file)."""
    try:
        st = Path(path).stat()
    except OSError:
        return None
    return (st.st_size, st.st_mtime_ns)


class Watches:
    """One presenter's watched files, by name: what changed since the last look."""

    def __init__(self) -> None:
        """Nothing watched."""
        self.paths: dict[str, dict[str, Stamp]] = {}

    def watch(self, paths: Iterable[str | Path], name: str) -> None:
        """Watch `paths` as `name` (a name watched again: its paths replaced), their stamps taken now."""
        self.paths[name] = {str(p): stamp(p) for p in paths}

    def unwatch(self, name: str) -> None:
        """Forget the files watched as `name`."""
        self.paths.pop(name, None)

    def look(self) -> list[str]:
        """The names one of whose files changed since the last look (their stamps kept for the next one)."""
        changed = []
        for name, files in self.paths.items():
            now = {p: stamp(p) for p in files}
            if now != files:
                files.update(now)
                changed.append(name)
        return changed

    def all_paths(self) -> set[str]:
        """Every path watched, whatever its name."""
        return {p for files in self.paths.values() for p in files}


def call_worker(fn: Callable[..., object], post: Callable[[object], None], stopped: Callable[[], bool]) -> object:
    """Run a progress worker: `fn(post, stopped)` when it takes two arguments, else `fn(post)`."""
    try:
        params = [
            p
            for p in inspect.signature(fn).parameters.values()
            if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD) and p.default is p.empty
        ]
    except TypeError, ValueError:
        params = []
    return fn(post, stopped) if len(params) >= 2 else fn(post)  # noqa: PLR2004  (post, stopped)
