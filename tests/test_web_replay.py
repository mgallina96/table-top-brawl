"""The web replay viewer (web-replay spec, web-spike change): the presenter, the server and protocol v0, the client.

Every test plays on the fixture fight of tests/web_fight.py (Dogs in the Alley, four entries) in tmp_path. The browser
test carries `web` and is skipped when Playwright's Chromium isn't installed (`uv run playwright install chromium`).
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import shutil
import sys
import threading
import time
from pathlib import Path

import pytest
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from fights import fight as F
from fights.engine import paths
from fights.engine import resolve as R
from fights.ui.fight.layout import screen_layout
from fights.ui.mapview import Viewport, map_text
from fights.web import replay as RP
from fights.web import server as SV
from fights.web import spans as SP
from tui import start
from web_fight import ENTRIES, dogs_fight

SIZE = (160, 45)


@pytest.fixture
def folder(tmp_path) -> Path:
    return dogs_fight(tmp_path / "dogs")


@pytest.fixture
def data(folder) -> RP.ReplayData:
    return RP.ReplayData.load(folder)


def header_text(view: dict) -> str:
    return "".join(t for t, _ in view["panes"]["header"]["spans"])


def apply(view: dict, patch: dict) -> dict:
    """The view a client holds after `patch` (protocol v0: whole panes replaced, map cells set one by one)."""
    out = json.loads(json.dumps(view))
    out["entry"], out["count"] = patch["entry"], patch["count"]
    out["panes"].update(json.loads(json.dumps(patch["panes"])))
    for x, y, *cell in patch["cells"]:
        out["panes"]["map"]["cells"][y][x] = cell
    return out


def files_of(folder: Path) -> dict:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()}


# =========================================================================== the presenter


def test_a_fight_opens_at_its_last_entry(data):
    replay = RP.Replay(data)
    assert data.count == ENTRIES and replay.entry == ENTRIES
    assert f"dogs · entry {ENTRIES} of {ENTRIES}" in header_text(replay.view())


@pytest.mark.tui_fight
def test_the_same_roster_as_the_fight_screen(folder, tmp_path, monkeypatch):
    """Scenario "The same roster as the fight screen": the viewer's roster spans are the Textual roster's text, span for
    span. The Textual screen resumes a copy (its start begins the next turn, an entry of its own), and the viewer opens
    that copy as the screen left it; the screen's selected target is cleared first, since a replay has none."""
    copy = tmp_path / "copy"
    shutil.copytree(folder, copy)
    apps = []
    monkeypatch.setattr(F.FightApp, "run", lambda self: apps.append(self))
    monkeypatch.setattr(sys, "argv", ["fight.py", "--resume", str(copy), "--tiles", "dark"])
    assert F.main() == 0
    app = apps[0]

    async def go():
        async with app.run_test(size=SIZE) as pilot:
            await start(app, pilot)
            app.target_id = None
            app.roster.refresh_roster_text()
            return app.roster_text

    shown = asyncio.run(go())
    replay = RP.Replay(RP.ReplayData.load(copy))
    replay.resize(*SIZE)
    view = replay.view()
    assert view["panes"]["side"]["spans"] == SP.spans(shown)
    assert "".join(t for t, _ in view["panes"]["side"]["spans"]) == shown.plain
    assert "▶" in shown.plain  # someone's turn: the actor's mark is part of what matched


def test_the_map_cell_by_cell(data):
    """Scenario "The map cell by cell": at 160x45 the map pane's cells are map_text()'s for that state in the window
    screen_layout(160, 45, ...) gives (centred on the actor, the actor's free move shaded, as at a turn's start)."""
    replay = RP.Replay(data)
    replay.resize(*SIZE)
    view = replay.view()
    state = data.states[-1]
    grid, chars = state.defs.grid, state.scene()
    sizes = screen_layout(*SIZE, pane=True, grid_h=grid["h"], rulers=False)
    actor = next(c for c in chars if R.fid(c) == state.turns.order[state.turns.at])
    win = Viewport.whole(grid).fit(grid, *sizes["window"]).centre_on(R.position(actor))
    with R.seen_traps({"spent": state.traps.spent, "revealed": state.traps.revealed}):
        text = map_text(grid, chars, sides=state.sides, colors=dict(replay.colors), actor=actor, auto=data.auto,
                        shade=R.reachable(actor, chars, grid, state.sides), objects=state.ground, window=win,
                        tileset="dark")
    pane = view["panes"]["map"]
    assert pane["cells"] == SP.cells(text)
    assert pane["frame"] == list(sizes["window"])
    assert len(pane["cells"]) == win.rows and all(len(row) == win.cols for row in pane["cells"])
    assert pane["box"][3] == sizes["map"]


