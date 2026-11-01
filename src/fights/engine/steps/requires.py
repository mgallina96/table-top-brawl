"""The requirement predicates: one class for each key (or family of keys) of an action's `requires`."""

from __future__ import annotations

import json

from fights.engine import resolve as R
from fights.engine.steps.base import Check, Predicate


def _b():  # noqa: ANN202  balance sets the scenarios up; it imports the rules, which import this module
    """The `balance` module, imported when a scenario is arranged."""
    from fights.engine import balance  # noqa: PLC0415

    return balance


# requires keys that are a plain yes/no, in words
FLAGS = {
    "not_holding": "empty hands",
    "not_clinched": "not in a clinch",
    "clinched": "in a clinch",
    "target_pinned_by_self": "you pin the defender",
    "target_holding": "the defender holds something",
    "target_pins_someone": "the defender holds someone down",
    "not_in_reach": "nobody in reach",
    "pack_not_empty": "something in the pack",
}


def groups_text(entries: list) -> str:
    """A `*_any` list: 'prone+dazed or unconscious'."""
    return " or ".join("+".join(g) for g in R.tag_groups(entries))


def _who(key: str) -> str:
    """The attacker's keys say "you", the rest "defender"."""
    return "you" if key.startswith("self") else "defender"


def _listed(key: str, v: list) -> list[str]:
    """`self_has` and its kin: "you: a, b"."""
    return [f"{_who(key)}: {', '.join(v)}"]


def _barred(key: str, v: list) -> list[str]:
    """`self_not` and its kin: "you not: a, b"."""
    return [f"{_who(key)} not: {', '.join(v)}"]


# a `requires` key (or the end of one) and how it reads: (key or suffix, words)
WORDS_BY_KEY = {
    "min_stat": lambda _k, v: [f"{s} {n}+" for s, n in v.items()],
    "self_has": _listed,
    "target_has": _listed,
    "self_type": _listed,
    "target_type": _listed,
    "self_not": _barred,
    "target_not": _barred,
    "target_has_any": lambda _k, v: [f"defender: {groups_text(v)}"],
    "env_tag": lambda _k, v: [f"scene: {v}"],
    "holding_tag": lambda _k, v: [f"holding something {v}"],
    "pack_tag": lambda _k, v: [f"something {v} in the pack"],
}
WORDS_BY_SUFFIX = (  # longest first: `_tags_any` and `_tags_not` before `_tags`
    ("_tags_any", lambda k, v: [f"{_who(k)} tagged {groups_text(v)}"]),
    ("_tags_not", lambda k, v: [f"{_who(k)} not tagged {', '.join(v)}"]),
    ("_tags", lambda k, v: [f"{_who(k)} tagged {', '.join(v)}"]),
)


def words(key: str, v: object) -> list[str]:
    """One `requires` key in words (none for a flag that is off; a key nobody taught the engine, as it is)."""
    if key in FLAGS:
        return [FLAGS[key]] if v else []
    if key in WORDS_BY_KEY:
        return WORDS_BY_KEY[key](key, v)
    for suffix, say in WORDS_BY_SUFFIX:
        if key.endswith(suffix):
            return say(key, v)
    return [f"{key} {json.dumps(v)}"]


class SelfType(Predicate):
    """The actor is one of these creature types."""

    keys = ("self_type",)
    stage = "actor"

    def check(self, req: dict, c: Check) -> str | None:
        """The actor's type."""
        if req.get("self_type") and R.creature_type(c.actor) not in req["self_type"]:
            return f"actor is not {' or '.join(req['self_type'])}"
        return None

    def arrange(self, req: dict, sc: dict) -> None:
        """The attacker is treated as the first type listed."""
        actor = sc["sheets"][0]
        if (kinds := req.get("self_type")) and R.creature_type(actor) not in kinds:
            actor["creature_type"] = kinds[0]
            sc["notes"].append(f"attacker treated as {kinds[0]}")


