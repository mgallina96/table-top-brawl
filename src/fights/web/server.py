"""The web server: a presenter program served to browser tabs over protocol v2 (`fight`, `editor`, `fights-web`).

    uv run fights-web --replay <saves>/<fight folder>          # a free port on 127.0.0.1, opens the browser
    uv run fights-web --icons --creature dragon                # the icon preview (fights.web.iconlab)
    uv run fights-web --replay DIR --port 8765 --no-browser    # a fixed port, no browser
    uv run fights-web --replay DIR --lan                       # every interface, with a token in the address
    uv run fight                                               # the start menu (fight's flags, and the three above)
    uv run editor                                              # the editor (editor's flags, and the three above)

Starlette on uvicorn (with websockets): `GET /` serves the client page from src/fights/web/static/ (the committed
bundle: running it never needs Node), `/ws` speaks protocol v2, one websocket per tab, each tab a `host.Session` of
the program. The first message of a tab is `hello` (its session id, from the tab's session storage, the token and its
size in cells); a session the server still holds is resumed as it was, an unknown id starts one. With `--lan` a hello
without the token is closed with code 4401 before any view is sent. Then the tab sends `key`, `text`, `click`,
`input`, `map`, `sizes`, `resize` and a code editor's `edit` and `focus`, and gets `view`, `patch`, `exit` and
`error` back (with `play`, `copy` and `scroll` before a frame), plus the patches a timer, a worker or a toast going
makes on its own.

The process ends when the program does: once every session's program has ended (ctrl+q in its tab, or the run's own
end) and no tab is still attached to one that hasn't, the server stops and `serve()` returns 0. A closed tab doesn't
end its session: it waits for a reconnect, and counts as ended once IDLE_SECONDS passed with no tab. ctrl+c in the
terminal stops the server at once and `serve()` returns 130.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import datetime as dt
import json
import secrets
import socket
import sys
import threading
import time
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import TYPE_CHECKING

import uvicorn
from starlette.applications import Starlette
from starlette.responses import FileResponse, PlainTextResponse
from starlette.routing import Mount, Route, WebSocketRoute
from starlette.staticfiles import StaticFiles
from starlette.websockets import WebSocket, WebSocketDisconnect

from fights.engine import settings as SET
from fights.web import host as H
from fights.web.watch import ChronicleWatch

if TYPE_CHECKING:
    import os
    from collections.abc import Callable

    from starlette.requests import Request
    from starlette.responses import Response
    from starlette.types import Scope

    from fights.engine.saverepo import SyncReport
    from fights.present.presenter import Program

STATIC = Path(__file__).resolve().parent / "static"
LOCAL = "127.0.0.1"
EVERYWHERE = "0.0.0.0"  # noqa: S104  --lan: every interface, on purpose (the token guards it)
BAD_TOKEN = 4401  # the close code of a hello without the LAN token
TOKEN_BYTES = 16
WORKERS = 4  # the threads the sessions' workers share
STOP_WAIT = 2  # seconds the server waits for open tabs when stopped
WIRE = (",", ":")  # json.dumps's separators for the socket: no spaces (about 11% fewer bytes)
ENDED_POLL = 0.25  # seconds between two looks at whether every program has ended
LAST_WORD = 0.5  # seconds the server stays up after the programs ended, so the tab gets the exit message
INTERRUPTED = 130  # the exit status after ctrl+c (128 + SIGINT), as a shell gives it


class FreshFiles(StaticFiles):
    """The bundle's files, each asked again on every load (`no-cache`: a 304 when unchanged).

    Their names carry no hash (`assets/index.js`), so without it a browser may keep a build's script after the next.
    """

    def file_response(
        self, full_path: os.PathLike[str] | str, stat_result: os.stat_result, scope: Scope, status_code: int = 200
    ) -> Response:
        """StaticFiles' response with `Cache-Control: no-cache`."""
        response = super().file_response(full_path, stat_result, scope, status_code)
        response.headers["Cache-Control"] = "no-cache"
        return response


