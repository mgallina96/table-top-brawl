"""The UI benchmark: the web host's and Chromium's times for the fight's replay, the start menu and every screen.

    uv run python tests/bench_ui.py                    # every measurement, 50 runs each, on the fixture fight
    uv run python tests/bench_ui.py -n 10 --only web   # fewer runs; server or browser (web: both)
    uv run python tests/bench_ui.py -n 20 --only start # the start menu on the web host
    uv run python tests/bench_ui.py -n 20 --map        # the map: cursor, pan, fit, an animation's frames
    uv run python tests/bench_ui.py -n 20 --fight      # the fight screen: start-up, keys, act, undo, an AI turn
    uv run python tests/bench_ui.py -n 10 --campaign-tournament  # the bracket, a match, the campaign screen
    uv run python tests/bench_ui.py -n 10 --world                # the world screen, its keys, a peaceful step
    uv run python tests/bench_ui.py -n 20 --editor               # the editor's records and its map side
    uv run python tests/bench_ui.py -n 20 --marks                # 3000 marks: a mark added, a new round

On demand, like the other bench_*.py: no gate. The fight is tests/web_fight.py's (Dogs in the Alley, four entries),
made in a scratch folder, at 160x45 cells. Each measurement reports its median and p95 over the runs, printed beside
the budget (a key to its paint within a frame, 16.7 ms, at p95), and the whole result goes to a JSON beside the
printout (--out). The Textual baselines these rows were once held to are gone with Textual (v3-cutover).

- The viewer's server: a host Session's handle() for a step (←/→ in turn) and for a resize (two sizes in turn), and
  the JSON of a patch and of a whole view.
- The viewer in Chromium (Playwright): start-up (navigation to the map's first paint), key to the next paint (←/→ in
  turn: to just after the paint, and `key_frame` to the start of that frame), a resize to the full relayout drawn;
  read from the client's timing hooks (window.__fights).
- The start menu (`--only start`, and in a full run): the web host's (a Session's start-up and handle() of `down`)
  and in Chromium start-up to the first paint and `down` / `up` in the New list to the next paint.

--map (the map, web-mapview): the viewer's map for a cursor move (`right` / `left`), a pan (`L` / `H`) and the whole
map's toggle (`z`): Chromium's key to the next paint; the host's handle() of a cursor told and of a hover; then the intervals between an
animation's painted frames in Chromium (Aida's step, entry 3 to 4) and a `play` message's size.

--fight (web-fight): the fight screen of the fixture duo on the Night Alley (side by side, motion and callouts off)
on the web host (a Session's handle() of the key) and in Chromium (key to the next paint): start-up, `down` in the
action list, `t`, a dry run (`d`), a jab (`x`), its undo (`u`), and an AI turn from its worker's result to the paint.

--campaign-tournament (web-campaign-tournament): the Back Alley Cup's bracket (every fighter the player's) start-up
and `a`, the Round Robin Cup's start-up and `right`, Enter on the bracket to the match's first paint, Fixture Night's
campaign screen start-up and Enter to its slot screen; the host's Session (start-up to the first view, a key's
handle()), Chromium to the paint.

--editor (web-editor-records): the editor at 200x50 on the fixture data, the web host (a Session's handle()) and
Chromium (key to the next paint): start-up, `down` in the tree onto the next action, a character typed into the
`name` field, `enter` on the closed Requirements section, Pete Rammer's sheet opened, the Form tab to the JSON tab
(`n` / `F`). The map side's rows (web-editor-maps, `maps_*`): Night Alley opened, the painter's cursor (`right` /
`left`), a stroke (`space` after the cursor moved, `#` painted), an outline's presses (`o`, `o`) and the tileset
form's tile list cursor (`down` / `up` on `dark`); in Chromium the same keys to the next paint.

--marks (stacking-marks): the web host's fight on the Night Alley with MANY_MARKS marks on its floor, in a `layers`
session: a mark added (the patch is a `ground` op of one entry, not the window's whole `ground`) and a new round (the
node's `round` only), each from the state changed to its patch, with the patches' sizes. The client's side (the
floor baked once a round, a turn's mark drawn over it) is `web/client/test/stacking.test.ts`'s.
"""

from __future__ import annotations

import bench_data  # noqa: F401  sets FIGHTS_DATA before anything imports fights

import argparse
import json
import math
import shutil
import statistics
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRATCH = ROOT / ".scratch" / "web-spike"
SIZE = (160, 45)
FONT_PX = 16  # the client's font size
CELL_CSS = (FONT_PX * 1200 / 1950, FONT_PX * 2400 / 1950)  # a cell in CSS px: Fira Code's advance, a line twice that
VIEWPORT = {"width": math.ceil(SIZE[0] * CELL_CSS[0]), "height": math.ceil(SIZE[1] * CELL_CSS[1])}
OTHER_VIEWPORT = {"width": 1440, "height": 800}


def p95(xs: list[float]) -> float:
    """The 95th percentile (nearest rank)."""
    s = sorted(xs)
    return s[min(len(s) - 1, max(0, round(0.95 * len(s) + 0.5) - 1))]


def summary(xs: list[float]) -> dict:
    """Median, p95, min, max and the count of samples (milliseconds)."""
    return {"median": statistics.median(xs), "p95": p95(xs), "min": min(xs), "max": max(xs), "n": len(xs)}


def make_fight(work: Path) -> Path:
    """The benchmark's fight folder (tests/web_fight.py) under `work`."""
    sys.path.insert(0, str(ROOT / "tests"))
    from web_fight import dogs_fight  # noqa: PLC0415  after FIGHTS_DATA is set

    return dogs_fight(work / "dogs")




# --------------------------------------------------------------------------- the viewer's server


def bench_server(folder: Path, runs: int) -> dict:
    """A replay session's handle() for a step and a resize, and the JSON of a patch and of a view."""
    from fights.web.host import Session  # noqa: PLC0415
    from fights.web.replay import ReplayData, ReplayProgram  # noqa: PLC0415

    replay = Session(ReplayProgram(ReplayData.load(folder)), SIZE)
    replay.view_message()
    out: dict[str, list[float]] = {"step": [], "resize": [], "patch_json": [], "view_json": []}
    for i in range(runs):
        t0 = time.perf_counter()
        patch = replay.handle({"type": "key", "key": "left" if i % 2 == 0 else "right"})
        out["step"].append(1000 * (time.perf_counter() - t0))
        t0 = time.perf_counter()
        json.dumps(patch)
        out["patch_json"].append(1000 * (time.perf_counter() - t0))
        cols, rows = (150, 40) if i % 2 == 0 else SIZE
        t0 = time.perf_counter()
        view = replay.handle({"type": "resize", "cols": cols, "rows": rows})
        out["resize"].append(1000 * (time.perf_counter() - t0))
        t0 = time.perf_counter()
        json.dumps(view)
        out["view_json"].append(1000 * (time.perf_counter() - t0))
    return {k: summary(v) for k, v in out.items()}


