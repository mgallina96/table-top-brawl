"""A peaceful place on the fight screen (peace-mode) as presenters: the peace state, its keys and the talk screen.

`PeaceFight` is the fight screen's presenter for a world's place with `peace` (the world's loop builds it, fresh or
resumed). The peace state is the scenario record's `peace` (`objectives.ScenarioState`), saved with the fight: no
initiative, the roster in party order, the highlighted party fighter (the actor of the turn panel; Enter on a party
fighter on the map, or `Y`) walks to any free cell it reaches (Enter on the map: the Session's `place`), plays the
actions peace offers (engine/peace.py's `offered()`: pick-ups, containers and limited recovery), talks (`y`, the
`Talk` dialog) or picks a fight (`F`: the whole action list, an opponent action is the opening blow), or trades (`T`,
the trade panel) with a companion or a non-hostile someone next to them. A trigger zone or a greeting's `fight` starts
the fight too. In the fight the place's own endings replace the objectives: lost, or calm (back to peace). `L` leaves
by an exit cell. The chronicle's entries go through the place's step (`step.chron`, the world's `PlaceStep`).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from rich.text import Text

from fights.engine import dialogue as DL
from fights.engine import events as EV
from fights.engine import npcs as NP
from fights.engine import objectives as OB
from fights.engine import peace as PC
from fights.engine import resolve as R
from fights.engine import trade as TR
from fights.engine import world as W
from fights.present import keys as KY
from fights.present import kit as K
from fights.present import saves as PS
from fights.present.campaign import CAMPAIGN
from fights.present.fight import screens as FD
from fights.present.fight.screen import FightPresenter
from fights.present.fight.text import is_self
from fights.present.presenter import WARNING, Presenter
from fights.present.world.place import PlaceFight
from fights.present.world.trade import PartnerPick, Trade

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

    from fights.engine.events import Outcome
    from fights.present import events as PEV

PEACE_GROUP = "A peaceful place"
PEACE_ACTIONS = ("pick_fight", "leave_place", "talk", "trade", "next_party")
LOST_TEXT = "the party is thrown out"
NOT_HOSTILE = "only an action on someone of another side picks a fight (F again: back to peace)"
NO_EXIT = "stand a party fighter on an exit to leave"
NOBODY = "nobody to talk to here: stand next to someone with something to say"
NO_TRADER = "nobody to trade with here: stand next to a companion or someone who isn't hostile"
PEACE_HINT = "x act · y talk · T trade · F fight · L leave"
UNDONE_WITH = (W.TAKE, W.TALK, W.UNLOCK, W.TRADE, W.HAGGLE, W.WAKE)  # the chronicle's entries undo in peace takes back
SAID = (W.TALK, W.HAGGLE)  # the chronicle's entries whose fight entry is a narrator's `say` (or a talk's trade)
UNDONE_OPS = ("place", "act", "trade")  # the fight log's entries undo in peace takes back
PEACE_KEYS = 5  # the first bindings of PeaceFight: its own group on the keys screen
FIGHT_HINT = "x: the opening blow · F: back"
TALK_BOX = {
    "width": "70",
    "height": "auto",
    "max-height": "24",
    "border": "round $warning",
    "background": "$surface",
    "padding": "0 1",
}


def _how_many(e: EV.Event) -> dict:
    """A `take` entry's count and money flag for an event about a stack (nothing for one plain object)."""
    out: dict = {}
    if e.count != 1:
        out["count"] = e.count
    if e.money:
        out["money"] = True
    return out


class Talk(Presenter):
    """A preset's greeting, or a node of an NPC's dialogue, and its choices: Enter takes one, Escape says nothing.

    A choice that can't be taken (`reasons`, an NPC's: what it needs isn't carried, an effect can't apply) is greyed
    out with its reason and can't be picked.
    """

    HELP_GROUP = "Talk"
    MODAL = True
    BINDINGS = (KY.Binding("escape", "back", "Say nothing"),)
    LIST = "talkchoices"

    def __init__(self, who: str, greeting: dict, reasons: list[str | None] | None = None) -> None:
        """The talk with `who` (their name) and their `greeting` ({text, choices}; a dialogue's node as one)."""
        super().__init__()
        self.who = who
        self.greeting = greeting
        self.choices = PC.choices(greeting)
        self.reasons = reasons or [None] * len(self.choices)
        self.highlighted[self.LIST] = next((k for k, why in enumerate(self.reasons) if not why), None)
        self.focused = self.LIST

    def view(self) -> K.Root:
        """The greeting's text over its choices (those that can't be taken greyed, with why), in a box."""
        options = []
        for k, (c, why) in enumerate(zip(self.choices, self.reasons, strict=False)):
            label = Text(c["text"])
            if why:
                label.append(f"  ({why})", "italic")
            options.append(K.Option(str(k), label, disabled=bool(why)))
        text = Text.assemble((f"{self.who}: ", "bold"), f'"{self.greeting.get("text", "")}"')
        box = K.Pane(
            title=f"Talking to {self.who}",
            body=(
                K.Static(text, id="talktext", style={"margin": "0 0 1 0"}),
                K.OptionList(
                    id=self.LIST,
                    options=tuple(options),
                    highlighted=self.highlighted.get(self.LIST),
                    style={"height": "auto", "max-height": "12"},
                    focus_style=FD.LIST_FOCUS,
                ),
            ),
            id="talkbox",
            classes="",
            style=TALK_BOX,
        )
        return K.Root(box, style={"align": "center middle"})

    def on_selected(self, event: PEV.Selected) -> None:
        """A choice: its index handed back."""
        if event.target == self.LIST and self.ctx is not None:
            self.ctx.pop(int(event.option or 0))

    def action_back(self) -> None:
        """Escape: the talk closes with nothing said."""
        if self.ctx is not None:
            self.ctx.pop(None)


