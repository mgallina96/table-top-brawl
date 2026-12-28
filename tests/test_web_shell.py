"""The web host (the web-shell spec): `fight`, sessions, the context, the key audit, no Textual in the host's
start menu; clicks and typing on the host (protocol v2); and the replay viewer on the host (web-replay).

Most tests drive a `host.Session` directly or the server through Starlette's test client: no app, no marker. The
browser tests carry `web` and skip when no Chromium starts (tests/web_browser.py).
"""

from __future__ import annotations

import asyncio
import json
import subprocess
import sys
import time
from pathlib import Path

import pytest
from rich.text import Text
from starlette.testclient import TestClient

from fights import fight as F
from fights.engine import paths
from fights.engine import resolve as R
from fights.present import events as EV
from fights.present import keys as KY
from fights.present import kit as K
from fights.present import style as ST
from fights.present.fight.screen import FightProgram
from fights.present.presenter import Presenter, Program
from fights.present.start import screens as PS
from fights.web import host as H
from fights.web import server as SV
from menu_runs import runs
from test_web_fight import setup_of
from web_fight import ENTRIES, dogs_fight
from web_tree import has, held, node, ops_of, words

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


def toasts(session: H.Session) -> list[str]:
    return [t.text for t in session.toasts]


# =========================================================================== fight --web and the start menu


def test_the_home_in_a_tab(tmp_path, monkeypatch, capsys):
    """Scenario "The home in a tab": `fight --no-browser --port 8766` serves the start menu; a client at 160x45
    is first shown the home: the title, New focused and Resume beside it."""
    served = []
    monkeypatch.setattr(SV.uvicorn.Server, "run", lambda self: served.append(self.config))
    monkeypatch.setattr(sys, "argv", ["fight", "--no-browser", "--port", "8766", "--logs", str(tmp_path / "logs")])
    assert F.main() == 0
    assert capsys.readouterr().out.splitlines()[-1] == "http://127.0.0.1:8766/"  # after the saves root's line
    assert served[0].port == 8766
    with TestClient(served[0].app) as client, client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "hello", "session": "tab", "cols": 160, "rows": 45})
        view = ws.receive_json()
    assert view["type"] == "view" and view["version"] == H.PROTOCOL and view["size"] == [160, 45]
    assert "_____" in words(node(view, "hometitle"))
    new, resume = node(view, "home-new"), node(view, "home-resume")
    assert (new["k"], new["label"], resume["label"]) == ("Button", "New", "Resume")
    row = node(view, "homebuttons")
    assert [c["id"] for c in row["c"]] == ["home-new", "home-resume"]  # side by side, New first
    assert view["focus"] == "home-new"


def test_web_plays_what_fight_plays(monkeypatch, capsys):
    """web-fight: `fight` with something to play reads it as `fight` does (one sheet: `fight`'s own error)."""
    monkeypatch.setattr(sys, "argv", ["fight", "--no-browser", "Aida Grassi"])
    with pytest.raises(SystemExit):
        F.main()
    assert "need at least two characters" in capsys.readouterr().err


def test_the_terminal_menu_still_leaves(tmp_path):
    """Without only_menu (the menu `fight` serves) a choice leaves the menu with its Choice."""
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
    now[0] = ST.TOAST_TIMEOUT + 0.1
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
    assert [op["f"]["text"] for op in ops_of(sent[-1], "seen")] == [[[["seen 1", {}]]]]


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


class Quiet(Counting):
    """Counting whose screen never changes."""

    def view(self) -> K.Root:
        return K.Root(K.Header(), K.Static("still", id="seen"), K.Footer())


def test_a_timer_that_changes_nothing_sends_nothing():
    """A timer after which the screen, the focus and the toasts are as they were sends no empty patch."""
    p = Quiet()

    async def go():
        s = H.Session(One(p), SIZE)
        sent = []
        s.send = sent.append
        s.frame()
        s.handle({"type": "key", "key": "t"})
        await asyncio.sleep(0.1)
        return sent

    sent = asyncio.run(go())
    assert EV.Timer("tock") in p.events and sent == []