# --------------------------------------------------------------------------- the browser


class Served:
    """The viewer on a free port in a thread (a context manager): `url` is its address."""

    def __init__(self, folder: Path | None, program: object = None) -> None:
        """Serve the fight in `folder` (or `program()`, a Program factory)."""
        import uvicorn  # noqa: PLC0415

        from fights.web.replay import ReplayData, ReplayProgram  # noqa: PLC0415
        from fights.web.server import Server, free_port  # noqa: PLC0415

        if program is None:
            data = ReplayData.load(folder)
            program = lambda: ReplayProgram(data)  # noqa: E731
        self.port = free_port()
        self.server = uvicorn.Server(uvicorn.Config(Server(program).app(), port=self.port, log_level="warning"))
        self.thread = threading.Thread(target=self.server.run, daemon=True)
        self.url = f"http://127.0.0.1:{self.port}/?cols={SIZE[0]}&rows={SIZE[1]}"

    def __enter__(self) -> Served:
        """Start the server and wait until it listens."""
        self.thread.start()
        deadline = time.monotonic() + 10
        while not self.server.started:
            if time.monotonic() > deadline:
                msg = "the viewer didn't start"
                raise RuntimeError(msg)
            time.sleep(0.01)
        return self

    def __exit__(self, *_: object) -> None:
        """Stop the server."""
        self.server.should_exit = True
        self.thread.join(timeout=10)


def chromium(p: object) -> object | None:
    """Playwright's Chromium (tests/web_browser.py's), or None (with a message) when none starts."""
    sys.path.insert(0, str(ROOT / "tests"))
    from web_browser import launch  # noqa: PLC0415

    browser, why = launch(p)
    if browser is None:
        print(f"skipped the browser: {why}")
    return browser


def bench_browser(folder: Path, runs: int) -> dict | None:
    """Start-up to the map's first paint, key to next paint and a resize, in Chromium."""
    from playwright.sync_api import sync_playwright  # noqa: PLC0415

    out: dict[str, list[float]] = {"startup": [], "key": [], "key_frame": [], "resize": []}
    with sync_playwright() as p, Served(folder) as served:
        browser = chromium(p)
        if browser is None:
            return None
        url = served.url.split("?")[0]  # the window decides the size: a resize relays out
        for _ in range(runs):
            page = browser.new_page(viewport=VIEWPORT)
            page.goto(url)
            page.wait_for_function("window.__fights && window.__fights.firstPaint !== null", timeout=30000)
            out["startup"].append(page.evaluate("window.__fights.firstPaint"))
            page.close()
        page = browser.new_page(viewport=VIEWPORT)
        page.goto(url)
        page.wait_for_function("window.__fights && window.__fights.firstPaint !== null", timeout=30000)
        for i in range(runs):
            page.keyboard.press("ArrowLeft" if i % 2 == 0 else "ArrowRight")
            page.wait_for_function(f"window.__fights.keys.length >= {i + 1}", timeout=30000)
        out["key"] = page.evaluate("window.__fights.keys")
        out["key_frame"] = page.evaluate("window.__fights.keyFrames")
        for i in range(runs):
            page.set_viewport_size(OTHER_VIEWPORT if i % 2 == 0 else VIEWPORT)
            page.wait_for_function(f"window.__fights.resizes.length >= {i + 1}", timeout=30000)
        out["resize"] = page.evaluate("window.__fights.resizes")
        browser.close()
    return {k: summary(v) for k, v in out.items()}


# --------------------------------------------------------------------------- the map (--map)

KEY_BUDGET = 1000 / 60  # the roadmap's budget: key to paint within a frame at p95, an animation at 60 frames a second
MAP_KEYS = {"cursor": ("right", "left"), "pan": ("L", "H"), "fit": ("z", "z")}
BROWSER_KEYS = {"right": "ArrowRight", "left": "ArrowLeft", "L": "Shift+L", "H": "Shift+H", "z": "z"}


def bench_map_server(folder: Path, runs: int) -> dict:
    """The viewer's host on the map: handle() of a cursor told and of a hover (a pan and a zoom send nothing), and the
    size of a `play`."""
    from fights.web.host import Session  # noqa: PLC0415
    from fights.web.replay import ReplayData, ReplayProgram  # noqa: PLC0415

    s = Session(ReplayProgram(ReplayData.load(folder)), SIZE)
    s.presenter.show(3)
    s.view_message()
    s.handle({"type": "key", "key": "m"})
    out: dict[str, list[float]] = {"cursor": [], "hover": [], "play_bytes": []}
    cells = sorted(s.presenter.maps["mapcells"].shade)[:2]
    for i in range(runs):
        x, y = cells[i % 2]
        for what, action in (("cursor", "cursor"), ("hover", "move")):
            t0 = time.perf_counter()
            s.handle({"type": "map", "id": "mapcells", "action": action, "x": x, "y": y})
            out[what].append(1000 * (time.perf_counter() - t0))
    s.handle({"type": "key", "key": "escape"})
    for _ in range(runs):
        s.handle({"type": "key", "key": "right"})
        out["play_bytes"] += [len(json.dumps(p)) for p in s.take_plays()]
        s.handle({"type": "key", "key": "left"})
    return {k: summary(v) for k, v in out.items() if v}


def bench_map_browser(folder: Path, runs: int) -> dict | None:
    """The viewer's map in Chromium: key to the next paint for a cursor move, a pan and the whole map's toggle, and
    the intervals between an animation's painted frames (Aida's step, entry 3 to 4, again and again)."""
    from playwright.sync_api import sync_playwright  # noqa: PLC0415

    out: dict[str, list[float]] = {}
    with sync_playwright() as p, Served(folder) as served:
        browser = chromium(p)
        if browser is None:
            return None
        page = browser.new_page(viewport=VIEWPORT)
        page.goto(served.url)
        page.wait_for_function("window.__fights && window.__fights.firstPaint !== null", timeout=30000)
        page.keyboard.press("ArrowLeft")  # entry 3: Aida's turn
        page.wait_for_function("window.__fights.keys.length >= 1", timeout=30000)
        page.keyboard.press("m")  # one key at a time: a sample is closed by the next paint
        page.wait_for_function("window.__fights.keys.length >= 2", timeout=30000)
        for what, keys in MAP_KEYS.items():
            start = page.evaluate("window.__fights.keys.length")
            for i in range(runs):
                page.keyboard.press(BROWSER_KEYS[keys[i % 2]])
                page.wait_for_function(f"window.__fights.keys.length >= {start + i + 1}", timeout=30000)
            out[what] = page.evaluate(f"window.__fights.keys.slice({start})")
        page.keyboard.press("Escape")
        for i in range(runs):
            page.keyboard.press("ArrowRight")
            page.wait_for_function(f"window.__fights.frames.length >= {i + 1}", timeout=30000)
            page.keyboard.press("ArrowLeft")
            page.wait_for_timeout(50)
        out["frames"] = page.evaluate("window.__fights.frames")
        browser.close()
    return {k: summary(v) for k, v in out.items() if v}