class Server:
    """The server's state: the program each session runs, the sessions by id, the LAN token."""

    def __init__(self, make_program: Callable[[], Program], token: str | None = None) -> None:
        """Serve a new `make_program()` to each new session; `token`: what a hello must carry (None: none asked)."""
        self.make_program = make_program
        self.token = token
        self.pool = ThreadPoolExecutor(WORKERS, thread_name_prefix="fights-web")
        self.sessions = H.Sessions(self.new_session)
        self.watch = ChronicleWatch(self.sessions)

    def new_session(self, size: tuple[int, int]) -> H.Session:
        """A new session of a new program, told to the server's watch after each event."""
        session = H.Session(self.make_program(), size, pool=self.pool)
        session.hub = self.watch
        return session

    def finished(self) -> bool:
        """Every session's program has ended (or its tab left it longer than the host's expiry); none: False."""
        sessions = list(self.sessions.by_id.values())
        now = self.sessions.clock()
        return bool(sessions) and all(s.exited or (s.tabs == 0 and now - s.used > H.IDLE_SECONDS) for s in sessions)

    def stopped(self) -> None:
        """The server stops: each session's program and screens are told (`server_stopped()`).

        The DM app's heartbeat is removed, a fight's log file closed: the saves repo commits right after, and git on
        Windows can read a file still open for writing as empty.
        """
        for session in list(self.sessions.by_id.values()):
            for told in (session.program, *(frame.presenter for frame in session.stack)):
                if (stop := getattr(told, "server_stopped", None)) is not None:
                    stop()

    async def index(self, _request: Request) -> FileResponse | PlainTextResponse:
        """`GET /`: the client page from the committed bundle."""
        page = STATIC / "index.html"
        if not page.is_file():
            return PlainTextResponse("the client bundle is missing: npm run build in web/client/", status_code=500)
        return FileResponse(page, headers={"Cache-Control": "no-store"})

    def allowed(self, hello: object) -> bool:
        """Whether `hello` may open a session (the token, when one is asked)."""
        if self.token is None:
            return True
        given = hello.get("token") if isinstance(hello, dict) else None
        return isinstance(given, str) and secrets.compare_digest(given, self.token) and hello.get("type") == "hello"  # type: ignore[union-attr]

    def session_for(self, hello: object) -> tuple[str, H.Session]:
        """The session a hello names (resumed), or a new one, laid out for the size it carries."""
        hello = hello if isinstance(hello, dict) else {}
        sid = hello.get("session") if isinstance(hello.get("session"), str) and hello.get("session") else None
        sid = sid or secrets.token_hex(8)
        size = (hello.get("cols") or H.DEFAULT_SIZE[0], hello.get("rows") or H.DEFAULT_SIZE[1])
        session = self.sessions.get(sid, H.Session.clamp(size))
        session.set_layers(on=bool(hello.get("layers")))  # the tab's bundle draws the ground layers itself
        if "cols" in hello and "rows" in hello:
            session.resize(hello["cols"], hello["rows"])
        return sid, session

    async def socket(self, ws: WebSocket) -> None:
        """`/ws`: one tab's protocol v2."""
        await ws.accept()
        try:
            hello = json.loads(await ws.receive_text())
        except ValueError, WebSocketDisconnect:
            await ws.close(code=1002)
            return
        if not self.allowed(hello):
            await ws.close(code=BAD_TOKEN)
            return
        sid, session = self.session_for(hello)
        session.loop = asyncio.get_running_loop()
        quiet_resets(session.loop)
        self.watch.start()
        out: asyncio.Queue[dict] = asyncio.Queue()
        session.send = out.put_nowait
        session.tab_attached(on=True)
        first = session.exit_message() if session.exited else session.resend()
        await ws.send_text(json.dumps({**first, "session": sid}, separators=WIRE))
        sender = asyncio.create_task(self.forward(ws, out))
        try:
            while True:
                raw = await ws.receive_text()
                try:
                    msg = json.loads(raw)
                except ValueError:
                    msg = None
                answer = session.handle(msg)
                for play in session.take_plays():  # a motion's frames first: the patch after it holds no map cell
                    out.put_nowait(play)
                out.put_nowait(answer)
                if (more := session.rest()) is not None:  # the levels a map's first view left out
                    out.put_nowait(more)
        except WebSocketDisconnect:
            return
        finally:
            if session.send == out.put_nowait:
                session.send = None
            session.tab_attached(on=False)
            sender.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await sender

    @staticmethod
    async def forward(ws: WebSocket, out: asyncio.Queue[dict]) -> None:
        """Send what the session puts out, in order; a tab gone mid-send ends it (socket()'s loop sees it go too)."""
        while True:
            msg = await out.get()
            try:
                await ws.send_text(json.dumps(msg, separators=WIRE))
            except WebSocketDisconnect:
                return

    def app(self) -> Starlette:
        """The Starlette app: `/`, `/ws` and the bundle's files."""
        routes = [Route("/", self.index), WebSocketRoute("/ws", self.socket)]
        if STATIC.is_dir():
            routes.append(Mount("/", FreshFiles(directory=STATIC)))
        return Starlette(routes=routes)


