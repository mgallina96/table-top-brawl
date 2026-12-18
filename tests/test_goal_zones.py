"""goal-zones: a fighter's goal zone (its entry's, else its side's `reach` objective), the AI's pull towards it and
its hold on it, attitudes over goals, goals in the playouts; the scenario side (presets, waves, the lint, a resume)
and the march (fight-ai: "The march heads for a goal").

Synthetic fighters (every stat 5) from conftest on maps written to tmp_path; scenario files are copies of the fixture
dogs in the alley (tests/fixtures/data/), written to tmp_path.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from fights import fight as F
from fights.engine import ai as AI
from fights.engine import balance as B
from fights.engine import dice as D
from fights.engine import fightfiles as FF
from fights.engine import objectives as OB
from fights.engine import paths
from fights.engine import playout as PO
from fights.engine import resolve as R
from fights.present.fight import setup as FS
from fights.present.fight.screen import FightPresenter
from test_path import make_map, open_map

ENV: set = set()
GUN = {"holding": {"name": "rifle", "tags": ["ranged"], "damage": "2d10"}}
ALLEY = paths.SCENARIOS / "dogs_in_the_alley.json"


def put(grid, chars, *cells):
    """Place `chars` on `cells` of `grid`, in order."""
    for c, cell in zip(chars, cells, strict=True):
        R.place_scene(c, cell, chars, grid)
    return chars


def end_of(r, actor) -> tuple:
    """Where a suggest() entry or a Move leaves the actor."""
    if isinstance(r, dict):
        return tuple(r.get("then") or r.get("to") or R.position(actor))
    return tuple(r.then or r.to or R.position(actor))


def to_zone(grid, actor, zone, cell) -> int:
    """Path steps from `cell` to `zone` (as a file writes it) for `actor`."""
    return R.zone_steps(grid, AI.goal_rect(zone, grid), R.foot(actor)).get(tuple(cell), R.UNREACHABLE)


def wide(tmp_path, w=44, h=11, name="field"):
    return make_map(tmp_path, ["." * w for _ in range(h)], name)


def river(tmp_path, w=50, h=11):
    """A field with a river to wade (four columns at x 30-33, three steps a cell) and a wall in the river."""
    rows = ["." * 30 + "~~~~" + "." * (w - 34) for _ in range(h)]
    rows[0] = "." * 30 + "####" + "." * (w - 34)
    path = tmp_path / "river.json"
    legend = {
        "#": {"name": "the wall", "tags": ["wall"], "blocks": True},
        "~": {"name": "the river", "tags": ["water"], "cost": 3},
    }
    path.write_text(json.dumps({"name": "river", "rows": rows, "legend": legend}), encoding="utf-8")
    return R.load_map(str(path))


def scenario_file(folder: Path, **over) -> Path:
    """The fixture dogs in the alley in `folder`, `over` laid over it."""
    data = json.loads(ALLEY.read_text(encoding="utf-8"))
    data.update(over)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "s.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


PLATOON = {"creature": "wolf", "count": 8, "zone": [24, 1, 30, 9], "side": "dogs", "goal": [1, 3, 3, 5]}


# =========================================================================== a fighter's goal zone


class TestWhereTheGoalComesFrom:
    def test_the_entrys_own_goal(self):
        """The entry's own goal: a preset with `goal` has that zone."""
        entry = {"creature": "wolf", "side": "west", "goal": [43, 2, 47, 21]}
        objectives = [{"type": "reach", "side": "west", "zone": [0, 0, 1, 1]}]
        assert OB.goal_for(entry, "west", objectives) == [43, 2, 47, 21]

    def test_the_sides_reach_objective(self, tmp_path):
        """The side's reach objective: a preset of `players` with no goal takes the reach objective's zone."""
        reach = {"type": "reach", "side": "players", "zone": [10, 0, 12, 2]}
        assert OB.goal_for({"creature": "wolf"}, "players", [reach]) == [10, 0, 12, 2]
        sc = R.load_scenario(scenario_file(tmp_path / "sc", objectives=[reach]))
        pl = PO.setup(sc, [B.baseline(1, "Hero"), B.baseline(1, "Second")])
        assert pl.goals == {"hero": [10, 0, 12, 2], "second": [10, 0, 12, 2]}  # the dogs are on another side

    def test_no_goal(self, make_char, tmp_path):
        """No goal: no `goal` and no reach objective, no goal; the AI ranks the moves as it would with none."""
        assert OB.goal_for({"creature": "wolf"}, "dogs", [{"type": "last_side", "side": "dogs"}]) is None
        pl = PO.setup(R.load_scenario(ALLEY), [B.baseline(1, "Hero"), B.baseline(1, "Second")])
        assert pl.goals == {}
        grid = wide(tmp_path)
        a, b = put(grid, [make_char("A", side="red"), make_char("B", side="blue")], (2, 5), (8, 5))

        def ranked(**kw):
            return [
                (r["action"]["id"], r["to"], round(r["score"], 6)) for r in AI.suggest(a, [a, b], ENV, grid=grid, **kw)
            ]

        assert ranked(goals={}) == ranked() == ranked(goals={"Z": [40, 0, 43, 10]})  # nobody here's goal


