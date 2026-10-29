"""The fight screen's turn panel (fight.py): the target, the action list, the object and compel choices, the details.

TurnPanel is the turn panel (#turn): it composes the target, object and compel Selectors, the action list and the
Act / Dry run buttons, handles their events, judges every action against the selection (check()), rebuilds the
lists and draws the selected action's details (#detail, beside it). The fight and the selection are the app's.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar

from rich.text import Text
from textual.binding import Binding, BindingType
from textual.containers import Horizontal, Vertical
from textual.css.query import NoMatches
from textual.widgets import Button, OptionList, Static
from textual.widgets.option_list import Option

from fights.engine import resolve as R
from fights.ui.fight.text import SELF, is_self, obj_label, out_label, requires_text, terrain_risks
from fights.ui.mapview import standing

if TYPE_CHECKING:
    from textual import events
    from textual.app import ComposeResult

    from fights.fight import FightApp


class Selector(Static, can_focus=True):
    """One choice among several on one line: "Target ◂ Aida Grassi · 2 ▸  1/4 (t)".

    ← and → (focused) or a click on its left or right half step through `items` ([(id, label Text)]); the owner's
    `changed(id)` hears it.
    """

    HELP_GROUP = "Turn"
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("left", "step(-1)", "Previous choice", show=False),
        Binding("right", "step(1)", "Next choice", show=False),
    ]

    def __init__(self, title: str, key: str, **kw: object) -> None:
        """Set up the selector titled `title`, with `key` the key that cycles it."""
        super().__init__(**kw)
        self.title, self.key = title, key
        self.items: list[tuple[str, Text]] = []
        self.index: int | None = None
        self.changed = lambda _value: None

    @property
    def value(self) -> str | None:
        """The id of the current choice, or None."""
        return self.items[self.index][0] if self.index is not None else None

    def set_items(self, items: list, current: str | None = None) -> None:
        """The choices, keeping `current` when it is one of them (else the first)."""
        self.items = items
        ids = [i for i, _ in items]
        self.index = ids.index(current) if current in ids else 0 if items else None
        self.show()

    def show(self) -> None:
        """Draw the current choice with its position among the items."""
        t = Text(f"{self.title} ", style="bold")
        if self.index is None:
            t.append("none", style="dim")
        else:
            t.append("◂ ", style="bold cyan")
            t.append_text(self.items[self.index][1])
            t.append(" ▸", style="bold cyan")
            t.append(f"  {self.index + 1}/{len(self.items)} ({self.key})", style="dim")
        t.no_wrap, t.overflow = True, "ellipsis"
        self.update(t)

    def action_step(self, d: int) -> None:
        """Step `d` choices along (wrapping round) and tell the owner."""
        if not self.items:
            return
        self.index = (self.index + d) % len(self.items)
        self.show()
        self.changed(self.value)

    def on_click(self, ev: events.Click) -> None:
        """A click on the left half steps back, on the right half forward."""
        off = ev.get_content_offset(self)
        if off is not None:
            self.action_step(-1 if off.x < self.size.width // 2 else 1)


def _detail_head(out: Text, a: dict) -> None:
    """FightApp.update_detail(): the action's name, category, cost, source, description and narration."""
    out.append(f"{a['name']}  ({a['id']})\n", "bold")
    out.append(
        f"{a['category']} · cost {a.get('cost', 0)} · {'personal' if a['source'] == 'character' else 'common'}\n"
    )
    if a.get("description"):
        out.append(a["description"] + "\n", "italic")
    if a.get("narration"):  # what the summary says instead of the description
        out.append(f"narrated as: {a['narration']}\n", "dim italic")
    out.append("\n")


