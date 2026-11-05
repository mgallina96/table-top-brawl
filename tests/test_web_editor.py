"""`editor --web` (`web-editor-records`, section 6): the editor presenter on the web host.

Driven through `host.Session` and the server's test client (no app, no marker): the same copies of the data as
tests/test_editor.py. The browser test carries `web` and skips when no Chromium starts (tests/web_browser.py).
"""

from __future__ import annotations

import sys

import pytest
from starlette.testclient import TestClient

from fights import editor as E
from fights.present.editor import presenter as EP
from fights.web import host as H
from fights.web.tree import walk
from web_tree import words
from fights.web import server as SV
from test_editor import data, mirror  # noqa: F401  the fixture
from test_editor_presenter import make_model

SIZE = (200, 50)


def shown(msg: dict) -> dict[str, dict]:
    """A view's top screen's nodes by key."""
    return {n["id"]: n for n in walk(msg["screens"][-1]["root"])}


def text_of(n: dict) -> str:
    return words(n)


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
    nodes = shown(view)
    tree = text_of(nodes["left"])  # the tree pane and its tools
    assert "Records (t)" in tree and "Common actions" in tree and "Fighters" in tree
    assert "Basics" in text_of(nodes["form"])
    assert view["focus"] == "tree"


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
    nodes = shown(view) if view["type"] == "view" else shown(s.resend())
    text = text_of(s.sent.screens[-1])
    assert "aren't in the web version yet" not in text
    assert "Entries (e)" in text and "Slot S1: First in" in text and "Briefing (b)" in text
    s.handle({"type": "sizes", "sizes": {"placer": [60, 20]}})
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
    nodes = shown(view) if view["type"] == "view" else shown(s.resend())
    assert "aren't in the web version yet" not in text_of(s.sent.screens[-1])
    assert nodes["painter"]["k"] == "Map" and nodes["painter"]["rs"] == 1  # fitted: its size reported
    s.handle({"type": "sizes", "sizes": {"painter": [60, 20]}})
    assert s.presenter.maps["painter"].fit_size is not None


def test_a_tileset_in_the_tab(data):
    """Tilesets open in the browser: dark's form, its tile list and the tile's fields are in the frame."""
    s = session(data)
    s.frame()
    doc = next(d for d in s.presenter.model.tilesets if d.name == "dark")
    s.presenter.handle(H.EV.NodeHighlighted("tree", f"tileset:{doc.source.path}"))
    view = s.handle({"type": "resize", "cols": 200, "rows": 50})
    nodes = shown(view) if view["type"] == "view" else shown(s.resend())
    text = text_of(s.sent.screens[-1])
    assert "aren't in the web version yet" not in text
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
    from test_web_fight import field_focused, poll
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
        field_focused(page, "f-id")
        page.keyboard.type("my-move")
        poll(page, lambda: p.model.action.get("id") == "my-move")
        page.wait_for_function("document.querySelector('[data-id=f-id] input').value === 'my-move'")
        page.keyboard.press("Escape")
        poll(page, lambda: p.focused == "form")
        page.click("[data-id=delete]")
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
        page.click("[data-id=sec-roll] .ctitle")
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
def test_the_painter_in_chromium(chromium, data):
    """web-editor, "The painter in Chromium": Night Alley opened, `M`, `right` and `space`, then a click on the
    painter's cell (6, 4): both cells painted, the alley's node unsaved; "Undo stays in the page": ctrl+z takes the
    click's stroke back and the browser does nothing of its own (`web`, Chromium)."""
    from test_web_fight import cell_size, poll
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
        win = state.window
        cx, cy = state.pad[0] + state.ruler[0] + (6 - win.x0) * 2, state.pad[1] + state.ruler[1] + 4 - win.y0
        cw, lh = cell_size(page)
        box = page.locator("canvas[data-map=painter]").bounding_box()
        page.mouse.click(box["x"] + (cx + 0.5) * cw, box["y"] + (cy + 0.5) * lh)
        poll(page, lambda: doc.data["rows"][4][6] == "#")
        assert doc.source.rel in p.model.unsaved()
        page.keyboard.press("Control+z")
        poll(page, lambda: doc.data["rows"][4][6] != "#")
        assert doc.data["rows"][y0][x0] == "#"
        assert page.url.startswith(url)


