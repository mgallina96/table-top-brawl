"""resolve.py command line, driven through main(argv) against sheets in tmp_path."""

from __future__ import annotations

import json

import pytest

from fights.engine import paths
from fights.engine import resolve as R
from conftest import arrange, saved_grapples, saved_status

WAREHOUSE = str(paths.MAPS / "warehouse.json")


def run(capsys, *argv):
    code = R.main([str(x) for x in argv])
    return code, json.loads(capsys.readouterr().out)


@pytest.fixture
def files(make_char, tmp_path):
    """A and B on the default arena, 3 cells apart (3,4 and 6,4)."""
    a, b = make_char("A", initiative=3), make_char("B", initiative=1)
    R.set_range_scene(a, b, "apart")
    a.session.save()
    b.session.save()
    return tmp_path / "A.json", tmp_path / "B.json"


def snapshot(*paths):
    """The sheets' bytes and the CLI fight's state (None while there is none)."""
    state = R.CLI_FIGHT / R.STATE
    return [p.read_bytes() for p in paths] + [state.read_bytes() if state.exists() else None]


class TestAct:
    def test_act_saves_both(self, capsys, files):
        a, b = files
        code, ev = run(capsys, "act", a, "close_in", b, "--seed", 1)
        assert code == 0 and ev["result"] == "auto"
        pa, pb = (saved_status(p)["position"] for p in (a, b))
        assert R.cell_dist(pa, pb) == 1 and saved_grapples() == []  # striking: next to each other, no grapple
        assert "range" not in saved_status(a) and "range" not in saved_status(b)
        assert "_path" not in json.loads(a.read_text())

    def test_blocked_exits_1_and_changes_nothing(self, capsys, files):
        a, b = files
        before = snapshot(a, b)
        code, out = run(capsys, "act", a, "jab", b)
        assert code == 1
        assert out == {
            "error": "action not allowed",
            "reason": "wrong range (apart; needs striking/clinch)",
            "action": "jab",
        }
        assert snapshot(a, b) == before

    def test_then_is_saved(self, capsys, files):
        a, b = files
        assert run(capsys, "place", a, "3,2")[0] == 0
        assert run(capsys, "place", b, "4,2", "--with", a)[0] == 0
        code, ev = run(capsys, "act", a, "jab", b, "--then", "4,1", "--seed", 3)
        assert code == 0 and ev["moved_after"]["from"] == [3, 2] and ev["moved_after"]["to"] == [4, 1]
        assert saved_status(a)["position"] == [4, 1]

    def test_a_dash_refuses_a_second_move(self, capsys, files):
        a, b = files
        before = snapshot(a, b)
        code, out = run(capsys, "act", a, "close_in", b, "--then", "3,5")
        assert code == 1 and out == {
            "error": "action not allowed",
            "reason": "close_in carries the whole move: no move after it",
            "action": "close_in",
        }
        assert snapshot(a, b) == before

    def test_then_dropped_after_a_missed_shove(self, capsys, files):
        a, b = files
        run(capsys, "place", a, "3,4")
        run(capsys, "place", b, "4,4", "--with", a)
        code, ev = run(capsys, "act", a, "shove", b, "--then", "4,4", "--seed", 1)
        assert code == 0 and ev["result"] == "miss"
        assert ev["then_blocked"] == "can't reach 4,4 after the action: taken by B"
        assert saved_status(a)["position"] == [3, 4]

    def test_dry_run_changes_nothing(self, capsys, files):
        a, b = files
        before = snapshot(a, b)
        code, ev = run(capsys, "act", a, "close_in", b, "--dry-run")
        assert code == 0 and ev["beat"]
        assert snapshot(a, b) == before

    def test_seed_is_reproducible(self, capsys, files):
        a, b = files
        run(capsys, "range", a, b, "striking")
        _, e1 = run(capsys, "act", a, "jab", b, "--seed", 42, "--dry-run")
        _, e2 = run(capsys, "act", a, "jab", b, "--seed", 42, "--dry-run")
        assert e1 == e2

    def test_force(self, capsys, files):
        a, b = files
        code, ev = run(capsys, "act", a, "jab", b, "--force", "--seed", 3)
        assert code == 0
        assert ev["flags"][-1] == "forced: wrong range (apart; needs striking/clinch)"

    def test_self_action_without_defender(self, capsys, files):
        a, b = files
        before_b = b.read_bytes()
        code, ev = run(capsys, "act", a, "guard")
        assert code == 0 and ev["target"] is None
        assert saved_status(a)["conditions"] == {"guarding": None}
        assert b.read_bytes() == before_b

    def test_self_action_with_defender_ignores_it(self, capsys, files):
        a, b = files
        code, ev = run(capsys, "act", a, "guard", b)
        assert code == 0 and ev["target"] is None

    def test_pick_up_object(self, capsys, files):
        a, _ = files
        obj = '{"name":"beer bottle","tags":["light","swingable","throwable","breakable"]}'
        code, ev = run(capsys, "act", a, "pick_up", "--object", obj)
        assert code == 0 and ev["object"] == "beer bottle"
        held = saved_status(a)["holding"]
        assert held == {"name": "beer bottle", "tags": ["light", "swingable", "throwable", "breakable"]}

    def test_pick_up_without_object_blocked(self, capsys, files):
        a, _ = files
        code, out = run(capsys, "act", a, "pick_up")
        assert code == 1 and out["reason"] == "needs --object"

    def test_env(self, capsys, files):
        a, b = files
        run(capsys, "range", a, b, "striking")
        assert run(capsys, "act", a, "throw_dirt", b, "--dry-run")[0] == 1
        assert run(capsys, "act", a, "throw_dirt", b, "--env", "wall,blinding", "--dry-run")[0] == 0

    def test_same_character(self, capsys, files):
        a, _ = files
        with pytest.raises(SystemExit, match="same character"):
            R.main(["act", str(a), "jab", str(a)])

    def test_unknown_action(self, capsys, files):
        a, b = files
        with pytest.raises(SystemExit, match="no action 'nope'"):
            R.main(["act", str(a), "nope", str(b)])