def bench_map(folder: Path, runs: int, work: Path) -> dict:
    """The map's rows (--map): the web host and Chromium, beside the budget."""
    return {
        "map_server": bench_map_server(folder, runs),
        "map_browser": bench_map_browser(folder, runs),
    }


# --------------------------------------------------------------------------- the fight screen (--fight)

FIGHT_KEYS = ("down", "t", "d", "x", "u")  # the list move, the next target, a dry run, an act, its undo
FIGHT_ROWS = {"down": "list_move", "t": "target", "d": "dry_run", "x": "act", "u": "undo"}
FIGHT_BROWSER_KEYS = {"down": "ArrowDown", "t": "t", "d": "d", "x": "x", "u": "u"}


def fight_setup(work: Path, n: int, *extra: str) -> object:
    """The fixture duo on the Night Alley side by side (seed 3, motion off), in a fight folder of its own."""
    from fights import fight as F  # noqa: PLC0415
    from fights.engine import resolve as R  # noqa: PLC0415
    from fights.present.fight import setup as FS  # noqa: PLC0415

    p = F.parser()
    args = p.parse_args([
        "Aida Grassi", "Zoie Ross", "--map", str(R.MAPS_PATH / "alley.json"), "--place", "Zoie Ross=2,5",
        "--place", "Aida Grassi=3,5", "--logs", str(work / f"fight{n}"), "--seed", "3", "--motion", "off",
        "--callouts", "off", *extra,
    ])  # fmt: skip
    F.apply_setting(p, args)
    F._apply_paths(p, args)  # noqa: SLF001  the command line's own step
    return FS.fight_setup(p, args)


def jab_first(fight: object) -> None:
    """The actor's action set to the jab, so `x` plays one and `u` takes it back."""
    fight.action_id = "jab"  # type: ignore[attr-defined]
    fight.actions.rebuild_actions()  # type: ignore[attr-defined]


