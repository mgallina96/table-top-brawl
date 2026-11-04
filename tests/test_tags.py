"""Fighter and creature tags, and the actions that ask for them.

A sheet or creature template may carry `tags` (snake_case words). requires.self_tags / target_tags need all of
theirs on the actor / defender; self_tags_any / target_tags_any need one entry, where an entry is a tag or a
list of tags that must all be there (AND inside, OR between); self_tags_not / target_tags_not rule out any of
theirs.
"""

from __future__ import annotations

import copy
import json

import pytest

from fights.engine import balance as B
from fights.engine import resolve as R
from fights.engine.steps.migrate import migrate_action
from conftest import action, spawn_creature


def tagged(make_char, name, *tags):
    return make_char(name, tags=list(tags))


@pytest.fixture
def duo(make_char):
    a, b = tagged(make_char, "A", "cop", "armored"), tagged(make_char, "B", "undead", "giant")
    R.set_range_scene(a, b, "striking")
    return a, b


def why(a, b, req):
    return R.why_not(
        a.session.state, R.Command(actor=a, action=action(requires=req), target=b, others=[a, b], env=set())
    )


class TestRequires:
    def test_self_tags_needs_all(self, duo):
        a, b = duo
        assert why(a, b, {"self_tags": ["cop"]}) is None
        assert why(a, b, {"self_tags": ["cop", "armored"]}) is None
        assert why(a, b, {"self_tags": ["cop", "priest"]}) == "actor is not tagged priest"

    def test_target_tags_needs_all(self, duo):
        a, b = duo
        assert why(a, b, {"target_tags": ["undead", "giant"]}) is None
        assert why(a, b, {"target_tags": ["undead", "tiny"]}) == "defender is not tagged tiny"

    def test_any_is_or_of_and_groups(self, duo):
        a, b = duo
        assert why(a, b, {"target_tags_any": ["boss", "undead"]}) is None  # one of them is enough
        assert why(a, b, {"target_tags_any": [["undead", "giant"], "boss"]}) is None  # the group matches
        assert (
            why(a, b, {"target_tags_any": [["undead", "tiny"], "boss"]}) == "defender needs a tag: undead+tiny / boss"
        )
        assert why(a, b, {"self_tags_any": [["cop", "armored"]]}) is None
        assert why(a, b, {"self_tags_any": ["priest", "medic"]}) == "actor needs a tag: priest / medic"

    def test_not_rules_out_any_of_them(self, duo):
        a, b = duo
        assert why(a, b, {"target_tags_not": ["boss", "child"]}) is None
        assert why(a, b, {"target_tags_not": ["boss", "undead"]}) == "defender is tagged undead"
        assert why(a, b, {"self_tags_not": ["armored", "cop"]}) == "actor is tagged armored, cop"
        assert why(a, b, {"target_tags_any": ["undead", "boss"], "target_tags_not": ["tiny"]}) is None
        assert why(a, b, {"target_tags_any": ["undead", "boss"], "target_tags_not": ["giant"]}) == (
            "defender is tagged giant"
        )

    def test_both_kinds_together(self, duo):
        a, b = duo
        req = {"self_tags": ["cop"], "target_tags_any": ["boss", "undead"]}
        assert why(a, b, req) is None
        assert why(b, a, req) == "actor is not tagged cop"

    def test_untagged_characters(self, make_char):
        a, b = make_char("A"), make_char("B")
        R.set_range_scene(a, b, "striking")
        assert why(a, b, {"target_tags_any": ["undead"]}) == "defender needs a tag: undead"
        assert why(a, b, {}) is None

    def test_self_actions_check_the_actor(self, duo):
        a, _ = duo
        rally = action(target="self", requires={"self_tags": ["cop"]}, self_conditions=["bolstered"])
        assert R.why_not(a.session.state, R.Command(actor=a, action=rally, others=(), env=set())) is None
        assert (
            R.why_not(
                a.session.state,
                R.Command(actor=a, action=dict(rally, requires={"self_tags": ["undead"]}), others=(), env=set()),
            )
            == "actor is not tagged undead"
        )


