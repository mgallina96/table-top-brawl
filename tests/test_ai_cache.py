"""The AI's lasting potential cache and its per-call work count (ai-speed): exact, so the picks don't move.

A potential is cached under potential_key(): what it can read. The scenarios of the fight-ai spec's "Potentials are
cached on the fighter's surroundings", "The potential cache lasts the fight" and "The work count is per suggestion";
the pool's are in test_playpool.py. Every test here runs in the check mode (FIGHTS_AI_CHECK_CACHE=1): a hit is
computed again and a stale one raises.
"""

from __future__ import annotations

import copy
import sys
import threading
from pathlib import Path

import pytest

from conftest import Ground, clinch, use_grid
from fights.engine import ai as AI
from fights.engine import resolve as R

sys.path.insert(0, str(Path(__file__).parent))

import bench_grid  # noqa: E402  (tests/ on the path first: the big scene's builder)

ENV = {"open"}
QUICK = AI.FIGHT._replace(runs=4)  # a pruned FIGHT suggestion, fewer runs: the same code, a test's time
BIG = 30  # the fighters of the big fixture scene


@pytest.fixture(autouse=True)
def _check_mode(monkeypatch):
    monkeypatch.setenv(AI.CHECK_ENV, "1")


def field(tmp_path: Path) -> dict:
    """A 60 x 7 field cut in two by a wall at x = 30 (nobody sees across it)."""
    rows = ["#" * 60] + ["#" + "." * 28 + "#" + "." * 29 + "#" for _ in range(5)] + ["#" * 60]
    path = tmp_path / "field.json"
    path.write_text(
        '{"name": "Field", "rows": ' + str(rows).replace("'", '"') + ', "legend": {"#": {"name": "wall", '
        '"tags": ["wall"], "blocks": true}, ".": {"name": "grass", "tags": []}}}',
        encoding="utf-8",
    )
    return R.load_map(str(path))


def armed(c: dict, name: str = "pistol") -> dict:
    R.st(c)["holding"] = copy.deepcopy(next(o for o in R.common_objects() if o["name"] == name))
    return c


def placed(scene: list, grid: dict, *cells: tuple[int, int]) -> list:
    for c, cell in zip(scene, cells, strict=True):
        R.place_scene(c, cell, scene, grid)
    return scene


def through(cache: AI.PotentialCache, c: dict, scene: list, grid: dict) -> float:
    """`c`'s potential through `cache`, the way evaluate() asks for it."""
    ks = AI.KeyScene(scene, ENV, sides=None, lethal=None, grid=grid, cache=cache)
    return AI.cached_potential(c, scene, ENV, None, None, grid=grid, cache=cache, ks=ks)


def fresh(c: dict, scene: list, grid: dict) -> float:
    return AI.potential(c, scene, ENV, grid=grid)


# --------------------------------------------------------------------------- the key


def test_a_far_change_keeps_the_potential(make_char, fight, tmp_path):
    """A rifleman's potential stays cached when a fighter 40 cells away, behind the wall, loses 5 HP."""
    g = field(tmp_path)
    use_grid(fight, g)
    rifle, foe, far = make_char("Rifle", side="red"), make_char("Foe", side="blue"), make_char("Far", side="red")
    scene = placed([armed(rifle), foe, far], g, (3, 3), (8, 3), (45, 3))
    cache = AI.PotentialCache()
    before = through(cache, rifle, scene, g)
    assert (cache.hits, cache.misses) == (0, 1)
    R.st(far)["hp"] -= 5
    assert R.cell_dist(R.position(rifle), R.position(far)) > AI.potential_radius(rifle)
    assert through(cache, rifle, scene, g) == before == fresh(rifle, scene, g)
    assert cache.hits == 1


def test_a_foe_walking_into_reach_changes_it(make_char, fight, tmp_path):
    """A brawler's potential with nobody within its radius is computed again once a foe stands next to it."""
    g = field(tmp_path)
    use_grid(fight, g)
    brawler, foe = make_char("Brawler", side="red"), make_char("Foe", side="blue")
    scene = placed([brawler, foe], g, (3, 3), (25, 3))
    cache = AI.PotentialCache()
    through(cache, brawler, scene, g)
    R.place_scene(foe, (4, 3), scene, g)
    now = through(cache, brawler, scene, g)
    assert cache.hits == 0
    assert cache.misses == 2  # noqa: PLR2004  both scenes computed
    assert now > 0
    assert now == fresh(brawler, scene, g)


def test_a_clinch_nearby_changes_it(make_char, fight, tmp_path):
    g = field(tmp_path)
    use_grid(fight, g)
    a, b, c = make_char("A", side="red"), make_char("B", side="blue"), make_char("C", side="blue")
    scene = placed([a, b, c], g, (3, 3), (4, 3), (6, 5))
    cache = AI.PotentialCache()
    through(cache, a, scene, g)
    clinch(a, b)
    now = through(cache, a, scene, g)
    assert cache.hits == 0
    assert now == fresh(a, scene, g)


