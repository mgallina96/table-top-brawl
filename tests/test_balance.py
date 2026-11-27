"""balance.py: lint rules, exact odds, the engine-driven simulation and its scenarios, and the CLI.

Simulations read the real common pool and objects (read-only) and never save anything.
"""

from __future__ import annotations

import glob
import json
from pathlib import Path

import pytest

from fights.engine import balance as B
from fights.engine import paths
from fights.engine import resolve as R
from conftest import tweak

ROOT = paths.ROOT


def shipped_actions():
    out = [("common", a) for a in R.common_actions()]
    out += [(t["id"], a) for t in R.common_creatures() for a in t.get("actions", [])]
    for p in sorted(glob.glob(str(paths.DATA / "fighters" / "*.json"))):
        out += [(Path(p).stem, a) for a in json.loads(Path(p).read_text(encoding="utf-8"))["actions"]]
    return out


def test_shipped_actions_have_no_engine_errors():
    for src, a in shipped_actions():
        assert B.engine_errors(a) == [], f"{src}.{a['id']}"


def test_shipped_data_lints_clean_in_its_scope():
    """The editor must never refuse to save data the tests accept."""
    pool = R.common_actions()
    for a in pool:
        assert B.lint(a, [p for p in pool if p is not a])[0] == [], a["id"]
    for t in R.common_creatures():
        for a in t["actions"]:
            sib = [x for x in t["actions"] if x is not a]
            assert B.lint(a, sib, pool, "creature", R.creature_type(t))[0] == [], f"{t['id']}.{a['id']}"
    for p in sorted(glob.glob(str(paths.DATA / "fighters" / "*.json"))):
        c = json.loads(Path(p).read_text(encoding="utf-8"))
        for a in c["actions"]:
            sib = [x for x in c["actions"] if x is not a]
            assert B.lint(a, sib, pool, "sheet", R.creature_type(c))[0] == [], f"{c['name']}.{a['id']}"


@pytest.mark.parametrize(
    "patch, msg",
    [
        ({"id": "Bad Id"}, "snake_case"),
        ({"name": ""}, "missing 'name'"),
        ({"zap": 1}, "unknown fields"),
        ({"roll": {"attack": "STR|LCK", "defense": "AGI"}}, "attack must be"),
        ({"on_hit": [{"step": "damage", "dice": "2x6"}]}, "dice must"),
        ({"on_hit": [{"step": "condition", "cond": "sleepy"}]}, "unknown condition"),
        ({"cost": -1}, "cost must"),
        ({"on_hit": [{"step": "submission", "lock_at": 2, "pass_out": {"at": 1}}]}, "before lock_at"),
        ({"on_hit": [{"step": "compel", "category": "strike"}]}, "resist"),
        ({"on_hit": [{"step": "flee"}]}, "flee: needs"),
        ({"requires": {"self_type": ["robot"]}}, "self_type"),
    ],
)
def test_engine_errors(patch, msg):
    a = dict(next(a for a in R.common_actions() if a["id"] == "cross"), **patch)
    assert any(msg in e for e in B.engine_errors(a)), B.engine_errors(a)


def test_lint_scope_checks():
    pool = R.common_actions()
    jab = dict(next(a for a in pool if a["id"] == "jab"))
    errors, _ = B.lint(jab, [{"id": "jab"}], scope="common")
    assert "duplicate id 'jab'" in errors
    errors, warnings = B.lint(jab, [], pool, scope="sheet")
    assert not errors and any("replaces the common action" in w for w in warnings)


def test_lint_matches_the_data_tests():
    """Whatever tests/test_data.py rejects on shipped data is an error here, so the editor can't save it."""
    pool = R.common_actions()
    cross = {k: v for k, v in next(a for a in pool if a["id"] == "cross").items() if k != "source"}
    bite = dict(next(a for t in R.common_creatures() if t["id"] == "wolf" for a in t["actions"]))

    def errs(a, **kw):
        return " | ".join(B.lint(a, **kw)[0])

    assert "stat must be a single stat" in errs(tweak(cross, "damage", stat="STR|TEC"))
    choke = dict(cross, on_hit=[{"step": "submission", "pass_out": {"at": 2, "check": "END|NRV"}}])
    assert "pass_out.check" in errs(choke)
    assert "missing 'target'" in errs({k: v for k, v in cross.items() if k != "target"})
    assert "open to humanoids" in errs(dict(cross, requires={"self_type": ["beast"]}))
    # creature templates
    assert not errs(bite, common=pool, scope="creature", kind="beast")
    assert "needs a description" in errs({k: v for k, v in bite.items() if k != "description"}, scope="creature")
    assert "excludes this creature's own type" in errs(
        dict(bite, requires={"self_type": ["humanoid"]}), scope="creature", kind="beast"
    )
    assert "which a beast already has" in errs(dict(bite, id="pin"), common=pool, scope="creature", kind="beast")
    _, warnings = B.lint(dict(bite, id="jab"), common=pool, scope="creature", kind="beast")  # a beast has no jab
    assert any("replaces the common action 'jab'" in w for w in warnings)


