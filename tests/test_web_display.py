"""What is on screen switched in the browser (display-switches-client: fight-screen "Switching what is shown never
waits", web-client "The fight screen laid out in the browser"): the panes, the focus, the levels and the 3D view, with a
server that doesn't answer.

Every test carries `web`. The rules of the switches are tested in web/client/test/screen.test.ts, the levels' in
view.test.ts there, the transition between the views in tests/test_web_map_3d.py. `v` on the map and `l`/`q` write settings.json: the
data root is `tmp_path` once the fight is made.
"""

from __future__ import annotations

import contextlib
import itertools
import json

import pytest

from fights.engine import paths
from fights.engine import resolve as R
from fights.engine import settings as SET
from fights.present.fight.screen import FightProgram
from fights.present.map import draw as MD
from fights.web import server as SV
from test_web_fight import setup_of
from web_browser import frames, on_server, poll, serving, settled, silent, window_of

pytestmark = pytest.mark.web

WAREHOUSE = "warehouse"
LOFT = "two_level_loft"
MAP = "document.querySelector('canvas[data-map=map]')"
THREE = "document.querySelector('canvas.map3d')"
SCROLLER = (
    "[...document.querySelectorAll('[data-id=log], [data-id=log] *')].find(e => e.scrollHeight > e.clientHeight + 9)"
)


@contextlib.contextmanager
def fight_page(chromium, tmp_path, monkeypatch, name: str, *extra: str, places=("3,5", "2,5")):
    """The fixture duo on map `name` in a tab: (the page, the session, the messages the server sent it)."""
    program = FightProgram(
        setup_of(tmp_path, "--map", str(R.MAPS_PATH / f"{name}.json"), "--callouts", "off", *extra, places=places)
    )
    monkeypatch.setattr(paths, "DATA", tmp_path)
    (tmp_path / "settings.json").write_text('{"map_3d": false}', encoding="utf-8")
    server = SV.Server(lambda: program)
    with serving(server.app()) as url:
        page = chromium.new_page(viewport={"width": 1600, "height": 900})
        errors: list[str] = []
        got: list[dict] = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("websocket", lambda ws: ws.on("framereceived", lambda data: got.append(json.loads(data))))
        page.goto(url + "?cols=160&rows=45")
        page.wait_for_function("window.__fights && window.__fights.firstPaint !== null", timeout=15000)
        settled(page, lambda: len(got))  # the other levels are in
        page.evaluate(f"window.__rest = {BORDERS}")
        yield page, next(iter(server.sessions.by_id.values())), got
        assert not errors


def shown(page, pane: str) -> bool:
    """Whether the fight's pane `pane` shows."""
    return page.evaluate(
        "id => getComputedStyle(document.querySelector(`[data-id=${id}]`)).visibility === 'visible'", pane
    )


PANES = ("side", "detailbox", "logpane", "mappane")
BORDERS = (
    f"{json.dumps(PANES)}.map(i => getComputedStyle(document.querySelector(`[data-id=${{i}}] > .bd`)).borderTopColor)"
)


def lit(page) -> str:
    """The pane whose border isn't as it was when the page opened, the actions focused ("": none)."""
    now, rest = page.evaluate(BORDERS), page.evaluate("window.__rest")
    return " ".join(i for i, a, b in zip(PANES, now, rest, strict=True) if a != b)


def press(page, *keys: str) -> None:
    """`keys` pressed, and the frames that follow."""
    for k in keys:
        page.keyboard.press(k)
    frames(page)


def title(page) -> str:
    return page.evaluate("document.querySelector('[data-id=mappane]').textContent")


def test_a_pane_hidden_with_a_silent_server(chromium, tmp_path, monkeypatch):
    """Scenario "A pane hidden with a server that doesn't answer": `l`, `z` and `q`: the log is gone and the map has its rows on
    the next frames; then the map maximised and hidden as quickly, the server told where it all ended."""
    with (
        fight_page(chromium, tmp_path, monkeypatch, WAREHOUSE, "--motion", "off") as (page, session, _got),
        pytest.MonkeyPatch.context() as mp,
    ):
        assert shown(page, "logpane") and lit(page) == ""
        rows = window_of(page)[0][3]
        with silent(page, session, mp) as asked:
            press(page, "l")
            assert lit(page) == "logpane"
            press(page, "z")
            assert not shown(page, "mappane") and shown(page, "logpane")
            press(page, "q")
            assert not shown(page, "logpane") and shown(page, "turn")
            assert window_of(page)[0][3] > rows
            press(page, "m", "z")
            assert not shown(page, "turn") and shown(page, "strippane")
            press(page, "q")
            assert not shown(page, "mappane") and not shown(page, "logpane")
            assert asked == []
        poll(page, lambda: session.presenter.unseen == {"mappane", "logpane"})
        assert session.presenter.focused == "actions" and not session.presenter.whole
        assert SET.hide_log(tmp_path)


