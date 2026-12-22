"""The fight in the browser (web-fight): `fight` with a fight, the fight presenter on the web host and in the
harness, the AI's worker and the delay through the context, copying, and what isn't in the web version yet.

The web host's `Session` is driven as the client drives it (its messages); the server isn't started: `serve` is
replaced by a function that keeps the program factory `fight` would serve.
"""

from __future__ import annotations

import subprocess
import sys

import pytest

from fights.present.fight import text as PF_TEXT
from fights import fight as F
from fights.engine import resolve as R
from fights.present import events as EV
from fights.present import kit as K
from fights.present.fight import setup as FS
from fights.present.fight.screen import FightPresenter, FightProgram
from fights.web import host as WH
from fights.web.tree import walk
from fights.web import server as WEB
from present import Harness
from web_browser import poll

SIZE = (160, 45)
ALLEY = str(R.MAPS_PATH / "alley.json")


@pytest.fixture
def served(monkeypatch):
    """What `fight` serves: the program factories handed to WEB.serve()."""
    made = []
    monkeypatch.setattr(WEB, "serve", lambda make, **kw: made.append(make) or 0)
    return made


def web_main(monkeypatch, tmp_path, *argv: str) -> int:
    """`fight <argv>` with its logs in tmp_path."""
    monkeypatch.setattr(sys, "argv", ["fight", "--no-browser", "--logs", str(tmp_path / "logs"), *argv])
    return F.main()


def setup_of(tmp_path, *extra: str) -> FS.FightSetup:
    """The fixture duo on the Night Alley side by side (seed 3), from a command line, as `fight` reads it."""
    p = F.parser()
    args = p.parse_args(
        [
            "Aida Grassi",
            "Zoie Ross",
            "--map",
            ALLEY,
            "--place",
            "Zoie Ross=2,5",
            "--place",
            "Aida Grassi=3,5",
            "--logs",
            str(tmp_path / "logs"),
            "--seed",
            "3",
            *extra,
        ]
    )
    F.apply_setting(p, args)
    F._apply_paths(p, args)
    return FS.fight_setup(p, args)


def key(session: WH.Session, *names: str) -> None:
    """Keys as the client sends them."""
    for name in names:
        session.handle({"type": "key", "key": name})


def test_two_sheets_in_a_tab(monkeypatch, tmp_path, served):
    """web-fight, "Two sheets in a tab": the fight screen first, both in the roster, the map, the list focused."""
    assert (
        web_main(
            monkeypatch, tmp_path, "Aida Grassi", "Zoie Ross", "--map", "Night Alley", "--auto-place", "--seed", "3"
        )
        == 0
    )
    session = WH.Session(served[0](), SIZE)
    fp = session.presenter
    assert isinstance(fp, FightPresenter)
    assert {c.name for c in fp.parts["status"].cards} == {"Aida Grassi", "Zoie Ross"}
    assert fp.parts["map"].border_title.startswith("Night Alley")
    assert fp.focused == "actions"
    shown = {n["id"] for n in walk(session.view_message()["screens"][-1]["root"])}
    assert {"actions", "mappane", "logpane", "side"} <= shown, shown


def test_a_scenarios_slots_first(monkeypatch, tmp_path, served):
    """web-fight, "A scenario's slots first": the slot screen of Dogs in the Alley, its two slots; filled, the fight."""
    from fights.present.scenario import Slots

    assert web_main(monkeypatch, tmp_path, "--scenario", "Dogs in the Alley") == 0
    session = WH.Session(served[0](), SIZE)
    slots = session.presenter
    assert isinstance(slots, Slots) and slots.sub_title() == "Dogs in the Alley: fill the slots"
    assert [s["label"] for s in slots.sc["slots"]] == ["First in", "Second in"]
    for i, name in enumerate(("Aida Grassi", "Zoie Ross")):  # each slot's choice reports its pick
        slots.handle(EV.Changed(f"slot{i}", next(p for n, p in slots.options if n == name)))
    key(session, "enter")
    fight = session.presenter
    assert isinstance(fight, FightPresenter) and fight.scenario_name == "Dogs in the Alley"
    assert {"Aida Grassi", "Zoie Ross"} <= {c["name"] for c in fight.chars}
    key(session, "ctrl+q")
    assert session.exited


def test_no_palette(tmp_path):
    """web-app, "No palette": ctrl+p on the fight screen opens nothing and changes nothing, the footer draws no
    palette key, and no binding of any presenter (nor the host's own keys) names ctrl+p."""
    import pkgutil

    import fights.present
    from fights.present import keys as KY
    from fights.present.fight import keys as FK
    from fights.present.presenter import Presenter
    from fights.web import tree as TR

    session = WH.Session(FightProgram(setup_of(tmp_path)), SIZE)
    fp = session.presenter
    before = (fp.session.state, list(fp.parts["log"].buffer.plain), fp.actor["name"])
    key(session, "ctrl+p")
    assert session.presenter is fp and not session.exited
    assert (fp.session.state, list(fp.parts["log"].buffer.plain), fp.actor["name"]) == before
    nodes = list(walk(session.view_message()["screens"][-1]["root"]))
    assert any("keys" in n for n in nodes) and all("palette" not in n for n in nodes)  # the footer, no palette
    for m in pkgutil.walk_packages(fights.present.__path__, "fights.present."):
        __import__(m.name)
    classes, todo = [], [Presenter]
    while todo:
        c = todo.pop()
        classes.append(c)
        todo.extend(c.__subclasses__())
    bindings = [b for c in classes for b in getattr(c, "BINDINGS", ())]
    bindings += [b for _, g in FK.KEY_GROUPS for b in g] + list(TR.APP_KEYS)
    assert all(isinstance(b, KY.Binding) for b in bindings)
    assert not [b for b in bindings if "ctrl+p" in b.keys], "a binding names ctrl+p"


def test_a_fight_is_here(tmp_path):
    """web-fight, "A fight is here": a jab in a web session, the log's lines and the next fighter up."""
    session = WH.Session(FightProgram(setup_of(tmp_path)), SIZE)
    fp = session.presenter
    fp.action_id = "jab"
    fp.actions.rebuild_actions()
    key(session, "x")
    assert any(line.startswith("[ACT] Zoie Ross tries: jab on Aida Grassi") for line in fp.parts["log"].buffer.plain)
    fp.maps["map"].on_timer("motion")  # the motion's timer, which the session's loop would run
    fp.drain_maps()
    assert fp.actor["name"] == "Aida Grassi" and fp.turn_no == 2