def test_back_and_forth(data):
    """Scenario "Back and forth": ←, home, → read entry 3, 0 and 1 of 4, each view equal to one built fresh, and each
    patch turns the view before into it."""
    replay = RP.Replay(data)
    held = replay.send(replay.view())
    for key, entry in (("left", 3), ("home", 0), ("right", 1)):
        patch = replay.handle({"type": "key", "key": key})
        assert patch["type"] == "patch" and patch["entry"] == entry
        fresh = RP.Replay(data, entry=entry).view()
        assert f"entry {entry} of {ENTRIES}" in header_text(fresh)
        assert replay.view() == fresh
        held = apply(held, patch)
        assert held == fresh


def test_stepping_stops_at_the_ends(data):
    replay = RP.Replay(data)
    replay.send(replay.view())
    assert replay.handle({"type": "key", "key": "right"}) == {"type": "patch", "entry": ENTRIES, "count": ENTRIES,
                                                               "panes": {}, "cells": []}
    replay.handle({"type": "key", "key": "home"})
    assert replay.handle({"type": "key", "key": "left"})["panes"] == {}


def test_only_what_changed(data):
    """Scenario "Only what changed": ← takes back Aida's one-cell move; the patch's map part is the cells that changed
    (her two cells and the shading round them), not the whole map."""
    replay = RP.Replay(data)
    before = replay.send(replay.view())
    aida_now = next(R.position(c) for c in data.states[-1].scene() if c["name"] == "Aida Grassi")
    aida_then = next(R.position(c) for c in data.states[-2].scene() if c["name"] == "Aida Grassi")
    assert abs(aida_now[0] - aida_then[0]) + abs(aida_now[1] - aida_then[1]) == 1
    patch = replay.handle({"type": "key", "key": "left"})
    after = replay.view()
    assert "map" not in patch["panes"]
    old, new = before["panes"]["map"]["cells"], after["panes"]["map"]["cells"]
    differ = {(x, y) for y, row in enumerate(new) for x, cell in enumerate(row) if old[y][x] != cell}
    assert {(x, y) for x, y, *_ in patch["cells"]} == differ
    win = replay.window(replay.actor(data.states[-2].scene()))
    assert {win.from_cell(aida_now), win.from_cell(aida_then)} <= differ
    total = sum(len(row) for row in new)
    assert len(differ) < total // 10


def test_read_only(folder, data):
    """Scenario "Read only": stepping to the opening and back, resizing, reconnecting and stopping the server leave every
    file of the folder byte for byte as it was."""
    before = files_of(folder)
    replay = RP.Replay(data)
    replay.handle({"type": "key", "key": "home"})
    replay.handle({"type": "key", "key": "end"})
    replay.handle({"type": "resize", "cols": 120, "rows": 40})
    with TestClient(SV.create_app(folder)) as client:
        for _ in range(2):  # a tab, then the same tab reloaded
            with client.websocket_connect("/ws") as ws:
                ws.send_json({"type": "hello", "session": "tab"})
                ws.receive_json()
                for key in ("home", "end"):
                    ws.send_json({"type": "key", "key": key})
                    ws.receive_json()
    assert files_of(folder) == before


# =========================================================================== the server and protocol v0


def test_serving_a_fight(folder, monkeypatch, capsys):
    """Scenario "Serving a fight": --port 8765 --no-browser prints the address, and GET / answers the client page."""
    ran = []
    monkeypatch.setattr(SV.uvicorn.Server, "run", lambda self: ran.append(self.config.port))
    assert SV.main(["--replay", str(folder), "--port", "8765", "--no-browser"]) == 0
    assert capsys.readouterr().out.strip() == "http://127.0.0.1:8765/"
    assert ran == [8765]
    with TestClient(SV.create_app(folder)) as client:
        page = client.get("/")
        assert page.status_code == 200
        assert '<div id="app">' in page.text
        assert client.get("/assets/index.js").status_code == 200


def test_no_fight_there(tmp_path):
    """Scenario "No fight there": an empty folder stops with the engine's message (a SystemExit with a message exits
    non-zero)."""
    empty = tmp_path / "empty"
    empty.mkdir()
    with pytest.raises(SystemExit) as e:
        SV.main(["--replay", str(empty), "--no-browser"])
    assert str(e.value) == f"{empty}: no fight.commands"


