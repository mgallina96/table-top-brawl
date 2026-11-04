"""The DOM client (the web-client spec): protocol v2's trees and patches on the host, the client's components in
Chromium, focus, typing, the mouse, sizes, toasts, every screen group in the DOM, and the side-by-side page's recipes;
and the ui-presenters scenarios of the harness without cells.

The host tests drive a `host.Session` (no marker); the browser tests carry `web`, share one Chromium per module and
skip when none starts (tests/web_browser.py). They read the DOM by `data-id` (a component's id), never pixels.
"""

from __future__ import annotations

import json
import sys

import pytest
from rich.text import Text

from fights import fight as F
from fights.engine import resolve as R
from fights.present import events as EV
from fights.present import keys as KY
from fights.present import kit as K
from fights.present.presenter import Presenter, Program
from fights.present.start import screens as PS
from fights.web import host as H
from fights.web import server as SV
from fights.web import tree as T
from menu_runs import LOAD, chronicle_with_a_save, runs
from present import Harness
from test_editor import data, mirror  # noqa: F401  the editor's fixture copies
from web_tree import node, ops_of, words

SIZE = (160, 45)


def menu(tmp_path, **kw) -> PS.StartMenu:
    """The web start menu over the fixtures (only its own screens), its logs in tmp_path/logs."""
    return PS.StartMenu(
        logs=tmp_path / "logs",
        fighters=F.FIGHTERS_PATH,
        scenarios=R.SCENARIOS_PATH,
        tournaments=R.TOURNAMENTS_PATH,
        only_menu=True,
        **kw,
    )


class One(Program):
    TITLE = "test"

    def __init__(self, presenter: Presenter) -> None:
        self.presenter = presenter

    def first(self) -> Presenter:
        return self.presenter


# =========================================================================== protocol v2 on the host


def test_the_home_as_a_tree(tmp_path, monkeypatch):
    """Scenario "The home as a tree": `fight --web` at 160x45: a Root with a Header, `home-new` ("New", primary) and
    `home-resume` ("Resume"), and a Footer, and no message carries rows of cells."""
    from starlette.testclient import TestClient

    served = []
    monkeypatch.setattr(SV.uvicorn.Server, "run", lambda self: served.append(self.config))
    monkeypatch.setattr(sys, "argv", ["fight", "--web", "--no-browser", "--logs", str(tmp_path / "logs")])
    assert F.main() == 0
    with TestClient(served[0].app) as client, client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "hello", "session": "tab", "cols": 160, "rows": 45})
        view = ws.receive_json()
        ws.send_json({"type": "key", "key": "right"})
        patch = ws.receive_json()
    root = view["screens"][-1]["root"]
    assert root["k"] == "Root" and [c["k"] for c in root["c"]][0] == "Header" and root["c"][-1]["k"] == "Footer"
    new, resume = node(view, "home-new"), node(view, "home-resume")
    assert (new["k"], new["label"], new["variant"]) == ("Button", "New", "primary")
    assert (resume["k"], resume["label"]) == ("Button", "Resume")
    for msg in (view, patch):
        text = json.dumps(msg)
        assert '"regions"' not in text and '"rows"' not in text and '"lines": [[[' not in text.split('"Log"')[0]


def test_one_field_changed(tmp_path):
    """Scenario "One field changed": `down` on the New list: the list's op is one `set` of its `highlighted`; the only
    other component in the patch is the details text the presenter wrote for the new option."""
    s = H.Session(menu(tmp_path), SIZE)
    s.handle({"type": "key", "key": "n"})
    patch = s.handle({"type": "key", "key": "down"})
    assert patch["type"] == "patch"
    assert ops_of(patch, "menu") == [{"op": "set", "s": 0, "id": "menu", "f": {"hl": 1}}]
    others = {op["id"] for op in patch["ops"]} - {"menu"}
    assert others == {"detailtext"} and all(list(op["f"]) == ["text"] for op in ops_of(patch, "detailtext"))


