"""steps.migrate: old actions to effect steps (the design's examples exactly), idempotence, validity of everything the
fixtures hold, and the command that rewrites files once (each file keeps its indent, newline and final newline)."""

from __future__ import annotations

import copy
import json

import pytest

from conftest import common, make_char  # noqa: F401  make_char is a fixture
from fights.engine import resolve as R
from fights.engine import schema as S
from fights.engine.steps import migrate as M

HAYMAKER = {
    "id": "haymaker", "name": "haymaker", "category": "strike", "target": "opponent",
    "range": ["striking"], "cost": 3, "attack": "STR", "defense": "AGI", "to_hit": -2,
    "damage": "1d8", "damage_stat": "STR",
    "on_hit": [{"cond": "dazed", "min_margin": 3}], "on_miss_self": ["off_balance"],
    "requires": {"self_type": ["humanoid"]},
}  # fmt: skip
HAYMAKER_NEW = {
    "id": "haymaker", "name": "haymaker", "category": "strike", "target": "opponent",
    "range": ["striking"], "cost": 3,
    "roll": {"attack": "STR", "defense": "AGI", "to_hit": -2},
    "requires": {"self_type": ["humanoid"]},
    "on_hit": [{"step": "damage", "dice": "1d8", "stat": "STR"},
               {"step": "condition", "cond": "dazed", "min_margin": 3}],
    "on_miss": [{"step": "condition", "on": "self", "cond": "off_balance"}],
}  # fmt: skip
TACKLE = {
    "id": "tackle", "name": "tackle", "category": "grapple", "target": "opponent",
    "range": ["apart", "striking"], "cost": 4, "attack": "STR", "defense": "STR|AGI", "to_hit": -1,
    "damage": "1d4", "damage_stat": "STR", "requires": {"target_not": ["prone"], "min_stat": {"STR": 5}},
    "on_hit": ["prone"], "set_range": "clinch", "charge": True, "on_miss_self": ["prone"],
}  # fmt: skip
TACKLE_NEW = {
    "id": "tackle", "name": "tackle", "category": "grapple", "target": "opponent",
    "range": ["apart", "striking"], "cost": 4,
    "roll": {"attack": "STR", "defense": "STR|AGI", "to_hit": -1, "charge": True},
    "requires": {"target_not": ["prone"], "min_stat": {"STR": 5}},
    "before": [{"step": "close_in"}],
    "on_hit": [{"step": "damage", "dice": "1d4", "stat": "STR"}, {"step": "clinch"},
               {"step": "condition", "cond": "prone"}],
    "on_miss": [{"step": "condition", "on": "self", "cond": "prone"}],
}  # fmt: skip
CHOKE = {
    "id": "choke", "name": "choke hold", "category": "grapple", "target": "opponent", "range": ["clinch"],
    "cost": 3, "attack": "TEC", "defense": "END",
    "requires": {"target_pinned_by_self": True, "min_stat": {"TEC": 5}, "self_type": ["humanoid"]},
    "on_hit": ["winded"],
    "submission": {"lock_at": 2, "escape_penalty": 3, "hold": {"stamina": 1},
                   "pass_out": {"at": 3, "turns": 3, "check": "END", "dc": 10}, "yield_check": True},
}  # fmt: skip
COMPEL = {
    "id": "compel_duel", "name": "call them out", "category": "dirty", "target": "opponent", "range": ["apart"],
    "cost": 1, "attack": "WIT", "defense": "NRV",
    "requires": {"min_stat": {"WIT": 7}, "self_type": ["humanoid"], "target_type": ["humanoid"]},
    "compel": {"actions": ["close_in"], "target": "actor", "turns": 1, "fallback": "free",
               "resist": {"stat": "NRV", "dc": 8}},
}  # fmt: skip
THROW_OBJECT = {
    "id": "throw_object", "name": "throw something", "category": "improvised", "target": "opponent",
    "range": ["apart", "striking"], "cost": 2, "attack": "TEC", "defense": "AGI",
    "held_damage": True, "held_after": "drop", "requires": {"holding_tag": "throwable"},
}  # fmt: skip


def steps(a: dict, name: str) -> list[str]:
    return [s["step"] for s in a.get(name, [])]


