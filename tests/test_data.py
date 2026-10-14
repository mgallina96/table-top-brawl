"""Invariants on the shipped data: the common action pool, the skill's copies of the common folders, and the
fighter sheets.

The sheets are only read here, never saved.
"""

from __future__ import annotations

import glob
import json
import random
from pathlib import Path

import pytest

import resolve as R

ROOT = Path(R.__file__).resolve().parent
SHEETS = sorted(glob.glob(str(ROOT / "fighters" / "*.json")))
SKILL_REFS = ROOT / ".claude" / "skills" / "brawl-character" / "references"

# every action field resolve.py interprets, plus prose
KNOWN_FIELDS = {
    "id",
    "name",
    "description",
    "narration",
    "category",
    "target",
    "range",
    "cost",
    "attack",
    "defense",
    "to_hit",
    "auto",
    "damage",
    "damage_stat",
    "on_hit",
    "on_crit",
    "on_miss_self",
    "self_conditions",
    "remove_self_conditions",
    "set_range",
    "requires",
    "allow_prone",
    "allow_pinned",
    "picks_up",
    "held_damage",
    "held_after",
    "submission",
    "stamina_gain",
    "heal",
    "disarm",
    "self_damage",
    "remove_target_conditions",
    "interrupt",
    "compel",
    "flee",
    "vs_clinchers",
}
KNOWN_REQUIRES = {
    "min_stat",
    "self_has",
    "self_not",
    "target_has",
    "target_has_any",
    "target_not",
    "env_tag",
    "holding_tag",
    "not_holding",
    "not_clinched",
    "target_pinned_by_self",
    "target_holding",
    "target_pins_someone",
    "not_in_reach",
    "self_type",
    "target_type",
    "clinched",
    "self_tags",
    "self_tags_any",
    "target_tags",
    "target_tags_any",
}
KNOWN_SUBMISSION = {
    "lock_at",
    "escape_penalty",
    "hold",
    "pass_out",
    "yield_check",
}
KNOWN_HOLD = {"stamina", "damage", "conditions"}
KNOWN_PASS_OUT = {"at", "turns", "check", "dc"}
KNOWN_INTERRUPT = {"range", "min_margin"}
KNOWN_COMPEL = {
    "category",
    "actions",
    "target",
    "turns",
    "min_margin",
    "fallback",
    "resist",
    "broken_by_damage",
}
CATEGORIES = {"strike", "grapple", "movement", "defense", "dirty", "improvised", "recovery"}
STATUS_KEYS = {
    "hp",
    "max_hp",
    "stamina",
    "max_stamina",
    "conditions",
    "range",
    "holding",
    "pinned_by",
    "submission_progress",
    "low_hp_checked",
}


def condition_refs(a: dict):
    for key in ("remove_self_conditions", "remove_target_conditions"):
        yield from a.get(key, [])
    entries = [e for key in R.COND_LISTS for e in a.get(key, [])]
    if isinstance(a.get("submission"), dict):
        entries += (a["submission"].get("hold") or {}).get("conditions", [])
    for c in entries:  # a name or {cond, min_margin, turns}
        yield c if isinstance(c, str) else c["cond"]
    req = a.get("requires", {})
    for key in ("self_has", "self_not", "target_has", "target_not"):
        yield from req.get(key, [])
    for g in req.get("target_has_any", []):
        yield from [g] if isinstance(g, str) else g