def test_a_dialog_pushed(tmp_path):
    """Scenario "A dialog pushed": Resume's `l` opens the Load box: a whole `view` with the Load box's tree on top of
    the Resume screen's."""
    chronicle_with_a_save(tmp_path)
    s = H.Session(menu(tmp_path), SIZE)
    for key in LOAD[:-1]:
        s.handle({"type": "key", "key": key})
    view = s.handle({"type": "key", "key": LOAD[-1]})
    assert view["type"] == "view" and len(view["screens"]) == 2
    beneath, top = (sc["root"] for sc in view["screens"])
    assert view["screens"][1]["modal"] == 1 and view["screens"][0]["modal"] == 0
    assert T.find(beneath, "menu") is not None and "Resume" in words(beneath)
    assert "Load" in words(top) and T.find(top, "menu") is None


class Named(Presenter):
    """A name field the presenter sets on `r` (a value of its own over the field's)."""

    BINDINGS = (KY.Binding("r", "reset", "Reset"),)

    def __init__(self) -> None:
        super().__init__()
        self.values["name"] = "Aida"
        self.focused = "name"

    def view(self) -> K.Root:
        return K.Root(K.Input(id="name", value=self.values["name"]), K.Button(id="go", label="Go"))

    def action_reset(self) -> None:
        self.values["name"] = "Zoie"


def test_a_stale_edit():
    """Scenario "A stale edit": the presenter sets the value while an edit of the version before is on its way: the
    older edit is dropped and the field shows the presenter's value."""
    p = Named()
    s = H.Session(One(p), (40, 10))
    view = s.view_message()
    before = node(view, "name")["v"]
    p.focused = "go"
    s.handle({"type": "key", "key": "r"})  # the presenter's own value: a new version
    s.handle({"type": "input", "id": "name", "v": before, "value": "Aidan"})  # typed on the version before
    assert p.values["name"] == "Zoie"
    shown = node(s.resend(), "name")
    assert shown["value"] == "Zoie" and shown["v"] > before


def test_a_page_down():
    """Scenario "A page down": a tree shown 12 lines high, its cursor on its first node: `pagedown` moves the cursor
    as Textual's tree pages (a page less the line it keeps: 11 nodes down)."""

    class Long(Presenter):
        def __init__(self) -> None:
            super().__init__()
            self.focused = "tree"
            self.cursors["tree"] = "n0"

        def view(self) -> K.Root:
            nodes = tuple(K.TreeNode(f"n{i}", f"node {i}") for i in range(40))
            return K.Root(K.Tree(id="tree", nodes=nodes, cursor=self.cursors.get("tree")))

    p = Long()
    s = H.Session(One(p), (60, 20))
    s.view_message()
    s.handle({"type": "sizes", "sizes": {"tree": [40, 12]}})
    s.handle({"type": "key", "key": "pagedown"})
    assert p.cursors["tree"] == "n11"


# =========================================================================== the harness without cells


def test_the_new_menu_in_the_harness(tmp_path):
    """Scenario "The New menu in the harness": `n`, `down`, `enter` at 160x45: the app exits with the start menu's
    choice for New scenario, no Textual app started."""
    h = Harness(
        PS.StartMenu(
            logs=tmp_path / "logs", fighters=F.FIGHTERS_PATH, scenarios=R.SCENARIOS_PATH, tournaments=R.TOURNAMENTS_PATH
        ),
        SIZE,
    )
    h.press("n", "down", "enter")
    assert h.exited and h.return_value == PS.RN.Choice(PS.RN.SCENARIO)


def test_a_click_by_id(tmp_path):
    """Scenario "A click by id": a click on `home-resume` pushes the Resume screen (with runs saved)."""
    runs(tmp_path / "logs", 2)
    h = Harness(menu(tmp_path), SIZE)
    h.click("home-resume")
    assert isinstance(h.presenter, PS.Menu) and h.presenter.kind == PS.RN.RESUME_MENU


# =========================================================================== in Chromium


@pytest.fixture(scope="module")
def chromium():
    sync_api = pytest.importorskip("playwright.sync_api")
    from web_browser import launch

    with sync_api.sync_playwright() as p:
        browser, why = launch(p)
        if browser is None:
            pytest.skip(why)
        yield browser
        browser.close()


