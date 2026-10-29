"""The exact speed-ups of the grid AI: each must answer exactly as the slow way did (the frozen reference, the
syrupy snapshots of test_frozen_ai.py, covers the AI's choices as a whole)."""

from __future__ import annotations

import copy
import glob
import json
import random
from pathlib import Path

import pytest

from fights.engine import ai as AI
from fights.engine import paths
from fights.engine import resolve as R
from conftest import use_grid

ROOT = paths.ROOT
SHEETS = sorted(glob.glob(str(paths.DATA / "fighters" / "*.json")))
CONDS = [None, "prone", "winded", "dazed", "guarding", "bleeding"]


def crowd(seed: int, n: int = 5) -> list[dict]:
    """n roster fighters on random cells of the arena, some of them hurt, winded or on the ground."""
    rng = random.Random(seed)
    grid = R.default_grid()
    chars = []
    for i in range(n):
        d = json.loads(Path(rng.choice(SHEETS)).read_text(encoding="utf-8"))
        d["name"], d["side"] = f"F{i}", "red" if i % 2 else "blue"
        d["_id"] = f"f{i}"
        d["current_status"] = copy.deepcopy(d["starting_status"])
        R.st(d)["range"] = {}
        if cond := rng.choice(CONDS):
            R.st(d)["conditions"][cond] = None if cond == "prone" else 3
        R.st(d)["stamina"] = rng.randint(0, R.st(d)["max_stamina"])
        chars.append(d)
    cells = rng.sample([c for c in grid["cells"] if not R.blocking(grid, c)], n)
    for c, cell in zip(chars, cells, strict=True):
        R.st(c)["position"] = list(cell)
    R.sync_ranges(chars)
    return chars


@pytest.mark.parametrize("seed", range(8))
def test_split_legality_check_agrees_with_the_single_one(seed):
    chars = crowd(seed)
    grid = R.default_grid()
    env = {"open"}
    for actor in chars:
        for a in R.all_actions(actor):
            scene_env = set(env) | set(grid.get("tags", ()))
            base = R.base_problem(a, actor, R.st(actor), scene_env)
            for t in [None, *[o for o in chars if o is not actor]]:
                whole = R.why_not_free(a, actor, t, env, None, others=chars, grid=grid)
                if base is not None:
                    assert whole == base  # the base checks come first, so they are what is said
                else:
                    assert whole == R.why_not_free(a, actor, t, env, None, others=chars, grid=grid, skip_base=True)
                    use_grid(actor.session, grid)
                    use_grid(actor.session, grid)
                    assert R.why_not(actor.session.state, R.Command(actor=actor, action=a, target=t, others=chars, env=env)) == R.why_not(actor.session.state, R.Command(actor=actor, action=a, target=t, others=chars, env=env), skip_base=True)


@pytest.mark.parametrize("seed", range(8))
def test_a_move_updates_the_same_ranges_as_a_full_pass(seed):
    chars = crowd(seed, 6)
    grid = R.default_grid()
    rng = random.Random(seed)
    for _ in range(6):
        mover = rng.choice(chars)
        cell = rng.choice([c for c in grid["cells"] if not R.place_problem(mover, c, chars, grid)])
        b = copy.deepcopy(chars)
        R.move_to(mover, cell, chars)  # only the mover's pairs
        i = chars.index(mover)
        R.st(b[i])["position"] = list(cell)
        R.sync_ranges(b)  # every pair
        assert [R.st(c)["range"] for c in chars] == [R.st(c)["range"] for c in b]


@pytest.mark.parametrize("seed", range(6))
def test_at_puts_everything_back(seed):
    chars = crowd(seed, 6)
    grid = R.default_grid()
    before = copy.deepcopy([R.st(c) for c in chars])
    actor = chars[0]
    for cell in [c for c in grid["cells"] if not R.place_problem(actor, c, chars, grid)][:12]:
        with AI.at(actor, cell, chars):
            assert R.position(actor) == tuple(cell)
        assert [R.st(c) for c in chars] == before


def test_a_pool_is_computed_once_per_sheet_per_library():
    chars = crowd(1, 4)
    first = [R.all_actions(c) for c in chars]
    assert [[a["id"] for a in p] for p in first] == [[a["id"] for a in R.build_pool(c, R.common_actions())] for c in chars]
    assert all(R.all_actions(c) is p for c, p in zip(chars, first, strict=True))
    other = R.library(R.COMMON_PATH, R.COMMON_OBJECTS_PATH, R.COMMON_CREATURES_PATH)
    assert other is R.library()  # one library per set of folders
    R.reload_library()
    assert R.all_actions(chars[0]) is not first[0]  # a reloaded library computes again


def test_threat_and_worth_are_remembered_per_sheet_inside_a_suggestion():
    chars = crowd(2, 4)
    plain = [AI.threat(c) for c in chars]
    with AI.situation():
        assert [AI.threat(c) for c in chars] == plain
        assert [AI.threat(R.copy_fighters([c])[0]) for c in chars] == plain  # a fork shares the actions and stats
        assert AI._CACHE["threat"]
    assert AI._CACHE is None