def test_builder_guidelines_are_warnings():
    a = dict(next(a for a in R.common_actions() if a["id"] == "cross"), cost=9)
    errors, warnings = B.lint(a)
    assert not errors and any("cost must be an int 0-6" in w for w in warnings)


def test_builder_score():
    cross = next(a for a in R.common_actions() if a["id"] == "cross")
    assert B.builder_score(cross) == pytest.approx(3.5 / 2)
    assert B.builder_score(next(a for a in R.common_actions() if a["id"] == "guard")) is None


def test_exact_odds():
    assert B.odds(5, 5) == (0.45, 0.15)  # ties go to the defender
    assert B.odds(6, 5) == (0.55, 0.21)
    assert B.odds(20, 0) == (1.0, 1.0)


def test_jab_at_even_stats():
    """jab: TEC +1 vs AGI, 1d4 + (STR 5 - 4)//2 = +0, +2 on a crit: 0.55 * 2.5 + 0.21 * 2 = 1.795 per use."""
    jab = next(a for a in R.common_actions() if a["id"] == "jab")
    rep = B.analyze(jab, n=4000)
    assert rep["blocked"] is None and rep["rolled"]
    assert (rep["hit"], rep["crit"]) == (0.55, 0.21)
    assert rep["avg_damage"] == pytest.approx(1.795, abs=0.12)
    assert rep["per_stamina"] == pytest.approx(rep["avg_damage"])
    assert rep["max_damage"] == 6


def test_conditions_and_margins():
    """haymaker: dazed only on margin 3+, off_balance on the attacker when it misses."""
    hay = next(a for a in R.common_actions() if a["id"] == "haymaker")
    rep = B.analyze(hay, n=3000)
    p3 = sum(m >= 3 for m in B.margins(5 - 2, 5)) / 100
    assert rep["target_conditions"]["dazed"] == pytest.approx(p3, abs=0.03)
    assert rep["self_conditions"]["off_balance"] == pytest.approx(1 - rep["hit"], abs=0.03)


def test_scenarios_make_every_shipped_action_legal():
    for src, a in shipped_actions():
        rep = B.analyze(a, n=20)
        assert rep["blocked"] is None, f"{src}.{a['id']}: {rep['blocked']}"


def test_scenario_notes():
    by_id = {a["id"]: a for a in R.common_actions()}
    assert "defender is prone" in B.analyze(by_id["stomp"], n=10)["notes"]
    assert "defender is pinned by the attacker" in B.analyze(by_id["choke"], n=10)["notes"]
    assert "defender is pinning a bystander" in B.analyze(by_id["pull_off"], n=10)["notes"]
    assert any(n.startswith("attacker WIT raised") for n in B.analyze(by_id["compel_duel"], n=10)["notes"])


def test_simulation_leaves_the_pool_alone(fight):
    fight.set_ground([{"name": "chair", "tags": ["heavy"]}])
    before = json.dumps(fight.state.ground)
    for aid in ("pick_up", "throw_object", "disarm"):
        B.analyze(next(a for a in R.common_actions() if a["id"] == aid), n=30)
    assert json.dumps(fight.state.ground) == before
    fight.set_ground([])


def test_submission_and_compel_figures():
    by_id = {a["id"]: a for a in R.common_actions()}
    rep = B.analyze(by_id["choke"], n=200)
    assert rep["submission"]["uses_to_lock"] == pytest.approx(rep["submission"]["lock_at"] / rep["hit"])
    rep = B.analyze(by_id["compel_duel"], n=500)
    assert rep["compel"]["chance"] == pytest.approx(rep["hit"], abs=0.06)  # min_margin 0: every hit (sampled)
    assert rep["compel"]["expected_turns"] >= 1


def test_blocked_when_the_matchup_cant_use_it(tmp_path):
    (wolf,) = R.spawn_creature("wolf", tmp_path)
    jab = next(a for a in R.common_actions() if a["id"] == "jab")
    rep = B.analyze(jab, attacker=wolf)
    assert rep["blocked"] is None and "attacker treated as humanoid" in rep["notes"]
    bad = dict(jab, requires={"target_type": ["beast"]}, range=["clinch"])
    assert B.analyze(bad, n=10)["blocked"] is None  # the scenario turns the defender into a beast