def test_push_pop_and_the_keys_screen(tmp_path):
    """`?` pushes the keys screen (a new screen: a view), Esc pops it back (a view of the home again)."""
    s = H.Session(menu(tmp_path), SIZE)
    s.frame()
    view = s.handle({"type": "key", "key": "question_mark"})
    assert view["type"] == "view" and "Keys: type to filter" in words(node(view, "keysbox"))
    assert len(view["screens"]) == 2 and view["screens"][-1]["modal"] == 1  # over the home
    back = s.handle({"type": "key", "key": "escape"})
    assert back["type"] == "view" and has(back, "hometitle") and len(back["screens"]) == 1


def test_quit_ends_the_program(tmp_path):
    s = H.Session(menu(tmp_path), SIZE)
    assert s.handle({"type": "key", "key": "ctrl+q"}) == {"type": "exit", "value": None}
    assert s.exited and s.handle({"type": "key", "key": "n"})["type"] == "exit"


# =========================================================================== the protocol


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
    assert node(again, "menu")["hl"] == 1 and again["focus"] == "menu"
    assert "Resume (m)" in words(again["screens"][-1]["root"])


def test_a_click_on_an_option(tmp_path):
    """Scenario "A click on an option": a click on New tournament's option highlights it and opens it as Enter would
    (here: the not-here-yet warning, the list staying)."""
    s = H.Session(menu(tmp_path), SIZE)
    s.handle({"type": "key", "key": "n"})
    s.handle({"type": "click", "id": "menu", "option": 2})
    assert s.presenter.highlighted["menu"] == 2
    assert toasts(s) == ["New tournament isn't in the web version yet: run `uv run fight` for it"]


def test_a_click_on_a_button(tmp_path):
    s = H.Session(menu(tmp_path), SIZE)
    s.handle({"type": "click", "id": "home-new"})
    assert isinstance(s.presenter, PS.Menu)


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
    """The client's store (host.apply()): the view held plus each patch is the view made fresh."""
    s = H.Session(menu(tmp_path), SIZE)
    view = s.handle({"type": "key", "key": "n"})
    for key in ("down", "down", "up", "tab"):
        view = H.apply(view, s.handle({"type": "key", "key": key}))
        fresh = s.resend()
        assert view["screens"] == fresh["screens"] and view["focus"] == fresh["focus"]


def test_typed_text_goes_to_a_field():
    """`text` (no field holding the browser's focus) reaches the server's focused field; an `input` sets its value;
    Backspace as a key takes the last character; outside a field a typed character is its key."""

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
    assert s.view_message()["type"] == "view"
    s.handle({"type": "text", "text": "ab"})
    assert p.values["name"] == "ab"
    s.handle({"type": "input", "id": "name", "v": node(held(s), "name")["v"], "value": "axb"})
    assert p.values["name"] == "axb" and p.marked == 0
    s.handle({"type": "key", "key": "backspace"})
    assert p.values["name"] == "ax"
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
from pathlib import Path
import fights.present
for m in pkgutil.walk_packages(fights.present.__path__, "fights.present."):
    importlib.import_module(m.name)
web_free = not any(n == "fights.web" or n.startswith("fights.web.") for n in sys.modules)
from fights import editor as E, fight as F
from fights.engine import settings as SET
from fights.web import host as H
from fights.present.start import screens as PS
from fights.present.fight.screen import FightProgram
from fights.present.fight.setup import web_setup
from fights.present.editor.presenter import EditorProgram
logs = sys.argv[1]
s = H.Session(PS.StartMenu(logs=Path(logs), fighters=Path("."), scenarios=Path("."),
              tournaments=Path("."), only_menu=True), (160, 45))
assert s.view_message()["type"] == "view"
p = F.parser()
args = p.parse_args(["Aida Grassi", "Zoie Ross", "--auto-place", "--no-log", "--logs", logs])
F.apply_setting(p, args)
F._apply_paths(p, args)
s = H.Session(FightProgram(web_setup(p, args)), (160, 45))
assert s.view_message()["type"] == "view"
ep = E.parser()
eargs = ep.parse_args(["--no-mirror"])
SET.activate_from(ep, eargs)
for k, (module, attr) in E.FOLDER_OPTIONS.items():
    setattr(eargs, k, getattr(sys.modules[module], attr))
