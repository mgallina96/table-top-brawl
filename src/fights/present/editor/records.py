"""The editor's record half without Textual: the figures' and the rating's text, the field rules, New / Copy / Delete.

What the record area (actions, fighters, creatures) does to the model, free of widgets, for the Textual editor's
`Records` (`fights.ui.editor.records`, which re-exports these names) and the editor presenter alike: the right
column's text (`render_stats()`, `render_rating()`, `lint_text()`, `info_text()`), a field's change written into the
open record (`apply_action_field()`, `apply_char_field()`: a section switched on from the stash, the area following
the target, HP following END), which rows and lists an action shows, the figures' and the rating's computations
(`run_stats()`, `run_rating()`, cancelled by a `stop()` the caller ties to the model's `gen`), and New, Copy and
Delete of fighters, creatures and actions on the model's lists (the dialog's values in, the record out).
"""

from __future__ import annotations

import copy
import json
import os
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

from rich.text import Text

from fights.engine import balance as B
from fights.engine import difficulty as DF
from fights.engine import rating as RT
from fights.engine import resolve as R
from fights.engine.steps import query as Q
from fights.present.editor.dialogs import Ask
from fights.present.editor.docs import Owner, Source, _new_file_problem, get_path, numbered, set_path, sorted_actions

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable
    from pathlib import Path

    from fights.present.editor.model import EditorModel


RATING_JOBS = max(
    1, (os.cpu_count() or 2) - 1
)  # processes the strength rating plays its duels in (one core left for the screen)

NEW_ACTION = {
    "id": "new_action",
    "name": "new action",
    "category": "strike",
    "target": "opponent",
    "range": ["striking"],
    "cost": 2,
    "roll": {"attack": "STR", "defense": "AGI"},
    "on_hit": [{"step": "damage", "dice": "1d6", "stat": "STR"}],
}

TOGGLE_DEFAULTS = {  # what switching a section on writes
    "roll": {"attack": "STR", "defense": "AGI"}
}
NEW_AREA = {"shape": "around", "size": 1}  # what turning an action's target to area gives it first
AIM_RANGE = R.THROW_RANGE  # a burst's aim_range when its shape is picked