def page_of(chromium, url: str, size: tuple[int, int] = SIZE, *, width: int = 1600, height: int = 900):
    """A page of the server at `size` in cells, once its first view is painted."""
    page = chromium.new_page(viewport={"width": width, "height": height})
    page.goto(url + f"?cols={size[0]}&rows={size[1]}&contrast=0")
    page.wait_for_function("window.__fights && window.__fights.firstPaint !== null", timeout=15000)
    return page


def poll(page, ok, tries: int = 300) -> None:
    """Until `ok()` holds on the server's side."""
    for _ in range(tries):
        if ok():
            return
        page.wait_for_timeout(20)
    raise AssertionError("not reached in the browser")


def cell_size(page) -> tuple[float, float]:
    return page.evaluate(
        "['--cell', '--line'].map(v => parseFloat(getComputedStyle(document.documentElement).getPropertyValue(v)))"
    )


def hex_of(rgb: str) -> str:
    """`#rrggbb` of a computed `rgb(r, g, b)`."""
    r, g, b = (int(v) for v in rgb.removeprefix("rgb(").removeprefix("rgba(").rstrip(")").split(",")[:3])
    return f"#{r:02x}{g:02x}{b:02x}"


@pytest.mark.web
def test_real_elements(chromium, tmp_path):
    """Scenario "Real elements": the home holds two <button> elements reading "New" and "Resume", New with the
    primary variant's class."""
    from web_browser import serving

    with serving(SV.Server(lambda: menu(tmp_path)).app()) as url:
        page = page_of(chromium, url)
        buttons = page.evaluate("[...document.querySelectorAll('button')].map(b => [b.innerText.trim(), b.className])")
        assert [b[0] for b in buttons] == ["New", "Resume"]
        assert "-primary" in buttons[0][1].split() and "-default" in buttons[1][1].split()


class Boxed(Presenter):
    """A round-bordered pane 20 cells by 5 lines, titled, over a dim span on a panel."""

    def view(self) -> K.Root:
        text = Text("dim", style="dim #e0e0e0")
        pane = K.Pane(
            title="Title",
            key="k",
            body=(K.Static(text, id="dimtext"),),
            id="box",
            classes="",
            style={"width": "20", "height": "5", "border": "round $primary", "background": "$panel"},
        )
        return K.Root(pane)


@pytest.mark.web
def test_a_round_border_keeps_its_cells(chromium):
    """Scenario "A round border keeps its cells": a Pane 20x5 with a round border is 20 cells by 5 lines, its corners
    rounded, its title in the top edge one cell in from the corner (after a line character); and "Dim on a panel"
    in the page: the dim span's computed colour is #e0e0e0 blended 66% from $panel."""
    from web_browser import serving

    with serving(SV.Server(lambda: One(Boxed())).app()) as url:
        page = page_of(chromium, url, (40, 10), width=800, height=400)
        cw, lh = cell_size(page)
        got = page.evaluate("""() => {
            const el = document.querySelector('[data-id=box]');
            const r = el.getBoundingClientRect();
            const piece = el.querySelector(':scope > .bd');
            const title = el.querySelector(':scope > .bt');
            const span = document.querySelector('[data-id=dimtext] .ln span');
            return {w: r.width, h: r.height, radius: getComputedStyle(piece).borderTopLeftRadius,
                    left: title.getBoundingClientRect().left - r.left, title: title.textContent,
                    dim: getComputedStyle(span).color};
        }""")
    assert abs(got["w"] - 20 * cw) < 1 and abs(got["h"] - 5 * lh) < 1  # noqa: PLR2004  px
    assert float(got["radius"].removesuffix("px")) > 0
    assert got["title"] == " Title (k) " and abs(got["left"] - 2 * cw) < 1  # noqa: PLR2004  the corner, a line
    assert hex_of(got["dim"]) == "#a0a3a6"  # spans.blend("#242f38", "#e0e0e0", 0.66), as Textual's dim