PEACE_ROWS: tuple[KY.Binding, ...] = (
    KY.Binding(
        "F", "pick_fight", "Pick a fight", tooltip="In peace: the whole action list; an attack starts the fight"
    ),
    KY.Binding(
        "L",
        "leave_place",
        "Leave",
        tooltip="In peace, a party fighter on an exit: the party leaves the place",
        priority=True,
    ),
    KY.Binding("y", "talk", "Talk", tooltip="In peace: talk to the one next to the fighter with something to say"),
    KY.Binding("T", "trade", "Trade", tooltip="In peace: trade with a companion or a non-hostile someone next to you"),
    KY.Binding("Y", "next_party", "Next party fighter", show=False),
    KY.Binding("F", "focus_pane('side')", "Fighters (in a fight)", show=False),  # F's own key outside peace
    KY.Binding("T", "pick_target", "Choose the target from a list (in a fight)", show=False),  # T outside
)


def merged(base: Iterable[KY.Binding], more: Iterable[KY.Binding]) -> tuple[KY.Binding, ...]:
    """`more` merged into `base` as the TUI (Textual) merged a subclass's BINDINGS: a key already bound keeps its
    place (the new row first there), a new key goes at the end; the footer and the router then read them in that order.
    """  # noqa: D205  the summary is one sentence over two lines
    out = list(base)
    for b in more:
        at = next((i for i, o in enumerate(out) if o.key == b.key), None)
        if at is None:
            out.append(b)
        else:
            while at + 1 < len(out) and out[at + 1].key == b.key and out[at + 1] in more:
                at += 1  # after the rows of `more` already put there, in their order
            out.insert(at if out[at] not in more else at + 1, b)
    return tuple(out)


