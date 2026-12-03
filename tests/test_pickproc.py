"""The pick process (ai-pick-process): the fight screen's picks computed in a process of their own, unchanged.

The scenarios of the ai-pick-process spec and the fight-ai one it changes. One pick process serves the module (spawning
is the slow part), started with two playout workers inside it (FIGHTS_AI_JOBS=2 while it starts, so the worker's own
pool comes up behind it) and in the check mode (FIGHTS_AI_CHECK_CACHE=1), and closed at the module's end. The fights
run on the presenter harness (a worker runs when the test runs the workers); conftest keeps the switch off
(FIGHTS_AI_PROCESS=0), so a test hands the module's process to the fight screen through `pickproc._SHARED`.
"""

from __future__ import annotations

import os
import signal
import sys
import threading
import time
from pathlib import Path

import pytest

from fights.engine import ai as AI
from fights.engine import pickproc, playpool
from fights.engine import resolve as R
from fights.present.fight import auto as AP

sys.path.insert(0, str(Path(__file__).parent))

import bench_grid  # noqa: E402  (tests/ on the path first: the big scene's builder)
from test_ai_cache import BIG, QUICK  # noqa: E402  (after the path, as above)
from test_ai_stream import DELAY, fight_commands, start, two_fights, wolves  # noqa: E402  (the stream's harness fights)

pytestmark = pytest.mark.timeout(240)


@pytest.fixture(scope="module")
def proc():
    old = {k: os.environ.get(k) for k in (AI.CHECK_ENV, playpool.JOBS_ENV)}
    os.environ[AI.CHECK_ENV] = "1"  # the worker (and its pool) inherit both when they start
    os.environ[playpool.JOBS_ENV] = "2"
    try:
        p = pickproc.PickProcess()
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    try:
        yield p
    finally:
        p.close()


@pytest.fixture
def screen_uses(monkeypatch):
    """Hand a pick process (or none) to the fight screen, as pickproc.shared() and ready() would."""

    def use(p):
        monkeypatch.setattr(pickproc, "_SHARED", p)
        monkeypatch.setattr(pickproc, "_FAILED", p is None)

    return use


@pytest.fixture(scope="module")
def big(tmp_path_factory):
    grid = bench_grid.big_map(tmp_path_factory.mktemp("big") / "field.json")
    return bench_grid.big_scene(BIG, grid), grid


class Spy:
    """AI.suggest() in this process, counted (`calls`)."""

    def __init__(self, monkeypatch) -> None:
        self.real, self.calls = AI.suggest, 0
        monkeypatch.setattr(AI, "suggest", self)

    def __call__(self, *args, **kw):
        self.calls += 1
        return self.real(*args, **kw)


def ranking(ranked: list[dict]) -> list:
    """A suggestion as plain data: action, target and the others by id, cells, score, notes and marks."""

    def ref(c):
        return R.fid(c) if c is not None else None

    return [
        (
            r["action"]["id"],
            ref(r["target"]),
            ref(r.get("compel_target")),
            tuple(ref(t) for t in r.get("targets") or ()),
            r.get("to"),
            r.get("away"),
            r.get("land"),
            r["score"],
            r.get("note"),
            bool(r.get("cut")),
            bool(r.get("simulated")),
            bool(r.get("tied")),
        )
        for r in ranked
    ]


def args(grid, budget=QUICK) -> dict:
    return {"env": set(), "grid": grid, "budget": budget}


def in_process(actor, chars, grid, budget=QUICK) -> list[dict]:
    return AI.suggest(actor, chars, **args(grid, budget), repeats=AI.Repeats.counted(R.fid(actor), (), ()))


def worker_pool(p) -> tuple[bool, int]:
    """Whether the pick process's playout pool is up, and how many playout tasks it played."""
    return p.executor.submit(pickproc.worker_pool_state).result()


# ------------------------------------------------------------------ fight-screen picks run in a pick process