@pytest.mark.web
def test_legible_as_windows_terminal_draws_it(chromium, tmp_path):
    """Without `?contrast=0` a foreground too close to its background is moved as Windows Terminal's
    adjustIndistinguishableColors moves it: the dim span on the panel lighter, the far-off white title as it is."""
    from web_browser import serving

    with serving(SV.Server(lambda: One(Boxed())).app()) as url:
        page = chromium.new_page(viewport={"width": 800, "height": 400})
        page.goto(url + "?cols=40&rows=10")
        page.wait_for_function("window.__fights && window.__fights.firstPaint !== null", timeout=15000)
        dim = page.evaluate("getComputedStyle(document.querySelector('[data-id=dimtext] .ln span')).color")
    assert hex_of(dim) == "#babec1"  # #a0a3a6 on #242f38, lifted to an Oklab distance of 0.5


@pytest.mark.web
def test_an_option_clicked(chromium, tmp_path):
    """Scenario "An option clicked": the third option of the New list clicked: the server gets a click on the list
    with option 2, and it is highlighted and chosen as a click does in Textual (New tournament's warning)."""
    from web_browser import serving

    server = SV.Server(lambda: menu(tmp_path))
    with serving(server.app()) as url:
        page = page_of(chromium, url)
        sent = []
        page.on("websocket", lambda ws: ws.on("framesent", lambda f: sent.append(f)))
        page.reload()
        page.wait_for_function("window.__fights && window.__fights.firstPaint !== null", timeout=15000)
        page.keyboard.press("n")
        page.wait_for_selector("[data-id=menu] [data-opt='2']")
        page.click("[data-id=menu] [data-opt='2']")
        page.wait_for_function("document.body.innerText.includes('New tournament isn')", timeout=15000)
        session = next(iter(server.sessions.by_id.values()))
    assert any(json.loads(f) == {"type": "click", "id": "menu", "option": 2} for f in sent if '"click"' in f)
    assert session.presenter.highlighted["menu"] == 2


@pytest.mark.web
def test_wheel_over_a_long_list(chromium, tmp_path):
    """Scenario "Wheel over a long list": the Resume list overflows and the wheel turns over it: the list scrolls,
    its highlight is unchanged, and the server got no message."""
    from web_browser import serving

    runs(tmp_path / "logs", 30)
    server = SV.Server(lambda: menu(tmp_path))
    with serving(server.app()) as url:
        page = page_of(chromium, url)
        page.keyboard.press("r")
        page.wait_for_selector("[data-id=menu] [data-opt='29']", state="attached")
        session = next(iter(server.sessions.by_id.values()))
        poll(page, lambda: session.presenter.highlighted.get("menu") == 0)
        sent = []
        page.on("websocket", lambda ws: ws.on("framesent", lambda f: sent.append(f)))
        frames = page.evaluate("window.__fights.views + window.__fights.patches")
        box = page.locator("[data-id=menu]").bounding_box()
        page.mouse.move(box["x"] + 30, box["y"] + 60)
        page.mouse.wheel(0, 300)
        page.wait_for_function("document.querySelector('[data-id=menu] > .in').scrollTop > 0", timeout=15000)
        page.wait_for_timeout(100)
        assert page.evaluate("window.__fights.views + window.__fights.patches") == frames  # no answer came
        assert session.presenter.highlighted["menu"] == 0


@pytest.mark.web
def test_a_warning_toast(chromium, tmp_path, monkeypatch):
    """Scenario "A warning toast": a warning toast (New tournament's "not in the web version yet": Resume with no runs
    says so on the home's message line, not in a toast) shows at the bottom right in the warning colour, and it is
    gone after the toast's timeout."""
    from web_browser import serving

    monkeypatch.setattr(H, "TOAST_TIMEOUT", 0.6)
    with serving(SV.Server(lambda: menu(tmp_path)).app()) as url:
        page = page_of(chromium, url)
        page.keyboard.press("n")
        page.wait_for_selector("[data-id=menu] [data-opt='2']")
        page.keyboard.press("ArrowDown")
        page.keyboard.press("ArrowDown")
        page.keyboard.press("Enter")
        page.wait_for_selector(".toast", timeout=15000)
        got = page.evaluate("""() => {
            const t = document.querySelector('.toast'); const r = t.getBoundingClientRect();
            return {text: t.innerText, colour: getComputedStyle(t).borderLeftColor, right: innerWidth - r.right,
                    bottom: innerHeight - r.bottom, cls: t.className};
        }""")
        assert "-warning" in got["cls"] and hex_of(got["colour"]) == "#fea62b"  # $warning
        assert "isn't in the web version yet" in got["text"]
        assert got["right"] < 40 and got["bottom"] < 40  # noqa: PLR2004  px: against the bottom right
        page.wait_for_selector(".toast", state="detached", timeout=15000)


