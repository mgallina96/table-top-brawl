"""The grab mode of the 3D map in Chromium (map-3d-drag): a body dragged with the mouse through turns, the tactical view
and a reload, with nothing about it sent. How it moves and is drawn is Vitest's (`web/client/test/drag*.test.ts`,
`scene.test.ts`); here are the page's keys, its mouse and what the host gets.

Every test waits on the 3D canvas's `dragged` hook: `id:x,y,z,held|moving|rest,front|back` of each body the hand
moved.
"""

from __future__ import annotations

import copy

import pytest

from fights.engine import dice as D
from fights.web import host as H
from test_portraits import portrait_sheet
from test_web_map_3d import (
    CANVAS,
    MODE,
    gore_on,
    hook,
    on_card,
    opened,
    project,
    room,
    scene,
    sent_presses,
    steady,
    three_d,
    with_marks,
)
from web_browser import frames, on_server, poll

BODY = "zoie_ross"
DIED = (6, 5)
HOW = f"(({CANVAS}?.dataset.dragged || '').split(',')[3] || '')"
WORDS = "document.body.innerText"
FLAT = "document.querySelector('canvas[data-map=map]')"
BORDERED = f"/(^| )grab *$/m.test({WORDS})"  # the map's border says it (an action's name begins with it)
IN_3D = f"{MODE} === 'gl' && Number({CANVAS}.dataset.renders) > 0 && !{CANVAS}.dataset.morph"
IN_FLAT = f"!{CANVAS} && {FLAT}.dataset.paused === '0'"


def killed(fp, *, alive: dict | None = None) -> dict:
    """Zoie dead on her cell, her fall over (or as `alive` has her, again); what she was."""
    was = dict(fp.session.state.fighters[BODY])
    dead = copy.deepcopy(was)
    dead.update(hp=-dead["max_hp"], position=None, died_at=DIED)
    dead["fell"] = {"side": 1, "force": "normal", "push": [1, 0], "stood": True, "room": [3, 3, 3, 3]}
    fp.session.state = fp.session.state.with_status(BODY, alive or dead)
    fp.board.refresh_map()
    return was


def fight(tmp_path, monkeypatch) -> H.Session:
    """Aida and Marie-Claire a cell apart, and Zoie, whose portrait has parts, dead in the middle of an open room."""
    s = room(
        tmp_path,
        ("Aida Grassi", (2, 2)),
        ("Marie-Claire Girardot", (3, 2)),
        (portrait_sheet(tmp_path, BODY, "jointed"), DIED),
    )
    killed(s.presenter)
    return three_d(s, tmp_path, monkeypatch)


def at_rest(page) -> None:
    page.wait_for_function(f"({CANVAS}?.dataset.falls || '') === '{BODY},rest'", timeout=15000)


def on_the_body(page, near: tuple[float, float] = (DIED[0] + 0.5, DIED[1] + 0.5)) -> list[float]:
    """The mouse moved to a place of the body, found by the pointer's shape: where it is on the page."""
    steps = [(dx / 8, dz / 8) for dx in range(-12, 13) for dz in range(-8, 9)]
    for dx, dz in sorted(steps, key=lambda d: d[0] ** 2 + d[1] ** 2):
        spot = project(page, (near[0] + dx, 0, near[1] + dz))
        page.mouse.move(*spot)
        if page.evaluate(f"{CANVAS}.style.cursor") == "grab":
            return spot
    raise AssertionError("no place of the body can be taken")


def dragged(page) -> tuple[float, float, float]:
    """The middle of the body the hand moved."""
    (entry,) = hook(page, "dragged")
    x, y, z, _how, _side = entry.split(":")[1].split(",")
    return float(x), float(y), float(z)


def carried(page, x: float, z: float) -> None:
    """The body taken and dragged until its middle is within a cell and a half of a place; still held."""
    on_the_body(page)
    page.mouse.down()
    page.wait_for_function(f"{HOW} === 'held'", timeout=15000)
    page.mouse.move(*project(page, (x, 0, z)), steps=4)
    page.wait_for_function(
        f"(() => {{ const [a, , b] = {CANVAS}.dataset.dragged.split(':')[1].split(',').map(Number);"
        f" return Math.hypot(a - {x}, b - {z}) < 1.5; }})()",
        timeout=15000,
    )


def let_go(page) -> None:
    page.mouse.up()
    page.wait_for_function(f"{HOW} === 'rest'", timeout=15000)