class TestOtherCommands:
    def test_options(self, capsys, files):
        a, b = files
        code, out = run(capsys, "options", a, b)
        assert code == 0 and out["actor"] == "A" and out["defender"] == "B"
        usable = {u["id"] for u in out["usable"]}
        assert {"close_in", "guard", "pick_up", "taunt"} <= usable
        assert out["blocked"]["jab"].startswith("wrong range")
        assert out["blocked"]["throw_dirt"] == "scene has no 'blinding' (pass --env)"
        assert usable.isdisjoint(out["blocked"])
        assert len(usable) + len(out["blocked"]) == len(R.common_actions())
        assert out["state"]["hp_band"] == "fresh"

    def test_options_env(self, capsys, files):
        a, b = files
        _, out = run(capsys, "options", a, b, "--env", "blinding")
        assert "throw_dirt" in {u["id"] for u in out["usable"]}

    def test_options_without_defender(self, capsys, files):
        a, _ = files
        _, out = run(capsys, "options", a)
        assert out["defender"] is None
        assert out["blocked"]["jab"] == "needs a defender"
        assert "guard" in {u["id"] for u in out["usable"]}

    @pytest.mark.parametrize("r", ["apart", "striking", "clinch"])
    def test_range(self, capsys, files, r):
        a, b = files
        code, out = run(capsys, "range", a, b, r)
        assert code == 0 and out["range"] == r and out["between"] == ["A", "B"]
        assert [g["kind"] for g in saved_grapples()] == (["clinch"] if r == "clinch" else [])  # one relation, no range
        assert "range" not in saved_status(a) and "range" not in saved_status(b)
        pa, pb = (saved_status(p)["position"] for p in (a, b))
        assert out["positions"] == {"A": pa, "B": pb}
        assert (R.cell_dist(pa, pb) >= 2) == (r == "apart")  # placed to match

    def test_range_rejects_bad_value(self, capsys, files):
        a, b = files
        with pytest.raises(SystemExit):
            R.main(["range", str(a), str(b), "far"])

    def test_reset(self, capsys, files, fight):
        a, b = files
        run(capsys, "range", a, b, "clinch")
        run(capsys, "act", a, "guard")
        fight.spawn_object("beer bottle")
        before = snapshot(a, b)[:2]
        code, out = run(capsys, "reset", a, b)
        assert code == 0 and out["fight"] == str(R.CLI_FIGHT)
        assert snapshot(a, b)[:2] == before  # no sheet written
        state = json.loads((R.CLI_FIGHT / R.STATE).read_text())
        assert state["ground"] == [] and state["terrain"] == {"spent": [], "revealed": []}  # fresh
        for p in (a, b):
            d = json.loads(p.read_text())
            assert state["fighters"][p.stem] == d["starting_status"]

    def test_initiative(self, capsys, files, make_char, tmp_path):
        make_char("C", stats={"AGI": 9, "WIT": 9})  # no "initiative" field: (2*9+9)//3 = 9
        c = tmp_path / "C.json"
        a, b = files
        code, out = run(capsys, "initiative", a, b, c, "--seed", 5)
        assert code == 0
        rows = out["rolls"]
        assert [r["id"] for r in rows] == out["order"]
        assert out["names"] == {r["id"]: r["name"] for r in rows}
        assert sorted(out["order"]) == ["A", "B", "C"]
        assert {r["name"]: r["initiative"] for r in rows} == {"A": 3, "B": 1, "C": 9}
        for r in rows:
            assert 1 <= r["roll"] <= 10 and r["total"] == r["roll"] + r["initiative"]
            assert "tiebreak" not in r
        keys = [(r["total"], r["initiative"]) for r in rows]
        assert keys == sorted(keys, reverse=True)
        assert run(capsys, "initiative", a, b, c, "--seed", 5)[1] == out

    def test_status(self, capsys, files):
        a, b = files
        code, out = run(capsys, "status", a, b)
        assert code == 0 and set(out) == {"A", "B", "fight", "names"}
        assert out["names"] == {"A": "A", "B": "B"}
        assert out["A"]["hp_band"] == "fresh" and out["A"]["hp"] == 20
        assert out["fight"] == str(R.CLI_FIGHT)

    def test_status_of_the_pinned(self, capsys, files, fight):
        """A pins B (and has begun a choke): B's entry shows the pin, the clinch and the hold, derived."""
        pa, pb = files
        a, b = fight.fighter("A"), fight.fighter("B")
        fight.set_range(a, b, "clinch")
        arrange(b, pinned_by="A", submission_progress=1)
        fight.save()
        code, out = run(capsys, "status", pa, pb)
        assert code == 0
        assert (
            out["B"]["pinned_by"] == "A" and out["B"]["range"] == {"A": "clinch"} and "pinned" in out["B"]["conditions"]
        )
        assert out["B"]["hold"] == {"by": "A", "progress": 1, "locked": False}
        assert out["A"]["pinned_by"] is None and out["A"]["hold"] is None and out["A"]["range"] == {"B": "clinch"}
        assert not set(saved_status(pb)) & set(R.LEGACY_GRAPPLE_KEYS)

    def test_status_range_lists_only_those_in_reach(self, capsys, files):
        a, b = files  # three cells apart
        code, out = run(capsys, "status", a, b)
        assert out["A"]["range"] == {} and out["B"]["range"] == {}

    def test_status_of_a_newcomer_is_fresh(self, capsys, files, make_char, tmp_path):
        make_char("C")
        code, out = run(capsys, "status", tmp_path / "C.json")
        assert code == 0 and out["C"]["hp"] == 20 and out["C"]["position"] is None
        assert out["C"]["hp_band"] == "fresh"

    @pytest.fixture
    def trio(self, make_char, tmp_path):
        """Marco and Dario by the warehouse's loading door, Lucia near a pillar eleven cells away."""
        grid = R.load_map(WAREHOUSE)
        m, d, lu = make_char("Marco"), make_char("Dario"), make_char("Lucia")
        R.place_scene(m, (24, 1), [], grid)
        R.place_scene(d, (25, 1), [m], grid)
        R.place_scene(lu, (17, 12), [m, d], grid)
        for c in (m, d, lu):
            c.session.save()
        return [tmp_path / f"{n}.json" for n in ("Marco", "Dario", "Lucia")]

    def test_status_prose(self, capsys, trio):
        before = snapshot(*trio)
        assert R.main(["--map", WAREHOUSE, "status", *map(str, trio), "--prose"]) == 0
        line = capsys.readouterr().out.strip()
        assert line == (
            "Marco is by the loading door, close to Dario; Dario is by the loading door, close to Marco; "
            "Lucia is near a pillar."
        )
        assert snapshot(*trio) == before  # writes nothing

    def test_status_prose_around_one_fighter(self, capsys, trio):
        assert R.main(["--map", WAREHOUSE, "status", *map(str, trio), "--prose", "--actor", "Marco"]) == 0
        line = capsys.readouterr().out.strip()
        assert line.startswith("Marco is by the loading door") and "Lucia" not in line

    def test_status_prose_unknown_actor(self, capsys, files):
        a, b = files
        code, out = run(capsys, "status", a, b, "--prose", "--actor", "Nobody")
        assert code == 1 and out == {"error": "unknown actor", "name": "Nobody"}

    def test_status_and_reset_of_the_dead(self, capsys, files, fight):
        """B dies at 4,4: status prints where they fell (null for the living); reset clears it."""
        pa, pb = files
        a, b = fight.join(R.load(str(pa))), fight.join(R.load(str(pb)))
        fight.place(b, (4, 4))
        R.st(b)["hp"] = -30
        fight.cleanup()
        fight.save()
        code, out = run(capsys, "status", pa, pb)
        assert code == 0
        assert out["B"]["dead"] is True and out["B"]["position"] is None and out["B"]["died_at"] == [4, 4]
        assert out["A"]["died_at"] is None and out["A"]["position"] == [3, 4]
        assert run(capsys, "reset", pa, pb)[0] == 0
        cur = saved_status(pb)
        assert "died_at" not in cur and "position" not in cur

    def test_common_override(self, capsys, files, tmp_path):
        a, b = files
        pool = tmp_path / "pool.json"
        pool.write_text(
            json.dumps(
                {"actions": [{"id": "only", "name": "only", "category": "recovery", "target": "self", "cost": 0}]}
            )
        )
        _, out = run(capsys, "--common", pool, "options", a, b)
        assert [u["id"] for u in out["usable"]] == ["only"] and out["blocked"] == {}

    def test_common_override_after_cache(self, capsys, files, tmp_path):
        a, b = files
        R.common_actions()
        pool = tmp_path / "pool.json"
        pool.write_text(
            json.dumps(
                {"actions": [{"id": "only", "name": "only", "category": "recovery", "target": "self", "cost": 0}]}
            )
        )
        _, out = run(capsys, "--common", pool, "options", a)
        assert [u["id"] for u in out["usable"]] == ["only"]

    def test_requires_subcommand(self):
        with pytest.raises(SystemExit):
            R.main([])

    def test_load_error_message(self, tmp_path):
        p = tmp_path / "bad.json"
        p.write_text("{}")
        with pytest.raises(SystemExit, match="missing 'name'"):
            R.main(["status", str(p)])

    @pytest.mark.parametrize(
        "stats, msg",
        [
            ({"STR": 21}, "stat STR must be an integer 0-20"),
            ({"AGI": -1}, "stat AGI must be an integer 0-20"),
            ({"END": 5.5}, "stat END must be an integer"),
            ({"TEC": "5"}, "stat TEC must be an integer"),
            ({"WIT": True}, "stat WIT must be an integer"),
        ],
    )
    def test_load_rejects_bad_stats(self, make_char, tmp_path, stats, msg):
        import json

        c = make_char("A")
        data = json.loads(open(c["_path"]).read())
        data["stats"].update(stats)
        p = tmp_path / "bad_stats.json"
        p.write_text(json.dumps(data))
        with pytest.raises(SystemExit, match=msg):
            R.load(str(p))

    def test_a_pronoun(self, make_char, tmp_path):
        """data-validation, Scenario "A pronoun": `she` loads, `xe` fails naming `pronoun`."""
        import json

        c = make_char("A")
        data = json.loads(open(c["_path"]).read())
        for value, ok in (("she", True), ("xe", False)):
            p = tmp_path / f"pronoun_{value}.json"
            p.write_text(json.dumps({**data, "pronoun": value}))
            if ok:
                assert R.load(str(p))["pronoun"] == "she"
            else:
                with pytest.raises(SystemExit, match="pronoun"):
                    R.load(str(p))

    def test_load_rejects_missing_stat(self, make_char, tmp_path):
        import json

        c = make_char("A")
        data = json.loads(open(c["_path"]).read())
        del data["stats"]["NRV"]
        p = tmp_path / "nostat.json"
        p.write_text(json.dumps(data))
        with pytest.raises(SystemExit, match="stats missing NRV"):
            R.load(str(p))

    def test_load_accepts_stat_bounds(self, make_char, tmp_path):
        import json

        c = make_char("A")
        data = json.loads(open(c["_path"]).read())
        data["stats"].update({"STR": 20, "AGI": 0})
        p = tmp_path / "edge.json"
        p.write_text(json.dumps(data))
        assert R.load(str(p))["stats"]["STR"] == 20