class Scrolled(Presenter):
    """A scroll pane holding forty rows above its placer; `t` scrolls the placer to the top."""

    BINDINGS = (KY.Binding("t", "top", "Top"),)

    def view(self) -> K.Root:
        rows = tuple(K.Static(f"row {i}", id=f"r{i}", style={"height": "1"}) for i in range(40))
        placer = K.Static("placer", id="placer", style={"height": "3"})
        after = tuple(K.Static(f"after {i}", id=f"a{i}", style={"height": "1"}) for i in range(20))
        return K.Root(K.Pane(id="body", body=(*rows, placer, *after), scroll=True, classes="", style={"height": "10"}))

    def action_top(self) -> None:
        self.scroll_to("placer", top=True)


@pytest.mark.web
def test_the_placer_scrolled_to_the_top_in_chromium(chromium):
    """Scenario "The placer scrolled to the top" (Chromium): `scroll_to` on the placer with `top`: its first row is
    the scroll pane's first shown row (the adapter's half: tests/test_kit_maps.py)."""
    from web_browser import serving

    with serving(SV.Server(lambda: One(Scrolled())).app()) as url:
        page = page_of(chromium, url, (60, 20), width=800, height=500)
        page.keyboard.press("t")
        page.wait_for_function("document.querySelector('[data-id=body] > .in').scrollTop > 0", timeout=15000)
        page.wait_for_timeout(50)
        top, first = page.evaluate("""() => [
            document.querySelector('[data-id=body] > .in').getBoundingClientRect().top,
            document.querySelector('[data-id=placer]').getBoundingClientRect().top]""")
        assert abs(top - first) < 1.5  # noqa: PLR2004  px


# ---------------------------------------------------------------------- the fight in the browser


def fight_server(tmp_path) -> SV.Server:
    from fights.present.fight.screen import FightProgram
    from test_web_fight import setup_of

    return SV.Server(lambda: FightProgram(setup_of(tmp_path, "--motion", "off", "--callouts", "off")))


@pytest.mark.web
def test_a_panel_key_moves_the_focus(chromium, tmp_path):
    """Scenario "A panel key moves the focus": the actions list focused, the map's panel key: the map's pane carries
    the focus border ($warning) and the actions pane doesn't; and "The canvas in the pane": the map's canvas is inside
    the map pane's element, the map window's cells times the cell's size."""
    from fights.present.style import PANE_FOCUS_BORDER
    from web_browser import serving

    border = "#fea62b"  # $warning, PANE_FOCUS_BORDER's colour
    assert PANE_FOCUS_BORDER == "round $warning"
    server = fight_server(tmp_path)
    with serving(server.app()) as url:
        page = page_of(chromium, url)
        session = next(iter(server.sessions.by_id.values()))
        fp = session.presenter
        assert fp.focused == "actions"
        lit = "(id) => getComputedStyle(document.querySelector(`[data-id=${id}] > .bd`)).borderTopColor"
        assert hex_of(page.evaluate(lit, "mappane")) != border
        page.keyboard.press("m")
        poll(page, lambda: fp.focused == "map")
        page.wait_for_function(f"({lit})('mappane') !== ({lit})('actions')")
        assert hex_of(page.evaluate(lit, "mappane")) == border
        assert hex_of(page.evaluate(lit, "actions")) != border  # `#actions { border: round $primary }`: never lit
        cw, lh = cell_size(page)
        inside = page.evaluate("!!document.querySelector('[data-id=mappane] canvas[data-map=map]')")
        frame = page.evaluate("""() => { const c = document.querySelector('canvas[data-map=map]');
            const r = c.getBoundingClientRect(); return [r.width, r.height]; }""")
        win = page.evaluate("""() => { const i = document.querySelector('[data-id=map] > .in');
            return [i.clientWidth, i.clientHeight]; }""")
    assert inside
    assert abs(frame[0] - round(win[0] / cw) * cw) < 1 and abs(frame[1] - round(win[1] / lh) * lh) < 1  # noqa: PLR2004


