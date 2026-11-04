"""`editor --web` (`web-editor-records`, section 6): the editor presenter on the web host.

Driven through `host.Session` and the server's test client (no app, no marker): the same copies of the data as
tests/test_editor.py. The browser test carries `web` and skips when no Chromium starts (tests/web_browser.py).
"""

from __future__ import annotations

import sys

import pytest
from starlette.testclient import TestClient

from fights import editor as E
from fights.present import layout as L
from fights.present import render as RD
from fights.present.editor import presenter as EP
from fights.web import host as H
from fights.web import server as SV
from test_editor import data, mirror  # noqa: F401  the fixture
from test_editor_presenter import make_model

SIZE = (200, 50)


def regions(msg: dict) -> dict[str, dict]:
    return {r["id"]: r for r in msg["regions"]}


def text_of(region: dict) -> str:
    return "\n".join(H.region_text(region))


def session(d) -> H.Session:
    return H.Session(EP.EditorProgram(make_model(d)), SIZE)


def folder_args(d) -> list[str]:
    return [
        *("--common", str(d / "common_actions"), "--creatures", str(d / "common_creatures")),
        *("--fighters", str(d / "fighters"), "--objects", str(d / "objects"), "--mirror", str(mirror(d))),
        *("--maps", str(d / "maps"), "--scenarios", str(d / "scenarios"), "--tilesets", str(d / "tiles")),
        *("--tournaments", str(d / "tournaments"), "--campaigns", str(d / "campaigns"), "--worlds", str(d / "worlds")),
    ]


def test_the_first_action_in_a_tab(data, monkeypatch, capsys):
    """Scenario "The first action in a tab": `editor --web --no-browser --port 8767` serves the editor; a client at
    200x50 is shown the tree with Common actions open and the first action's form, the tree focused."""
    served = []
    monkeypatch.setattr(SV.uvicorn.Server, "run", lambda self: served.append(self.config))
    monkeypatch.setattr(sys, "argv", ["editor", "--web", "--no-browser", "--port", "8767", *folder_args(data)])
    assert E.main() == 0
    assert capsys.readouterr().out.strip() == "http://127.0.0.1:8767/"
    with TestClient(served[0].app) as client, client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "hello", "session": "tab", "cols": 200, "rows": 50})
        view = ws.receive_json()
    assert view["type"] == "view" and view["size"] == [200, 50]
    shown = regions(view)
    tree = text_of(shown["left"])  # the tree pane and its tools
    assert "Records (t)" in tree and "Common actions" in tree and "Fighters" in tree
    assert "Basics" in text_of(shown["form"])


def test_quitting_with_nothing_unsaved(data):
    """Scenario "Quitting with nothing unsaved": ctrl+q ends the program and the tab is told so."""
    s = session(data)
    s.frame()
    assert s.handle({"type": "key", "key": "ctrl+q"})["type"] == "exit"


def test_a_cost_typed_in_the_browser(data):
    """A field typed into in the tab: focused by Tab its text is selected, so the digits replace the old cost."""
    s = session(data)
    s.frame()
    p = s.presenter
    o = next(o for o in p.model.owners for a in o.actions if a.get("id") == "haymaker")
    s.presenter.handle(H.EV.NodeHighlighted("tree", f"action:{o.key}:haymaker"))
    a = p.model.action
    p.focused = "f-cost"  # as Tab, a panel key or the program focuses it: its text selected
    s.handle({"type": "text", "text": "x"})  # an integer field refuses a letter, the selection stays
    assert a["cost"] != "x" and p.field_selected == "f-cost"
    s.handle({"type": "text", "text": "4"})
    assert a["cost"] == 4
    s.handle({"type": "text", "text": "2"})
    assert a["cost"] == 42  # noqa: PLR2004  typed after the replacement: added at the cursor
    assert p.model.owner.source.dirty


def test_a_scenario_in_the_tab(data):
    """Scenarios open in the browser: Dogs in the Alley's form, its placer and its entries in the frame, no line saying
    it isn't here."""
    s = session(data)
    s.frame()
    doc = next(d for d in s.presenter.model.scenarios if d.name == "Dogs in the Alley")
    s.presenter.handle(H.EV.NodeHighlighted("tree", f"scenario:{doc.source.path}"))
    view = s.handle({"type": "resize", "cols": 200, "rows": 50})
    shown = regions(view) if view["type"] == "view" else regions(s.view_message())
    assert not any("aren't in the web version yet" in text_of(r) for r in shown.values())
    text = "\n".join(text_of(r) for r in shown.values())
    assert "Entries (e)" in text and "Slot S1: First in" in text and "Briefing (b)" in text
    assert s.presenter.maps["placer"].fit_size is not None and not s.toasts