class TestExamples:
    def test_the_haymaker(self):
        assert M.migrate_action(HAYMAKER) == HAYMAKER_NEW

    def test_the_tackle_closes_in_and_clinches(self):
        assert M.migrate_action(TACKLE) == TACKLE_NEW

    def test_the_choke_holds(self):
        a = M.migrate_action(CHOKE)
        assert a["on_hit"] == [
            {"step": "condition", "cond": "winded"},
            {
                "step": "submission", "lock_at": 2, "escape_penalty": 3, "hold": {"stamina": 1},
                "pass_out": {"at": 3, "turns": 3, "check": "END", "dc": 10}, "yield_check": True,
            },
        ]  # fmt: skip
        assert a["roll"] == {"attack": "TEC", "defense": "END"}

    def test_a_compulsion_keeps_its_params(self):
        a = M.migrate_action(COMPEL)
        assert a["on_hit"] == [
            {"step": "compel", "actions": ["close_in"], "target": "actor", "turns": 1, "fallback": "free",
             "resist": {"stat": "NRV", "dc": 8}}
        ]  # fmt: skip

    def test_a_thrown_object_leaves_the_hand_and_hurts(self):
        a = M.migrate_action(THROW_OBJECT)
        assert a["always"] == [{"step": "throw_held"}] and a["on_hit"] == [{"step": "damage", "held": True}]

    def test_a_clinch_action_with_a_condition(self):
        a = M.migrate_action({"id": "x", "name": "x", "category": "grapple", "target": "opponent",
                              "range": ["striking"], "attack": "STR", "defense": "STR", "on_hit": ["prone"],
                              "set_range": "clinch"})  # fmt: skip
        assert a["on_hit"] == [{"step": "clinch"}, {"step": "condition", "cond": "prone"}]

    def test_a_closing_action(self):
        a = M.migrate_action({"id": "x", "name": "x", "category": "grapple", "target": "opponent",
                              "range": ["apart", "striking"], "attack": "STR", "defense": "STR",
                              "set_range": "clinch"})  # fmt: skip
        assert a["before"] == [{"step": "close_in"}] and steps(a, "on_hit") == ["clinch"]

    def test_set_range_striking_is_a_throw_when_it_lands_them_prone(self):
        base = {"id": "x", "name": "x", "category": "grapple", "target": "opponent", "range": ["clinch"],
                "attack": "TEC", "defense": "AGI", "set_range": "striking"}  # fmt: skip
        assert steps(M.migrate_action({**base, "on_hit": ["prone"]}), "on_hit") == ["throw", "condition"]
        assert steps(M.migrate_action(base), "on_hit") == ["unclinch"]

    def test_movement_and_pushes(self):
        dash = M.migrate_action({"id": "d", "name": "d", "category": "movement", "target": "opponent", "auto": True,
                                 "move": "dash"})  # fmt: skip
        assert dash["before"] == [{"step": "dash"}] and "roll" not in dash
        back = M.migrate_action({"id": "b", "name": "b", "category": "movement", "target": "opponent",
                                 "attack": "AGI", "defense": "AGI", "move": "disengage",
                                 "remove_self_conditions": ["cornered"]})  # fmt: skip
        assert steps(back, "on_hit") == ["disengage", "remove"]

    def test_an_inert_damage_stat_and_a_slip_with_a_push_are_dropped(self):
        a = M.migrate_action({"id": "x", "name": "x", "category": "movement", "target": "opponent",
                              "range": ["striking"], "attack": "STR", "defense": "STR", "damage_stat": "STR",
                              "set_range": "apart", "push": 1})  # fmt: skip
        assert a["on_hit"] == [{"step": "push", "cells": 1}]

    def test_self_actions(self):
        guard = M.migrate_action({"id": "g", "name": "g", "category": "defense", "target": "self",
                                  "self_conditions": ["guarding"]})  # fmt: skip
        assert guard["on_hit"] == [{"step": "condition", "on": "self", "cond": "guarding"}] and "roll" not in guard
        scramble = M.migrate_action({"id": "s", "name": "s", "category": "movement", "target": "self",
                                     "attack": "AGI|STR", "defense": "STR|TEC", "vs_clinchers": True,
                                     "remove_self_conditions": ["prone"], "requires": {"clinched": True}})  # fmt: skip
        assert scramble["roll"] == {"attack": "AGI|STR", "defense": "STR|TEC", "against": "clinchers"}
        assert scramble["on_hit"] == [{"step": "remove", "on": "self", "conds": ["prone"]}]

    def test_unknown_keys_are_kept_so_the_schema_still_reports_them(self):
        a = M.migrate_action({**HAYMAKER, "zap": 1, "source": "common"})
        assert a["zap"] == 1 and a["source"] == "common"
        assert S.action_errors(a) == ["unknown fields ['zap']"]

    def test_the_keys_come_out_in_order(self):
        assert list(M.migrate_action(TACKLE)) == [
            "id", "name", "category", "target", "range", "cost", "roll", "requires", "before", "on_hit", "on_miss",
        ]  # fmt: skip