def test_a_turn_in_a_fresh_interpreter(tmp_path):
    """web-fight, "A turn in a fresh interpreter": a jab with `x` on the web host, and no textual module loaded."""
    code = f"""
import sys
from fights.engine import resolve as R
from fights.present.fight import setup as FS
from fights.present.fight.screen import FightProgram
from fights.web import host as WH
from fights.web.tree import walk
import argparse
args = argparse.Namespace(files=[], creature=[], resume=None, map={ALLEY!r}, maps=None, place=["Zoie Ross=2,5",
    "Aida Grassi=3,5"], zone=[], auto_place=False, logs={str(tmp_path / "logs")!r}, no_log=False, side=[],
    lethality=[], attitude=[], auto=[], env="", seed=3, delay=None, tiles=None, motion="off", callouts="off",
    reset=False, fighters=R.FIGHTERS_PATH, common=None, common_creatures=None)
import fights.engine.filenames as FN
args.files = [FN.lookup(n, R.FIGHTERS_PATH) for n in ("Aida Grassi", "Zoie Ross")]
session = WH.Session(FightProgram(FS.fight_setup(argparse.ArgumentParser(), args)), (160, 45))
fp = session.presenter
fp.action_id = "jab"
fp.actions.rebuild_actions()
session.handle({{"type": "key", "key": "x"}})
print(next(line for line in fp.parts["log"].buffer.plain if line.startswith("[ACT]")))
print(sorted(m for m in sys.modules if m == "textual" or m.startswith("textual.")))
"""
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=False)
    assert out.returncode == 0, out.stderr
    last, mods = out.stdout.strip().splitlines()[-2:]
    assert last.startswith("[ACT] Zoie Ross tries: jab on Aida Grassi")
    assert mods == "[]"


def test_a_turn_plays_on_the_client(tmp_path):
    """web-mapview, "A played turn on the fight screen": a played turn's motion goes to the client as one `play` of
    the fight's map with the map's motion number, and the map node carries no motion of its own (a `set` on it would
    end the frames)."""
    session = WH.Session(FightProgram(setup_of(tmp_path, "--callouts", "off")), SIZE)
    session.view_message()
    fp = session.presenter
    fp.action_id = "back_off"
    fp.actions.rebuild_actions()
    patch = session.handle({"type": "key", "key": "x"})
    plays = [p for p in session.take_plays() if p["type"] == "play"]  # (the roster's `scroll` to the next actor too)
    assert [(p["type"], p["id"]) for p in plays] == [("play", "map")]
    assert len(plays[0]["frames"]) > 1
    assert plays[0]["motion"] == fp.maps["map"].motion >= 1 and "speed" not in plays[0]  # speed 1: no `speed`
    assert all("motion" not in op.get("f", {}) for op in patch["ops"] if op["id"] == "map")
    assert not any(op["op"] == "cells" and op["id"] == "map" for op in patch["ops"])


def test_a_played_turn_at_motion_speed_two(tmp_path):
    """fight-screen "Motion speed" in the browser: `}` steps it, and the next turn's `play` carries frames made at
    that speed, and the speed (the client scales the effects' own durations by it)."""
    from fights.present.map import draw as MD

    session = WH.Session(FightProgram(setup_of(tmp_path, "--callouts", "off", "--motion-speed", "1.5")), SIZE)
    session.view_message()
    fp = session.presenter
    session.handle({"type": "key", "key": "right_curly_bracket"})
    assert fp.motion_speed == 2
    fp.action_id = "back_off"
    fp.actions.rebuild_actions()
    session.handle({"type": "key", "key": "x"})
    ((play,),) = [[p for p in session.take_plays() if p["type"] == "play"]]
    assert play["speed"] == 2
    assert {f["ms"] for f in play["frames"]} >= {round(MD.MOVE_STEP * 1000 / 2)}


def test_the_rosters_flash_plays_with_the_maps(tmp_path):
    """A hit on the web: the `play` frames carry the roster's text where the target's flash changes it, in the frames
    that flash their cell (painted together); the patch with it sends no roster text of its own (none ahead of them)."""
    from conftest import ScriptedDice
    from fights.present.map import draw as MD

    session = WH.Session(FightProgram(setup_of(tmp_path, "--callouts", "off")), SIZE)
    session.view_message()
    fp = session.presenter
    fp.action_id = "jab"
    fp.actions.rebuild_actions()
    fp.dice = ScriptedDice({"attack": 9, "defense": 1, "damage": 2})
    patch = session.handle({"type": "key", "key": "x"})
    ((play,),) = [[p for p in session.take_plays() if p["type"] == "play"]]
    anim = fp.parts["map"].anim
    lit = [i for i, f in enumerate(anim) if MD.fighter_flash(f, fp.motion_target)]
    assert lit and len(play["frames"]) == len(anim)
    sets = [i for i, f in enumerate(play["frames"]) if any(op["id"] == "status" for op in f.get("ops", ()))]
    assert set(lit) <= set(sets)  # each frame of the flash, with the map's
    assert not any(op["id"] == "status" and "cards" in op.get("f", {}) for op in patch["ops"])


def test_a_workers_post_mid_motion(tmp_path):
    """web-mapview, "A worker's post mid-motion": the AI turn stream posts while a hit plays; its patch neither ends
    the client's frames (a `cells` op) nor paints the roster's end early; the motion's end brings them."""
    from conftest import ScriptedDice

    session = WH.Session(FightProgram(setup_of(tmp_path, "--callouts", "off")), SIZE)
    session.view_message()
    fp = session.presenter
    fp.action_id = "jab"
    fp.actions.rebuild_actions()
    fp.dice = ScriptedDice({"attack": 9, "defense": 1, "damage": 2})
    session.handle({"type": "key", "key": "x"})
    assert [p for p in session.take_plays() if p["type"] == "play"]
    assert fp.maps["map"].playing
    fp.handle(EV.WorkerProgress("stream", None))  # a post of a stale stream: ignored, but the screen is drawn again
    mid = session.frame()
    assert not any(
        op["id"] in ("map", "status") and (op["op"] == "cells" or "cards" in op.get("f", {})) for op in mid["ops"]
    )
    fp.maps["map"].on_timer("motion")
    end = session.frame()
    assert any(op["op"] == "cells" and op["id"] == "map" for op in end["ops"])