def test_the_entries_after_a_field(data):
    """Scenario "The entries after a field": Esc, `e`, `down` from the scenario's name: the entry list focused, its
    highlight one row down, the name unchanged."""
    s = session(data)
    s.frame()
    p = s.presenter
    doc = next(d for d in p.model.scenarios if d.name == "Dogs in the Alley")
    p.handle(H.EV.NodeHighlighted("tree", f"scenario:{doc.source.path}"))
    p.focused = "scn-name"
    s.frame()
    s.handle({"type": "key", "key": "escape"})
    s.handle({"type": "key", "key": "e"})
    assert p.focused == "entries"
    start = p.highlighted.get("entries")
    s.handle({"type": "key", "key": "down"})
    assert p.highlighted.get("entries") == start + 1
    assert doc.data["name"] == "Dogs in the Alley"


def test_a_map_in_the_tab(data):
    """Maps open in the browser: Night Alley's form and its painter are in the frame, no line saying it isn't here."""
    s = session(data)
    s.frame()
    doc = next(d for d in s.presenter.model.maps if d.name == "Night Alley")
    s.presenter.handle(H.EV.NodeHighlighted("tree", f"map:{doc.source.path}"))
    view = s.handle({"type": "resize", "cols": 200, "rows": 50})
    shown = regions(view) if view["type"] == "view" else regions(s.view_message())
    assert not any("aren't in the web version yet" in text_of(r) for r in shown.values())
    assert any("map" in r for r in shown.values()) and s.presenter.maps["painter"].fit_size is not None



def test_a_tileset_in_the_tab(data):
    """Tilesets open in the browser: dark's form, its tile list and the tile's fields are in the frame."""
    s = session(data)
    s.frame()
    doc = next(d for d in s.presenter.model.tilesets if d.name == "dark")
    s.presenter.handle(H.EV.NodeHighlighted("tree", f"tileset:{doc.source.path}"))
    view = s.handle({"type": "resize", "cols": 200, "rows": 50})
    shown = regions(view) if view["type"] == "view" else regions(s.view_message())
    assert not any("aren't in the web version yet" in text_of(r) for r in shown.values())
    text = "\n".join(text_of(r) for r in shown.values())
    assert "Tiles (T)" in text and "Rules (R)" in text and "stone_wall" in text and "(floor)" in text

def test_the_painter_after_a_field(data):
    """Scenario "The painter after a field": Esc, `M`, `right` from the map's name: the painter one cell east."""
    s = session(data)
    s.frame()
    p = s.presenter
    doc = next(d for d in p.model.maps if d.name == "Night Alley")
    p.handle(H.EV.NodeHighlighted("tree", f"map:{doc.source.path}"))
    p.focused = "map-name"
    s.frame()
    s.handle({"type": "key", "key": "escape"})
    s.handle({"type": "key", "key": "M"})
    assert p.focused == "painter"
    start = p.maps["painter"].cursor
    s.handle({"type": "key", "key": "right"})
    assert p.maps["painter"].cursor == (start[0] + 1, start[1])
    assert doc.data["name"] == "Night Alley"


def test_the_layout_is_kept_while_nothing_moves(data):
    """The web host lays the editor out again only when something laid out changes: a typed character keeps the
    layout (its nodes drawing the new value), a section opened lays it out anew; both draw what a fresh layout does."""
    s = session(data)
    s.frame()
    p = s.presenter
    p.focused = "f-name"
    s.handle({"type": "text", "text": "y"})  # the first edit marks the record unsaved: the title and the tree change
    first = s.layout()
    s.handle({"type": "text", "text": "z"})
    kept = s.layout()
    assert kept is first
    fresh = L.lay_out(p.view(), *SIZE, scroll=s.top.state.scroll)
    assert kept.rects == fresh.rects
    grid, _ = s.draw()
    states = {id(f.presenter): f.state for f in s.stack}
    again, _ = RD.draw_screen([p], s.program, SIZE, states, layout=fresh)
    assert grid.text() == again.text() and any("z" in row for row in grid.text())
    p.focused = "sec-requirements"
    s.handle({"type": "key", "key": "enter"})
    assert s.layout() is not kept