def test_a_pick_leaves_the_screens_process(proc, screen_uses, make_char, monkeypatch):
    screen_uses(proc)
    spy = Spy(monkeypatch)
    app, h = start(wolves(make_char, "Wolf 1", "Luz"), auto={"Wolf 1"}, streams=False)
    sent = proc.sent
    h.run_workers()
    assert app.actor["name"] == "Wolf 1" and app.auto_best is not None
    assert proc.sent == sent + 1 and proc.done >= 1
    assert spy.calls == 0  # nothing computed in this process


def test_the_suggest_key_never_waits_for_start_up(make_char, monkeypatch):
    monkeypatch.setenv(pickproc.PROCESS_ENV, "1")  # on, and still starting: none is up yet
    monkeypatch.setattr(pickproc, "_SHARED", None)
    monkeypatch.setattr(pickproc, "_FAILED", False)

    def no_start():
        raise AssertionError("the suggest key started the pick process")

    monkeypatch.setattr(pickproc, "PickProcess", no_start)
    spy = Spy(monkeypatch)
    app, h = start(wolves(make_char, "Wolf 1", "Luz"), auto=set(), streams=False)
    h.run_workers()
    assert app.actor["name"] == "Wolf 1"
    assert app.action_ai_suggest(quiet=True) is not None
    assert spy.calls == 1  # computed here, at once


def test_a_busy_process_is_not_ready(proc, screen_uses):
    screen_uses(proc)
    assert pickproc.ready() is proc
    proc.running += 1  # a pick of the stream's under way: the suggest key would queue behind it
    try:
        assert pickproc.ready() is None
    finally:
        proc.running -= 1


# ------------------------------------------------------------------ a pick from the process equals the pick in-process


def test_same_ranking(proc, big):
    """A pruned FIGHT suggestion in the 30-fighter scene: through the process (its pool plays the playouts) and here."""
    chars, grid = big
    actor = chars[0]
    _, played = worker_pool(proc)
    got = proc.suggest(R.fid(actor), chars, args(grid), ((), ()), cache=None)
    assert got is not None
    assert ranking(got) == ranking(in_process(actor, chars, grid))
    up, now = worker_pool(proc)
    assert up and now >= played + QUICK.top  # the process's own pool played the playouts
    assert playpool.ready() is None  # and none was started here


def test_the_callers_own_objects(proc, make_char, monkeypatch):
    app, h = start(wolves(make_char, "Wolf 1", "Luz"), auto=set(), streams=False)
    h.run_workers()
    inputs = AP.Inputs(app)
    scene = R.copy_fighters(app.chars, private=False)
    ranked = inputs.suggest(scene, cache=AI.PotentialCache(), picker=proc)
    best = next(r for r in ranked if r["target"] is not None)  # the best move against Luz
    wolf, luz = (next(c for c in scene if R.fid(c) == R.fid(x)) for x in app.chars)
    assert R.fid(luz) == R.fid(app.chars[1])
    assert best["target"] is luz
    assert any(best["action"] is a for a in R.all_actions(wolf))
    assert best["_move"].target is luz and best["_move"].action is best["action"]


def test_a_seeded_fight_is_unchanged(proc, screen_uses, tmp_path, make_char, monkeypatch):
    monkeypatch.setattr(AI, "FIGHT", AI.FIGHT._replace(runs=2, top=2))  # played out, and quicker (sent as a value)
    names = ["Wolf 1", "Wolf 2", "Wolf 3", "Wolf 4"]
    (on, h_on), (off, h_off) = two_fights(tmp_path, make_char, names, auto=names, seed=11)
    on.streams = off.streams = False  # the Textual screen's way: a pick when each turn begins
    sent = proc.sent
    screen_uses(proc)
    play(on, h_on, 20)
    screen_uses(None)
    play(off, h_off, 20)
    assert on.turn_no >= 20 or on.over  # noqa: PLR2004  the turns asked for
    assert proc.sent >= sent + 10  # noqa: PLR2004  the AI's picks went to the process
    assert fight_commands(on) == fight_commands(off)