s = H.Session(EditorProgram(E.web_model(eargs)), (200, 50))
assert s.view_message()["type"] == "view"
loaded = sorted(n for n in sys.modules if n.split(".")[0] == "textual" or n == "fights.ui" or n.startswith("fights.ui."))
print(json.dumps({"web_free": web_free, "loaded": loaded}))
"""


def test_every_program_without_textual(tmp_path):
    """web-app, "Every program without Textual": a fresh interpreter importing every module of fights.present (no
    fights.web module loaded by them: ui-presenters), fights.fight, fights.editor and the web host, and drawing a
    start-menu, a fight and an editor session, has no textual or fights.ui module."""
    out = subprocess.run(
        [sys.executable, "-c", CHECK, str(tmp_path / "logs")], capture_output=True, text=True, check=False, cwd=ROOT
    )
    assert out.returncode == 0, out.stderr
    got = json.loads(out.stdout.strip().splitlines()[-1])
    assert got == {"web_free": True, "loaded": []}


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
    "ctrl+c",  # the log's selection
    # the fight screen's view keys (keyboard)
    "ctrl+k",
    "ctrl+i",
    "ctrl+0",
    "ctrl+plus",
    "ctrl+minus",
    "ctrl+comma",
    "ctrl+full_stop",
    "ctrl+home",
    "ctrl+left",
    "ctrl+right",
    "ctrl+up",
    "ctrl+down",
}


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
    from fights.present.editor.presenter import EditorPresenter

    news = [b for b in EditorPresenter.BINDINGS if b.action == "new"]
    assert [b.key for b in news] == ["ctrl+n", "alt+n"]
    assert "alt+n" not in KEPT | GUARDED
    reference = (ROOT / "docs" / "manual" / "keys.md").read_text(encoding="utf-8")
    assert "| `^n` `alt+n` | New |" in reference


def test_the_client_knows_the_same_keys():
    """The client's KEPT and GUARDED lists (web/client/src/input.ts) are the audit's."""
    source = (ROOT / "web" / "client" / "src" / "input.ts").read_text(encoding="utf-8")

    def listed(name: str) -> set[str]:
        line = next(ln for ln in source.splitlines() if ln.startswith(f"export const {name} = "))
        text = line.split("=", 1)[1].strip().rstrip(";")
        return set(json.loads(text.replace(", ...VIEW", ""))) | (listed("VIEW") if "...VIEW" in text else set())

    assert listed("KEPT") == KEPT and listed("GUARDED") == GUARDED


# =========================================================================== the replay on the host


@pytest.fixture
def dogs(tmp_path) -> Path:
    return dogs_fight(tmp_path / "dogs")


def header(view: dict) -> str:
    return words(next(n for n in view["screens"][-1]["root"]["c"] if n["k"] == "Header"))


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


# =========================================================================== in the browser


def wait_painted(page, count: int) -> None:
    page.wait_for_function(f"window.__fights.views + window.__fights.patches >= {count}", timeout=15000)
    from web_browser import frames  # noqa: PLC0415  only the browser tests

    frames(page)  # the paint after the message (the timing hook's own frame)


@pytest.mark.web
def test_keys_and_a_click_in_chromium(chromium, tmp_path):
    """Scenario "Keys and a click in Chromium": `n` shows the New list, a click on New world's option highlights it
    and shows the not-here-yet warning."""
    from web_browser import serving

    with serving(SV.Server(lambda: menu(tmp_path)).app()) as url:
        page = chromium.new_page(viewport={"width": 1600, "height": 900})
        page.goto(url + "?cols=160&rows=45")
        page.wait_for_function("window.__fights && window.__fights.firstPaint !== null", timeout=15000)
        assert "_____" in page.inner_text("[data-id=hometitle]")
        page.keyboard.press("n")
        wait_painted(page, 2)
        assert "New (m)" in page.inner_text("[data-id=menu]")
        page.click("[data-id=menu] [data-opt='4']")  # New world's option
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


def test_a_typed_character_is_named_as_textual_names_it(snapshot):
    """Every printable ASCII character typed outside a text field becomes the key Textual named it (`>`: a level),
    frozen from Textual's `_character_to_key()`."""
    import string

    import frozen as FZ
    from fights.web.host import key_of_char

    chars = list(string.printable.strip() + " ")

    FZ.check(snapshot, chars, [key_of_char(ch) for ch in chars])