class SelfTags(Predicate):
    """The actor's tags: all of, one group of, none of."""

    keys = ("self_tags", "self_tags_any", "self_tags_not")
    stage = "actor"

    def check(self, req: dict, c: Check) -> str | None:
        """The tag requirements."""
        return R.tags_problem(req, c.actor, "actor", "self")

    def arrange(self, req: dict, sc: dict) -> None:
        """Give the attacker the tags it must have, and take away the ones it must not."""
        c = sc["sheets"][0]
        wanted = list(req.get("self_tags", [])) + (R.tag_groups(req.get("self_tags_any", [])) or [[]])[0]
        if new := [t for t in wanted if t not in R.tags(c)]:
            c["tags"] = sorted(R.tags(c) | set(new))
            sc["notes"].append(f"attacker tagged {', '.join(new)}")
        if barred := sorted(R.tags(c) & set(req.get("self_tags_not", []))):  # a real sheet given as the matchup
            c["tags"] = sorted(R.tags(c) - set(barred))
            sc["notes"].append(f"attacker untagged {', '.join(barred)}")


class MinStat(Predicate):
    """The actor needs at least these stats."""

    keys = ("min_stat",)
    stage = "actor"

    def check(self, req: dict, c: Check) -> str | None:
        """The stats."""
        for k, v in req.get("min_stat", {}).items():
            if c.actor["stats"][k] < v:
                return f"needs {k} {v} (has {c.actor['stats'][k]})"
        return None

    def arrange(self, req: dict, sc: dict) -> None:
        """Raise the attacker's stats to the minimums."""
        actor = sc["sheets"][0]
        for k, v in req.get("min_stat", {}).items():
            if k in actor["stats"] and actor["stats"][k] < v:
                actor["stats"][k] = v
                sc["notes"].append(f"attacker {k} raised to {v} (min_stat)")


class SelfHas(Predicate):
    """The actor has all of these conditions."""

    keys = ("self_has",)
    stage = "actor"

    def check(self, req: dict, c: Check) -> str | None:
        """The conditions."""
        for cond in req.get("self_has", []):
            if not R.has(c.actor, cond):
                return f"actor is not {cond}"
        return None

    def arrange(self, req: dict, sc: dict) -> None:
        """The attacker has the conditions."""
        for cond in req.get("self_has", []):
            _b().give(sc["actor"], cond, sc["target"])
            sc["notes"].append(f"attacker is {cond}")


class SelfNot(Predicate):
    """The actor has none of these conditions."""

    keys = ("self_not",)
    stage = "actor"

    def check(self, req: dict, c: Check) -> str | None:
        """The conditions."""
        for cond in req.get("self_not", []):
            if R.has(c.actor, cond):
                return f"actor is {cond}"
        return None

    arranged = False  # the baseline fighter has no conditions


class EnvTag(Predicate):
    """The scene has this tag (a map's or --env's)."""

    keys = ("env_tag",)
    stage = "actor"

    def check(self, req: dict, c: Check) -> str | None:
        """The scene's tags."""
        if req.get("env_tag") and req["env_tag"] not in c.env:
            return f"scene has no '{req['env_tag']}' (pass --env)"
        return None

    def arrange(self, req: dict, sc: dict) -> None:
        """The scene has the tag."""
        if req.get("env_tag"):
            sc["env"].add(req["env_tag"])
            sc["notes"].append(f"scene has {req['env_tag']}")


class HoldingTag(Predicate):
    """The actor holds an object with this tag."""

    keys = ("holding_tag",)
    stage = "actor"

    def check(self, req: dict, c: Check) -> str | None:
        """The hands."""
        if req.get("holding_tag"):
            held = R.st(c.actor).get("holding") or {}
            if req["holding_tag"] not in held.get("tags", []):
                return f"actor is not holding something {req['holding_tag']}"
        return None

    def arrange(self, req: dict, sc: dict) -> None:
        """The attacker holds an object with the tag."""
        held = _b().object_with(req["holding_tag"])
        R.st(sc["actor"])["holding"] = held
        sc["notes"].append(f"attacker holds {held['name']}")


class NotHolding(Predicate):
    """The actor's hands are empty."""

    keys = ("not_holding",)
    stage = "actor"

    def check(self, req: dict, c: Check) -> str | None:
        """The hands."""
        if req.get("not_holding") and R.st(c.actor).get("holding"):
            return "actor's hands are full"
        return None

    def arrange(self, req: dict, sc: dict) -> None:
        """The attacker's hands are empty (unless a held object is wanted too)."""
        if not req.get("holding_tag"):
            R.st(sc["actor"])["holding"] = None