class TestTheDead:
    @pytest.fixture
    def dead(self, make_char, tmp_path):
        make_char("Dario", current={"hp": -30, "conditions": {"down": None}, "died_at": [5, 5]})
        return tmp_path / "Dario.json"

    def test_acting_next_to_a_body(self, capsys, files, dead):
        a, b = files
        assert run(capsys, "range", a, b, "striking")[0] == 0
        code, ev = run(capsys, "act", a, "jab", b, "--with", dead, "--seed", 1)
        assert code == 0 and ev.get("error") is None and ev["result"] in ("hit", "miss", "crit")
        cur = saved_status(dead)
        assert "position" not in cur and cur["died_at"] == [5, 5]
        code, out = run(capsys, "options", a, b, "--with", dead)
        assert code == 0 and out.get("error") is None

    def test_placing_a_corpse(self, capsys, dead):
        before = dead.read_bytes()
        code, out = run(capsys, "place", dead, "3,4")
        assert code == 1 and out == {"error": "can't place", "reason": "Dario is dead"}
        assert dead.read_bytes() == before

    def test_range_with_a_corpse(self, capsys, files, dead):
        a, _ = files
        before = snapshot(a, dead)
        code, out = run(capsys, "range", a, dead, "striking")
        assert code == 1 and out["reason"] == "Dario is dead"
        assert snapshot(a, dead) == before