def quiet_resets(loop: asyncio.AbstractEventLoop) -> None:
    """`loop` stops logging a tab's socket reset as it closes (Windows' proactor: WinError 10054); the rest as ever.

    A tab closed while its socket is open makes the proactor's `_call_connection_lost()` raise ConnectionResetError
    on its shutdown, which the loop logs with a traceback: harmless (the socket is gone either way), only noise. Set
    once per loop; any other error goes to the handler there was (or the default).
    """
    before = loop.get_exception_handler()
    if getattr(before, "quiet_resets", False):
        return

    def handler(lp: asyncio.AbstractEventLoop, context: dict) -> None:
        if isinstance(context.get("exception"), ConnectionResetError) and "_call_connection_lost" in repr(
            context.get("handle")
        ):
            return
        if before is not None:
            before(lp, context)
        else:
            lp.default_exception_handler(context)

    handler.quiet_resets = True  # type: ignore[attr-defined]
    loop.set_exception_handler(handler)


def create_app(folder: str | Path, token: str | None = None) -> Starlette:
    """The replay viewer's app for the fight in `folder` (SystemExit "<folder>: no fight.commands" without a log)."""
    from fights.web.replay import ReplayData, ReplayProgram  # noqa: PLC0415  the replay draws with the fight screen's code

    data = ReplayData.load(folder)
    return Server(lambda: ReplayProgram(data), token).app()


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


def add_serving(p: argparse.ArgumentParser) -> None:
    """The serving options every web command takes: --port, --lan, --no-browser."""
    p.add_argument("--port", type=int, default=0, help="the port to serve on (default: a free one)")
    p.add_argument("--lan", action="store_true", help="serve on every interface, with a token in the address")
    p.add_argument("--no-browser", action="store_true", help="don't open the browser")


def parser() -> argparse.ArgumentParser:
    """The command line of fights-web: `--replay DIR` or `--icons` (exclusive), the serving options, `--setting`."""
    p = argparse.ArgumentParser(
        prog="fights-web", description="A read-only replay of a fight folder, or the icon preview, in the browser."
    )
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--replay", metavar="DIR", help="the fight folder to replay (its fight.commands)")
    mode.add_argument("--icons", action="store_true", help="the icon preview: a fighter's icon as a fight draws it")
    icons = p.add_argument_group("the icon preview (--icons)")
    icons.add_argument("--map", metavar="NAME", help="the map (a name or a file; default: the setting's first)")
    who = icons.add_mutually_exclusive_group()
    who.add_argument("--fighter", metavar="NAME", help="a sheet (a name or a file)")
    who.add_argument("--creature", metavar="ID", help="a common creature template")
    icons.add_argument("--icon", metavar="PATH", help="an SVG file shown instead of the sheet's icon, watched")
    add_serving(p)
    SET.add_argument(p)
    return p