class PackTag(Predicate):
    """An item in the actor's pack has this tag (which one the command names is the step's check)."""

    keys = ("pack_tag",)
    stage = "actor"

    def check(self, req: dict, c: Check) -> str | None:
        """The pack."""
        if (tag := req.get("pack_tag")) and not any(tag in o.get("tags", []) for o in R.pack_of(c.actor)):
            return f"nothing {tag} in the pack"
        return None

    def arrange(self, req: dict, sc: dict) -> None:
        """The attacker carries an object with the tag (the command names it)."""
        from fights.engine.steps.objects import _pack_something  # noqa: PLC0415  that module imports this one

        _pack_something(sc, req["pack_tag"])


class PackNotEmpty(Predicate):
    """The actor carries something."""

    keys = ("pack_not_empty",)
    stage = "actor"

    def check(self, req: dict, c: Check) -> str | None:
        """The pack."""
        return "nothing in the pack" if req.get("pack_not_empty") and not R.pack_of(c.actor) else None

    def arrange(self, req: dict, sc: dict) -> None:
        """The attacker carries a light object (the command names it)."""
        from fights.engine.steps.objects import _pack_something  # noqa: PLC0415  that module imports this one

        if req.get("pack_not_empty"):
            _pack_something(sc, None)


class NotClinched(Predicate):
    """The actor is in no clinch."""

    keys = ("not_clinched",)
    stage = "own"

    def check(self, req: dict, c: Check) -> str | None:
        """The clinch."""
        return "actor is in a clinch" if req.get("not_clinched") and R.clinched(c.actor) else None

    arranged = False  # the pair starts out of a clinch unless the action asks for one


class Clinched(Predicate):
    """The actor is in a clinch."""

    keys = ("clinched",)
    stage = "own"

    def check(self, req: dict, c: Check) -> str | None:
        """The clinch."""
        return "actor is not in a clinch" if req.get("clinched") and not R.clinched(c.actor) else None

    def arrange(self, req: dict, sc: dict) -> None:  # noqa: ARG002  the Step interface
        """The pair is in a clinch."""
        sc["range"] = "clinch"


class NotInReach(Predicate):
    """Nobody is within reach of the actor."""

    keys = ("not_in_reach",)
    stage = "own"

    def check(self, req: dict, c: Check) -> str | None:
        """Who is within reach."""
        if req.get("not_in_reach"):
            near = sorted(R.scene_name(c.actor.scene, i) for i in R.reach_of(c.actor))
            if near:
                return f"actor is within reach of {', '.join(near)}"
        return None

    def arrange(self, req: dict, sc: dict) -> None:  # noqa: ARG002  the Step interface
        """The pair stands apart."""
        sc["range"] = "apart"


class SelfNear(Predicate):
    """The actor stands next to these map features."""

    keys = ("self_near",)
    stage = "own"

    def check(self, req: dict, c: Check) -> str | None:
        """The features."""
        return R.near_problem(c.actor, req.get("self_near", []), "actor", c.grid)

    def arrange(self, req: dict, sc: dict) -> None:
        """The attacker stands next to the features."""
        sc["near"]["actor"] = list(req.get("self_near", []))


class TargetType(Predicate):
    """The defender is one of these creature types."""

    keys = ("target_type",)
    stage = "kind"

    def check(self, req: dict, c: Check) -> str | None:
        """The defender's type."""
        if req.get("target_type") and R.creature_type(c.target) not in req["target_type"]:
            return f"defender is not {' or '.join(req['target_type'])}"
        return None

    def arrange(self, req: dict, sc: dict) -> None:
        """The defender is treated as the first type listed."""
        target = sc["sheets"][1]
        if (kinds := req.get("target_type")) and R.creature_type(target) not in kinds:
            target["creature_type"] = kinds[0]
            sc["notes"].append(f"defender treated as {kinds[0]}")


class TargetTags(Predicate):
    """The defender's tags: all of, one group of, none of."""

    keys = ("target_tags", "target_tags_any", "target_tags_not")
    stage = "kind"

    def check(self, req: dict, c: Check) -> str | None:
        """The tag requirements."""
        return R.tags_problem(req, c.target, "defender", "target")

    def arrange(self, req: dict, sc: dict) -> None:
        """Give the defender the tags it must have, and take away the ones it must not."""
        c = sc["sheets"][1]
        wanted = list(req.get("target_tags", [])) + (R.tag_groups(req.get("target_tags_any", [])) or [[]])[0]
        if new := [t for t in wanted if t not in R.tags(c)]:
            c["tags"] = sorted(R.tags(c) | set(new))
            sc["notes"].append(f"defender tagged {', '.join(new)}")
        if barred := sorted(R.tags(c) & set(req.get("target_tags_not", []))):  # a real sheet given as the matchup
            c["tags"] = sorted(R.tags(c) - set(barred))
            sc["notes"].append(f"defender untagged {', '.join(barred)}")