def _detail_contest(out: Text, a: dict, actor: dict, t: dict | None) -> None:
    """FightApp.update_detail(): the target or range, and the roll: attack against defense."""
    if is_self(a):
        out.append("Target: self\n")
    else:
        out.append("Range: " + " / ".join(a.get("range", R.RANGES)) + "\n")
    if a.get("vs_clinchers"):
        out.append(
            f"Contest against every clinching opponent: {a['attack']} {R.stat(actor, a['attack'])} "
            f"{R.mods(actor)[0]:+d} conditions vs their {a['defense']}; one win of theirs keeps you down\n"
        )
    elif a.get("auto"):
        out.append("Always succeeds\n")
    elif a.get("attack"):
        am = R.mods(actor)[0]
        ep = R.escape_penalty(actor, a)
        out.append(
            f"Attack: {a['attack']} {R.stat(actor, a['attack'])}"
            f" {a.get('to_hit', 0):+d} to-hit {am:+d} conditions"
            + (f" {-ep:+d} escaping the lock" if ep else "")
            + "\n"
        )
        if t:
            out.append(f"Defense: {a['defense']} {R.stat(t, a['defense'])} {R.mods(t)[1]:+d} conditions\n")
        else:
            out.append(f"Defense: {a['defense']}\n")
        out.append("Hit if attack d10 beats defense d10; crit by 5+\n")


def _detail_damage(out: Text, a: dict, actor: dict, t: dict | None) -> None:
    """FightApp.update_detail(): the damage, the action's own or the held object's."""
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
            bonus = f" + (({ds}-4)//2 = {(R.stat(actor, ds) - 4) // 2:+d})" if ds else ""
            if "ranged" in held.get("tags", []) and t:
                band = R.band_between(actor, t)
                rm = held.get("range_mod", {}).get(band, 0)
                out.append(f"Weapon at this distance ({band}): {rm:+d} to hit\n")
            if held.get("bleeds") or "sharp" in held.get("tags", []):
                out.append("A hit makes the target bleed\n")
            out.append(
                f"Damage from held {held['name']}: {R.held_dice(held, thrown=thrown)}{bonus}"
                f"{' (thrown)' if thrown else ''}\n"
            )
        else:
            out.append("Damage from held object: (nothing held)\n")


def _detail_conds(items: list) -> str:
    """FightApp.update_detail(): conditions in words (names, or {cond, turns, min_margin} entries)."""

    def one(i: str | dict) -> str:
        if isinstance(i, str):
            return i
        bits = ([f"margin>={i['min_margin']}"] if i.get("min_margin") else []) + (
            [f"{i['turns']} turns"] if i.get("turns") else []
        )
        return i["cond"] + (f" ({', '.join(bits)})" if bits else "")

    return ", ".join(one(i) for i in items)


def _detail_effects(out: Text, a: dict) -> None:
    """FightApp.update_detail(): the conditions the action gives and takes, and its other effects."""
    for key, label in (
        ("on_hit", "On hit"),
        ("on_crit", "On crit"),
        ("on_miss_self", "On miss, self"),
        ("self_conditions", "Self gains"),
        ("remove_self_conditions", "Self loses"),
    ):
        if a.get(key):
            out.append(f"{label}: {_detail_conds(a[key])}\n")
    if a.get("disarm"):
        out.append("Makes the defender drop what they hold\n")
    if a.get("set_range"):
        out.append(f"Sets range: {a['set_range']}\n")
    if a.get("stamina_gain"):
        out.append(f"Recovers {a['stamina_gain']} + END//4 stamina\n")
    if a.get("self_damage"):
        out.append(f"Costs you {a['self_damage']} HP\n")