def test_ctrl_plus_zooms_the_map(tmp_path):
    """web-mapview, "Zoomed in": ctrl+plus on the fight zooms the map in a step (fewer, bigger cells: the window
    fitted to the pane at that zoom, the map's box no taller than before), the client told the zoom, its subtitle says
    it; ctrl+minus twice is back past 100% to 75%."""
    from fights.present import kit as K
    from fights.present.map.state import ZOOMS

    session = WH.Session(FightProgram(setup_of(tmp_path, "--map", str(R.MAPS_PATH / "warehouse.json"))), SIZE)
    session.set_layers(on=True)
    session.view_message()
    fp = session.presenter
    m = fp.parts["map"]
    cols, rows = m.frame
    height = K.find(fp.view(), "map").style["height"]
    patch = session.handle({"type": "key", "key": "ctrl+plus"})
    z = ZOOMS[ZOOMS.index(1.0) + 1]
    assert m.zoom == z and m.frame == (int(cols / z), int(rows / z))
    assert int(K.find(fp.view(), "map").style["height"]) <= int(height)
    assert any(op["id"] == "map" and op.get("f", {}).get("zoom") == z for op in patch["ops"] if op["op"] == "set")
    assert m.border_subtitle.startswith(f"zoom {round(z * 100)}%")
    for _ in range(2):
        session.handle({"type": "key", "key": "ctrl+minus"})
    assert m.zoom == ZOOMS[ZOOMS.index(1.0) - 1] and m.frame[0] > cols


def test_the_zoom_keys_in_the_terminal(tmp_path):
    """web-mapview, "Zoom keys without a scaling client": ctrl+plus without `layers` leaves the zoom at 100%."""
    session = WH.Session(FightProgram(setup_of(tmp_path, "--map", str(R.MAPS_PATH / "warehouse.json"))), SIZE)
    session.view_message()
    session.handle({"type": "key", "key": "ctrl+plus"})
    assert session.presenter.parts["map"].zoom == 1.0


def test_a_middle_drag_pans_the_map(tmp_path):
    """web-mapview, "Drag to pan": a `pan` map action moves the window by its cells (clamped), following off; no
    press, click or hover comes of it."""
    session = WH.Session(FightProgram(setup_of(tmp_path, "--map", str(R.MAPS_PATH / "warehouse.json"))), SIZE)
    session.set_layers(on=True)
    session.view_message()
    m = session.presenter.parts["map"]
    for _ in range(3):  # zoomed in: the window smaller than the warehouse both ways
        session.handle({"type": "key", "key": "ctrl+plus"})
    m.window.x0 = m.window.y0 = 0
    session.handle({"type": "map", "id": "map", "action": "pan", "dx": 2, "dy": 1})
    assert (m.window.x0, m.window.y0) == (2, 1) and not m.follow and m.pressed is None and m.hover is None
    session.handle({"type": "map", "id": "map", "action": "pan", "dx": -9, "dy": -9})
    assert (m.window.x0, m.window.y0) == (0, 0)


def test_the_map_node_carries_its_window(tmp_path):
    """web-mapview, "The map follows the mouse": the fight's map node carries its window's first cell as `win`, and a
    pan's patch sends the new one (the client slides the map by what the frame moved)."""
    session = WH.Session(FightProgram(setup_of(tmp_path, "--map", str(R.MAPS_PATH / "warehouse.json"))), SIZE)
    session.set_layers(on=True)
    session.view_message()
    m = session.presenter.parts["map"]
    for _ in range(3):  # zoomed in: the window smaller than the warehouse
        session.handle({"type": "key", "key": "ctrl+plus"})
    session.handle({"type": "map", "id": "map", "action": "pan", "dx": -99, "dy": -99})
    patch = session.handle({"type": "map", "id": "map", "action": "pan", "dx": 0, "dy": 3})
    wins = [op["f"]["win"] for op in patch["ops"] if op["id"] == "map" and "win" in op.get("f", {})]
    assert wins == [[0, 3]]
    assert any(op["op"] == "cells" and op["id"] == "map" for op in patch["ops"])  # the window's cells with it


def test_the_same_room_at_every_zoom(tmp_path):
    """Scenario "The same room at every zoom": on the flat map and in 3D a zoom step leaves the map as tall as it was
    (a new height made the 3D camera jump to its place instead of gliding there)."""
    for view3d in (False, True):
        program = FightProgram(setup_of(tmp_path, "--map", str(R.MAPS_PATH / "warehouse.json")))
        session = WH.Session(program, SIZE)
        session.set_layers(on=True)
        session.view_message()
        session.presenter.view3d = view3d
        tall = set()
        for key in ["0", "0"] + ["ctrl+minus"] * 3 + ["ctrl+plus"] * 7:
            session.handle({"type": "key", "key": key})
            tall.add(K.find(session.presenter.view(), "map").style["height"])
        assert len(tall) == 1, (view3d, tall)


@pytest.mark.web
def test_a_smooth_zoom_in_chromium(chromium, tmp_path):
    """Scenario "A smooth zoom": ctrl+plus on the flat map: its canvases grow from where the cells were over the look
    they had, and nothing of it is left at the end."""
    from fights.web import server as SV
    from web_browser import serving

    program = FightProgram(setup_of(tmp_path, "--map", str(R.MAPS_PATH / "warehouse.json")))
    server = SV.Server(lambda: program)
    with serving(server.app()) as url:
        page = chromium.new_page(viewport={"width": 1600, "height": 900})
        page.goto(url)
        page.wait_for_function("window.__fights && window.__fights.firstPaint !== null", timeout=15000)
        page.evaluate(
            """() => { window.glides = []; const animate = Element.prototype.animate;
            Element.prototype.animate = function (frames, timing) {
              window.glides.push([this.className, frames[0].transform]); return animate.call(this, frames, timing); }; }"""
        )
        page.keyboard.press("Control+Equal")
        page.wait_for_function("window.glides.length > 1", timeout=15000)
        glides = dict(page.evaluate("window.glides"))
        assert "scale(1)" in glides["map-zoom"]
        assert "scale(0.8)" in glides["map"]  # 100% over 125%
        page.wait_for_function(
            "!document.querySelector('.map-zoom') && !document.getAnimations().some((a) => a.effect.target.matches('canvas'))",
            timeout=5000,
        )


