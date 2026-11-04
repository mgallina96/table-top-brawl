"""The web host (the web-shell spec): `fight --web`, sessions, the context, protocol v1, the mouse, the key audit,
no Textual in the host's start menu; and the replay viewer on the host (web-replay, "Served by the web host").

Most tests drive a `host.Session` directly or the server through Starlette's test client: no app, no marker. The
browser tests carry `web` and skip when no Chromium starts (tests/web_browser.py).
"""

from __future__ import annotations

import asyncio
import json
import subprocess
import sys
from pathlib import Path

import pytest
from rich.text import Text
from starlette.testclient import TestClient

from fights import fight as F
from fights.engine import resolve as R
from fights.present import events as EV
from fights.present import keys as KY
from fights.present import kit as K
from fights.present import render as RD
from fights.present.presenter import Presenter, Program
from fights.present.start import screens as PS
from fights.web import host as H
from fights.web import server as SV
from parity import runs
from web_fight import ENTRIES, dogs_fight

SIZE = (160, 45)
ROOT = Path(__file__).resolve().parents[1]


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


def regions(msg: dict) -> dict[str, dict]:
    """A view's regions by id."""
    return {r["id"]: r for r in msg["regions"]}


def text_of(region: dict) -> str:
    return "\n".join(H.region_text(region))


def toasts(session: H.Session) -> list[str]:
    return [t.text for t in session.toasts]


def cell_of(session: H.Session, cid: str, option: int) -> tuple[int, int]:
    """A cell on option `option` of list `cid` (its first line, a few cells in)."""
    _, layout = session.draw()
    lay = layout.of(cid)
    rows = RD.option_rows(lay.node, lay.content.width)
    line = next(i for i, (index, _) in enumerate(rows) if index == option)
    return lay.content.x + 2, lay.content.y + line - session.top.state.scroll.get(cid, 0)


# =========================================================================== fight --web and the start menu


def test_the_home_in_a_tab(tmp_path, monkeypatch, capsys):
    """Scenario "The home in a tab": `fight --web --no-browser --port 8766` serves the start menu; a client at 160x45
    is first shown the home: the title, New focused (its label reversed) and Resume beside it."""
    served = []
    monkeypatch.setattr(SV.uvicorn.Server, "run", lambda self: served.append(self.config))
    monkeypatch.setattr(
        sys, "argv", ["fight", "--web", "--no-browser", "--port", "8766", "--logs", str(tmp_path / "logs")]
    )
    assert F.main() == 0
    assert capsys.readouterr().out.strip() == "http://127.0.0.1:8766/"
    assert served[0].port == 8766
    with TestClient(served[0].app) as client, client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "hello", "session": "tab", "cols": 160, "rows": 45})
        view = ws.receive_json()
    assert view["type"] == "view" and view["version"] == H.PROTOCOL and view["size"] == [160, 45]
    shown = regions(view)
    assert "_____" in text_of(shown["hometitle"])
    new, resume = shown["home-new"], shown["home-resume"]
    assert "New" in text_of(new) and "Resume" in text_of(resume)
    assert new["box"][1] == resume["box"][1] and new["box"][0] < resume["box"][0]
    label = next(s for s in new["lines"][1] if "New" in s[0])
    assert label[1]["b"] == 1 and label[1]["bg"] != RD.Colour.parse("$primary").hex  # focused: reversed


def test_web_plays_what_fight_plays(monkeypatch, capsys):
    """web-fight: `fight --web` with something to play reads it as `fight` does (one sheet: `fight`'s own error)."""
    monkeypatch.setattr(sys, "argv", ["fight", "--web", "--no-browser", "Aida Grassi"])
    with pytest.raises(SystemExit):
        F.main()
    assert "need at least two characters" in capsys.readouterr().err


def test_not_here_yet(tmp_path):
    """Scenario "Not here yet": New, then New fight: a warning says it isn't in the web version yet, and the New list
    is still shown."""
    s = H.Session(menu(tmp_path), SIZE)
    s.handle({"type": "key", "key": "n"})
    patch = s.handle({"type": "key", "key": "enter"})
    assert toasts(s) == ["New fight isn't in the web version yet: run `uv run fight` for it"]
    assert s.toasts[0].severity == "warning"
    assert isinstance(s.presenter, PS.Menu) and s.presenter.kind == PS.RN.NEW_MENU
    assert patch["type"] == "patch" and any("web version yet" in "".join(t for t, _ in row[2]) for row in patch["rows"])


