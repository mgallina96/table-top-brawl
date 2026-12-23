"""The map's view in the browser (web-mapview, "The view is the browser's", "Cursor and hover answer at once"): the
gestures a player makes, with a server that doesn't answer.

Every test carries `web`. `silent()` holds the server's answers back and says afterwards what it was asked; the rules of
the window itself are tested in web/client/test/view.test.ts, the 3D view's in tests/test_web_map_3d.py.
"""

from __future__ import annotations

import contextlib

import pytest

from fights.engine import resolve as R
from fights.present.fight.screen import FightProgram
from fights.present.map import draw as MD
from fights.web import server as SV
from test_web_fight import cell_size, setup_of
from web_browser import cell_box, cell_on, frames, key_window, on_server, poll, serving, settled, silent, window_of
from web_tree import ops_of

pytestmark = pytest.mark.web

WAREHOUSE = str(R.MAPS_PATH / "warehouse.json")
APART = ("--place", "Aida Grassi=20,12", "--place", "Zoie Ross=30,20")  # room to walk, room to pan
CANVAS = "document.querySelector('canvas[data-map=map]')"
SUBTITLE = "document.querySelector('[data-id=mappane]').textContent"


@contextlib.contextmanager
def fight_page(chromium, tmp_path, *extra: str):
    """The fixture duo on the warehouse in a tab, the map focused: (the page, the session, its page errors)."""
    server = SV.Server(lambda: FightProgram(setup_of(tmp_path, "--map", WAREHOUSE, "--callouts", "off", *APART, *extra)))
    with serving(server.app()) as url:
        page = chromium.new_page(viewport={"width": 1600, "height": 900})
        errors: list[str] = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(url + "?cols=160&rows=45")
        page.wait_for_function("window.__fights && window.__fights.firstPaint !== null", timeout=15000)
        session = next(iter(server.sessions.by_id.values()))
        page.keyboard.press("m")
        poll(page, lambda: session.presenter.focused == "map")
        page.wait_for_function(f"{CANVAS}.dataset.cursor !== ''", timeout=15000)
        yield page, session, errors
        assert not errors


def cursor(page) -> tuple[int, int]:
    """The cell the browser draws the cursor on."""
    x, y = page.evaluate(f"{CANVAS}.dataset.cursor").split(",")
    return int(x), int(y)


