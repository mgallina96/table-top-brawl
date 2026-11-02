"""The editor's record area (editor.py, modes "action", "sheet" and "creature"): actions, fighters and creatures.

The record forms (RecordForm: an action's, a sheet's, a creature's) edit the open record field by field (FieldRow,
editor/fields.py); the right column (SidePane) holds the matchup an action's figures are for, the lint and the
figures. Records is the area's logic: the lint, the action's balance figures and the character's strength rating
(in worker threads), New, Copy and Delete of an action, a fighter or a creature. The open record and the selection
are the app's.
"""

from __future__ import annotations

import contextlib
import copy
import json
import os
import re
import threading
from typing import TYPE_CHECKING

from rich.text import Text
from textual.containers import Horizontal, VerticalScroll
from textual.widgets import Collapsible, Label, Select, Static, Tree

from fights.engine import balance as B
from fights.engine import difficulty as DF
from fights.engine import filenames as FN
from fights.engine import rating as RT
from fights.engine import resolve as R
from fights.engine.steps import query as Q
from fights.ui.editor.dialogs import Ask, CondList, NewCreatureScreen, NewFighterScreen
from fights.ui.editor.docs import Owner, Source, _new_file_problem, get_path, numbered, set_path, sorted_actions
from fights.ui.editor.fields import FORMS, SECTIONS, FieldRow
from fights.ui.editor.steps import LIST_TITLES, StepList

if TYPE_CHECKING:
    from pathlib import Path
    from collections.abc import Callable

    from textual.app import ComposeResult

    from fights.editor import EditorApp
    from fights.ui.editor.docs import ScenarioDoc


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


def start_rating_tracker() -> None:
    """Start multiprocessing's resource tracker for the rating's worker processes, on POSIX only.

    The rating's worker processes need multiprocessing's resource tracker on POSIX, and it can't start once the app
    has taken over stderr. Windows has none (ensure_running() fails there on _posixsubprocess).
    """
    if RATING_JOBS > 1 and os.name == "posix":
        from multiprocessing import resource_tracker  # noqa: PLC0415  POSIX only, and only with jobs

        resource_tracker.ensure_running()


class RecordForm(VerticalScroll):
    """A record form: the action's (id `form`), a sheet's (`form-sheet`) or a creature's (`form-creature`).

    Its fields' changes reach the record area through the app's field_changed() (every record form's FieldRow goes
    there).
    """

    def __init__(self, kind: str, *, id: str) -> None:  # noqa: A002  Textual's widget id
        """Set up the form of `kind` (action, sheet or creature)."""
        super().__init__(id=id)
        self.kind = kind

    @property
    def editor(self) -> EditorApp:
        """The editor app: the open record and its form rows."""
        return self.app

    def compose(self) -> ComposeResult:
        """A row per field, by section (an action's first sections open; a character's info line first)."""
        if self.kind == "action":
            for title, fs in SECTIONS:
                with Collapsible(
                    title=title, collapsed=title not in ("Basics", "Roll", "Area"), id=f"sec-{title.lower()}"
                ):
                    for f in fs:
                        row = FieldRow(f)
                        self.editor.rows[f.path] = row
                        yield row
                if title == "Roll":
                    for name, heading in LIST_TITLES.items():
                        with Collapsible(title=heading, collapsed=name not in ("on_hit",)):
                            lst = StepList(name)
                            self.editor.step_lists[name] = lst
                            yield lst
            return
        yield Static(id=f"info-{self.kind}", classes="info")
        for title, fs in FORMS[self.kind]:
            with Collapsible(title=title, collapsed=title == "Reasons"):
                for f in fs:
                    row = FieldRow(f, self.kind)
                    self.editor.char_rows[self.kind][f.path] = row
                    yield row


class SidePane(VerticalScroll):
    """The right column: the matchup an action's figures are for, the lint (#problems) and the figures (#stats)."""

    @property
    def editor(self) -> EditorApp:
        """The editor app: the record area builds the matchup's options."""
        return self.app

    def compose(self) -> ComposeResult:
        """The attacker and defender pickers, the lint, the figures."""
        yield from self._compose_matchup()
        yield Static(id="problems")
        yield Static(id="stats")

    def on_select_changed(self, ev: Select.Changed) -> None:
        """The attacker or the defender changed: the action's figures again."""
        if ev.select.id in ("attacker", "defender"):
            ev.stop()
            self.editor.changed(recompute=True)

    def _compose_matchup(self) -> ComposeResult:
        """The right column's attacker and defender pickers."""
        with Horizontal(classes="matchup"):
            yield Label("attacker", classes="mlabel")
            yield Select(
                self.editor.records.matchup_options(attacker=True),
                value="owner",
                allow_blank=False,
                id="attacker",
                compact=True,
                tooltip="who uses the action in the figures below",
            )
        with Horizontal(classes="matchup"):
            yield Label("defender", classes="mlabel")
            yield Select(
                self.editor.records.matchup_options(attacker=False),
                value="base:5",
                allow_blank=False,
                id="defender",
                compact=True,
                tooltip="who it is used on",
            )