def test_a_saved_run_isnt_here_either(tmp_path):
    runs(tmp_path / "logs", 2)
    s = H.Session(menu(tmp_path), SIZE)
    s.handle({"type": "key", "key": "r"})
    s.handle({"type": "key", "key": "enter"})
    assert toasts(s) == ["Resume isn't in the web version yet: run `uv run fight` for it"]
    assert not s.exited


def test_the_terminal_menu_still_leaves(tmp_path):
    """Without only_menu (the Textual menu) the choices leave the menu as before."""
    from present import Harness

    h = Harness(
        PS.StartMenu(
            logs=tmp_path / "logs", fighters=F.FIGHTERS_PATH, scenarios=R.SCENARIOS_PATH, tournaments=R.TOURNAMENTS_PATH
        ),
        SIZE,
    )
    h.press("n", "down", "enter")
    assert h.exited and h.return_value == PS.RN.Choice(PS.RN.SCENARIO)


def test_a_toast_goes_after_its_time(tmp_path):
    now = [0.0]
    s = H.Session(menu(tmp_path), SIZE, clock=lambda: now[0])
    s.handle({"type": "key", "key": "n"})
    s.handle({"type": "key", "key": "enter"})
    assert toasts(s)
    now[0] = RD.TOAST_TIMEOUT + 0.1
    s.frame()
    assert toasts(s) == []


# =========================================================================== the context


class Counting(Presenter):
    """A presenter that runs a worker returning 7 and counts the events it gets."""

    BINDINGS = (KY.Binding("w", "work", "Work"), KY.Binding("t", "tick", "Tick"))

    def __init__(self) -> None:
        super().__init__()
        self.events: list = []

    def handle(self, event) -> bool:
        self.events.append(event)
        return super().handle(event)

    def view(self) -> K.Root:
        done = [e for e in self.events if isinstance(e, (EV.WorkerDone, EV.Timer))]
        return K.Root(K.Header(), K.Static(f"seen {len(done)}", id="seen"), K.Footer())

    def action_work(self) -> None:
        self.ctx.run_worker(lambda: 7, "seven")

    def action_tick(self) -> None:
        self.ctx.set_timer(0.01, "tock")


class One(Program):
    TITLE = "test"

    def __init__(self, presenter: Presenter) -> None:
        self.presenter = presenter

    def first(self) -> Presenter:
        return self.presenter


def test_a_workers_result():
    """Scenario "A worker's result": a worker returning 7 comes back as WorkerDone(7) to its presenter on the
    session, and the screen is drawn again (a patch goes to the tab)."""
    p = Counting()

    async def go():
        s = H.Session(One(p), SIZE)
        sent = []
        s.send = sent.append
        s.frame()
        s.handle({"type": "key", "key": "w"})
        for _ in range(200):
            if any(isinstance(e, EV.WorkerDone) for e in p.events):
                break
            await asyncio.sleep(0.01)
        return sent

    sent = asyncio.run(go())
    done = [e for e in p.events if isinstance(e, EV.WorkerDone)]
    assert done == [EV.WorkerDone("seven", 7, None)]
    assert sent and sent[-1]["type"] == "patch"
    assert any("seen 1" in "".join(t for t, _ in row[2]) for row in sent[-1]["rows"])


def test_a_timer_on_the_loop():
    p = Counting()

    async def go():
        s = H.Session(One(p), SIZE)
        sent = []
        s.send = sent.append
        s.frame()
        s.handle({"type": "key", "key": "t"})
        await asyncio.sleep(0.1)
        return sent

    sent = asyncio.run(go())
    assert EV.Timer("tock") in p.events and sent[-1]["type"] == "patch"


def test_push_pop_and_the_keys_screen(tmp_path):
    """`?` pushes the keys screen (a new screen: a view), Esc pops it back (a view of the home again)."""
    s = H.Session(menu(tmp_path), SIZE)
    s.frame()
    view = s.handle({"type": "key", "key": "question_mark"})
    assert view["type"] == "view" and "Keys. Esc" in text_of(regions(view)["keysbox"])
    back = s.handle({"type": "key", "key": "escape"})
    assert back["type"] == "view" and "hometitle" in regions(back)