@pytest.mark.web
def test_a_body_dragged_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenarios "Grab from any panel", "On and off", "A click in the grab mode", "A turn meanwhile", "Clicked where it
    lies now", "Through the tactical view" and "Loaded again".
    """
    s = fight(tmp_path, monkeypatch)
    with opened(chromium, s) as (page, srv, errors):
        scene(page)
        at_rest(page)
        steady(page)
        fp = srv.presenter
        sent = sent_presses(srv, monkeypatch)
        page.keyboard.press("l")
        poll(page, lambda: fp.focused == "log")
        page.keyboard.press("g")
        page.wait_for_function(f"{WORDS}.includes('Grab: drag a body, Shift lifts it')", timeout=15000)
        page.wait_for_function(BORDERED, timeout=15000)  # on the map's border
        assert fp.focused == "log"
        # a living fighter's card, then the bare floor: nothing is sent
        for point in (on_card(2.5, 0, 2.5), (10.5, 0, 8.5)):
            page.mouse.click(*project(page, point))
        assert not hook(page, "dragged")

        carried(page, 9.5, 6.5)
        assert page.evaluate(f"{CANVAS}.style.cursor") == "grabbing"
        # a jab is played while it is held: seen, and the body still in the hand
        page.evaluate(f"""() => {{ const c = {CANVAS}; window.__places = new Set();
            const look = () => {{ window.__places.add(c.dataset.places); requestAnimationFrame(look); }}; look(); }}""")
        turn = fp.session.state.turns

        def jab() -> None:
            fp.dice = D.Scripted({"attack": 10, "defense": 1}, otherwise=5, spare=True)
            fp.action_id = "jab"
            fp.actions.rebuild_actions()

        on_server(srv, jab)
        page.keyboard.press("x")
        poll(page, lambda: fp.session.state.turns != turn)
        page.wait_for_function("window.__places.size > 3", timeout=15000)  # the cards move
        poll(page, lambda: not fp.maps["map"].playing)
        frames(page, 2)
        assert page.evaluate(HOW) == "held"
        let_go(page)
        assert sent == []

        x, y, z = dragged(page)
        assert x > DIED[0] + 1.5
        page.keyboard.press("g")
        page.wait_for_function(f"!{BORDERED}", timeout=15000)
        page.mouse.click(*project(page, (x, y, z)))
        poll(page, lambda: len(sent) == 2)  # noqa: PLR2004
        assert [(x, y) for _, x, y in sent] == [DIED, DIED]

        there = hook(page, "dragged")
        page.keyboard.press("m")
        page.keyboard.press("v")
        page.wait_for_function(IN_FLAT, timeout=15000)
        page.keyboard.press("v")
        page.wait_for_function(IN_3D, timeout=15000)
        assert hook(page, "dragged") == there

        page.reload()
        at_rest(page)
        assert not hook(page, "dragged")
        assert not errors


@pytest.mark.web
def test_let_go_with_the_view_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenarios "A switch of view", "In the tactical view", "Lifted and lowered" (with Shift) and "Undone"."""
    s = fight(tmp_path, monkeypatch)
    with opened(chromium, s) as (page, srv, errors):
        scene(page)
        at_rest(page)
        fp = srv.presenter
        page.keyboard.press("m")
        page.keyboard.press("g")
        carried(page, 8.5, 5.5)
        page.keyboard.down("Shift")
        page.wait_for_function(f"Number({CANVAS}.dataset.dragged.split(',')[1]) > 1", timeout=15000)
        page.keyboard.up("Shift")
        page.wait_for_function(f"Number({CANVAS}.dataset.dragged.split(',')[1]) < 0.3", timeout=15000)
        assert page.evaluate(HOW) == "held"
        page.keyboard.press("v")
        page.wait_for_function(f"!{BORDERED}", timeout=15000)
        page.wait_for_function(IN_FLAT, timeout=15000)
        page.mouse.up()
        page.keyboard.press("g")
        page.wait_for_function(f"{WORDS}.includes('Grab works in the 3D view')", timeout=15000)
        page.keyboard.press("v")
        page.wait_for_function(IN_3D, timeout=15000)
        page.wait_for_function(f"{HOW} === 'rest'", timeout=15000)
        assert page.evaluate(f"!{BORDERED}")
        assert dragged(page)[0] > DIED[0] + 1

        # the turn that killed her undone, then played again (F8, no command: its answer brings the page what changed)
        now = dict(fp.session.state.fighters[BODY])
        standing = {**now, "hp": now["max_hp"], "position": list(DIED)}
        standing = {k: v for k, v in standing.items() if k not in {"died_at", "fell"}}
        on_server(srv, lambda: killed(fp, alive=standing))
        page.keyboard.press("F8")
        page.wait_for_function(f"({CANVAS}.dataset.falls || '') === ''", timeout=15000)
        assert not hook(page, "dragged")
        on_server(srv, lambda: killed(fp))
        page.keyboard.press("F8")
        at_rest(page)
        assert not hook(page, "dragged")
        assert not errors