def test_the_wrong_token(data):
    """Scenario "The wrong token": with --lan's token, a hello with another token is closed (4401) before any view."""
    app = SV.Viewer(data, token="the-right-one").app()
    with TestClient(app) as client, client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "hello", "session": None, "token": "another"})
        with pytest.raises(WebSocketDisconnect) as e:
            ws.receive_json()
    assert e.value.code == SV.BAD_TOKEN


def test_the_right_token_and_no_token_on_localhost(data):
    with TestClient(SV.Viewer(data, token="the-right-one").app()) as client, client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "hello", "token": "the-right-one"})
        assert ws.receive_json()["type"] == "view"
    with TestClient(SV.Viewer(data).app()) as client, client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "hello"})
        assert ws.receive_json()["type"] == "view"


def test_lan_binds_everywhere_with_a_token(folder, monkeypatch, capsys):
    ran = []
    monkeypatch.setattr(SV.uvicorn.Server, "run", lambda self: ran.append(self.config.host))
    SV.main(["--replay", str(folder), "--port", "8765", "--no-browser", "--lan"])
    url = capsys.readouterr().out.strip()
    assert ran == ["0.0.0.0"] and ":8765/?token=" in url and len(url.split("token=")[1]) >= 16


def test_laid_out_for_the_window(data):
    """Scenario "Laid out for the window": a resize to 160x45 gets a whole view whose panes are screen_layout()'s."""
    with TestClient(SV.Viewer(data).app()) as client, client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "hello"})
        assert ws.receive_json()["version"] == 0
        ws.send_json({"type": "resize", "cols": 160, "rows": 45})
        view = ws.receive_json()
    sizes = screen_layout(160, 45, pane=True, grid_h=data.states[-1].defs.grid["h"], rulers=False)
    panes = view["panes"]
    assert view["type"] == "view" and view["size"] == [160, 45]
    assert panes["side"]["box"] == [0, 1, sizes["side"], sizes["main"]]
    assert panes["map"]["box"] == [sizes["side"], 1, 160 - sizes["side"], sizes["map"]]
    assert panes["map"]["frame"] == list(sizes["window"])
    assert panes["log"]["box"] == [0, 1 + sizes["main"], 160, sizes["log"]]
    assert panes["turn"]["box"][2] == sizes["turn"]
    assert panes["header"]["box"] == [0, 0, 160, 1] and panes["footer"]["box"] == [0, 44, 160, 1]


def test_a_message_it_doesnt_know(data):
    """Scenario "A message it doesn't know": `dance` gets an error back, and a key sent next still gets its patch."""
    with TestClient(SV.Viewer(data).app()) as client, client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "hello"})
        ws.receive_json()
        ws.send_json({"type": "dance"})
        assert ws.receive_json()["type"] == "error"
        ws.send_json({"type": "key", "key": "left"})
        answer = ws.receive_json()
    assert answer["type"] == "patch" and answer["entry"] == ENTRIES - 1


def test_reloading_the_page(data):
    """Scenario "Reloading the page": a tab at entry 2 reconnects with its session id and is shown entry 2; an unknown
    id starts at the last entry."""
    with TestClient(SV.Viewer(data).app()) as client:
        with client.websocket_connect("/ws") as ws:
            ws.send_json({"type": "hello", "session": "tab-1"})
            assert ws.receive_json()["session"] == "tab-1"
            for _ in range(2):
                ws.send_json({"type": "key", "key": "left"})
                ws.receive_json()
        with client.websocket_connect("/ws") as ws:
            ws.send_json({"type": "hello", "session": "tab-1"})
            again = ws.receive_json()
        with client.websocket_connect("/ws") as ws:
            ws.send_json({"type": "hello", "session": "tab-2"})
            other = ws.receive_json()
    assert again["entry"] == 2 and f"entry 2 of {ENTRIES}" in header_text(again)
    assert other["entry"] == ENTRIES


def test_hello_carries_the_size(data):
    with TestClient(SV.Viewer(data).app()) as client, client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "hello", "cols": 120, "rows": 40})
        assert ws.receive_json()["size"] == [120, 40]


# =========================================================================== spans, the theme, the bundle


