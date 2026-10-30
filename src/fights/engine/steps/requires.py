"""The requirement predicates: one class for each key (or family of keys) of an action's `requires`."""

from __future__ import annotations

from fights.engine import resolve as R
from fights.engine.steps.base import Check, Predicate


class SelfType(Predicate):
    """The actor is one of these creature types."""

    keys = ("self_type",)
    stage = "actor"

    def check(self, req: dict, c: Check) -> str | None:
        """The actor's type."""
        if req.get("self_type") and R.creature_type(c.actor) not in req["self_type"]:
            return f"actor is not {' or '.join(req['self_type'])}"
        return None


class SelfTags(Predicate):
    """The actor's tags: all of, one group of, none of."""

    keys = ("self_tags", "self_tags_any", "self_tags_not")
    stage = "actor"

    def check(self, req: dict, c: Check) -> str | None:
        """The tag requirements."""
        return R.tags_problem(req, c.actor, "actor", "self")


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
        """Raise the attacker's stats."""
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


class EnvTag(Predicate):
    """The scene has this tag (a map's or --env's)."""

    keys = ("env_tag",)
    stage = "actor"

    def check(self, req: dict, c: Check) -> str | None:
        """The scene's tags."""
        if req.get("env_tag") and req["env_tag"] not in c.env:
            return f"scene has no '{req['env_tag']}' (pass --env)"
        return None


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


class NotHolding(Predicate):
    """The actor's hands are empty."""

    keys = ("not_holding",)
    stage = "actor"

    def check(self, req: dict, c: Check) -> str | None:
        """The hands."""
        if req.get("not_holding") and R.st(c.actor).get("holding"):
            return "actor's hands are full"
        return None


class NotClinched(Predicate):
    """The actor is in no clinch."""

    keys = ("not_clinched",)
    stage = "own"

    def check(self, req: dict, c: Check) -> str | None:
        """The clinch."""
        return "actor is in a clinch" if req.get("not_clinched") and R.clinched(c.actor) else None


class Clinched(Predicate):
    """The actor is in a clinch."""

    keys = ("clinched",)
    stage = "own"

    def check(self, req: dict, c: Check) -> str | None:
        """The clinch."""
        return "actor is not in a clinch" if req.get("clinched") and not R.clinched(c.actor) else None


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


class SelfNear(Predicate):
    """The actor stands next to these map features."""

    keys = ("self_near",)
    stage = "own"

    def check(self, req: dict, c: Check) -> str | None:
        """The features."""
        return R.near_problem(c.actor, req.get("self_near", []), "actor", c.grid)


class TargetType(Predicate):
    """The defender is one of these creature types."""

    keys = ("target_type",)
    stage = "kind"

    def check(self, req: dict, c: Check) -> str | None:
        """The defender's type."""
        if req.get("target_type") and R.creature_type(c.target) not in req["target_type"]:
            return f"defender is not {' or '.join(req['target_type'])}"
        return None


class TargetTags(Predicate):
    """The defender's tags: all of, one group of, none of."""

    keys = ("target_tags", "target_tags_any", "target_tags_not")
    stage = "kind"

    def check(self, req: dict, c: Check) -> str | None:
        """The tag requirements."""
        return R.tags_problem(req, c.target, "defender", "target")


class TargetNear(Predicate):
    """The defender stands next to these map features."""

    keys = ("target_near",)
    stage = "kind"

    def check(self, req: dict, c: Check) -> str | None:
        """The features."""
        return R.near_problem(c.target, req.get("target_near", []), "defender", c.grid)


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


class TargetHolding(Predicate):
    """The defender holds something."""

    keys = ("target_holding",)
    stage = "hold"

    def check(self, req: dict, c: Check) -> str | None:
        """The hands."""
        if req.get("target_holding") and not R.st(c.target).get("holding"):
            return "defender is not holding anything"
        return None


class TargetPinsSomeone(Predicate):
    """The defender holds someone down."""

    keys = ("target_pins_someone",)
    stage = "hold"

    def check(self, req: dict, c: Check) -> str | None:
        """Who they hold."""
        if req.get("target_pins_someone") and not R.held_by(c.target, c.others):
            return "defender is not holding anyone down"
        return None