def test_quit_ends_the_program(tmp_path):
    s = H.Session(menu(tmp_path), SIZE)
    assert s.handle({"type": "key", "key": "ctrl+q"}) == {"type": "exit", "value": None}
    assert s.exited and s.handle({"type": "key", "key": "n"})["type"] == "exit"


# =========================================================================== protocol v1


def test_back_where_it_was(tmp_path):
    """Scenario "Back where it was": a tab opens Resume, moves to the second run and reloads: the Resume list is shown
    again with the second run highlighted."""
    runs(tmp_path / "logs", 3)
    app = SV.Server(lambda: menu(tmp_path)).app()
    with TestClient(app) as client:
        with client.websocket_connect("/ws") as ws:
            ws.send_json({"type": "hello", "session": "tab", "cols": 120, "rows": 40})
            ws.receive_json()
            for key in ("r", "down"):
                ws.send_json({"type": "key", "key": key})
                ws.receive_json()
        with client.websocket_connect("/ws") as ws:
            ws.send_json({"type": "hello", "session": "tab", "cols": 120, "rows": 40})
            again = ws.receive_json()
    assert again["type"] == "view" and again["session"] == "tab"
    menu_region = regions(again)["menu"]
    assert menu_region["box"][1] == 1 and "Resume (m)" in H.region_text(menu_region)[0]
    highlight = RD.Colour.parse("$block-cursor-background").hex
    lit = [y for y, line in enumerate(menu_region["lines"]) if any(st["bg"] == highlight for _, st in line)]
    assert lit and lit[0] == 1 + 2  # the second run: its two lines after the first's two, under the border


def test_only_the_rows_that_changed(tmp_path):
    """Scenario "Only the rows that changed": `down` in the New list patches the list's rows of the old and the new
    highlight and the details pane's rows, nothing else."""
    s = H.Session(menu(tmp_path), SIZE)
    s.handle({"type": "key", "key": "n"})
    patch = s.handle({"type": "key", "key": "down"})
    assert patch["type"] == "patch" and patch["regions"] == [] and patch["remove"] == []
    touched = {rid for rid, _, _ in patch["rows"]}
    assert touched == {"menu", "detail"}
    rows = sorted(y for rid, y, _ in patch["rows"] if rid == "menu")
    assert rows == [1, 2, 3, 4]  # New fight's two lines, New scenario's two (inside the border)


def test_a_click_on_an_option(tmp_path):
    """Scenario "A click on an option": a press and release on New tournament's option highlights it and opens it as
    Enter would (here: the not-here-yet warning, the list staying)."""
    s = H.Session(menu(tmp_path), SIZE)
    s.handle({"type": "key", "key": "n"})
    x, y = cell_of(s, "menu", 2)
    s.handle({"type": "mouse", "action": "down", "cell": [x, y], "button": 0})
    s.handle({"type": "mouse", "action": "up", "cell": [x, y], "button": 0})
    assert s.presenter.highlighted["menu"] == 2
    assert toasts(s) == ["New tournament isn't in the web version yet: run `uv run fight` for it"]


def test_a_click_on_a_button(tmp_path):
    s = H.Session(menu(tmp_path), SIZE)
    _, layout = s.draw()
    r = layout.of("home-new").region
    for action in ("down", "up"):
        s.handle({"type": "mouse", "action": action, "cell": [r.x + 3, r.y + 1], "button": 0})
    assert isinstance(s.presenter, PS.Menu)


def test_hovering_an_option(tmp_path):
    """Scenario "Hovering an option": the mouse onto New campaign's option: the next patch draws it in the hover
    style, and no event reaches the presenter."""
    s = H.Session(menu(tmp_path), SIZE)
    s.handle({"type": "key", "key": "n"})
    seen = []
    p = s.presenter
    real = p.handle
    p.handle = lambda e: seen.append(e) or real(e)  # type: ignore[method-assign]
    x, y = cell_of(s, "menu", 3)
    patch = s.handle({"type": "mouse", "action": "move", "cell": [x, y]})
    assert seen == []
    hover = (
        RD.Colour.parse("$surface").tint(RD.Colour.parse("$foreground 5%")) + RD.Colour.parse("$block-hover-background")
    ).hex
    rows = [(y, line) for rid, y, line in patch["rows"] if rid == "menu"]
    assert rows and all(any(st["bg"] == hover for _, st in line) for _, line in rows)
    assert s.handle({"type": "mouse", "action": "move", "cell": [x + 1, y]})["rows"] == []  # the same option