def test_the_step_lists_as_tall_as_their_steps(data):
    """The jab's step lists, a step's block and its title line are `height: auto`: a Column's default 1fr inside a
    section is no height at all in the browser (the steps unseen) and the rest of the screen in Textual."""
    s = session(data)
    s.frame()
    p = s.presenter
    o = next(o for o in p.model.owners for a in o.actions if a.get("id") == "jab")
    p.handle(H.EV.NodeHighlighted("tree", f"action:{o.key}:jab"))
    nodes = shown(s.resend())
    for nid in ("steps-on_hit", "step-on_hit-0", "step-on_hit-0/0"):
        assert nodes[nid]["style"]["height"] == "auto", nid


@pytest.mark.web
def test_the_step_sections_in_chromium(chromium, data):
    """The jab in Chromium: its open On success section shows its damage step, and Always, opened by a click on its
    title, shows its `+ step` picker (both had no height in the page)."""
    from test_web_fight import poll
    from web_browser import serving

    server = SV.Server(lambda: EP.EditorProgram(make_model(data)))
    with serving(server.app()) as url:
        page = chromium.new_page(viewport={"width": 2000, "height": 1100})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(url + "?cols=200&rows=50")
        page.wait_for_function("window.__fights && window.__fights.firstPaint !== null", timeout=15000)
        p = next(iter(server.sessions.by_id.values())).presenter
        o = next(o for o in p.model.owners for a in o.actions if a.get("id") == "jab")
        p.handle(EP.EV.NodeHighlighted("tree", f"action:{o.key}:jab"))
        page.keyboard.press("F")  # a key: the frame with the jab's form reaches the page
        poll(page, lambda: p.focused == "form")
        page.wait_for_selector("[data-id=steptitle-on_hit-0]", state="visible", timeout=15000)
        assert "Damage" in page.inner_text("[data-id=steptitle-on_hit-0]")
        assert page.locator("[data-id=steps-on_hit]").bounding_box()["height"] > 0
        page.click("[data-id=sec-steps-always] .ctitle")
        poll(page, lambda: p.opened.get("sec-steps-always") is True)
        page.wait_for_selector("[data-id=stepadd-always]", state="visible", timeout=15000)
        assert not errors


def test_a_click_away_closes_an_open_choice(data):
    """A click on another component while a choice's list is open closes it, as its overlay losing the focus does in
    Textual (it stayed open over the screen), and the click still lands: the tree takes the focus."""
    s = session(data)
    s.frame()
    p = s.presenter
    o = next(o for o in p.model.owners for a in o.actions if a.get("id") == "jab")
    p.handle(H.EV.NodeHighlighted("tree", f"action:{o.key}:jab"))
    s.frame()
    s.handle({"type": "click", "id": "f-category"})
    assert p.opened.get("f-category") is True
    s.handle({"type": "click", "id": "tree"})
    assert not p.opened.get("f-category")
    assert p.focused == "tree"


def test_an_unknown_style_in_a_label_draws_nothing():
    """A str label is markup: a bracketed id ("[mech]", a preset's) is a style Rich doesn't know, drawn as no style
    (as Rich and Textual draw it) instead of failing the whole screen (Foundry Floor's never reached the tab)."""
    from fights.present.style import as_text
    from fights.web import spans as SP

    lines = SP.text_lines(as_text("Preset: Siege mech 1 [mech] (factory) 27,3"))
    assert "".join(piece[0] for line in lines for piece in line).startswith("Preset: Siege mech 1 ")


OPTION_BOXES = """(() => {
  const o = document.querySelector('.k-selover');
  if (!o) return null;
  const r = o.getBoundingClientRect();
  const boxes = [...o.querySelectorAll('.opt')].map(e => e.getBoundingClientRect());
  const shown = boxes.filter(q => q.top >= r.top - 0.5 && q.bottom <= r.bottom + 0.5);
  return {
    list: [r.left, r.top, r.right, r.bottom], view: [innerWidth, innerHeight],
    tops: boxes.map(q => [q.top, q.bottom, q.height]),
    onTop: shown.map(q => {
      const at = document.elementFromPoint(q.left + 4, (q.top + q.bottom) / 2);
      return !!at && o.contains(at);
    }),
  };
})()"""

