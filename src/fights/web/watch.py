"""The server's watch on the files its sessions watch (a chronicle's log, heartbeat and world), for table play.

Each tab is a session of its own with its own `Chronicle` on the folder; sessions meet only through the files. The
server keeps one `ChronicleWatch` for all its sessions: `after_event(session)` (after any session's event, on the
loop) looks at every other session's watched files at once and sends a frame to each that changed, so a tab sees
another tab's move on its next frame; `tick()` (every `REFRESH` second, on the loop) looks at every session's, for a
writer in another process (a second server, the Textual DM app, a terminal).
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from fights.present.watch import REFRESH

if TYPE_CHECKING:
    from fights.web.host import Session, Sessions


class ChronicleWatch:
    """One server's look at its sessions' watched files; see the module's docstring."""

    def __init__(self, sessions: Sessions) -> None:
        """The watch over `sessions` (the server's)."""
        self.sessions = sessions
        self.task: asyncio.Task | None = None

    def after_event(self, session: Session) -> None:
        """`session` handled an event: every other session watching a file looks now (a frame to those that changed)."""
        for other in list(self.sessions.by_id.values()):
            if other is not session and other.watches and other.look():
                other.changed()

    def tick(self) -> None:
        """Every session looks at its watched files (a frame to those that changed)."""
        for session in list(self.sessions.by_id.values()):
            if session.watches and session.look():
                session.changed()

    def start(self) -> None:
        """The look every REFRESH second on the running loop (once)."""
        if self.task is None:
            self.task = asyncio.get_running_loop().create_task(self.run())

    async def run(self) -> None:
        """tick() every REFRESH second, until cancelled."""
        while True:
            await asyncio.sleep(REFRESH)
            self.tick()
