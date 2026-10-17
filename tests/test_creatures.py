"""Creature types and generic creatures: `creature_type` on sheets (humanoid by default), actions gated by
`requires.self_type` / `target_type`, the common pool filtered by type, and common_creatures/ templates
spawned as separate, uniquely named instances (each its own sheet in the fight's folder), from the CLI, from
fight.py --creature and from the roster."""

from __future__ import annotations

import asyncio
import json
import sys

import pytest
from textual.widgets import DataTable, OptionList

import fight as F
import resolve as R
from conftest import ScriptedRNG, action, common, saved_status

HIT = (6, 5)


@pytest.fixture(autouse=True)
def _own_pool(tmp_path, monkeypatch):
    """An empty ground for each test."""
    monkeypatch.setattr(R, "POOL", [])


@pytest.fixture
def den(tmp_path):
    return tmp_path / "fight"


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
        R.set_range(a, w, "striking")
        bite = action(id="bite", requires={"self_type": ["beast"]})
        assert R.why_not(bite, w, a, set(), None) is None
        assert R.why_not(bite, a, w, set(), None) == "actor is not beast"

    def test_target_type_gate(self, make_char):
        a, b = make_char("A"), make_char("B")
        w = make_char("W", creature_type="beast")
        R.set_range(a, w, "striking")
        R.set_range(a, b, "striking")
        insult = action(id="insult", requires={"target_type": ["humanoid"]})
        assert R.why_not(insult, a, b, set(), None) is None
        assert R.why_not(insult, a, w, set(), None) == "defender is not humanoid"
        assert R.why_not(common("taunt"), a, w, set(), None) == "defender is not humanoid"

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
    def test_instances_are_separate_and_uniquely_named(self, den):
        w1, w2 = R.spawn_creature("wolf", den, count=2)
        assert (w1["name"], w2["name"]) == ("Wolf", "Wolf 2")
        assert w1["_path"] != w2["_path"] and {p.name for p in den.iterdir()} == {"wolf.json", "wolf_2.json"}
        R.st(w1)["hp"] -= 5
        R.st(w1)["conditions"]["dazed"] = 1
        assert R.st(w2)["hp"] == R.st(w2)["max_hp"] and R.st(w2)["conditions"] == {}
        assert w1["actions"] is not w2["actions"]
        assert R.creature_type(w1) == "beast" and w1["creature"] == "wolf"

    def test_names_avoid_the_scene_and_the_folder(self, den):
        R.spawn_creature("wolf", den)
        (w,) = R.spawn_creature("wolf", den, taken=["Wolf 2"])
        assert w["name"] == "Wolf 3"
        (d,) = R.spawn_creature("guard_dog", den, taken=["Guard dog"])
        assert d["name"] == "Guard dog 2" and d["_path"].endswith("guard_dog_2.json")

    def test_the_sheet_file_has_no_status(self, den):
        """A spawned instance is a definition: its status in a fight lives in that fight's state."""
        (w,) = R.spawn_creature("wolf", den)
        assert "current_status" not in json.loads(open(w["_path"]).read())
        assert w["current_status"] == w["starting_status"]
        R.st(w)["hp"] -= 5  # bitten
        R.save(w)
        assert "current_status" not in json.loads(open(w["_path"]).read())
        assert saved_status(w["_path"])["hp"] == w["starting_status"]["hp"] - 5

    def test_hp_and_stamina_follow_the_builder(self, den):
        (w,) = R.spawn_creature("wolf", den)
        end = w["stats"]["END"]
        assert R.st(w)["max_hp"] == 18 + 2 * end and R.st(w)["max_stamina"] == 10 + end

    def test_unknown_creature(self, den):
        with pytest.raises(SystemExit, match="known: wolf"):
            R.spawn_creature("dragon", den)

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

    def test_two_wolves_fight_as_two(self, make_char, den):
        a = make_char("A")
        w1, w2 = R.spawn_creature("wolf", den, count=2)
        scene = [a, w1, w2]
        R.set_range(a, w1, "clinch")
        R.st(a)["conditions"]["prone"] = None
        bite = next(x for x in R.all_actions(w2) if x["id"] == "bite")
        R.set_range(a, w2, "striking")
        R.resolve(w2, bite, a, None, ScriptedRNG(*HIT, 3), scene)
        R.resolve(w1, common("pin"), a, None, ScriptedRNG(*HIT), scene)
        assert R.st(a)["pinned_by"] == "Wolf"
        assert R.st(a)["range"] == {"Wolf": "clinch", "Wolf 2": "striking"}
        assert R.st(w2)["range"] == {"A": "striking"}  # the wolves aren't in reach of each other
        for c in scene:
            R.save(c)
        assert saved_status(w1["_path"])["range"] == {"A": "clinch"}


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

    def test_wolf_cant_jab(self, capsys, den, make_char):
        b = make_char("B")
        run(capsys, "spawn-creature", "wolf", "--out", den)
        w = str(den / "wolf.json")
        run(capsys, "range", w, b["_path"], "striking")
        with pytest.raises(SystemExit, match="no action 'jab'"):
            R.main(["act", w, "jab", b["_path"]])
        code, out = run(capsys, "act", w, "bite", b["_path"], "--seed", 1)
        assert code == 0 and out["actor"] == "Wolf"