class TargetNear(Predicate):
    """The defender stands next to these map features."""

    keys = ("target_near",)
    stage = "kind"

    def check(self, req: dict, c: Check) -> str | None:
        """The features."""
        return R.near_problem(c.target, req.get("target_near", []), "defender", c.grid)

    def arrange(self, req: dict, sc: dict) -> None:
        """The defender stands next to the features."""
        sc["near"]["defender"] = list(req.get("target_near", []))


class TargetHas(Predicate):
    """The defender has all of these conditions."""

    keys = ("target_has",)
    stage = "conditions"

    def check(self, req: dict, c: Check) -> str | None:
        """The conditions."""
        for cond in req.get("target_has", []):
            if not R.has(c.target, cond):
                return f"defender is not {cond}"
        return None

    def arrange(self, req: dict, sc: dict) -> None:
        """The defender has the conditions."""
        for cond in req.get("target_has", []):
            _b().give(sc["target"], cond, sc["actor"])
            sc["notes"].append(f"defender is {cond}")


class TargetNot(Predicate):
    """The defender has none of these conditions."""

    keys = ("target_not",)
    stage = "conditions"

    def check(self, req: dict, c: Check) -> str | None:
        """The conditions."""
        for cond in req.get("target_not", []):
            if R.has(c.target, cond):
                return f"defender is {cond}"
        return None

    arranged = False  # the baseline fighter has no conditions


class TargetHasAny(Predicate):
    """The defender has every condition of at least one group."""

    keys = ("target_has_any",)
    stage = "conditions"

    def check(self, req: dict, c: Check) -> str | None:
        """The groups."""
        groups = [[g] if isinstance(g, str) else g for g in req.get("target_has_any", [])]
        if groups and not any(all(R.has(c.target, cond) for cond in g) for g in groups):
            return "defender needs one of: " + " / ".join("+".join(g) for g in groups)
        return None

    def arrange(self, req: dict, sc: dict) -> None:
        """The defender has the first group's conditions."""
        groups = [[g] if isinstance(g, str) else g for g in req.get("target_has_any", [])]
        for cond in groups[0] if groups else []:
            _b().give(sc["target"], cond, sc["actor"])
            sc["notes"].append(f"defender is {cond}")


class TargetPinnedBySelf(Predicate):
    """The defender is pinned by the actor."""

    keys = ("target_pinned_by_self",)
    stage = "hold"
    against_fixed = "grappled"

    def check(self, req: dict, c: Check) -> str | None:
        """The pin."""
        if req.get("target_pinned_by_self") and R.pinned_by(c.target) != R.fid(c.actor):
            return "defender is not pinned by actor"
        return None

    def arrange(self, req: dict, sc: dict) -> None:
        """In a clinch, with the defender pinned by the attacker."""
        if sc["phase"] == "range":
            sc["range"] = "clinch"
        elif req.get("target_pinned_by_self"):
            _b().give(sc["target"], "pinned", sc["actor"])
            sc["notes"].append("defender is pinned by the attacker")


class TargetHolding(Predicate):
    """The defender holds something."""

    keys = ("target_holding",)
    stage = "hold"

    def check(self, req: dict, c: Check) -> str | None:
        """The hands."""
        if req.get("target_holding") and not R.st(c.target).get("holding"):
            return "defender is not holding anything"
        return None

    def arrange(self, req: dict, sc: dict) -> None:  # noqa: ARG002  the Step interface
        """The defender holds a light object."""
        R.st(sc["target"])["holding"] = _b().object_with("light")
        sc["notes"].append(f"defender holds {R.st(sc['target'])['holding']['name']}")


class TargetPinsSomeone(Predicate):
    """The defender holds someone down."""

    keys = ("target_pins_someone",)
    stage = "hold"

    def check(self, req: dict, c: Check) -> str | None:
        """Who they hold."""
        if req.get("target_pins_someone") and not R.held_by(c.target, c.others):
            return "defender is not holding anyone down"
        return None

    def arrange(self, req: dict, sc: dict) -> None:  # noqa: ARG002  the Step interface
        """The defender pins a bystander."""
        sc["bystander_pinned"] = True