def test_the_wheel_scrolls_without_moving_the_highlight(tmp_path):
    runs(tmp_path / "logs", 30)
    s = H.Session(menu(tmp_path), SIZE)
    s.handle({"type": "key", "key": "r"})
    x, y = cell_of(s, "menu", 0)
    s.handle({"type": "mouse", "action": "wheel", "cell": [x, y], "dy": 1})
    assert s.top.state.scroll["menu"] == H.WHEEL_LINES and s.presenter.highlighted["menu"] == 0


def test_a_message_it_doesnt_know(tmp_path):
    app = SV.Server(lambda: menu(tmp_path)).app()
    with TestClient(app) as client, client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "hello"})
        ws.receive_json()
        ws.send_json({"type": "dance"})
        assert ws.receive_json()["type"] == "error"
        ws.send_json({"type": "key", "key": "n"})
        assert ws.receive_json()["type"] == "view"  # the New list: a new screen


def test_a_patch_turns_the_view_into_the_next(tmp_path):
    """The client's painting (host.apply()): the view held plus each patch is the view drawn fresh."""
    s = H.Session(menu(tmp_path), SIZE)
    held = s.handle({"type": "key", "key": "n"})
    for key in ("down", "down", "up", "tab"):
        held = H.apply(held, s.handle({"type": "key", "key": key}))
        fresh = s.view_message()
        assert regions(held) == regions(fresh)


def test_typed_text_goes_to_a_field():
    """`text` reaches a focused field at its cursor; the editing keys move it; outside a field a typed character is
    its key."""

    class Field(Presenter):
        BINDINGS = (KY.Binding("x", "mark", "Mark"),)

        def __init__(self) -> None:
            super().__init__()
            self.focused = "name"
            self.values["name"] = ""
            self.marked = 0

        def view(self) -> K.Root:
            return K.Root(K.Input(value=self.values["name"], id="name"), K.Button(label="Go", id="go"))

        def action_mark(self) -> None:
            self.marked += 1

    p = Field()
    s = H.Session(One(p), (40, 10))
    s.handle({"type": "text", "text": "ab"})
    s.handle({"type": "key", "key": "left"})
    s.handle({"type": "text", "text": "x"})
    assert p.values["name"] == "axb" and p.marked == 0
    s.handle({"type": "key", "key": "backspace"})
    assert p.values["name"] == "ab"
    s.handle({"type": "key", "key": "tab"})
    s.handle({"type": "text", "text": "x"})
    assert p.marked == 1


# =========================================================================== sessions


def test_sessions_go_when_idle():
    now = [0.0]
    sessions = H.Sessions(lambda size: H.Session(One(Counting()), size), clock=lambda: now[0])
    first = sessions.get("a", SIZE)
    assert sessions.get("a", SIZE) is first
    now[0] = H.IDLE_SECONDS + 1
    assert sessions.get("a", SIZE) is not first


def test_the_lan_token(tmp_path):
    app = SV.Server(lambda: menu(tmp_path), token="right").app()
    with TestClient(app) as client, client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "hello", "token": "wrong"})
        with pytest.raises(Exception) as e:  # noqa: PT011  the close comes as the client's disconnect
            ws.receive_json()
    assert getattr(e.value, "code", None) == SV.BAD_TOKEN


# =========================================================================== no Textual


CHECK = """
import importlib, json, pkgutil, sys
import fights.present
for m in pkgutil.walk_packages(fights.present.__path__, "fights.present."):
    importlib.import_module(m.name)
for name in json.loads(sys.argv[1]):
    importlib.import_module(name)
from fights.web import host as H
from fights.present.start import screens as PS
from pathlib import Path
s = H.Session(PS.StartMenu(logs=Path(sys.argv[2]), fighters=Path("."), scenarios=Path("."),
              tournaments=Path("."), only_menu=True), (160, 45))
assert s.view_message()["type"] == "view"
print(json.dumps(sorted(n for n in sys.modules if n == "textual" or n.startswith("textual."))))
"""