# =========================================================================== progress and the hold


class TestTheGoalsPull:
    def test_a_step_and_a_shot(self, make_char, tmp_path):
        """A step and a shot: a rifleman who can shoot from where he stands and after a move east moves, then shoots."""
        grid = wide(tmp_path)
        r, e = make_char("R", side="west", current=GUN), make_char("E", side="east")
        put(grid, [r, e], (2, 5), (4, 9))
        goal = [32, 0, 35, 10]
        here = AI.suggest(r, [r, e], ENV, grid=grid)[0]
        assert here["action"]["id"] == "shoot" and here["to"] is None, AI.explain(here)  # no goal: from here
        best = AI.suggest(r, [r, e], ENV, grid=grid, goals={"R": goal})[0]
        assert best["action"]["id"] == "shoot" and best["target"] is e, AI.explain(best)
        assert best["to"] is not None and best["to"][0] > 2, AI.explain(best)  # the move first, east
        assert dict(best["parts"])[AI.GOAL_ADVANCE] > 0

    def test_a_better_blow_wins(self, make_char, tmp_path):
        """A better blow wins: next to an enemy at 1 HP, with a far goal, the AI finishes him."""
        grid = wide(tmp_path)
        f, e = make_char("F", side="west"), make_char("E", side="east", current={"hp": 1})
        put(grid, [f, e], (10, 5), (9, 5))  # the enemy behind, the goal ahead
        best = AI.suggest(f, [f, e], ENV, grid=grid, goals={"F": [32, 0, 35, 10]})[0]
        assert best["target"] is e and AI.harmful(best["_move"], f, [f, e], grid=grid), AI.explain(best)

    def test_holding_the_trench(self, make_char, tmp_path):
        """Holding the trench: in its zone, an enemy 3 cells outside it and out of reach, the pick stays in the zone."""
        grid = wide(tmp_path)
        f, e = make_char("F", side="west"), make_char("E", side="east")
        put(grid, [f, e], (11, 5), (15, 5))
        zone = [9, 0, 12, 10]
        free = AI.suggest(f, [f, e], ENV, grid=grid)[0]
        assert end_of(free, f)[0] > 12, AI.explain(free)  # without the goal they close in
        best = AI.suggest(f, [f, e], ENV, grid=grid, goals={"F": zone})[0]
        assert 9 <= end_of(best, f)[0] <= 12, AI.explain(best)

    def test_leaving_costs(self, make_char, tmp_path):
        grid = wide(tmp_path)
        f, e = make_char("F", side="west"), make_char("E", side="east")
        put(grid, [f, e], (11, 5), (30, 5))
        with AI.goals_in({"F": [9, 0, 12, 10]}):
            gv = AI.goal_view(f, grid, (11, 5))
        assert gv.inside and gv.parts((14, 5)) == ((AI.GOAL_LEFT, -AI.GOAL_LEAVE),) and gv.parts((12, 5)) == ()
        assert AI.GOAL_LEAVE > AI.GOAL_STEP * R.speed(f)  # more than a move's progress


# =========================================================================== attitudes over goals