def serve(
    make_program: Callable[[], Program],
    *,
    port: int = 0,
    lan: bool = False,
    browser: bool = True,
    saves: str | Path | None = None,
    launched: Callable[[SyncReport], None] | None = None,
) -> int:
    """Serve `make_program()` to every tab until its programs end or ctrl+c (prints the address); the exit status.

    `saves` (the `fight --web` paths: their --logs; None for the replay, the icons and the DM app): the saves repo's
    launch step runs before the server takes connections (its report printed, then handed to `launched`, which puts
    a warning on the start menu), and its close step after the server stops (saverepo.py: a folder that isn't a repo
    root is never touched).
    """
    started = dt.datetime.now()  # noqa: DTZ005  the player's own clock, as the session's folders are named
    from fights.engine import saverepo as SR  # noqa: PLC0415  git and the chronicle's file names: only to serve

    if saves is not None:
        report = SR.launch(saves)
        _report(report)
        if hint := SR.old_saves_note(saves):
            print(hint, flush=True)  # noqa: T201  the start menu's hint, on the console too
        if launched is not None:
            launched(report)
    server = Server(make_program, secrets.token_urlsafe(TOKEN_BYTES) if lan else None)
    host = EVERYWHERE if lan else LOCAL
    port = port or free_port(host)
    url = f"http://{lan_address()}:{port}/?token={server.token}" if lan else f"http://{LOCAL}:{port}/"
    print(url, flush=True)  # noqa: T201  the command line says where it serves
    config = uvicorn.Config(
        server.app(),
        host=host,
        port=port,
        log_level="warning",
        ws="websockets-sansio",
        timeout_graceful_shutdown=STOP_WAIT,  # an open tab doesn't keep ctrl+c waiting
    )
    running = uvicorn.Server(config)
    if browser:
        threading.Thread(target=_open_when_up, args=(running, url), daemon=True).start()
    done = threading.Event()
    threading.Thread(target=_stop_when_ended, args=(server, running, done), daemon=True).start()
    status = 0
    try:
        running.run()
    except KeyboardInterrupt, asyncio.CancelledError:  # ctrl+c: uvicorn stopped, then raised it again
        print("stopped", flush=True)  # noqa: T201  the command line says it is done
        status = INTERRUPTED
    finally:
        done.set()
        server.stopped()
        if saves is not None:
            _report(SR.close(saves, started, waiting=lambda line: print(f"saves: {line}", flush=True)))  # noqa: T201  a wait is said
    return status


def _stop_when_ended(server: Server, running: uvicorn.Server, done: threading.Event) -> None:
    """Tell uvicorn to stop once every program has ended (Server.finished()), the exit message sent first."""
    while not done.wait(ENDED_POLL):
        if server.finished():
            time.sleep(LAST_WORD)
            running.should_exit = True
            return


def _report(report: SyncReport) -> None:
    """A sync step's report on the console."""
    for line in report.lines():
        print(line, flush=True)  # noqa: T201  the command line says what it synced


def _noted(args: argparse.Namespace) -> Callable[[SyncReport], None]:
    """What serve() does with the launch's report: its warning kept on `args` for the start menu's message line."""

    def keep(report: SyncReport) -> None:
        args.sync_note = report.note

    return keep


def start_menu(args: argparse.Namespace) -> Program:
    """The start menu of `fight --web` for a new tab: fight's folders, only its own screens (the rest say so)."""
    from fights.present.start.screens import StartMenu  # noqa: PLC0415  what `fight --web` serves

    return StartMenu(
        logs=args.logs,
        fighters=args.fighters,
        scenarios=args.scenarios,
        tournaments=args.tournaments,
        campaigns=args.campaigns,
        worlds=getattr(args, "worlds", None),
        note=getattr(args, "sync_note", ""),
        given=getattr(args, "given_folders", set()),
        only_menu=True,
    )


def play_loop(p: argparse.ArgumentParser, args: argparse.Namespace) -> Program:
    """The play loop of `fight --web` for a new tab: the start menu and the fights it opens (PlayLoop)."""
    from fights.present.loop import PlayLoop  # noqa: PLC0415  what `fight --web` serves

    return PlayLoop(p, args)