def test_zoom_to_fit(tmp_path):
    """0 in the browser: the map zoomed so the whole map fits the pane (the biggest such zoom, a FIT_STEP more
    doesn't), the subtitle says "zoom fit"; a resize keeps it fitted; ctrl+plus leaves the fit for the next step;
    0 again is 100%."""
    from fights.present.fight import board as BD
    from fights.present.map.state import ZOOMS

    session = WH.Session(FightProgram(setup_of(tmp_path, "--map", str(R.MAPS_PATH / "warehouse.json"))), SIZE)
    session.set_layers(on=True)
    session.view_message()
    fp = session.presenter
    m = fp.parts["map"]
    grid = fp.grid
    assert (m.window.cols, m.window.rows) != (grid["w"], grid["h"])  # the warehouse is bigger than the pane
    session.handle({"type": "key", "key": "0"})
    z = m.zoom
    assert m.fitted and z < 1 and (m.window.cols, m.window.rows) == (grid["w"], grid["h"])
    assert m.border_subtitle.startswith(f"zoom fit {round(z * 100)}%")
    assert fp.board.fit_zoom(m) == z  # the same again, and the biggest: one step more and it no longer fits
    m.fitted, m.zoom = False, round(z + BD.FIT_STEP, 2)
    fp.board.fit_window()
    assert (m.window.cols, m.window.rows) != (grid["w"], grid["h"])
    m.fitted, m.zoom = True, z
    fp.board.fit_window()
    session.resize(SIZE[0] + 40, SIZE[1] + 10)  # a bigger pane: fitted again, at a bigger zoom
    assert m.fitted and m.zoom > z and (m.window.cols, m.window.rows) == (grid["w"], grid["h"])
    session.handle({"type": "key", "key": "0"})
    assert not m.fitted and m.zoom == 1.0
    session.handle({"type": "key", "key": "0"})
    fit = m.zoom
    session.handle({"type": "key", "key": "ctrl+plus"})
    assert not m.fitted and m.zoom == min(s for s in ZOOMS if s > fit)  # the next step in from the fit


def test_zoom_to_fit_in_the_terminal(tmp_path):
    """0 without a client that scales the map (no `layers`): the zoom stays 100% and the user is told why."""
    session = WH.Session(FightProgram(setup_of(tmp_path, "--map", str(R.MAPS_PATH / "warehouse.json"))), SIZE)
    session.view_message()
    fp = session.presenter
    session.handle({"type": "key", "key": "0"})
    assert fp.parts["map"].zoom == 1.0 and not fp.parts["map"].fitted


def test_a_map_that_isnt_zoomable_stays(tmp_path):
    """A map whose owner doesn't fit it to a zoom (not `zoomable`): a zoom step leaves it as it is."""
    from fights.present.map.state import MapState

    state = MapState("m")
    assert not state.zoom_step(1) and state.zoom == 1.0 and state.take() == []
    state.zoomable = True
    assert state.zoom_step(1) and state.zoom > 1 and [type(e).__name__ for e in state.take()] == ["MapZoomed"]


def test_the_summary_in_the_browser(tmp_path):
    """web-fight, "The summary in the browser": `s` after a jab sends a `copy` of that turn's summary."""
    session = WH.Session(FightProgram(setup_of(tmp_path, "--motion", "off")), SIZE)
    fp = session.presenter
    fp.action_id = "jab"
    fp.actions.rebuild_actions()
    key(session, "x")
    session.take_plays()
    key(session, "s")
    plays = session.take_plays()
    assert plays == [{"type": "copy", "text": fp.summaries[-1]}] and fp.summaries[-1].startswith("[Zoie Ross")
    assert session.toasts[-1].text == "Summary copied"


def test_the_logs_selection(tmp_path):
    """web-fight, "The log's selection": the log's second and third lines selected in the browser (the client tells
    the server what is selected in a selectable log), then ctrl+c: the copied text is those two lines, and "Copied"."""
    session = WH.Session(FightProgram(setup_of(tmp_path)), SIZE)
    fp = session.presenter
    lines = fp.parts["log"].buffer.plain
    session.view_message()
    session.handle({"type": "select", "id": "log", "text": f"{lines[1]}\n{lines[2]}"})
    session.take_plays()
    key(session, "ctrl+c")
    assert session.take_plays() == [{"type": "copy", "text": f"{lines[1]}\n{lines[2]}"}]
    assert session.toasts[-1].text == "Copied"


def auto_fight(tmp_path, *extra: str) -> tuple[Harness, FightPresenter]:
    """The duo with Zoie Ross (the first up) played by the AI, in the harness."""
    h = Harness(FightProgram(setup_of(tmp_path, "--auto", "Zoie Ross", "--motion", "off", *extra)), SIZE)
    return h, h.presenter


def test_a_result_that_lands_after_a_pause(tmp_path):
    """web-fight, "A result that lands after a pause": nothing played, no "AI (" line, auto-play paused."""
    h, fp = auto_fight(tmp_path)
    assert fp.thinking and [w.name for w in h.workers] == ["stream"]  # the AI turn stream computes the pick
    before = list(fp.parts["log"].buffer.plain)
    h.press("p")
    h.run_workers()
    assert fp.auto_paused and fp.auto_timer is None and h.timers == []
    assert fp.parts["actions"].highlighted is not None  # the panes' own selection back: the pick won't play
    assert "the AI is choosing" not in fp.parts["detail"].text.plain
    new = fp.parts["log"].buffer.plain[len(before) :]
    assert not any(line.startswith("   AI (") for line in new) and not any("[ACT]" in line for line in new)


def test_the_screen_answers_while_the_ai_thinks(tmp_path):
    """web-fight, "The screen answers while the AI thinks": D focuses the details; x warns and logs nothing."""
    h, fp = auto_fight(tmp_path)
    assert fp.thinking
    h.press("D")
    assert fp.focused == "detailbox"
    before = list(fp.parts["log"].buffer.plain)
    h.press("x")
    assert h.notifications[-1] == ("The AI is still thinking", "warning")
    assert fp.parts["log"].buffer.plain == before


def test_no_selection_shown_until_the_ai_picks(tmp_path):
    """An AI-played actor's turn: while the AI picks, no reach on the map, no action highlighted and the details say
    so (the panes' selection is the last turn's, it would show for a moment); then the pick, all of it, once it
    lands."""
    h, fp = auto_fight(tmp_path, "--delay", "0.8")
    assert fp.thinking and fp.maps["map"].shade == set()
    assert fp.parts["actions"].highlighted is None
    assert fp.parts["detail"].text.plain == "Zoie Ross: the AI is choosing a move..."
    h.run_workers()
    assert not fp.thinking and fp.auto_best is not None
    assert fp.maps["map"].shade == fp.board.shade_cells() != set()
    best = fp.auto_best[0]["action"]
    actions = fp.parts["actions"]
    assert actions.options[actions.highlighted].id == best["id"]
    assert fp.parts["detail"].text.plain.startswith(best["name"])


