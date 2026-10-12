#!/usr/bin/env python3
"""Interactive turn loop (Textual) on top of resolve.py.

    uv run python fight.py fighters/a.json fighters/b.json [--env wall,blinding] [--seed N] [--reset]

Rolls initiative, then cycles through the fighters in order. Each turn: pick a target and an
action (details shown while you browse), then Act (saves, next turn) or Dry run (shows the
outcome, changes nothing). Ends when one or fewer fighters have HP left. Quit with ctrl+c.
"""

from __future__ import annotations

import argparse
import copy
import json
import random
import re
import sys

from rich.text import Text
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import (
    Button,
    DataTable,
    Footer,
    Header,
    Input,
    OptionList,
    RichLog,
    Static,
)
from textual.widgets.option_list import Option

import resolve as R

SELF = "__self__"
OBJECT_TAGS = "light, heavy, swingable, throwable, breakable, sharp, ranged"
OBJECT_HELP = f"name: tags ({OBJECT_TAGS}), STR>=5, TEC>=4, dmg=1d8, stat=STR|TEC, clinch-5, bleeds"


def obj_label(o: dict) -> str:
    bits = [o["name"], f"[{', '.join(o.get('tags', []))}]"]
    if o.get("requires"):
        bits.append(" ".join(f"{k}{v}" for k, v in o["requires"].items()))
    if o.get("damage"):
        bits.append(o["damage"])
    if o.get("range_mod"):
        bits.append(" ".join(f"{k}{v:+d}" for k, v in o["range_mod"].items()))
    if o.get("bleeds"):
        bits.append("bleeds")
    return " ".join(bits)


def standing(c: dict) -> bool:
    """Can act: HP above 0 and awake. Down (HP <= 0) and unconscious characters are skipped; dead ones are
    out for good."""
    return R.can_act(c)


def out_label(c: dict) -> str:
    if R.dead(c):
        return " (dead)"
    if standing(c):
        return ""
    return " (unconscious)" if R.st(c)["hp"] > 0 else " (down)"


def is_self(a: dict) -> bool:
    return a.get("target", "opponent") == "self"


def obj_details(o: dict) -> str:
    lines = [o["name"], "tags: " + (", ".join(o.get("tags", [])) or "-")]
    if o.get("requires"):
        lines.append(
            "needs: " + ", ".join(f"{k} {v}" for k, v in o["requires"].items())
        )
    dmg = o.get("damage") or R.held_dice(o) + " (from requirements/tags)"
    lines.append(
        f"damage: {dmg}"
        + (f" + {o['damage_stat']} bonus" if o.get("damage_stat") else "")
    )
    if o.get("bleeds") or "sharp" in o.get("tags", []):
        lines.append("wounds cause bleeding")
    if o.get("range_mod"):
        lines.append(
            "to hit by distance: "
            + ", ".join(f"{k} {v:+d}" for k, v in o["range_mod"].items())
        )
    return "\n".join(lines)


class SpawnScreen(ModalScreen):
    """Pick a common object and drop an instance of it on the ground (the shared pool)."""

    BINDINGS = [Binding("escape", "dismiss", "Close")]
    CSS = """
    SpawnScreen { align: center middle; }
    #spawnbox { width: 90%; height: 80%; max-width: 110; border: round $primary; background: $surface; padding: 0 1; }
    #spawnrow { height: 1fr; }
    #spawnlist { width: 1fr; }
    #spawninfo { width: 1fr; padding: 0 1; }
    #spawnmsg { height: 1; }
    """

    def compose(self) -> ComposeResult:
        with Vertical(id="spawnbox"):
            yield Static("Add an object to the ground: Enter adds one, Esc closes")
            with Horizontal(id="spawnrow"):
                yield OptionList(
                    *[
                        Option(obj_label(o), id=f"c{i}")
                        for i, o in enumerate(R.common_objects())
                    ],
                    id="spawnlist",
                )
                yield Static(id="spawninfo")
            yield Static(id="spawnmsg")

    def on_mount(self) -> None:
        self.query_one("#spawnlist", OptionList).focus()
        self.query_one("#spawnlist", OptionList).highlighted = 0

    def on_option_list_option_highlighted(
        self, ev: OptionList.OptionHighlighted
    ) -> None:
        if ev.option is not None:
            self.query_one("#spawninfo", Static).update(
                obj_details(R.common_objects()[int(ev.option.id[1:])])
            )

    def on_option_list_option_selected(self, ev: OptionList.OptionSelected) -> None:
        tpl = R.common_objects()[int(ev.option.id[1:])]
        n = self.app.spawn(tpl)
        self.query_one("#spawnmsg", Static).update(
            f"Added {tpl['name']} ({n} on the ground)"
        )