def test_nothing_sent_for_a_switch(chromium, tmp_path, monkeypatch):
    """Scenario "Nothing sent for a switch": the map maximised, back, and back in its place by the actions' key: the answers hold no pane, no cell of it."""
    with fight_page(chromium, tmp_path, monkeypatch, WAREHOUSE, "--motion", "off") as (page, session, got):
        press(page, "m")
        poll(page, lambda: session.presenter.focused == "map")
        settled(page, lambda: len(got))
        got.clear()
        press(page, "z")
        assert not shown(page, "turn") and shown(page, "mappane")
        poll(page, lambda: session.presenter.whole == "map")
        press(page, "z", "z", "a", "Control+i")
        poll(page, lambda: not session.presenter.whole)
        settled(page, lambda: len(got))
        assert got and all(m["type"] == "patch" for m in got)
        ops = [op for m in got for op in m["ops"]]
        assert not [op for op in ops if op["op"] in ("cells", "floor", "ground", "node") or "c" in op.get("f", {})], ops
        assert sum(len(json.dumps(m)) for m in got) < 4000  # noqa: PLR2004  a view is a hundred thousand


def test_a_pane_keeps_its_place(chromium, tmp_path, monkeypatch):
    """Scenario "A pane keeps its place": the log scrolled up 20 lines, the map made big and brought back: the log is
    where it was, and the map's window too."""
    with fight_page(chromium, tmp_path, monkeypatch, WAREHOUSE, "--motion", "off") as (page, session, _got):

        def write() -> None:
            for i in range(80):
                session.presenter.log_line(f"line {i}")
            session.changed()

        on_server(session, write)
        page.wait_for_function(f"!!{SCROLLER} && {SCROLLER}.textContent.includes('line 79')", timeout=15000)
        press(page, "Control+ArrowRight")
        at = page.evaluate(
            f"() => {{ const e = {SCROLLER};"
            " e.scrollTop -= 20 * parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--line'));"
            " return e.scrollTop; }"
        )
        frames(page)
        window = window_of(page)
        press(page, "m", "z")
        assert not shown(page, "logpane")
        press(page, "z")
        poll(page, lambda: not session.presenter.whole)
        assert page.evaluate(f"{SCROLLER}.scrollTop") == at > 0
        assert window_of(page)[1] == window[1] and window_of(page)[0][2:] == window[0][2:]


def test_while_the_ai_thinks(chromium, tmp_path, monkeypatch):
    """Scenarios "While the AI thinks", "Up a level at once" and "A switch with a server that doesn't answer": the map
    maximised, ctrl+`.` and `v` with a silent server: the map is big, the mezzanine shows and its title names it, and the
    3D view is on once its transition has played; `v`, ctrl+`,` and `z` back."""
    with (
        fight_page(chromium, tmp_path, monkeypatch, LOFT, "--motion", "off", places=("2,2", "3,2")) as (
            page,
            session,
            _got,
        ),
        pytest.MonkeyPatch.context() as mp,
    ):
        page.wait_for_function(f"{MAP}.dataset.level === '0'", timeout=15000)
        with silent(page, session, mp) as asked:
            press(page, "m", "z")
            assert not shown(page, "turn") and shown(page, "mappane")
            press(page, "Control+.")
            assert page.evaluate(f"{MAP}.dataset.level") == "1" and "the mezzanine" in title(page)
            press(page, "v")
            page.wait_for_function(
                f"{THREE} && !{THREE}.dataset.morph && ['gl', 'off', 'lost'].includes({THREE}.dataset.mode)",
                timeout=15000,
            )
            assert "3D view" in page.inner_text(".toast")
            press(page, "v")
            page.wait_for_function(f"!{THREE}", timeout=15000)
            press(page, "Control+,")
            assert page.evaluate(f"{MAP}.dataset.level") == "0" and "the bar floor" in title(page)
            press(page, "z")
            assert shown(page, "turn")
            assert asked == []
        assert not SET.map_3d(tmp_path)
        assert page.evaluate(f"{MAP}.dataset.level") == "0" and shown(page, "turn")  # the answers move nothing back