class TestAttitudesOverGoals:
    def test_a_hostage_ignores_the_goal(self, make_char, tmp_path):
        """A hostage ignores the goal: a follower's moves are those of a follower with no goal."""
        grid = wide(tmp_path)
        w, hero, thug = (
            make_char("W", attitude="follow", side="good"),
            make_char("Hero", side="good"),
            make_char("Thug", side="bad"),
        )
        scene = put(grid, [w, hero, thug], (2, 2), (6, 2), (12, 8))

        def listed(**kw):
            return [
                (m.action["id"], m.to, m.extra)
                for m in AI.moves(w, scene, R.all_actions(w), ENV, scene, grid=grid, **kw)
            ]

        goals = {"W": [32, 0, 35, 10]}
        assert AI.goal_of(w, goals) is None
        assert listed(goals=goals) == listed()

    def test_a_defensive_squad_still_advances(self, make_char, tmp_path):
        """A defensive squad still advances: nobody attacked them, the goal 20 cells away, no enemy near: they go."""
        grid = wide(tmp_path, w=60)
        d, e = make_char("D", side="west", attitude="defensive"), make_char("E", side="east")
        put(grid, [d, e], (2, 5), (58, 5))
        goal = [22, 0, 25, 10]
        best = AI.suggest(d, [d, e], ENV, grid=grid, budget=AI.FIGHT, goals={"D": goal})[0]
        assert to_zone(grid, d, goal, end_of(best, d)) < to_zone(grid, d, goal, (2, 5)), AI.explain(best)
        stay = AI.suggest(d, [d, e], ENV, grid=grid, budget=AI.FIGHT)[0]
        assert end_of(stay, d) == (2, 5), AI.explain(stay)  # without one they wait for an attacker


# =========================================================================== the playouts


def test_the_squad_in_the_rollout(make_char, tmp_path, monkeypatch):
    """The squad in the rollout: playing out the actor's moves, the ally's moves are scored with the ally's goal."""
    grid = wide(tmp_path)
    a, b, e = make_char("A", side="west"), make_char("B", side="west"), make_char("E", side="east")
    put(grid, [a, b, e], (5, 5), (5, 7), (9, 6))
    seen = []
    real = AI.goal_view

    def spy(actor, g, start):
        out = real(actor, g, start)
        if out is not None:
            seen.append(R.fid(actor))
        return out

    monkeypatch.setattr(AI, "goal_view", spy)
    AI.suggest(a, [a, b, e], ENV, grid=grid, goals={"B": [32, 0, 35, 10]})
    assert "B" in seen and "A" not in seen


# =========================================================================== the march (fight-ai)