def test_hit_grid():
    cross = next(a for a in R.common_actions() if a["id"] == "cross")
    grid = B.hit_grid(cross)
    assert [grid[i][i] for i in range(3)] == [0.45, 0.45, 0.45]
    assert grid[2][0] > grid[1][1] > grid[0][2]
    tackle = next(a for a in R.common_actions() if a["id"] == "tackle")  # STR 5: the 3 row can't use it
    grid = B.hit_grid(tackle)
    assert grid[0] == [None, None, None] and None not in grid[1] + grid[2]
    assert B.hit_grid(next(a for a in R.common_actions() if a["id"] == "close_in")) is None


def test_verdicts_flag_an_overpowered_strike():
    pool = R.common_actions()
    op = tweak(tweak(next(a for a in pool if a["id"] == "jab"), "damage", dice="3d12"), roll={"to_hit": 3})
    op["id"] = "death_jab"
    rep = B.analyze(op, n=500)
    peer_list = B.peers(op, pool, n=100)
    v = B.verdicts(op, rep, peer_list)
    assert any("builder score" in x for x in v)
    assert any("beats every common strike" in x for x in v)
    assert not B.verdicts(
        next(a for a in pool if a["id"] == "cross"),
        B.analyze(next(a for a in pool if a["id"] == "cross"), n=300),
        peer_list,
    )


def test_cli(capsys):
    assert B.main(["--category", "strike", "-n", "50"]) == 0
    out = capsys.readouterr().out
    assert "jab" in out and "haymaker" in out and "grab" not in out


def test_lint_flags_margins_that_do_nothing():
    """min_margin only matters where a roll happened: not on a miss, a self action or a hold's turn."""
    cross = {k: v for k, v in next(a for a in R.common_actions() if a["id"] == "cross").items() if k != "source"}
    dz = {"cond": "dazed", "min_margin": 2}

    def warns(a):
        return " | ".join(B.lint(a)[1])

    step = {"step": "condition", "cond": "dazed", "min_margin": 2}
    assert "min_margin has no effect" not in warns(dict(cross, on_hit=[step]))
    assert any("min_margin has no effect" in e for e in B.lint(dict(cross, on_miss=[{**step, "on": "self"}]))[0])
    hold = {"step": "submission", "hold": {"conditions": [dz]}}
    assert "submission.hold.conditions: min_margin" in warns(dict(cross, on_hit=[hold]))
    guard = {k: v for k, v in next(a for a in R.common_actions() if a["id"] == "guard").items() if k != "source"}
    assert "on_hit: condition min_margin has no effect" in warns(dict(guard, on_hit=[{**step, "on": "self"}]))
    assert "min_margin has no effect" not in warns(dict(cross, on_hit=[{**step, "on": "self"}]))  # on a hit: rolled


class TestNarratorTextLength:
    """The narrator line shows `narration`, else `description`, in parentheses: over 100 characters warns."""

    @staticmethod
    def flurry(**text):
        jab = {
            k: v
            for k, v in next(a for a in R.common_actions() if a["id"] == "jab").items()
            if k not in ("source", "narration", "description")
        }
        return dict(jab, id="red_zone_flurry", **text)

    @staticmethod
    def length_warnings(a, scope="common"):
        return [w for w in B.lint(a, scope=scope)[1] if "narrator's text" in w]

    def test_a_long_description_without_narration(self):
        a = self.flurry(description="x" * 164)
        errors, _ = B.lint(a)
        assert self.length_warnings(a) == [
            "red_zone_flurry: the narrator's text (description) is 164 characters; keep it to 100 or add a "
            "shorter narration"
        ]
        assert not any("narrator's text" in e for e in errors)  # a warning, never an error

    def test_a_short_narration_covers_it(self):
        assert self.length_warnings(self.flurry(description="x" * 164, narration="y" * 40)) == []

    def test_the_limit_itself(self):
        assert self.length_warnings(self.flurry(description="x" * 100)) == []
        assert len(self.length_warnings(self.flurry(description="x" * 101))) == 1

    def test_a_long_narration_names_its_field(self):
        (w,) = self.length_warnings(self.flurry(description="short", narration="y" * 120))
        assert "(narration) is 120 characters" in w

    def test_sheet_and_creature_actions_too(self):
        a = self.flurry(description="x" * 130)
        assert self.length_warnings(a, "sheet") and self.length_warnings(a, "creature")