@pytest.mark.web
def test_a_turn_in_the_browser(chromium, tmp_path):
    """Scenario "A turn in the browser": the jab chosen and confirmed: the log shows its narration line, the roster's
    HP changes and the turn passes, read from the DOM."""
    from web_browser import serving

    server = fight_server(tmp_path)
    with serving(server.app()) as url:
        page = page_of(chromium, url)
        session = next(iter(server.sessions.by_id.values()))
        fp = session.presenter
        first = fp.actor["name"]
        roster = page.inner_text("[data-id=status]")
        jab = next(i for i, o in enumerate(fp.parts["actions"].options) if o.id == "jab")
        page.click(f"[data-id=actions] [data-opt='{jab}']")  # chosen
        poll(page, lambda: fp.action_id == "jab")
        page.keyboard.press("x")  # confirmed
        poll(page, lambda: fp.actor["name"] != first)
        page.wait_for_function("document.querySelector('[data-id=logpane]').innerText.includes('Turn 2')")
        log = page.inner_text("[data-id=logpane]")
        written = [line for line in fp.parts["log"].buffer.plain if "jab" in line.lower() or "Jab" in line]
        assert written and all(line.strip() in log for line in written[-2:])  # the jab's lines, the narration's
        page.wait_for_function(f"document.querySelector('[data-id=status]').innerText !== {roster!r}")


# ---------------------------------------------------------------------- the editor in the browser


def editor_server(data) -> SV.Server:
    from fights.present.editor import presenter as EP
    from test_editor_presenter import make_model

    return SV.Server(lambda: EP.EditorProgram(make_model(data)))




def open_record(page, session, nid: str) -> None:
    """Record `nid` opened from the tree (its ancestors opened), as a click on its node does, and painted."""
    p = session.presenter
    tree = K.find(p.view(), "tree")
    from present import tree_path

    for anc in tree_path(tree.nodes, nid)[:-1]:
        p.handle(EV.NodeToggled("tree", anc.id, expanded=True))
    p.handle(EV.NodeHighlighted("tree", nid))
    session.changed()


@pytest.mark.web
def test_a_field_is_an_input(chromium, data):
    """Scenario "A field is an input": the haymaker's Form tab: the `cost` field is an <input> holding its cost."""
    from web_browser import serving

    server = editor_server(data)
    with serving(server.app()) as url:
        page = page_of(chromium, url, (200, 50), width=2000, height=1100)
        session = next(iter(server.sessions.by_id.values()))
        o = next(o for o in session.presenter.model.owners for a in o.actions if a.get("id") == "haymaker")
        open_record(page, session, f"action:{o.key}:haymaker")
        page.wait_for_function("document.querySelector('[data-id=f-cost] input') !== null", timeout=15000)
        cost = session.presenter.model.action["cost"]
        page.wait_for_function(f"document.querySelector('[data-id=f-cost] input').value === {str(cost)!r}")
        assert page.evaluate("document.querySelector('[data-id=f-cost] input').tagName") == "INPUT"