class TestFightState:
    """The CLI keeps the statuses and the ground in its fight's folder (--fight, default logs/cli/), never in the
    sheets."""

    @pytest.fixture
    def striking(self, capsys, files):
        a, b = files
        assert run(capsys, "range", a, b, "striking")[0] == 0
        return a, b

    def test_act_leaves_the_sheets_and_records_the_hit(self, capsys, striking, tmp_path):
        a, b = striking
        before = [a.read_bytes(), b.read_bytes()]
        default = (R.CLI_FIGHT / R.STATE).read_bytes()
        elsewhere = tmp_path / "bar"
        code, ev = run(capsys, "--fight", elsewhere, "act", a, "jab", b)
        assert code == 1 and ev["error"] == "not placed"  # a fight of its own: nobody is placed there yet
        assert run(capsys, "--fight", elsewhere, "range", a, b, "striking")[0] == 0
        mid = (elsewhere / R.STATE).read_bytes()
        for seed in range(1, 40):  # a seed whose jab lands
            code, ev = run(capsys, "--fight", elsewhere, "act", a, "jab", b, "--seed", seed, "--dry-run")
            if ev["result"] in ("hit", "crit"):
                break
        assert (elsewhere / R.STATE).read_bytes() == mid  # a dry run writes nothing
        code, ev = run(capsys, "--fight", elsewhere, "act", a, "jab", b, "--seed", seed)
        assert code == 0 and ev["result"] in ("hit", "crit")
        assert [a.read_bytes(), b.read_bytes()] == before  # the sheets stay as committed
        state = json.loads((elsewhere / R.STATE).read_text())
        assert state["fighters"]["B"]["hp"] == 20 - ev["damage"] and set(state["fighters"]) == {"A", "B"}
        assert state["ground"] == []
        assert (R.CLI_FIGHT / R.STATE).read_bytes() == default  # the default fight is untouched

    def test_the_sheets_have_no_status(self, capsys, striking):
        a, b = striking
        run(capsys, "act", a, "guard")
        assert "current_status" not in json.loads(a.read_text())
        assert "guarding" in saved_status(a)["conditions"]

    def test_spawn_saves_the_ground(self, capsys, tmp_path):
        assert run(capsys, "--fight", tmp_path / "x", "spawn", "beer bottle")[0] == 0
        assert [o["name"] for o in json.loads((tmp_path / "x" / R.STATE).read_text())["ground"]] == ["beer bottle"]
        assert run(capsys, "--fight", tmp_path / "y", "pool")[1] == {"objects": []}  # each fight its own ground

    def test_pool_option_is_gone(self, capsys, files):
        a, b = files
        with pytest.raises(SystemExit):
            R.main(["status", str(a), "--pool", "objects.json"])
        assert "unrecognized arguments" in capsys.readouterr().err