class FightApp(App):
    CSS = """
    #status { height: auto; max-height: 10; }
    #panes { height: 1fr; }
    #targets { width: 24; border: round $primary; }
    #actions { width: 1fr; border: round $primary; }
    #pool { width: 28; border: round $primary; }
    #detailbox { width: 1fr; border: round $secondary; padding: 0 1; }
    OptionList:focus { border: round $warning; }
    #controls { height: 3; }
    #env { width: 22; }
    #object { width: 1fr; }
    #selection { height: 1; padding: 0 1; background: $boost; }
    Button { margin-right: 1; min-width: 14; }
    #log { height: 16; border: round $secondary; }
    """
    BINDINGS = [
        Binding("ctrl+c", "quit", "Quit", priority=True),
        Binding("t", "focus_pane('targets')", "Targets"),
        Binding("a", "focus_pane('actions')", "Actions"),
        Binding("e", "focus_pane('env')", "Env/Object"),
        Binding("o", "focus_pane('pool')", "Ground objects"),
        Binding("x", "act", "Act"),
        Binding("d", "dry_run", "Dry run"),
        Binding("r", "cycle_range", "Range"),
        Binding("n", "spawn_object", "Add object"),
    ]

    def __init__(self, chars: list[dict], env: str, seed: int | None):
        super().__init__()
        self.chars = chars
        self.rng = random.Random(seed)
        self.env_text = env
        self.order: list[str] = []
        self.turn = 0
        self.over = False
        self.target_name: str | None = None
        self.action_id: str | None = None
        self.last_action: dict[str, str] = {}  # per-fighter last selected action id
        self._building = False
        self.obj_error: str | None = None

    # ------------------------------------------------------------------ layout
    def compose(self) -> ComposeResult:
        yield Header()
        status = DataTable(id="status", cursor_type="none")
        status.can_focus = False
        yield status
        with Horizontal(id="panes"):
            yield OptionList(id="targets")
            yield OptionList(id="actions")
            yield OptionList(id="pool")
            with VerticalScroll(id="detailbox"):
                yield Static(id="detail")
        yield Static(id="selection")
        with Horizontal(id="controls"):
            yield Input(
                self.env_text, placeholder="scene tags: wall,blinding", id="env"
            )
            yield Input(placeholder=f"new object, {OBJECT_HELP}", id="object")
            yield Button("Act (x)", id="act", variant="success")
            yield Button("Dry run (d)", id="dry", variant="primary")
        log = RichLog(id="log", wrap=True, markup=False)
        log.can_focus = False
        yield log
        yield Footer()

    def on_mount(self) -> None:
        self.title = "Brawl"
        t = self.query_one("#status", DataTable)
        t.add_columns(
            "", "Name", "HP", "Stamina", "Conditions", "Holding", "Range to actor"
        )
        self.log_line("Rolling initiative...")
        rows = []
        for c in self.chars:
            die = self.rng.randint(1, 10)
            bonus = R.initiative_of(c)
            rows.append((die + bonus, bonus, self.rng.random(), c["name"], die))
        rows.sort(reverse=True)
        self.order = [r[3] for r in rows]
        for total, bonus, _, name, die in rows:
            self.log_line(f"  {name}: d10={die} + {bonus} = {total}")
        self.log_line("Order: " + " > ".join(self.order))
        self.begin_turn()

    # ------------------------------------------------------------------ helpers
    def by_name(self, name: str) -> dict:
        return next(c for c in self.chars if c["name"] == name)

    @property
    def actor(self) -> dict:
        return self.by_name(self.order[self.turn])

    @property
    def env(self) -> set:
        return set(
            filter(
                None,
                (s.strip() for s in self.query_one("#env", Input).value.split(",")),
            )
        )

    def opponents(self) -> list[dict]:
        return [c for c in self.chars if c is not self.actor]

    def selected_target(self) -> dict | None:
        if self.target_name in (None, SELF):
            return None
        return self.by_name(self.target_name)

    def selected_action(self) -> dict | None:
        if not self.action_id:
            return None
        return next(
            (a for a in R.all_actions(self.actor) if a["id"] == self.action_id), None
        )

    def log_line(self, text: str, style: str = "") -> None:
        self.query_one("#log", RichLog).write(Text(text, style=style))

    def chosen_object(self) -> dict | None:
        """Object for a pick-up action: the highlighted pool entry (the same dict, so resolve() takes it off the
        ground), or a new object typed in the field."""
        a = self.selected_action()
        if not a or not a.get("picks_up"):
            return None
        ol = self.query_one("#pool", OptionList)
        if ol.highlighted is not None:
            oid = ol.get_option_at_index(ol.highlighted).id
            if oid != "new":
                return R.POOL[int(oid[1:])]
        return self.parse_object()

    def rebuild_pool(self) -> None:
        ol = self.query_one("#pool", OptionList)
        a = self.selected_action()
        keep = ol.highlighted or 0
        self._building = True
        ol.clear_options()
        ol.add_options(
            [Option("new object (field e)", id="new")]
            + [
                Option(
                    Text(
                        obj_label(o), style="dim" if R.obj_unmet(self.actor, o) else ""
                    ),
                    id=f"p{i}",
                )
                for i, o in enumerate(R.POOL)
            ]
        )
        ol.border_title = "On the ground (o)"
        ol.highlighted = min(keep, len(R.POOL)) if keep else (1 if R.POOL else 0)
        ol.display = bool(a and a.get("picks_up"))
        self._building = False
        self.sub_title = "On the ground: " + (
            ", ".join(o["name"] for o in R.POOL) or "nothing"
        )

    def parse_object(self) -> dict | None:
        raw = self.query_one("#object", Input).value.strip()
        if not raw:
            return None
        name, _, rest = raw.partition(":")
        obj: dict = {"name": name.strip(), "tags": []}
        for tok in (t.strip() for t in rest.split(",") if t.strip()):
            low = tok.lower().replace(" ", "")
            if low == "bleeds":
                obj["bleeds"] = True
            elif low.startswith("dmg="):
                obj["damage"] = low[4:]
            elif low.startswith("stat="):
                obj["damage_stat"] = tok.split("=", 1)[1].strip().upper()
            elif m := re.fullmatch(r"(apart|striking|clinch)([+-]\d+)", low):
                obj.setdefault("range_mod", {})[m[1]] = int(m[2])
            elif m := re.fullmatch(r"([a-z]{3})>=?(\d+)", low):
                obj.setdefault("requires", {})[m[1].upper()] = int(m[2])
            else:
                obj["tags"].append(tok)
        self.obj_error = R.check_object(obj)
        return obj

    def check(self, a: dict, real: bool) -> str | None:
        """Legality reason (None = ok) for action `a` against the current selection."""
        self.obj_error = None
        obj = self.chosen_object() if real else {"name": "object", "tags": []}
        if a.get("picks_up") and real and self.obj_error:
            return f"new object: {self.obj_error}"
        if a.get("picks_up") and real and not obj:
            return "needs an object: pick one from the ground (o) or fill the new-object field (e)"
        t = None if is_self(a) else self.selected_target()
        if not is_self(a) and t is None:
            return "needs a defender: select a target"
        return R.why_not(a, self.actor, t, self.env, obj, self.chars)

    # ------------------------------------------------------------------ turn flow
    def begin_turn(self) -> None:
        if len(self.alive_chars()) <= 1 or self.nobody_left_to_act():
            return self.finish()
        while not standing(self.actor):
            c = self.actor
            if not R.dead(
                c
            ):  # down or out cold: skips the turn, but bleeding and condition timers still run
                ev = R.upkeep(c, self.rng)
                R.save(c)
                self.cleanup()
                why = "unconscious" if R.st(c)["hp"] > 0 else "down"
                self.log_line(f"--- {c['name']} is {why} and skips the turn ---", "dim")
                for f in ev["flags"]:
                    self.log_line(f"   ! {f}", "red")
                if len(self.alive_chars()) <= 1:
                    return self.finish()
            self.turn = (self.turn + 1) % len(self.order)
        self.log_line(f"--- {self.actor['name']}'s turn ---", "bold")
        opp = self.opponents()
        names = [c["name"] for c in opp]
        if self.target_name not in names:
            pick = (
                [c for c in opp if standing(c)]
                or [c for c in opp if not R.dead(c)]
                or opp
            )
            self.target_name = pick[0]["name"] if pick else None
        self.rebuild_targets()
        # restore this fighter's own last pick; if it's gone or blocked now, rebuild_actions falls back to the top
        self.action_id = None
        last = self.last_action.get(self.actor["name"])
        a = next((a for a in R.all_actions(self.actor) if a["id"] == last), None)
        if a and self.check(a, real=False) is None:
            self.action_id = last
        self.rebuild_actions()
        self.refresh_status()
        self.query_one("#actions", OptionList).focus()

    def cleanup(self) -> None:
        """The dead let go of everyone (range -> apart, pins released) so nobody stays stuck with a corpse, and
        anyone who can't act any more (down, unconscious) stops holding down whoever they were pinning."""
        for name, note in R.cleanup(self.chars):
            self.log_line(note, "dim")
            R.save(self.by_name(name))
        for c in self.chars:
            if R.dead(c):
                R.save(c)

    def nobody_left_to_act(self) -> bool:
        """Nobody can act now and nobody will wake up (unconscious fighters still count: they come round)."""
        return not any(R.st(c)["hp"] > 0 for c in self.chars)

    def alive_chars(self) -> list[dict]:
        """Everyone not dead (the fight ends when one or fewer remain)."""
        return [c for c in self.chars if not R.dead(c)]

    def finish(self) -> None:
        self.over = True
        left = self.alive_chars()
        if len(left) == 1:
            msg = f"Fight over: {left[0]['name']} is the last one alive."
        elif left:
            msg = "Nobody is left standing (everyone alive is down). Fight stopped."
        else:
            msg = "Fight over: everybody is dead."
        self.log_line(msg, "bold green")
        self.notify(msg, timeout=10)
        self.query_one("#act", Button).disabled = True
        self.query_one("#dry", Button).disabled = True
        self.refresh_status()

    def refresh_status(self) -> None:
        t = self.query_one("#status", DataTable)
        t.clear()
        actor = self.actor if not self.over else None
        for name in self.order:
            c = self.by_name(name)
            b = R.band(c)
            rng = "-" if c is actor or actor is None else R.get_range(actor, c)
            mark = "▶" if c is actor else ""
            cond = ", ".join(
                f"bleeding x{len(R.bleeds(c))} ({','.join(map(str, R.bleeds(c)))})"
                if k == "bleeding"
                else f"{k}({v})"
                if v
                else k
                for k, v in R.st(c)["conditions"].items()
                if k != "wounded"
            )
            if b["knockdowns"]:
                cond += (", " if cond else "") + f"wounded x{b['knockdowns']}"
            style = (
                "dim strike"
                if b["dead"]
                else "dim"
                if not standing(c)
                else "bold"
                if c is actor
                else ""
            )
            t.add_row(
                mark,
                Text(c["name"], style=style),
                f"{b['hp']}/{b['max_hp']} {b['hp_band']}",
                f"{b['stamina']}/{b['max_stamina']} {b['stamina_band']}",
                cond or "-",
                b["holding"] or "-",
                rng,
            )
        self.update_selection()

    def update_selection(self) -> None:
        a = self.selected_action()
        tgt = "self" if self.target_name == SELF else (self.target_name or "-")
        self.query_one("#selection", Static).update(
            f"Turn: {self.actor['name']}   Target: {tgt}   Action: {a['name'] if a else '-'}"
        )

    # ------------------------------------------------------------------ lists
    def rebuild_targets(self) -> None:
        ol = self.query_one("#targets", OptionList)
        self._building = True
        ol.clear_options()
        opts = []
        for c in self.opponents():
            label = c["name"] + out_label(c)
            opts.append(
                Option(Text(label, style="" if standing(c) else "dim"), id=c["name"])
            )
        opts.append(Option("self / no target", id=SELF))
        ol.add_options(opts)
        ol.border_title = "Target (t)"
        if self.target_name:
            ol.highlighted = ol.get_option_index(self.target_name)
        self._building = False

    def rebuild_actions(self) -> None:
        ol = self.query_one("#actions", OptionList)
        self._building = True
        ol.clear_options()
        checked = [(a, self.check(a, real=False)) for a in R.all_actions(self.actor)]
        # usable first, then by category, then by name
        checked.sort(
            key=lambda x: (
                x[1] is not None,
                x[0].get("category", ""),
                x[0]["name"].lower(),
            )
        )
        # category sits in its own left column on the first action of each group
        cats = [a.get("category") or "other" for a, _ in checked]
        cwidth = max((len(c) for c in cats), default=0) + 2
        opts = []
        group = None
        for (a, blocked), cat in zip(checked, cats):
            key = (blocked is not None, cat)
            label = Text(no_wrap=True)
            if key != group:
                group = key
                label.append(
                    f" {cat} ".ljust(cwidth),
                    style="bold white on #7a2e2e" if key[0] else "bold white on #2e6b3a",
                )
            else:
                label.append(" " * cwidth)
            tag = "" if not a.get("cost") else f" [{a['cost']}]"
            label.append(
                f" {'✗ ' if blocked else '  '}{a['name']}{tag}",
                style="italic #b86a6a" if blocked else "",
            )
            if a["source"] == "character":
                label.append("  ★", style="yellow")
            opts.append(Option(label, id=a["id"]))
        ol.add_options(opts)
        ol.border_title = "Action (a)  [cost]  ★ = personal  ✗ red = blocked"
        ids = [o.id for o in opts if o.id is not None]
        if self.action_id not in ids:
            self.action_id = ids[0] if ids else None
        if self.action_id:
            ol.highlighted = ol.get_option_index(self.action_id)
        self._building = False
        self.update_detail()
        self.rebuild_pool()

    def on_option_list_option_highlighted(
        self, ev: OptionList.OptionHighlighted
    ) -> None:
        if self._building or ev.option is None:
            return
        if ev.option_list.id == "targets":
            self.target_name = ev.option.id
            self.rebuild_actions()  # legality depends on the target
        elif ev.option_list.id == "actions":
            self.action_id = ev.option.id
            self.last_action[self.actor["name"]] = ev.option.id
            self.update_detail()
            self.rebuild_pool()
        self.update_selection()

    def on_option_list_option_selected(self, ev: OptionList.OptionSelected) -> None:
        # Enter: confirm and move on to the next pane
        if ev.option_list.id == "targets":
            self.query_one("#actions", OptionList).focus()
        elif ev.option_list.id == "actions":
            nxt = "#pool" if self.query_one("#pool").display else "#act"
            self.query_one(nxt).focus()
        elif ev.option_list.id == "pool":
            self.query_one("#act", Button).focus()

    def on_input_changed(self, ev: Input.Changed) -> None:
        if ev.input.id == "env" and self.is_mounted and not self.over:
            self.rebuild_actions()

    # ------------------------------------------------------------------ detail
    def update_detail(self) -> None:
        a = self.selected_action()
        d = self.query_one("#detail", Static)
        self.query_one("#detailbox").border_title = "Details"
        if not a:
            return d.update("")
        actor, t = self.actor, self.selected_target()
        out = Text()
        out.append(f"{a['name']}  ({a['id']})\n", "bold")
        out.append(
            f"{a['category']} · cost {a.get('cost', 0)} · {'personal' if a['source'] == 'character' else 'common'}\n"
        )
        if a.get("description"):
            out.append(a["description"] + "\n", "italic")
        out.append("\n")
        reason = self.check(a, real=False)
        out.append(
            "Usable now\n" if not reason else f"Blocked: {reason}\n",
            "green" if not reason else "red",
        )
        out.append("\n")
        if is_self(a):
            out.append("Target: self\n")
        else:
            out.append("Range: " + " / ".join(a.get("range", R.RANGES)) + "\n")
        if a.get("auto"):
            out.append("Always succeeds\n")
        elif a.get("attack"):
            am = R.mods(actor)[0]
            out.append(
                f"Attack: {a['attack']} {R.stat(actor, a['attack'])}"
                f" {a.get('to_hit', 0):+d} to-hit {am:+d} conditions\n"
            )
            if t:
                out.append(
                    f"Defense: {a['defense']} {R.stat(t, a['defense'])} {R.mods(t)[1]:+d} conditions\n"
                )
            else:
                out.append(f"Defense: {a['defense']}\n")
            out.append("Hit if attack d10 beats defense d10; crit by 5+\n")
        if a.get("damage"):
            ds = (
                f" + (({a['damage_stat']}-4)//2 = {(actor['stats'][a['damage_stat']] - 4) // 2:+d})"
                if a.get("damage_stat")
                else ""
            )
            out.append(f"Damage: {a['damage']}{ds} (+2 on crit)\n")
        if a.get("held_damage"):
            held = R.st(actor).get("holding")
            if held:
                thrown = a.get("held_after") == "drop"
                ds = held.get("damage_stat") or a.get("damage_stat")
                bonus = (
                    f" + (({ds}-4)//2 = {(R.stat(actor, ds) - 4) // 2:+d})"
                    if ds
                    else ""
                )
                if "ranged" in held.get("tags", []) and t:
                    rm = held.get("range_mod", {}).get(R.get_range(actor, t), 0)
                    out.append(
                        f"Weapon at this distance ({R.get_range(actor, t)}): {rm:+d} to hit\n"
                    )
                if held.get("bleeds") or "sharp" in held.get("tags", []):
                    out.append("A hit makes the target bleed\n")
                out.append(
                    f"Damage from held {held['name']}: {R.held_dice(held, thrown)}{bonus}"
                    f"{' (thrown)' if thrown else ''}\n"
                )
            else:
                out.append("Damage from held object: (nothing held)\n")

        def conds(items):
            return ", ".join(
                i
                if isinstance(i, str)
                else f"{i['cond']} (margin>={i.get('min_margin', 0)})"
                for i in items
            )

        for key, label in (
            ("on_hit", "On hit"),
            ("on_crit", "On crit"),
            ("on_miss_self", "On miss, self"),
            ("self_conditions", "Self gains"),
            ("remove_self_conditions", "Self loses"),
        ):
            if a.get(key):
                out.append(f"{label}: {conds(a[key])}\n")
        if a.get("disarm"):
            out.append("Makes the defender drop what they hold\n")
        if a.get("set_range"):
            out.append(f"Sets range: {a['set_range']}\n")
        if a.get("stamina_gain"):
            out.append(f"Recovers {a['stamina_gain']} + END//4 stamina\n")
        if a.get("self_damage"):
            out.append(f"Costs you {a['self_damage']} HP\n")
        if a.get("submission"):
            sub = R.submission_spec(a)
            out.append(f"Submission hold: {sub['lock_at']} hits lock it\n")
            if sub.get("escape_penalty"):
                out.append(f"  escaping a lock: -{sub['escape_penalty']} to hit\n")
            if h := sub.get("hold"):
                bits = (
                    ([f"-{h['stamina']} stamina"] if h.get("stamina") else [])
                    + ([f"{h['damage']} damage"] if h.get("damage") else [])
                    + h.get("conditions", [])
                )
                out.append(f"  each turn locked: {', '.join(bits)}\n")
            if po := sub.get("pass_out"):
                out.append(
                    f"  from hit {po['at']}: {po.get('check', 'END')} check (DC {po.get('dc', 10)}, rising) "
                    f"or out cold for {po.get('turns', 3)} turns\n"
                )
            if sub.get("yield_check"):
                out.append("  one nerve check to yield when the lock closes\n")
        if a.get("interrupt") is not None:
            end = a["interrupt"].get("range", "striking")
            out.append(
                f"Breaks the defender's hold on whoever they pin: those two end up {end}\n"
            )
        if a.get("remove_target_conditions"):
            out.append(f"Defender loses: {conds(a['remove_target_conditions'])}\n")
        if a.get("picks_up"):
            out.append("Needs an object (fill the object field, e)\n")
        req = a.get("requires")
        if req:
            out.append("Requires: " + json.dumps(req) + "\n")
        d.update(out)

    # ------------------------------------------------------------------ actions
    def action_focus_pane(self, wid: str) -> None:
        self.query_one(f"#{wid}").focus()

    def action_spawn_object(self) -> None:
        self.push_screen(SpawnScreen())

    def spawn(self, tpl: dict) -> int:
        """Add one instance of a common object to the pool; returns how many objects are on the ground."""
        R.spawn_object(tpl["name"])
        R.save_pool()
        self.log_line(f"+ {tpl['name']} added to the ground")
        self.rebuild_actions()  # also refreshes the pool list and its "can't handle" dimming
        return len(R.POOL)

    def action_cycle_range(self) -> None:
        t = self.selected_target()
        if self.over or t is None:
            return self.notify("Select an opponent as target first", severity="warning")
        nxt = R.RANGES[(R.RANGES.index(R.get_range(self.actor, t)) + 1) % len(R.RANGES)]
        R.set_range(self.actor, t, nxt)
        R.save(self.actor)
        R.save(t)
        self.log_line(f"Range {self.actor['name']} / {t['name']} set to {nxt}")
        self.rebuild_actions()
        self.refresh_status()

    def prepare(self, real: bool):
        a = self.selected_action()
        if self.over or not a:
            return None
        reason = self.check(a, real=True)
        if reason:
            self.notify(f"{a['name']}: {reason}", severity="error")
            return None
        return a

    def do_action(self, dry: bool) -> None:
        a = self.prepare(not dry)
        if not a:
            return
        actor, target = self.actor, None if is_self(a) else self.selected_target()
        obj = self.chosen_object()
        pool_before = list(R.POOL)
        if dry:
            actor, target = copy.deepcopy(actor), copy.deepcopy(target)
        scene = self.chars
        if dry:  # the whole scene is copied: interrupts touch third characters
            scene = copy.deepcopy(self.chars)
            by = {c["name"]: c for c in scene}
            actor = by[actor["name"]]
            target = by[target["name"]] if target else None
        ev = R.resolve(actor, a, target, obj, self.rng, scene)
        if dry:
            R.POOL[:] = pool_before  # drops and pick-ups of a dry run don't stick
        tag = "DRY RUN (nothing changed; a real act re-rolls)" if dry else "ACT"
        self.log_line(f"[{tag}] {ev['beat']}", "yellow" if dry else "bold cyan")
        if ev["result"] != "auto":
            self.log_line(
                f"   attack {ev['attack_roll']} vs defense {ev['defense_roll']} (margin {ev['margin']}), "
                f"damage {ev['damage']}"
            )
        for key, label in (
            ("pass_out_check", "pass-out check (END)"),
            ("yield_check", "yield check (NRV)"),
        ):
            if ev.get(key):
                n = ev[key]
                self.log_line(
                    f"   {label}: {n['roll']} vs {n['needed']} -> {'resisted' if n['passed'] else 'FAILED'}"
                )
        if ev.get("nerve_check"):
            n = ev["nerve_check"]
            self.log_line(
                f"   nerve check: {n['roll']} vs {n['needed']} -> {'passed' if n['passed'] else 'FAILED'}"
            )
        for f in ev["flags"]:
            self.log_line(f"   ! {f}", "red")
        if dry:
            return
        for c in self.chars:
            R.save(c)
        R.save_pool()
        self.cleanup()
        if a.get("picks_up"):
            self.query_one("#object", Input).value = ""
        self.refresh_status()
        if len(self.alive_chars()) <= 1:
            return self.finish()
        self.turn = (self.turn + 1) % len(self.order)
        self.begin_turn()

    def action_act(self) -> None:
        self.do_action(dry=False)

    def action_dry_run(self) -> None:
        self.do_action(dry=True)

    def on_button_pressed(self, ev: Button.Pressed) -> None:
        self.do_action(dry=ev.button.id == "dry")