def bench_fight_server(runs: int, work: Path) -> dict:
    """The web host's fight (FightPresenter in a Session at 160x45): start-up to the first view, then each key's
    handle() (the presenter, the view, its tree and the patch); an AI turn from the
    worker's result (WorkerDone) to its patch."""
    from fights.present.fight.screen import FightProgram  # noqa: PLC0415
    from fights.web.host import Session  # noqa: PLC0415

    out: dict[str, list[float]] = {"startup": [], "ai_turn": [], **{FIGHT_ROWS[k]: [] for k in FIGHT_KEYS}}
    out["patch_bytes"] = []
    for i in range(max(3, runs // 5)):
        setup = fight_setup(work, 200 + i)
        t0 = time.perf_counter()
        s = Session(FightProgram(setup), SIZE)
        s.view_message()
        out["startup"].append(1000 * (time.perf_counter() - t0))
    s = Session(FightProgram(fight_setup(work, 3)), SIZE)
    s.view_message()
    for _ in range(runs):
        for k in FIGHT_KEYS:
            if k == "x":
                jab_first(s.presenter)
                s.view_message()
            t0 = time.perf_counter()
            patch = s.handle({"type": "key", "key": k})
            out[FIGHT_ROWS[k]].append(1000 * (time.perf_counter() - t0))
            out["patch_bytes"].append(len(json.dumps(patch)))
    s = Session(FightProgram(fight_setup(work, 4, "--auto", "Zoie Ross", "--delay", "60")), SIZE)
    s.view_message()
    fp = s.presenter
    jobs: list = []
    fp.in_worker = lambda _name, job, done: jobs.append((job, done))  # the worker's job run here, untimed
    for _ in range(runs):
        fp.thinking = False
        fp.autoplay.cancel_auto()
        fp.autoplay.think(then="schedule")
        job, done = jobs.pop()
        got = job()
        t0 = time.perf_counter()
        done(got)  # the WorkerDone's call: the pick shown, the delay's timer set
        s.frame()  # its patch
        out["ai_turn"].append(1000 * (time.perf_counter() - t0))
    return {k: summary(v) for k, v in out.items() if v}


def bench_fight_browser(runs: int, work: Path) -> dict | None:
    """The fight in Chromium: start-up to the first paint, each key to the next paint (window.__fights)."""
    from playwright.sync_api import sync_playwright  # noqa: PLC0415

    from fights.present.fight.screen import FightProgram  # noqa: PLC0415

    count = iter(range(300, 10_000))
    out: dict[str, list[float]] = {"startup": []}
    with sync_playwright() as p, Served(None, lambda: FightProgram(fight_setup(work, next(count)))) as served:
        browser = chromium(p)
        if browser is None:
            return None
        for _ in range(max(3, runs // 5)):
            page = browser.new_page(viewport=VIEWPORT)
            page.goto(served.url)
            page.wait_for_function("window.__fights && window.__fights.firstPaint !== null", timeout=30000)
            out["startup"].append(page.evaluate("window.__fights.firstPaint"))
            page.close()
        page = browser.new_page(viewport=VIEWPORT)
        page.goto(served.url)
        page.wait_for_function("window.__fights && window.__fights.firstPaint !== null", timeout=30000)
        done = 0
        rows: dict[str, list[float]] = {FIGHT_ROWS[k]: [] for k in FIGHT_KEYS}
        for _ in range(runs):
            for k in FIGHT_KEYS:
                page.keyboard.press(FIGHT_BROWSER_KEYS[k])
                done += 1
                page.wait_for_function(f"window.__fights.keys.length >= {done}", timeout=30000)
                rows[FIGHT_ROWS[k]].append(page.evaluate(f"window.__fights.keys[{done - 1}]"))
        out |= rows
        browser.close()
    return {k: summary(v) for k, v in out.items() if v}


def bench_fight(runs: int, work: Path) -> dict:
    """The fight screen's rows (--fight): the web host and Chromium."""
    return {
        "fight_server": bench_fight_server(runs, work),
        "fight_browser": bench_fight_browser(runs, work),
    }


# --------------------------------------------------------------------------- tournaments and campaigns


def run_args(work: Path, n: int, *extra: str) -> object:
    """A tournament's or a campaign's command line over the benchmark's data, its logs in a folder of its own."""
    from fights import fight as F  # noqa: PLC0415

    p = F.parser()
    args = p.parse_args(["--logs", str(work / f"run{n}"), "--auto-place", "--delay", "0", "--motion", "off",
                         "--callouts", "off", "--seed", "7", *extra])  # fmt: skip
    F.apply_setting(p, args)
    F._apply_paths(p, args)  # noqa: SLF001  the command line's own step
    return p, args


def cup_state(work: Path, n: int, name: str = "Back Alley Cup") -> object:
    """A new tournament's state (seed 7), every fighter played by the player (no countdown, no AI turn)."""
    from fights.engine import tournament as T  # noqa: PLC0415
    from fights.present import tournament as PT  # noqa: PLC0415

    p, args = run_args(work, n, "--tournament", name)
    state = PT.start_tournament(p, args)
    for fid in state.fighters_in():
        state.set_control(fid, T.PLAYER)
    return state, args


def night_state(work: Path, n: int) -> object:
    """Fixture Night started with Aida Grassi and Wolf (the campaign screen, its slot screen)."""
    from fights.engine import campaign as C  # noqa: PLC0415
    from fights.engine import paths  # noqa: PLC0415
    from fights.present import campaign as PC  # noqa: PLC0415

    p, args = run_args(work, n, "--campaign", "Fixture Night")
    record = PC.campaign_record(p, args)
    picks = [C.entry(e, paths.DATA) for e in ({"sheet": "fighters/aida_grassi.json"}, {"creature": "wolf"})]
    return C.CampaignState.start(work / f"camp{n}", record, picks), args


def bench_runs_server(runs: int, work: Path) -> dict:
    """The same on the web host: a Session's start-up to its first view, each key's handle() to its patch."""
    from fights.present import campaign as PC  # noqa: PLC0415
    from fights.present import tournament as PT  # noqa: PLC0415
    from fights.web.host import Session  # noqa: PLC0415

    out: dict[str, list[float]] = {k: [] for k in CT_ROWS}
    count = iter(range(2000, 100_000))

    def timed(row: str, fn: object) -> object:
        t0 = time.perf_counter()
        got = fn()
        out[row].append(1000 * (time.perf_counter() - t0))
        return got

    def opened(flow: object) -> Session:
        s = Session(flow, SIZE)
        s.view_message()
        return s

    for _ in range(runs):
        state, args = cup_state(work, next(count))
        s = timed("bracket_startup", lambda: opened(PT.TournamentFlow(state, args)))
        timed("bracket_a", lambda: s.handle({"type": "key", "key": "a"}))
        timed("match_start", lambda: s.handle({"type": "key", "key": "enter"}))
        s.presenter.close()
        robin, args = cup_state(work, next(count), "Round Robin Cup")
        s = timed("bracket_startup_rr", lambda: opened(PT.TournamentFlow(robin, args)))
        timed("bracket_right", lambda: s.handle({"type": "key", "key": "right"}))
        camp, args = night_state(work, next(count))
        s = timed("campaign_startup", lambda: opened(PC.CampaignFlow(camp, args)))
        timed("slot_screen", lambda: s.handle({"type": "key", "key": "enter"}))
    return {k: summary(v) for k, v in out.items() if v}


def bench_runs_browser(runs: int, work: Path) -> dict | None:
    """The same in Chromium: start-up to the first paint, a key to the next paint (window.__fights)."""
    from playwright.sync_api import sync_playwright  # noqa: PLC0415

    from fights.present import campaign as PC  # noqa: PLC0415
    from fights.present import tournament as PT  # noqa: PLC0415

    out: dict[str, list[float]] = {k: [] for k in CT_ROWS}
    count = iter(range(3000, 100_000))

    def cup() -> object:
        state, args = cup_state(work, next(count))
        return PT.TournamentFlow(state, args)

    def robin() -> object:
        state, args = cup_state(work, next(count), "Round Robin Cup")
        return PT.TournamentFlow(state, args)

    def night() -> object:
        state, args = night_state(work, next(count))
        return PC.CampaignFlow(state, args)

    plans = (
        (cup, "bracket_startup", (("a", "bracket_a"), ("Enter", "match_start"))),
        (robin, "bracket_startup_rr", (("ArrowRight", "bracket_right"),)),
        (night, "campaign_startup", (("Enter", "slot_screen"),)),
    )
    with sync_playwright() as p:
        browser = chromium(p)
        if browser is None:
            return None
        for make, row, keys in plans:
            with Served(None, make) as served:
                for _ in range(runs):
                    page = browser.new_page(viewport=VIEWPORT)
                    page.goto(served.url)
                    page.wait_for_function("window.__fights && window.__fights.firstPaint !== null", timeout=30000)
                    out[row].append(page.evaluate("window.__fights.firstPaint"))
                    done = 0
                    for key, key_row in keys:
                        if key_row in VIEW_ROWS:  # a new screen: a view, not a patch (the hooks time patches)
                            views = page.evaluate("window.__fights.views")
                            t0 = page.evaluate("performance.now()")
                            page.keyboard.press(key)
                            page.wait_for_function(f"window.__fights.views > {views}", timeout=30000, polling="raf")
                            out[key_row].append(page.evaluate("performance.now()") - t0)
                            continue
                        page.keyboard.press(key)
                        done += 1
                        page.wait_for_function(f"window.__fights.keys.length >= {done}", timeout=30000)
                        out[key_row].append(page.evaluate(f"window.__fights.keys[{done - 1}]"))
                    page.close()
        browser.close()
    return {k: summary(v) for k, v in out.items() if v}


VIEW_ROWS = ("match_start", "slot_screen")  # a key that opens a screen: timed to the view's paint (a frame's grain)
CT_ROWS = ("bracket_startup", "bracket_a", "bracket_startup_rr", "bracket_right", "match_start", "campaign_startup",
           "slot_screen")  # fmt: skip


def bench_runs(runs: int, work: Path) -> dict:
    """The runs' rows (--campaign-tournament): the web host and Chromium."""
    return {
        "runs_server": bench_runs_server(runs, work),
        "runs_browser": bench_runs_browser(runs, work),
    }


# --------------------------------------------------------------------------- the world (web-world)

WORLD_ROWS = ("world_startup", "world_cursor", "world_move", "world_trade", "world_dm", "peace_startup", "peace_step")
WORLD_KEYS = (("right", "world_cursor"), ("enter", "world_move"), ("r", "world_trade"), ("escape", None),
              ("D", "world_dm"))  # fmt: skip
WORLD_VIEW_ROWS = ("world_trade",)  # a dialog pushed: a view, timed to its paint


def world_chronicle(work: Path, n: int) -> object:
    """A new chronicle of Ashford with Aida Grassi and Pete Rammer (the trade panel needs two)."""
    from fights.engine import campaign as C  # noqa: PLC0415
    from fights.engine import paths  # noqa: PLC0415
    from fights.engine import world as W  # noqa: PLC0415

    world = W.load_world(paths.DATA / "worlds" / "ashford.json")
    picks = [C.entry({"sheet": f"fighters/{s}.json"}, paths.DATA) for s in ("aida_grassi", "pete_rammer")]
    return W.Chronicle.start(work / f"world{n}", world, picks, seed=1)


def peace_fight(work: Path, n: int) -> object:
    """tests/tavern.py's chronicle entered in peace: its PeaceFight."""
    from fights.engine import world as W  # noqa: PLC0415
    from fights.present.world import loop as WL  # noqa: PLC0415
    from tavern import at_the_tavern  # noqa: PLC0415

    chron = at_the_tavern(work / f"tavern{n}", folder=work / f"tavern{n}" / "logs" / "2026-11-02_201500_chronicle")
    _, args = run_args(work, n)
    here = W.entry_at(chron.state, chron.world)
    chron.do(WL.enter_command(chron, here["id"], ("peace",)))
    return WL.place_fight(chron, args)


def bench_world_server(runs: int, work: Path) -> dict:
    """The same on the web host: a Session's start-up to its first view, each key's handle() to its frame."""
    from fights.present.campaign import TITLE  # noqa: PLC0415, F401  the presenters loaded before the clock
    from fights.present.world.screen import WorldProgram, WorldScreen  # noqa: PLC0415
    from fights.web.host import Session  # noqa: PLC0415

    out: dict[str, list[float]] = {k: [] for k in WORLD_ROWS}
    count = iter(range(2000, 100_000))

    class One:
        TITLE, SUB_TITLE, HELP_GROUP, BINDINGS = "Brawl", "", None, ()

        def __init__(self, presenter: object) -> None:
            self.presenter = presenter

        def first(self) -> object:
            return self.presenter

        def next(self, _value: object) -> None:
            return None

    def timed(row: str | None, fn: object) -> object:
        t0 = time.perf_counter()
        got = fn()
        if row:
            out[row].append(1000 * (time.perf_counter() - t0))
        return got

    def opened(program: object) -> Session:
        s = Session(program, SIZE)
        s.view_message()
        return s

    for _ in range(runs):
        chron = world_chronicle(work, next(count))
        s = timed("world_startup", lambda chron=chron: opened(WorldProgram(WorldScreen(chron))))
        for key, row in WORLD_KEYS:
            timed(row, lambda s=s, key=key: s.handle({"type": "key", "key": key}))
        fight = peace_fight(work, next(count))
        s = timed("peace_startup", lambda fight=fight: opened(One(fight)))
        timed("peace_step", lambda s=s: s.handle({"type": "key", "key": "Y"}))
        fight.close()
    return {k: summary(v) for k, v in out.items() if v}


def bench_world_browser(runs: int, work: Path) -> dict | None:
    """The world screen in Chromium: start-up to the first paint, a key to the next paint (window.__fights)."""
    from playwright.sync_api import sync_playwright  # noqa: PLC0415

    from fights.present.world.screen import WorldProgram, WorldScreen  # noqa: PLC0415

    out: dict[str, list[float]] = {k: [] for k in WORLD_ROWS}
    count = iter(range(3000, 100_000))
    keys = (("ArrowRight", "world_cursor"), ("Enter", "world_move"), ("r", "world_trade"), ("Escape", None),
            ("D", "world_dm"))  # fmt: skip
    with sync_playwright() as p:
        browser = chromium(p)
        if browser is None:
            return None
        with Served(None, lambda: WorldProgram(WorldScreen(world_chronicle(work, next(count))))) as served:
            for _ in range(runs):
                page = browser.new_page(viewport=VIEWPORT)
                page.goto(served.url)
                page.wait_for_function("window.__fights && window.__fights.firstPaint !== null", timeout=30000)
                out["world_startup"].append(page.evaluate("window.__fights.firstPaint"))
                done = 0
                for key, row in keys:
                    if row in WORLD_VIEW_ROWS or row is None:
                        views = page.evaluate("window.__fights.views")
                        t0 = page.evaluate("performance.now()")
                        page.keyboard.press(key)
                        page.wait_for_function(f"window.__fights.views > {views}", timeout=30000, polling="raf")
                        if row:
                            out[row].append(page.evaluate("performance.now()") - t0)
                        continue
                    page.keyboard.press(key)
                    done += 1
                    page.wait_for_function(f"window.__fights.keys.length >= {done}", timeout=30000)
                    out[row].append(page.evaluate(f"window.__fights.keys[{done - 1}]"))
                page.close()
        browser.close()
    return {k: summary(v) for k, v in out.items() if v}


def bench_world(runs: int, work: Path) -> dict:
    """The world's rows (--world): the web host and Chromium."""
    return {
        "world_server": bench_world_server(runs, work),
        "world_browser": bench_world_browser(runs, work),
    }


# --------------------------------------------------------------------------- the start menu


def start_menu_kw(work: Path) -> dict:
    """The start menu's folders over the benchmark's data, its logs in `work`."""
    from fights import fight as F  # noqa: PLC0415
    from fights.engine import resolve as R  # noqa: PLC0415

    return {
        "logs": work / "start-logs",
        "fighters": F.FIGHTERS_PATH,
        "scenarios": R.SCENARIOS_PATH,
        "tournaments": R.TOURNAMENTS_PATH,
    }


def bench_start(runs: int, work: Path) -> dict:
    """The start menu: start-up and `down` in the New list on the web host, server and browser."""
    from fights.present.start.screens import StartMenu  # noqa: PLC0415
    from fights.web.host import Session  # noqa: PLC0415

    kw = start_menu_kw(work)
    server: dict[str, list[float]] = {"startup": [], "key": []}
    for _ in range(runs):
        t0 = time.perf_counter()
        session = Session(StartMenu(**kw, only_menu=True), SIZE)
        session.view_message()
        server["startup"].append(1000 * (time.perf_counter() - t0))
    session.handle({"type": "key", "key": "n"})
    for i in range(runs):
        t0 = time.perf_counter()
        session.handle({"type": "key", "key": "down" if i % 2 == 0 else "up"})
        server["key"].append(1000 * (time.perf_counter() - t0))
    out = {"web_server": {k: summary(v) for k, v in server.items()}}
    browser = bench_start_browser(runs, kw)
    if browser is not None:
        out["web_browser"] = browser
    return out


def bench_start_browser(runs: int, kw: dict) -> dict | None:
    """The web start menu in Chromium: start-up to the first paint, `down` / `up` in the New list to the next paint."""
    from playwright.sync_api import sync_playwright  # noqa: PLC0415

    from fights.present.start.screens import StartMenu  # noqa: PLC0415

    out: dict[str, list[float]] = {"startup": [], "key": [], "key_frame": []}
    with sync_playwright() as p, Served(None, lambda: StartMenu(**kw, only_menu=True)) as served:
        browser = chromium(p)
        if browser is None:
            return None
        for _ in range(runs):
            page = browser.new_page(viewport=VIEWPORT)
            page.goto(served.url)
            page.wait_for_function("window.__fights && window.__fights.firstPaint !== null", timeout=30000)
            out["startup"].append(page.evaluate("window.__fights.firstPaint"))
            page.close()
        page = browser.new_page(viewport=VIEWPORT)
        page.goto(served.url)
        page.wait_for_function("window.__fights && window.__fights.firstPaint !== null", timeout=30000)
        page.keyboard.press("n")
        page.wait_for_function("window.__fights.views >= 2", timeout=30000)
        page.evaluate("window.__fights.keys.length = 0; window.__fights.keyFrames.length = 0")
        for i in range(runs):
            page.keyboard.press("ArrowDown" if i % 2 == 0 else "ArrowUp")
            page.wait_for_function(f"window.__fights.keys.length >= {i + 1}", timeout=30000)
        out["key"] = page.evaluate("window.__fights.keys")
        out["key_frame"] = page.evaluate("window.__fights.keyFrames")
        browser.close()
    return {k: summary(v) for k, v in out.items()}


# --------------------------------------------------------------------------- the editor (web-editor-records)

EDITOR_SIZE = (200, 50)
EDITOR_STEPS = ("startup", "tree_down", "typed", "section", "sheet", "tab")


def editor_data(work: Path) -> Path:
    """The editor's folders: copies of the fixture data in `work` (test_editor's `data` fixture's layout)."""
    from fights.engine import paths  # noqa: PLC0415

    d = work / "editor"
    if d.exists():
        shutil.rmtree(d)
    shutil.copytree(paths.DATA / "common" / "actions", d / "common_actions")
    shutil.copytree(paths.DATA / "common" / "creatures", d / "common_creatures")
    shutil.copytree(paths.DATA / "common" / "objects", d / "objects")
    shutil.copytree(paths.DATA / "fighters", d / "fighters")
    (d / "refs" / "common_actions").mkdir(parents=True)
    for k in ("maps", "scenarios", "tiles", "tournaments", "campaigns", "worlds"):
        shutil.copytree(paths.DATA / k, d / k)
    (d / "logs").mkdir()
    return d


def editor_folders(d: Path) -> tuple[list, dict]:
    """EditorModel's arguments over `d`."""
    args = [d / "common_actions", d / "common_creatures", d / "fighters", d / "refs" / "common_actions", d / "maps"]
    kw = {"scenarios": d / "scenarios", "objects": d / "objects", "tilesets": d / "tiles", "logs": d / "logs",
          "tournaments": d / "tournaments", "campaigns": d / "campaigns", "worlds": d / "worlds"}  # fmt: skip
    return args, kw


def bench_editor(runs: int, work: Path) -> dict:
    """The editor: the web host's Session and Chromium (see the module's docstring)."""
    from fights.present.editor import presenter as EP  # noqa: PLC0415

    EP.EditorPresenter.compute_rating = lambda self: None  # the figures' workers aren't what is measured
    EP.EditorPresenter.compute_stats = lambda self: None
    d = editor_data(work)
    out = {"editor_server": bench_editor_server(runs, d)}
    browser = bench_editor_browser(runs, d)
    if browser is not None:
        out["editor_browser"] = browser
    return out | bench_editor_maps(runs, editor_data(d.parent))


def bench_editor_server(runs: int, d: Path) -> dict:
    """The web host: a Session's handle() (and frame()) of each step."""
    from fights.present import events as EV  # noqa: PLC0415
    from fights.present.editor import presenter as EP  # noqa: PLC0415
    from fights.present.editor.model import EditorModel  # noqa: PLC0415
    from fights.web.host import Session  # noqa: PLC0415

    args, kw = editor_folders(d)
    times: dict[str, list[float]] = {k: [] for k in EDITOR_STEPS}

    def timed(name: str, fn: object) -> None:
        t0 = time.perf_counter()
        fn()  # type: ignore[operator]
        times[name].append(1000 * (time.perf_counter() - t0))

    for _ in range(runs):
        holder: dict = {}

        def startup() -> None:
            holder["s"] = Session(EP.EditorProgram(EditorModel(*args, **kw)), EDITOR_SIZE)
            holder["s"].view_message()

        timed("startup", startup)
        s = holder["s"]
        p = s.presenter
        timed("tree_down", lambda: s.handle({"type": "key", "key": "down"}))
        p.focused = "f-name"
        s.frame()
        timed("typed", lambda: s.handle({"type": "text", "text": "x"}))
        p.focused = "sec-requirements"
        s.frame()
        timed("section", lambda: s.handle({"type": "key", "key": "enter"}))
        pete = next(o for o in p.model.owners if o.scope == "sheet" and o.label == "Pete Rammer")
        p.expanded["tree"].add("group:sheet")
        timed("sheet", lambda: (p.handle(EV.NodeHighlighted("tree", f"owner:{pete.key}")), s.frame()))
        p.focused = "tree"
        s.frame()
        timed("tab", lambda: s.handle({"type": "key", "key": "n"}))
        p.focused = "tree"
        s.frame()
        timed("tab", lambda: s.handle({"type": "key", "key": "F"}))
    return {k: summary(v) for k, v in times.items() if v}


def editor_tabs(args: list, kw: dict) -> tuple[int, int]:
    """Tabs from the form (`t`, `F`) to the first action's `name` field, then from there to the Requirements title."""
    from present import Harness  # noqa: PLC0415

    from fights.present.editor import presenter as EP  # noqa: PLC0415
    from fights.present.editor.model import EditorModel  # noqa: PLC0415

    h = Harness(EP.EditorProgram(EditorModel(*args, **kw)), EDITOR_SIZE)
    h.press("t", "F")
    counts = []
    for want in ("f-name", "sec-requirements"):
        n = 0
        while h.focused != want:
            h.press("tab")
            n += 1
            if n > 100:  # noqa: PLR2004  a form's fields
                msg = f"no {want} on Tab"
                raise SystemExit(msg)
        counts.append(n)
    return counts[0], counts[1]


def bench_editor_browser(runs: int, d: Path) -> dict | None:
    """Chromium: start-up to the first paint, `down` / `up` in the tree and `n` / `F` to the next paint."""
    from playwright.sync_api import sync_playwright  # noqa: PLC0415

    from fights.present.editor import presenter as EP  # noqa: PLC0415
    from fights.present.editor.model import EditorModel  # noqa: PLC0415

    args, kw = editor_folders(d)
    out: dict[str, list[float]] = {"startup": [], "tree_key": [], "tab_key": [], "typed": [], "section": []}
    viewport = {"width": math.ceil(EDITOR_SIZE[0] * CELL_CSS[0]), "height": math.ceil(EDITOR_SIZE[1] * CELL_CSS[1])}
    with sync_playwright() as p, Served(None, lambda: EP.EditorProgram(EditorModel(*args, **kw))) as served:
        browser = chromium(p)
        if browser is None:
            return None
        url = served.url.replace(f"cols={SIZE[0]}&rows={SIZE[1]}", f"cols={EDITOR_SIZE[0]}&rows={EDITOR_SIZE[1]}")
        for _ in range(runs):
            page = browser.new_page(viewport=viewport)
            page.goto(url)
            page.wait_for_function("window.__fights && window.__fights.firstPaint !== null", timeout=30000)
            out["startup"].append(page.evaluate("window.__fights.firstPaint"))
            page.close()
        page = browser.new_page(viewport=viewport)
        page.goto(url)
        page.wait_for_function("window.__fights && window.__fights.firstPaint !== null", timeout=30000)
        for name, keys in (("tree_key", ("ArrowDown", "ArrowUp")), ("tab_key", ("n", "Escape"))):
            page.evaluate("window.__fights.keys.length = 0")
            for i in range(2 * runs if name == "tab_key" else runs):
                page.keyboard.press(keys[i % 2])  # `n` to the JSON's text, Esc (a key it sends on) back to the tree
                page.wait_for_function(f"window.__fights.keys.length >= {i + 1}", timeout=30000)
                page.wait_for_timeout(200)
            got = page.evaluate("window.__fights.keys")
            out[name] = got[::2] if name == "tab_key" else got
        # a character typed in the `name` field, then `enter` on the closed Requirements section (open, closed...)
        to_name, to_section = editor_tabs(args, kw)
        for key in ("t", "F", *(["Tab"] * to_name)):
            page.keyboard.press(key)
            page.wait_for_timeout(150)
        for name, keys in (("typed", ("x",)), ("section", ("Enter",))):
            if name == "section":
                for _ in range(to_section):
                    page.keyboard.press("Tab")
                    page.wait_for_timeout(150)
            page.evaluate("window.__fights.keys.length = 0")
            for i in range(runs):
                page.keyboard.press(keys[0])
                page.wait_for_function(f"window.__fights.keys.length >= {i + 1}", timeout=30000)
                page.wait_for_timeout(200)
            out[name] = page.evaluate("window.__fights.keys")
        browser.close()
    return {k: summary(v) for k, v in out.items() if v}


# --------------------------------------------------------------------------- the editor's map side (web-editor-maps)

MAP_STEPS = ("open_alley", "painter_key", "stroke", "outline", "tile_key")
ALLEY = "Night Alley"


def bench_editor_maps(runs: int, d: Path) -> dict:
    """The map side's rows: the web host's Session and Chromium (see the docstring)."""
    out = {"maps_server": bench_maps_server(runs, d)}
    browser = bench_maps_browser(runs, d)
    if browser is not None:
        out["maps_browser"] = browser
    return out


def bench_maps_server(runs: int, d: Path) -> dict:
    """The web host: a Session's handle() of each step (opening Night Alley: its highlight and the frame)."""
    from fights.present import events as EV  # noqa: PLC0415
    from fights.present.editor import presenter as EP  # noqa: PLC0415
    from fights.present.editor.model import EditorModel  # noqa: PLC0415
    from fights.web.host import Session  # noqa: PLC0415

    args, kw = editor_folders(d)
    times: dict[str, list[float]] = {k: [] for k in MAP_STEPS}

    def timed(name: str, fn: object) -> None:
        t0 = time.perf_counter()
        fn()  # type: ignore[operator]
        times[name].append(1000 * (time.perf_counter() - t0))

    for _ in range(runs):
        s = Session(EP.EditorProgram(EditorModel(*args, **kw)), EDITOR_SIZE)
        s.view_message()
        p = s.presenter
        alley = next(m for m in p.model.maps if m.name == ALLEY)
        timed("open_alley", lambda: (p.handle(EV.NodeHighlighted("tree", f"map:{alley.source.path}")), s.frame()))
        p.focused = "painter"
        p.map_area.glyph = "#"
        s.frame()
        for key in ("right", "left", "right", "left"):
            timed("painter_key", lambda key=key: s.handle({"type": "key", "key": key}))
        for _ in range(2):
            s.handle({"type": "key", "key": "right"})
            timed("stroke", lambda: s.handle({"type": "key", "key": "space"}))
        for _ in range(2):
            timed("outline", lambda: s.handle({"type": "key", "key": "o"}))
        dark = next(t for t in p.model.tilesets if t.name == "dark")
        p.handle(EV.NodeHighlighted("tree", f"tileset:{dark.source.path}"))
        p.focused = "ts-tiles"
        s.frame()
        for key in ("down", "up", "down", "up"):
            timed("tile_key", lambda key=key: s.handle({"type": "key", "key": key}))
    return {k: summary(v) for k, v in times.items() if v}


def opened_on(args: list, kw: dict, kind: str, name: str, focus: str) -> object:
    """A program factory: the editor with the map or tileset `name` open and `focus` focused once it is up."""
    from fights.present import events as EV  # noqa: PLC0415
    from fights.present.editor import presenter as EP  # noqa: PLC0415
    from fights.present.editor.model import EditorModel  # noqa: PLC0415

    def make() -> object:
        program = EP.EditorProgram(EditorModel(*args, **kw))
        ed = program.first()
        mounted = ed.mounted

        def opened() -> None:
            mounted()
            docs = ed.model.maps if kind == "map" else ed.model.tilesets
            doc = next(x for x in docs if x.name == name)
            ed.handle(EV.NodeHighlighted("tree", f"{kind}:{doc.source.path}"))
            ed.focused = focus
            ed.map_area.glyph = "#"

        ed.mounted = opened
        return program

    return make


def bench_maps_browser(runs: int, d: Path) -> dict | None:
    """Chromium: the painter's `right` / `left`, a stroke, an outline's presses, the tile list's `down` / `up`."""
    from playwright.sync_api import sync_playwright  # noqa: PLC0415

    args, kw = editor_folders(d)
    out: dict[str, list[float]] = {}
    viewport = {"width": math.ceil(EDITOR_SIZE[0] * CELL_CSS[0]), "height": math.ceil(EDITOR_SIZE[1] * CELL_CSS[1])}
    cases = (
        ("map", ALLEY, "painter", (("painter_key", ("ArrowRight", "ArrowLeft")), ("stroke", (" ", "ArrowRight")), ("outline", ("o",)))),
        ("tileset", "dark", "ts-tiles", (("tile_key", ("ArrowDown", "ArrowUp")),)),
    )  # fmt: skip
    with sync_playwright() as p:
        browser = chromium(p)
        if browser is None:
            return None
        for kind, name, focus, rows in cases:
            with Served(None, opened_on(args, kw, kind, name, focus)) as served:
                url = served.url.replace(
                    f"cols={SIZE[0]}&rows={SIZE[1]}", f"cols={EDITOR_SIZE[0]}&rows={EDITOR_SIZE[1]}"
                )
                page = browser.new_page(viewport=viewport)
                page.goto(url)
                page.wait_for_function("window.__fights && window.__fights.firstPaint !== null", timeout=30000)
                page.wait_for_timeout(300)
                for row, keys in rows:
                    page.evaluate("window.__fights.keys.length = 0")
                    for i in range(max(2, runs) * 2):
                        page.keyboard.press(keys[i % len(keys)])
                        page.wait_for_function(f"window.__fights.keys.length >= {i + 1}", timeout=30000)
                        page.wait_for_timeout(150)
                    got = page.evaluate("window.__fights.keys")
                    out[row] = got[::2] if row == "stroke" else got  # a stroke's, not the cursor's after it
                page.close()
        browser.close()
    return {k: summary(v) for k, v in out.items() if v}






# --------------------------------------------------------------------------- many marks (--marks)

MANY_MARKS = 3000  # the marks on the floor (stacking-marks: a long, bloody fight's)


def bench_marks(runs: int, work: Path) -> dict:
    """A fight with MANY_MARKS marks in a `layers` Session: a mark added and a new round, each to its patch."""
    from fights.engine import resolve as R  # noqa: PLC0415
    from fights.present.fight.screen import FightProgram  # noqa: PLC0415
    from fights.web.host import Session  # noqa: PLC0415

    s = Session(FightProgram(fight_setup(work, 7)), SIZE)
    s.set_layers(on=True)
    s.view_message()
    fp = s.presenter
    grid = fp.grid
    floor = [c for c in grid["cells"] if not R.blocking(grid, c)]
    marks = tuple(
        {"at": floor[i % len(floor)], "kind": "drip", "seed": i, "dir": (1, 0), "round": 1} for i in range(MANY_MARKS)
    )
    fp.session.state = fp.session.state.replace(marks=marks, scenario={"round": 1})
    fp.board.refresh_map()
    s.frame()
    out: dict[str, list[float]] = {"mark_added": [], "new_round": [], "mark_bytes": [], "round_bytes": []}
    for i in range(runs):
        cell = floor[(7 * i) % len(floor)]
        spray = {"at": cell, "kind": "spray", "seed": 10_000 + i, "dir": (1, 0), "round": 1 + i}
        fp.session.state = fp.session.state.replace(marks=(*fp.session.state.marks, spray))
        t0 = time.perf_counter()
        fp.board.refresh_map()
        patch = s.frame()
        out["mark_added"].append(1000 * (time.perf_counter() - t0))
        out["mark_bytes"].append(len(json.dumps(patch)))
        fp.session.state = fp.session.state.replace(scenario={"round": 2 + i})
        t0 = time.perf_counter()
        fp.board.refresh_map()
        patch = s.frame()
        out["new_round"].append(1000 * (time.perf_counter() - t0))
        out["round_bytes"].append(len(json.dumps(patch)))
    s.presenter.close()  # its log let go of (the scratch folder goes)
    return {"marks_server": {k: summary(v) for k, v in out.items() if v}}


# --------------------------------------------------------------------------- the command line


def main(argv: list[str] | None = None) -> int:
    """Run the measurements and print them; returns the exit code."""
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("-n", "--runs", type=int, default=50, help="runs per measurement (default 50)")
    p.add_argument("--only", choices=("server", "browser", "web", "start"), help="one side only")
    p.add_argument("--out", type=Path, default=SCRATCH / "bench_ui.json", help="the JSON of the results")
    p.add_argument("--shipped", action="store_true", help=bench_data.SHIPPED_HELP)
    p.add_argument("--map", action="store_true", help="the map's rows only")
    p.add_argument("--fight", action="store_true", help="the fight screen's rows only")
    p.add_argument(
        "--campaign-tournament", action="store_true", help="the bracket's, a match's and the campaign's rows only"
    )
    p.add_argument("--world", action="store_true", help="the world screen's and a peaceful place's rows only")
    p.add_argument("--editor", action="store_true", help="the editor's rows only")
    p.add_argument("--marks", action="store_true", help="the many-marks rows only (the web host, stacking-marks)")
    args = p.parse_args(argv)
    SCRATCH.mkdir(parents=True, exist_ok=True)
    results: dict = {"size": list(SIZE), "runs": args.runs}
    with tempfile.TemporaryDirectory(prefix="fights_bench_ui_") as tmp:
        work = Path(tmp)
        folder = make_fight(work)
        if args.map:
            results |= bench_map(folder, args.runs, work)
            args.only = "map"
        if args.fight:
            results |= bench_fight(args.runs, work)
            args.only = "fight"
        if args.campaign_tournament:
            results |= bench_runs(args.runs, work)
            args.only = "runs"
        if args.world:
            results |= bench_world(args.runs, work)
            args.only = "world"
        if args.editor:
            results |= bench_editor(args.runs, work)
            args.only = "editor"
        if args.marks:
            results |= bench_marks(args.runs, work)
            args.only = "marks"
        if args.only in (None, "server", "web"):
            results["server"] = bench_server(folder, args.runs)
        if args.only in (None, "browser", "web"):
            results["browser"] = bench_browser(folder, args.runs)
        if args.only in (None, "start"):
            for side, found in bench_start(args.runs, work).items():
                results[f"start_{side}"] = found
    for side, found in results.items():
        if isinstance(found, dict):
            for what, s in found.items():
                unit = "B " if what.endswith("_bytes") else "ms"
                budget = "" if unit == "B " else f"   budget {KEY_BUDGET:5.1f} ms at p95"
                print(
                    f"{side:18} {what:11} median {s['median']:8.2f} {unit}   p95 {s['p95']:8.2f} {unit}   (n={s['n']})"
                    + budget
                )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