class TestInvariants:
    def examples(self):
        return [HAYMAKER, TACKLE, CHOKE, COMPEL, THROW_OBJECT]

    def test_the_examples_validate_and_twice_is_once(self):
        for old in self.examples():
            new = M.migrate_action(copy.deepcopy(old))
            assert S.action_errors(new) == [], old["id"]
            assert M.migrate_action(copy.deepcopy(new)) == new
            assert M.migrate_action(new) is new  # a new action passes through itself

    def test_the_input_is_not_changed(self):
        before = copy.deepcopy(CHOKE)
        M.migrate_action(CHOKE)
        assert CHOKE == before

    def test_every_action_of_the_fixture_data_is_new_and_valid(self):
        pool = list(R.common_actions())
        for t in R.common_creatures():
            pool += t["actions"]
        assert pool
        for a in pool:
            assert not M.is_old(a), a["id"]
            assert S.action_errors({k: v for k, v in a.items() if k != "source"}) == [], a["id"]

    def test_an_old_sheet_loads_migrated(self, make_char):
        c = make_char("A", actions=[HAYMAKER])  # written as is: an old file
        own = next(a for a in R.all_actions(c) if a["id"] == "haymaker")
        assert own["on_hit"][0] == {"step": "damage", "dice": "1d8", "stat": "STR"}
        assert "attack" not in own and own["roll"]["to_hit"] == -2

    def test_an_old_pool_file_loads_migrated(self, tmp_path):
        pool = tmp_path / "pool.json"
        pool.write_text(json.dumps({"actions": [TACKLE]}), encoding="utf-8")
        lib = R.library(pool)
        assert lib.actions[0]["before"] == [{"step": "close_in"}]


class TestTheCommand:
    def sheet(self, newline: str) -> bytes:
        data = {"schema_version": 1, "name": "A", "stats": {"STR": 5}, "starting_status": {}, "actions": [HAYMAKER]}
        text = json.dumps(data, indent=2) + "\n"
        return text.replace("\n", newline).encode()

    @pytest.mark.parametrize("newline", ["\r\n", "\n"])
    def test_the_rewrite_keeps_the_files_format(self, tmp_path, newline):
        f = tmp_path / "a.json"
        f.write_bytes(self.sheet(newline))
        assert M.main([str(tmp_path)]) == 0
        out = f.read_bytes()
        assert (b"\r\n" in out) == (newline == "\r\n")
        assert out.endswith(newline.encode()) and b'\n  "name"' in out.replace(b"\r\n", b"\n")
        data = json.loads(out)
        assert data["schema_version"] == 2 and data["actions"][0] == HAYMAKER_NEW
        assert M.main([str(tmp_path)]) == 0
        assert f.read_bytes() == out  # twice is once, byte for byte

    def test_dry_run_writes_nothing(self, tmp_path, capsys):
        f = tmp_path / "a.json"
        f.write_bytes(self.sheet("\n"))
        before = f.read_bytes()
        M.main([str(tmp_path), "--dry-run"])
        assert f.read_bytes() == before and "would rewrite" in capsys.readouterr().out

    def test_pool_and_creature_files(self, tmp_path):
        pool = tmp_path / "pool.json"
        pool.write_text(json.dumps({"actions": [HAYMAKER]}, indent=2), encoding="utf-8")
        creatures = tmp_path / "creatures.json"
        creatures.write_text(json.dumps({"creatures": [{"id": "x", "actions": [TACKLE]}]}, indent=2), encoding="utf-8")
        M.main([str(tmp_path)])
        assert json.loads(pool.read_text())["actions"] == [HAYMAKER_NEW]
        assert json.loads(creatures.read_text())["creatures"][0]["actions"] == [TACKLE_NEW]