def check_action(a: dict):
    assert set(a) - {"source"} <= KNOWN_FIELDS, (
        f"{a['id']}: unknown fields {set(a) - KNOWN_FIELDS}"
    )
    assert set(a.get("requires", {})) <= KNOWN_REQUIRES, a["id"]
    assert a["target"] in ("self", "opponent"), a["id"]
    assert R.check_action_conditions(a) is None, f"{a['id']}: {R.check_action_conditions(a)}"
    for c in condition_refs(a):
        assert c in R.CONDITIONS, f"{a['id']}: unknown condition {c}"
    for r in a.get("range", []):
        assert r in R.RANGES, a["id"]
    if a.get("set_range"):
        assert a["set_range"] in R.RANGES
    for key in ("attack", "defense"):
        if key in a:
            assert all(s in R.STATS for s in a[key].split("|")), a["id"]
    if a.get("damage_stat"):
        assert a["damage_stat"] in R.STATS
    for s in a.get("requires", {}).get("min_stat", {}):
        assert s in R.STATS
    for key in ("self_type", "target_type"):
        types = a.get("requires", {}).get(key)
        if types is not None:
            assert isinstance(types, list) and types, a["id"]
            assert set(types) <= set(R.CREATURE_TYPES), f"{a['id']}: unknown {key} {types}"
    for key in ("damage", "heal"):
        if a.get(key):
            R.roll(a[key], random.Random(0))
    if a["target"] == "opponent" and not a.get("auto"):
        assert a.get("attack") and a.get("defense"), (
            f"{a['id']}: rolled action without attack/defense"
        )
    assert isinstance(a.get("cost", 0), int) and a.get("cost", 0) >= 0
    check_submission(a)
    check_compel(a)
    if a.get("vs_clinchers"):
        assert a["target"] == "self" and a.get("attack") and a.get("defense"), a["id"]
        assert a.get("requires", {}).get("clinched"), f"{a['id']}: vs_clinchers needs requires.clinched"
    if a.get("flee"):
        assert a["target"] == "opponent" and a.get("range") == ["apart"], a["id"]
        assert a.get("requires", {}).get("not_in_reach"), f"{a['id']}: flee needs not_in_reach"
    if "interrupt" in a:
        assert a["target"] == "opponent", a["id"]
        assert set(a["interrupt"]) <= KNOWN_INTERRUPT, a["id"]
        assert a["interrupt"].get("range", "striking") in R.RANGES, a["id"]


def check_compel(a: dict):
    cp = a.get("compel")
    if cp is None:
        return
    assert isinstance(cp, dict) and a["target"] == "opponent", a["id"]
    assert set(cp) <= KNOWN_COMPEL, f"{a['id']}: unknown compel keys"
    spec = R.compel_spec(a)
    assert spec["category"] or spec["actions"], a["id"]
    assert set(spec["category"]) <= CATEGORIES, a["id"]
    assert spec["target"] in R.COMPEL_TARGETS, a["id"]
    assert spec["fallback"] in R.COMPEL_FALLBACKS, a["id"]
    assert isinstance(spec["turns"], int) and spec["turns"] >= 1, a["id"]
    assert isinstance(spec["min_margin"], int), a["id"]
    assert isinstance(cp.get("resist"), dict), f"{a['id']}: compel needs a resist check"
    if spec["resist"] is not None:
        assert set(spec["resist"]) <= {"stat", "dc"}, a["id"]
        assert all(s in R.STATS for s in spec["resist"].get("stat", "NRV").split("|"))
        assert isinstance(spec["resist"].get("dc", 8), int), a["id"]
    bd = spec["broken_by_damage"]
    assert bd is None or (isinstance(bd, int) and bd >= 1), a["id"]


def check_submission(a: dict):
    sub = a.get("submission")
    if sub is None or sub is True:
        return
    assert isinstance(sub, dict) and a["target"] == "opponent", a["id"]
    assert set(sub) <= KNOWN_SUBMISSION, f"{a['id']}: unknown submission keys"
    assert isinstance(sub.get("lock_at", 2), int) and sub.get("lock_at", 2) >= 1
    assert isinstance(sub.get("escape_penalty", 0), int)
    hold = sub.get("hold", {})
    assert set(hold) <= KNOWN_HOLD, a["id"]
    if hold.get("damage"):
        R.roll(hold["damage"], random.Random(0))
    po = sub.get("pass_out")
    if po:
        assert set(po) <= KNOWN_PASS_OUT and isinstance(po["at"], int), a["id"]
        assert po["at"] >= sub.get("lock_at", 2), f"{a['id']}: pass_out before the lock"
        assert po.get("check", "END") in R.STATS, a["id"]
        assert po.get("turns", 3) >= 1


# --------------------------------------------------------------------------- tables


def test_builder_knows_every_condition():
    """The character builder's vocabulary (inflictable + engine-managed states) is the engine's CONDITIONS."""
    import importlib.util

    path = ROOT / ".claude" / "skills" / "brawl-character" / "scripts" / "build_character.py"
    spec = importlib.util.spec_from_file_location("build_character", path)
    builder = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(builder)
    assert set(builder.REQ_CONDITIONS) == set(R.CONDITIONS)


def test_beat_cond_covers_conditions():
    assert set(R.BEAT_COND) == set(R.CONDITIONS)


def test_stances_are_conditions():
    assert set(R.STANCES) <= set(R.CONDITIONS)


def test_condition_durations():
    for name, (_, _, dur) in R.CONDITIONS.items():
        assert dur is None or (isinstance(dur, int) and dur > 0), name


# --------------------------------------------------------------------------- common pool


def test_common_ids_unique():
    ids = [a["id"] for a in R.common_actions()]
    assert len(ids) == len(set(ids))