class TestTheMarchOnAGoal:
    def test_wading_for_the_far_bank(self, make_char, tmp_path):
        """Wading for the far bank: no enemy within his horizon, a goal 40 cells east: a move to it, no lookahead."""
        grid = river(tmp_path)
        r, e = make_char("R", side="west"), make_char("E", side="east")
        put(grid, [r, e], (2, 5), (49, 10))
        goal = [42, 0, 45, 10]
        ranked = AI.suggest(r, [r, e], ENV, grid=grid, budget=AI.FIGHT, goals={"R": goal})
        best = ranked[0]
        assert not any(x.get("simulated") for x in ranked)
        assert best["action"]["id"] == "wait" and best["to"] is not None, AI.explain(best)
        assert to_zone(grid, r, goal, best["to"]) < to_zone(grid, r, goal, (2, 5))

    def test_with_nobody_on_the_map(self, make_char, tmp_path):
        """With no enemy anywhere, a goal is still a march."""
        grid = wide(tmp_path)
        r, f = make_char("R", side="west"), make_char("Friend", side="west")
        put(grid, [r, f], (2, 5), (2, 7))
        best = AI.suggest(r, [r, f], ENV, grid=grid, budget=AI.FIGHT, goals={"R": [40, 0, 43, 10]})[0]
        assert best["to"] is not None and best["to"][0] > 2, AI.explain(best)

    def test_shooting_on_the_way(self, make_char, tmp_path):
        """Shooting on the way: an enemy within his far reach and none within a walk: the pick ends nearer the goal."""
        grid = wide(tmp_path, w=50)
        r, e = make_char("R", side="west", current=GUN), make_char("E", side="east")
        put(grid, [r, e], (2, 5), (30, 9))
        goal = [42, 0, 45, 10]
        ranked = AI.suggest(r, [r, e], ENV, grid=grid, budget=AI.FIGHT, goals={"R": goal})
        best = ranked[0]
        assert to_zone(grid, r, goal, end_of(best, r)) < to_zone(grid, r, goal, (2, 5)), AI.explain(best)

    def test_straight_in_not_up_the_edge(self, make_char, tmp_path):
        """A zone across every row: many cells are as near it, and the march keeps the walker's row (no row-order
        tie drawing everyone to the map's top edge)."""
        grid = wide(tmp_path)
        r, e = make_char("R", side="west"), make_char("E", side="east")
        put(grid, [r, e], (2, 5), (43, 10))
        best = AI.suggest(r, [r, e], ENV, grid=grid, budget=AI.FIGHT, goals={"R": [40, 0, 43, 10]})[0]
        assert best["to"] is not None and best["to"][1] == 5, AI.explain(best)  # noqa: PLR2004

    def test_in_the_zone_with_nobody_near_they_wait(self, make_char, tmp_path):
        grid = wide(tmp_path, w=60)
        r, e = make_char("R", side="west"), make_char("E", side="east")
        put(grid, [r, e], (22, 5), (58, 5))
        best = AI.suggest(r, [r, e], ENV, grid=grid, budget=AI.FIGHT, goals={"R": [20, 0, 24, 10]})[0]
        assert 20 <= end_of(best, r)[0] <= 24, AI.explain(best)


# =========================================================================== scenarios: presets, waves, the lint


class TestScenarioGoals:
    def test_a_platoon_sent_across(self, tmp_path):
        """A platoon sent across: a preset with a count of 8 and a goal: each of the eight has it."""
        sc = R.load_scenario(scenario_file(tmp_path / "sc", fighters=[PLATOON]))
        pl = PO.setup(sc, [B.baseline(1, "Hero"), B.baseline(1, "Second")])
        wolves = [R.fid(c) for c in pl.state.view().fighters if c["name"].startswith("Wolf")]
        assert len(wolves) == 8 and all(pl.goals[w] == [1, 3, 3, 5] for w in wolves)
        assert B.lint_scenario(json.loads((tmp_path / "sc" / "s.json").read_text(encoding="utf-8")))[0] == []

    def test_the_fight_screens_setup(self, tmp_path):
        """The fight screen's scenario setup puts the same goals in the fight's goal overrides."""
        sc = R.load_scenario(scenario_file(tmp_path / "sc", fighters=[PLATOON]))
        chars = [{"_id": f"w{i}", "name": f"Wolf {i}"} for i in range(8)] + [{"_id": "hero", "name": "Hero"}]
        goals = FS.scenario_goals(sc, chars, {"hero": "players"})
        assert goals == {f"w{i}": [1, 3, 3, 5] for i in range(8)}

    def test_reinforcements_keep_the_goal(self, tmp_path):
        """Reinforcements keep the goal: a wave fighter with a goal has it from its arrival."""
        wave = {
            "when": {"round": 2},
            "message": "More wolves.",
            "fighters": [{"creature": "wolf", "at": [20, 6], "side": "dogs", "goal": [1, 3, 3, 5]}],
        }
        sc = R.load_scenario(scenario_file(tmp_path / "sc", waves=[wave]))
        pl = PO.setup(sc, [B.baseline(1, "Hero"), B.baseline(1, "Second")])
        run = PO._Run(pl, D.Dice(1))
        run.roll_order()
        before = set(run.state.present)
        run.bring_wave(0)
        (wolf,) = set(run.state.present) - before
        assert run.goals[wolf] == [1, 3, 3, 5] and wolf not in pl.goals

    def test_a_goal_in_the_river(self, tmp_path):
        """A goal in the river: a goal on blocking cells only is a lint error."""
        data = json.loads(ALLEY.read_text(encoding="utf-8"))
        data["fighters"][0]["goal"] = [0, 0, 1, 0]
        errors, _ = B.lint_scenario(data)
        assert errors == ["fighters: guard_dog: goal: zone 0,0 to 1,0 has no cell to stand on"]

    def test_a_goal_off_the_map(self):
        """A goal off the map: a lint error."""
        data = json.loads(ALLEY.read_text(encoding="utf-8"))
        data["fighters"][0]["goal"] = [60, 0, 62, 2]
        data["waves"][0]["fighters"][0]["goal"] = [60, 0, 62, 2]
        errors, _ = B.lint_scenario(data)
        assert errors == [
            "wave 1: Guard dog 4: goal: zone 60,0 to 62,2 is outside the map (32x12)",
            "fighters: guard_dog: goal: zone 60,0 to 62,2 is outside the map (32x12)",
        ]

    def test_a_badly_shaped_goal(self):
        data = json.loads(ALLEY.read_text(encoding="utf-8"))
        data["fighters"][0]["goal"] = [1, 2, 3]
        errors, _ = B.lint_scenario(data)
        assert errors and "goal" in errors[0]