def test_no_path_or_line_until_the_ai_picks(tmp_path):
    """fight-screen, "No path or line until the pick": the last turn's selection (a destination, a taunt at a target
    2+ cells away) previews nothing while the AI picks; the pick's own previews once it lands."""
    from fights.present.map.draw import Previews  # noqa: PLC0415  only here

    h, fp = auto_fight(tmp_path, "--delay", "0.8")
    assert fp.thinking
    aida = fp.by_name("Aida Grassi")
    fp.action_id, fp.target_id = "taunt", R.fid(aida)  # what the panes would hold from another fighter's turn
    fp.dest = next(c for c in sorted(fp.move_reach()) if R.cell_dist(c, R.position(aida)) >= 2)  # noqa: PLR2004
    assert fp.board.previews() == Previews()
    fp.thinking = False  # the same selection, the AI not picking: a path and a line
    shown = fp.board.previews()
    assert shown.move and shown.line
    fp.thinking = True
    h.run_workers()
    best = fp.auto_best[0]
    assert not fp.thinking and fp.action_id == best["action"]["id"]
    assert bool(fp.board.previews().move) == bool(best.get("to"))  # the pick's own path (if it moves)


def test_the_delay_on_the_clock(tmp_path):
    """web-fight, "The delay on the clock": the pick lands with the delay at 0.8 s; 0.7 s plays nothing, 0.1 more does."""
    h, fp = auto_fight(tmp_path, "--delay", "0.8")
    h.run_workers()
    assert fp.auto_best is not None and fp.turn_no == 1
    h.advance(0.7)
    assert fp.turn_no == 1
    h.advance(0.1)
    assert fp.turn_no == 2 and any("[ACT] Zoie Ross" in line for line in fp.parts["log"].buffer.plain)


def test_quit_closes_the_fight(tmp_path):
    """ctrl+q ends the program, the fight's log file closed and its round written to the narration log."""
    h, fp = auto_fight(tmp_path)
    h.press("ctrl+q")
    assert h.exited and fp.log_file is None and not fp.panes_up()


def test_the_sides_screen_in_the_harness(tmp_path):
    """g: the sides screen (Sides), a side typed, a lethality picked, the AI box ticked; Esc logs and saves them."""
    from fights.present.fight.screens import Sides

    h = Harness(FightProgram(setup_of(tmp_path)), SIZE)
    fp = h.presenter
    h.press("g")
    sides = h.presenter
    assert isinstance(sides, Sides) and h.focused == "side0"
    first = sides.ids[0]
    h.set_field("side0", "cops")
    h.click("leth0")
    assert h.find("leth0").expanded
    h.press("down", "enter")
    assert not h.find("leth0").expanded and fp.lethal[first] == h.find("leth0").value
    h.tick("ai0")
    h.press("escape")
    assert h.presenter is fp and fp.sides[first] == "cops" and first in fp.auto
    assert any(line.startswith("Sides:") and "cops" in line for line in fp.parts["log"].buffer.plain)


def test_the_map_picker_and_placement_in_the_harness(tmp_path):
    """A fresh fight with no map given: the map picker (MapPick), then placement (Placement) on the room picked."""
    from fights.present.fight.screens import MapPick, Placement

    p = F.parser()
    args = p.parse_args(["Aida Grassi", "Zoie Ross", "--logs", str(tmp_path / "logs"), "--seed", "3"])
    F.apply_setting(p, args)
    F._apply_paths(p, args)
    setup = FS.fight_setup(p, args)
    setup.placement = True
    h = Harness(FightProgram(setup), SIZE)
    picker = h.presenter
    assert isinstance(picker, MapPick) and "Pick the room" in h.text("pickhead")
    alley = next(f"m{i}" for i, m in enumerate(picker.catalog) if m["path"].endswith("alley.json"))
    h.highlight("picklist", alley)
    assert "Night Alley" in picker.shown.plain
    h.press("enter")
    place = h.presenter
    assert isinstance(place, Placement) and h.focused == "placemap"
    assert h.title("placepane").startswith("Night Alley")
    first = place.current
    h.press("enter")
    assert R.position(first) is not None and place.current is not first
    h.press("a")
    fight = h.presenter
    assert isinstance(fight, FightPresenter) and all(R.position(c) for c in fight.chars)


def test_the_target_list_in_the_harness(tmp_path):
    """T: the target list over the fight (TargetPick); typing filters, Enter picks, Esc changes nothing."""
    from fights.present.fight.screens import TargetPick

    fp = FightPresenter(setup_of(tmp_path))
    h = Harness(fp, SIZE)
    other = next(c for c in fp.chars if c is not fp.actor)
    h.press("T")
    assert isinstance(h.presenter, TargetPick) and h.focused == "tgtfilter"
    h.set_field("tgtfilter", "self")
    assert h.option_ids("tgtlist") == [PF_TEXT.SELF]
    h.press("enter")
    assert h.presenter is fp and fp.target_id == PF_TEXT.SELF
    h.press("T", "escape")
    assert h.presenter is fp and fp.target_id == PF_TEXT.SELF
    h.press("T")
    h.highlight("tgtlist", R.fid(other))
    h.press("enter")
    assert fp.target_id == R.fid(other)


def test_the_scene_tags_and_an_object_in_the_harness(tmp_path):
    """e: the scene tags typed are the fight's; n: an object added on the cell typed (a wall refused)."""
    from fights.present.fight.screens import SceneTags, Spawn

    fp = FightPresenter(setup_of(tmp_path))
    h = Harness(fp, SIZE)
    h.press("e")
    assert isinstance(h.presenter, SceneTags) and "The map's own:" in h.text("envmap")
    h.set_field("envinput", "wall, blinding")
    h.press("enter")
    assert h.presenter is fp and fp.env == {"wall", "blinding"}
    h.press("n")
    assert isinstance(h.presenter, Spawn) and h.focused == "spawnlist"
    before = len(fp.session.state.ground)
    h.set_field("spawncell", "0,0")
    h.press("enter")
    assert "isn't a floor cell" in h.text("spawnmsg") and len(fp.session.state.ground) == before
    h.set_field("spawncell", "")
    h.press("enter")
    assert h.text("spawnmsg").startswith("Added ") and len(fp.session.state.ground) == before + 1
    h.press("escape")
    assert h.presenter is fp


def test_the_big_map_and_back(tmp_path):
    """M gives the map the whole screen and takes it back (the panes hidden, then shown)."""
    fp = FightPresenter(setup_of(tmp_path))
    h = Harness(fp, SIZE)
    h.press("M")
    assert fp.expanded and fp.focused == "map"
    assert h.find("side").style["display"] == "none" and h.find("work").style["display"] == "none"
    h.press("M")
    assert not fp.expanded and "display" not in h.find("side").style