def test_a_knife_dropped_nearby_changes_it(make_char, fight, tmp_path):
    g = field(tmp_path)
    use_grid(fight, g)
    a, b = make_char("A", side="red"), make_char("B", side="blue")
    scene = placed([a, b], g, (3, 3), (6, 3))
    cache = AI.PotentialCache()
    through(cache, a, scene, g)
    knife = copy.deepcopy(next(o for o in R.common_objects() if o["name"] == "kitchen knife"))
    Ground(fight).append({**knife, "at": [2, 3]})
    now = through(cache, a, scene, g)
    assert cache.hits == 0
    assert now == fresh(a, scene, g)


def test_the_check_mode_catches_a_stale_entry(make_char, fight, tmp_path):
    g = field(tmp_path)
    use_grid(fight, g)
    a, b = make_char("Ann", side="red"), make_char("B", side="blue")
    scene = placed([a, b], g, (3, 3), (5, 3))
    cache = AI.PotentialCache()
    right = through(cache, a, scene, g)
    key = AI.KeyScene(scene, ENV, sides=None, lethal=None, grid=g, cache=cache).key(a)
    p, units, seen = cache.data[key]
    cache.data[key] = (right + 7.0, units, seen)  # a wrong value under the right key
    with pytest.raises(AI.StalePotentialError, match="Ann"):
        through(cache, a, scene, g)


def test_the_cache_is_bounded():
    cache = AI.PotentialCache()
    for i in range(AI.POTENTIAL_CACHE_SIZE + 5):
        cache.put(("k", i), (float(i), 1, None))
    assert len(cache) == AI.POTENTIAL_CACHE_SIZE
    assert cache.get(("k", 4)) is None  # the least recently used went first
    assert cache.get(("k", 5)) is not None
    cache.put(("k", "new"), (0.0, 1, None))
    assert cache.get(("k", 5)) is not None  # just used: kept
    assert cache.get(("k", 6)) is None


def test_a_hit_charges_what_the_potential_cost(make_char, fight, tmp_path):
    """The work count of a suggestion is the same with a warm cache as with a cold one (the work limit's cut)."""
    g = field(tmp_path)
    use_grid(fight, g)
    a, b = make_char("A", side="red"), make_char("B", side="blue")
    scene = placed([a, b], g, (3, 3), (5, 3))
    cache = AI.PotentialCache()
    counts = []
    for _ in range(2):
        token = AI._WORK.set([0])  # noqa: SLF001  the count a suggestion keeps
        try:
            through(cache, a, scene, g)
            counts.append(AI._WORK.get()[0])  # noqa: SLF001  the count a suggestion keeps
        finally:
            AI._WORK.reset(token)  # noqa: SLF001  the count a suggestion keeps
    assert cache.hits == 1
    assert counts[0] == counts[1] > 0


# --------------------------------------------------------------------------- the lasting cache, the threads


@pytest.fixture(scope="module")
def big(tmp_path_factory):
    """The big fixture scene: BIG fighters in two lines, shooters among them, a cyclops behind each line."""
    grid = bench_grid.big_map(tmp_path_factory.mktemp("big") / "field.json")
    return bench_grid.big_scene(BIG, grid), grid


def picked(actor: dict, chars: list, grid: dict, **kw) -> list:
    """A pruned FIGHT suggestion as plain data: every move's action, target, cell, score and marks."""
    ranked = AI.suggest(actor, chars, set(), grid=grid, budget=QUICK, **kw)
    return [
        (
            r["action"]["id"],
            r["target"]["name"] if r["target"] is not None else None,
            r.get("to"),
            r["score"],
            bool(r.get("cut")),
            bool(r.get("simulated")),
            bool(r.get("tied")),
        )
        for r in ranked
    ]


def test_the_big_scene_is_pruned(big):
    chars, grid = big
    view = AI.neighbourhood(chars[0], chars, None, grid, QUICK, ke=QUICK.k_enemies, ka=QUICK.k_allies)
    assert view[2]  # pruned: more than SMALL near
    assert len(chars) == BIG


def test_a_warm_cache_changes_nothing(big):
    """Three other fighters' suggestions fill one cache; the fourth's equals the one asked with no cache."""
    chars, grid = big
    cache = AI.PotentialCache()
    for other in chars[1:4]:
        picked(other, chars, grid, cache=cache)
    assert len(cache) > 0
    warm = cache.hits
    assert picked(chars[0], chars, grid, cache=cache) == picked(chars[0], chars, grid)
    assert cache.hits > warm  # the fourth reused some


def test_two_threads_at_once(big):
    """Two suggestions in two threads finish, each equal to the same suggestion run alone."""
    chars, grid = big
    alone = [picked(c, chars, grid) for c in chars[:2]]
    got: dict = {}

    def run(i: int) -> None:
        scene = R.copy_fighters(chars, private=False)  # the fight screen's worker plays on copies too
        try:
            got[i] = picked(scene[i], scene, grid)
        except Exception as e:  # noqa: BLE001  reported by the assert below
            got[i] = e

    threads = [threading.Thread(target=run, args=(i,)) for i in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert [got[0], got[1]] == alone
