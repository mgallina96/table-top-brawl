"""A tab that goes abruptly: the server ends its socket quietly (no ASGI traceback, no proactor reset logged)."""

from __future__ import annotations

import asyncio

from starlette.websockets import WebSocketDisconnect

from fights.web import server as SV


class GoneTab:
    """A socket whose tab went: every send raises WebSocketDisconnect (as Starlette does on a closing connection)."""

    def __init__(self) -> None:
        self.sent = 0

    async def send_text(self, _text: str) -> None:
        self.sent += 1
        raise WebSocketDisconnect(code=1006)


def test_a_send_to_a_gone_tab_ends_the_forwarding():
    async def run() -> int:
        out: asyncio.Queue[dict] = asyncio.Queue()
        out.put_nowait({"t": "patch"})
        ws = GoneTab()
        await asyncio.wait_for(SV.Server.forward(ws, out), timeout=1)  # returns: no exception, no hang
        return ws.sent

    assert asyncio.run(run()) == 1


class Handle:
    """What the loop's context names as the callback that raised."""

    def __init__(self, name: str) -> None:
        self.name = name

    def __repr__(self) -> str:
        return f"<Handle {self.name}()>"


def test_a_reset_on_close_isnt_logged_other_errors_are():
    loop = asyncio.new_event_loop()
    try:
        seen: list[dict] = []
        loop.set_exception_handler(lambda _lp, ctx: seen.append(ctx))
        SV.quiet_resets(loop)
        SV.quiet_resets(loop)  # once per loop: not wrapped twice
        reset = ConnectionResetError(10054, "An existing connection was forcibly closed by the remote host")
        loop.call_exception_handler(
            {"exception": reset, "handle": Handle("_ProactorBasePipeTransport._call_connection_lost")}
        )
        assert seen == []
        other = {"exception": ConnectionResetError(), "handle": Handle("Server.something_else")}
        loop.call_exception_handler(other)
        boom = {"exception": ValueError("boom"), "message": "boom"}
        loop.call_exception_handler(boom)
        assert seen == [other, boom]
    finally:
        loop.close()