def serve_start_menu(args: argparse.Namespace, p: argparse.ArgumentParser | None = None) -> int:
    """`fight --web`: the start menu served to every tab until interrupted (each tab a loop of its own).

    With `p` (fight's parser) the menu's fights, scenarios and fight folders play in the tab (the play loop); without
    it, the menu alone (what leaves it says it isn't here yet).
    """
    make = (lambda: play_loop(p, args)) if p is not None else (lambda: start_menu(args))
    return serve(
        make, port=args.port, lan=args.lan, browser=not args.no_browser, saves=args.logs, launched=_noted(args)
    )


def serve_fight(args: argparse.Namespace, first: object, again: Callable[[], object]) -> int:
    """`fight --web` with a fight: `first` (its FightSetup) for the first tab, a new one (`again()`) for each other."""
    from fights.present.fight.screen import FightProgram  # noqa: PLC0415  the fight only when one is played
    from fights.present.fight.setup import SlotsToFill  # noqa: PLC0415
    from fights.present.loop import ScenarioFight  # noqa: PLC0415

    setups = [first]

    def make() -> Program:
        setup = setups.pop() if setups else again()
        if isinstance(setup, SlotsToFill):
            return ScenarioFight(setup)
        return FightProgram(setup)  # type: ignore[arg-type]

    return serve(make, port=args.port, lan=args.lan, browser=not args.no_browser, saves=args.logs)


def serve_flow(args: argparse.Namespace, first: Program, again: Callable[[], Program | None]) -> int:
    """`fight --web` with a tournament or a campaign: `first` (its flow) for the first tab, a new one for each other."""
    flows: list[Program] = [first]

    def make() -> Program:
        flow = flows.pop() if flows else again()
        if flow is None:  # the command line named a run: a new one per tab
            msg = "no run to serve"
            raise RuntimeError(msg)
        return flow

    return serve(make, port=args.port, lan=args.lan, browser=not args.no_browser, saves=args.logs)


def serve_dm(args: argparse.Namespace) -> int:
    """`fight --web --dm DIR`: the DM app of the chronicle in DIR on a server of its own (its own port and LAN token).

    Every tab is a session of the DM app with its own `Chronicle` on the folder; the heartbeat is kept while a tab is
    connected and removed when the server stops.
    """
    from fights.present.world.screen import DMProgram  # noqa: PLC0415  the DM app only when asked for

    return serve(
        lambda: DMProgram(args.dm, tiles=getattr(args, "tiles", None)),
        port=args.port,
        lan=args.lan,
        browser=not args.no_browser,
    )


def main(argv: list[str] | None = None) -> int:
    """Serve the replay of `--replay DIR`, or the icon preview (`--icons`), until interrupted; returns the exit code."""
    from fights.web.replay import ReplayData, ReplayProgram  # noqa: PLC0415  the replay draws with the fight screen's code

    p = parser()
    args = p.parse_args(argv)
    if args.icons:
        return serve_icons(p, args)
    folder = Path(args.replay)
    try:
        recorded = (folder / "fight.settings").is_file()
        SET.activate(SET.for_run(folder, args.setting) if recorded else SET.choose(args.setting))
    except SystemExit as e:
        p.error(str(e))
    data = ReplayData.load(folder)
    return serve(lambda: ReplayProgram(data), port=args.port, lan=args.lan, browser=not args.no_browser)


def serve_icons(p: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    """`fights-web --icons`: the icon preview of the setting's (`--setting`) fighter, map and icon file."""
    from fights.web.iconlab import IconLabProgram, setup_from  # noqa: PLC0415  only when asked for

    try:
        SET.activate(SET.choose(args.setting))
    except SystemExit as e:
        p.error(str(e))
    setup = setup_from(args, p.error)
    return serve(lambda: IconLabProgram(setup), port=args.port, lan=args.lan, browser=not args.no_browser)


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