def test_scenarios_are_placed_on_the_arena():
    by_id = {a["id"]: a for a in R.common_actions()}
    sc = B.scenario(by_id["tackle"], B.baseline(5), B.baseline(5))
    # tackle charges: the scenario gives the attacker a straight run-up (one free step, then the closing step)
    assert R.dist(sc["actor"], sc["target"]) == 3 and sc["to"] is not None
    assert "2 cells apart (closes in first)" in sc["notes"] and "a straight run-up of 2 cells" in sc["notes"]
    assert R.cell_dist(sc["to"], R.position(sc["defender"])) == 2
    assert B.analyze(by_id["tackle"], n=10)["blocked"] is None
    sc = B.scenario(by_id["jab"], B.baseline(5), B.baseline(5))
    assert R.dist(sc["actor"], sc["target"]) == 1
    sc = B.scenario(by_id["pull_off"], B.baseline(5), B.baseline(5))
    third = sc["others"][0]
    assert R.dist(third, sc["defender"]) == 1 and R.position(third) != R.position(sc["actor"])
    for aid in ("close_in", "back_off", "shove"):  # the movement actions find somewhere to go
        assert B.analyze(by_id[aid], n=10)["blocked"] is None, aid


def test_reach_is_how_far_a_turn_goes():
    """From how many cells away the attacker can move and use the action in one turn (speed 3 here)."""
    by_id = {a["id"]: a for a in R.common_actions()}
    reach = {k: B.analyze(by_id[k], n=10) for k in ("jab", "tackle", "close_in", "back_off", "taunt", "headbutt")}
    assert reach["jab"]["speed"] == 3 and reach["jab"]["reach"] == 4  # three steps, then next to them
    assert reach["tackle"]["reach"] == 5  # closing actions step in from 2 cells away
    assert reach["close_in"]["reach"] == 7  # a dash: twice the speed, then adjacent
    assert reach["back_off"]["reach"] == 1 and reach["headbutt"]["reach"] == 1  # no moving into those
    assert reach["taunt"]["reach"] is None  # works from anywhere
    fast = B.baseline()
    fast["speed"] = 5
    assert B.analyze(by_id["jab"], attacker=fast, n=10)["reach"] == 6


# --------------------------------------------------------------------------- object lint


def test_shipped_objects_lint_clean():
    objects = R.common_objects()
    for o in objects:
        errors, _ = B.lint_object(o, [x["name"] for x in objects if x is not o])
        assert errors == [], o["name"]


def test_object_lint():
    assert "two objects are named 'Brick'" in B.lint_object({"name": "Brick", "tags": []}, ["brick"])[0]
    errors, warnings = B.lint_object({"name": "glass", "tags": ["throwabel"]})
    assert errors == [] and any("throwabel" in w for w in warnings)
    assert B.lint_object({"name": "x", "tags": [], "at": [1, 1]})[0] == ["templates can't have 'at'"]
    assert B.lint_object({"name": "x", "tags": ["light"], "damage": "1d3"})[0]  # the dice ladder
    _, warnings = B.lint_object({"name": "stick", "tags": ["light"], "damage": "1d4", "range_mod": {"far": -2}})
    assert any("neither swingable nor throwable" in w for w in warnings)
    assert any("range_mod on an object that isn't ranged" in w for w in warnings)
    assert B.lint_object({"name": "bow", "tags": ["ranged"], "damage": "1d8", "range_mod": {"far": -1}}) == ([], [])


# --------------------------------------------------------------------------- tileset lint


def tileset(stem):
    return json.loads((paths.DATA / "tiles" / f"{stem}.json").read_text(encoding="utf-8"))


def test_shipped_tilesets_lint_clean():
    dark, light = tileset("dark"), tileset("light")
    assert B.lint_tileset(dark, [light]) == ([], []) and B.lint_tileset(light, [dark]) == ([], [])
    assert B.lint_tileset(tileset("ascii")) == ([], [])


def test_tileset_lint():
    dark, light = tileset("dark"), tileset("light")
    dark["tiles"]["pool_table"] = {"glyph": "▦▦", "fg": "#226622"}
    assert "tile 'pool_table' isn't in light: drawn as its default there" in B.lint_tileset(light, [dark])[1]
    dark["tiles"]["pool_table"]["glyph"] = "😀x"
    assert "glyph '😀' is not single-width" in B.lint_tileset(dark)[0]
    light["defaults"].insert(0, {"tags": ["bar"], "tile": "bar_counter"})  # rule 5 (bar) can't be reached now
    assert any("default rule 5 (bar -> bar_counter) can never match: rule 1" in w for w in B.lint_tileset(light)[1])
    assert B.lint_tileset([]) == (["a tileset must be a JSON object"], [])


def test_a_cold_tile():
    """gore-effects: a tile's `cold` is a boolean; anything else is reported."""
    dark = tileset("dark")
    dark["tiles"]["ice"] = {"glyph": "░░", "fg": "#ccddee", "cold": True}
    assert B.lint_tileset(dark)[0] == []
    dark["tiles"]["ice"]["cold"] = "yes"
    assert any("cold" in e for e in B.lint_tileset(dark)[0])