@pytest.mark.web
def test_a_name_typed_and_enter_in_a_field(chromium, data):
    """Scenarios "A name typed" (into a new action's `name` field: the presenter's value is "Brick" and the tree marks
    the record unsaved) and "Enter in a field goes to the presenter" (the server gets `enter` and acts as the
    harness's `press("enter")` does)."""
    from fights.present.editor import presenter as EP
    from test_editor_presenter import make_model
    from test_web_fight import field_focused
    from web_browser import serving

    server = editor_server(data)
    with serving(server.app()) as url:
        page = page_of(chromium, url, (200, 50), width=2000, height=1100)
        session = next(iter(server.sessions.by_id.values()))
        p = session.presenter
        page.keyboard.press("Alt+n")  # New: a new action for the highlighted owner, opened
        poll(page, lambda: p.model.action is not None and p.model.action.get("id", "").startswith("new"))
        p.focused = "f-name"
        session.changed()
        field_focused(page, "f-name")
        page.keyboard.press("Control+a")
        page.keyboard.type("Brick")
        poll(page, lambda: p.values.get("f-name") == "Brick")
        assert p.model.unsaved() and "*" in words(T.find(session.sent.screens[-1], "tree"))
        answered = page.evaluate("window.__fights.patches + window.__fights.views")
        page.keyboard.press("Enter")
        page.wait_for_function(f"window.__fights.patches + window.__fights.views > {answered}", timeout=15000)
        after = (p.focused, p.message, type(session.presenter).__name__)
    h = Harness(EP.EditorProgram(make_model(data)), (200, 50))
    h.press("alt+n")
    h.presenter.focused = "f-name"
    h.set_field("f-name", "Brick")
    h.press("enter")
    assert after == (h.presenter.focused, h.presenter.message, type(h.presenter).__name__)


@pytest.mark.web
def test_a_side_suggested(chromium, data):
    """Scenario "A side suggested": a new entry's side field with a scenario's sides: the first letters typed show the
    rest of the side dimmed after the caret, and `right` makes the value the whole side."""
    from test_web_fight import field_focused
    from web_browser import serving

    server = editor_server(data)
    with serving(server.app()) as url:
        page = page_of(chromium, url, (200, 50), width=2000, height=1100)
        session = next(iter(server.sessions.by_id.values()))
        p = session.presenter
        doc = next(d for d in p.model.scenarios if d.name == "Dogs in the Alley")
        open_record(page, session, f"scenario:{doc.source.path}")
        page.wait_for_selector("[data-id=ent-side] input", timeout=15000)
        p.focused = "ent-side"
        p.handle(EV.Changed("ent-side", ""))
        session.changed()
        field_focused(page, "ent-side")
        side = K.find(p.view(), "ent-side").suggestions[0]
        page.keyboard.type(side[:1])
        page.wait_for_selector("[data-id=ent-side] .sug", timeout=15000)
        assert page.inner_text("[data-id=ent-side] .sug") == side[1:]
        dimmed = page.evaluate("getComputedStyle(document.querySelector('[data-id=ent-side] .sug')).color")
        assert dimmed != page.evaluate("getComputedStyle(document.querySelector('[data-id=ent-side] input')).color")
        page.keyboard.press("ArrowRight")
        poll(page, lambda: p.values.get("ent-side") == side)
        assert page.input_value("[data-id=ent-side] input") == side


@pytest.mark.web
def test_beside_then_above_in_the_browser(chromium, data):
    """Scenario "Beside, then above" (web-client): the scenario form in a window wide enough for its placer beside the
    entry list, then narrowed: the presenter gets Sized for the form with each width, and the placer moves above."""
    from fights.present.editor import scenarios as SC
    from web_browser import serving

    server = editor_server(data)
    with serving(server.app()) as url:
        page = chromium.new_page(viewport={"width": 2400, "height": 1100})
        page.goto(url)
        page.wait_for_function("window.__fights && window.__fights.firstPaint !== null", timeout=15000)
        session = next(iter(server.sessions.by_id.values()))
        p = session.presenter
        widths: list[int] = []
        real = p.handle

        def heard(event):
            if isinstance(event, EV.Sized) and event.target == "scn-body":
                widths.append(event.width)
            return real(event)

        p.handle = heard
        doc = next(d for d in p.model.scenarios if d.name == "Dogs in the Alley")
        open_record(page, session, f"scenario:{doc.source.path}")
        poll(page, lambda: widths)
        grid = p.scenario_area.grid
        assert not SC.stacked(p.laid_sizes["scn-body"], grid)
        for px in range(2200, 700, -100):  # narrowed until the map fits only above the list
            page.set_viewport_size({"width": px, "height": 1100})
            poll(page, lambda px=px: widths[-1] < widths[0] or px > 2000)
            page.wait_for_timeout(30)
            if SC.stacked(p.laid_sizes["scn-body"], grid):
                break
        assert len(set(widths)) >= 2 and SC.stacked(p.laid_sizes["scn-body"], grid)
        page.wait_for_timeout(50)
        placer_y, entries_y = page.evaluate("""() => ['placer', 'entries'].map(
            id => document.querySelector(`[data-id=${id}]`).getBoundingClientRect().top)""")
        assert entries_y > placer_y