# =========================================================================== TUI


def drive(chars, test, init=(), creature_dir=None):
    from test_fight import RecordingApp

    app = RecordingApp(chars, "", None, None, creature_dir)
    app.rng = ScriptedRNG(*init)

    async def go():
        async with app.run_test(size=(180, 60)) as pilot:
            await pilot.pause()
            await test(app, pilot)

    asyncio.run(go())
    return app


class TestTUI:
    def test_spawning_two_wolves(self, make_char, den):
        a, b = make_char("A", initiative=9), make_char("B", initiative=1)

        async def t(app, pilot):
            app.rng = ScriptedRNG(5, 5)
            assert app.spawn_creature("wolf") == (None, "Wolf")
            assert app.spawn_creature("wolf") == (None, "Wolf 2")
            assert {"Wolf", "Wolf 2"} <= set(app.order) and app.actor["name"] == "A"
            assert "+ spawned Wolf 2 (beast)" in app.logged
            rows = app.query_one("#status", DataTable)
            names = [str(rows.get_row_at(i)[1]) for i in range(rows.row_count)]
            assert "Wolf [beast] (wolf pack)" in names and "Wolf 2 [beast] (wolf pack)" in names  # one pack
            assert {p.name for p in den.glob("*.json")} == {"wolf.json", "wolf_2.json"}  # + fight.settings

        drive([a, b], t, init=(1, 1), creature_dir=den)

    def test_spawn_needs_a_folder(self, make_char):
        a, b = make_char("A"), make_char("B")

        async def t(app, pilot):
            assert app.spawn_creature("wolf") == ("no creature folder for this fight", None)

        drive([a, b], t, init=(1, 1))

    def test_roster_spawn_row(self, make_char, den):
        a, b = make_char("A", initiative=9), make_char("B", initiative=1)

        async def t(app, pilot):
            await pilot.press("f")
            await pilot.pause()
            ol = app.screen.query_one("#rosterlist", OptionList)
            ol.highlighted = ol.get_option_index("sguard_dog")
            await pilot.pause()
            assert "Guard dog (beast)" in str(app.screen.query_one("#rosterdetail").render())
            app.rng = ScriptedRNG(4)
            await pilot.press("enter")
            await pilot.pause()
            assert "Guard dog" in app.order
            ids = [o.id for o in app.screen.query_one("#rosterlist", OptionList).options]
            assert "lGuard dog" in ids  # in the fight now, so it can also leave

        drive([a, b], t, init=(1, 1), creature_dir=den)

    def test_a_beast_only_sees_its_moves(self, make_char, den):
        a = make_char("A", initiative=0)
        (w,) = R.spawn_creature("wolf", den)
        R.set_range(a, w, "striking")
        for c in (a, w):
            R.save(c)

        async def t(app, pilot):
            assert app.actor["name"] == "Wolf"
            ol = app.query_one("#actions", OptionList)
            ids = {ol.get_option_at_index(i).id for i in range(ol.option_count)}
            assert "bite" in ids and "jab" not in ids

        drive([a, R.load(w["_path"])], t, init=(1, 10))


class TestMain:
    @pytest.fixture
    def ran(self, monkeypatch):
        apps = []
        monkeypatch.setattr(F.FightApp, "run", lambda self: apps.append(self))
        return apps

    def test_creatures_before_the_fight(self, monkeypatch, ran, make_char, tmp_path):
        a = make_char("A")
        logs = tmp_path / "logs"
        monkeypatch.setattr(
            sys, "argv",
            ["fight.py", a["_path"], "--creature", "wolf", "--creature", "wolf", "--logs", str(logs)],
        )
        assert F.main() == 0
        app = ran[0]
        assert [c["name"] for c in app.chars] == ["A", "Wolf", "Wolf 2"]
        assert app.creature_dir.parent == logs and app.log_path == logs / f"{app.creature_dir.name}.txt"
        assert {p.name for p in app.creature_dir.iterdir()} == {"wolf.json", "wolf_2.json"}

    def test_creatures_alone_count(self, monkeypatch, ran, tmp_path):
        monkeypatch.setattr(
            sys, "argv",
            ["fight.py", "--creature", "wolf", "--creature", "guard_dog", "--logs", str(tmp_path), "--no-log"],
        )
        assert F.main() == 0
        assert [c["name"] for c in ran[0].chars] == ["Wolf", "Guard dog"]

    def test_unknown_creature(self, monkeypatch, ran, make_char, tmp_path):
        a = make_char("A")
        monkeypatch.setattr(sys, "argv", ["fight.py", a["_path"], "--creature", "dragon", "--logs", str(tmp_path)])
        with pytest.raises(SystemExit, match="no common creature 'dragon'"):
            F.main()
