"""The fight screen's turn panel: the target, the action list, the object and compel choices.

`TurnPanel` judges every action against the selection (check()), rebuilds the lists and draws the selected
action's details. The fight and the selection are the fight's (its presenter); what it draws goes to the
fight's parts (`fight.part(id)`).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from rich.text import Text

from fights.engine import ai as AI
from fights.engine import dice as D
from fights.engine import resolve as R
from fights.engine import steps as ST
from fights.engine.steps import query as Q
from fights.present import kit as K
from fights.present.fight.keys import ACTIONS, DETAILS
from fights.present.fight.text import (
    ANYWHERE,
    SELF,
    is_self,
    obj_label,
    out_label,
    requires_text,
    terrain_risks,
    trait_lines,
)
from fights.present.keys import title_with_key
from fights.present.map.draw import standing

if TYPE_CHECKING:
    from collections.abc import Sequence

    from fights.present.fight.owner import Fight


def charges_text(actor: dict, a: dict) -> str:
    """The charges left of an action that has them, beside its name: " 1/2" ("" without charges)."""
    if not a.get("charges"):
        return ""
    return f" {max(0, R.charges_left(actor, a))}/{a['charges']}"


def _detail_head(out: Text, a: dict) -> None:
    """The action's details: its name, category, cost, source, description and narration."""
    out.append(f"{a['name']}  ({a['id']})\n", "bold")
    out.append(
        f"{a['category']} · cost {a.get('cost', 0)} · {'personal' if a['source'] == 'character' else 'common'}\n"
    )
    if a.get("description"):
        out.append(a["description"] + "\n", "italic")
    if a.get("narration"):  # what the summary says instead of the description
        out.append(f"narrated as: {a['narration']}\n", "dim italic")
    out.append("\n")


def _gear_terms(parts: list[list]) -> str:
    """The worn pieces' parts of a roll as the details say them: ", brass knuckles +1" (empty for none)."""
    return "".join(f", {name} {n:+d}" for name, n in parts)


def _detail_contest(out: Text, a: dict, actor: dict, t: dict | None) -> None:
    """The action's details: the target or range, and the roll: attack against defense."""
    if is_self(a):
        out.append("Target: self\n")
    elif not Q.area(a):  # an area says its reach in its own lines
        out.append("Range: " + " / ".join(a.get("range", R.RANGES)) + "\n")
    if Q.vs_clinchers(a):
        out.append(
            f"Contest against every clinching opponent: {Q.attack(a)} {R.stat(actor, Q.attack(a))} "
            f"{R.mods(actor)[0]:+d} conditions vs their {Q.defense(a)}; one win of theirs keeps you down\n"
        )
    elif Q.auto(a):
        out.append("Always succeeds\n")
    elif Q.rolls(a):
        am = R.mods(actor)[0]
        ep = R.escape_penalty(actor, a)
        grid = getattr(getattr(actor, "scene", None), "grid", None)
        out.append(
            f"Attack: {Q.attack(a)} {R.stat(actor, Q.attack(a))}"
            f" {Q.to_hit(a):+d} to-hit {am:+d} conditions"
            + (f" {-ep:+d} escaping the lock" if ep else "")
            + _gear_terms(R.worn_parts(actor, "attack", a, actor, t, grid))
            + "\n"
        )
        if t:
            out.append(
                f"Defense: {Q.defense(a)} {R.stat(t, Q.defense(a))} {R.mods(t)[1]:+d} conditions"
                + _gear_terms(R.worn_parts(t, "defense", a, actor, t, grid))
                + "\n"
            )
        else:
            out.append(f"Defense: {Q.defense(a)}\n")
        out.append("Hit if attack d10 beats defense d10; crit by 5+\n")