class TestEvents:
    """resolve-cli: the outcome JSON carries the events beside every key it always printed."""

    def test_a_seeded_jab(self, capsys, files):
        a, b = files
        run(capsys, "range", a, b, "striking")
        _, ev = run(capsys, "act", a, "jab", b, "--seed", 3)
        attacked = next(e for e in ev["events"] if e["type"] == "Attacked")
        assert attacked["result"] == ev["result"] and attacked["attack"]["total"] == ev["attack_roll"]
        assert ev["names"] == {"A": "A", "B": "B"} and ev["summary"] and ev["beat"]

    def test_forced_is_the_last_event_and_flag(self, capsys, files):
        a, b = files
        _, ev = run(capsys, "act", a, "jab", b, "--force", "--seed", 3)
        note = "forced: wrong range (apart; needs striking/clinch)"
        assert ev["flags"][-1] == note
        assert ev["events"][-1] == {"type": "Note", "kind": "forced", "text": note}
        assert note not in ev["summary"] and note not in ev["beat"]

    def test_a_skipped_turn(self, capsys, make_char, files):
        a, _ = files
        d = make_char("D", current={"hp": 3, "conditions": {"down": None, "bleeding": [1]}})
        d.session.save()
        R.st(d)["hp"] = 0
        d.session.save()
        _, ev = run(capsys, "upkeep", a.parent / "D.json")
        assert ev["skipped"] is True and ev["events"][0]["type"] == "Skipped"
        assert ev["events"][0]["why"] == "is down" and "D loses 1 HP to bleeding" in ev["flags"]
