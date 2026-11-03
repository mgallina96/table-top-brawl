"""The replay viewer's server (web spike): `fights-web --replay DIR`, the committed client bundle and protocol v0.

    uv run fights-web --replay data/logs/<fight folder>        # a free port on 127.0.0.1, opens the browser
    uv run fights-web --replay DIR --port 8765 --no-browser    # a fixed port, no browser
    uv run fights-web --replay DIR --lan                       # every interface, with a token in the address

Starlette on uvicorn (with websockets): `GET /` serves the client page from src/fights/web/static/ (the committed
bundle: running it never needs Node), `/ws` speaks protocol v0, one websocket per tab. The first message of a tab is
`hello` (its session id, from the tab's session storage, and the token); a session the server still holds is resumed
at its entry, an unknown id starts one at the last entry. With `--lan` a hello without the token is closed with code
4401 before any view is sent. The fight folder is read once and never written. Spike code: waves 1 to 3 reshape it.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import secrets
import socket
import sys
import threading
import webbrowser
from pathlib import Path
from typing import TYPE_CHECKING

import uvicorn
from starlette.applications import Starlette
from starlette.responses import FileResponse, PlainTextResponse
from starlette.routing import Mount, Route, WebSocketRoute
from starlette.staticfiles import StaticFiles
from starlette.websockets import WebSocket, WebSocketDisconnect

from fights.engine import settings as SET
from fights.web.replay import Replay, ReplayData

if TYPE_CHECKING:
    from starlette.requests import Request

STATIC = Path(__file__).resolve().parent / "static"
LOCAL = "127.0.0.1"
EVERYWHERE = "0.0.0.0"  # noqa: S104  --lan: every interface, on purpose (the token guards it)
BAD_TOKEN = 4401  # the close code of a hello without the LAN token
TOKEN_BYTES = 16


class Viewer:
    """The server's state: the fight read once, the sessions by id (kept while the server runs), the LAN token."""

    def __init__(self, data: ReplayData, token: str | None = None) -> None:
        """Serve `data`; `token`: what a hello must carry (None: no token asked)."""
        self.data = data
        self.token = token
        self.sessions: dict[str, Replay] = {}

    def session(self, sid: str | None) -> tuple[str, Replay]:
        """The session `sid` (resumed), or a new one at the last entry (under `sid`, else a fresh id)."""
        if sid and sid in self.sessions:
            return sid, self.sessions[sid]
        sid = sid or secrets.token_hex(8)
        self.sessions[sid] = Replay(self.data)
        return sid, self.sessions[sid]

    async def index(self, _request: Request) -> FileResponse | PlainTextResponse:
        """`GET /`: the client page from the committed bundle."""
        page = STATIC / "index.html"
        if not page.is_file():
            return PlainTextResponse("the client bundle is missing: npm run build in web/client/", status_code=500)
        return FileResponse(page, headers={"Cache-Control": "no-store"})

    async def socket(self, ws: WebSocket) -> None:
        """`/ws`: one tab's protocol v0 (hello first, then key, resize and click; view, patch and error back)."""
        await ws.accept()
        try:
            hello = json.loads(await ws.receive_text())
        except ValueError, WebSocketDisconnect:
            await ws.close(code=1002)
            return
        given = hello.get("token") if isinstance(hello, dict) else None
        if self.token is not None and not (
            isinstance(given, str) and secrets.compare_digest(given, self.token) and hello.get("type") == "hello"
        ):
            await ws.close(code=BAD_TOKEN)
            return
        sid, replay = self.session(hello.get("session") if isinstance(hello, dict) else None)
        if isinstance(hello, dict) and "cols" in hello and "rows" in hello:  # the window's size, on load
            replay.resize(hello["cols"], hello["rows"])
        await ws.send_text(json.dumps({**replay.send(replay.view()), "session": sid}))
        try:
            while True:
                raw = await ws.receive_text()
                try:
                    event = json.loads(raw)
                except ValueError:
                    event = None
                answer = (
                    replay.handle(event)
                    if isinstance(event, dict)
                    else {"type": "error", "message": "not a JSON object"}
                )
                await ws.send_text(json.dumps(answer))
        except WebSocketDisconnect:
            return

    def app(self) -> Starlette:
        """The Starlette app: `/`, `/ws` and the bundle's files."""
        routes = [Route("/", self.index), WebSocketRoute("/ws", self.socket)]
        if STATIC.is_dir():
            routes.append(Mount("/", StaticFiles(directory=STATIC)))
        return Starlette(routes=routes)


def create_app(folder: str | Path, token: str | None = None) -> Starlette:
    """The viewer's app for the fight in `folder` (SystemExit "<folder>: no fight.commands" without a log)."""
    return Viewer(ReplayData.load(folder), token).app()


def free_port(host: str = LOCAL) -> int:
    """A port nobody listens on now (the system's pick)."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind((host, 0))
        return s.getsockname()[1]


def lan_address() -> str:
    """This machine's address on the network (the one a route out would use), else 127.0.0.1."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("10.255.255.255", 1))
            return s.getsockname()[0]
        except OSError:
            return LOCAL


def parser() -> argparse.ArgumentParser:
    """The command line of fights-web."""
    p = argparse.ArgumentParser(prog="fights-web", description="A read-only replay of a fight folder in the browser.")
    p.add_argument("--replay", required=True, metavar="DIR", help="the fight folder to replay (its fight.commands)")
    p.add_argument("--port", type=int, default=0, help="the port to serve on (default: a free one)")
    p.add_argument("--lan", action="store_true", help="serve on every interface, with a token in the address")
    p.add_argument("--no-browser", action="store_true", help="don't open the browser")
    SET.add_argument(p)
    return p


def main(argv: list[str] | None = None) -> int:
    """Serve the replay of `--replay DIR` until interrupted; returns the exit code."""
    p = parser()
    args = p.parse_args(argv)
    folder = Path(args.replay)
    try:
        recorded = (folder / "fight.settings").is_file()
        SET.activate(SET.for_run(folder, args.setting) if recorded else SET.choose(args.setting))
    except SystemExit as e:
        p.error(str(e))
    viewer = Viewer(ReplayData.load(folder), secrets.token_urlsafe(TOKEN_BYTES) if args.lan else None)
    host = EVERYWHERE if args.lan else LOCAL
    port = args.port or free_port(host)
    url = f"http://{lan_address()}:{port}/?token={viewer.token}" if args.lan else f"http://{LOCAL}:{port}/"
    print(url, flush=True)  # noqa: T201  the command line says where it serves
    config = uvicorn.Config(viewer.app(), host=host, port=port, log_level="warning", ws="websockets-sansio")
    server = uvicorn.Server(config)
    if not args.no_browser:
        threading.Thread(target=_open_when_up, args=(server, url), daemon=True).start()
    server.run()
    return 0


def _open_when_up(server: uvicorn.Server, url: str) -> None:
    """Open `url` in the default browser once the server has started."""
    asyncio.run(_wait_started(server))
    webbrowser.open(url)


async def _wait_started(server: uvicorn.Server) -> None:
    """Return once `server` is accepting connections (or after a few seconds)."""
    for _ in range(100):
        if server.started:
            return
        await asyncio.sleep(0.05)


if __name__ == "__main__":
    sys.exit(main())