def test_during_a_turn(chromium, tmp_path, monkeypatch):
    """Scenario "During a turn": a walk plays; `l`, `q`: the log hides, the map takes its rows and every step of the
    walk is still painted."""
    places = ("20,12", "30,20")
    with fight_page(chromium, tmp_path, monkeypatch, WAREHOUSE, "--motion", "on", places=places) as (
        page,
        session,
        _got,
    ):
        fp = session.presenter
        m = fp.maps["map"]
        x, y = R.position(fp.actor)
        to = max(c for c in m.shade if c[1] == y)

        def walk() -> None:
            fp.dest = to
            fp.actions.rebuild_actions()

        on_server(session, walk)
        monkeypatch.setattr(MD, "MOVE_STEP", 0.5)
        rows = window_of(page)[0][3]
        page.evaluate("window.__fights.frames.length = 0")
        page.keyboard.press("x")
        page.wait_for_function("window.__fights.frames.length >= 1", timeout=15000)
        press(page, "l", "q", "Control+i")
        assert m.playing and not shown(page, "logpane") and window_of(page)[0][3] > rows
        poll(page, lambda: not m.playing)
        assert page.evaluate("window.__fights.frames.length") >= to[0] - x


def test_the_focus_doesnt_wait(chromium, tmp_path, monkeypatch):
    """Scenario "The focus doesn't wait": `d` then `f` with a slow server: the fighters' pane is lit at once, and in
    every frame while both answers come in."""
    with (
        fight_page(chromium, tmp_path, monkeypatch, WAREHOUSE, "--motion", "off") as (page, session, _got),
        pytest.MonkeyPatch.context() as mp,
    ):
        page.evaluate(
            "() => { window.__lit = []; const look = () => {"
            " window.__lit.push(getComputedStyle(document.querySelector('[data-id=side] > .bd')).borderTopColor);"
            " requestAnimationFrame(look); }; look(); }"
        )
        with silent(page, session, mp) as asked:
            press(page, "d")
            assert lit(page) == "detailbox"
            press(page, "f")
            assert lit(page) == "side"
        assert asked.count("focus") == 2  # noqa: PLR2004  d's and f's
        assert lit(page) == "side" and session.presenter.focused == "side"
        runs = [k for k, _ in itertools.groupby(page.evaluate("window.__lit"))]
        assert len(runs) == 2, runs  # noqa: PLR2004  unlit, then lit for good


def test_a_key_after_the_focus(chromium, tmp_path, monkeypatch):
    """Scenario "A key after the focus": `m` then Enter before any answer: the host takes Enter with the map focused;
    and a dialog it opened meanwhile keeps the focus against a page's older one."""
    with (
        fight_page(chromium, tmp_path, monkeypatch, WAREHOUSE, "--motion", "off") as (page, session, _got),
        pytest.MonkeyPatch.context() as mp,
    ):
        real, taken = session.key, []

        def key(name: str) -> None:
            taken.append((name, session.presenter.focused))
            real(name)

        mp.setattr(session, "key", key)
        with silent(page, session, mp):
            press(page, "m", "Enter")
            page.keyboard.press("?")
            press(page, "a")
        assert taken[0] == ("enter", "map")
        assert len(session.stack) > 1 and session.presenter.focused != "actions"
        page.keyboard.press("Escape")
        poll(page, lambda: len(session.stack) == 1)


def test_opened_as_remembered(chromium, tmp_path, monkeypatch):
    """Scenario "Remembered" (the settings kept by the host): the log hidden in one tab is hidden in the next one."""
    with fight_page(chromium, tmp_path, monkeypatch, WAREHOUSE, "--motion", "off") as (page, session, _got):
        press(page, "l", "q")
        poll(page, lambda: SET.hide_log(tmp_path))
        poll(page, lambda: "logpane" in session.presenter.unseen)
        page.reload()
        page.wait_for_function("window.__fights && window.__fights.firstPaint !== null", timeout=15000)
        frames(page)
        assert not shown(page, "logpane")
