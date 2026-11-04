"""Creature types and generic creatures: `creature_type` on sheets (humanoid by default), actions gated by
`requires.self_type` / `target_type`, the common pool filtered by type, and common_creatures/ templates
spawned as separate, uniquely named instances (each its own sheet in the fight's folder), from the CLI, from
fight.py --creature and from the roster."""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

import pytest
from textual.widgets import OptionList

from fights import fight as F
from fights.engine import filenames as FN
from fights.engine import resolve as R
from conftest import (
    ScriptedDice,
    action,
    common,
    initiative,
    saved_grapples,
    saved_status,
    spawn_creature,
    rec,
    Events,
    use_grid,
)
from fight_harness import press, settled, start

HIT = {"attack": 6, "defense": 5}


@pytest.fixture(autouse=True)
def _own_pool(tmp_path, monkeypatch):
    """An empty ground for each test."""
    pass


@pytest.fixture
def den(tmp_path):
    return tmp_path / "den"


# =========================================================================== types


class TestTypes:
    def test_default_is_humanoid(self, make_char):
        assert R.creature_type(make_char("A")) == "humanoid"

    def test_load_rejects_unknown_types(self, make_char):
        with pytest.raises(SystemExit, match="creature_type"):
            make_char("A", creature_type="dragon")

    def test_self_type_gate(self, make_char):
        a = make_char("A")
        w = make_char("W", creature_type="beast")
        R.set_range_scene(a, w, "striking")
        bite = action(id="bite", requires={"self_type": ["beast"]})
        assert R.why_not(w.session.state, R.Command(actor=w, action=bite, target=a, others=(), env=set())) is None
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=bite, target=w, others=(), env=set()))
            == "actor is not beast"
        )

    def test_target_type_gate(self, make_char):
        a, b = make_char("A"), make_char("B")
        w = make_char("W", creature_type="beast")
        R.set_range_scene(a, w, "striking")
        R.set_range_scene(a, b, "striking")
        insult = action(id="insult", requires={"target_type": ["humanoid"]})
        assert R.why_not(a.session.state, R.Command(actor=a, action=insult, target=b, others=(), env=set())) is None
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=insult, target=w, others=(), env=set()))
            == "defender is not humanoid"
        )
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=common("taunt"), target=w, others=(), env=set()))
            == "defender is not humanoid"
        )

    def test_common_pool_is_filtered_by_type(self, make_char):
        a = make_char("A")
        w = make_char("W", creature_type="beast")
        human, beast = {x["id"] for x in R.all_actions(a)}, {x["id"] for x in R.all_actions(w)}
        assert human == {x["id"] for x in R.common_actions()}
        assert beast < human and "jab" not in beast and {"close_in", "flee", "pin"} <= beast

    def test_own_action_can_reuse_a_humanoid_only_id(self, make_char):
        w = make_char("W", creature_type="beast", actions=[action(id="jab", name="paw swipe")])
        jab = next(x for x in R.all_actions(w) if x["id"] == "jab")
        assert jab["name"] == "paw swipe" and jab["source"] == "character"


# =========================================================================== spawning