@pytest.mark.web
def test_the_editors_kinds(chromium, data):
    """Scenario "The editor's kinds": an action, a sheet, a creature, an object, a map, a tileset, a scenario, a
    tournament, a campaign and a world opened from the tree in turn: each shows its form, its fields as inputs, its
    title in the Form tab."""
    from web_browser import serving

    server = editor_server(data)
    with serving(server.app()) as url:
        page = page_of(chromium, url, (200, 50), width=2000, height=1100)
        session = next(iter(server.sessions.by_id.values()))
        p = session.presenter
        tree = K.find(p.view(), "tree")

        def first_leaf(prefix: str) -> str:
            stack = list(tree.nodes)
            while stack:
                n = stack.pop(0)
                if n.id.startswith(prefix) and not n.children:
                    return n.id
                stack[:0] = n.children
            raise AssertionError(prefix)

        m = p.model
        owners = {o.scope: o for o in m.owners}
        kinds = [
            f"action:{owners['common'].key}:" + owners["common"].actions[0]["id"],
            f"owner:{owners['sheet'].key}",
            f"owner:{owners['creature'].key}" if "creature" in owners else first_leaf("owner:"),
            first_leaf("object:"),
            first_leaf("map:"),
            first_leaf("tileset:"),
            first_leaf("scenario:"),
            first_leaf("tournament:"),
            first_leaf("campaign:"),
            first_leaf("world:"),
        ]
        for nid in kinds:
            open_record(page, session, nid)
            page.wait_for_function(
                f"document.querySelector('[data-id=tree]').innerText && window.__fights.patches > 0", timeout=15000
            )
            poll(page, lambda nid=nid: p.cursors.get("tree") == nid)
            page.wait_for_timeout(50)
            got = page.evaluate("""() => ({inputs: document.querySelectorAll('[data-id=forms] input').length,
                tab: document.querySelector('[data-id=tabs] .tab').innerText})""")
            assert got["inputs"] > 0, nid
            assert got["tab"].strip() == "Form (F)", (nid, got)


# ---------------------------------------------------------------------- the screen groups not covered elsewhere


@pytest.mark.web
def test_the_dm_app_in_the_browser(chromium, tmp_path):
    """Every screen in the DOM, the DM app: `fight --web --dm DIR`'s screen in Chromium, its header and its panes
    titled with their keys."""
    from fights.present.world.screen import DMProgram
    from test_world_screens import new_chronicle
    from web_browser import serving

    chron = new_chronicle(tmp_path)
    server = SV.Server(lambda: DMProgram(chron.folder))
    with serving(server.app()) as url:
        page = page_of(chromium, url)
        titles = page.evaluate("[...document.querySelectorAll('.bt')].map(t => t.textContent.trim())")
        header = page.inner_text(".k-header")
        server.stopped()
    assert "DM" in header
    assert titles and any(t.endswith(")") for t in titles)  # a pane's title with its panel key


# =========================================================================== the look, side by side


def test_the_page_made():
    """Scenario "The page made": the side-by-side tool's recipes are docs/manual/screenshots.py's, each named by its
    recipe (the page itself is written to .scratch/web-dom-client/parity.html when the tool runs)."""
    import web_side_by_side as WS

    assert WS.recipe_names() == WS.manual_recipe_names()
    page = WS.page([(name, f"{name}.svg", f"{name}.png") for name in WS.recipe_names()])
    for name in WS.recipe_names():
        assert f'id="{name}"' in page and f"{name}.svg" in page and f"{name}.png" in page