class Records:
    """The record area's logic: the open action's or character's lint, figures, rating, New, Copy and Delete."""

    def __init__(self, editor: EditorApp) -> None:
        """Set up the area for `editor` (the app holds the records and the selection)."""
        self.editor = editor
        self.lock = threading.Lock()  # one simulation at a time (the AI keeps per-suggestion caches in module state)
        self._timer = None  # the debounced figures or rating

    def matchup_options(self, *, attacker: bool) -> list:
        """The attacker / defender lists: the owner, the baselines, then the creatures and fighters.

        The attacker / defender lists: the owner, the every-stat-N baselines, then the creatures and fighters by
        a stable key (`creature:<file>#<id>`, `sheet:<path>`, Owner.key), remembered in `matchup_keys`.
        """
        opts = [("its owner (common: every stat 5)", "owner")] if attacker else []
        opts += [(f"every stat {n}", f"base:{n}") for n in range(2, 10)]
        chars = [o for o in self.editor.owners if o.scope == "creature"] + [
            o for o in self.editor.owners if o.scope == "sheet"
        ]
        self.editor.matchup_keys.update({o.key: o for o in chars})
        opts += [(f"{'creature' if o.scope == 'creature' else 'fighter'}: {o.label}", o.key) for o in chars]
        return opts

    def rebuild_matchups(self) -> None:
        """Rebuild the attacker / defender lists after an add, a rename or a delete.

        The attacker / defender lists name fighters and creatures: rebuild them after an add, a rename or a
        delete. A selection keeps pointing to the same character (its key may change with a creature's id); a
        deleted one falls back to every stat 5.
        """
        old = dict(self.editor.matchup_keys)
        self.editor.matchup_keys = {}
        for wid, attacker in (("#attacker", True), ("#defender", False)):
            sel = self.editor.main.query_one(wid, Select)
            keep = sel.value
            opts = self.matchup_options(attacker=attacker)
            o = old.get(keep)
            if o is not None:
                keep = o.key if o in self.editor.owners else "base:5"
            with sel.prevent(Select.Changed):
                sel.set_options(opts)
                sel.value = keep if keep in {v for _, v in opts} else "base:5"

    def show_matchup(self, *, on: bool) -> None:
        """Show (`on`) or hide the matchup pickers."""
        for m in self.editor.main.query(".matchup"):
            m.display = on

    def refresh_visibility(self) -> None:
        """Show the roll's fields only while the action rolls; the step lists follow the target and the roll."""
        a = self.editor.action or {}
        area = a.get("target") == "area"
        for path, row in self.editor.rows.items():
            root = path.split(".")[0]
            if root in TOGGLE_DEFAULTS and "." in path:
                row.display = root in a
            elif path == "range":  # an area reaches where its area says
                row.display = not area
            elif path == "area.aim_range":
                row.display = area and get_path(a, "area.shape") == "burst"
        for sec in self.editor.main.query("#sec-area"):
            sec.display = area
        bare = a.get("target", "opponent") == "self" and "roll" not in a  # a self action with no roll: only on success
        for name, lst in self.editor.step_lists.items():
            next(w for w in lst.ancestors if isinstance(w, Collapsible)).display = (
                not bare or name == "on_hit" or name in a
            )
            lst.refresh_options()
            lst.refresh_margins()

    def steps_changed(self) -> None:
        """A step list changed (a step added, removed or edited): the action is unsaved, the JSON and lint follow."""
        if self.editor.action is None:
            return
        self.editor.mark_dirty()
        self.editor.show_json()
        self.editor.changed(recompute=True)

    def step_field_changed(self, row: FieldRow) -> None:
        """A field of a step block changed: the step is rewritten from its rows, the list written back."""
        block = row.block
        if not block.ready:
            return
        new = block.collect()
        if new is None or new == block.step:
            return
        block.step.clear()
        block.step.update(new)
        block.retitle()
        block.list.written()

    def action_field_changed(self, row: FieldRow) -> None:
        """An action field changed: write it into the action (unsaved), then lint and figures."""
        a = self.editor.action
        if a is None:
            return
        try:
            new = row.read()
        except ValueError:  # half-typed number
            return
        path = row.f.path
        old = get_path(a, path)
        if row.f.kind == "toggle":
            if not self._toggle_section(a, path, new):
                return
        else:
            if new == row.canon(old):
                return
            set_path(a, path, new)
            if path in ("target", "area.shape"):
                self._area_follows(a, path)
        self.editor.mark_dirty()
        if path in ("id", "category") and self.editor.owner:
            self.editor.tree_pane.fill_owner(self.editor.owner, a)  # re-sort, or move it to its new category
        if path in ("target", "roll", "roll.against", "area.shape"):
            self.refresh_visibility()
        self.editor.show_json()
        self.editor.changed(recompute=True)
        return

    def _area_follows(self, a: dict, path: str) -> None:
        """The target turned to area (or away from it), or the shape changed: what goes with it.

        An area action gets an area (NEW_AREA, or the one stashed), a roll and no range (stashed); leaving area puts
        the range back and stashes the area. A burst gets an aim_range (AIM_RANGE), any other shape loses it.
        """
        stash = self.editor.stash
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
        for p, r in self.editor.rows.items():  # show what changed with it
            if p == "range" or p.startswith(("area.", "roll")):
                r.write(get_path(a, p))

    def _toggle_section(self, a: dict, path: str, new: object) -> bool:
        """A section's toggle: switched on from the stash (or its defaults), off into the stash. False: no change."""
        if bool(new) == (path in a):
            return False
        if new:
            set_path(a, path, self.editor.stash.pop(path, copy.deepcopy(TOGGLE_DEFAULTS[path])))
        else:
            self.editor.stash[path] = a.pop(path)
        for p, r in self.editor.rows.items():  # show the section's values
            if p.startswith(path + "."):
                r.write(get_path(a, p))
        self.refresh_visibility()
        return True

    def char_field_changed(self, row: FieldRow) -> None:
        """A character field changed: write it into the record, then lint and rating."""
        c = self.editor.char
        if c is None or row.form != self.editor.mode:
            return
        try:
            new = row.read()
        except ValueError:
            return
        path = row.f.path
        old = get_path(c, path)
        if new == row.canon(old):
            return
        if path == "stats.END" and self.editor.mode == "sheet" and isinstance(new, int):
            start = c.get("starting_status") or {}
            was = B.derived(c.get("stats", {}))
            if start.get("max_hp") == was["hp"] and start.get("max_stamina") == was["stamina"]:
                now = B.derived(dict(c["stats"], END=new))  # HP and stamina follow END, as the builder made them
                start.update(hp=now["hp"], max_hp=now["hp"], stamina=now["stamina"], max_stamina=now["stamina"])
        if row.f.kind == "holding":  # starting_status.holding is null when empty, never absent
            c.setdefault("starting_status", {})["holding"] = new
        else:
            set_path(c, path, new)
        if path == "name":
            self.editor.owner.label = str(new or "?")
        if path in ("name", "id"):  # the matchup lists name them (by label) and key creatures by id
            self.rebuild_matchups()
        self.editor.mark_dirty()
        self.editor.show_json()
        self.editor.changed(recompute=True)
        if row.f.kind == "pack":
            self.editor.show_help(row)  # the load against the capacity
        return

    def problems(self, o: Owner, a: dict) -> tuple[list, list]:
        """The open action's lint: (errors, warnings)."""
        common = self.editor.common_actions()
        siblings = common if o.scope == "common" else o.actions
        kind = R.creature_type(o.creature if o.creature is not None else o.source.data)
        return B.lint(
            a,
            [s for s in siblings if s is not a],
            common,
            o.scope,
            kind,
            known_tags=self.known_tags(),
            features=self.map_feature_tags(),
        )

    def map_feature_tags(self) -> set | None:
        """Every feature tag of the maps the editor holds, saved or not.

        Every feature tag of the maps the editor holds, saved or not (None without a maps folder: the shipped
        maps then).
        """
        if self.editor.maps_root is None:
            return None
        out = set()
        for d in self.editor.maps:
            legend = d.data.get("legend")
            for e in legend.values() if isinstance(legend, dict) else ():
                tags = e.get("tags") if isinstance(e, dict) else None
                out |= {t for t in tags if isinstance(t, str)} if isinstance(tags, list) else set()
        return out

    def known_tags(self) -> set:
        """Every tag a fighter or creature carries (in memory, unsaved edits included)."""
        out = set()
        for o in self.editor.owners:
            rec = o.record()
            if rec is not None and isinstance(rec.get("tags"), list):
                out |= {t for t in rec["tags"] if isinstance(t, str)}
        return out

    def action_changed(self, *, recompute: bool) -> None:
        """After an action edit: its lint, and with `recompute` its figures (debounced)."""
        if self.editor.action is None:
            return
        errors, warnings = self.problems(self.editor.owner, self.editor.action)
        t = Text()
        for e in errors:
            t.append(f"error: {e}\n", "bold red")
        for w in warnings:
            t.append(f"warning: {w}\n", "yellow")
        if not errors and not warnings:
            t.append("no problems\n", "green")
        self.editor.main.query_one("#problems", Static).update(t)
        if recompute:
            self.editor.gen += 1
            if self._timer is not None:
                self._timer.stop()
            self._timer = self.editor.set_timer(0.3, self.compute_stats)
        return

    def char_problems(self, o: Owner) -> tuple[list, list]:
        """A character's lint: (errors, warnings) of its sheet or creature template."""
        c = o.record()
        if c is None:  # a common file: no character to check
            return [], []
        if o.scope == "sheet":
            names = {x.record().get("name") for x in self.editor.owners if x.scope == "sheet" and x is not o}
            errors, warnings = B.lint_sheet(c, names)
            if c.get("name") != o.orig_name:
                warnings.append(
                    f"renamed: a saved fight (fight.state) knows them as {o.orig_name!r} and won't find their status"
                )
        else:
            ids = {x.creature.get("id") for x in self.editor.owners if x.scope == "creature" and x is not o}
            errors, warnings = B.lint_creature(c, ids)
        bad = [a.get("id") for a in o.actions if self.problems(o, a)[0]]
        if bad:
            errors.append(f"actions with errors: {', '.join(map(str, bad))}")
        return errors, warnings

    def char_changed(self, *, recompute: bool) -> None:
        """After a character edit: its lint, and with `recompute` its strength rating."""
        o = self.editor.owner
        errors, warnings = self.char_problems(o)
        t = Text()
        for e in errors:
            t.append(f"error: {e}\n", "bold red")
        for w in warnings:
            t.append(f"warning: {w}\n", "yellow")
        if not errors and not warnings:
            t.append("no problems\n", "green")
        self.editor.main.query_one("#problems", Static).update(t)
        self.show_info()
        if recompute:
            self.editor.gen += 1
            if self._timer is not None:
                self._timer.stop()
            self._timer = self.editor.set_timer(0.6, self.compute_rating)

    def show_info(self) -> None:
        """The line above the character form: what the stats give."""
        o, c = self.editor.owner, self.editor.char
        stats = c.get("stats") if isinstance(c.get("stats"), dict) else {}
        ok = not B.stats_errors(stats)
        t = Text()
        if ok:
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
            t.append(
                " (formula)" if not c.get("speed") else f" (formula {d['speed']})" if spd != d["speed"] else "", "dim"
            )
            total = sum(stats.values())
            t.append("   stat sum ", "bold").append(f"{total}")
            if o.scope == "sheet" and c.get("tier") in B.TIERS:
                budget = B.TIERS[c["tier"]]
                t.append(f" / {budget} ({c['tier']})", "green" if total == budget else "yellow")
        else:
            t.append("fix the stats to see HP, stamina and initiative", "yellow")
        self.editor.main.query_one(f"#info-{o.scope}", Static).update(t)

    def rating_input(self) -> dict:
        """The character as a fresh sheet for the duels (a creature: one spawned instance)."""
        o, c = self.editor.owner, self.editor.char
        if o.scope == "creature":
            return R.creature_sheet(c, c.get("name") or "Creature")
        return {
            k: copy.deepcopy(v) for k, v in c.items() if k not in ("current_status", "_path", "_id", "reasons", "notes")
        }

    def compute_rating(self) -> None:
        """Rate the open character in a worker (cached; the errors first)."""
        if (
            self.editor.mode not in ("sheet", "creature")
            or self.editor.char is None
            or self.editor.owner is None
            or not self.editor.is_running
            or not self.editor.screen_stack
        ):
            return None
        gen = self.editor.gen
        box = self.editor.main.query_one("#stats", Static)
        if self.char_problems(self.editor.owner)[0]:
            box.update(Text("Strength: fix the errors first.", "yellow"))
            return None
        char = self.rating_input()
        if R.fixed(char):  # nothing to play: the reason at once
            return self.show_rating(gen, RT.rate(char))
        pool = copy.deepcopy(self.editor.common_actions())
        roster = self.roster_sheets() if self.editor.owner.scope == "sheet" else None
        key = json.dumps([char, pool, roster], sort_keys=True, default=str)
        if key in self.editor.rating_cache:
            return self.show_rating(gen, self.editor.rating_cache[key])
        box.update(Text("Strength: fighting the ladder...", "dim"))
        self.editor.run_worker(lambda: self.rating_worker(gen, char, pool, key, roster), thread=True, group="rating")
        return None

    def roster_sheets(self) -> list[dict]:
        """The fighters folder's sheets as the editor holds them (unsaved edits count), those that load."""
        out = []
        for o in self.editor.sheet_owners():
            data = o.source.data
            if isinstance(data, dict) and R.schema.load_error(data) is None:
                out.append(
                    {k: copy.deepcopy(v) for k, v in data.items() if k not in ("current_status", "_path", "_id")}
                )
        return out

    def rating_worker(self, gen: int, char: dict, pool: list[dict], key: str, roster: list[dict] | None) -> None:
        """The worker of compute_rating(): the rating's duels, then a sheet's roster line or a creature's pack figure.

        The level is shown as soon as it is known; everything is dropped when the edit `gen` is stale.
        """

        def progress(partial: dict) -> None:
            with contextlib.suppress(RuntimeError):
                self.editor.call_from_thread(self.show_rating_progress, gen, partial)

        with self.lock:
            if gen != self.editor.gen:
                return
            try:
                r = RT.rate(char, pool, stop=lambda: gen != self.editor.gen, progress=progress, jobs=RATING_JOBS)
                if r is not None and "error" not in r:
                    with contextlib.suppress(RuntimeError):
                        self.editor.call_from_thread(self.show_rating, gen, r)
                    extra = self.rating_extras(gen, r, char, pool, roster)
                    r = None if extra is None else r | extra
            except Exception as ex:  # noqa: BLE001  safety net: an own action the engine can't run
                r = {"error": f"{type(ex).__name__}: {ex}"}
        if r is None:  # superseded by a newer edit
            return
        if "error" not in r:
            self.editor.rating_cache[key] = r
        with contextlib.suppress(RuntimeError):
            self.editor.call_from_thread(self.show_rating, gen, r)

    def rating_extras(self, gen: int, r: dict, char: dict, pool: list[dict], roster: list[dict] | None) -> dict | None:
        """After the level, in the rating's worker: a sheet's roster comparison or a creature's pack figure.

        Progress goes to the panel under the level; None when a newer edit stopped it.
        """

        def stop() -> bool:
            return gen != self.editor.gen or not self.editor.is_running

        def say(text: str) -> None:
            with contextlib.suppress(RuntimeError):
                self.editor.call_from_thread(self.show_rating, gen, r | {"extra_progress": text})

        if roster is not None:
            ro = RT.roster(char, roster, pool, stop=stop, jobs=RATING_JOBS,
                           progress=lambda p: say(f"Roster: dueling... {len(p['members'])} of {p['of']}"))  # fmt: skip
            return None if ro is None else {"roster": ro}
        pk = DF.pack(char, pool, stop=stop, jobs=RATING_JOBS,
                     progress=lambda p: say(f"Pack: groups of 1 to {max(p['groups'])} tried..."))  # fmt: skip
        return None if pk is None else {"pack": pk}

    def show_rating_progress(self, gen: int, partial: dict) -> None:
        """Each finished rung of the rating, while it runs."""
        if gen != self.editor.gen or (box := self.editor.stats_box()) is None:
            return
        done = ", ".join(f"level {k}: {v:.0%}" for k, v in sorted(partial["rungs"].items()))
        box.update(Text(f"Strength: fighting the ladder... {done}", "dim"))

    def show_rating(self, gen: int, r: dict | None) -> None:
        """The rating, unless the edit `gen` is stale."""
        if gen != self.editor.gen or self.editor.owner is None or (box := self.editor.stats_box()) is None:
            return
        self.editor.last_rating = r
        box.update(render_rating(r, self.editor.char, self.editor.owner.scope))

    def fighter_for(self, key: str) -> dict:
        """The sheet a matchup key names: the owner, a baseline, a creature or a fighter."""
        kind, _, rest = key.partition(":")
        if kind == "owner":
            o = self.editor.owner
            try:
                if o.scope == "sheet":
                    return B.fighter(o.source.data)
                if o.scope == "creature":
                    return R.creature_sheet(o.creature, o.label)
            except KeyError, TypeError:
                pass
            return B.baseline(5)
        if kind == "base":
            return B.baseline(int(rest))
        o = self.editor.matchup_keys.get(key)
        if o is None or o not in self.editor.owners:
            return B.baseline(5)
        return B.fighter(o.source.data) if kind == "sheet" else R.creature_sheet(o.creature, o.label)

    def compute_stats(self) -> None:
        """Simulate the open action in the matchup in a worker."""
        if self.editor.action is None or not self.editor.is_running or not self.editor.screen_stack:
            return  # the debounce timer can fire while the app shuts down
        gen = self.editor.gen
        a = copy.deepcopy(self.editor.action)
        akey = self.editor.main.query_one("#attacker", Select).value
        dkey = self.editor.main.query_one("#defender", Select).value
        try:
            att, dfn = self.fighter_for(akey), self.fighter_for(dkey)
        except (KeyError, TypeError, ValueError) as ex:
            self.editor.main.query_one("#stats", Static).update(Text(f"can't build the matchup: {ex}", "red"))
            return
        pool = copy.deepcopy(self.editor.common_actions())
        mkey = (akey, dkey, self.editor.owner.label if akey == "owner" else "")
        self.editor.run_worker(lambda: self.stats_worker(gen, a, att, dfn, pool, mkey=mkey), thread=True, group="stats")

    def stats_worker(self, gen: int, a: dict, att: dict, dfn: dict, pool: list[dict], *, mkey: tuple) -> None:
        """The worker of compute_stats(): the action and its peers simulated, dropped when the edit `gen` is stale."""
        with self.lock:
            if gen != self.editor.gen:
                return
            rep = B.analyze(a, att, dfn)
            grid = B.hit_grid(a)
            same = [
                p
                for p in pool
                if p.get("id") != a.get("id")
                and p.get("category") == a.get("category")
                and p.get("target", "opponent") == a.get("target", "opponent")
            ]
            peer_list = []
            for p in same:
                key = (json.dumps(p, sort_keys=True), mkey)
                if key not in self.editor.peer_cache:
                    self.editor.peer_cache[key] = B.analyze(p, att, dfn, B.PEER_SIMS)
                peer_list.append((p, self.editor.peer_cache[key]))
        with contextlib.suppress(RuntimeError):  # the app closed while simulating
            self.editor.call_from_thread(self.show_stats, gen, a, rep, grid, peer_list)

    def show_stats(self, gen: int, a: dict, rep: dict, grid: list[list[float]] | None, peer_list: list) -> None:
        """The figures, unless the edit `gen` is stale."""
        if gen != self.editor.gen or (box := self.editor.stats_box()) is None:
            return
        self.editor.last_stats = {"report": rep, "grid": grid, "peers": peer_list}
        box.update(render_stats(a, rep, grid, peer_list))

    def scenarios_naming(self, test: Callable[[ScenarioDoc, dict], bool]) -> list[str]:
        """The names of the scenarios the editor holds with a preset or a wave fighter for which `test(doc, entry)`."""
        out = []
        for doc in self.editor.scenarios:
            waves = doc.data.get("waves") if isinstance(doc.data.get("waves"), list) else []
            entries = doc.entries("fighters") + [
                f for w in waves if isinstance(w, dict) for f in (w.get("fighters") or []) if isinstance(f, dict)
            ]
            if any(test(doc, e) for e in entries):
                out.append(doc.name)
        return out

    def open_owner(self, o: Owner) -> None:
        """A new character: open it and put the tree's cursor on it."""
        self.rebuild_matchups()
        self.editor.show_dirty()
        self.editor.select_char(o)
        tree = self.editor.main.query_one(Tree)
        tree.call_after_refresh(lambda: tree.move_cursor(o.nodes.get("owner")))

    def check_new_fighter(self, v: dict) -> str | None:
        """Why a new fighter's name won't do, or None."""
        name = v["name"]
        if not name:
            return "A fighter needs a name."
        if taken := next(
            (o for o in self.editor.sheet_owners() if str(o.source.data.get("name", "")).lower() == name.lower()), None
        ):
            return f"{taken.label} already has that name."
        if self.editor.fighters_root is None:
            return "No fighters folder (--fighters)."
        return None

    def new_fighter(self) -> None:
        """New fighter: ask its name, tier and style, then add its sheet."""

        def done(v: dict | None) -> None:
            if v:
                path = self.editor.folders.new_path("fighter")  # in the folder highlighted
                self.add_sheet(new_sheet_data(v["name"], v["tier"], v["style"]), path)

        self.editor.push_screen(
            NewFighterScreen(
                self.check_new_fighter,
                [
                    Ask("name", placeholder="their name (Dock Worker)"),
                    Ask("tier", "select", "tier", "fit", [(f"{t} ({n})", t) for t, n in B.TIERS.items()]),
                    Ask("style", "select", "style", "brawler", [(s, s) for s in B.STYLES]),
                ],
            ),
            done,
        )

    def add_sheet(self, data: dict, path: Path, like: Source | None = None) -> None:
        """A new fighter in the tree, unsaved (its file is written on ctrl+s), and open it."""
        rel = path.relative_to(self.editor.fighters_root).as_posix()
        src = Source("sheet", path, data, dirty=True, trailing=True, rel=rel)
        if like is not None:
            src.indent, src.newline, src.trailing = like.indent, like.newline, like.trailing
        o = Owner(src, data.setdefault("actions", []), "sheet", str(data.get("name") or path.stem), new=True)
        o.orig_name = o.label
        self.editor.owners.append(o)
        self.editor.tree_pane.add_owner_node(o)
        self.editor.folders.parent_node("fighter", o).expand()
        self.editor.groups["sheet"].expand()
        self.open_owner(o)

    def copy_fighter(self) -> None:
        """The open fighter as "<name> copy" in its own file.

        The open fighter as "<name> copy" (numbered when taken) in its own file: the same stats and actions, a
        fresh status (no current_status).
        """
        src = self.editor.owner if self.editor.mode == "sheet" else None
        if src is None:
            return self.editor.notify("Open a fighter to copy it", severity="warning")
        names = {str(o.source.data.get("name", "")).lower() for o in self.editor.sheet_owners()}
        base = f"{src.source.data.get('name') or src.label} copy"
        name = numbered(base, lambda n: n.lower() in names, " ")
        data = {k: copy.deepcopy(v) for k, v in src.source.data.items() if k not in ("current_status", "_path", "_id")}
        data["name"] = name
        self.add_sheet(data, FN.new_path(src.source.path.parent), like=src.source)  # next to the original
        return None

    def delete_fighter(self) -> None:
        """Delete the open fighter, once confirmed (the scenarios naming it are listed)."""
        o = self.editor.owner if self.editor.mode == "sheet" else None
        if o is None:
            return self.editor.notify("Open a fighter to delete it", severity="warning")
        key = o.source.path.resolve()
        users = self.scenarios_naming(
            lambda doc, e: (
                (p := self.editor.scenario_form.preset_owner(doc, e.get("sheet"))) is not None
                and p.source.path.resolve() == key
            )
        )
        self.editor.confirm_delete(
            f"Delete {o.label} ({o.source.rel})?" + self.editor.used_by(users, "this sheet"), lambda: self.drop_owner(o)
        )
        return None

    def drop_owner(self, o: Owner) -> None:
        """Delete a fighter or a creature: out of the tree and every list.

        Delete a fighter or a creature: out of the tree and every list; a creature's entry leaves its file's list
        (the file is rewritten on ctrl+s, kept when it is emptied), a sheet's file is removed on ctrl+s.
        """
        if o not in self.editor.owners:
            return
        self.editor.owners.remove(o)
        o.deleted = True
        self.editor.trash.append(o)
        if o.scope == "creature":
            lst = o.source.data.get("creatures")
            if isinstance(lst, list):
                lst[:] = [t for t in lst if t is not o.creature]
            o.source.dirty = True
        if (node := o.nodes.get("owner")) is not None:
            node.remove()
        if self.editor.owner is o:
            self.editor.clear_panel()
        self.rebuild_matchups()
        self.editor.show_dirty()
        if self.editor.mode == "scenario":
            self.editor.scenario_form.scenario_changed(now=True)

    def creature_file_options(self) -> list:
        """The creatures folder's files (relative), the ones the editor holds first."""
        rels = {s.rel: s for s in self.creature_sources()}
        return [(rel, rel) for rel in rels]

    def creature_sources(self) -> list[Source]:
        """Every creatures file, the editor's first, then the folder's other files.

        Every creatures file: the ones holding a template the editor knows, deleted ones and new ones, then the
        folder's other files (read when New first needs them).
        """
        out = {o.source.path.resolve(): o.source for o in self.editor.owners if o.scope == "creature"}
        for r in self.editor.trash:
            if isinstance(r, Owner) and r.scope == "creature":
                out.setdefault(r.source.path.resolve(), r.source)
        for s in self.editor.extra_creature_sources:
            out.setdefault(s.path.resolve(), s)
        root = self.editor.creatures_root
        if root.exists():
            for f in R.data_files(root):
                if f.resolve() not in out:
                    try:
                        s = Source.read("creatures", f, f.relative_to(root).as_posix() if root.is_dir() else f.name)
                    except OSError, ValueError:
                        continue
                    if isinstance(s.data, dict) and isinstance(s.data.get("creatures"), list):
                        self.editor.extra_creature_sources.append(s)
                        out[f.resolve()] = s
        return sorted(out.values(), key=lambda s: s.rel)

    def creature_ids(self) -> set:
        """The ids of every creature template the editor holds."""
        return {str(o.creature.get("id")) for o in self.editor.creature_owners()}

    def check_new_creature(self, v: dict) -> str | None:
        """Why a new creature's id, name or file won't do, or None."""
        cid = v["id"]
        if not cid or not re.fullmatch(r"[a-z0-9_]+", cid):
            return "The id must be snake_case: lower-case letters, digits and _ (rat_king)."
        if cid in self.creature_ids():
            return f"Another creature has the id {cid!r}."
        if not v["name"]:
            return "A creature needs a name (what each spawned one is called)."
        return _new_file_problem(v, self.editor.creatures_root, self.creature_sources, "vermin")

    def new_creature(self) -> None:
        """New creature: ask its id, name, type and file, then add it."""
        if not self.editor.creatures_root.is_dir():
            return self.editor.notify("No creatures folder (--creatures)", severity="error")
        opts = self.creature_file_options()
        here = (
            self.editor.new_file
            if isinstance(self.editor.new_file, Source) and self.editor.new_file.kind == "creatures"
            else (
                self.editor.owner.source
                if self.editor.owner is not None and self.editor.owner.scope == "creature"
                else None
            )
        )
        default = here.rel if here is not None else (opts[0][1] if opts else None)

        def done(v: dict | None) -> None:
            if not v:
                return
            tpl = {
                "id": v["id"],
                "name": v["name"],
                "creature_type": v["creature_type"],
                "stats": dict.fromkeys(R.STATS, 5),
                "actions": [],
            }
            if v.get("new_file"):
                rel = v["new_file"] if v["new_file"].endswith(".json") else f"{v['new_file']}.json"
                src = Source("creatures", self.editor.creatures_root / rel, {"creatures": []}, trailing=True, rel=rel)
                self.editor.extra_creature_sources.append(src)
            else:
                src = next(s for s in self.creature_sources() if s.rel == v["file"])
            self.add_creature(tpl, src)

        self.editor.push_screen(
            NewCreatureScreen(
                self.check_new_creature,
                [
                    Ask("id", placeholder="snake_case id (rat_king)"),
                    Ask("name", placeholder="what each spawned one is called (Rat king)"),
                    Ask("creature_type", "select", "creature type", "humanoid", [(t, t) for t in R.CREATURE_TYPES]),
                    Ask("file", "select", "file", default, opts),
                    Ask("new_file", label="or a new file", placeholder="a new file of the folder (vermin.json)"),
                ],
            ),
            done,
        )
        return None

    def add_creature(self, tpl: dict, src: Source, after: Owner | None = None) -> None:
        """A creature template added to its file's list (after `after`'s, else at the end), unsaved, and open it."""
        lst = src.data.setdefault("creatures", [])
        if after is not None and after.creature in lst:
            lst.insert(next(i for i, t in enumerate(lst) if t is after.creature) + 1, tpl)
        else:
            lst.append(tpl)
        src.dirty = True
        o = Owner(src, tpl.setdefault("actions", []), "creature", str(tpl.get("name") or tpl.get("id")), tpl, new=True)
        o.orig_name = o.label
        same = [x for x in self.editor.owners if x.scope == "creature" and x.source is src]
        ref = after if after is not None else (same[-1] if same else None)
        if ref is None:
            ref = next((x for x in reversed(self.editor.owners) if x.scope in ("common", "creature")), None)
        self.editor.owners.insert(self.editor.owners.index(ref) + 1 if ref is not None else 0, o)
        self.editor.tree_pane.add_owner_node(o, after=after if after is not None else (same[-1] if same else None))
        self.editor.groups["creature"].expand()
        self.open_owner(o)

    def copy_creature(self) -> None:
        """The open creature as `<id>_copy` (numbered when taken), right after it in the same file."""
        src = self.editor.owner if self.editor.mode == "creature" else None
        if src is None:
            return self.editor.notify("Open a creature to copy it", severity="warning")
        ids = self.creature_ids()
        tpl = copy.deepcopy(src.creature)
        tpl["id"] = numbered(f"{src.creature.get('id')}_copy", lambda i: i in ids, "_")
        tpl["name"] = f"{src.creature.get('name') or tpl['id']} copy"
        self.add_creature(tpl, src.source, after=src)
        return None

    def delete_creature(self) -> None:
        """Delete the open creature, once confirmed (the scenarios naming it are listed)."""
        o = self.editor.owner if self.editor.mode == "creature" else None
        if o is None:
            return self.editor.notify("Open a creature to delete it", severity="warning")
        cid = o.creature.get("id")
        users = self.scenarios_naming(lambda _doc, e: e.get("creature") == cid)
        self.editor.confirm_delete(
            f"Delete the creature {cid!r} ({o.label}) from {o.source.rel}?"
            + self.editor.used_by(users, "this creature"),
            lambda: self.drop_owner(o),
        )
        return None

    def unique_id(self, o: Owner, base: str) -> str:
        """`base`, or `base_2`, `base_3`... the first id the owner's actions (or the common ones) don't use."""
        taken = {a.get("id") for a in (self.editor.common_actions() if o.scope == "common" else o.actions)}
        if base not in taken:
            return base
        n = 2
        while f"{base}_{n}" in taken:
            n += 1
        return f"{base}_{n}"

    def insert(self, o: Owner, a: dict) -> None:
        """Add action `a` to `o`, in the tree, unsaved, and open it."""
        o.actions.append(a)
        self.editor.tree_pane.fill_owner(o, a)
        self.editor.mark_dirty(o)
        self.editor.select(o, a)

    def new_action(self) -> None:
        """A new action for the highlighted owner (in the highlighted category)."""
        o = self.editor.new_owner or self.editor.owner
        if o is None:
            return self.editor.notify("Highlight a file, creature or fighter first", severity="warning")
        a = copy.deepcopy(NEW_ACTION)
        a["id"] = self.unique_id(o, a["id"])
        if self.editor.new_category:  # New from a category node (or next to an action): same category
            a["category"] = self.editor.new_category
        if o.scope == "creature" and R.creature_type(o.creature) == "beast":
            a.update(name="new move", roll={"attack": "AGI", "defense": "AGI"})
            a["on_hit"][0]["stat"] = "STR"
        self.insert(o, a)
        return None

    def delete_action(self) -> None:
        """Delete the open action, once confirmed."""
        if self.editor.action is None:
            return
        o, a = self.editor.owner, self.editor.action

        def done() -> None:
            o.actions[:] = [x for x in o.actions if x is not a]
            self.editor.mark_dirty(o)
            self.editor.action = None
            nxt = sorted_actions(o.actions)[0] if o.actions else None
            self.editor.tree_pane.fill_owner(o, nxt)
            if nxt is not None:
                self.editor.select(o, nxt)
            else:
                self.editor.main.query_one("#stats", Static).update("")
                self.editor.main.query_one("#problems", Static).update("")

        self.editor.confirm_delete(f"Delete {a.get('id')!r} from {o.label}?", done)

    def apply_action_json(self) -> None:
        """Apply the JSON tab to the open action."""
        if self.editor.action is None:
            return
        if (new := self.editor.json_object("an action")) is None:
            return
        a = self.editor.action
        a.clear()
        a.update(new)
        self.editor.mark_dirty()
        self.editor.tree_pane.fill_owner(self.editor.owner, a)
        self.editor.select(self.editor.owner, a)
        self.editor.notify("JSON applied")
        return

    def apply_char_json(self) -> None:
        """Apply the JSON tab to the open character (its actions and status kept)."""
        if (new := self.editor.json_object("a character")) is None:
            return
        c = self.editor.char
        keep = {k: c[k] for k in ("actions", "current_status", "_path", "_id") if k in c}  # not shown, not replaced
        merged = {k: keep[k] if k in keep else new[k] for k in c if k in keep or k in new}
        merged.update({k: v for k, v in new.items() if k not in merged})
        c.clear()
        c.update(merged)
        self.editor.owner.label = str(c.get("name") or "?")
        self.editor.mark_dirty()
        self.editor.select_char(self.editor.owner)
        self.editor.notify("JSON applied")