class TestSpawn:
    def test_instances_are_separate_and_uniquely_named(self, den, fight):
        w1, w2 = spawn_creature(fight, "wolf", den, count=2)
        assert (w1["name"], w2["name"]) == ("Wolf 1", "Wolf 2")
        assert w1["_path"] != w2["_path"] and {p.stem for p in den.iterdir()} == {R.fid(w1), R.fid(w2)}
        assert R.fid(w1) != R.fid(w2) and all(FN.is_uuid_name(p) for p in den.iterdir())  # <uuid4>.json
        R.st(w1)["hp"] -= 5
        R.st(w1)["conditions"]["dazed"] = 1
        assert R.st(w2)["hp"] == R.st(w2)["max_hp"] and R.st(w2)["conditions"] == {}
        assert w1["actions"] is not w2["actions"]
        assert R.creature_type(w1) == "beast" and w1["creature"] == "wolf"

    def test_an_old_instance_file(self, den, fight):
        """creatures, "An old instance file": a fight folder's `wolf_1.json` from before uuid names loads, id wolf_1."""
        tpl = R.creature_template("wolf")
        old = R.creature_sheet(tpl, "Wolf 1")
        del old["_id"]
        den.mkdir(parents=True, exist_ok=True)
        (den / "wolf_1.json").write_text(json.dumps(old), encoding="utf-8")
        w = R.load(str(den / "wolf_1.json"))
        assert w["name"] == "Wolf 1" and R.fid(w) == "wolf_1"
        (w2,) = spawn_creature(fight, "wolf", den)  # its name taken: the next is Wolf 2, in a uuid file
        assert w2["name"] == "Wolf 2" and FN.is_uuid_name(w2["_path"])

    def test_a_lone_instance_is_numbered(self, den, fight):
        (w,) = spawn_creature(fight, "wolf", den)
        assert w["name"] == "Wolf 1" and FN.is_uuid_name(w["_path"]) and R.fid(w) == Path(w["_path"]).stem

    def test_more_instances_later_continue_the_numbers(self, den, fight):
        (w,) = spawn_creature(fight, "wolf", den, taken=["Wolf 1"])
        assert w["name"] == "Wolf 2"

    def test_an_old_fight_with_a_bare_name_continues_from_2(self, den, fight):
        """A fight from before numbering has a bare "Wolf": the next one is "Wolf 2", never "Wolf 1"."""
        (w,) = spawn_creature(fight, "wolf", den, taken=["Wolf"])
        assert w["name"] == "Wolf 2"

    def test_names_avoid_the_scene_and_the_folder(self, den, fight):
        spawn_creature(fight, "wolf", den)
        (w,) = spawn_creature(fight, "wolf", den, taken=["Wolf 2"])
        assert w["name"] == "Wolf 3"
        (d,) = spawn_creature(fight, "guard_dog", den, taken=["Guard dog"])
        assert d["name"] == "Guard dog 2" and FN.is_uuid_name(d["_path"])

    def test_the_sheet_file_has_no_status(self, den, fight):
        """A spawned instance is a definition: its status in a fight lives in that fight's state."""
        (w,) = spawn_creature(fight, "wolf", den)
        assert "current_status" not in json.loads(open(w["_path"]).read())
        assert R.st(w) == w["starting_status"]
        R.st(w)["hp"] -= 5  # bitten
        w.session.save()
        assert "current_status" not in json.loads(open(w["_path"]).read())
        assert saved_status(w["_path"])["hp"] == w["starting_status"]["hp"] - 5

    def test_hp_and_stamina_follow_the_builder(self, den, fight):
        (w,) = spawn_creature(fight, "wolf", den)
        end = w["stats"]["END"]
        assert R.st(w)["max_hp"] == 18 + 2 * end and R.st(w)["max_stamina"] == 10 + end

    def test_unknown_creature(self, den, fight):
        with pytest.raises(SystemExit, match="known: wolf"):
            spawn_creature(fight, "dragon", den)

    @pytest.mark.parametrize(
        "bad, err",
        [
            ({"color": "grey"}, "unknown fields"),
            ({"id": "Big Wolf"}, "snake_case"),
            ({"creature_type": "dragon"}, "creature_type"),
            ({"stats": {"STR": 5}}, "stats must have"),
            ({"hp": 0}, "hp must be"),
            ({"willing_to_yield": "no"}, "willing_to_yield"),
        ],
    )
    def test_check_creature(self, bad, err):
        tpl = {**R.creature_template("wolf"), **bad}
        assert err in R.check_creature(tpl)

    def test_two_wolves_fight_as_two(self, make_char, den, fight):
        a = make_char("A")
        w1, w2 = spawn_creature(fight, "wolf", den, count=2)
        scene = [a, w1, w2]
        a.session.set_range(a, w1, "clinch")
        R.st(a)["conditions"]["prone"] = None
        bite = next(x for x in R.all_actions(w2) if x["id"] == "bite")
        R.set_range_scene(a, w2, "striking")
        w2.session.resolve(R.Command(actor=w2, action=bite, target=a, others=scene), ScriptedDice(HIT | {"damage": 3}))
        w1.session.resolve(R.Command(actor=w1, action=common("pin"), target=a, others=scene), ScriptedDice(HIT))
        assert R.pinned_by(a) == R.fid(w1)
        assert R.reach_of(a) == {R.fid(w1): "clinch", R.fid(w2): "striking"}
        assert R.reach_of(w2) == {"A": "striking"}  # the wolves aren't in reach of each other
        for c in scene:
            c.session.save()
        assert sorted(g["kind"] for g in saved_grapples()) == ["clinch", "pin"]  # w1 clinches and pins A


