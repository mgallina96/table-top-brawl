"""The programs in the browser by default (web-app, v3-cutover): `fight` and `editor` serve their program, print the
address, end when the program ends (0 after ctrl+q, 130 on ctrl+c), and `--web` is gone.

Most tests stub uvicorn's run and talk to the Starlette app through the test client; "Quit ends the process" serves
for real on a free port in a thread and speaks to it with a websocket client.
"""

from __future__ import annotations

import json
import sys
import threading
import time

import pytest
from starlette.testclient import TestClient
from websockets.sync.client import connect

from fights import editor as E
from fights import fight as F
from fights.web import server as SV
from web_tree import node, words

SIZE = (160, 45)


def stub_uvicorn(monkeypatch) -> list:
    """uvicorn's run() replaced: the configs it was given (the port, the Starlette app)."""
    served: list = []
    monkeypatch.setattr(SV.uvicorn.Server, "run", lambda self: served.append(self.config))
    return served


def first_view(app, cols: int, rows: int) -> dict:
    """The first message a tab gets at `cols` x `rows`."""
    with TestClient(app) as client, client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "hello", "session": "tab", "cols": cols, "rows": rows})
        return ws.receive_json()


def test_the_start_menu_on_a_port(tmp_path, monkeypatch, capsys):
    """Scenario "The start menu on a port": `fight --no-browser --port 8766`: stdout has the address, and a client at
    160x45 is first shown the home, New focused and Resume beside it."""
    served = stub_uvicorn(monkeypatch)
    monkeypatch.setattr(sys, "argv", ["fight", "--no-browser", "--port", "8766", "--logs", str(tmp_path / "logs")])
    assert F.main() == 0
    assert "http://127.0.0.1:8766/" in capsys.readouterr().out.splitlines()
    view = first_view(served[0].app, *SIZE)
    assert "_____" in words(node(view, "hometitle"))
    assert [c["id"] for c in node(view, "homebuttons")["c"]] == ["home-new", "home-resume"]
    assert view["focus"] == "home-new"


# a real server and a websocket: a server that never stops fails sooner than the default
@pytest.mark.timeout(60)
def test_quit_ends_the_process(tmp_path, monkeypatch, capsys):
    """Scenario "Quit ends the process": a fight served for real; ctrl+q in the tab: the tab is told the program
    ended, and main() returns 0 (the server stopped by itself)."""
    port = SV.free_port()
    argv = ["fight", "--no-browser", "--port", str(port), "--logs", str(tmp_path / "logs")]
    argv += ["Aida Grassi", "Zoie Ross", "--map", "Night Alley", "--auto-place", "--seed", "3"]
    monkeypatch.setattr(sys, "argv", argv)
    ended: list = []
    serving = threading.Thread(target=lambda: ended.append(F.main()), daemon=True)
    serving.start()
    deadline = time.monotonic() + 20
    ws = None
    while ws is None:
        try:
            ws = connect(f"ws://127.0.0.1:{port}/ws")
        except OSError:
            assert time.monotonic() < deadline, "the server never listened"
            time.sleep(0.1)
    with ws:
        ws.send(json.dumps({"type": "hello", "session": "tab", "cols": SIZE[0], "rows": SIZE[1]}))
        assert json.loads(ws.recv(timeout=20))["type"] == "view"
        ws.send(json.dumps({"type": "key", "key": "ctrl+q"}))
        got = json.loads(ws.recv(timeout=20))
        while got["type"] != "exit":
            got = json.loads(ws.recv(timeout=20))
    serving.join(timeout=20)
    assert not serving.is_alive(), "the process didn't end with its program"
    assert ended == [0]
    assert f"http://127.0.0.1:{port}/" in capsys.readouterr().out


def test_the_editor_on_a_free_port(monkeypatch, capsys):
    """Scenario "The editor on a free port": `editor --no-browser` on the fixture data serves on a free port; a
    client at 200x50 at the printed address gets the tree focused with "Records (t)" on its border and `brace` open."""
    served = stub_uvicorn(monkeypatch)
    monkeypatch.setattr(sys, "argv", ["editor", "--no-browser"])
    assert E.main() == 0
    (url,) = [line for line in capsys.readouterr().out.splitlines() if line.startswith("http://")]
    assert url == f"http://127.0.0.1:{served[0].port}/" and served[0].port != 0
    view = first_view(served[0].app, 200, 50)
    assert view["focus"] == "tree"
    assert "Records (t)" in words(node(view, "left"))
    assert "brace" in words(node(view, "form"))


def test_an_old_command_line(monkeypatch, capsys):
    """Scenario "An old command line": `fight --web --scenario "Dogs in the Alley"` fails as argparse does on an
    unknown argument, status 2, before anything is served."""
    served = stub_uvicorn(monkeypatch)
    monkeypatch.setattr(sys, "argv", ["fight", "--web", "--scenario", "Dogs in the Alley"])
    with pytest.raises(SystemExit) as stop:
        F.main()
    assert stop.value.code == 2  # noqa: PLR2004  argparse's status for a usage error
    assert capsys.readouterr().err.strip().endswith("unrecognized arguments: --web")
    assert served == []
    monkeypatch.setattr(sys, "argv", ["editor", "--web"])
    with pytest.raises(SystemExit):
        E.main()
    assert capsys.readouterr().err.strip().endswith("unrecognized arguments: --web")


def test_ctrl_c_is_130(monkeypatch):
    """ctrl+c in the terminal: the server stops and the process ends with 130."""

    def interrupted(_self) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr(SV.uvicorn.Server, "run", interrupted)
    assert SV.serve(lambda: None, browser=False) == 130  # type: ignore[arg-type, return-value]  # noqa: PLR2004


def test_a_closed_tab_waits(monkeypatch):
    """A tab closed doesn't end the program: its session waits (not finished) until the host's expiry passes with no
    tab; an ended program finishes at once."""
    now = [0.0]
    server = SV.Server(lambda: None)  # type: ignore[arg-type, return-value]
    server.sessions.clock = lambda: now[0]

    class Ses:
        exited = False
        tabs = 0
        used = 0.0

    session = Ses()
    server.sessions.by_id["tab"] = session  # type: ignore[assignment]
    assert not server.finished()
    now[0] = SV.H.IDLE_SECONDS + 1
    assert server.finished()
    session.tabs, now[0] = 1, 10 * SV.H.IDLE_SECONDS
    assert not server.finished()  # a tab still on it
    session.exited = True
    assert server.finished()