def test_ctrl_c_stops_the_server_quietly(monkeypatch):
    """ctrl+c on a serving command: uvicorn stops and raises it again; serve() returns 130 and the server is stopped."""
    stopped = []
    monkeypatch.setattr(SV.Server, "stopped", lambda self: stopped.append(self))

    def interrupted(self) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr(SV.uvicorn.Server, "run", interrupted)
    assert SV.serve(lambda: None, browser=False) == 130  # type: ignore[arg-type, return-value]  # noqa: PLR2004
    assert len(stopped) == 1


def test_the_bundle_is_asked_again_on_every_load():
    """The bundle's files carry no hash in their names: each goes with `no-cache`, so a rebuild reaches the tab."""
    client = TestClient(SV.Server(lambda: None).app())  # type: ignore[arg-type, return-value]
    got = client.get("/assets/index.js")
    assert got.status_code == 200  # noqa: PLR2004  HTTP OK
    assert got.headers["cache-control"] == "no-cache"


class Thinker(Presenter):
    """On a timer: "thinking", a worker that sleeps `slow` seconds, then "picked" (an AI turn's start, in small)."""

    BINDINGS = (KY.Binding("t", "turn", "Turn"),)

    def __init__(self, slow: float) -> None:
        super().__init__()
        self.slow = slow
        self.text = "idle"

    def view(self) -> K.Root:
        return K.Root(K.Header(), K.Static(self.text, id="said"), K.Footer())

    def action_turn(self) -> None:
        self.ctx.set_timer(0.01, "turn")

    def handle(self, event) -> bool:
        if isinstance(event, EV.Timer) and event.name == "turn":
            self.text = "thinking"
            self.ctx.run_worker(self.pick, "pick")
            return True
        if isinstance(event, EV.WorkerDone):
            self.text = str(event.result)
            return True
        return super().handle(event)

    def pick(self) -> str:
        """The worker: `slow` seconds of thought, then the pick."""
        time.sleep(self.slow)
        return "picked"


def said(sent: list) -> list:
    """The texts the patches sent gave the static `said`, in order."""
    return [op["f"]["text"][0][0][0] for msg in sent if msg["type"] == "patch" for op in ops_of(msg, "said")]


@pytest.mark.parametrize(("slow", "shown"), [(0.0, ["picked"]), (0.4, ["thinking", "picked"])])
def test_a_quick_worker_is_one_update(slow, shown):
    """A frame due while a worker just started waits up to WORKER_GRACE for it: a quick result goes out with it as one
    update (no frame of the state between for a moment); a slow one shows the state between after the grace."""

    async def go():
        s = H.Session(One(Thinker(slow)), SIZE)
        sent = []
        s.send = sent.append
        s.frame()
        s.handle({"type": "key", "key": "t"})
        await asyncio.sleep(slow + H.WORKER_GRACE + 0.3)
        return sent

    assert said(asyncio.run(go())) == shown