def textual_loaded(tmp_path, *extra: str) -> list[str]:
    """The textual modules a fresh interpreter has after importing every presenter module (and `extra`), the web
    host, and drawing a start-menu session."""
    out = subprocess.run(
        [sys.executable, "-c", CHECK, json.dumps(list(extra)), str(tmp_path / "logs")],
        capture_output=True,
        text=True,
        check=True,
        cwd=ROOT,
    )
    return json.loads(out.stdout.strip().splitlines()[-1])


def test_a_fresh_interpreter(tmp_path):
    """Scenario "A fresh interpreter": importing the web host and the start menu's presenters and running the home in
    a session loads no textual module."""
    assert textual_loaded(tmp_path) == []


def test_textual_through_the_back_door(tmp_path):
    """Scenario "Textual through the back door": a presenter module importing fights.fight would load Textual, and
    the check names what got loaded."""
    loaded = textual_loaded(tmp_path, "fights.fight")
    assert "textual" in loaded and "textual.app" in loaded


# =========================================================================== the key audit


KEPT = {"ctrl+n", "ctrl+t", "ctrl+w", "ctrl+shift+n", "ctrl+shift+t", "ctrl+shift+w", "ctrl+tab"}
GUARDED = {
    "f5",
    "ctrl+r",
    "ctrl+l",
    "ctrl+s",
    "ctrl+p",
    "ctrl+f",
    "ctrl+z",
    "ctrl+y",
    "ctrl+c",
}  # ctrl+c since web-fight (the log's selection)


def generate():
    import importlib.util

    spec = importlib.util.spec_from_file_location("generate", ROOT / "docs" / "manual" / "generate.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def kept_without_a_second_key(tables) -> list[str]:
    """Every binding on a key the browser keeps with no other key for its action in its table: "table: key"."""
    out = []
    for _part, title, bindings in tables:
        for b in bindings:
            keys = [k.strip() for k in b.key.split(",")]
            if not any(k in KEPT for k in keys):
                continue
            others = [k for c in bindings if c.action == b.action for k in c.key.split(",") if k.strip() not in KEPT]
            if not others:
                out.append(f"{title}: {b.key}")
    return out


def test_every_binding_a_browser_keeps_has_a_second_key():
    """The audit over every app's bindings as the key reference lists them: none on a kept key alone."""
    assert kept_without_a_second_key(generate().binding_tables()) == []


def test_the_audit_catches_one():
    class B:
        def __init__(self, key, action):
            self.key, self.action = key, action

    assert kept_without_a_second_key([("p", "Tabs", [B("ctrl+t", "tab"), B("x", "other")])]) == ["Tabs: ctrl+t"]


def test_the_editors_new():
    """Scenario "The editor's New": ctrl+n (New) has a second key a browser delivers, and the key reference lists
    both."""
    from fights import editor as E

    news = [b for b in E.EditorApp.BINDINGS if b.action == "new"]
    assert [b.key for b in news] == ["ctrl+n", "alt+n"]
    assert "alt+n" not in KEPT | GUARDED
    reference = (ROOT / "docs" / "manual" / "keys.md").read_text(encoding="utf-8")
    assert "| `^n` `alt+n` | New |" in reference


def test_the_client_knows_the_same_keys():
    """The client's KEPT and GUARDED lists (web/client/src/input.ts) are the audit's."""
    source = (ROOT / "web" / "client" / "src" / "input.ts").read_text(encoding="utf-8")

    def listed(name: str) -> set[str]:
        line = next(ln for ln in source.splitlines() if ln.startswith(f"export const {name} = "))
        return set(json.loads(line.split("=", 1)[1].strip().rstrip(";")))

    assert listed("KEPT") == KEPT and listed("GUARDED") == GUARDED


# =========================================================================== the replay on the host


@pytest.fixture
def dogs(tmp_path) -> Path:
    return dogs_fight(tmp_path / "dogs")


def header(msg_or_regions) -> str:
    rs = msg_or_regions if isinstance(msg_or_regions, dict) and "header" in msg_or_regions else regions(msg_or_regions)
    return text_of(rs["header"])


def test_the_same_steps_on_the_host(dogs):
    """Scenario "The same steps on the host": a fight of four entries, `left`, `home`, `right`: the header reads entry
    3, 0, then 1 of 4."""
    with TestClient(SV.create_app(dogs)) as client, client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "hello", "cols": 160, "rows": 45})
        held = ws.receive_json()
        assert f"entry {ENTRIES} of {ENTRIES}" in header(held)
        for key, entry in (("left", 3), ("home", 0), ("right", 1)):
            ws.send_json({"type": "key", "key": key})
            held = H.apply(held, ws.receive_json())
            assert f"entry {entry} of {ENTRIES}" in header(held)