class TestValidation:
    @pytest.mark.parametrize("tags", ["undead", ["Undead"], ["two words"], [1]])
    def test_sheet_tags_are_snake_case_words(self, make_char, tmp_path, tags):
        c = make_char("A")
        data = {k: v for k, v in c.items() if k != "_path"}
        data["tags"] = tags
        path = tmp_path / "bad.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        with pytest.raises(SystemExit, match="tags must be"):
            R.load(str(path))

    @pytest.mark.parametrize(
        "req",
        [
            {"self_tags": "cop"},
            {"target_tags": ["Cop"]},
            {"target_tags_any": "boss"},
            {"self_tags_any": [[]]},
            {"self_tags_any": [["ok", "Not Ok"]]},
            {"target_tags_not": "undead"},
            {"self_tags_not": ["Not Ok"]},
        ],
    )
    def test_malformed_requirements_are_rejected_on_load(self, req):
        assert "requires." in R.check_action_conditions({"requires": req})

    def test_creature_templates(self, tmp_path):
        tpl = copy.deepcopy(R.creature_template("wolf"))
        assert R.check_creature(dict(tpl, tags=["pack", "canine"])) is None
        assert "tags" in R.check_creature(dict(tpl, tags="pack"))

    def test_spawned_creatures_carry_the_tags(self, tmp_path, monkeypatch, fight):
        tpl = dict(copy.deepcopy(R.creature_template("wolf")), tags=["pack", "canine"])
        monkeypatch.setattr(R, "creature_template", lambda cid: tpl)
        (w,) = spawn_creature(fight, "wolf", tmp_path)
        assert R.tags(w) == {"pack", "canine"}
        assert R.tags(R.load(w["_path"])) == {"pack", "canine"}


class TestTools:
    def test_balance_sets_the_tags_up(self):
        smite = action(
            id="smite",
            damage="1d8",
            damage_stat="STR",
            requires={"self_tags": ["priest"], "target_tags_any": [["undead", "giant"], "demon"]},
        )
        rep = B.analyze(smite, n=50)
        assert rep["blocked"] is None
        assert "attacker tagged priest" in rep["notes"] and "defender tagged undead, giant" in rep["notes"]

    def test_balance_takes_excluded_tags_off(self, make_char):
        """A real sheet as the matchup may carry a tag the action rules out: the scenario drops it."""
        smite = action(id="smite", damage="1d8", damage_stat="STR", requires={"target_tags_not": ["armored"]})
        rep = B.analyze(smite, defender=tagged(make_char, "D", "armored", "cop"), n=50)
        assert rep["blocked"] is None and "defender untagged armored" in rep["notes"]

    def test_lint_excluded_tags(self):
        a = action(requires={"target_tags_not": ["undaed"]})
        a.pop("source")
        assert "no fighter or creature is tagged undaed" in B.lint(a, known_tags={"undead"})[1]

    def test_lint(self):
        a = action(requires={"target_tags": ["undaed"]})
        a.pop("source")
        errors, warnings = B.lint(a, known_tags={"undead"})
        assert not errors and "no fighter or creature is tagged undaed" in warnings
        assert not any("tagged" in w for w in B.lint(a, known_tags={"undaed"})[1])
        assert "requires.self_tags" in " ".join(B.lint(dict(a, requires={"self_tags": "x"}))[0])

    def test_lint_sheet(self, make_char):
        c = {k: v for k, v in make_char("A").items() if k != "_path"}
        assert "tags must be" in " ".join(B.lint_sheet(dict(c, tags=["Bad Tag"]))[0])

    def test_builder_keeps_the_tags(self):
        b = B.builder()
        draft = {
            "name": "Sister Ada",
            "tier": "fit",
            "style": "brawler",
            "tags": ["priest", "nun"],
            "stats": {"STR": 5, "AGI": 6, "END": 6, "TEC": 5, "WIT": 6, "NRV": 5},
            "actions": [
                migrate_action(
                    {
                        "id": "rebuke",
                        "name": "rebuke",
                        "description": "a hand on the forehead",
                        "category": "dirty",
                        "target": "opponent",
                        "range": ["striking"],
                        "cost": 2,
                        "attack": "NRV",
                        "defense": "NRV",
                        "on_hit": ["rattled"],
                        "requires": {"target_tags_any": ["undead", "demon"]},
                    }
                )
            ],
        }
        char, errors, _ = b.build(draft)
        assert not errors and char["tags"] == ["priest", "nun"]
        _, errors, _ = b.build(dict(draft, tags=["Priest"]))
        assert any("tags must be" in e for e in errors)
