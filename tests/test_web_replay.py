"""The web replay viewer (web-replay spec): the replay program on the web host, the server and protocol v2, the client.

Every test plays on the fixture fight of tests/web_fight.py (Dogs in the Alley, four entries) in tmp_path. The browser
test carries `web` and is skipped when no Chromium starts (tests/web_browser.py).
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

import pytest
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from fights import fight as F
from fights.engine import paths
from fights.engine import resolve as R
from fights.present import kit as K
from fights.present.fight.layout import screen_layout
from fights.present.fight.roster import roster_text
from fights.present.map.draw import Viewport
from fights.present.map.draw import map_text, palette_of
from fights.web import host as H
from fights.web import replay as RP
from fights.web import server as SV
from fights.web import spans as SP
from fight_harness import run_fight, served_fights
from web_fight import ENTRIES, dogs_fight
from web_tree import node, ops_of, words

SIZE = (160, 45)


@pytest.fixture
def folder(tmp_path) -> Path:
    return dogs_fight(tmp_path / "dogs")


@pytest.fixture
def data(folder) -> RP.ReplayData:
    return RP.ReplayData.load(folder)


def session(data: RP.ReplayData, entry: int | None = None, size: tuple[int, int] = SIZE) -> H.Session:
    """A host session of the replay of `data` (at `entry`, else the last)."""
    s = H.Session(RP.ReplayProgram(data), size)
    if entry is not None:
        s.presenter.show(entry)
    return s


def header(msg: dict) -> dict:
    return next(n for n in msg["screens"][-1]["root"]["c"] if n["k"] == "Header")


def header_text(msg: dict) -> str:
    return words(header(msg))


def viewer(data: RP.ReplayData, token: str | None = None) -> SV.Server:
    return SV.Server(lambda: RP.ReplayProgram(data), token)


def files_of(folder: Path) -> dict:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()}


# =========================================================================== the presenter


def test_a_fight_opens_at_its_last_entry(data):
    s = session(data)
    assert data.count == ENTRIES and s.presenter.entry == ENTRIES
    assert f"dogs · entry {ENTRIES} of {ENTRIES}" in header_text(s.view_message())


def test_the_same_roster_as_the_fight_screen(folder, tmp_path, monkeypatch):
    """The viewer's roster is roster_text() for the fight as the fight screen holds it, span for span (the fight
    screen itself shows the fighters' bar).
    The fight screen resumes a copy (its start begins the next turn, an entry of its own), and the viewer opens that
    copy as the screen left it."""
    copy = tmp_path / "copy"
    shutil.copytree(folder, copy)
    apps = []
    served_fights(monkeypatch, apps)
    monkeypatch.setattr(sys, "argv", ["fight.py", "--resume", str(copy), "--tiles", "dark"])
    assert F.main() == 0
    shown = {}

    async def look(app, pilot):
        shown["roster"] = roster_text(
            app.chars, app.order, app.actor, sides=app.sides, colors=app.side_colors, palette=palette_of(app.tileset),
            width=screen_layout(*SIZE, pane=True, grid_h=app.grid["h"], rulers=False)["side"], grid=app.grid,
            auto=app.auto,
        )  # fmt: skip

    run_fight(apps[0], look, size=SIZE)
    shown = shown["roster"]
    s = session(RP.ReplayData.load(copy))
    roster = K.find(s.presenter.view(), "sidetext")
    assert SP.text_lines(roster.text) == SP.text_lines(shown)
    assert "▶" in shown.plain  # someone's turn: the actor's mark is part of what matched
    sent = words(node(s.view_message(), "sidetext")).split("\n")
    assert shown.plain.split("\n")[0].rstrip() in sent[0]


def test_the_map_cell_by_cell(data):
    """Scenario "The map cell by cell": at 160x45 the map region's cells are map_text()'s for that state in the window
    screen_layout(160, 45, ...) gives (centred on the actor, the actor's free move shaded, as at a turn's start)."""
    s = session(data)
    view = s.view_message()
    state = data.states[-1]
    grid, chars = state.defs.grid, state.scene()
    sizes = screen_layout(*SIZE, pane=True, grid_h=grid["h"], rulers=False)
    actor = next(c for c in chars if R.fid(c) == state.turns.order[state.turns.at])
    win = Viewport.whole(grid).fit(grid, *sizes["window"]).centre_on(R.position(actor))
    with R.seen_traps({"spent": state.traps.spent, "revealed": state.traps.revealed}):
        text = map_text(
            grid,
            chars,
            sides=state.sides,
            colors=dict(s.presenter.colors),
            actor=actor,
            auto=data.auto,
            shade=R.reachable(actor, chars, grid, state.sides),
            objects=state.ground,
            window=win,
            tileset="dark",
        )
    cells = node(view, "mapcells")
    assert cells["cells"] == SP.cells(text)
    assert cells["style"]["height"] == str(sizes["window"][1])
    assert len(cells["cells"]) == win.rows and all(len(row) == win.cols for row in cells["cells"])
    assert node(view, "map")["style"]["height"] == str(sizes["map"])


def test_back_and_forth(data):
    """Scenario "Back and forth": ←, home, → read entry 3, 0 and 1 of 4, each view equal to one built fresh, and each
    patch turns the view before into it."""
    s = session(data)
    held = s.view_message()
    for key, entry in (("left", 3), ("home", 0), ("right", 1)):
        patch = s.handle({"type": "key", "key": key})
        assert patch["type"] == "patch" and s.presenter.entry == entry
        fresh = session(data, entry).view_message()
        assert f"entry {entry} of {ENTRIES}" in header_text(fresh)
        held = H.apply(held, patch)
        assert held["screens"] == fresh["screens"]


def test_stepping_stops_at_the_ends(data):
    s = session(data)
    s.view_message()
    assert s.handle({"type": "key", "key": "right"})["ops"] == []
    s.handle({"type": "key", "key": "home"})
    assert s.handle({"type": "key", "key": "left"})["ops"] == []


def test_only_what_changed(data):
    """Scenario "Only what changed": ← takes back Aida's one-cell move; the patch's map part is the cells that changed
    (her two cells and the shading round them), not the whole map."""
    s = session(data)
    before = node(s.view_message(), "mapcells")["cells"]
    aida_now = next(R.position(c) for c in data.states[-1].scene() if c["name"] == "Aida Grassi")
    aida_then = next(R.position(c) for c in data.states[-2].scene() if c["name"] == "Aida Grassi")
    assert abs(aida_now[0] - aida_then[0]) + abs(aida_now[1] - aida_then[1]) == 1
    patch = s.handle({"type": "key", "key": "left"})
    after = node(s.resend(), "mapcells")["cells"]
    assert [op["op"] for op in ops_of(patch, "mapcells")] == ["cells"]
    differ = {(x, y) for y, row in enumerate(after) for x, cell in enumerate(row) if before[y][x] != cell}
    assert {(x, y) for x, y, *_ in ops_of(patch, "mapcells")[0]["cells"]} == differ
    win = s.presenter.window(s.presenter.actor(data.states[-2].scene()))
    assert {win.from_cell(aida_now), win.from_cell(aida_then)} <= differ
    total = sum(len(row) for row in after)
    assert len(differ) < total // 10


def test_read_only(folder, data):
    """Scenario "Read only": stepping to the opening and back, resizing, reconnecting and stopping the server leave every
    file of the folder byte for byte as it was."""
    before = files_of(folder)
    s = session(data)
    s.handle({"type": "key", "key": "home"})
    s.handle({"type": "key", "key": "end"})
    s.handle({"type": "resize", "cols": 120, "rows": 40})
    with TestClient(SV.create_app(folder)) as client:
        for _ in range(2):  # a tab, then the same tab reloaded
            with client.websocket_connect("/ws") as ws:
                ws.send_json({"type": "hello", "session": "tab"})
                ws.receive_json()
                for key in ("home", "end"):
                    ws.send_json({"type": "key", "key": key})
                    ws.receive_json()
    assert files_of(folder) == before


# =========================================================================== the server and protocol v2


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
    with TestClient(viewer(data, token="the-right-one").app()) as client, client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "hello", "session": None, "token": "another"})
        with pytest.raises(WebSocketDisconnect) as e:
            ws.receive_json()
    assert e.value.code == SV.BAD_TOKEN


def test_the_right_token_and_no_token_on_localhost(data):
    with TestClient(viewer(data, token="the-right-one").app()) as client, client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "hello", "token": "the-right-one"})
        assert ws.receive_json()["type"] == "view"
    with TestClient(viewer(data).app()) as client, client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "hello"})
        assert ws.receive_json()["type"] == "view"


def test_lan_binds_everywhere_with_a_token(folder, monkeypatch, capsys):
    ran = []
    monkeypatch.setattr(SV.uvicorn.Server, "run", lambda self: ran.append(self.config.host))
    SV.main(["--replay", str(folder), "--port", "8765", "--no-browser", "--lan"])
    url = capsys.readouterr().out.strip()
    assert ran == ["0.0.0.0"] and ":8765/?token=" in url and len(url.split("token=")[1]) >= 16


def test_laid_out_for_the_window(data):
    """Scenario "Laid out for the window": a resize to 160x45 gets a whole view whose panes have screen_layout()'s
    sizes."""
    with TestClient(viewer(data).app()) as client, client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "hello", "cols": 120, "rows": 40})
        assert ws.receive_json()["version"] == H.PROTOCOL
        ws.send_json({"type": "resize", "cols": 160, "rows": 45})
        view = ws.receive_json()
    sizes = screen_layout(160, 45, pane=True, grid_h=data.states[-1].defs.grid["h"], rulers=False)
    assert view["type"] == "view" and view["size"] == [160, 45]
    assert node(view, "side")["style"]["width"] == str(sizes["side"])
    assert node(view, "side")["style"]["height"] == str(sizes["main"])
    assert node(view, "map")["style"]["height"] == str(sizes["map"])
    assert node(view, "mapcells")["style"]["height"] == str(sizes["window"][1])
    assert node(view, "log")["style"]["height"] == str(sizes["log"])
    assert node(view, "turn")["style"]["width"] == str(sizes["turn"])


def test_a_message_it_doesnt_know(data):
    """Scenario "A message it doesn't know": `dance` gets an error back, and a key sent next still gets its patch."""
    with TestClient(viewer(data).app()) as client, client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "hello"})
        held = ws.receive_json()
        ws.send_json({"type": "dance"})
        assert ws.receive_json()["type"] == "error"
        ws.send_json({"type": "key", "key": "left"})
        answer = ws.receive_json()
    assert answer["type"] == "patch"
    assert f"entry {ENTRIES - 1} of {ENTRIES}" in header_text(H.apply(held, answer))


def test_reloading_the_page(data):
    """Scenario "Reloading the page": a tab at entry 2 reconnects with its session id and is shown entry 2; an unknown
    id starts at the last entry."""
    with TestClient(viewer(data).app()) as client:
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
    assert f"entry 2 of {ENTRIES}" in header_text(again)
    assert f"entry {ENTRIES} of {ENTRIES}" in header_text(other)


def test_hello_carries_the_size(data):
    with TestClient(viewer(data).app()) as client, client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "hello", "cols": 120, "rows": 40})
        assert ws.receive_json()["size"] == [120, 40]


# =========================================================================== spans, the theme, the bundle


def test_spans_resolve_colours_as_textual_does(snapshot):
    """Named colours through MONOKAI (Textual's dark terminal theme, frozen), dim blended 66% toward the background,
    reverse swapped, the default colours the pane's."""
    from rich.style import Style
    from rich.terminal_theme import MONOKAI

    import frozen as FZ

    colours = [tuple(c) for c in MONOKAI.ansi_colors]
    FZ.check(snapshot, list(range(len(colours))), colours)
    wire = [SP.resolve(Style.parse(s), "#e0e0e0", "#121212") for s in ("magenta", "dim", "reverse #ff0000 on #0000ff")]
    assert wire == [
        {"fg": "#f4005f", "bg": "#121212"},
        {"fg": "#999999", "bg": "#121212"},  # what the Textual screen shows for dim text on its background
        {"fg": "#0000ff", "bg": "#ff0000"},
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


def theme_disagreements(tokens: dict[str, str], css: str) -> list[str]:
    """The tokens of theme.json whose value theme.css doesn't hold: "name: theme.json X, theme.css Y"."""
    declared = dict(re.findall(r"--([\w-]+):\s*([^;]+);", css))
    return [
        f"{name}: theme.json {value.lower()}, theme.css {declared.get(name, 'missing')}"
        for name, value in tokens.items()
        if declared.get(name, "").lower() != value.lower()
    ]


def test_the_two_theme_files_agree():
    """web-app, "The two theme files agree": the server's theme.json and the client's theme.css hold the same value
    for every token; one changed alone is named with both values."""
    from fights.web import spans as SP  # noqa: PLC0415

    tokens = json.loads(SP.THEME_JSON.read_text(encoding="utf-8"))["tokens"]
    css = (paths.ROOT / "web" / "client" / "src" / "theme.css").read_text(encoding="utf-8")
    assert theme_disagreements(tokens, css) == []
    assert theme_disagreements({**tokens, "primary": "#0178d5"}, css) == ["primary: theme.json #0178d5, theme.css #0178d4"]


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
    assert built["sources"] == sources_hash(paths.ROOT / "web" / "client" / "src"), (
        "the bundle is stale: npm run build in web/client/ and commit src/fights/web/static/"
    )
    assert (static / "index.html").is_file() and (static / "assets" / "index.js").is_file()
    assert (static / "fonts" / "FiraCode-Regular.woff2").is_file() and (static / "fonts" / "OFL.txt").is_file()


# =========================================================================== the browser


@pytest.mark.web
def test_a_key_in_the_browser(chromium, data):
    """Scenario "A key in the browser": ArrowLeft in Chromium, and the header's element reads "entry 3 of 4"."""
    from web_browser import serving

    with serving(viewer(data).app()) as url:
        page = chromium.new_page(viewport={"width": 1600, "height": 900})
        page.goto(url)
        page.wait_for_function("window.__fights && window.__fights.firstPaint !== null", timeout=15000)
        assert f"entry {ENTRIES} of {ENTRIES}" in page.inner_text(".k-header")
        assert page.locator("[data-id=map] canvas[data-map=mapcells]").count() == 1
        page.keyboard.press("ArrowLeft")
        page.wait_for_function(f"document.querySelector('.k-header').innerText.includes('entry {ENTRIES - 1} of')")
        assert f"entry {ENTRIES - 1} of {ENTRIES}" in page.inner_text(".k-header")


@pytest.mark.web
def test_twelve_of_twenty_in_the_browser(chromium, data):
    """Scenario "Twelve of twenty": a fighter at 12 of 20 HP in the viewer's roster: the bar's element reads "12/20"
    centred as meter() makes it, the filled part's span bold, with `font-variant-ligatures: none`."""
    from rich.text import Text

    from fights.present.presenter import Presenter, Program
    from fights.present.fight.roster import METER_W, meter
    from web_browser import serving

    bar = meter(12, 20, ["#d84a4a", "#d8a84a", "#4ad86a"])

    class Roster(Presenter):
        def view(self) -> K.Root:
            pane = K.Pane(
                title="Fighters",
                body=(K.Static(Text("HP ").append_text(bar), id="rostertext", classes="exact"),),
                id="roster",
                style={"width": "30", "height": "3"},
            )
            return K.Root(pane)

    class One(Program):
        def first(self) -> Presenter:
            return Roster()

    with serving(SV.Server(One).app()) as url:
        page = chromium.new_page(viewport={"width": 800, "height": 300})
        page.goto(url)
        page.wait_for_selector("[data-id=rostertext] .ln")
        got = page.evaluate("""() => {
            const el = document.querySelector('[data-id=rostertext]');
            const spans = [...el.querySelectorAll('.ln span')];
            return {text: el.innerText, liga: getComputedStyle(el).fontVariantLigatures,
                    spans: spans.map(s => [s.textContent, getComputedStyle(s).fontWeight])};
        }""")
    assert got["text"].startswith("HP " + "12/20".center(METER_W).rstrip())
    assert got["liga"] == "none"
    filled = round(12 / 20 * METER_W)
    chars = [(ch, w) for text, w in got["spans"] for ch in text][3 : 3 + METER_W]
    assert all(w == "700" for _, w in chars[:filled]) and all(w == "400" for _, w in chars[filled:])