def new_sheet_data(name: str, tier: str, style: str) -> dict:
    """A fresh fighter sheet: every stat at the tier's average, no own actions, no reasons yet.

    A fresh fighter sheet: every stat at the tier's average (the budget spread evenly, the remainder on the first
    stats), initiative, HP and stamina as the character builder derives them, no own actions, no reasons yet.
    Built by the skill's builder when it is there, else the same way here.
    """
    budget = B.TIERS.get(tier, B.TIERS["fit"])
    stats = {s: budget // len(R.STATS) for s in R.STATS}
    for s in R.STATS[: budget - sum(stats.values())]:
        stats[s] += 1
    bc = B.builder()
    if bc is not None:
        char, _, _ = bc.build({"name": name, "tier": tier, "style": style, "stats": stats})
        if char is not None:
            return char
    d = B.derived(stats)
    status = {
        "hp": d["hp"],
        "max_hp": d["hp"],
        "stamina": d["stamina"],
        "max_stamina": d["stamina"],
        "conditions": {},
        "holding": None,
        "low_hp_checked": False,
    }
    return {
        "schema_version": 1,
        "name": name,
        "tier": tier,
        "style": style,
        "willing_to_yield": True,
        "stats": stats,
        "reasons": {},
        "initiative": d["initiative"],
        "initiative_reason": "",
        "notes": "",
        "actions": [],
        "starting_status": status,
    }


TIER_SLACK = 2  # a rated stat sum this close to the tier's budget is about right


def pct(x: float | None) -> str:
    """A chance as a percentage ("-" for none)."""
    return "-" if x is None else f"{x:.0%}"


def render_stats(a: dict, rep: dict, grid: list[list[float]] | None, peer_list: list) -> Text:
    """The action's balance figures for the right panel."""
    t = Text()
    if rep.get("blocked"):
        t.append(f"Can't simulate: {rep['blocked']}\n", "bold yellow")
        if rep.get("builder_score") is not None:
            t.append(f"builder score {rep['builder_score']:.1f}\n")
        return t
    if rep["notes"]:
        t.append("Scenario: " + "; ".join(rep["notes"]) + "\n", "dim")
    if rep.get("speed") is not None and a.get("target", "opponent") != "self":
        t.append("Reach ", "bold").append("any distance" if rep["reach"] is None else f"from {rep['reach']} cells away")
        t.append(f" (speed {rep['speed']})\n", "dim")
    if rep["rolled"]:
        t.append("Hit ", "bold").append(pct(rep["hit"]))
        t.append("   Crit ", "bold").append(pct(rep["crit"]) + "\n")
    else:
        t.append("Automatic", "bold").append(f" (works {pct(rep['hit'])})\n")
    if rep["avg_damage"] or Q.aimed(a):
        _stats_damage(t, rep)
    _stats_effects(t, rep)
    if grid:
        t.append("\nHit chance, every stat at (attacker rows / defender columns)\n", "bold")
        t.append("        def 3  def 5  def 7\n", "dim")
        for lv, row in zip((3, 5, 7), grid, strict=False):
            t.append(f"  att {lv}" + "".join(f"{pct(x):>7}" for x in row) + "\n")
    peers = [(p, r) for p, r in peer_list if not r.get("blocked")]
    if peers:
        _stats_peers(t, a, rep, peers)
    if v := B.verdicts(a, rep, peer_list):
        t.append("\nLook closer\n", "bold yellow")
        for x in v:
            t.append(f"  ! {x}\n", "yellow")
    t.append(
        "\nSingle-use figures: what an action sets up (pins, compulsions, conditions) is worth more than they show.\n",
        "dim",
    )
    return t


def _stats_damage(t: Text, rep: dict) -> None:
    """render_stats(): the damage, per stamina, and the uses to down a fresh defender."""
    t.append("Damage ", "bold").append(
        f"{rep['avg_damage']:.1f} per use, {rep['avg_damage_on_hit']:.1f} on a hit, max {rep['max_damage']}\n"
    )
    ps = rep["per_stamina"]
    t.append("Per stamina ", "bold").append("free (cost 0)" if ps is None else f"{ps:.2f}")
    if rep.get("builder_score") is not None:
        t.append(f"   builder score {rep['builder_score']:.1f}", "dim")
    t.append("\n")
    if rep.get("uses_to_down"):
        t.append(f"~{rep['uses_to_down']:.1f} uses to down a fresh defender; one use downs them {pct(rep['down'])}\n")


def _stats_effects(t: Text, rep: dict) -> None:
    """render_stats(): healing, stamina, the conditions and flags given, submission and compulsion."""
    if rep.get("avg_healed"):
        t.append("Heals ", "bold").append(f"{rep['avg_healed']:.1f} HP per use\n")
    if rep.get("avg_stamina_gained"):
        t.append("Stamina ", "bold").append(f"+{rep['avg_stamina_gained']:.1f} per use\n")
    for key, title in (("target_conditions", "Defender gets"), ("self_conditions", "Attacker gets")):
        if rep.get(key):
            t.append(f"{title} ", "bold").append(", ".join(f"{k} {pct(v)}" for k, v in sorted(rep[key].items())) + "\n")
    flags = {k: v for k, v in rep.get("flags", {}).items() if k not in ("knockdown", "defender down")}
    if flags:
        t.append("Also ", "bold").append(", ".join(f"{k} {pct(v)}" for k, v in sorted(flags.items())) + "\n")
    if sub := rep.get("submission"):
        t.append("Submission ", "bold").append(f"locks after {sub['lock_at']} hits, ~{sub['uses_to_lock']:.1f} uses\n")
    if cp := rep.get("compel"):
        t.append("Compel ", "bold").append(
            f"lands {pct(cp['chance'])}, shaken off {pct(cp['resist'])} per check, "
            f"~{cp['expected_turns']:.1f} turns obeyed\n"
        )


def _stats_peers(t: Text, a: dict, rep: dict, peers: list) -> None:
    """render_stats(): the common actions of the same category, same matchup, by damage per stamina."""
    t.append(f"\nCommon {a.get('category')} actions, same matchup\n", "bold")
    t.append(f"  {'action':<18}{'cost':>4}{'hit':>6}{'dmg':>6}{'/st':>6}  effect\n", "dim")
    rows = [(p.get("id", "?"), p.get("cost", 0), r) for p, r in peers] + [("> this one", a.get("cost", 0), rep)]
    rows.sort(key=lambda x: -(x[2].get("per_stamina") or 0))
    for name, cost, r in rows:
        ps = r.get("per_stamina")
        line = (
            f"  {name[:17]:<18}{cost:>4}{pct(r.get('hit')):>6}{r.get('avg_damage', 0):>6.1f}"
            f"{'-' if ps is None else f'{ps:.2f}':>6}  {B.main_effect(r)[:18]}\n"
        )
        t.append(line, "bold cyan" if name == "> this one" else "")


def render_rating(r: dict, c: dict, scope: str) -> Text:
    """The character's strength rating for the right panel."""
    t = Text()
    if r.get("error") == RT.FIXED_UNRATED:
        return t.append(f"Strength: {r['error']}\n", "yellow")
    if "error" in r:
        return t.append(f"Strength: the duels failed: {r['error']}\n", "bold red")
    edge = {"above": "  (beats every rung)", "below": "  (loses to every rung)"}.get(r["beyond"], "")
    t.append("Strength  ", "bold").append(f"level {r['level']}", "bold cyan")
    t.append(f"  ({r['low']}-{r['high']}){edge}\n", "dim")
    t.append(
        f"fights like every stat at {r['level']}: a stat sum of {r['stat_sum']} "
        f"({r['tier'] if ' ' in r['tier'] else 'the ' + r['tier'] + ' budget'})\n"
    )
    if scope == "sheet" and c.get("tier") in B.TIERS:
        own = B.TIERS[c["tier"]]
        diff = r["stat_sum"] - own
        style = "green" if abs(diff) <= TIER_SLACK else "yellow"
        t.append(f"its tier says {c['tier']} ({own}): ", "dim").append(
            "about right"
            if abs(diff) <= TIER_SLACK
            else f"plays {'stronger' if diff > 0 else 'weaker'} than that by {abs(diff)}",
            style,
        ).append("\n")
    t.append("\nWins against every stat at N\n", "bold")
    for lv, sc in sorted(r["rungs"].items()):
        t.append(f"  {lv:>2}  ").append("#" * round(sc * 20), "cyan").append(" " * (20 - round(sc * 20)))
        t.append(f" {sc:4.0%}\n")
    bd = r["breakdown"]
    t.append(f"\nAgainst every stat {RT.REFERENCE}\n", "bold")
    t.append(
        f"  won {bd['won']:.0%}, lost {bd['lost']:.0%}, drawn {bd['drawn']:.0%}; ~{bd['turns']:.0f} turns a fight\n"
    )
    t.append(f"  deals {bd['dealt_per_turn']:.1f} damage a turn, takes {bd['taken_per_turn']:.1f}\n")
    for key, title in (("wins_by", "wins by"), ("losses_by", "loses by")):
        if bd[key]:
            t.append(f"  {title}: " + ", ".join(f"{k} {v:.0%}" for k, v in bd[key].items()) + "\n")
    if bd["used"]:
        t.append("\nWhat it uses most\n", "bold")
        for aid, share in bd["used"][:8]:
            t.append(f"  {aid[:24]:<25}{share:4.0%}\n")
    render_extras(t, r)
    t.append(
        f"\n{r['duels']} duels a rung, fixed seeds, both sides played by the same simple AI: a relative measure, "
        "not how a person would play them. Unsaved common edits count; scene tags don't.\n",
        "dim",
    )
    return t


def render_extras(t: Text, r: dict) -> None:
    """The strength panel's lines after the level: the gated actions, the roster line, the pack figure."""
    if text := RT.gated_text(r.get("gated") or {"actions": []}):
        t.append(f"\n{text[0].upper()}{text[1:]}.\n", "yellow")
    if (ro := r.get("roster")) is not None:
        t.append("\nRoster  ", "bold").append(RT.roster_text(ro) if ro["of"] else "no other sheet to duel")
        t.append(f"  ({ro['of']} sheets, {RT.ROSTER_DUELS} duels each)\n", "dim")
    if (pk := r.get("pack")) is not None:
        t.append("\nPack  ", "bold").append(f"{pk['text']}", "bold cyan")
        t.append(f" of it fight like one level-{RT.REFERENCE} person\n")
    if r.get("extra_progress"):
        t.append(f"\n{r['extra_progress']}\n", "dim")


# ---------------------------------------------------------------------- the checks and the info line


def lint_text(errors: list[str], warnings: list[str]) -> Text:
    """The checks' panel: each error in red, each warning in yellow, or "no problems"."""
    t = Text()
    for e in errors:
        t.append(f"error: {e}\n", "bold red")
    for w in warnings:
        t.append(f"warning: {w}\n", "yellow")
    if not errors and not warnings:
        t.append("no problems\n", "green")
    return t


def info_text(o: Owner, c: dict) -> Text:
    """The line above a character's form: what the stats give (HP, stamina, initiative, speed, the stat sum)."""
    stats = c.get("stats") if isinstance(c.get("stats"), dict) else {}
    t = Text()
    if B.stats_errors(stats):
        return t.append("fix the stats to see HP, stamina and initiative", "yellow")
    d = B.derived(stats)
    if o.scope == "sheet":
        st = c.get("starting_status") or {}
        hp, sta = st.get("max_hp", "?"), st.get("max_stamina", "?")
    else:
        hp, sta = c.get("hp", d["hp"]), c.get("stamina", d["stamina"])
    ini = c.get("initiative", d["initiative"])
    t.append("HP ", "bold").append(f"{hp}   ").append("stamina ", "bold").append(f"{sta}   ")
    t.append("initiative ", "bold").append(f"{ini}")
    if ini != d["initiative"]:
        t.append(f" (formula {d['initiative']})", "dim")
    spd = c.get("speed") or d["speed"]
    t.append("   speed ", "bold").append(f"{spd}")
    t.append(" (formula)" if not c.get("speed") else f" (formula {d['speed']})" if spd != d["speed"] else "", "dim")
    total = sum(stats.values())
    t.append("   stat sum ", "bold").append(f"{total}")
    if o.scope == "sheet" and c.get("tier") in B.TIERS:
        budget = B.TIERS[c["tier"]]
        t.append(f" / {budget} ({c['tier']})", "green" if total == budget else "yellow")
    return t


# ---------------------------------------------------------------------- an action's fields


@dataclass
class Edit:
    """What a field's change did to the open record: whether it changed, and what the form must show again.

    `rewrite`: the field paths whose shown value changed with it (a section switched, the area following the target);
    `visibility`: the rows and lists shown may differ; `retree`: the owner's node is filled again (an id, a category).
    """

    changed: bool = False
    rewrite: tuple[str, ...] = ()
    visibility: bool = False
    retree: bool = False


VISIBILITY_PATHS = ("target", "roll", "roll.against", "area.shape")  # an action's fields the rows shown follow


def action_row_shown(a: dict, path: str) -> bool:
    """Whether an action's field row is shown: a section's fields while it is on, some rows by the area.

    range, aim_range and precision by the area (precision: a burst's, or one the action has already).
    """
    root = path.split(".", 1)[0]
    area = a.get("target") == "area"
    if root in TOGGLE_DEFAULTS and "." in path:
        return root in a
    if path == "range":  # an area reaches where its area says
        return not area
    if path == "area.aim_range":
        return area and get_path(a, "area.shape") == "burst"
    if path == "precision":
        return (area and get_path(a, "area.shape") == "burst") or bool(a.get("precision"))
    return True


def area_shown(a: dict) -> bool:
    """Whether the Area section is shown (an area action)."""
    return a.get("target") == "area"


def step_list_shown(a: dict, name: str) -> bool:
    """Whether a step list's section is shown: a self action with no roll has only On success (and lists it holds)."""
    bare = a.get("target", "opponent") == "self" and "roll" not in a
    return not bare or name == "on_hit" or name in a


def apply_action_field(
    a: dict, stash: dict[str, object], *, paths: Iterable[str], path: str, kind: str, new: object, canon_old: object
) -> Edit:
    """Write field `path` (of `kind`, read as `new`) into action `a`; `canon_old`: its old value as the field shows it.

    A toggle switches its section on (from `stash`, else its defaults) or off (into `stash`); the target and the
    area's shape bring what goes with them (`area_follows()`). `paths`: the form's field paths (what to rewrite).
    """
    paths = tuple(paths)
    if kind == "toggle":
        if bool(new) == (path in a):
            return Edit()
        if new:
            set_path(a, path, stash.pop(path, copy.deepcopy(TOGGLE_DEFAULTS[path])))
        else:
            stash[path] = a.pop(path)
        return Edit(changed=True, rewrite=tuple(p for p in paths if p.startswith(path + ".")), visibility=True)
    if new == canon_old:
        return Edit()
    set_path(a, path, new)
    rewrite: tuple[str, ...] = ()
    if path in ("target", "area.shape"):
        area_follows(a, stash, path)
        rewrite = tuple(p for p in paths if p == "range" or p.startswith(("area.", "roll")))
    return Edit(changed=True, rewrite=rewrite, visibility=path in VISIBILITY_PATHS, retree=path in ("id", "category"))


def area_follows(a: dict, stash: dict[str, object], path: str) -> None:
    """The target turned to area (or away from it), or the shape changed: what goes with it.

    An area action gets an area (NEW_AREA, or the one stashed), a roll and no range (stashed); leaving area puts
    the range back and stashes the area. A burst gets an aim_range (AIM_RANGE), any other shape loses it.
    """
    if path == "target":
        if a.get("target") == "area":
            if "range" in a:
                stash["range"] = a.pop("range")
            a.setdefault("area", stash.pop("area", copy.deepcopy(NEW_AREA)))
            a.setdefault("roll", stash.pop("roll", copy.deepcopy(TOGGLE_DEFAULTS["roll"])))
        elif "area" in a:
            stash["area"] = a.pop("area")
            if "range" in stash:
                a["range"] = stash.pop("range")
    elif get_path(a, "area.shape") == "burst":
        a["area"].setdefault("aim_range", AIM_RANGE)
    elif isinstance(a.get("area"), dict):
        a["area"].pop("aim_range", None)


# ---------------------------------------------------------------------- a character's fields


def apply_char_field(o: Owner, c: dict, *, mode: str, path: str, kind: str, new: object, canon_old: object) -> Edit:
    """Write field `path` (of `kind`, read as `new`) into character `c` of owner `o` (`mode`: sheet or creature).

    A sheet's HP and stamina follow END while they are what the builder made of it; a holding is null when empty,
    never absent; the name is the owner's label. `retree`: the matchup lists name the character (a name, an id).
    """
    if new == canon_old:
        return Edit()
    if path == "stats.END" and mode == "sheet" and isinstance(new, int):
        start = c.get("starting_status") or {}
        was = B.derived(c.get("stats", {}))
        if start.get("max_hp") == was["hp"] and start.get("max_stamina") == was["stamina"]:
            now = B.derived(dict(c["stats"], END=new))  # HP and stamina follow END, as the builder made them
            start.update(hp=now["hp"], max_hp=now["hp"], stamina=now["stamina"], max_stamina=now["stamina"])
    if kind == "holding":  # starting_status.holding is null when empty, never absent
        c.setdefault("starting_status", {})["holding"] = new
    else:
        set_path(c, path, new)
    if path == "name":
        o.label = str(new or "?")
    return Edit(changed=True, retree=path in ("name", "id"))


# ---------------------------------------------------------------------- the figures and the rating


def rating_input(o: Owner, c: dict) -> dict:
    """The character as a fresh sheet for the duels (a creature: one spawned instance)."""
    if o.scope == "creature":
        return R.creature_sheet(c, c.get("name") or "Creature")
    return {
        k: copy.deepcopy(v) for k, v in c.items() if k not in ("current_status", "_path", "_id", "reasons", "notes")
    }


def roster_sheets(model: EditorModel) -> list[dict]:
    """The fighters folder's sheets as the editor holds them (unsaved edits count), those that load."""
    out = []
    for o in model.sheet_owners():
        data = o.source.data
        if isinstance(data, dict) and R.schema.load_error(data) is None:
            out.append({k: copy.deepcopy(v) for k, v in data.items() if k not in ("current_status", "_path", "_id")})
    return out


def rating_extras(
    char: dict, pool: list[dict], roster: list[dict] | None, *, stop: Callable[[], bool], say: Callable[[str], None]
) -> dict | None:
    """After the level: a sheet's roster comparison or a creature's pack figure (None: a newer edit stopped it)."""
    if roster is not None:
        ro = RT.roster(char, roster, pool, stop=stop, jobs=RATING_JOBS,
                       progress=lambda p: say(f"Roster: dueling... {len(p['members'])} of {p['of']}"))  # fmt: skip
        return None if ro is None else {"roster": ro}
    pk = DF.pack(char, pool, stop=stop, jobs=RATING_JOBS,
                 progress=lambda p: say(f"Pack: groups of 1 to {max(p['groups'])} tried..."))  # fmt: skip
    return None if pk is None else {"pack": pk}


def run_rating(
    char: dict,
    pool: list[dict],
    roster: list[dict] | None,
    *,
    stop: Callable[[], bool],
    progress: Callable[[dict], None],
    level: Callable[[dict], None],
    say: Callable[[dict], None],
) -> dict | None:
    """The rating's duels, then the roster line or the pack figure; None when `stop()` said a newer edit came.

    `progress(partial)`: each rung as it ends; `level(r)`: the level once known; `say(r)`: the level with the extra
    figure's progress line. An error comes back as `{"error": ...}`.
    """
    try:
        r = RT.rate(char, pool, stop=stop, progress=progress, jobs=RATING_JOBS)
        if r is not None and "error" not in r:
            level(r)
            base = r
            extra = rating_extras(char, pool, roster, stop=stop, say=lambda t: say(base | {"extra_progress": t}))
            r = None if extra is None else r | extra
    except Exception as ex:  # noqa: BLE001  safety net: an own action the engine can't run
        r = {"error": f"{type(ex).__name__}: {ex}"}
    return r


def rating_progress_text(partial: dict) -> Text:
    """Each finished rung of the rating, while it runs."""
    done = ", ".join(f"level {k}: {v:.0%}" for k, v in sorted(partial["rungs"].items()))
    return Text(f"Strength: fighting the ladder... {done}", "dim")


RATING_BUSY = "Strength: fighting the ladder..."
RATING_FIX = "Strength: fix the errors first."


def fighter_for(model: EditorModel, key: str) -> dict:
    """The sheet a matchup key names: the owner, a baseline, a creature or a fighter."""
    kind, _, rest = key.partition(":")
    if kind == "owner":
        o = model.owner
        try:
            if o is not None and o.scope == "sheet":
                return B.fighter(o.source.data)
            if o is not None and o.scope == "creature":
                return R.creature_sheet(o.creature, o.label)
        except KeyError, TypeError:
            pass
        return B.baseline(5)
    if kind == "base":
        return B.baseline(int(rest))
    o = model.matchup_keys.get(key)
    if o is None or o not in model.owners:
        return B.baseline(5)
    return B.fighter(o.source.data) if kind == "sheet" else R.creature_sheet(o.creature, o.label)


def peers_of(a: dict, pool: list[dict]) -> list[dict]:
    """The common actions an action's figures compare it with: the same category and target, not itself."""
    return [
        p
        for p in pool
        if p.get("id") != a.get("id")
        and p.get("category") == a.get("category")
        and p.get("target", "opponent") == a.get("target", "opponent")
    ]


def run_stats(a: dict, att: dict, dfn: dict, pool: list[dict], *, cache: dict, mkey: tuple) -> dict:
    """An action's figures in a matchup: its report, the hit-chance grid and its peers' reports (cached by `mkey`)."""
    rep = B.analyze(a, att, dfn)
    grid = B.hit_grid(a)
    peer_list = []
    for p in peers_of(a, pool):
        key = (json.dumps(p, sort_keys=True), mkey)
        if key not in cache:
            cache[key] = B.analyze(p, att, dfn, B.PEER_SIMS)
        peer_list.append((p, cache[key]))
    return {"report": rep, "grid": grid, "peers": peer_list}


# ---------------------------------------------------------------------- New, Copy and Delete


def check_new_fighter(model: EditorModel, v: dict) -> str | None:
    """Why a new fighter's name won't do, or None."""
    name = v["name"]
    if not name:
        return "A fighter needs a name."
    if taken := next(
        (o for o in model.sheet_owners() if str(o.source.data.get("name", "")).lower() == name.lower()), None
    ):
        return f"{taken.label} already has that name."
    if model.fighters_root is None:
        return "No fighters folder (--fighters)."
    return None


def new_fighter_asks() -> list[Ask]:
    """The New fighter dialog's questions: the name, the tier, the style."""
    return [
        Ask("name", placeholder="their name (Dock Worker)"),
        Ask("tier", "select", "tier", "fit", [(f"{t} ({n})", t) for t, n in B.TIERS.items()]),
        Ask("style", "select", "style", "brawler", [(s, s) for s in B.STYLES]),
    ]


def add_sheet(model: EditorModel, data: dict, path: Path, like: Source | None = None) -> Owner:
    """A new fighter in the model, unsaved (its file is written on ctrl+s), at `path` (laid out like `like`)."""
    rel = path.relative_to(model.fighters_root).as_posix()  # type: ignore[arg-type]
    src = Source("sheet", path, data, dirty=True, trailing=True, rel=rel)
    if like is not None:
        src.indent, src.newline, src.trailing = like.indent, like.newline, like.trailing
    o = Owner(src, data.setdefault("actions", []), "sheet", str(data.get("name") or path.stem), new=True)
    o.orig_name = o.label
    model.owners.append(o)
    return o


def fighter_copy(model: EditorModel, src: Owner) -> dict:
    """A fighter's sheet as "<name> copy" (numbered when taken): the same stats and actions, a fresh status."""
    names = {str(o.source.data.get("name", "")).lower() for o in model.sheet_owners()}
    base = f"{src.source.data.get('name') or src.label} copy"
    name = numbered(base, lambda n: n.lower() in names, " ")
    data = {k: copy.deepcopy(v) for k, v in src.source.data.items() if k not in ("current_status", "_path", "_id")}
    data["name"] = name
    return data


def fighter_users(model: EditorModel, o: Owner) -> list[str]:
    """The scenarios with a preset or a wave fighter whose sheet is `o`'s."""
    key = o.source.path.resolve()
    return model.scenarios_naming(
        lambda doc, e: (p := model.preset_owner(doc, e.get("sheet"))) is not None and p.source.path.resolve() == key
    )


def creature_users(model: EditorModel, o: Owner) -> list[str]:
    """The scenarios naming creature `o` by its id."""
    cid = o.creature.get("id")
    return model.scenarios_naming(lambda _doc, e: e.get("creature") == cid)


def drop_owner(model: EditorModel, o: Owner) -> bool:
    """A fighter or a creature out of the model's lists, into the trash; False when it was gone already.

    A creature's entry leaves its file's list (the file is rewritten on ctrl+s, kept when it is emptied), a sheet's
    file is removed on ctrl+s.
    """
    if o not in model.owners:
        return False
    model.owners.remove(o)
    o.deleted = True
    model.trash.append(o)
    if o.scope == "creature":
        lst = o.source.data.get("creatures")
        if isinstance(lst, list):
            lst[:] = [t for t in lst if t is not o.creature]
        o.source.dirty = True
    return True


def creature_sources(model: EditorModel) -> list[Source]:
    """Every creatures file: the ones holding a template the editor knows, deleted and new ones, then the others.

    The folder's other files are read when New first needs them (kept in `extra_creature_sources`).
    """
    out = {o.source.path.resolve(): o.source for o in model.owners if o.scope == "creature"}
    for r in model.trash:
        if isinstance(r, Owner) and r.scope == "creature":
            out.setdefault(r.source.path.resolve(), r.source)
    for s in model.extra_creature_sources:
        out.setdefault(s.path.resolve(), s)
    root = model.creatures_root
    if root.exists():
        for f in R.data_files(root):
            if f.resolve() not in out:
                try:
                    s = Source.read("creatures", f, f.relative_to(root).as_posix() if root.is_dir() else f.name)
                except OSError, ValueError:
                    continue
                if isinstance(s.data, dict) and isinstance(s.data.get("creatures"), list):
                    model.extra_creature_sources.append(s)
                    out[f.resolve()] = s
    return sorted(out.values(), key=lambda s: s.rel)


def creature_ids(model: EditorModel) -> set[str]:
    """The ids of every creature template the editor holds."""
    return {str(o.creature.get("id")) for o in model.creature_owners()}


def check_new_creature(model: EditorModel, v: dict) -> str | None:
    """Why a new creature's id, name or file won't do, or None."""
    cid = v["id"]
    if not cid or not re.fullmatch(r"[a-z0-9_]+", cid):
        return "The id must be snake_case: lower-case letters, digits and _ (rat_king)."
    if cid in creature_ids(model):
        return f"Another creature has the id {cid!r}."
    if not v["name"]:
        return "A creature needs a name (what each spawned one is called)."
    return _new_file_problem(v, model.creatures_root, lambda: creature_sources(model), "vermin")


def new_creature_asks(model: EditorModel, here: Source | None) -> list[Ask]:
    """The New creature dialog's questions: id, name, type, the file (`here`'s first) or a new one."""
    opts = [(s.rel, s.rel) for s in creature_sources(model)]
    default = here.rel if here is not None else (opts[0][1] if opts else None)
    return [
        Ask("id", placeholder="snake_case id (rat_king)"),
        Ask("name", placeholder="what each spawned one is called (Rat king)"),
        Ask("creature_type", "select", "creature type", "humanoid", [(t, t) for t in R.CREATURE_TYPES]),
        Ask("file", "select", "file", default, opts),
        Ask("new_file", label="or a new file", placeholder="a new file of the folder (vermin.json)"),
    ]


def new_creature(model: EditorModel, v: dict) -> tuple[dict, Source]:
    """The New creature dialog's answer as a template and the file it goes in (a new file kept with the others)."""
    tpl = {
        "id": v["id"],
        "name": v["name"],
        "creature_type": v["creature_type"],
        "stats": dict.fromkeys(R.STATS, 5),
        "actions": [],
    }
    if v.get("new_file"):
        rel = v["new_file"] if v["new_file"].endswith(".json") else f"{v['new_file']}.json"
        src = Source("creatures", model.creatures_root / rel, {"creatures": []}, trailing=True, rel=rel)
        model.extra_creature_sources.append(src)
    else:
        src = next(s for s in creature_sources(model) if s.rel == v["file"])
    return tpl, src


def add_creature(model: EditorModel, tpl: dict, src: Source, after: Owner | None = None) -> tuple[Owner, Owner | None]:
    """A creature template added to its file's list (after `after`'s, else at the end), unsaved.

    The new owner, and the one whose node it goes after (None: the file's first).
    """
    lst = src.data.setdefault("creatures", [])
    if after is not None and after.creature in lst:
        lst.insert(next(i for i, t in enumerate(lst) if t is after.creature) + 1, tpl)
    else:
        lst.append(tpl)
    src.dirty = True
    o = Owner(src, tpl.setdefault("actions", []), "creature", str(tpl.get("name") or tpl.get("id")), tpl, new=True)
    o.orig_name = o.label
    same = [x for x in model.owners if x.scope == "creature" and x.source is src]
    ref = after if after is not None else (same[-1] if same else None)
    if ref is None:
        ref = next((x for x in reversed(model.owners) if x.scope in ("common", "creature")), None)
    model.owners.insert(model.owners.index(ref) + 1 if ref is not None else 0, o)
    return o, after if after is not None else (same[-1] if same else None)


def creature_copy(model: EditorModel, src: Owner) -> dict:
    """A creature's template as `<id>_copy` (numbered when taken), named "<name> copy"."""
    ids = creature_ids(model)
    tpl = copy.deepcopy(src.creature)
    tpl["id"] = numbered(f"{src.creature.get('id')}_copy", lambda i: i in ids, "_")
    tpl["name"] = f"{src.creature.get('name') or tpl['id']} copy"
    return tpl


def unique_id(model: EditorModel, o: Owner, base: str) -> str:
    """`base`, or `base_2`, `base_3`... the first id the owner's actions (or the common ones) don't use."""
    taken = {a.get("id") for a in (model.common_actions() if o.scope == "common" else o.actions)}
    if base not in taken:
        return base
    n = 2
    while f"{base}_{n}" in taken:
        n += 1
    return f"{base}_{n}"


def new_action(model: EditorModel, o: Owner, category: str | None) -> dict:
    """A new action for owner `o` (in `category` when given), added to its actions (the caller marks it unsaved)."""
    a = copy.deepcopy(NEW_ACTION)
    a["id"] = unique_id(model, o, a["id"])
    if category:  # New from a category node (or next to an action): same category
        a["category"] = category
    if o.scope == "creature" and R.creature_type(o.creature) == "beast":
        a.update(name="new move", roll={"attack": "AGI", "defense": "AGI"})
        a["on_hit"][0]["stat"] = "STR"
    o.actions.append(a)
    return a


def remove_action(o: Owner, a: dict) -> dict | None:
    """Action `a` out of `o`'s actions; the one to open next (the first by sort), or None."""
    o.actions[:] = [x for x in o.actions if x is not a]
    return sorted_actions(o.actions)[0] if o.actions else None


def merge_char_json(c: dict, new: dict) -> None:
    """A character replaced by the JSON tab's object, its actions, status and file keys kept (not shown there)."""
    keep = {k: c[k] for k in ("actions", "current_status", "_path", "_id") if k in c}
    merged = {k: keep[k] if k in keep else new[k] for k in c if k in keep or k in new}
    merged.update({k: v for k, v in new.items() if k not in merged})
    c.clear()
    c.update(merged)