HIT_ROWS = 5  # the blows' selectors (hit2 .. hit6): an action has at most six hits (schema.HITS_MAX)
AIM_NEEDED = "needs a cell to aim at: pick one on the map (m, then Enter)"  # an aimed action with no aim yet
AREA_AIM_REASONS = ("too far to aim", "can't see where to aim", "can't aim off the map", "aim away from yourself")


def precision_words(actor: dict, a: dict, aim: Sequence[int]) -> str:
    """An aimed area's precision at `aim`, as the aiming line says it: "precision 40%, spread 5".

    The rules' figures, with the weapon held.
    """
    chance, _, spread = R.area_precision_odds(actor, a, aim, R.st(actor).get("holding"))
    return f"precision {chance:.0%}, spread {spread}"


class TurnPanel:
    """The turn panel's logic (#turn): the target, the actions, the object and compel choices, Act and Dry run.

    A plain controller: what it draws goes to the fight's parts (`fight.part(id)`: the selectors `targets`, `pool`
    and `compel`, the list `actions`, the details `detail` and `detailbox`, the buttons `act` and `dry`), each with
    the widget's own interface (a Selector's `set_items()`, a list's `set_options()` and `highlighted`, a static's
    `update()`, a button's `disabled`, `focus()`, `display`), whichever host draws them.
    """

    def __init__(self, fight: Fight) -> None:
        """Set up the turn panel of `fight` (the fight holds the selection)."""
        self.fight = fight
        self._building = False  # the action list is being rebuilt: its highlight events are its own

    def chosen_object(self) -> dict | None:
        """Object for a pick-up action: the highlighted pool entry (the ground's own dict, so a Command takes it).

        For a container's action (unlock, loot, put in) the container the highlighted entry is or is in.
        """
        a = self.fight.selected_action()
        if not a or not (Q.picks_up(a) or Q.on_container(a)):
            return None
        v = self.fight.part("pool").value
        if not v or v[0] not in "pc":
            return None
        ground = self.fight.session.state.ground
        i = int(v[1:].split(":")[0])
        return ground[i] if i < len(ground) else None

    def chosen_content(self) -> int | None:
        """What a loot takes: the highlighted entry's index in its container's contents (None for other actions)."""
        a = self.fight.selected_action()
        if not a or not Q.takes_content(a):
            return None
        v = self.fight.part("pool").value
        return int(v.split(":")[1]) if v and v.startswith("c") and ":" in v else None

    def container_items(self, a: dict) -> list:
        """The selector's entries for a container's action: containers in reach, or (a loot) the contents of each."""
        out = []
        for i, o in enumerate(self.fight.session.state.ground):
            if not R.container(o) or not self.in_reach(o):
                continue
            if not Q.takes_content(a):
                state = "locked" if o.get("lock") else "open"
                out.append((f"p{i}", Text(f"{o['name']} ({state})", style="dim" if self.content_problem(a, i) else "")))
                continue
            for j, x in enumerate(R.contents_of(o)):
                dim = "dim" if self.content_problem(a, i, j) else ""
                out.append((f"c{i}:{j}", Text(f"{o['name']}: {R.held_label(x)}", style=dim)))
        return out

    def content_problem(self, a: dict, i: int, j: int | None = None) -> str | None:
        """Why the container action `a` can't be played on ground entry `i` (content `j` for a loot) now."""
        return R.why_not(
            self.fight.session.state,
            R.Command(actor=self.fight.actor, action=a, object=i, content=j, to=self.fight.board.to_for(a)),
        )

    def chosen_item(self) -> int | None:
        """The pack item an action that takes one names: the highlighted entry's index in the actor's pack."""
        a = self.fight.selected_action()
        if not a or not Q.takes_item(a):
            return None
        v = self.fight.part("pool").value
        return int(v[1:]) if v and v.startswith("i") else None

    def item_problem(self, a: dict, item: int) -> str | None:
        """Why the action can't take pack item `item` now (None: it can), against the selected target."""
        t = None if is_self(a) else self.fight.selected_target()
        if not is_self(a) and t is None:
            return "needs a defender"
        return R.why_not(
            self.fight.session.state,
            R.Command(actor=self.fight.actor, action=a, target=t, item=item, to=self.fight.board.to_for(a)),
        )

    def any_item(self, a: dict) -> int | None:
        """A pack item the action can take (the first), else the first item, else None: to judge the action by."""
        n = len(R.item_entries(self.fight.actor, a))
        return next((i for i in range(n) if self.item_problem(a, i) is None), 0 if n else None)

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
        """The objects selector again: the ground objects in the actor's reach, dimmed when they can't handle them.

        For an action that takes a pack item (draw, use from the pack), the pack instead, dimmed where it can't.
        """
        sel = self.fight.part("pool")
        a = self.fight.selected_action()
        if a and Q.takes_item(a):
            sel.title = "Item"
            pack = [
                (f"i{i}", Text(R.held_label(o), style="dim" if self.item_problem(a, i) else ""))
                for i, o in enumerate(R.item_entries(self.fight.actor, a))
                if not Q.wears(a) or R.wear_of(o)  # putting on: only the equipment of the pack
            ]
            sel.set_items(pack, sel.value)
            sel.display = True
            self.fight.update_subtitle()
            return
        sel.title = "Object"
        if a and Q.on_container(a):
            sel.title = "Take" if Q.takes_content(a) else "Container"
            sel.set_items(self.container_items(a), sel.value)
            sel.display = True
            self.fight.update_subtitle()
            return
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
        sel.display = bool(a and Q.picks_up(a))
        self.fight.update_subtitle()

    def needs_compel_target(self, a: dict | None) -> bool:
        """The action `a` compels a target the user picks (`choose`)."""
        spec = Q.compel(a) if a else None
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
        sel = self.fight.part("compel")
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

    # ------------------------------------------------------------------ where it hits

    def chosen_spot(self, a: dict | None) -> str | None:
        """Where on the body action `a` is aimed, in words: the player's choice, None for an action that takes none."""
        return self.fight.spot if a and a.get("hit_spot") else None

    def spot_items(self) -> list[tuple[str, Text]]:
        """The choices of where a blow hits: anywhere, the player's own words when they wrote some, the body's parts."""
        own = [] if self.fight.spot in (None, *R.SPOTS) else [self.fight.spot]
        return [(ANYWHERE, Text(ANYWHERE, style="dim")), *((s, Text(s)) for s in (*own, *R.SPOTS))]

    def rebuild_spot(self) -> None:
        """The selector of where the selected action hits again, hidden for an action without `hit_spot`."""
        sel = self.fight.part("spot")
        sel.changed = self.set_spot
        sel.set_items(self.spot_items(), self.fight.spot or ANYWHERE)
        a = self.fight.selected_action()
        sel.display = bool(a and a.get("hit_spot"))

    def set_spot(self, spot: str | None) -> None:
        """Where the blow hits changed: `spot`, in words (ANYWHERE: the narrator's choice)."""
        self.fight.spot = None if spot in (None, ANYWHERE) else spot

    # ------------------------------------------------------------------ the hits of a spread action

    def hit_rows(self, a: dict | None) -> int:
        """How many blows after the first the user picks a target for: a `spread` action on an opponent's hits - 1."""
        if not a or not Q.spread(a) or Q.area(a) or is_self(a):
            return 0
        return Q.hits(a) - 1

    def hit_candidates(self, a: dict) -> list[dict]:
        """Whom a blow of `a` may go to: the selected target first, then each one it could be taken against now."""
        t = self.fight.selected_target()
        if t is None:
            return []
        to = self.fight.board.to_for(a)
        state = self.fight.session.state
        others = [
            c
            for c in self.fight.opponents()
            if c is not t
            and not R.dead(c)
            and R.why_not(state, R.Command(actor=self.fight.actor, action=a, target=c, to=to)) is None
        ]
        return [t, *others]

    def chosen_targets(self, a: dict | None) -> tuple[str, ...] | None:
        """Each blow's target for a `spread` action (the first the selected target), None for any other action."""
        n = self.hit_rows(a)
        t = self.fight.selected_target()
        if not n or t is None:
            return None
        ids = {R.fid(c) for c in self.hit_candidates(a)}
        rows = [self.fight.hit_ids.get(k) for k in range(2, n + 2)]
        return (R.fid(t), *(r if r in ids else R.fid(t) for r in rows))

    def rebuild_hits(self) -> None:
        """The blows' selectors again: one per blow after the first of a selected `spread` action, hidden otherwise."""
        a = self.fight.selected_action()
        n = self.hit_rows(a)
        cands = self.hit_candidates(a) if n else []
        items = [(R.fid(c), Text(c["name"] + out_label(c))) for c in cands]
        for k in range(2, HIT_ROWS + 2):
            sel = self.fight.part(f"hit{k}")
            if sel is None:
                continue
            sel.changed = lambda fid, k=k: self.set_hit(k, fid)
            shown = k <= n + 1 and bool(items)
            sel.set_items(items if shown else [], self.fight.hit_ids.get(k) or (items[0][0] if items else None))
            sel.display = shown

    def set_hit(self, k: int, fid: str | None) -> None:
        """Blow `k`'s selector changed: `fid` is whom it goes to."""
        self.fight.hit_ids[k] = fid
        self.update_detail()

    def pick_hit(self, who: dict) -> bool:
        """A fighter clicked on the map while blows are picked: the next blow not yet set goes to them (else the last).

        False when nothing is being picked or they can't be hit by the action.
        """
        a = self.fight.selected_action()
        n = self.hit_rows(a)
        if not n or R.fid(who) not in {R.fid(c) for c in self.hit_candidates(a)}:
            return False
        rows = range(2, n + 2)
        k = next((k for k in rows if k not in self.fight.hit_ids), rows[-1])
        self.fight.hit_ids[k] = R.fid(who)
        self.rebuild_hits()
        self.update_detail()
        return True

    def check(self, a: dict, *, real: bool) -> str | None:
        """Legality reason (None = ok) for action `a` against the current selection."""
        obj = self.chosen_object() if real else {"name": "object", "tags": []}
        why, content = None, self.chosen_content()
        if Q.picks_up(a) and real and not obj:
            why = "needs an object: pick one from the ground (o), or add one with n"
        elif Q.on_container(a):
            why, obj, content = self.container_choice(a, obj, content, real=real)
        if why:
            return why
        item = None
        if Q.takes_item(a):
            obj, item = None, self.chosen_item() if real else self.any_item(a)
            if real and item is None and R.item_entries(self.fight.actor, a):
                where = "what they wear" if Q.item_list(a) == "worn" else "the pack"
                return f"needs an item: pick one from {where} (o)"
        aim, why = None, None
        if Q.area(a):  # an area names nobody: its aim (or none, around) says where
            t, aim = None, self.aim_for(a, real=real)
            if Q.aims(a) and aim is None:
                why = AIM_NEEDED
        else:
            t = None if is_self(a) else self.fight.selected_target()
        if Q.jumps(a) and (aim := self.jump_aim(a, real=real)) is None:  # a jump lands on its aim
            why = AIM_NEEDED if real else "nowhere to jump"
        if not is_self(a) and not Q.area(a) and t is None:
            why = "needs a defender: select a target"
        if why:
            return why
        ct = self.chosen_compel_target() if real else None
        if real and self.needs_compel_target(a) and ct is None:
            return "needs a compel target: pick who they must go after (c)"
        targets = self.chosen_targets(a) if real else None
        aims = self.fight.shell_aims(a) if real else None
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
                item=item,
                aim=aim,
                content=content,
                targets=targets,
                aims=aims,
                spot=self.chosen_spot(a) if real else None,
            ),
        )

    def container_choice(
        self, a: dict, obj: dict | None, content: int | None, *, real: bool
    ) -> tuple[str | None, dict | None, int | None]:
        """check() of a container's action: (why not, the container, the content) to judge it by.

        For the list (not `real`) the first entry in reach, else "needs a container within reach".
        """
        if real:
            what = "something to take" if Q.takes_content(a) else "a container"
            return (None if obj else f"needs {what}: pick one within reach (o)"), obj, content
        items = self.container_items(a)
        if not items:
            return "needs a container within reach", None, None
        i, _, j = items[0][0][1:].partition(":")
        return None, self.fight.session.state.ground[int(i)], int(j) if j else None

    def jump_aim(self, a: dict, *, real: bool) -> tuple | None:
        """The aim of jump `a`: the one picked on the map; for the list (not `real`) with none, a cell it can reach."""
        if self.fight.aim is not None or real:
            return self.fight.aim
        f = self.fight
        cells = R.jump_cells(f.actor, f.chars, f.grid, f.sides, to=f.board.to_for(a))
        air = f.grid.get("open_cells") or ()
        return min(cells, key=lambda c: (c in air, c[1], c[0])) if cells else None  # a landing before a drop

    def aim_for(self, a: dict, *, real: bool) -> tuple | None:
        """The aim of area action `a`: the one picked on the map.

        For the list (not `real`) with none picked, the aim the AI would take first, so a lob that could be aimed
        isn't listed as blocked.
        """
        if not Q.aims(a):
            return None
        if self.fight.aim is not None or real:
            return self.fight.aim
        actor = self.fight.actor
        moves = AI.area_moves(
            actor, [a], self.fight.env, self.fight.chars, sides=self.fight.sides, grid=self.fight.grid
        )
        return moves[0].aim if moves else None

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
        sel = self.fight.part("targets")
        sel.changed = self.set_target
        sel.set_items(self.target_items(), self.fight.target_id)

    def set_target(self, fid: str | None) -> None:
        """The target changed (the selector, t, T, a click on the map or the roster): the actions are judged again.

        `fid`: the new target's id (or SELF, or None).
        """
        if fid == self.fight.target_id:
            return
        self.fight.target_id = fid
        if self.fight.part("targets").value != fid:
            self.rebuild_targets()
        self.rebuild_actions()  # legality depends on the target
        self.fight.roster.refresh_roster_text()

    def map_target(self, cell: tuple[int, int]) -> None:
        """A click on an opponent on the map: they become the target."""
        c = next((o for o in self.fight.opponents() if tuple(cell) in R.cells_of(o)), None)
        if c is not None and not self.fight.over:
            self.set_target(R.fid(c))

    def rebuild_actions(self) -> None:
        """The action list again: usable actions first, by category; the blocked ones marked, or folded (h)."""
        if not self.fight.panes_up():
            return
        self.fight.board.fit_dest()
        ol = self.fight.part("actions")
        self._building = True
        checked = [(a, self.check(a, real=False)) for a in self.fight.listed_actions(self.fight.actor)]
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
            tag += charges_text(self.fight.actor, a)
            label.append(f" {'✗ ' if blocked else '  '}{a['name']}{tag}", style="italic #b86a6a" if blocked else "")
            if a["source"] == "character":
                label.append("  ★", style="yellow")
            opts.append(K.Option(a["id"], label))
        if hidden:
            opts.append(K.Option("", Text(f"  + {hidden} blocked (h)", style="italic #b86a6a"), disabled=True))
        ol.set_options(opts)
        ol.border_title = title_with_key(
            ACTIONS, "  [cost]  ★ personal" + ("  ✗ blocked (h hides)" if self.fight.show_blocked else "")
        )
        ol.border_subtitle = self.fight.actions_hint()
        ids = [o.id for o in opts if o.id]
        if self.fight.action_id not in ids:
            self.fight.action_id = ids[0] if ids else None
        if self.fight.action_id and not self.fight.ai_choosing():  # the AI's pick is highlighted once it lands
            ol.highlighted = [o.id for o in opts].index(self.fight.action_id)
        self._building = False
        self.update_detail()
        self.rebuild_pool()
        self.rebuild_compel()
        self.rebuild_spot()
        self.rebuild_hits()
        self.fight.board.refresh_map()

    def highlighted(self, option_id: str | None) -> None:
        """A row of the action list highlighted (by the user): the action selected, the panes and the details follow.

        The host drops a highlight it queued before the list was rebuilt (a new turn, an AI pick).
        """
        if self._building or option_id is None or not self.fight.panes_up():
            return None
        self.fight.action_id = option_id
        self.fight.last_action[R.fid(self.fight.actor)] = option_id
        if self.fight.board.fit_dest():  # the destination is out of this action's reach: back to standing still
            return self.rebuild_actions()
        self.update_detail()
        self.rebuild_pool()
        self.rebuild_compel()
        self.rebuild_spot()
        self.rebuild_hits()
        self.fight.board.refresh_map()
        return None

    def selected(self) -> None:
        """Enter on an action: on to the object or compel choice when it needs one."""
        nxt = next((w for w in ("pool", "compel", "hit2") if self.fight.part(w).display), None)
        if nxt:
            self.fight.part(nxt).focus()

    def update_detail(self) -> None:
        """Draw the details of the selected action against the selected target."""
        a = self.fight.selected_action()
        d = self.fight.part("detail")
        if d is None:  # not mounted yet
            return None
        self.fight.part("detailbox").border_title = title_with_key(DETAILS)
        if self.fight.ai_choosing():
            return d.update(Text(f"{self.fight.actor['name']}: the AI is choosing a move...", style="italic dim"))
        if not a:
            return d.update("")
        actor, t = self.fight.actor, self.fight.selected_target()
        out = Text()
        _detail_head(out, a)
        self._detail_moves(out, a, actor)
        out.append("\n")
        if Q.area(a):
            self._detail_area(out, a, actor)
        if Q.jumps(a):
            self._detail_jump(out, a, actor)
        _detail_contest(out, a, actor, None if Q.area(a) else t)
        for line in ST.describe(a, actor, t):
            out.append(line + "\n")
        self._detail_tail(out, a, actor)
        d.update(out)
        return None

    def _detail_jump(self, out: Text, a: dict, actor: dict) -> None:
        """update_detail() of a jump: the aim, and its two chances or why it can't be made."""
        aim = self.fight.aim
        if aim is None:
            out.append("Aim: pick a cell to land on (m, then Enter)\n", "yellow")
            return
        out.append(f"Aim: {R.fmt_cell(aim)}\n")
        if why := self.check(a, real=True):
            out.append(f"  {why}\n", "red")
            return
        if tuple(aim) in (self.fight.grid.get("open_cells") or ()):
            out.append(f"  {R.drop_words(aim, actor, self.fight.chars, self.fight.grid)}\n")
            return
        length = R.cell_dist(R.jump_takeoff(actor, self.fight.board.to_for(a)), aim)
        distance, precision = R.jump_chances(actor, length)
        out.append(f"  a jump of {length}: distance {distance:.0%}, precision {precision:.0%}\n")

    def _detail_area(self, out: Text, a: dict, actor: dict) -> None:
        """update_detail() of an area action: its shape, the aim (and why it can't be), whom it catches, the odds."""
        spec = Q.area(a)
        far = f", aimed within {spec['aim_range']} cells" if spec["shape"] == "burst" else ""
        out.append(f"Area: {spec['shape']} of {spec['size']}{far}\n")
        if Q.aims(a):
            if self.fight.aim is None:
                out.append("Aim: pick a cell on the map (m, then Enter)\n", "yellow")
                return
            out.append(f"Aim: {R.fmt_cell(self.fight.aim)}\n")
            if (why := self.check(a, real=True)) and why in AREA_AIM_REASONS:
                out.append(f"  {why}\n", "red")
                return
            if R.aimed_area(a):
                out.append(f"  {precision_words(actor, a, self.fight.aim)}\n")
        prev = self.fight.board.area_preview()
        if prev is None:
            return
        _, caught = prev
        if not caught:
            out.append("  nobody in the area\n", "red")
            return
        out.append("Catches:\n")
        grid = self.fight.grid
        for c in caught:
            op = R.area_opposed(actor, a, c, self.fight.aim if Q.aims(a) else None, grid)
            chance = D.hit_chance(op.atk - op.dfn)
            friend = R.fixed(c) or R.allied(actor, c, self.fight.sides)
            who = "fixture" if R.fixed(c) else "ally" if friend else "foe"
            out.append(f"  {c['name']} ({who}): {chance:.0%} to be hit\n", "yellow" if friend else "")

    def _detail_moves(self, out: Text, a: dict, actor: dict) -> None:
        """update_detail(): whether the action is usable, and the cells it moves to (before, after, slips, lands)."""
        reason = self.check(a, real=False)
        out.append("Usable now\n" if not reason else f"Blocked: {reason}\n", "green" if not reason else "red")
        to = self.fight.board.to_for(a)
        if Q.move(a):
            out.append(
                f"Moves to {R.fmt_cell(to)}\n" if to else "Moves to the cell the engine picks (set one on the map, m)\n"
            )
        elif to:
            out.append(f"From {R.fmt_cell(to)} (moving there first)\n")
        if to and not Q.drag(a):
            for line in terrain_risks(a, actor, self.fight.chars, self.fight.grid, self.fight.sides, to=to):
                out.append(f"  {line}\n", "yellow")
        self._detail_then(out, a)
        if Q.slipping(a) and self.fight.away:
            out.append(f"Slips away to {R.fmt_cell(self.fight.away)}\n")
        elif Q.slipping(a) and R.on_grid(actor):
            out.append("Slips away to the cell the engine picks (w picks one)\n")
        if Q.landing(a) and self.fight.away:
            out.append(f"They land on {R.fmt_cell(self.fight.away)}\n")
        elif Q.landing(a) and R.on_grid(actor):
            out.append("They land behind the thrower, or the first free cell clockwise (w picks one)\n")
        if Q.drag(a):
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
        req = a.get("requires")
        if req:
            out.append("Needs: " + requires_text(req) + "\n")
        t = self.fight.selected_target()
        if t is not None and (lines := trait_lines(t)):  # the defender's traits (traits): what their fall may set off
            out.append(f"\n{t['name']}'s traits\n", "bold")
            for line in lines:
                out.append(f"  {line}\n")
        note = self.fight.ai_note
        if note and note["turn"] == self.fight.turn_no and note["actor"] == R.fid(actor):
            out.append("\nAI suggestion\n", "bold cyan")
            for i, line in enumerate(note["lines"]):
                out.append(("> " if i == 0 else "  ") + line + "\n", "cyan" if i == 0 else "dim")

    def pressed(self, button: str) -> None:
        """The Act or Dry run button: act, or a dry run."""
        self.fight.do_action(dry=button == "dry")

    def show_ai_choosing(self) -> None:
        """The AI started picking an AI-played actor's move: no action highlighted, the details say so, no reach."""
        if not self.fight.panes_up():
            return
        self.fight.part("actions").highlighted = None
        self.update_detail()
        self.fight.board.refresh_map()

    def set_acting(self, *, on: bool) -> None:
        """Act and Dry run on or off (off while the AI thinks and when the fight is over)."""
        for button in ("act", "dry"):
            if (w := self.fight.part(button)) is not None:
                w.disabled = not on or self.fight.over