def test_spans_resolve_colours_as_textual_does():
    """Named colours through MONOKAI (Textual's dark terminal theme), dim blended 66% toward the background, reverse
    swapped, the default colours the pane's."""
    from rich.text import Text
    from textual._ansi_theme import MONOKAI as TEXTUAL_MONOKAI
    from rich.terminal_theme import MONOKAI

    assert list(MONOKAI.ansi_colors) == list(TEXTUAL_MONOKAI.ansi_colors)
    t = Text()
    t.append("a", style="magenta")
    t.append("b", style="dim")
    t.append("c", style="reverse #ff0000 on #0000ff")
    assert SP.spans(t, "#e0e0e0", "#121212") == [
        ["a", {"fg": "#f4005f", "bg": "#121212"}],
        ["b", {"fg": "#999999", "bg": "#121212"}],  # what the Textual screen shows for dim text on its background
        ["c", {"fg": "#0000ff", "bg": "#ff0000"}],
    ]


def test_the_maps_cells_are_cut_as_rich_renders_them(data):
    """spans.py cuts map_text()'s text at its spans directly; the cells are the ones Rich's own rendering gives."""
    replay = RP.Replay(data)
    text, _win = replay.map_text(data.states[-1].scene(), replay.actor(data.states[-1].scene()))
    rendered = [(seg.text, seg.style) for seg in text.render(SP.CONSOLE, end="") if seg.text]
    by_rich, row, pending, first = [[]], None, "", None
    for chunk, style in rendered:
        wire = SP.resolve(style, SP.theme()["foreground"], SP.theme()["background"])
        for ch in chunk:
            if ch == "\n":
                by_rich.append([])
                pending = ""
                continue
            first = wire if not pending else first
            pending += ch
            if len(pending) == 2:
                by_rich[-1].append([pending, first["fg"], first["bg"], SP.flags_of(first)])
                pending = ""
    assert SP.cells(text) == by_rich


def test_the_theme_is_textuals():
    from fights.web import theme as TH

    assert json.loads(TH.JSON_PATH.read_text(encoding="utf-8"))["tokens"] == TH.tokens()
    assert TH.CSS_PATH.read_text(encoding="utf-8") == TH.css(TH.tokens())


def sources_hash(src: Path) -> str:
    """web/client/scripts/build-info.mjs's hash: every file under src/ in sorted POSIX order, CRLF read as LF."""
    h = hashlib.sha256()
    for p in sorted(src.rglob("*"), key=lambda p: p.relative_to(src).as_posix()):
        if p.is_file():
            text = p.read_bytes().decode("utf-8").replace("\r\n", "\n")
            h.update(f"{p.relative_to(src).as_posix()}\n{text}\n".encode())
    return h.hexdigest()


def test_the_committed_bundle_is_built_from_the_sources():
    """The served page is the committed bundle: its build.json records the client's sources it was built from."""
    static = SV.STATIC
    built = json.loads((static / "build.json").read_text(encoding="utf-8"))
    assert built["sources"] == sources_hash(paths.ROOT / "web" / "client" / "src"), \
        "the bundle is stale: npm run build in web/client/ and commit src/fights/web/static/"
    assert (static / "index.html").is_file() and (static / "assets" / "index.js").is_file()
    assert (static / "fonts" / "FiraCode-Regular.woff2").is_file() and (static / "fonts" / "OFL.txt").is_file()


# =========================================================================== the browser


@pytest.fixture
def chromium():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        try:
            browser = p.chromium.launch()
        except Exception as e:  # noqa: BLE001  any launch failure means no usable Chromium here
            pytest.skip(f"Playwright's Chromium isn't installed (uv run playwright install chromium): {e}")
        yield browser
        browser.close()


@pytest.fixture
def served(data):
    """The viewer on a free port in a thread, for the browser."""
    import uvicorn

    port = SV.free_port()
    server = uvicorn.Server(uvicorn.Config(SV.Viewer(data).app(), port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started:
        assert time.monotonic() < deadline, "the server didn't start"
        time.sleep(0.01)
    yield f"http://127.0.0.1:{port}/"
    server.should_exit = True
    thread.join(timeout=10)


@pytest.mark.web
def test_a_key_in_the_browser(chromium, served):
    """Scenario "A key in the browser": ArrowLeft in Chromium, and the next paint's header reads "entry 3 of 4"."""
    page = chromium.new_page(viewport={"width": 1536, "height": 864})
    page.goto(served)
    page.wait_for_function("window.__fights && window.__fights.firstPaint !== null", timeout=15000)
    assert f"entry {ENTRIES} of {ENTRIES}" in page.inner_text("[data-pane=header]")
    page.keyboard.press("ArrowLeft")
    page.wait_for_function("window.__fights.keys.length >= 1", timeout=15000)
    assert f"entry {ENTRIES - 1} of {ENTRIES}" in page.inner_text("[data-pane=header]")
    assert page.evaluate("window.__fights.entry") == ENTRIES - 1