# =========================================================================== fixed creatures


@pytest.fixture
def trap(den, fight):
    (t,) = spawn_creature(fight, "blade_trap", den)
    return t


@pytest.fixture
def turret(den, fight):
    (t,) = spawn_creature(fight, "crossbow_turret", den)
    return t


def at(*pairs):
    """Place each fighter on its cell (the default arena): at((a, (3, 4)), (b, (4, 4))) -> [a, b]."""
    chars = [c for c, _ in pairs]
    for c, cell in pairs:
        R.place_scene(c, cell, chars)
    return chars


class TestFixed:
    def test_the_template_flag_reaches_the_instance(self, trap):
        assert R.fixed(trap) and trap["fixed"] is True and R.creature_type(trap) == "construct"
        assert trap["side"] == "traps" and R.st(trap)["max_hp"] == 30

    def test_only_its_own_actions(self, trap):
        acts = R.all_actions(trap)
        assert [a["id"] for a in acts] == ["swing"] and acts[0]["source"] == "character"

    def test_a_non_fixed_construct_gets_the_open_pool(self, make_char):
        c = make_char("Golem", creature_type="construct")
        ids = {a["id"] for a in R.all_actions(c)}
        assert {"close_in", "wait", "tackle"} <= ids and "jab" not in ids

    def test_never_moves(self, make_char, trap):
        a = make_char("A")
        scene = at((a, (2, 2)), (trap, (5, 5)))
        assert R.move_block(trap) == "fixed"
        assert R.reachable(trap, scene) == {(5, 5): 0}
        swing = R.all_actions(trap)[0]
        assert (
            R.why_not(
                trap.session.state, R.Command(actor=trap, action=swing, target=a, others=scene, to=(4, 4), env=set())
            )
            == "can't move: fixed"
        )

    def test_a_shove_does_nothing(self, make_char, trap):
        a = make_char("A")
        scene = at((a, (3, 4)), (trap, (4, 4)))
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("shove"), target=trap, others=scene),
                ScriptedDice({"attack": 10, "defense": 1}),
            )
        )
        assert ev["result"] in ("hit", "crit") and R.position(trap) == (4, 4)
        assert ev["push_blocked"] == 1 and ev["pushed"] == 0
        assert not any("driven_back" in f for f in ev["flags"]) and "cornered" not in R.st(trap)["conditions"]

    def test_no_grapple(self, make_char, turret):
        a = make_char("A", stats={"STR": 8})
        scene = at((a, (3, 4)), (turret, (5, 4)))
        assert (
            R.why_not(
                a.session.state, R.Command(actor=a, action=common("tackle"), target=turret, others=scene, env=set())
            )
            == "Crossbow turret 1 can't be grappled"
        )
        R.place_scene(a, (4, 4), scene)
        assert (
            R.why_not(
                a.session.state, R.Command(actor=a, action=common("grab"), target=turret, others=scene, env=set())
            )
            == "Crossbow turret 1 can't be grappled"
        )

    def test_no_pin_drag_throw_or_compulsion(self, make_char, trap):
        a = make_char("A", stats={"STR": 8, "TEC": 6})
        scene = at((a, (3, 4)), (trap, (4, 4)))
        a.session.set_range(a, trap, "clinch")  # a setup only: no action gets there
        R.st(trap)["conditions"]["prone"] = None
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=common("pin"), target=trap, others=scene, env=set()))
            == "Blade trap 1 can't be grappled"
        )
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=common("drag"), target=trap, others=scene, env=set()))
            == "Blade trap 1 can't be moved"
        )
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=common("throw"), target=trap, others=scene, env=set()))
            == "Blade trap 1 can't be moved"
        )
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=common("fear"), target=trap, others=scene, env=set()))
            == "Blade trap 1 can't be compelled"
        )
        sub = action(submission=True, range=["clinch"])
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=sub, target=trap, others=scene, env=set()))
            == "Blade trap 1 can't be grappled"
        )
        assert (
            R.why_not(
                a.session.state, R.Command(actor=a, action=common("arm_bar"), target=trap, others=scene, env=set())
            )
            == "defender is not humanoid"
        )

    def test_never_pinned(self, trap):
        ev = Events()
        assert R.apply_all(trap, [("pinned", None), ("dazed", None)], ev) == ["dazed"]
        R.apply(trap, "pinned", ev)
        assert not R.has(trap, "pinned") and R.pinned_by(trap) is None

    def test_walking_past(self, make_char, trap):
        a = make_char("A")
        scene = at((a, (3, 4)), (trap, (4, 4)))
        assert R.enemies_adjacent(a, scene) == []
        assert R.reach_problem(a, (6, 4), scene) is None  # 3 steps, round the trap: no zone of control

    def test_no_flanking(self, make_char, trap):
        a, b = make_char("A", side="x"), make_char("B")
        scene = at((a, (3, 4)), (b, (4, 4)), (trap, (5, 4)))
        sides = {R.fid(trap): "x"}
        assert R.allied(a, trap, sides) and R.flank_ally(a, b, scene, sides) is None
        c = make_char("C", side="x")
        R.place_scene(c, (5, 5), scene + [c])
        assert R.flank_ally(a, b, scene + [c], sides) is c  # an ordinary ally still flanks

    def test_no_nerve(self, make_char, trap):
        a = make_char("A")
        scene = at((a, (3, 4)), (trap, (4, 4)))
        R.st(trap)["hp"] = 10
        rng = ScriptedDice(HIT | {"damage": 3})  # attack, defense, damage: no nerve d10 after
        ev = rec(a.session.resolve(R.Command(actor=a, action=action(damage="1d4"), target=trap, others=scene), rng))
        assert R.st(trap)["hp"] <= 0.3 * R.st(trap)["max_hp"]
        assert ev["nerve_check"] is None and not any("wants_to_yield" in f for f in ev["flags"])
        assert R.compulsion(trap) is None and not R.st(trap)["low_hp_checked"]

    def test_idle_without_anyone_in_reach(self, make_char, trap, turret):
        a = make_char("A")
        scene = at((a, (2, 2)), (trap, (6, 6)), (turret, (7, 2)))
        assert R.fixed_idle(trap, set(), scene)  # the blade reaches the cells next to it only
        assert not R.fixed_idle(turret, set(), scene)  # the turret sees A
        R.place_scene(a, (5, 6), scene)
        assert not R.fixed_idle(trap, set(), scene)
        assert not R.fixed_idle(a, set(), scene)  # only fixtures are ever idle

    def test_never_turns_on_its_own_side(self, make_char, turret, den, fight):
        """Two turrets of one side that see each other and nobody else: each skips its turn, and the AI never
        suggests a shot at the other (a fixture has no `wait`, so the least bad shot used to be its pick)."""
        from fights.engine import ai as AI

        (other,) = spawn_creature(fight, "crossbow_turret", den, taken=[turret["name"]])
        a = make_char("A")
        scene = at((turret, (2, 2)), (other, (6, 2)))  # nobody but the other turret
        assert R.allied(turret, other)
        assert R.fixed_idle(turret, set(), scene)  # only its own side in sight
        assert not [r for r in AI.suggest(turret, scene, set()) if r["target"] is other]
        scene.append(a)
        R.place_scene(a, (4, 6), scene)
        assert not R.fixed_idle(turret, set(), scene)
        picks = AI.suggest(turret, scene, set())
        assert picks and all(r["target"] is a for r in picks)

    def test_a_turret_shoots_past_the_horizon(self, make_char, turret, den, tmp_path, fight):
        """A fixture never marches, so the FIGHT profile's horizon doesn't hide an enemy it can shoot. On The Bridge
        the rules saw the shot (no skip) while the AI saw only its own side near (shots it never takes, so not even
        the look at everyone), and auto-play paused on "no legal move"."""
        from fights.engine import ai as AI

        path = tmp_path / "long.json"
        path.write_text(json.dumps({"name": "Long", "rows": ["." * 40] * 3, "legend": {}}), encoding="utf-8")
        grid = R.load_map(str(path))
        use_grid(fight, grid)
        (other,) = spawn_creature(fight, "crossbow_turret", den, taken=[turret["name"]])
        a = make_char("A")
        scene = [turret, other, a]
        R.place_scene(turret, (1, 1), scene, grid)
        R.place_scene(other, (5, 0), scene, grid)  # its own side, in sight and near
        R.place_scene(a, (35, 1), scene, grid)
        assert R.shot_dist((1, 1), (35, 1), grid) > AI.horizon(turret, AI.FIGHT)
        assert not R.fixed_idle(turret, set(), scene, grid)
        picks = AI.suggest(turret, scene, set(), grid=grid, budget=AI.FIGHT)
        assert picks and picks[0]["target"] is a

    def test_lint(self):
        from fights.engine import balance as B

        tpl = {k: v for k, v in R.creature_template("blade_trap").items() if k != "actions"}
        errors, _ = B.lint_creature(tpl)
        assert errors == ["a fixed creature needs its own actions"]
        assert R.check_creature(tpl) == "a fixed creature needs its own actions"
        _, warnings = B.lint_creature(dict(R.creature_template("blade_trap"), speed=3))
        assert "speed is ignored: a fixed creature never moves" in warnings
        assert B.lint_creature(R.creature_template("blade_trap"))[0] == []

    def test_lint_sheet(self, make_char):
        from fights.engine import balance as B

        c = {k: v for k, v in make_char("Statue", fixed=True).items() if not k.startswith("_")}
        c.pop("current_status", None)
        assert "a fixed creature needs its own actions" in B.lint_sheet(c)[0]
        assert B.lint_sheet(dict(c, actions=[action()]))[0] == []