def _detail_submission(out: Text, a: dict) -> None:
    """FightApp.update_detail(): a submission hold's lock, hold, pass-out and yield; an interrupt's break."""
    if a.get("submission"):
        sub = R.submission_spec(a)
        out.append(f"Submission hold: {sub['lock_at']} hits lock it\n")
        if sub.get("escape_penalty"):
            out.append(f"  escaping a lock: -{sub['escape_penalty']} to hit\n")
        if h := sub.get("hold"):
            bits = (
                ([f"-{h['stamina']} stamina"] if h.get("stamina") else [])
                + ([f"{h['damage']} damage"] if h.get("damage") else [])
                # names or {cond, turns} entries; a hold doesn't roll, so min_margin means nothing there
                + (
                    [
                        _detail_conds(
                            [
                                c if isinstance(c, str) else {k: v for k, v in c.items() if k != "min_margin"}
                                for c in h["conditions"]
                            ]
                        )
                    ]
                    if h.get("conditions")
                    else []
                )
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
        out.append(f"Breaks the defender's hold on whoever they pin: those two end up {end}\n")


def _detail_compel(out: Text, a: dict) -> None:
    """FightApp.update_detail(): a compulsion's target, length, fallback and how it breaks."""
    if spec := R.compel_spec(a):
        who = {"free": "a target of their choice", "actor": "you", "choose": "whoever you pick (c)"}[spec["target"]]
        out.append(
            f"Compels the defender to use {R.compel_what(spec)} against {who}"
            f" for {spec['turns']} of their turns"
            + (f" (margin>={spec['min_margin']})" if spec["min_margin"] else "")
            + "\n"
        )
        out.append(
            "  if they can't comply: "
            + ("they lose the turn" if spec["fallback"] == "skip" else "they act freely")
            + "\n"
        )
        if res := spec.get("resist"):
            out.append(
                f"  shaken off on d10 + {res.get('stat', 'NRV')} vs {res.get('dc', 8)} "
                "at the end of each of their turns\n"
            )
        if spec.get("broken_by_damage"):
            out.append(f"  broken by a hit of {spec['broken_by_damage']}+ damage\n")


class TurnPanel(Vertical):
    """The turn panel (#turn): the target, the actions, the object and compel choices, Act and Dry run."""

    def __init__(self, fight: FightApp, **kw: object) -> None:
        """Set up the turn panel of `fight` (made with the app, composed by it)."""
        super().__init__(**kw)
        self.fight = fight
        self._building = False  # the action list is being rebuilt: its highlight events are its own

    def compose(self) -> ComposeResult:
        """The target, the actions, the object and compel choices, the buttons."""
        yield Selector("Target", "t", id="targets")
        yield OptionList(id="actions")
        yield Selector("Object", "o", id="pool")
        yield Selector("Compel", "c", id="compel")
        with Horizontal(id="controls"):
            yield Button("Act x", id="act", variant="success")
            yield Button("Dry run d", id="dry", variant="primary")

    def chosen_object(self) -> dict | None:
        """Object for a pick-up action: the highlighted pool entry (the ground's own dict, so a Command takes it)."""
        a = self.fight.selected_action()
        if not a or not a.get("picks_up"):
            return None
        v = self.fight.query_one("#pool", Selector).value
        return self.fight.session.state.ground[int(v[1:])] if v else None

    def in_reach(self, o: dict) -> bool:
        """The object lies on or next to the cell the actor will pick it up from.

        The object lies on or next to the cell the actor will pick it up from (the destination, else where they
        stand); objects without a cell, or an actor without one, count as in reach.
        """
        a = self.fight.selected_action()
        p = self.fight.board.to_for(a) or R.position(self.fight.actor)
        at = o.get("at")
        return at is None or p is None or R.cell_dist(p, at) <= 1

    def rebuild_pool(self) -> None:
        """The objects selector again: the ground objects in the actor's reach, dimmed when they can't handle them."""
        sel = self.fight.query_one("#pool", Selector)
        a = self.fight.selected_action()
        near = [
            (
                f"p{i}",
                Text(
                    obj_label(o) + (f" @{R.fmt_cell(o['at'])}" if o.get("at") else ""),
                    style="dim" if R.obj_unmet(self.fight.actor, o) else "",
                ),
            )
            for i, o in enumerate(self.fight.session.state.ground)
            if self.in_reach(o)
        ]
        sel.set_items(near, sel.value)
        sel.display = bool(a and a.get("picks_up"))
        self.fight.update_subtitle()

    def needs_compel_target(self, a: dict | None) -> bool:
        """The action `a` compels a target the user picks (`choose`)."""
        spec = R.compel_spec(a) if a else None
        return bool(spec and spec["target"] == "choose")

    def compel_candidates(self) -> list[dict]:
        """Who the defender can be compelled to go after: anyone alive but the defender (the actor last)."""
        t = self.fight.selected_target()
        return [c for c in [*self.fight.opponents(), self.fight.actor] if c is not t and not R.dead(c)]

    def chosen_compel_target(self) -> dict | None:
        """The compel target picked for the selected action, or None."""
        if not self.needs_compel_target(self.fight.selected_action()):
            return None
        return next((c for c in self.compel_candidates() if R.fid(c) == self.fight.compel_id), None)

    def rebuild_compel(self) -> None:
        """The compel selector again: who the selected action may compel."""
        sel = self.fight.query_one("#compel", Selector)
        sel.changed = self.set_compel
        cands = self.compel_candidates()
        ids = [R.fid(c) for c in cands]
        if self.fight.compel_id not in ids:
            self.fight.compel_id = ids[0] if ids else None
        sel.set_items(
            [(R.fid(c), Text(c["name"] + (" (you)" if c is self.fight.actor else out_label(c)))) for c in cands],
            self.fight.compel_id,
        )
        sel.display = self.needs_compel_target(self.fight.selected_action())

    def set_compel(self, fid: str | None) -> None:
        """The compel selector changed: `fid` is the compel target's id."""
        self.fight.compel_id = fid

    def check(self, a: dict, *, real: bool) -> str | None:
        """Legality reason (None = ok) for action `a` against the current selection."""
        obj = self.chosen_object() if real else {"name": "object", "tags": []}
        if a.get("picks_up") and real and not obj:
            return "needs an object: pick one from the ground (o), or add one with n"
        t = None if is_self(a) else self.fight.selected_target()
        if not is_self(a) and t is None:
            return "needs a defender: select a target"
        ct = self.chosen_compel_target() if real else None
        if real and self.needs_compel_target(a) and ct is None:
            return "needs a compel target: pick who they must go after (c)"
        return R.why_not(
            self.fight.session.state,
            R.Command(
                actor=self.fight.actor,
                action=a,
                target=t,
                object=obj,
                compel_target=ct,
                to=self.fight.board.to_for(a),
                then=self.fight.board.then_for(a),
                env=self.fight.env,
            ),
        )

    def target_order(self) -> list[dict]:
        """The actor's opponents nearest first.

        The actor's opponents nearest first (path steps from the actor's cell), those without a cell after them
        and the dead last; ties keep the turn order.
        """
        here = R.position(self.fight.actor) if self.fight.order else None

        def key(c: dict) -> tuple:
            if R.dead(c):
                return (2, 0)
            p = R.position(c)
            if p is None or here is None:
                return (1, 0)
            return (0, R.steps_to(self.fight.grid, p, here))

        return sorted(self.fight.opponents(), key=key)

    def target_label(self, c: dict) -> Text:
        """A target in the selector and the T list: name, state, steps away, the level when not the actor's."""
        t = Text(c["name"] + out_label(c), style="" if standing(c) else "dim")
        here, p = R.position(self.fight.actor), R.position(c)
        if here is not None and p is not None and not R.dead(c):
            grid = self.fight.grid
            steps = R.steps_to(grid, p, here)
            t.append(f" · {steps if steps < R.UNREACHABLE else '∞'}", style="dim")
            if (z := R.level_of(p, grid)) != R.level_of(here, grid):
                t.append(f" · on {R.level_name(z, grid)}", style="dim")
        return t

    def target_items(self) -> list:
        """The target selector's items (by fighter id): the opponents nearest first, then self."""
        return [(R.fid(c), self.target_label(c)) for c in self.target_order()] + [
            (SELF, Text("self / no target", style="dim"))
        ]

    def rebuild_targets(self) -> None:
        """The target selector again."""
        sel = self.fight.query_one("#targets", Selector)
        sel.changed = self.set_target
        sel.set_items(self.target_items(), self.fight.target_id)

    def set_target(self, fid: str | None) -> None:
        """The target changed (the selector, t, T, a click on the map or the roster): the actions are judged again.

        `fid`: the new target's id (or SELF, or None).
        """
        if fid == self.fight.target_id:
            return
        self.fight.target_id = fid
        if self.fight.query_one("#targets", Selector).value != fid:
            self.rebuild_targets()
        self.rebuild_actions()  # legality depends on the target
        self.fight.roster.refresh_roster_text()

    def map_target(self, cell: tuple[int, int]) -> None:
        """A click on an opponent on the map: they become the target."""
        c = next((o for o in self.fight.opponents() if R.position(o) == tuple(cell)), None)
        if c is not None and not self.fight.over:
            self.set_target(R.fid(c))

    def rebuild_actions(self) -> None:
        """The action list again: usable actions first, by category; the blocked ones marked, or folded (h)."""
        if not self.fight.panes_up():
            return
        self.fight.board.fit_dest()
        ol = self.fight.query_one("#actions", OptionList)
        self._building = True
        ol.clear_options()
        checked = [(a, self.check(a, real=False)) for a in R.all_actions(self.fight.actor)]
        # usable first, then by category, then by name
        checked.sort(key=lambda x: (x[1] is not None, x[0].get("category", ""), x[0]["name"].lower()))
        # category sits in its own left column on the first action of each group
        hidden = 0
        if not self.fight.show_blocked:  # folded into one line (h shows them); the selected one stays in view
            hidden = sum(1 for a, why in checked if why is not None and a["id"] != self.fight.action_id)
            checked = [(a, why) for a, why in checked if why is None or a["id"] == self.fight.action_id]
        cats = [a.get("category") or "other" for a, _ in checked]
        cwidth = max((len(c) for c in cats), default=0) + 2
        opts = []
        group = None
        for (a, blocked), cat in zip(checked, cats, strict=True):
            key = (blocked is not None, cat)
            label = Text(no_wrap=True, overflow="ellipsis")
            if key != group:
                group = key
                label.append(
                    f" {cat} ".ljust(cwidth), style="bold white on #7a2e2e" if key[0] else "bold white on #2e6b3a"
                )
            else:
                label.append(" " * cwidth)
            tag = "" if not a.get("cost") else f" [{a['cost']}]"
            label.append(f" {'✗ ' if blocked else '  '}{a['name']}{tag}", style="italic #b86a6a" if blocked else "")
            if a["source"] == "character":
                label.append("  ★", style="yellow")
            opts.append(Option(label, id=a["id"]))
        if hidden:
            opts.append(Option(Text(f"  + {hidden} blocked (h)", style="italic #b86a6a"), disabled=True))
        ol.add_options(opts)
        ol.border_title = "Action (a)  [cost]  ★ personal" + (
            "  ✗ blocked (h hides)" if self.fight.show_blocked else ""
        )
        ol.border_subtitle = "x act · d dry run"
        ids = [o.id for o in opts if o.id is not None]
        if self.fight.action_id not in ids:
            self.fight.action_id = ids[0] if ids else None
        if self.fight.action_id:
            ol.highlighted = ol.get_option_index(self.fight.action_id)
        self._building = False
        self.update_detail()
        self.rebuild_pool()
        self.rebuild_compel()
        self.fight.board.refresh_map()

    def on_option_list_option_highlighted(self, ev: OptionList.OptionHighlighted) -> None:
        """A row highlighted in the action list: the action selected, the panes and the details follow."""
        if self._building or ev.option is None or not self.fight.panes_up():
            return None
        if ev.option is not ev.option_list.highlighted_option:
            return None  # queued before the list was rebuilt (a new turn, an AI pick): it would undo the new selection
        if ev.option_list.id == "actions":
            self.fight.action_id = ev.option.id
            self.fight.last_action[R.fid(self.fight.actor)] = ev.option.id
            if self.fight.board.fit_dest():  # the destination is out of this action's reach: back to standing still
                return self.rebuild_actions()
            self.update_detail()
            self.rebuild_pool()
            self.rebuild_compel()
            self.fight.board.refresh_map()
        return None

    def on_option_list_option_selected(self, ev: OptionList.OptionSelected) -> None:
        """Enter on an action: on to the object or compel choice when it needs one."""
        # Enter on an action: on to the object or compel choice when it needs one
        if ev.option_list.id == "actions":
            nxt = next((w for w in ("#pool", "#compel") if self.fight.query_one(w).display), None)
            if nxt:
                self.fight.query_one(nxt).focus()

    def update_detail(self) -> None:
        """Draw the details of the selected action against the selected target."""
        a = self.fight.selected_action()
        found = self.fight.query("#detail")
        if not found:  # not mounted yet
            return None
        d = found.first(Static)
        self.fight.query_one("#detailbox").border_title = "Details"
        if not a:
            return d.update("")
        actor, t = self.fight.actor, self.fight.selected_target()
        out = Text()
        _detail_head(out, a)
        self._detail_moves(out, a, actor)
        out.append("\n")
        _detail_contest(out, a, actor, t)
        _detail_damage(out, a, actor, t)
        _detail_effects(out, a)
        _detail_submission(out, a)
        _detail_compel(out, a)
        self._detail_tail(out, a, actor)
        d.update(out)
        return None

    def _detail_moves(self, out: Text, a: dict, actor: dict) -> None:
        """update_detail(): whether the action is usable, and the cells it moves to (before, after, slips, lands)."""
        reason = self.check(a, real=False)
        out.append("Usable now\n" if not reason else f"Blocked: {reason}\n", "green" if not reason else "red")
        to = self.fight.board.to_for(a)
        if a.get("move"):
            out.append(
                f"Moves to {R.fmt_cell(to)}\n" if to else "Moves to the cell the engine picks (set one on the map, m)\n"
            )
        elif to:
            out.append(f"From {R.fmt_cell(to)} (moving there first)\n")
        if to and not a.get("drag"):
            for line in terrain_risks(a, actor, self.fight.chars, self.fight.grid, self.fight.sides, to=to):
                out.append(f"  {line}\n", "yellow")
        self._detail_then(out, a)
        if R.slipping(a) and self.fight.away:
            out.append(f"Slips away to {R.fmt_cell(self.fight.away)}\n")
        elif R.slipping(a) and R.on_grid(actor):
            out.append("Slips away to the cell the engine picks (w picks one)\n")
        if R.landing_action(a) and self.fight.away:
            out.append(f"They land on {R.fmt_cell(self.fight.away)}\n")
        elif R.landing_action(a) and R.on_grid(actor):
            out.append("They land behind the thrower, or the first free cell clockwise (w picks one)\n")
        if a.get("drag"):
            out.append(
                f"Drags them to {R.fmt_cell(to)}\n"
                if to
                else "Drags them to the cell the engine picks (set one on the map, m)\n"
            )

    def _detail_then(self, out: Text, a: dict) -> None:
        """update_detail(): the cell the actor moves to after the action, and its risks."""
        if (then := self.fight.board.then_for(a)) is not None and then != self.fight.board.action_cell(a):
            out.append(f"Then moves to {R.fmt_cell(then)}\n")
            copies, me, left, why = self.fight.board.then_now(a)
            for line in terrain_risks(
                a, me, copies, self.fight.grid, self.fight.sides, to=then, after=True, budget=left
            ):
                out.append(f"  {line}\n", "yellow")
            if why:
                out.append(f"  only if the action clears the way (now: {why})\n", "yellow")

    def _detail_tail(self, out: Text, a: dict, actor: dict) -> None:
        """update_detail(): what the defender loses, what the action needs, and the AI's suggestion."""
        if a.get("remove_target_conditions"):
            out.append(f"Defender loses: {_detail_conds(a['remove_target_conditions'])}\n")
        if a.get("picks_up"):
            out.append("Needs an object from the ground (o); add one with n\n")
        req = a.get("requires")
        if req:
            out.append("Needs: " + requires_text(req) + "\n")
        note = self.fight.ai_note
        if note and note["turn"] == self.fight.turn_no and note["actor"] == R.fid(actor):
            out.append("\nAI suggestion\n", "bold cyan")
            for i, line in enumerate(note["lines"]):
                out.append(("> " if i == 0 else "  ") + line + "\n", "cyan" if i == 0 else "dim")

    def on_button_pressed(self, ev: Button.Pressed) -> None:
        """The Act or Dry run button: act, or a dry run."""
        self.fight.do_action(dry=ev.button.id == "dry")

    def set_acting(self, *, on: bool) -> None:
        """Act and Dry run on or off (off while the AI thinks and when the fight is over)."""
        try:
            for button in ("#act", "#dry"):
                self.fight.query_one(button, Button).disabled = not on or self.fight.over
        except NoMatches:
            pass