def main() -> int:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument("files", nargs="+", help="character sheets (at least 2)")
    p.add_argument(
        "--env", default="", help="comma-separated scene tags, e.g. wall,blinding"
    )
    p.add_argument("--seed", type=int)
    p.add_argument(
        "--reset",
        action="store_true",
        help="reset every sheet to starting_status first",
    )
    p.add_argument("--common", help="path to common_actions.json")
    p.add_argument(
        "--pool",
        help="path to the dropped-objects file (default: objects.json next to resolve.py)",
    )
    args = p.parse_args()
    if len(args.files) < 2:
        p.error("need at least two characters")
    if args.common:
        R.COMMON_PATH = R.Path(args.common)
    if args.pool:
        R.POOL_PATH = R.Path(args.pool)
    R.load_pool()
    chars = [R.load(f) for f in args.files]
    if len({c["name"] for c in chars}) != len(chars):
        p.error("character names must be unique")
    if args.reset:
        for c in chars:
            c["current_status"] = copy.deepcopy(c["starting_status"])
            R.save(c)
        R.POOL.clear()
        R.save_pool()
    if sum(not R.dead(c) for c in chars) < 2 or not any(standing(c) for c in chars):
        p.error(
            "the fight is already over: fewer than two characters alive, or nobody standing (use --reset)"
        )
    FightApp(chars, args.env, args.seed).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
