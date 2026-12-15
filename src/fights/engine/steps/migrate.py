#!/usr/bin/env python3
"""Old actions to the new shape: `migrate_action()`, and the command that rewrites data files once.

An old action is a flat bag of fields (`attack`, `damage`, `on_hit` condition entries, `set_range`, `push`, ...); the
new one is action-level fields, a `roll`, `requires` and five lists of effect steps (`before`, `always`, `on_hit`,
`on_crit`, `on_miss`), see docs/dev/engine.md. The conversion is pure and idempotent, and this module imports nothing
from the project (the brawl-character skill carries an exact copy of this file: tests/test_shipped_data.py keeps the
copy equal), so a draft written the old way still builds.

Every loader runs `migrate_action()` on read, so old sheets, old creature files, hand-dropped files and edits made on
`main` keep loading. `fights-migrate-actions` (`main()`) rewrites the data folders in place, once.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

RANGES = ("apart", "striking", "clinch")  # the order the engine lists them in (an action without `range` allows all)

# the fields an old action has and a new one does not
OLD_ONLY = frozenset(
    (
        "attack",
        "defense",
        "to_hit",
        "auto",
        "damage",
        "damage_stat",
        "on_miss_self",
        "self_conditions",
        "remove_self_conditions",
        "set_range",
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
        "move",
        "push",
        "drag",
        "charge",
    )
)
LISTS = ("before", "always", "on_hit", "on_crit", "on_miss")
# the order of an action's keys once migrated (unknown keys follow, in their own order)
ORDER = (
    "id",
    "name",
    "description",
    "narration",
    "narration_hit",
    "narration_crit",
    "finishers",
    "category",
    "target",
    "range",
    "cost",
    "roll",
    "requires",
    "allow_prone",
    "allow_pinned",
    *LISTS,
)


def is_old(a: dict) -> bool:
    """Whether `a` has an old-only field or a condition entry written the old way (a name, or {cond, ...})."""
    if OLD_ONLY & a.keys():
        return True
    for key in ("on_hit", "on_crit"):
        for e in a.get(key) or ():
            if isinstance(e, str) or (isinstance(e, dict) and "step" not in e):
                return True
    return False


def migrate_action(a: dict) -> dict:
    """The action in the new shape: a new dict for an old action, `a` itself when it is new already.

    Idempotent. The keys come out in canonical order and the steps in the order they play (the engine's slots), unknown
    keys are kept after them, so the full schema still reports them.
    """
    if not is_old(a):
        return migrate_sizes(a)
    out = {k: a[k] for k in ORDER[: ORDER.index("roll")] if k in a}
    lists = {k: [dict(s) for s in a.get(k) or () if isinstance(s, dict) and "step" in s] for k in LISTS}
    self_action = a.get("target") == "self"
    roll = _roll(a, self_action=self_action)
    if roll:
        out["roll"] = roll
    if "requires" in a:
        out["requires"] = a["requires"]
    for k in ("allow_prone", "allow_pinned"):
        if k in a:
            out[k] = a[k]
    _before(a, lists)
    _always(a, lists)
    _on_hit(a, lists)
    _on_crit(a, lists)
    _on_miss(a, lists)
    out |= {k: v for k, v in lists.items() if v}
    out |= {k: v for k, v in a.items() if k not in out and k not in OLD_ONLY and k not in LISTS}
    return migrate_sizes(out)


# --------------------------------------------------------------------------- sizes: from tags to `size`

SIZES = ("small", "medium", "large", "huge")  # the size scale, smallest first (vocab.SIZES; absent: medium)
SIZE_TAG_KEYS = ("self_tags", "self_tags_any", "target_tags", "target_tags_any")  # where old actions named sizes
OLD_HOLD = ({"self_tags": ["large"]}, {"target_tags_any": ["small", "medium"]})  # hold_creature's old pair


def _size_words(entries: object) -> list[str]:
    """The size words among a tag list's plain entries (groups, [tag, tag], are left alone)."""
    return [t for t in entries or () if isinstance(t, str) and t in SIZES]


def _span(words: list[str]) -> dict:
    """{min, max} over these size words."""
    ranks = sorted(SIZES.index(w) for w in words)
    return {"min": SIZES[ranks[0]], "max": SIZES[ranks[-1]]}


def migrate_sizes(a: dict) -> dict:
    """The action with the size words of its tag requirements as size requirements (a new dict), else `a` itself.

    An all-of list's size becomes `{min: s, max: s}`, an any-of list's sizes `{min, max}` over them, both for the side
    they were on (`self_size`, `target_size`); hold_creature's pair (`self_tags: [large]` and `target_tags_any:
    [small, medium]`) becomes `self_size: {min: large}` and `target_vs_self: smaller`. The size words leave the lists
    and an emptied list goes. Idempotent.
    """
    req = a.get("requires")
    if not isinstance(req, dict) or not any(_size_words(req.get(k)) for k in SIZE_TAG_KEYS):
        return a
    found = {k: _size_words(req.get(k)) for k in SIZE_TAG_KEYS}
    new = {}
    for k, v in req.items():
        if k in SIZE_TAG_KEYS and found[k]:
            rest = [t for t in v if t not in found[k]]
            if rest:
                new[k] = rest
        else:
            new[k] = v
    if (
        found["self_tags"] == OLD_HOLD[0]["self_tags"]
        and found["target_tags_any"] == OLD_HOLD[1]["target_tags_any"]
        and not found["self_tags_any"]
        and not found["target_tags"]
    ):
        new["self_size"] = {"min": "large"}
        new["target_vs_self"] = "smaller"
        return {**a, "requires": new}
    for who in ("self", "target"):
        words = found[f"{who}_tags"] or found[f"{who}_tags_any"]
        if words:
            new[f"{who}_size"] = _span(words)
    return {**a, "requires": new}


def migrate_sheet(data: dict) -> dict:
    """A sheet or a creature template with its size tag moved to `size` (`medium`: no `size`), in place; `data`.

    The size words leave `tags` (an emptied list goes), the largest becomes `size` unless the record has one; a
    `size` of medium is dropped. Idempotent.
    """
    if not isinstance(data, dict):
        return data
    tags = data.get("tags")
    words = _size_words(tags) if isinstance(tags, list) else []
    if words and "size" not in data:
        biggest = max(words, key=SIZES.index)
        if biggest != "medium":
            items = list(data.items())
            at = next(i for i, (k, _) in enumerate(items) if k == "tags")
            items.insert(at, ("size", biggest))
            data.clear()
            data.update(items)
    if words:
        rest = [t for t in tags if t not in words]
        if rest:
            data["tags"] = rest
        else:
            del data["tags"]
    if data.get("size") == "medium":
        del data["size"]
    return data


def closing(a: dict) -> bool:
    """A closing action: usable from apart, ending at striking or in a clinch, no movement of its own."""
    return "apart" in a.get("range", RANGES) and a.get("set_range") in ("striking", "clinch") and not a.get("move")


def landing(a: dict) -> bool:
    """A throw: from a clinch to striking distance, the defender ending prone."""
    return (
        a.get("range") == ["clinch"]
        and a.get("set_range") == "striking"
        and any((e if isinstance(e, str) else e.get("cond")) == "prone" for e in a.get("on_hit", []))
    )


def _roll(a: dict, *, self_action: bool) -> dict:
    """`roll`: what the contest needs, {} for an automatic action (and a self action that contests nobody)."""
    if self_action:
        if not a.get("vs_clinchers"):
            return {}
        roll = {k: a[k] for k in ("attack", "defense") if k in a}
        if a.get("to_hit"):
            roll["to_hit"] = a["to_hit"]
        return {**roll, "against": "clinchers"}
    if a.get("auto"):
        return {}
    roll = {k: a[k] for k in ("attack", "defense") if k in a}
    if a.get("to_hit"):
        roll["to_hit"] = a["to_hit"]
    if a.get("charge"):
        roll["charge"] = True
    return roll


def _entry(e: str | dict, *, on: str | None = None, margin: bool = True) -> dict:
    """A condition entry as a `condition` step."""
    e = {"cond": e} if isinstance(e, str) else e
    step: dict = {"step": "condition"}
    if on:
        step["on"] = on
    step["cond"] = e["cond"]
    if e.get("turns") is not None:
        step["turns"] = e["turns"]
    if margin and e.get("min_margin"):
        step["min_margin"] = e["min_margin"]
    return step


def _before(a: dict, lists: dict) -> None:
    """`before`: a dash, a closing action's step-in."""
    if a.get("move") == "dash":
        lists["before"].append({"step": "dash"})
    if closing(a):
        lists["before"].append({"step": "close_in"})


def _always(a: dict, lists: dict) -> None:
    """`always`: the throw that leaves the hand."""
    if a.get("held_after") == "drop":
        lists["always"].append({"step": "throw_held"})


def _damage(a: dict) -> list[dict]:
    """The `damage` step (and `break_held`) of an action's own damage dice or of the held object's."""
    steps = []
    if a.get("damage") or a.get("held_damage"):
        step: dict = {"step": "damage"}
        if a.get("held_damage"):
            step["held"] = True
        if a.get("damage"):
            step["dice"] = a["damage"]
        if a.get("damage_stat"):
            step["stat"] = a["damage_stat"]
        steps.append(step)  # an inert damage_stat (no dice, nothing held) is dropped
    if a.get("held_after") == "break_if_breakable":
        steps.append({"step": "break_held"})
    return steps


def _moves(a: dict) -> list[dict]:
    """The steps that move people: the relation (`set_range`), a drag, a disengage, a push."""
    steps = []
    r = a.get("set_range")
    if r == "clinch":
        steps.append({"step": "clinch"})
    elif r == "striking":
        steps.append({"step": "throw" if landing(a) else "unclinch"})
    elif r == "apart" and not a.get("push") and not a.get("move"):
        steps.append({"step": "slip_away"})  # with a push or a move it did nothing: dropped
    if a.get("drag"):
        steps.append({"step": "drag", "cells": a["drag"]})
    if a.get("move") == "disengage":
        steps.append({"step": "disengage"})
    if a.get("push"):
        steps.append({"step": "push", "cells": a["push"]})
    return steps


def _on_hit(a: dict, lists: dict) -> None:
    """`on_hit`, in the order the engine plays its steps."""
    hit = lists["on_hit"]
    hit += _damage(a)
    hit += _moves(a)
    hit += [_entry(e) for e in a.get("on_hit", []) if isinstance(e, str) or "step" not in e]
    if a.get("disarm"):
        hit.append({"step": "disarm"})
    if a.get("remove_target_conditions"):
        hit.append({"step": "remove", "conds": list(a["remove_target_conditions"])})
    if a.get("interrupt") is not None:
        hit.append({"step": "break_holds", **a["interrupt"]})
    hit += [_entry(e, on="self") for e in a.get("self_conditions", [])]
    if a.get("remove_self_conditions"):
        hit.append({"step": "remove", "on": "self", "conds": list(a["remove_self_conditions"])})
    if a.get("self_damage"):
        hit.append({"step": "self_damage", "hp": a["self_damage"]})
    if a.get("stamina_gain"):
        hit.append({"step": "catch_breath", "stamina": a["stamina_gain"]})
    if a.get("picks_up"):
        hit.append({"step": "pick_up"})
    if a.get("heal"):
        hit.append({"step": "heal", "dice": a["heal"]})
    if a.get("submission"):
        sub = a["submission"]
        hit.append({"step": "submission", **(sub if isinstance(sub, dict) else {})})
    if a.get("compel"):
        c = dict(a["compel"])
        margin = c.pop("min_margin", 0)
        hit.append({"step": "compel", **c, **({"min_margin": margin} if margin else {})})
    if a.get("flee"):
        hit.append({"step": "flee"})


def _on_crit(a: dict, lists: dict) -> None:
    """`on_crit`: the conditions of a crit."""
    lists["on_crit"] += [_entry(e) for e in a.get("on_crit", []) if isinstance(e, str) or "step" not in e]


def _on_miss(a: dict, lists: dict) -> None:
    """`on_miss`: what a miss costs the actor (a margin means nothing there)."""
    lists["on_miss"] += [_entry(e, on="self", margin=False) for e in a.get("on_miss_self", [])]


# --------------------------------------------------------------------------- the command: rewrite files once

SHEET_VERSION = 2  # a sheet's `schema_version` once its actions are in the new shape


def _indent_of(text: str) -> str | int | None:
    """The indent of an indented JSON text: the first indented line's leading spaces (None when it has none)."""
    for line in text.splitlines()[1:]:
        stripped = line.lstrip(" ")
        if stripped and stripped != line:
            return len(line) - len(stripped)
    return None


def migrate_data(data: object) -> bool:
    """Migrate the actions inside one parsed data file (a pool, a creature file, a sheet); whether any changed."""
    changed = False
    if isinstance(data, dict):
        holders = [data] if isinstance(data.get("actions"), list) else []
        holders += [t for t in data.get("creatures", ()) if isinstance(t, dict) and isinstance(t.get("actions"), list)]
        for h in [data, *data.get("creatures", ())] if isinstance(data.get("creatures"), list) else [data]:
            if isinstance(h, dict) and "stats" in h:  # a sheet or a creature template: its size
                before = dict(h)
                migrate_sheet(h)
                changed = changed or list(h.items()) != list(before.items())
        for h in holders:
            new = [migrate_action(a) if isinstance(a, dict) else a for a in h["actions"]]
            if new != h["actions"]:
                h["actions"] = new
                changed = True
        if changed and "starting_status" in data and data.get("schema_version", 1) < SHEET_VERSION:
            data["schema_version"] = SHEET_VERSION
    return changed


def rewrite(path: Path, *, dry_run: bool = False) -> bool:
    """Rewrite one JSON file in the new shape, keeping its indent, newline and final newline; whether it changed."""
    raw = path.read_bytes().decode("utf-8")
    newline = "\r\n" if "\r\n" in raw else "\n"
    text = raw.replace("\r\n", "\n")
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return False
    if not migrate_data(data):
        return False
    indent = _indent_of(text) or 2
    out = json.dumps(data, indent=indent, ensure_ascii=False) + ("\n" if text.endswith("\n") else "")
    if not dry_run:
        path.write_bytes(out.replace("\n", newline).encode("utf-8"))
    return True


def json_files(root: Path) -> list[Path]:
    """The .json files of a folder (or the one file), path order, hidden ones left out."""
    if root.is_file():
        return [root]
    return sorted(
        p for p in root.rglob("*.json") if not any(part.startswith(".") for part in p.relative_to(root).parts)
    )


def main(argv: list[str] | None = None) -> int:
    """`fights-migrate-actions [PATH ...] [--dry-run]`: rewrite old actions in place, a line per changed file."""
    p = argparse.ArgumentParser(prog="fights-migrate-actions", description=(__doc__ or "").split("\n")[0])
    p.add_argument(
        "paths", nargs="*", help="folders or files (default: every setting's common actions, creatures, sheets)"
    )
    p.add_argument("--dry-run", action="store_true", help="say what would change, write nothing")
    args = p.parse_args(argv)
    if args.paths:
        roots = [Path(x) for x in args.paths]
    else:
        from fights.engine import paths  # noqa: PLC0415  only the command needs the project's folders

        tree = paths.DATA / "settings"  # every setting's folders, or a flat data root's own
        tops = sorted(d for d in tree.iterdir() if d.is_dir()) if tree.is_dir() else [paths.DATA]
        roots = [t / k for t in tops for k in ("common/actions", "common/creatures", "fighters") if (t / k).exists()]
    changed = 0
    for root in roots:
        for f in json_files(root):
            if rewrite(f, dry_run=args.dry_run):
                changed += 1
                print(f"{'would rewrite' if args.dry_run else 'rewrote'} {f}")
    print(f"{changed} file(s) {'would change' if args.dry_run else 'changed'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