def test_twelve_of_twenty():
    """Scenario "Twelve of twenty": a fighter at 12 of 20 HP: the bar's cells hold "12/20" centred as meter() makes it,
    each character in its own cell of a cell-exact region, bold on the filled part and regular on the rest."""
    from fights.ui.fight.roster import METER_W, meter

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

    s = H.Session(One(Roster()), (40, 5))
    region = regions(s.view_message())["roster"]
    assert region["exact"] == 1
    cells = [(ch, st) for text, st in region["lines"][1] for ch in text]
    start = next(i for i in range(len(cells)) if "".join(c for c, _ in cells[i : i + 3]) == "HP ") + 3
    shown = cells[start : start + METER_W]
    assert "".join(c for c, _ in shown) == "12/20".center(METER_W)
    filled = round(12 / 20 * METER_W)
    assert all(st.get("b") == 1 for _, st in shown[:filled])
    assert all("b" not in st for _, st in shown[filled:])


# =========================================================================== in the browser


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


def wait_painted(page, count: int) -> None:
    page.wait_for_function(f"window.__fights.views + window.__fights.patches >= {count}", timeout=15000)
    page.wait_for_timeout(100)  # the paint after the message (the timing hook's own frame)


@pytest.mark.web
def test_keys_and_a_click_in_chromium(chromium, tmp_path):
    """Scenario "Keys and a click in Chromium": `n` shows the New list, a click on New world's option highlights it
    and shows the not-here-yet warning."""
    from web_browser import serving

    with serving(SV.Server(lambda: menu(tmp_path)).app()) as url:
        page = chromium.new_page(viewport={"width": 1600, "height": 900})
        page.goto(url + "?cols=160&rows=45")
        page.wait_for_function("window.__fights && window.__fights.firstPaint !== null", timeout=15000)
        assert "_____" in page.inner_text("[data-region=hometitle]")
        page.keyboard.press("n")
        wait_painted(page, 2)
        assert "New (m)" in page.inner_text("[data-region=menu]")
        box = page.locator("[data-region=menu]").bounding_box()
        line = box["height"] / 42  # the list's rows (160x45: 42 lines from the header to the message line)
        page.mouse.click(box["x"] + 30, box["y"] + line * (1 + 8) + line / 2)  # New world's first line
        page.wait_for_function('document.body.innerText.includes("isn\'t in the web version yet")', timeout=15000)
        assert "New world isn't in the web version yet" in page.inner_text("body")


@pytest.mark.web
def test_quick_save_stays_in_the_page(chromium, tmp_path):
    """Scenario "Quick-save stays in the page": f5 doesn't reload the page and reaches the server as `f5`."""
    from web_browser import serving

    got = []

    class F5(Presenter):
        BINDINGS = (KY.Binding("f5", "save", "Quick-save"),)

        def view(self) -> K.Root:
            return K.Root(K.Header(), K.Static(f"saves {len(got)}", id="saves"), K.Footer())

        def action_save(self) -> None:
            got.append("f5")

    with serving(SV.Server(lambda: One(F5())).app()) as url:
        page = chromium.new_page(viewport={"width": 1600, "height": 900})
        page.goto(url)
        page.wait_for_function("window.__fights && window.__fights.firstPaint !== null", timeout=15000)
        page.evaluate("window.__stayed = true")
        page.keyboard.press("F5")
        page.wait_for_function("document.body.innerText.includes('saves 1')", timeout=15000)
        assert page.evaluate("window.__stayed === true")
    assert got == ["f5"]


def test_a_typed_character_is_named_as_textual_names_it():
    """Every printable ASCII character typed outside a text field becomes the key Textual would name (`>`: a level)."""
    import string

    from textual.keys import _character_to_key

    from fights.web.host import key_of_char

    for ch in string.printable.strip() + " ":
        assert key_of_char(ch) == _character_to_key(ch), ch