HIGHLIGHT_SHOWN = """(() => {
  const o = document.querySelector('.k-selover');
  const h = o && o.querySelector('.-hl');
  if (!h) return false;
  const r = o.querySelector('.in').getBoundingClientRect();
  const q = h.getBoundingClientRect();
  return q.top >= r.top - 0.5 && q.bottom <= r.bottom + 0.5;
})()"""


def option_boxes(page) -> dict:
    """The open list's box, its options' boxes, whether the point on each shown one is that option."""
    boxes = page.evaluate(OPTION_BOXES)
    assert boxes is not None
    left, top, _, bottom = boxes["list"]
    assert top >= 0
    assert bottom <= boxes["view"][1] + 0.5  # on the screen
    assert boxes["onTop"]
    assert all(boxes["onTop"])  # over the form, not under its next rows
    return boxes


@pytest.mark.web
def test_a_choice_in_chromium(chromium, data):
    """The jab's category in Chromium: a click opens its list under the value, its options one under another (each
    box below the one before, a line high), over the form (the point on each option is the option: the next rows
    were drawn over it and took its clicks) and on the screen; a click on "grapple" sets it and closes the list.
    Then the `+ step` picker near the bottom of a short window: on the screen, the highlight kept in view by the
    keys, Escape closes it; no page error."""
    from test_web_fight import cell_size, poll
    from web_browser import serving

    server = SV.Server(lambda: EP.EditorProgram(make_model(data)))
    with serving(server.app()) as url:
        page = chromium.new_page(viewport={"width": 1600, "height": 900})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(url + "?cols=160&rows=45")
        page.wait_for_function("window.__fights && window.__fights.firstPaint !== null", timeout=15000)
        p = next(iter(server.sessions.by_id.values())).presenter
        o = next(o for o in p.model.owners for a in o.actions if a.get("id") == "jab")
        p.handle(EP.EV.NodeHighlighted("tree", f"action:{o.key}:jab"))
        page.keyboard.press("F")
        poll(page, lambda: p.focused == "form")
        page.wait_for_selector("[data-id=f-category]", state="visible", timeout=15000)
        _, line = cell_size(page)
        page.click("[data-id=f-category] .k-selcur")
        poll(page, lambda: p.opened.get("f-category") is True)
        page.wait_for_selector(".k-selover .opt[data-opt=grapple]", state="visible", timeout=15000)
        boxes = option_boxes(page)
        value = page.locator("[data-id=f-category] .k-selcur").bounding_box()
        assert abs(boxes["list"][1] - (value["y"] + value["height"])) < 1  # under the value
        tops = boxes["tops"]
        assert len(tops) >= 5  # noqa: PLR2004  the categories
        assert all(abs(h - line) < 1 for _, _, h in tops)
        assert all(nxt[0] >= prev[1] - 0.5 for prev, nxt in zip(tops, tops[1:], strict=False))
        page.click(".k-selover .opt[data-opt=grapple]")
        poll(page, lambda: p.model.action.get("category") == "grapple" and not p.opened.get("f-category"))
        page.wait_for_selector(".k-selover", state="detached", timeout=15000)
        assert page.inner_text("[data-id=f-category] .sellabel") == "grapple"

        page.set_viewport_size({"width": 1600, "height": 560})  # the `+ step` picker near the bottom
        page.locator("[data-id=stepadd-on_hit] .k-selcur").scroll_into_view_if_needed()
        page.click("[data-id=stepadd-on_hit] .k-selcur")
        poll(page, lambda: p.opened.get("stepadd-on_hit") is True)
        page.wait_for_selector(".k-selover .opt", state="visible", timeout=15000)
        count = len(option_boxes(page)["tops"])
        for _ in range(count - 1):
            page.keyboard.press("ArrowDown")
        poll(page, lambda: p.highlighted.get("stepadd-on_hit") == count - 1)
        page.wait_for_function(HIGHLIGHT_SHOWN, timeout=15000)
        page.keyboard.press("Escape")
        poll(page, lambda: not p.opened.get("stepadd-on_hit"))
        page.wait_for_selector(".k-selover", state="detached", timeout=15000)
        assert not errors