def test_the_tall_map_fills_its_column(tmp_path):
    """The map's pane fills its column (1fr), tall or not: a fixed height left the browser's spare fraction of a row as
    a line above the log. The tall map's column is the whole width: the turn panel and the details are hidden."""
    fp = FightPresenter(setup_of(tmp_path))
    h = Harness(fp, SIZE)
    h.press("m", "m")
    assert fp.map_tall and h.find("work").style["display"] == "none"
    assert h.find("mappane").style["height"] == "1fr"
    h.press("m", "m")
    assert not fp.map_tall and h.find("mappane").style["height"] == "1fr"
    assert h.find("work").style["width"] == str(fp.sizes["side"]) and h.find("work").shown


def test_a_resize_lays_it_out_again(tmp_path):
    """A narrow screen hides the map (as the TUI did under MAP_MIN_ROWS rows)."""
    fp = FightPresenter(setup_of(tmp_path))
    h = Harness(fp, SIZE)
    fp.handle(EV.Resized(100, 28))
    assert h.find("mappane").style.get("display") == "none" and not h.find("right").shown


# =========================================================================== the browser


def region_text(page, rid: str) -> str:
    """The text of component `rid`'s element."""
    return page.evaluate(f"document.querySelector('[data-id={rid}]').textContent")


def wait_text(page, rid: str, text: str, count: int = 1) -> None:
    """Until component `rid`'s element holds `text` (`count` times)."""
    page.wait_for_function(
        f"document.querySelector('[data-id={rid}]').textContent.split({text!r}).length > {count}", timeout=15000
    )


def times(page, rid: str, text: str) -> int:
    """How many times region `rid` holds `text` now."""
    return region_text(page, rid).count(text)


def press_until_more(page, key: str, rid: str, text: str) -> None:
    """`key`, then until region `rid` holds `text` once more than before (a line the log already held never counts:
    "Undone" can be in the log twice before the key, then the wait would end before its answer)."""
    before = times(page, rid, text)
    page.keyboard.press(key)
    wait_text(page, rid, text, before + 1)


@pytest.mark.web
def test_the_placement_map_in_chromium(chromium, tmp_path):
    """The placement dialog's map (an `auto` size) is as big as its cells in the browser, not an empty box."""
    from fights.web import server as SV
    from web_browser import serving

    p = F.parser()
    args = p.parse_args(["Aida Grassi", "Zoie Ross", "--map", ALLEY, "--logs", str(tmp_path / "logs"), "--seed", "3"])
    F.apply_setting(p, args)
    F._apply_paths(p, args)
    server = SV.Server(lambda: FightProgram(FS.fight_setup(p, args)))
    with serving(server.app()) as url:
        page = chromium.new_page(viewport={"width": 1600, "height": 900})
        page.goto(url + "?cols=160&rows=45")
        canvas = page.locator("canvas[data-map=placemap]")
        canvas.wait_for(timeout=15000)
        cw, lh = cell_size(page)
        box = canvas.bounding_box()
        assert box["width"] > 10 * cw and box["height"] > 5 * lh


@pytest.mark.web
def test_a_turn_in_chromium(chromium, tmp_path):
    """web-fight, "A turn in Chromium" and "Undo stays in the page": `down` moves the list's highlight, `x` plays,
    `u` takes it back, ctrl+z too (the browser doing nothing of its own), `]` on the focused map jumps to the next
    fighter (a punctuation key through the client), and a click south of the actor marks the destination (east is
    the other fighter)."""
    from fights.web import server as SV
    from web_browser import serving

    server = SV.Server(lambda: FightProgram(setup_of(tmp_path, "--motion", "off", "--callouts", "off")))
    with serving(server.app()) as url:
        page = chromium.new_page(viewport={"width": 1600, "height": 900})
        page.goto(url + "?cols=160&rows=45")
        page.wait_for_function("window.__fights && window.__fights.firstPaint !== null", timeout=15000)
        session = next(iter(server.sessions.by_id.values()))
        fp = session.presenter
        first = fp.actor["name"]
        page.keyboard.press("ArrowDown")
        poll(page, lambda: fp.parts["actions"].highlighted == 1)
        press_until_more(page, "x", "logpane", "Turn 2")
        poll(page, lambda: fp.actor["name"] != first)
        press_until_more(page, "u", "logpane", "Undone")
        poll(page, lambda: fp.actor["name"] == first)
        assert f"Undone: back to the start of turn 1 ({first}'s turn)" in region_text(page, "logpane")
        press_until_more(page, "x", "logpane", "Turn 2")
        poll(page, lambda: fp.actor["name"] != first)
        press_until_more(page, "Control+z", "logpane", "Undone")  # guarded: the turn back, nothing of the browser's
        poll(page, lambda: fp.actor["name"] == first)  # the server's state, not only the page's text
        assert page.url.startswith(url)
        page.keyboard.press("m")
        poll(page, lambda: fp.focused == "map")
        page.keyboard.press("]")  # the next fighter: a punctuation binding through the client's key names
        poll(page, lambda: fp.maps["map"].jumped is not None and not fp.maps["map"].follow)
        page.keyboard.press("c")  # back on the actor
        poll(page, lambda: fp.maps["map"].follow)
        m = fp.maps["map"]
        ax, ay = R.position(fp.actor)
        wx, wy = m.window.from_cell((ax, ay + 1))
        cw, lh = cell_size(page)
        box = page.locator("canvas[data-map=map]").bounding_box()
        x, y = m.pad[0] + m.ruler[0] + 2 * wx, m.pad[1] + m.ruler[1] + wy
        page.mouse.click(box["x"] + (x + 1) * cw, box["y"] + (y + 0.5) * lh)
        poll(page, lambda: fp.dest is not None)
        assert fp.dest == (ax, ay + 1)
        # the log's selection: the browser selects, the server copies what is selected in its log
        page.keyboard.press("N")
        poll(page, lambda: fp.focused == "log")
        lines = page.locator("[data-id=log] .ln")
        last = lines.count() - 1  # the log is at its end: its last two lines are in view
        first, second = lines.nth(last - 1).bounding_box(), lines.nth(last).bounding_box()
        both = lines.nth(last - 1).inner_text() + "\n" + lines.nth(last).inner_text()
        page.mouse.move(first["x"] + 1, first["y"] + first["height"] / 2)
        page.mouse.down()
        page.mouse.move(second["x"] + second["width"] - 1, second["y"] + second["height"] / 2)
        page.mouse.up()
        poll(page, lambda: fp.text_selected.get("log"))
        page.keyboard.press("Control+c")
        poll(page, lambda: session.toasts and session.toasts[-1].text == "Copied")
        assert fp.text_selected["log"] == both