@pytest.fixture
def chromium():
    sync_api = pytest.importorskip("playwright.sync_api")
    from web_browser import launch

    with sync_api.sync_playwright() as p:
        browser, why = launch(p)
        if browser is None:
            pytest.skip(why)
        yield browser
        browser.close()


@pytest.mark.web
def test_the_editor_in_chromium(chromium, data):
    """`editor --web` in Chromium (task 7.2): the tree's `down` opens the next action, `F` the form, Tab its first
    field with the text selected so the typed id replaces it (`-`, a punctuation key, through the client), Esc out
    of the field, a click on Delete asks first and Esc cancels."""
    from test_web_fight import poll, wait_text
    from web_browser import serving

    server = SV.Server(lambda: EP.EditorProgram(make_model(data)))
    with serving(server.app()) as url:
        page = chromium.new_page(viewport={"width": 2000, "height": 1100})
        page.goto(url + "?cols=200&rows=50")
        page.wait_for_function("window.__fights && window.__fights.firstPaint !== null", timeout=15000)
        session = next(iter(server.sessions.by_id.values()))
        p = session.presenter
        first = p.model.action
        page.keyboard.press("ArrowDown")
        poll(page, lambda: p.model.action is not first)
        page.keyboard.press("F")
        poll(page, lambda: p.focused == "form")
        page.keyboard.press("Tab")  # the Basics section's title, then its first field
        poll(page, lambda: p.focused == "sec-basics")
        page.keyboard.press("Tab")
        poll(page, lambda: p.focused == "f-id" and p.field_selected == "f-id")
        page.keyboard.type("my-move")
        poll(page, lambda: p.model.action.get("id") == "my-move")
        wait_text(page, "form", "my-move")
        page.keyboard.press("Escape")
        poll(page, lambda: p.focused == "form")
        x, y = session.layout().of("delete").region[:2]
        cw, lh = page.evaluate(
            "(() => { const r = document.querySelector('.measure').getBoundingClientRect();"
            " return [r.width / 200, r.height]; })()"
        )
        page.mouse.click((x + 2) * cw, (y + 0.5) * lh)
        poll(page, lambda: isinstance(session.presenter, EP.ConfirmPresenter))
        page.keyboard.press("Escape")
        poll(page, lambda: isinstance(session.presenter, EP.EditorPresenter))
        assert p.model.action.get("id") == "my-move"


@pytest.mark.web
def test_keys_a_click_and_export_in_chromium(chromium, data):
    """web-editor, "Keys and a click in Chromium": `down` opens the next action, a click on the Roll section's
    title closes it, `t` focuses the tree; "Export stays in the page": ctrl+e on a fighter opens the Export dialog,
    the page keeping the focus (`web`, Chromium)."""
    from test_web_fight import poll
    from web_browser import serving

    server = SV.Server(lambda: EP.EditorProgram(make_model(data)))
    with serving(server.app()) as url:
        page = chromium.new_page(viewport={"width": 2000, "height": 1100})
        page.goto(url + "?cols=200&rows=50")
        page.wait_for_function("window.__fights && window.__fights.firstPaint !== null", timeout=15000)
        session = next(iter(server.sessions.by_id.values()))
        p = session.presenter
        first = p.model.action
        page.keyboard.press("ArrowDown")
        poll(page, lambda: p.model.action is not first)
        cw, lh = page.evaluate(
            "(() => { const r = document.querySelector('.measure').getBoundingClientRect();"
            " return [r.width / 200, r.height]; })()"
        )
        x, y = session.layout().of("sec-roll").region[:2]
        page.mouse.click((x + 3) * cw, (y + 0.5) * lh)
        poll(page, lambda: p.opened.get("sec-roll") is False)
        page.keyboard.press("t")
        poll(page, lambda: p.focused == "tree")
        pete = next(o for o in p.model.owners if o.scope == "sheet")
        p.handle(EP.EV.NodeToggled("tree", "group:sheet", expanded=True))
        p.handle(EP.EV.NodeHighlighted("tree", f"owner:{pete.key}"))
        assert p.model.mode == "sheet" and p.model.target_kind() == "fighter"
        page.keyboard.press("Control+e")
        poll(page, lambda: isinstance(session.presenter, EP.AskPresenter))
        assert page.evaluate("document.hasFocus()")
        page.keyboard.press("Escape")
        poll(page, lambda: isinstance(session.presenter, EP.EditorPresenter))