# =========================================================================== CLI


def run(capsys, *argv):
    code = R.main([str(x) for x in argv])
    return code, json.loads(capsys.readouterr().out)


class TestCLI:
    def test_creatures(self, capsys):
        code, out = run(capsys, "creatures")
        wolf = next(t for t in out["creatures"] if t["id"] == "wolf")
        assert code == 0 and wolf["creature_type"] == "beast" and "bite" in wolf["actions"]

    def test_spawn_creature(self, capsys, den, make_char):
        a = make_char("Wolf")  # a fighter who happens to be called Wolf is already in the fight
        code, out = run(capsys, "spawn-creature", "wolf", "--out", den, "-n", 2, "--with", a["_path"])
        assert code == 0 and [s["name"] for s in out["spawned"]] == ["Wolf 2", "Wolf 3"]
        assert R.load(out["spawned"][1]["path"])["name"] == "Wolf 3"
        assert [s["id"] for s in out["spawned"]] == [Path(s["path"]).stem for s in out["spawned"]]
        assert out["names"] == {s["id"]: s["name"] for s in out["spawned"]}

    def test_wolf_cant_jab(self, capsys, den, make_char):
        b = make_char("B")
        _, spawned = run(capsys, "spawn-creature", "wolf", "--out", den)
        w = spawned["spawned"][0]["path"]
        run(capsys, "range", w, b["_path"], "striking")
        with pytest.raises(SystemExit, match="no action 'jab'"):
            R.main(["act", w, "jab", b["_path"]])
        code, out = run(capsys, "act", w, "bite", b["_path"], "--seed", 1)
        assert code == 0 and out["actor"] == Path(w).stem and out["names"][out["actor"]] == "Wolf 1"