@pytest.mark.web
def test_a_middle_drag_in_chromium(chromium, tmp_path):
    """web-mapview, "Drag to pan" in a browser: ctrl+plus zooms the map in; the middle button held and dragged moves
    the window the other way, the map sliding with the mouse between cells; released over the map, the slide goes,
    the drag is over and a move pans no more."""
    from fights.web import server as SV
    from web_browser import serving

    warehouse = str(R.MAPS_PATH / "warehouse.json")
    server = SV.Server(lambda: FightProgram(setup_of(tmp_path, "--map", warehouse, "--motion", "off")))
    with serving(server.app()) as url:
        page = chromium.new_page(viewport={"width": 1600, "height": 910})
        page.goto(url)
        page.wait_for_function("window.__fights && window.__fights.firstPaint !== null", timeout=15000)
        session = next(iter(server.sessions.by_id.values()))
        fp = session.presenter
        m = fp.parts["map"]
        answers: list[tuple[str, bool]] = []  # each map message and whether its answer redrew the map
        handle = session.handle

        def spy(msg: object) -> dict:
            out = handle(msg)
            if isinstance(msg, dict) and msg.get("type") == "map":
                answers.append((msg["action"], any(op.get("id") == "map" for op in out.get("ops", ()))))
            return out

        session.handle = spy
        for _ in range(3):
            page.keyboard.press("Control+Equal")
        poll(page, lambda: m.zoom > 1.5)
        m.window.x0 = m.window.y0 = 5
        box = page.locator("canvas[data-map=map]").bounding_box()
        x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
        page.mouse.move(x, y)
        page.wait_for_timeout(100)  # noqa: PLR2004  the hover's message has landed
        answers.clear()
        page.mouse.down(button="middle")
        page.mouse.move(x - 200, y - 120, steps=8)  # the mouse left and up: the window right and down
        poll(page, lambda: m.window.x0 > 5 and m.window.y0 > 5)
        page.mouse.move(x - 205, y - 125)  # a few pixels more: the map slides with them, no pan yet
        page.wait_for_function("document.querySelector('canvas[data-map=map]').style.translate !== ''", timeout=5000)
        page.mouse.up(button="middle")
        page.wait_for_function("document.querySelector('canvas[data-map=map]').style.translate === ''", timeout=5000)
        page.wait_for_timeout(100)  # noqa: PLR2004  the release's message has landed
        held, during = (m.window.x0, m.window.y0), list(answers)
        page.mouse.move(x + 200, y + 120, steps=8)
        page.wait_for_timeout(200)  # noqa: PLR2004  any pan a move would send has landed
        assert (m.window.x0, m.window.y0) == held and m.pressed is None
        pans = [redrew for action, redrew in during if action == "pan"]
        assert pans and all(pans)  # every pan's answer carried the moved map
        assert not [a for a, _ in during if a != "pan"]  # no hover, press or click while the middle button panned


@pytest.mark.web
def test_no_line_under_the_tall_map_in_chromium(chromium, tmp_path):
    """fight-screen, "No line left under the tall map": a window a fraction of a row taller than its rows (the
    client floors them), `m` twice: the map pane's box reaches the log pane's, with or without a target picked."""
    from fights.web import server as SV
    from web_browser import serving

    server = SV.Server(lambda: FightProgram(setup_of(tmp_path, "--motion", "off", "--callouts", "off")))
    with serving(server.app()) as url:
        page = chromium.new_page(viewport={"width": 1600, "height": 910})
        page.goto(url)
        page.wait_for_function("window.__fights && window.__fights.firstPaint !== null", timeout=15000)
        session = next(iter(server.sessions.by_id.values()))
        fp = session.presenter
        for keys in (("m", "m"), ("t", "m", "m")):
            for k in keys:  # t: the next target picked first
                page.keyboard.press(k)
            poll(page, lambda: fp.map_tall)
            page.wait_for_function(
                "Math.abs(document.querySelector('[data-id=mappane]')?.getBoundingClientRect().bottom"
                " - document.querySelector('[data-id=logpane]')?.getBoundingClientRect().top) < 1",
                timeout=15000,
            )
            page.keyboard.press("m")  # hidden again
            poll(page, lambda: not fp.map_tall)


@pytest.mark.web
def test_the_log_on_the_whole_screen_in_chromium(chromium, tmp_path):
    """fight-screen, "The log on the whole screen": N, N: the log's box fills the page between the header and the
    footer; scrolled up it holds while lines come; Esc: its pane, at the newest line; N round again: hidden."""
    from fights.web import server as SV
    from web_browser import serving

    scroller = "let e = document.querySelector('[data-id=log]'); while (e.scrollHeight <= e.clientHeight) "
    scroller += "e = e.firstElementChild;"
    at_end = f"() => {{ {scroller} return e.scrollTop + e.clientHeight >= e.scrollHeight - 2 }}"
    server = SV.Server(lambda: FightProgram(setup_of(tmp_path, "--motion", "off", "--callouts", "off")))
    with serving(server.app()) as url:
        page = chromium.new_page(viewport={"width": 1600, "height": 910})
        page.goto(url)
        page.wait_for_function("window.__fights && window.__fights.firstPaint !== null", timeout=15000)
        fp = next(iter(server.sessions.by_id.values())).presenter
        for i in range(120):
            fp.log_line(f"line {i}")
        pane = page.locator("[data-id=logpane]")
        small = pane.bounding_box()["height"]
        page.keyboard.press("N")
        poll(page, lambda: fp.focused == "log")
        page.keyboard.press("N")
        poll(page, lambda: pane.bounding_box()["height"] > 800)
        page.wait_for_function(at_end, timeout=15000)
        page.keyboard.press("PageUp")
        page.wait_for_function(f"() => !({at_end})()", timeout=15000)
        page.keyboard.press("Escape")
        poll(page, lambda: abs(pane.bounding_box()["height"] - small) < 1)
        page.wait_for_function(at_end, timeout=15000)
        for _ in range(3):
            page.keyboard.press("N")
        page.wait_for_function("!document.querySelector('[data-id=logpane]')?.offsetHeight", timeout=15000)
        assert not fp.log_shown and fp.focused == "actions"


def cell_size(page) -> tuple[float, float]:
    """A character cell's width and height in the page (the client's `--cell` and `--line`)."""
    return page.evaluate(
        "['--cell', '--line'].map(v => parseFloat(getComputedStyle(document.documentElement).getPropertyValue(v)))"
    )