SIDE = f"(({CANVAS}?.dataset.dragged || '').split(',')[4] || '')"


@pytest.mark.web
def test_a_body_turned_over_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenarios "Two uses of a letter" and "Turned over in the air": lifted, turned with f, let go on its face."""
    s = room(tmp_path, ("Aida Grassi", (2, 2)), (portrait_sheet(tmp_path, BODY, "backed"), DIED))
    killed(s.presenter)
    with opened(chromium, three_d(s, tmp_path, monkeypatch)) as (page, srv, errors):
        scene(page)
        at_rest(page)
        fp = srv.presenter
        page.keyboard.press("l")
        poll(page, lambda: fp.focused == "log")
        page.keyboard.press("g")
        carried(page, 8.5, 5.5)
        page.keyboard.down("Shift")
        page.wait_for_function(f"Number({CANVAS}.dataset.dragged.split(',')[1]) > 1", timeout=15000)
        assert page.evaluate(SIDE) == "front"
        page.keyboard.press("f")
        page.wait_for_function(f"{SIDE} === 'back'", timeout=15000)
        assert fp.focused == "log"
        page.mouse.up()
        page.keyboard.up("Shift")
        page.wait_for_function(f"{HOW} === 'rest'", timeout=15000)
        assert page.evaluate(SIDE) == "back"

        page.keyboard.press("f")  # nothing in the hand: the panel's
        poll(page, lambda: fp.focused == "side")
        frames(page, 2)
        assert page.evaluate(SIDE) == "back"
        assert not errors


def smears(page) -> tuple[int, ...]:
    """The `smears` hook: how many cells of the floor, of the tops and of the sides hold some (none said: none)."""
    return tuple(int(v) for v in page.evaluate(f"{CANVAS}.dataset.smears || '0,0,0'").split(","))


@pytest.mark.web
def test_a_body_out_of_its_pool_in_chromium(chromium, tmp_path, monkeypatch):
    """map-3d-smears, Scenarios "Out of its own pool", "No jump" and "Undone": the trail and the wiped pool on the page."""
    gore_on(monkeypatch)
    s = fight(tmp_path, monkeypatch)
    x, y = DIED
    pools = [{"at": (x + dx, y), "kind": "pool", "seed": 5 + dx} for dx in (0, 1)]
    with_marks(s.presenter, *pools)
    # how many of the flat map's pixels are bloody
    reds = f"""() => {{ const c = {FLAT}; const g = c.getContext('2d'); const [w, h] = [c.width, c.height];
        const d = g.getImageData(0, 0, w, h).data; let n = 0;
        for (let i = 0; i < d.length; i += 4) if (d[i] - (d[i + 1] + d[i + 2]) / 2 > 8) n++;
        return n; }}"""
    with opened(chromium, s) as (page, srv, errors):
        scene(page)
        at_rest(page)
        page.keyboard.press("m")
        page.keyboard.press("v")
        page.wait_for_function(IN_FLAT, timeout=15000)
        frames(page, 2)
        before = page.evaluate(reds)
        page.keyboard.press("v")
        page.wait_for_function(IN_3D, timeout=15000)
        assert smears(page) == (0, 0, 0)
        page.keyboard.press("g")
        carried(page, 11.5, 5.5)
        let_go(page)
        page.wait_for_function(f"Number(({CANVAS}.dataset.smears || '0').split(',')[0]) > 2", timeout=15000)
        assert int(page.evaluate(f"{CANVAS}.dataset.wiped")) > 0
        there = smears(page)

        page.keyboard.press("v")
        page.wait_for_function(IN_FLAT, timeout=15000)
        page.wait_for_function(f"({reds})() !== {before}", timeout=15000)
        page.keyboard.press("v")
        page.wait_for_function(IN_3D, timeout=15000)
        page.wait_for_function(f"{CANVAS}.dataset.smears === '{",".join(map(str, there))}'", timeout=15000)

        # her death undone: the page as if nothing had been dragged, in both views
        fp = srv.presenter
        now = dict(fp.session.state.fighters[BODY])
        standing = {k: v for k, v in now.items() if k not in {"died_at", "fell"}}
        on_server(srv, lambda: killed(fp, alive={**standing, "hp": now["max_hp"], "position": None}))
        page.keyboard.press("F8")
        page.wait_for_function(f"{CANVAS}.dataset.smears === '0,0,0' && {CANVAS}.dataset.wiped === '0'", timeout=15000)
        on_server(srv, lambda: killed(fp))  # her label on her cell again, as before
        page.keyboard.press("F8")
        at_rest(page)
        page.keyboard.press("v")
        page.wait_for_function(IN_FLAT, timeout=15000)
        page.wait_for_function(f"({reds})() === {before}", timeout=15000)
        assert not errors