# =========================================================================== TUI


def drive(chars, test, init=(), creature_dir=None):
    from test_fight import RecordingApp

    app = RecordingApp(chars, "", None, None, creature_dir)
    app.dice = initiative(chars, init)

    async def go():
        async with app.run_test(size=(180, 60)) as pilot:
            await start(app, pilot)
            await test(app, pilot)

    asyncio.run(go())
    return app


class TestTUI:
    def test_spawning_two_wolves(self, make_char, den):
        a, b = make_char("A", initiative=9), make_char("B", initiative=1)

        async def t(app, pilot):
            app.dice = ScriptedDice({"initiative:Wolf 1": 5, "initiative:Wolf 2": 5})
            assert app.spawn_creature("wolf") == (None, "Wolf 1")
            assert app.spawn_creature("wolf") == (None, "Wolf 2")
            assert {"Wolf 1", "Wolf 2"} <= {app.by_id(i)["name"] for i in app.order} and app.actor["name"] == "A"
            assert "+ spawned Wolf 2 (beast)" in app.logged
            from test_fight import roster_of

            rows = roster_of(app)
            assert "beast · wolf pack" in rows["Wolf 1"][1] and "beast · wolf pack" in rows["Wolf 2"][1]  # one pack
            assert {p.stem for p in den.glob("*.json")} == {R.fid(app.by_name(n)) for n in ("Wolf 1", "Wolf 2")}

        drive([a, b], t, init=(1, 1), creature_dir=den)

    def test_spawn_needs_a_folder(self, make_char):
        a, b = make_char("A"), make_char("B")

        async def t(app, pilot):
            assert app.spawn_creature("wolf") == ("no creature folder for this fight", None)

        drive([a, b], t, init=(1, 1))

    def test_roster_spawn_row(self, make_char, den):
        a, b = make_char("A", initiative=9), make_char("B", initiative=1)

        async def t(app, pilot):
            await press(pilot, "f")
            ol = app.screen.query_one("#rosterlist", OptionList)
            ol.highlighted = ol.get_option_index("sguard_dog")
            await settled(pilot)
            assert "Guard dog (beast)" in str(app.screen.query_one("#rosterdetail").render())
            app.dice = ScriptedDice({"initiative": 4})
            await press(pilot, "enter")
            dog = R.fid(app.by_name("Guard dog 1"))
            assert dog in app.order
            ids = [o.id for o in app.screen.query_one("#rosterlist", OptionList).options]
            assert f"l{dog}" in ids  # in the fight now, so it can also leave

        drive([a, b], t, init=(1, 1), creature_dir=den)

    def test_a_beast_only_sees_its_moves(self, make_char, den, fight):
        a = make_char("A", initiative=0)
        (w,) = spawn_creature(fight, "wolf", den)
        R.set_range_scene(a, w, "striking")
        for c in (a, w):
            c.session.save()

        async def t(app, pilot):
            assert app.actor["name"] == "Wolf 1"
            ol = app.query_one("#actions", OptionList)
            ids = {ol.get_option_at_index(i).id for i in range(ol.option_count)}
            assert "bite" in ids and "jab" not in ids

        drive([a, w], t, init=(1, 10))