def test_the_window_waits_for_nothing(chromium, tmp_path):
    """Scenarios "A pan with a server that doesn't answer", "Zoomed in", "Drag to pan" and "The wheel does nothing": with
    a silent server the warehouse pans, zooms and is dragged to the pixel on the next frames; asked nothing of it, and
    nothing moves back once it answers."""
    with (
        fight_page(chromium, tmp_path, "--motion", "off") as (page, session, _errors),
        pytest.MonkeyPatch.context() as mp,
    ):
        full, zoom = window_of(page)
        tall = page.evaluate(f"{CANVAS}.closest('.map-stage').getBoundingClientRect().height")
        with silent(page, session, mp) as asked:
            first = key_window(page, "Control+Equal")
            now = window_of(page)[1]
            assert (zoom, now) == (1.0, 1.25) and first[2] < full[2] and first[3] < full[3]
            assert key_window(page, "Control+ArrowLeft") == [first[0] - MD.PAN, *first[1:]]
            assert "zoom 125%" in page.evaluate(SUBTITLE)
            page.wait_for_function("!document.querySelector('.map-zoom')", timeout=5000)  # the glide over
            for _ in range(2):
                key_window(page, "Control+ArrowDown")
            before = window_of(page)[0]
            middle = (before[0] + before[2] // 2, before[1] + before[3] // 2)
            x, y = cell_on(page, middle)
            page.mouse.move(x, y)
            page.mouse.down(button="middle")
            page.mouse.move(x + 45, y + 32, steps=4)
            frames(page)
            box = page.locator(".map-clip").bounding_box()  # the window's first cell is at its corner
            cw, lh = cell_size(page)
            col0, row0, *_ = window_of(page)[0]
            # the cells slid with the mouse: the middle one's centre is under it still
            at = (box["x"] + (middle[0] - col0 + 0.5) * 2 * cw * now, box["y"] + (middle[1] - row0 + 0.5) * lh * now)
            assert at == pytest.approx((x + 45, y + 32), abs=1)
            page.mouse.up(button="middle")
            frames(page)
            after = window_of(page)[0]
            assert after[:2] == [before[0] - round(45 / (2 * cw * now)), before[1] - round(32 / (lh * now))]
            page.mouse.wheel(0, 300)
            page.keyboard.down("Shift")
            page.mouse.wheel(0, 300)
            page.keyboard.up("Shift")
            frames(page)
            assert window_of(page)[0] == after
        frames(page, 5)
        assert window_of(page) == (after, now)
        assert not [a for a in asked if a not in {"move", "leave"}], asked  # a hover's cell is the presenter's to name
        # "The same room at every zoom": every step, the fit too, in a box as tall
        for key in ["Control+0", "Control+0"] + ["Control+Minus"] * 4 + ["Control+Equal"] * 8:
            page.keyboard.press(key)
            frames(page, 1)
            assert page.evaluate(f"{CANVAS}.closest('.map-stage').getBoundingClientRect().height") == tall, key


def test_the_cursor_waits_for_nothing(chromium, tmp_path):
    """Scenarios "The cursor doesn't wait", "Enter picks what the user saw" and "One cell moved": three `right` and an
    Enter with a silent server: the cursor three shaded cells on at once; then the host picks that cell, and no patch
    holds a cell of the map for the steps."""
    with (
        fight_page(chromium, tmp_path, "--motion", "off") as (page, session, _errors),
        pytest.MonkeyPatch.context() as mp,
    ):
        fp = session.presenter
        x, y = cursor(page)
        shade = set(fp.maps["map"].shade)
        east = sorted(c for c in shade if c[1] == y and c[0] > x)[:3]
        assert len(east) == 3  # noqa: PLR2004  room to walk
        patches: list = []
        with silent(page, session, mp) as asked:
            for _ in east:
                page.keyboard.press("ArrowRight")
            frames(page)
            assert cursor(page) == east[-1] and fp.dest is None
            handle = session.handle
            mp.setattr(session, "handle", lambda msg: patches.append((msg, handle(msg))) or patches[-1][1])
            page.keyboard.press("Enter")
        poll(page, lambda: fp.dest is not None)
        assert fp.dest == east[-1] and asked.count("cursor") <= len(east)
        assert "cursor" in asked[: asked.index("key")]  # told before the key that picks it
        # one more step, the server answering: its cell named by the pane, none of the map's sent
        page.keyboard.press("ArrowLeft")
        poll(page, lambda: any(m.get("action") == "cursor" for m, _ in patches))
        told = next(patch for m, patch in patches if m.get("action") == "cursor")
        assert not any(op["op"] in {"cells", "floor"} for op in ops_of(told, "map"))
        page.wait_for_function(f"{SUBTITLE}.includes('go to {R.fmt_cell(cursor(page))}')", timeout=15000)


def test_a_key_before_the_focus(chromium, tmp_path):
    """Scenario "A key before the focus": Esc's focus elsewhere, then `m` and `right` before the answer to `m`: the map
    has the focus and its cursor is one shaded cell further right."""
    with (
        fight_page(chromium, tmp_path, "--motion", "off") as (page, session, _errors),
        pytest.MonkeyPatch.context() as mp,
    ):
        fp = session.presenter
        x, y = cursor(page)
        want = min(c for c in fp.maps["map"].shade if c[1] == y and c[0] > x)
        page.keyboard.press("l")
        poll(page, lambda: fp.focused == "log")
        page.wait_for_function(f"{CANVAS}.dataset.cursor === ''", timeout=15000)
        with silent(page, session, mp):
            page.keyboard.press("m")
            page.keyboard.press("ArrowRight")
        page.wait_for_function(f"{CANVAS}.dataset.cursor === '{want[0]},{want[1]}'", timeout=15000)
        poll(page, lambda: fp.maps["map"].cursor == want)
        assert fp.focused == "map"


def test_a_late_tooltip(chromium, tmp_path):
    """Scenario "A late tooltip": the mouse on a cell, then on the next before the first one's words are in: the outline
    follows at once, and the words shown are never the first cell's."""
    with (
        fight_page(chromium, tmp_path, "--motion", "off") as (page, session, _errors),
        pytest.MonkeyPatch.context() as mp,
    ):
        fp = session.presenter
        actor = tuple(R.position(fp.actor))
        near = (actor[0], actor[1] + 1)
        page.evaluate(
            """() => { window.tips = new Set(); const look = () => {
              for (const t of document.querySelectorAll('.tooltip')) window.tips.add(t.textContent);
              requestAnimationFrame(look); }; look(); }"""
        )
        with silent(page, session, mp):
            page.mouse.move(*cell_on(page, actor))
            frames(page)
            assert page.evaluate(f"{CANVAS}.dataset.hover") == "{},{}".format(*actor)
            page.mouse.move(*cell_on(page, near))
            frames(page)
            assert page.evaluate(f"{CANVAS}.dataset.hover") == "{},{}".format(*near)
        words = fp.board.describe_cell(near)
        page.wait_for_function("window.tips.size > 0", timeout=15000)
        settled(page, lambda: page.evaluate("window.tips.size"))
        assert page.evaluate("[...window.tips]") == [words]
        assert fp.actor["name"] not in words


def test_a_hover_draws_nothing_again(chromium, tmp_path):
    """Scenario "The words draw nothing": the words for the hovered cell arrive: the map's canvas isn't drawn again."""
    with fight_page(chromium, tmp_path, "--motion", "off") as (page, session, _errors):
        fp = session.presenter
        near = (R.position(fp.actor)[0], R.position(fp.actor)[1] + 1)
        settled(page, lambda: page.evaluate(f"{CANVAS}.toDataURL().length"))
        page.evaluate(
            """() => { window.drawn = 0; const C = CanvasRenderingContext2D.prototype;
              for (const k of ['drawImage', 'fillRect', 'clearRect', 'fillText']) { const f = C[k];
                C[k] = function (...a) { if (this.canvas.dataset?.map === 'map') window.drawn++; return f.apply(this, a); }; } }"""
        )
        page.mouse.move(*cell_on(page, near))
        page.wait_for_selector(".tooltip", timeout=15000)
        assert page.inner_text(".tooltip") == fp.board.describe_cell(near)
        assert page.evaluate("window.drawn") == 0


def test_a_pan_during_a_turn(chromium, tmp_path, monkeypatch):
    """Scenarios "A pan during a turn" and "Looking around": a turn's walk plays; `shift+right` moves the window and
    the walk plays on to its last frame."""
    with fight_page(chromium, tmp_path, "--motion", "on") as (page, session, _errors):
        fp = session.presenter
        m = fp.maps["map"]
        x, y = R.position(fp.actor)
        to = max(c for c in m.shade if c[1] == y)

        def walk() -> None:
            fp.dest = to
            fp.actions.rebuild_actions()

        on_server(session, walk)
        monkeypatch.setattr(MD, "MOVE_STEP", 0.5)
        steps = to[0] - x
        assert steps >= 2  # noqa: PLR2004  a walk of a second at least
        page.evaluate("window.__fights.frames.length = 0")
        page.keyboard.press("x")
        page.wait_for_function("window.__fights.frames.length >= 1", timeout=15000)
        first = window_of(page)[0]
        panned = key_window(page, "Control+ArrowDown")
        assert panned[1] == first[1] + MD.PAN
        assert m.playing  # not settled by the key
        poll(page, lambda: not m.playing)
        played = page.evaluate("window.__fights.frames.length")
        assert played >= steps, played  # every step painted


def test_the_canvas_in_the_pane(chromium, tmp_path):
    """Scenario "The canvas in the pane": the map's canvas is in the map's pane, as big as the window's cells, a window
    onto the warehouse's 50 rows."""
    with fight_page(chromium, tmp_path) as (page, session, _errors):
        assert page.evaluate(f"!!{CANVAS}.closest('[data-id=mappane]')")
        (_, _, cols, rows), zoom = window_of(page)
        box = page.locator("canvas[data-map=map]").bounding_box()
        cw, lh = cell_size(page)
        assert (box["width"], box["height"]) == pytest.approx((cols * 2 * cw * zoom, rows * lh * zoom), abs=1)
        assert rows < 50 and session.presenter.grid["h"] == 50  # noqa: PLR2004  the warehouse's rows


def test_the_cursor_on_the_actor(chromium, tmp_path):
    """The cursor on the fighter whose turn it is leaves their reversed label in their side's colour: the cursor's
    colour is only the letters' (it took the label's background, and every actor looked blue)."""
    pixel = """([id, x, y]) => {
      const c = document.querySelector(`canvas[data-map=${id}]`), r = c.getBoundingClientRect(), k = c.width / r.width;
      return Array.from(c.getContext('2d').getImageData(Math.floor(x * k), Math.floor(y * k), 1, 1).data).slice(0, 3); }"""
    with fight_page(chromium, tmp_path, "--motion", "off") as (page, session, _errors):
        actor = tuple(R.position(session.presenter.actor))
        assert cursor(page) == actor
        x, y, _, _ = cell_box(page, actor)
        corner = ["map", x + 1, y + 1]
        with_cursor = page.evaluate(pixel, corner)
        page.keyboard.press("ArrowRight")
        page.wait_for_function(f"{CANVAS}.dataset.cursor !== '{actor[0]},{actor[1]}'", timeout=15000)
        frames(page)
        assert page.evaluate(pixel, corner) == with_cursor
        x, y, _, _ = cell_box(page, cursor(page))
        assert page.evaluate(pixel, ["map", x + 1, y + 1]) != with_cursor  # the cursor's own cell
