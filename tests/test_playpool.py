"""The playout pool (ai-speed): a big fight's moves played out on worker processes, the picks unchanged.

The scenarios of the fight-ai spec's "Big suggestions play out on persistent workers". One pool of 2 workers serves
the module (started once: spawning is the slow part) and is closed at its end; the workers run in the check mode
(FIGHTS_AI_CHECK_CACHE=1, set before they start), as this process does.
"""

from __future__ import annotations

import os
import signal
import sys
from pathlib import Path

import pytest

from fights.engine import ai as AI
from fights.engine import playpool

sys.path.insert(0, str(Path(__file__).parent))

import bench_grid  # noqa: E402  (tests/ on the path first: the big scene's builder)
from test_ai_cache import BIG, QUICK, picked  # noqa: E402  (after the path, as above)

pytestmark = pytest.mark.timeout(240)


@pytest.fixture(scope="module")
def pool():
    old = os.environ.get(AI.CHECK_ENV)
    os.environ[AI.CHECK_ENV] = "1"  # the workers inherit it when they start
    p = playpool.PlayoutPool(2)
    try:
        yield p
    finally:
        p.close()
        if old is None:
            os.environ.pop(AI.CHECK_ENV, None)
        else:
            os.environ[AI.CHECK_ENV] = old


@pytest.fixture(scope="module")
def big(tmp_path_factory):
    grid = bench_grid.big_map(tmp_path_factory.mktemp("big") / "field.json")
    return bench_grid.big_scene(BIG, grid), grid


def test_the_pool_changes_nothing(pool, big):
    """Two fighters' pruned FIGHT suggestions with the pool (one lasting cache, warm workers for the second) equal
    the ones without."""
    chars, grid = big
    cache = AI.PotentialCache()
    played = pool.played
    for actor in chars[:2]:
        assert picked(actor, chars, grid, cache=cache, pool=pool) == picked(actor, chars, grid)
    assert pool.played >= played + 2 * QUICK.top  # every played-out move was played on a worker


def test_small_scenes_stay_in_process(pool, tmp_path):
    grid = bench_grid.big_map(tmp_path / "field.json")
    chars = bench_grid.big_scene(AI.SMALL, grid)
    sent = pool.sent
    assert picked(chars[0], chars, grid, pool=pool) == picked(chars[0], chars, grid)
    assert pool.sent == sent


def test_one_job_means_in_process(monkeypatch):
    playpool.close()
    for jobs in ("1", "0"):
        monkeypatch.setenv(playpool.JOBS_ENV, jobs)
        assert playpool.jobs() == 1
        assert playpool.shared() is None  # no pool: suggest(pool=None) plays in-process
    monkeypatch.delenv(playpool.JOBS_ENV)
    assert playpool.jobs() == max(1, min(playpool.MAX_JOBS, (os.cpu_count() or 1) - 1))


def test_a_broken_pool_falls_back(big, monkeypatch):
    """A pool whose worker died: the suggestion plays in-process (the same), and shared() never hands it out again."""
    chars, grid = big
    dead = playpool.PlayoutPool(1)
    os.kill(dead.executor.submit(playpool.ping).result(), getattr(signal, "SIGKILL", signal.SIGTERM))  # Windows has no SIGKILL: SIGTERM ends it there
    try:
        assert picked(chars[0], chars, grid, pool=dead) == picked(chars[0], chars, grid)
        assert dead.broken
        monkeypatch.setattr(playpool, "_SHARED", dead)
        monkeypatch.setattr(playpool, "_FAILED", False)
        monkeypatch.setenv(playpool.JOBS_ENV, "2")
        assert playpool.shared() is None
        assert playpool.shared() is None  # and none started in its place
    finally:
        dead.close()


def sigint_handler() -> object:
    """In a worker: what it does on Ctrl+C."""
    return signal.getsignal(signal.SIGINT)


def test_a_worker_leaves_ctrl_c_to_the_parent(pool):
    """Stopping the server with Ctrl+C prints no KeyboardInterrupt from the workers: they ignore SIGINT."""
    assert pool.executor.submit(sigint_handler).result() == signal.SIG_IGN