class TestMain:
    @pytest.fixture
    def ran(self, monkeypatch):
        apps = []
        monkeypatch.setattr(
            F.FightApp, "run", lambda self: apps.append(self.fight)
        )  # the presenter: the fight it built
        return apps

    def test_creatures_before_the_fight(self, monkeypatch, ran, make_char, tmp_path):
        a = make_char("A")
        logs = tmp_path / "logs"
        monkeypatch.setattr(
            sys, "argv", ["fight.py", a["_path"], "--creature", "wolf", "--creature", "wolf", "--logs", str(logs)]
        )
        assert F.main() == 0
        app = ran[0]
        assert [c["name"] for c in app.chars] == ["A", "Wolf 1", "Wolf 2"]
        assert app.creature_dir.parent == logs and app.log_path == app.creature_dir / "log.txt"
        assert {p.stem for p in app.creature_dir.glob("*.json")} == {R.fid(c) for c in app.chars[1:]}

    def test_creatures_alone_count(self, monkeypatch, ran, tmp_path):
        monkeypatch.setattr(
            sys,
            "argv",
            ["fight.py", "--creature", "wolf", "--creature", "guard_dog", "--logs", str(tmp_path), "--no-log"],
        )
        assert F.main() == 0
        assert [c["name"] for c in ran[0].chars] == ["Wolf 1", "Guard dog 1"]

    def test_unknown_creature(self, monkeypatch, ran, make_char, tmp_path):
        a = make_char("A")
        monkeypatch.setattr(sys, "argv", ["fight.py", a["_path"], "--creature", "dragon", "--logs", str(tmp_path)])
        with pytest.raises(SystemExit, match="no common creature 'dragon'"):
            F.main()