@pytest.mark.web
def test_the_scenario_screens_then_the_fight_in_chromium(chromium, tmp_path, monkeypatch):
    """The start menu to the scenario picker (a click on a scenario), its slots filled with keys, then the fight: `?`
    (a punctuation key through the client) opens the keys screen and Esc closes it; ctrl+q comes back to the menu."""
    from fights.present.loop import PlayLoop
    from fights.present.scenario import ScenarioPick, Slots
    from fights.present.start import screens as PS
    from fights.present.presenter import KeysPresenter
    from fights.web import server as SV
    from web_browser import serving

    monkeypatch.setattr(sys, "argv", ["fight", "--logs", str(tmp_path / "logs"), "--auto-place", "--motion", "off"])
    p = F.parser()
    args = p.parse_args(sys.argv[1:])
    F.apply_setting(p, args)
    F._apply_paths(p, args)
    server = SV.Server(lambda: PlayLoop(p, args))
    with serving(server.app()) as url:
        page = chromium.new_page(viewport={"width": 1600, "height": 900})
        page.goto(url + "?cols=160&rows=45")
        page.wait_for_function("window.__fights && window.__fights.firstPaint !== null", timeout=15000)
        session = next(iter(server.sessions.by_id.values()))
        page.keyboard.press("n")
        poll(page, lambda: isinstance(session.presenter, PS.Menu))
        page.keyboard.press("ArrowDown")
        page.keyboard.press("Enter")  # New scenario
        poll(page, lambda: isinstance(session.presenter, ScenarioPick))
        picker = session.presenter
        first = picker.highlighted["scnlist"]
        page.click(f"[data-id=scnlist] [data-opt='{first}']")  # a click on it: on to its slots
        poll(page, lambda: isinstance(session.presenter, Slots))
        slots = session.presenter
        for i in range(len(slots.sc["slots"])):
            page.keyboard.press("Tab")  # the pane, then each slot's choice
            poll(page, lambda i=i: slots.focused == f"slot{i}")
            page.keyboard.press("Space")  # opens its list
            poll(page, lambda i=i: slots.opened.get(f"slot{i}"))
            for _ in range(i + 1):
                page.keyboard.press("ArrowDown")
            page.keyboard.press("Enter")  # picks in the open list (the screen's Enter waits)
            poll(page, lambda i=i: slots.values.get(f"slot{i}") and not slots.opened.get(f"slot{i}"))
        page.keyboard.press("Enter")  # every slot filled: the fight
        poll(page, lambda: isinstance(session.presenter, FightPresenter))
        fight = session.presenter
        page.keyboard.press("?")
        poll(page, lambda: isinstance(session.presenter, KeysPresenter))
        page.keyboard.press("Escape")
        poll(page, lambda: session.presenter is fight)
        page.keyboard.press("Control+q")
        poll(page, lambda: isinstance(session.presenter, PS.Home))
        assert fight.log_file is None and not session.exited


def test_the_turn_panels_components(tmp_path):
    """ui-presenters, "The turn panel's components": the target selector (B current), the actions, pool and compel,
    the log a Log."""
    from fights.present import kit as K

    fp = FightPresenter(setup_of(tmp_path))
    h = Harness(fp, SIZE)
    up, other = fp.actor, next(c for c in fp.chars if c is not fp.actor)
    targets = h.find("targets")
    assert isinstance(targets, K.Selector) and (targets.title, targets.key) == ("Target", "t")
    assert targets.value == R.fid(other) and up is not other
    assert isinstance(h.find("actions"), K.OptionList)
    assert isinstance(h.find("pool"), K.Selector) and isinstance(h.find("compel"), K.Selector)
    turn = h.find("turn")
    assert {c.id for c in K.walk(turn)} >= {"targets", "actions", "pool", "compel"}
    assert isinstance(h.find("log"), K.Log)


def test_a_toast_that_stays_longer(tmp_path):
    """ui-presenters, "A toast that stays longer": a fight's end is notified with a timeout of 10 seconds."""
    fp = FightPresenter(setup_of(tmp_path))
    h = Harness(fp, SIZE)
    other = next(c for c in fp.chars if c is not fp.actor)
    R.st(other)["hp"] = -1000
    fp.pass_turn()
    i = next(i for i, (text, _) in enumerate(h.notifications) if text.startswith("Fight over:"))
    assert h.timeouts[i] == 10 and fp.over


def test_the_roster_in_the_harness(tmp_path):
    """f: the roster over the fight (RosterDialog): r toggles the reset, a leave that would end the fight is refused
    with the reason, Esc from the path field goes to the list, then closes."""
    from fights.present.fight.screens import RosterDialog

    fp = FightPresenter(setup_of(tmp_path))
    h = Harness(fp, SIZE)
    h.press("f")
    assert isinstance(h.presenter, RosterDialog) and h.focused == "rosterlist"
    assert h.text("reset").startswith("[x] Reset") and h.title("rosterlist") == "Roster (l)"
    h.press("r")
    assert h.text("reset").startswith("[ ] Reset")
    leaver = next(c for c in fp.chars if c is not fp.actor)
    h.highlight("rosterlist", f"l{R.fid(leaver)}")
    assert leaver["name"] in h.text("rosterdetail")
    h.press("enter")
    assert h.text("rostermsg").startswith("can't leave: that would end the fight") and leaver in fp.chars
    h.click("rosterpath")
    h.press("escape")
    assert h.focused == "rosterlist"
    h.press("escape")
    assert h.presenter is fp


def test_the_fights_keys_pass_the_audit():
    """The key guard: the fight's bindings, its dialogs', the scenario screens' and the loop's are on no key the
    browser keeps (no second key needed), and ctrl+z, ctrl+c and ctrl+r are guarded (the client forwards them)."""
    from fights.present.fight import screens as FD
    from fights.present.fight.fighteredit import FighterEdit
    from fights.present.fight.askpanel import AskPanel
    from fights.present.fight.narratepanel import NarratePanel
    from fights.present.loop import PlayLoop
    from fights.present.scenario import ScenarioPick, Slots
    from test_web_shell import GUARDED, KEPT

    keyed = [
        FightPresenter,
        FD.MapPick,
        FD.Placement,
        FD.Sides,
        FD.RosterDialog,
        FD.Spawn,
        FD.TargetPick,
        FD.SceneTags,
        FighterEdit,
        AskPanel,
        NarratePanel,
        ScenarioPick,
        Slots,
    ]
    on_kept = [f"{cls.__name__}: {k}" for cls in keyed for b in cls.BINDINGS for k in b.keys if k in KEPT]
    assert on_kept == []
    assert [b.key for b in PlayLoop.MENU_BINDINGS] == ["ctrl+q", "question_mark"]
    used = {k for cls in keyed for b in cls.BINDINGS for k in b.keys}
    assert {"ctrl+z", "ctrl+c", "ctrl+r"} <= used & GUARDED