class PeaceFight(PlaceFight):
    """The fight screen for a peaceful place of a world: the peace state, the fight that breaks out, the calm.

    The step (`step`) is the world's `PlaceStep`: its `chron` takes the visit's entries. Enter after a loss goes back
    to the map, as for any place. Peace's own keys (F, L, y, T, Y) are live only in peace (`binding_live()`): outside
    it `F` focuses the fighters and `T` picks the target from a list, as on any fight screen.
    """

    BINDINGS = KY.LiveBindings(merged(PlaceFight.BINDINGS, PEACE_ROWS))
    HELP_GROUP = PEACE_GROUP

    def __init__(self, *args: object, **kw: object) -> None:
        """The place's fight of PlaceFight(*args, **kw), in peace when its scenario state says so."""
        super().__init__(*args, **kw)
        self.party: list[str] = list(self.step.names)
        self.place_sc = R.load_scenario(self.scenario) if self.scenario else {}
        self.full = False  # F in peace: the whole action list (an opponent action picks a fight)
        self.opening = False  # the action being played is the opening blow
        self.kept_turn_no = 0  # the turn count the fight goes on from (peace shows a turn for the panels' sake)
        self.grudge: str | None = None  # a fresh visit's hostile preset: the fight starts at once (place_app() sets it)
        self.talk: DL.Talk | None = None  # the dialogue with an NPC under way

    @property
    def npc_ids(self) -> set[str]:
        """The ids of `sc.refs` that are the world's people at home here (npcs-and-shops)."""
        return self.step.chron.npcs_here(self.sc.refs)

    def npc_of(self, fid: str) -> dict | None:
        """The world's NPC record of fighter `fid` when it is one of this place's people, else None."""
        nid = next((p for p, f in self.sc.refs.items() if f == fid and p in self.npc_ids), None)
        return NP.by_id(self.step.chron.world).get(nid) if nid is not None else None

    # ------------------------------------------------------------------ the peace state
    @property
    def in_peace(self) -> bool:
        """The place is in its peace state (no turn order, nobody fights)."""
        return self.sc.peace

    def binding_live(self, action: str) -> bool:
        """The peace keys only in peace (outside it F focuses the fighters and L pans the map)."""
        if action in PEACE_ACTIONS:
            return bool(self.sc.peace and not self.over)
        return super().binding_live(action)

    def start(self) -> None:
        """The fight's start: in peace, everyone placed and no initiative; else the fight's own start."""
        if not self.sc.peace:
            if self.grudge is not None:  # a fresh visit someone remembers: its `brawl`, then the fight's start
                npc = NP.by_id(self.step.chron.world).get(self.grudge)
                whom = {"npc": True, "whom": npc["name"]} if npc is not None else {}
                row = self.write_peace(W.BRAWL, how=PC.GRUDGE, preset=self.grudge, **whom)
                self.intro += W.told(row, None)[0]
                self.intro += self.wake_all()
                self.grudge = None
            super().start()
            return
        self.log_strip.open_log()
        for i, line in enumerate(self.intro):
            self.log_line(line, "" if i == 0 else "dim")
        for line in self.pending_log:
            self.log_line(line)
        self.pending_log = []
        self.board.setup_view()
        self.fit_map()
        self.drop_misfits()
        unplaced = [c for c in self.chars if R.needs_cell(c)]
        for c in unplaced:
            self.place_fighter(c)
        if unplaced:
            self.session.save()
        if self.objectives is not None:
            self.sc.start(self.chars, self.sides)
        self.enter_peace()
        self.ready = True

    def enter_peace(self) -> None:
        """The peace state: the party first in the roster, the first party fighter up highlighted, saved."""
        self.sc.peace, self.full, self.opening, self.over = True, False, False, False
        here = [R.fid(c) for c in self.chars]
        party = [n for n in self.party if n in here]
        self.order = party + [n for n in here if n not in party]
        self.init_keys, self.round_due = {}, False
        up = [n for n in party if PC.up(self.by_id(n))] or party or self.order
        self.turn = self.order.index(up[0]) if up else 0
        self.kept_turn_no = self.turn_no
        self.turn_no = max(1, self.turn_no)  # the panels and the map show the highlighted fighter as the actor
        self.dest, self.away, self.away_mode, self.then, self.then_mode, self.aim = None, None, False, None, False, None
        self.save_settings()
        self.part("act").disabled = False
        self.part("dry").disabled = False
        self.log_line(f"In peace: {', '.join(self.by_id(n)['name'] for n in party)} can walk about.", "bold green")
        self.show_turn_start()
        self.update_subtitle()
        self.part("actions").focus()

    def save_settings(self, *, sync: bool = True) -> None:
        """In peace only the scenario's state goes to the fight's state (no turn order); else as any fight."""
        if self.sc.peace:
            if sync and self.sc.to_json() != self.session.state.scenario:
                self.session.turn(scenario=self.sc.to_json())
            sync = False
        super().save_settings(sync=sync)

    def begin_turn(self) -> None:
        """No turn in peace; in the fight, the next turn."""
        if self.sc.peace:
            return None
        return super().begin_turn()

    def update_subtitle(self) -> None:
        """In peace: the place, "In peace" and the ground; in the fight, as any place's."""
        super().update_subtitle()
        if self.sc.peace:
            ground = ", ".join(o["name"] for o in self.session.state.ground) or "nothing"
            self.show_sub_title(f"{self.step.title}  |  In peace  |  On the ground: {ground}")

    def listed_actions(self, actor: dict) -> list[dict]:
        """In peace the actions peace offers (F: all of them); in the fight, all."""
        if self.sc.peace and not self.full:
            return PC.offered(actor)
        return super().listed_actions(actor)

    def actions_hint(self) -> str:
        """The keys of the peace state under the action list."""
        if not self.sc.peace:
            return super().actions_hint()
        return FIGHT_HINT if self.full else PEACE_HINT

    def move_reach(self) -> dict:
        """In peace any free cell the highlighted fighter walks to; in the fight, the free move's reach."""
        if self.sc.peace:
            return PC.reachable(self.actor, self.chars, self.grid, self.sides)
        return super().move_reach()

    def map_picked(self, cell: tuple[int, int]) -> bool:
        """In peace: Enter on a party fighter highlights them, on a free cell walks the highlighted one there."""
        if not self.sc.peace:
            return False
        who = next((c for c in self.chars if R.fid(c) in self.party and tuple(cell) in R.cells_of(c)), None)
        if who is not None:
            self.select_party(R.fid(who))
        else:
            self.walk(tuple(cell))
        return True

    def select_party(self, fid: str) -> None:
        """The party fighter `fid` highlighted: the turn panel shows what they can do."""
        if fid not in self.order:
            return
        self.turn, self.full = self.order.index(fid), False
        self.show_turn_start()
        self.board.follow_actor()

    def walk(self, cell: tuple[int, int]) -> str | None:
        """A peace move of the highlighted fighter to `cell` (a free placement); a trigger zone starts the fight.

        The reason it is refused (notified), or None.
        """
        c = self.actor
        if R.fid(c) not in self.party:
            why = "only the party moves in peace"
        else:
            why = PC.move_problem(c, cell, self.chars, self.grid, self.sides)
        if why is not None:
            self.notify(f"{c['name']}: {why}", severity=WARNING)
            return why
        frm = R.position(c)
        self.session.place(c, cell)
        self.log_line(f"{c['name']} walks {R.fmt_cell(frm)} -> {R.fmt_cell(cell)}", "dim")
        trigger = PC.trigger_at(self.place_sc, cell, self.grid)
        if trigger is not None:
            self.brawl(PC.TRIGGER, fighter=R.fid(c), text=trigger["text"])
            return None
        self.dest = None
        self.show_turn_start()
        return None

    def action_next_party(self) -> None:
        """`Y`: the next party fighter on the map highlighted."""
        party = [n for n in self.order if n in self.party]
        if not party:
            return
        now = self.order[self.turn]
        nxt = party[(party.index(now) + 1) % len(party)] if now in party else party[0]
        self.select_party(nxt)

    # ------------------------------------------------------------------ acting in peace
    def hostile(self, a: dict, t: dict | None) -> bool:
        """Action `a` on `t` picks a fight: someone of another side than the party's (not oneself, not an area)."""
        if t is None or is_self(a) or R.fid(t) in self.party:
            return False
        return R.side_of(t, self.sides) != self.step.side

    def do_action(self, *, dry: bool) -> None:
        """In peace: a peaceful action played outside a turn, or (F) the opening blow; in the fight, as always."""
        if not self.sc.peace:
            return super().do_action(dry=dry)
        if R.fid(self.actor) not in self.party:
            return self.notify("only the party acts in peace", severity=WARNING)
        if self.full and not dry:
            a = self.prepare()
            if a is None:
                return None
            if not self.hostile(a, None if is_self(a) else self.selected_target()):
                return self.notify(NOT_HOSTILE, severity=WARNING)
            self.brawl(PC.ATTACK, fighter=R.fid(self.actor), opening=True)
            return super().do_action(dry=False)
        return super().do_action(dry=dry)

    def after_turn(self, ev: Outcome, actor: dict) -> None:
        """After the opening blow the round starts from the top; after a peace action, still peace."""
        if self.opening:
            self.opening = False
            self.stall_before = None
            if not self.panes_up():
                return None
            if ev.has(EV.Fled):
                self.remove_fighter(actor)
            self.refresh_status()
            if self.scenario_tick(ended_turn=actor):
                return None
            self.turn, self.round_due = 0, False
            return self.begin_turn()
        if self.sc.peace:
            self.stall_before = None
            self.after_peace_action(ev, actor)
            return None
        return super().after_turn(ev, actor)

    def after_peace_action(self, ev: Outcome, actor: dict) -> None:
        """A peace action played: a pick-up or a loot is a `take` entry, a try at a lock an `unlock`; panels redrawn."""
        me = {"fighter": R.fid(actor), "who": actor["name"]}
        for e in ev.events:
            if isinstance(e, EV.PickedUp) or (isinstance(e, EV.ItemStowed) and e.source == "ground"):
                self.write_peace(W.TAKE, **me, object=e.item, **_how_many(e))
            elif isinstance(e, EV.Looted):
                self.write_peace(W.TAKE, **me, object=e.item, **_how_many(e), **{"from": e.container})
            elif isinstance(e, (EV.Unlocked, EV.LockHeld)):
                self.write_peace(W.UNLOCK, **me, container=e.container, opened=isinstance(e, EV.Unlocked))
        self.show_turn_start()
        self.update_subtitle()

    def write_peace(self, op: str, **fields: object) -> dict:
        """A visit's entry in the chronicle, with the fight's entry it goes with (`fight_seq`: undo reads it)."""
        return self.step.chron.peace_do(op, fight_seq=self.session.seq, **fields)

    def action_pick_fight(self) -> None:
        """`F` in peace: the whole action list for the highlighted fighter (again: back to peace's actions)."""
        if not self.sc.peace:
            raise KY.Skip
        self.full = not self.full
        if self.full:
            self.notify("Pick a fight: an attack played now is the opening blow", severity=WARNING)
        self.actions.rebuild_actions()

    def talk_targets(self, c: dict) -> list[tuple[str, dict]]:
        """Whom `c` can talk to: the presets with a greeting, the people with a dialogue (up, next to them)."""
        out = PC.talk_targets(c, self.chars, self.place_sc, NP.without(self.sc.refs, self.npc_ids), self.grid)
        world = NP.by_id(self.step.chron.world)
        for nid in sorted(self.npc_ids):
            o = next((x for x in self.chars if R.fid(x) == self.sc.refs[nid]), None)
            if world[nid].get("dialogue") and o is not None and PC.up(o) and R.band_between(c, o, self.grid) != "apart":
                out.append((nid, o))
        return out

    def action_talk(self) -> None:
        """`y` in peace: talk to the one next to the highlighted fighter with something to say (the target first)."""
        if not self.sc.peace:
            raise KY.Skip
        c = self.actor
        targets = self.talk_targets(c)
        if R.fid(c) not in self.party or not targets:
            self.notify(NOBODY, severity=WARNING)
            return
        pid, o = next((t for t in targets if R.fid(t[1]) == self.target_id), targets[0])
        if PC.asleep(o):  # a word wakes a sleeper; the talk goes on as usual
            for words in self.wake(pid, o, by_fight=False, fighter=R.fid(c)):
                self.log_strip.log_news(words)
        if pid in self.npc_ids:
            self.start_dialogue(c, pid, o)
            return
        g = PC.greeting(self.place_sc, pid) or {}
        self.open_dialog(Talk(o["name"], g), lambda k: self.talked(R.fid(c), pid, o, g, k))  # type: ignore[arg-type]

    # ------------------------------------------------------------------ sleepers (night-that-matters)
    def preset_of(self, fid: str) -> str | None:
        """The scenario id (a preset's, or an NPC's) of fighter `fid`, or None."""
        return next((p for p, f in self.sc.refs.items() if f == fid), None)

    def wake(self, pid: str, o: dict, *, by_fight: bool, fighter: str | None = None) -> list[str]:
        """Sleeper `o` (scenario id `pid`) woken: their status (a fight's `trade` op), a `wake` entry; its words.

        By a word they get up; by a fight they stay prone and are dazed for a turn (peace.woken()).
        """
        self.session.trade({R.fid(o): PC.woken(R.st(o), by_fight=by_fight)})
        fields: dict = {"preset": pid, "how": W.WOKEN_BY_FIGHT if by_fight else W.WOKEN_BY_TALK}
        if pid in self.npc_ids:
            fields |= {"npc": True, "whom": o["name"]}
        if fighter is not None:
            fields |= {"fighter": fighter, "who": self.by_id(fighter)["name"]}
        row = self.write_peace(W.WAKE, **fields)
        self.refresh_status()
        return W.told(row, None)[0]

    def wake_all(self) -> list[str]:
        """A fight starts in the place: every sleeper woken by it (prone, dazed); the words, one line each."""
        out = []
        for c in list(self.chars):
            pid = self.preset_of(R.fid(c))
            if pid is not None and PC.asleep(c):
                out += self.wake(pid, c, by_fight=True)
        return out

    # ------------------------------------------------------------------ dialogue (npcs-and-shops)
    def start_dialogue(self, c: dict, nid: str, o: dict) -> None:
        """A talk with the NPC `nid` (fighter `o`): its dialogue from the start node."""
        npc = NP.by_id(self.step.chron.world)[nid]
        me = TR.Trader(c.sheet, R.st(c), party=True)
        them = TR.Trader(o.sheet, R.st(o), party=False)
        party = [self.step.chron.name_of(n) for n in self.step.chron.living()]
        self.talk = DL.Talk(self.step.chron, npc, me, them, npc_fid=R.fid(o), party=party, warn=self.warn)
        self.show_node()

    def warn(self, text: str) -> None:
        """A dialogue's warning: in the log and on screen."""
        self.log_line(f"! {text}", "yellow")
        self.notify(text, severity=WARNING)

    def show_node(self) -> None:
        """The talk's node on the talk screen, its choices greyed with their reasons."""
        t = self.talk
        if t is None:
            return
        rows = t.choices()
        node = {"text": t.reply["line"], "choices": [{"text": ch["text"]} for ch, _ in rows]}
        self.open_dialog(Talk(t.npc["name"], node, [why for _, why in rows]), self.dialogue_chosen)  # type: ignore[arg-type]

    def dialogue_chosen(self, k: int | None) -> None:
        """A choice of the dialogue taken: its entry (the statuses that changed, the talk), then what follows."""
        t = self.talk
        if t is None or k is None:
            self.talk = None
            return
        c, played = t.take(k)
        if isinstance(played, str):
            self.notify(played, severity=WARNING)
            self.show_node()
            return
        me, them = self.by_id(R.fid(t.me.sheet)), self.by_id(t.npc_fid)
        if played.moved:
            self.session.trade({R.fid(me): played.fighter, R.fid(them): played.npc})
            seq = self.session.seq
        else:
            seq = self.session.seq + 1  # the narrator's line written next is the talk's fight entry
        row = self.step.chron.peace_do(W.TALK, fight_seq=seq, **t.fields(c, played))
        self.log_line(f'{t.npc["name"]}: "{t.reply["line"]}"', "italic")
        self.log_line(f'{t.me.name}: "{c["text"]}"', "italic")
        for words in W.told(row, None)[0]:
            self.log_strip.log_news(words)
        if played.join:
            self.join_party(t.npc_fid)
        more = t.go_on(c, played)
        self.refresh_status()
        if more:
            self.show_node()
            return
        self.talk = None
        if played.trade:
            self.open_trade(me, them)
        elif played.fight:
            self.attitudes[R.fid(them)] = PC.AGGRESSIVE
            self.brawl(PC.GREETING, fighter=R.fid(me), preset=t.npc["id"])
        else:
            self.show_turn_start()

    def join_party(self, fid: str) -> None:
        """Fighter `fid` (an NPC) joins the party: on its side, played by the player, left with the party."""
        self.party.append(fid)
        if fid not in self.step.names:
            self.step.names.append(fid)
        self.set_side(fid, self.step.side)
        self.attitudes.pop(fid, None)
        self.auto.discard(fid)
        self.step.set_control(fid, "player")
        here = [n for n in self.order if n not in self.party]
        self.order = [n for n in self.order if n in self.party] + here
        self.save_settings()

    def talked(self, fid: str, pid: str, o: dict, g: dict, k: int | None) -> None:
        """The talk closed with choice `k` (None: nothing said): a `talk` entry, then what the choice does."""
        if k is None:
            return
        ch = PC.choices(g)[k]
        who = self.by_id(fid)["name"]
        self.log_line(f'{o["name"]}: "{g.get("text", "")}"', "italic")
        self.log_line(f'{who}: "{ch["text"]}"', "italic")
        self.log_strip.log_news(f"{who} talks to {o['name']}.")
        self.write_peace(W.TALK, fighter=fid, who=who, preset=pid, choice=k)
        then = ch.get("then", PC.END)
        if then == PC.LEAVE:
            self.leave_place()
        elif then == PC.FIGHT:
            self.attitudes[R.fid(o)] = PC.AGGRESSIVE
            self.brawl(PC.GREETING, fighter=fid, preset=pid)
        else:
            self.show_turn_start()

    # ------------------------------------------------------------------ trading
    def trade_partners(self, c: dict) -> list[dict]:
        """Whom party fighter `c` may trade with here (engine/trade.py's rules, this visit's hostility counted)."""
        before = self.step.chron.place_facts(self.step.chron.state["current"]["place"]) or {}
        hostile = TR.hostile_ids(self.chars, self.party, self.sc.refs, before.get("hostile") or [])
        found = TR.partners(c, self.chars, self.party, hostile=hostile, attitudes=self.attitudes, grid=self.grid)
        return [o for o in found if not PC.asleep(o)]  # a sleeper doesn't trade

    def action_trade(self) -> None:
        """`T` in peace: the trade panel with a partner next to the highlighted fighter (the target, or picked)."""
        if not self.sc.peace:
            raise KY.Skip
        c = self.actor
        found = self.trade_partners(c)
        if not found:
            self.notify(NO_TRADER, severity=WARNING)
            return
        pick = next((o for o in found if R.fid(o) == self.target_id), None)
        if pick is not None or len(found) == 1:
            self.open_trade(c, pick or found[0])
            return
        choices = [(o["name"], R.fid(o)) for o in found]
        self.open_dialog(PartnerPick(choices), lambda fid: fid and self.open_trade(c, self.by_id(str(fid))))

    def open_trade(self, c: dict, o: dict) -> None:
        """The trade panel between `c` and `o`, settled when it closes with Enter (a shopkeeper's: at its prices)."""
        a = TR.Trader(c.sheet, R.st(c), party=True)
        b = TR.Trader(o.sheet, R.st(o), party=R.fid(o) in self.party)
        npc = self.npc_of(R.fid(o)) if R.fid(o) not in self.party else None
        if npc is not None and (closed := NP.shop_closed(npc, self.step.chron.state["clock"])) is not None:
            self.notify(closed, severity=WARNING)
            return
        shop = (npc or {}).get("shop")
        haggled = bool(((self.step.chron.state["current"] or {}).get("haggled") or {}).get((npc or {}).get("id")))
        deal = TR.Deal(a, b, NP.Prices.of(shop, haggled=haggled) if shop else None)
        haggle = (lambda: self.haggle(c, npc)) if shop else None
        self.open_dialog(Trade(deal, haggle=haggle), lambda done: done and self.settle_trade(deal, c, o))

    def haggle(self, c: dict, npc: dict) -> tuple[str, NP.Prices | None]:
        """`h` in a shop's panel: the haggle entry written at once; (what to say, the visit's prices when it met)."""
        chron = self.step.chron
        why = chron.why_not({"op": W.HAGGLE, "fighter": R.fid(c), "npc": npc["id"]})
        if why is not None:
            return why, None
        row, why = chron.haggle(R.fid(c), npc["id"], fight_seq=self.session.seq + 1)
        if row is None:
            return why or "", None
        words = W.told(row, None)[0]
        for line in words:
            self.log_strip.log_news(line)
        self.log_line(f"   haggle: {row['roll']} + WIT = {row['total']} vs {row['dc']}", "dim")
        return " ".join(words), NP.Prices.of(npc["shop"], haggled=True) if row["met_dc"] else None

    def settle_trade(self, deal: TR.Deal, c: dict, o: dict) -> None:
        """A closed panel with something moved: one `trade` entry in the fight's log and one in the chronicle."""
        mine, theirs = deal.statuses()
        self.session.trade({R.fid(c): mine, R.fid(o): theirs})
        pid = next((p for p, f in self.sc.refs.items() if f == R.fid(o)), None)
        partner = R.fid(o) if pid is None or R.fid(o) in self.party else pid
        npc = partner in self.npc_ids
        fields = TR.entry_fields(deal, c, o, partner, preset=partner == pid and pid is not None and not npc)
        if npc:
            fields["npc"] = True
        row = self.write_peace(W.TRADE, **fields)
        for words in W.told(row, None)[0]:
            self.log_strip.log_news(words)
        self.refresh_status()
        self.show_turn_start()
        self.update_subtitle()

    # ------------------------------------------------------------------ the fight and the calm
    def brawl(
        self,
        how: str,
        *,
        fighter: str | None = None,
        preset: str | None = None,
        text: str | None = None,
        opening: bool = False,
    ) -> None:
        """A fight breaks out: a `brawl` entry, initiative for everyone present, the peace state left.

        `opening`: the highlighted fighter's action is played next as the opening blow (outside the order, the round
        then starts from the top); else the first turn begins at once.
        """
        fields: dict = {"how": how}
        if fighter is not None:
            fields |= {"fighter": fighter, "who": self.by_id(fighter)["name"]}
        if preset is not None:
            fields["preset"] = preset
        if text:
            fields["text"] = text
        self.write_peace(W.BRAWL, **fields)
        if text:
            self.log_strip.log_news(text)
        for words in self.wake_all():
            self.log_strip.log_news(words)
        self.log_line("A fight breaks out!", "bold red")
        self.sc.peace, self.full = False, False
        self.turn_no = self.kept_turn_no
        self.order, self.init_keys = [], {}
        self.roll_order()
        self.log_line("Order: " + self.order_text())
        self.round_due = False
        if opening and fighter is not None:
            self.opening = True
            self.turn = self.order.index(fighter)
            self.save_settings()
            self.log_line(f"--- The opening blow: {self.actor['name']} ---", "bold")
            self.update_subtitle()
            return
        self.turn = 0
        self.save_settings(sync=False)
        self.update_subtitle()
        self.begin_turn()

    def scenario_tick(
        self, ended_turn: dict | None = None, *, round_started: bool = False, next_up: bool = True
    ) -> bool:
        """The place's own endings instead of the objectives: lost, or calm (back to peace). True when one came."""
        del ended_turn, round_started
        if self.over or self.sc.peace:
            return False
        if PC.lost(self.chars, self.party):
            outcome = {"side": self.step.side, "result": "lose", "type": "last_side", "text": LOST_TEXT}
            self.finish_scenario(outcome, next_up=next_up)
            return True
        if PC.calm(self.chars, self.party, self.step.side, self.sides, self.attitudes):
            self.calm_down()
            return True
        return False

    def place_facts(self) -> dict:
        """The place's facts as the fight leaves them (what it remembered before included; its people never)."""
        before = self.step.chron.place_facts(self.step.chron.state["current"]["place"])
        refs = NP.without(self.sc.refs, self.npc_ids)
        return PC.facts(self.session.state, refs, self.sc.fled, self.party, before)

    def npc_facts(self) -> dict:
        """What became of the place's people, as the fight leaves them (npcs.facts())."""
        return self.step.chron.npc_facts(self.session.state, self.sc.refs, self.sc.fled, self.party)

    def calm_down(self) -> None:
        """The fight calms down: a `calm` entry, the party's fled fighters back by an exit, the peace state."""
        row = self.step.chron.peace_do(W.CALM, facts=self.place_facts(), npcs=self.npc_facts())
        state = self.session.state
        for n in self.party:
            if n in state.present or n not in state.fighters or R.dead_status(state.fighters[n]):
                continue
            status = dict(state.fighters[n])
            status.pop("position", None)
            c = self.session.join(R.load(self.step.chron.sheet_for(n)), status)
            free = [x for x, e in self.grid["cells"].items() if not e["blocks"] and R.occupant(x, self.chars) is None]
            if (cell := self.entry_cell(c, free)) is not None:
                self.session.place(c, cell)
            self.log_line(f"{c['name']} comes back in", "bold magenta")
        self.sc.fled = [n for n in self.sc.fled if n not in self.party]
        for words in W.told(row, None)[0]:
            self.log_strip.log_news(words)
        self.log_strip.narration.write()
        self.enter_peace()

    def record_step(self) -> None:
        """A lost fight in the chronicle, with the place's facts (once)."""
        if self.step.recorded():
            return
        statuses = {n: R.st(self.party_fighter(n)) for n in self.step.names}
        fates = OB.preset_fates(self.sc, dict(self.session.state.fighters))
        self.step.chron.record_place(self.sc.outcome, statuses, fates, facts=self.place_facts(), npcs=self.npc_facts())

    # ------------------------------------------------------------------ leaving
    def on_exit_cell(self) -> bool:
        """A party fighter stands on an exit cell of the place's map."""
        for c in self.chars:
            if R.fid(c) in self.party and (p := R.position(c)) is not None:
                cell = self.grid["cells"].get(tuple(p))
                if cell is not None and "exit" in cell["tags"]:
                    return True
        return False

    def action_leave_place(self) -> None:
        """`L` in peace: the whole party leaves when one of it stands on an exit."""
        if not self.sc.peace:
            raise KY.Skip
        if not self.on_exit_cell():
            self.notify(NO_EXIT, severity=WARNING)
            return
        self.leave_place()

    def leave_place(self) -> None:
        """The party leaves the place: a `leave_place` entry (statuses, facts), back to the map."""
        statuses = {n: R.st(self.party_fighter(n)) for n in self.step.names}
        row = self.step.chron.peace_do(
            W.LEAVE_PLACE, statuses=statuses, facts=self.place_facts(), npcs=self.npc_facts()
        )
        for words in W.told(row, None)[0]:
            self.log_strip.log_news(words)
        self.close()
        if self.ctx is not None:
            self.ctx.exit(CAMPAIGN)

    # ------------------------------------------------------------------ undo
    def peace_mark(self) -> int:
        """The index of the fight log's last entry that began the peace state (-1: none)."""
        entries = self.session.entries
        for i in range(len(entries) - 1, -1, -1):
            e = entries[i]
            if e["op"] == "turn" and (e.get("scenario") or {}).get("peace"):
                return i
        return -1

    def undo_refusal(self) -> str | None:
        """Recorded: refused; in the fight, nothing from before it began (the brawl can't be taken back)."""
        if (why := super().undo_refusal()) is not None:
            return why
        if self.sc.peace:
            return None
        entries, mark = self.session.entries, self.peace_mark()
        acts = [i for i, e in enumerate(entries) if e["op"] == "act"]
        begins = [i for i, e in enumerate(entries[: acts[-1]] if acts else []) if e["op"] == "turn" and e.get("begin")]
        if mark >= 0 and (not begins or begins[-1] < mark):
            return PC.BEGUN
        return None

    def action_undo(self) -> None:
        """`u` in peace: the last move, pick-up, tend or talk taken back (with its chronicle entry)."""
        if not self.sc.peace:
            return super().action_undo()
        if (why := self.undo_refusal()) is not None:
            return self.notify(why, severity=WARNING)
        entries, mark = self.session.entries, self.peace_mark()
        talks = [e["fight_seq"] - 1 for e in self.step.chron.entries if e["op"] in SAID and e.get("fight_seq")]
        found = [i for i in range(mark + 1, len(entries)) if entries[i]["op"] in UNDONE_OPS]
        found += [i for i in talks if mark < i < len(entries) and entries[i]["op"] == "say"]
        idx = max(found, default=None)
        if idx is None:
            fought = any(e["op"] == "act" for e in entries[: max(mark, 0)])
            return self.notify(PC.BEGUN if fought else "Nothing to undo", severity=WARNING)
        n = entries[idx].get("n", idx + 1)
        while len(self.session.entries) > idx:
            self.session.undo()
        chron = self.step.chron
        last = chron.entries[-1] if chron.entries else None
        if last is not None and last["op"] in UNDONE_WITH and last.get("fight_seq", 0) >= n:
            chron.take_back(UNDONE_WITH)
        self.log_line("# Undone: the last thing done in peace", "dim")
        self.notify("Undone")
        self.show_turn_start()
        self.update_subtitle()
        return None

    # ------------------------------------------------------------------ keys
    def key_rows(self) -> list[tuple[str, list[tuple[str, str]]]]:
        """The keys screen's groups: the peaceful place's keys after General, then the save keys."""
        groups = FightPresenter.key_rows(self)
        at = next((i + 1 for i, (name, _) in enumerate(groups) if name == "General"), 0)
        groups.insert(at, (PEACE_GROUP, KY.binding_rows(PEACE_ROWS[:PEACE_KEYS])))
        return PS.with_saves(groups)

    def open_dialog(self, dialog: Presenter, done: Callable[[object], None]) -> None:
        """A dialog over the fight; `done(its answer)`."""
        if self.ctx is not None:
            self.ctx.push(dialog, done)