def play(app, h, turns: int) -> None:
    """Auto-play on until `turns` turns have begun (or the fight stops)."""
    for _ in range(turns * 20):
        if app.turn_no >= turns or app.over or app.auto_paused:
            return
        h.run_workers()
        h.advance(DELAY)


# ------------------------------------------------------------------ the playout pool lives in the pick process


def test_no_pool_in_the_screens_process(proc, screen_uses, make_char, monkeypatch):
    """With jobs on here too, an auto turn picked through the process starts no pool in this process."""
    monkeypatch.setenv(playpool.JOBS_ENV, "2")
    playpool.close()
    screen_uses(proc)
    names = [f"Wolf {i}" for i in range(1, AI.SMALL + 3)]
    app, h = start(wolves(make_char, *names), auto=set(names), streams=False)
    try:
        sent = proc.sent
        h.run_workers()
        assert app.auto_best is not None and proc.sent == sent + 1
        assert playpool.ready() is None and playpool._SHARED is None  # noqa: SLF001  the program's pool, never made
    finally:
        playpool.close()
    assert worker_pool(proc)[0]  # the pool is the process's


# ------------------------------------------------------------------ cancelling


def test_cancelled_while_computing(proc, big, make_char):
    chars, grid = big
    flag = threading.Event()
    threading.Timer(0.3, flag.set).start()
    t0 = time.monotonic()
    with pytest.raises(AI.Cancelled):
        proc.suggest(R.fid(chars[1]), chars, args(grid, AI.FIGHT), ((), ()), cache=None, cancel=flag)
    assert time.monotonic() - t0 < 5  # noqa: PLR2004  it stopped waiting (a full FIGHT pick takes longer)
    a, b = make_char("A"), make_char("B")
    R.set_range_scene(a, b, "striking")
    got = proc.suggest(R.fid(a), [a, b], args(None, AI.DUEL), ((), ()), cache=None)
    assert got is not None and ranking(got) == ranking(in_process(a, [a, b], None, AI.DUEL))


# ------------------------------------------------------------------ the fallbacks


def test_switched_off(make_char, monkeypatch):
    for off in ("0", "false", "off"):
        monkeypatch.setenv(pickproc.PROCESS_ENV, off)
        assert not pickproc.enabled()
    monkeypatch.setattr(pickproc, "_SHARED", None)
    monkeypatch.setattr(pickproc, "_FAILED", False)

    def no_start():
        raise AssertionError("a pick process was started")

    monkeypatch.setattr(pickproc, "PickProcess", no_start)
    spy = Spy(monkeypatch)
    app, h = start(wolves(make_char, "Wolf 1", "Luz"), auto={"Wolf 1"}, streams=False)
    h.run_workers()
    assert pickproc.shared() is None
    assert app.auto_best is not None and spy.calls == 1  # computed in-process
    monkeypatch.delenv(pickproc.PROCESS_ENV)
    assert pickproc.enabled()  # on by default


def test_a_broken_process_falls_back(make_char, screen_uses, monkeypatch):
    dead = pickproc.PickProcess()
    os.kill(dead.pid, getattr(signal, "SIGKILL", signal.SIGTERM))  # Windows has no SIGKILL: SIGTERM ends it there
    try:
        app, h = start(wolves(make_char, "Wolf 1", "Luz"), auto=set(), streams=False)
        h.run_workers()
        inputs = AP.Inputs(app)
        scene = R.copy_fighters(app.chars, private=False)
        got = inputs.suggest(scene, cache=None, picker=dead)
        assert dead.broken
        assert ranking(got) == ranking(inputs.suggest(R.copy_fighters(app.chars, private=False), cache=None))
        screen_uses(dead)
        monkeypatch.setattr(pickproc, "_FAILED", False)
        monkeypatch.setenv(pickproc.PROCESS_ENV, "1")
        assert pickproc.shared() is None
        assert pickproc.shared() is None  # and none started in its place
    finally:
        dead.close()
