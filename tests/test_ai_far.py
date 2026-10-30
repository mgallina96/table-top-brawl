"""The AI at a distance: fighters far from each other walk up to each other, round walls, towards an exit."""

from __future__ import annotations

import random

from conftest import use_grid, Dice, Events
from fights.engine import ai as AI
from fights.engine import resolve as R
from test_path import make_map, open_map, walled

ENV = set()


def play(grid, chars, turns: int, sides=None):
    """Alternate the fighters' AI turns (deep suggestions) until `turns` each have gone by or they are within 2
    cells of each other by path; returns the turns each took."""
    a, b = chars
    rng = Dice(1)
    clock = AI.Stall()  # the fight screen's: two playing out each other's approach wait at the edge of reach, a while
    for t in range(2 * turns):
        c = chars[t % 2]
        before = AI.Stall.view(chars, grid, actor=c)
        r = AI.suggest(c, chars, ENV, sides, grid=grid, stall=clock.quiet)[0]
        use_grid(c.session, grid)
        c.session.set_sides(sides)
        c.session.resolve(R.Command(actor=c, action=r["action"], target=r["target"], object=r["object"], others=chars, compel_target=r["compel_target"], to=r.get("to"), away=r.get("away"), land=r.get("land")), rng)
        R.cleanup_scene(chars)
        clock.note(before, AI.Stall.view(chars, grid), len(chars))
        if R.steps_to(grid, R.position(a), R.position(b)) <= 2:
            return t // 2 + 1
    return None


def two(make_char, grid, pa, pb):
    a, b = make_char("A", side="red"), make_char("B", side="blue")
    R.place_scene(a, pa, [b], grid)
    R.place_scene(b, pb, [a], grid)
    return [a, b]


def test_two_fighters_far_apart_meet(make_char, tmp_path):
    grid = open_map(tmp_path)
    chars = two(make_char, grid, (2, 25), (47, 25))
    turns = play(grid, chars, 12)
    assert turns is not None and turns <= 12


def test_the_best_move_far_away_is_a_move_towards_them(make_char, tmp_path):
    grid = open_map(tmp_path)
    a, b = two(make_char, grid, (2, 25), (47, 25))
    best = AI.suggest(a, [a, b], ENV, grid=grid)[0]
    assert best["to"] is not None and R.cell_dist(best["to"], R.position(b)) < 45
    assert best["to"][1] == 25  # along the line, not off to the side


def test_two_fighters_with_a_wall_between_them_meet_through_the_gap(make_char, tmp_path):
    grid = walled(tmp_path, gap=3)
    chars = two(make_char, grid, (20, 40), (30, 40))
    turns = play(grid, chars, 40)
    assert turns is not None and turns <= 40


def test_someone_who_wants_out_walks_the_path_to_the_exit(make_char, tmp_path):
    rows = ["." * 20 for _ in range(20)]
    rows[15] = "#" * 12 + "." * 8  # a wall below them, open to the east
    rows[19] = "." * 10 + "D" + "." * 9
    grid = make_map(tmp_path, rows, "exitmap")
    a, b = make_char("A", side="red"), make_char("B", side="blue")
    R.place_scene(a, (10, 10), [b], grid)
    R.place_scene(b, (1, 1), [a], grid)
    R.want_to_yield(a, Events())
    walks = [m for m in AI.moves(a, [a, b], R.all_actions(a), ENV, [a, b], grid=grid)
             if m.action["id"] == "wait" and any("exit" in label for label, _ in m.extra)]
    assert walks
    d = walks[0].to
    here, there = R.steps_to(grid, (10, 10), (10, 19)), R.steps_to(grid, d, (10, 19))
    assert there < here  # closer by the way round the wall, not straight at it
    assert here - there == R.speed(a)  # a whole move's worth along the way round, not a step wasted on the wall