# =========================================================================== a resumed fight


class TestResume:
    def start(self, make_char, tmp_path, **over):
        a, b = make_char("A"), make_char("B")
        path = scenario_file(tmp_path / "sc", **over)
        p = F.parser()
        args = p.parse_args(
            [a["_path"], b["_path"], "--scenario", str(path), "--logs", str(tmp_path / "logs"), "--auto-place"]
        )
        F.apply_setting(p, args)
        sc = FS.scenario_given(p, FS.scenario_file(p, args), list(args.files))
        setup = FS.scenario_fight_setup(p, args, sc, list(args.files))
        return FightPresenter(setup)

    def resume(self, folder: Path):
        p = F.parser()
        args = p.parse_args(["--resume", str(folder)])
        F.apply_setting(p, args)
        return FS.fight_setup(p, args)

    def test_resuming_the_crossing(self, make_char, tmp_path):
        """Resuming the crossing: saved and resumed, every fighter has the goal they had."""
        reach = {"type": "reach", "side": "players", "zone": [10, 6, 12, 8]}
        fight = self.start(make_char, tmp_path, objectives=[reach, {"type": "last_side", "side": "dogs"}])
        dogs = [R.fid(c) for c in fight.chars if c["name"].startswith("Guard dog")]
        dogs_goal = {dogs[0]: [20, 1, 22, 2]}
        fight.goals.update(dogs_goal)
        assert fight.goals == {"A": [10, 6, 12, 8], "B": [10, 6, 12, 8], **dogs_goal}
        fight.save_settings()
        assert FF.load_settings(fight.creature_dir)["goal"] == fight.goals
        assert self.resume(fight.creature_dir).goals == fight.goals

    def test_a_wave_on_the_fight_screen(self, make_char, tmp_path):
        """Reinforcements keep the goal, on the fight screen: its own goal, else its side's reach objective."""
        wave = {
            "when": {"round": 2},
            "message": "More of them.",
            "fighters": [
                {"creature": "wolf", "at": [20, 6], "side": "dogs", "goal": [1, 3, 3, 5]},
                {"creature": "wolf", "at": [20, 7], "side": "dogs"},
            ],
        }
        reach = {"type": "reach", "side": "dogs", "zone": [5, 6, 6, 7]}
        fight = self.start(make_char, tmp_path, waves=[wave], objectives=[reach, {"type": "last_side", "side": "dogs"}])
        before = {R.fid(c) for c in fight.chars}
        fight.bring_wave(0)
        own, fallback = [R.fid(c) for c in fight.chars if R.fid(c) not in before]
        assert fight.goals[own] == [1, 3, 3, 5] and fight.goals[fallback] == [5, 6, 6, 7]

    def test_an_old_fight(self, make_char, tmp_path):
        """An old fight: a fight.settings without `goal` opens with none."""
        fight = self.start(make_char, tmp_path)
        assert fight.goals == {}
        fight.save_settings()
        settings = json.loads((fight.creature_dir / FF.SETTINGS).read_text(encoding="utf-8"))
        assert "goal" not in settings
        assert self.resume(fight.creature_dir).goals == {}