def fight_session(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> H.Session:
    """The fixture duo's fight in a tab, its settings.json in `tmp_path`."""
    program = FightProgram(setup_of(tmp_path, "--motion", "off"))
    monkeypatch.setattr(paths, "DATA", tmp_path)
    s = H.Session(program, SIZE)
    s.set_layers(on=True)
    return s


def test_a_setting_remembered(tmp_path, monkeypatch):
    """Scenario "Remembered": `hide_log` true written, and the view of a fight opened then says so (the page opens it
    with no log: web/client/test/screen.test.ts, "hidden when the settings say so")."""
    s = fight_session(tmp_path, monkeypatch)
    assert s.view_message()["settings"]["hide_log"] is False
    answer = s.handle({"type": "setting", "key": "hide_log", "value": True, "n": 1})
    assert answer["type"] == "patch" and not answer["ops"]
    assert json.loads((tmp_path / "settings.json").read_text(encoding="utf-8"))["hide_log"] is True
    assert H.Session(s.program, SIZE).view_message()["settings"]["hide_log"] is True


@pytest.mark.parametrize(
    "msg", [{"key": "narrator_model", "value": "x"}, {"key": "hide_log", "value": "yes"}, {"value": True}, {"key": []}]
)
def test_another_setting(tmp_path, monkeypatch, msg):
    """Scenario "Another key": anything but `map_3d` and `hide_log` with a boolean is an error, and writes nothing."""
    s = fight_session(tmp_path, monkeypatch)
    s.view_message()
    assert s.handle({"type": "setting", **msg})["type"] == "error"
    assert not (tmp_path / "settings.json").exists()


def test_every_key_has_one_side(tmp_path, monkeypatch):
    """Scenario "Every key has one side": with the actions focused, then the map, the page answers the keys of
    `switches` and of the map's `view_keys` (without the focus, its `free_keys`), and the host's bindings hold every
    other: a key of both reaches the host as one to give back, and does nothing there."""
    s = fight_session(tmp_path, monkeypatch)
    s.view_message()
    fp = s.presenter
    keys = {k for b in fp.BINDINGS for k in b.keys}
    for focus in ("actions", "map"):
        s.handle({"type": "focus", "id": focus, "n": s.focus_n + 1, "whole": "", "hidden": []})
        panes, m = node(held(s), "fight"), node(held(s), "map")
        view = set(m["free_keys"]) | (set(m["view_keys"]) if focus == "map" else set())
        page = set(panes["switches"]) | view
        assert set(panes["switches"]) == {"a", "m", "l", "f", "d", "z", "q", "ctrl+i", "g"} & keys
        assert not set(panes["switches"]) & view
        assert not set(panes["acts"]) & page
        for k in sorted(page):
            s.take_plays()
            before = (fp.focused, fp.whole, fp.message)
            answer = s.handle({"type": "key", "key": k})
            assert answer["ops"] == [], k
            assert [(p["type"], p["key"]) for p in s.take_plays()] == [("map_key", k)], k
            assert (fp.focused, fp.whole, fp.message) == before, k
        ours = [k for k in sorted(keys - page) if KY.binding_for(fp.BINDINGS, k) is not None]
        assert not [
            k for k in ours if s.switch_of(fp.focused_component(), k) or s.view_key_of(fp.focused_component(), k)
        ]


def test_the_focus_told_and_the_hosts_own(tmp_path, monkeypatch):
    """The focus's number: each answer says the last the host took; a component gone keeps the host's focus (a dialog
    came up first), which the answer then carries."""
    s = fight_session(tmp_path, monkeypatch)
    s.view_message()
    answer = s.handle({"type": "focus", "id": "detailbox", "n": 1, "whole": "", "hidden": []})
    assert (answer["focus"], answer["n"]) == ("detailbox", 1)
    s.handle({"type": "key", "key": "question_mark"})  # the keys screen
    dialog = s.presenter
    was = dialog.focused
    answer = s.handle({"type": "focus", "id": "side", "n": 2, "whole": "", "hidden": []})
    assert s.presenter is dialog and dialog.focused == was
    assert answer["n"] == 2 and answer.get("focus", was) == was  # noqa: PLR2004  the page's second move


def test_a_worker_leaves_the_loop_its_turns(monkeypatch):
    """A worker's start sets the GIL's switch interval to WORKER_SWITCH: beside a CPU-bound worker (a scenario's
    rating) each system call of the loop's thread waited Python's 5 ms for the GIL, and a click opening a choice on
    the scenario form took seconds."""
    monkeypatch.setattr(sys, "getswitchinterval", lambda: 0.005)
    set_to = []
    monkeypatch.setattr(sys, "setswitchinterval", set_to.append)

    async def go():
        s = H.Session(One(Thinker(0.0)), SIZE)
        s.send = lambda _msg: None
        s.frame()
        s.handle({"type": "key", "key": "t"})
        await asyncio.sleep(H.WORKER_GRACE + 0.2)

    asyncio.run(go())
    assert set_to == [H.WORKER_SWITCH]