@pytest.mark.web
def test_the_editors_rows(tmp_path):
    """web-editor, "The editor's rows": `bench_ui.py --editor` (one run) prints the start-up, the tree's cursor, a
    typed character, a section, the largest sheet and the tab switch for Textual and the web (no timing asserted)."""
    import subprocess
    import sys

    from fights.engine import paths

    pytest.importorskip("playwright.sync_api")
    out = subprocess.run(
        [sys.executable, "tests/bench_ui.py", "--editor", "-n", "1", "--out", str(tmp_path / "bench.json")],
        capture_output=True, text=True, cwd=paths.ROOT, check=True, timeout=600,
    )  # fmt: skip
    rows = {tuple(line.split()[:2]) for line in out.stdout.splitlines() if "median" in line}
    for step in ("startup", "tree_down", "typed", "section", "sheet", "tab"):
        assert ("editor_textual", step) in rows and ("editor_server", step) in rows, (step, out.stdout)
    for step in ("open_alley", "painter_key", "stroke", "outline", "tile_key"):  # "The painter's rows"
        assert ("maps_textual", step) in rows and ("maps_server", step) in rows, (step, out.stdout)
    for step in ("open_dogs", "placer_key"):  # "The placer's rows"
        assert ("scn_textual", step) in rows and ("scn_server", step) in rows, (step, out.stdout)
    if not any(side == "editor_browser" for side, _ in rows):
        pytest.skip("no Chromium: the browser's rows weren't measured")
    for step in ("startup", "tree_key", "typed", "section", "tab_key"):
        assert ("editor_browser", step) in rows, (step, out.stdout)
    for step in ("painter_key", "stroke", "outline", "tile_key"):
        assert ("maps_browser", step) in rows, (step, out.stdout)
    assert ("scn_browser", "placer_key") in rows, out.stdout


@pytest.mark.web
def test_the_painter_in_chromium(chromium, data):
    """web-editor, "The painter in Chromium": Night Alley opened, `M`, `right` and `space`, then a click on the
    painter's cell (6, 4): both cells painted, the alley's node unsaved; "Undo stays in the page": ctrl+z takes the
    click's stroke back and the browser does nothing of its own (`web`, Chromium)."""
    from test_web_fight import poll
    from web_browser import serving

    server = SV.Server(lambda: EP.EditorProgram(make_model(data)))
    with serving(server.app()) as url:
        page = chromium.new_page(viewport={"width": 2000, "height": 1100})
        page.goto(url + "?cols=200&rows=50")
        page.wait_for_function("window.__fights && window.__fights.firstPaint !== null", timeout=15000)
        session = next(iter(server.sessions.by_id.values()))
        p = session.presenter
        doc = next(d for d in p.model.maps if d.name == "Night Alley")
        p.handle(EP.EV.NodeToggled("tree", "group:map", expanded=True))
        p.handle(EP.EV.NodeHighlighted("tree", f"map:{doc.source.path}"))
        page.keyboard.press("g")  # `#`, the palette's second line
        poll(page, lambda: p.focused == "palette")
        page.keyboard.press("ArrowDown")
        poll(page, lambda: p.map_area.glyph == "#")
        page.keyboard.press("M")
        poll(page, lambda: p.focused == "painter")
        state = p.maps["painter"]
        start = state.cursor
        page.keyboard.press("ArrowRight")
        poll(page, lambda: state.cursor == (start[0] + 1, start[1]))
        page.keyboard.press(" ")
        x0, y0 = state.cursor
        poll(page, lambda: doc.data["rows"][y0][x0] == "#")
        page.keyboard.press("-")  # a punctuation key: the line tool's anchor, then Esc drops it
        poll(page, lambda: p.map_area.tool == "line" and state.anchor == (x0, y0))
        page.keyboard.press("Escape")
        poll(page, lambda: state.anchor is None)
        laid = session.layout().of("painter")
        win = state.window
        cx, cy = laid.content.x + (6 - win.x0) * 2, laid.content.y + 4 - win.y0
        cw, lh = page.evaluate(
            "(() => { const r = document.querySelector('.measure').getBoundingClientRect();"
            " return [r.width / 200, r.height]; })()"
        )
        page.mouse.click((cx + 0.5) * cw, (cy + 0.5) * lh)
        poll(page, lambda: doc.data["rows"][4][6] == "#")
        assert doc.source.rel in p.model.unsaved()
        page.keyboard.press("Control+z")
        poll(page, lambda: doc.data["rows"][4][6] != "#")
        assert doc.data["rows"][y0][x0] == "#"
        assert page.url.startswith(url)