@pytest.mark.parametrize(
    "aid", [a["id"] for _, a in R.load_entries(R.COMMON_PATH, "actions", lambda a: a.get("id"))]
)
def test_common_action_schema(aid):
    check_action(next(a for a in R.common_actions() if a["id"] == aid))


def tree(root: Path) -> dict:
    return {f.relative_to(root).as_posix(): json.loads(f.read_text()) for f in R.data_files(root)}


@pytest.mark.parametrize("folder", ["common_actions", "common_objects"])
def test_skill_copy_in_sync(folder):
    """The skill's references/ mirror the engine's folders file for file, so the builder sees the same pool."""
    assert tree(SKILL_REFS / folder) == tree(ROOT / folder)


# --------------------------------------------------------------------------- creatures


def test_creature_ids_unique():
    ids = [t["id"] for t in R.common_creatures()]
    assert ids and len(ids) == len(set(ids))


@pytest.mark.parametrize(
    "cid",
    [t["id"] for _, t in R.load_entries(R.COMMON_CREATURES_PATH, "creatures", lambda t: t.get("id"))],
)
def test_creature_template(cid, tmp_path):
    tpl = R.creature_template(cid)
    assert R.check_creature(tpl) is None
    kind = R.creature_type(tpl)
    usable = {  # common actions this type gets: an own action with the same id would silently replace one
        a["id"]
        for a in R.common_actions()
        if kind in a.get("requires", {}).get("self_type", R.CREATURE_TYPES)
    }
    for a in tpl.get("actions", []):
        check_action(dict(a, source="character"))
        assert a.get("description"), f"{cid}.{a['id']}: description required"
        assert a["id"] not in usable, f"{cid}.{a['id']} replaces the common action its type would get"
    (c,) = R.spawn_creature(cid, tmp_path)
    s = c["current_status"]
    assert STATUS_KEYS <= set(s) and s == c["starting_status"]
    assert c["creature"] == cid and R.creature_type(c) == R.creature_type(tpl)
    for a in R.all_actions(c):  # nothing their type may not use, and every move resolves its legality
        assert R.creature_type(c) in a.get("requires", {}).get("self_type", R.CREATURE_TYPES)


def test_beasts_lose_the_hand_moves(tmp_path):
    (wolf,) = R.spawn_creature("wolf", tmp_path)
    ids = {a["id"] for a in R.all_actions(wolf)}
    assert {"close_in", "back_off", "flee", "break_free", "pin", "bite"} <= ids
    assert not {"jab", "choke", "pick_up", "shoot", "help", "taunt"} & ids


def test_every_common_action_is_open_to_humanoids():
    for a in R.common_actions():
        assert "humanoid" in a.get("requires", {}).get("self_type", R.CREATURE_TYPES), a["id"]


# --------------------------------------------------------------------------- fighter sheets


@pytest.mark.skipif(not SHEETS, reason="no fighter sheets")
@pytest.mark.parametrize("path", SHEETS, ids=[Path(p).stem for p in SHEETS])
class TestSheets:
    def test_loads(self, path):
        c = R.load(path)
        assert set(c["stats"]) == set(R.STATS)
        assert R.creature_type(c) in R.CREATURE_TYPES
        assert all(isinstance(v, int) for v in c["stats"].values())
        assert isinstance(R.initiative_of(c), int)

    def test_status_shape(self, path):
        c = R.load(path)
        for key in ("starting_status", "current_status"):
            s = c[key]
            assert STATUS_KEYS <= set(s), f"{key} missing {STATUS_KEYS - set(s)}"
            assert set(s["conditions"]) <= set(R.CONDITIONS)
            assert set(s["range"].values()) <= set(R.RANGES)
            assert 0 <= s["stamina"] <= s["max_stamina"]
            assert s["hp"] <= s["max_hp"]

    def test_starting_status_is_fresh(self, path):
        s = R.load(path)["starting_status"]
        assert s["hp"] == s["max_hp"] and s["conditions"] == {}

    def test_own_actions(self, path):
        c = R.load(path)
        ids = [a["id"] for a in c["actions"]]
        assert len(ids) == len(set(ids))
        for a in c["actions"]:
            check_action(a)

    def test_why_not_never_crashes(self, path):
        c = R.load(path)
        other = json.loads(json.dumps(c))
        other["name"] = "Dummy"
        for r in R.RANGES:
            R.set_range(c, other, r)
            for a in R.all_actions(c):
                t = None if a.get("target", "opponent") == "self" else other
                res = R.why_not(
                    a, c, t, {"wall", "blinding"}, {"name": "x", "tags": []}
                )
                assert res is None or isinstance(res, str)
