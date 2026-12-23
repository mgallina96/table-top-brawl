"""N: what the narrator tells, picked in one panel (llm-narration).

`NarratePanel` lists what a passage can be about (narrate.Offer: the turns not told yet, no turn, the last passage
again, any one turn) beside a form: the finisher of each kill in those turns, an aftermath (who does what to which of
the dead) and an autopsy, of the aftermath's body when there is one. The form starts afresh on every offer, or as a
passage already told was asked. Under them, the model asked: a change holds for the rest of the fight. The panel
opens with the focus on its Narrate button, so Enter tells the first offer at once. Only that button gives the offer
with its narrator.Choices: a click or Enter on the list picks what to tell, and Enter there or in a field goes to the
button. Esc closes with None. Nothing here changes the fight: an aftermath is the
story's alone.
"""

from __future__ import annotations

import dataclasses
import random
from collections.abc import Mapping
from typing import TYPE_CHECKING

from rich.text import Text

from fights.engine import llm as LLM
from fights.engine import narrator as NR
from fights.engine import resolve as R
from fights.engine import settings as SET
from fights.engine.session import TELL_OP, ReplayError
from fights.present import events as EV
from fights.present import keys as KY
from fights.present import kit as K
from fights.present.fight.screens import DIALOG, KEYS, LIST_FOCUS, FightDialog, box

if TYPE_CHECKING:
    from fights.present.fight.logic import FightLogic
    from fights.present.fight.narrate import Offer

HINT = (
    "Enter tells what is highlighted; pick another with up and down or a click. Tab goes through the form, Esc closes"
)
HEAD = {"color": "$text-muted"}
LINE = {"height": "auto"}
LABEL = {"width": "12", "color": "$text-muted"}
WIDE = {"width": "1fr"}
CHANCE, NO_FINISHER, INVENTED, CUSTOM, IDEA = "chance", "none", "invent", "custom", "idea-"  # a kill's finishers
FINISHER_HINT = "tears the throat out with its teeth"
AFTERMATH_HINT = "feeds on what is left of the belly"
LEFT_OUT = "The turns since the last passage ({}) stay untold: pick them instead to have them told first"
NOTHING = "Tick an aftermath or an autopsy: there is no turn to tell"
NO_TEXT = "Write what happens in the aftermath"
NO_CUSTOM = "Write the finisher of {}, or pick another"


class NarratePanel(FightDialog):
    """N: what is told, and the finishers, the aftermath and the autopsy that go with it."""

    HELP_GROUP = "Narrate"
    MODAL = True
    BINDINGS = (
        KY.Binding("escape", "cancel", "Close"),
        KY.Binding("up", "pick(-1)", "What to tell", show=False),  # from the Narrate button, without going to the list
        KY.Binding("down", "pick(1)", "What to tell", show=False),
        KEYS,
    )
    FILTER, LIST, FINISHER, OWN = "nrfilter", "nrlist", "nrfin", "nrown"  # FINISHER and OWN: one per kill (a number)
    AFTER, WHO, BODY, TEXT = "nrafter", "nrwho", "nrbody", "nrtext"
    AUTOPSY, WHOSE = "nrautopsy", "nrwhose"
    GO, CLOSE, MODEL = "nrgo", "nrclose", "nrmodel"

    def __init__(self, fight: FightLogic, offers: list[Offer]) -> None:
        """The panel over `fight`, on the first of `offers`."""
        super().__init__()
        self.fight = fight
        self.offers = offers
        self.shown = list(offers)
        self.values[self.FILTER] = ""
        self.highlighted[self.LIST] = 0
        self.note = ""
        self.values[self.MODEL] = fight.teller.provider().model
        self.models = tuple(dict.fromkeys((*LLM.MODELS, self.values[self.MODEL])))
        self.load(offers[0])
        self.focused = self.GO

    # ------------------------------------------------------------------ what the form is on
    def load(self, offer: Offer) -> None:
        """The form for `offer`: its kills, the dead and the ones who can act then, and what was picked for it."""
        self.offer = offer
        session, chosen = self.fight.session, offer.choices
        self.note = ""
        self.kills: tuple[NR.Kill, ...] = ()
        self.states: dict[str, str] = {}
        self.dead: dict[str, str] = {}  # id -> name
        self.able: dict[str, str] = {}
        try:
            state = NR.state_at(session, offer.win)
            self.kills = NR.kills(session, offer.win.picks, NR.outcomes(session, offer.win.picks))
        except (ReplayError, SystemExit) as e:  # SystemExit: a malformed finishers file
            self.note = str(e)
            state = session.state
        scene = state.scene()
        self.states = NR.states_of(state)
        self.dead = {R.fid(c): c["name"] for c in scene if R.dead(c)}
        self.able = {R.fid(c): c["name"] for c in scene if R.can_act(c) and not R.fixed(c)}
        for n, kill in enumerate(self.kills):
            self.load_finisher(n, kill, chosen.finishers)
        after = chosen.aftermath
        if after is not None and (after.target not in self.dead or after.who not in self.able):
            after = None
        self.selected[self.AFTER] = [] if after is None else [self.AFTER]
        self.values[self.TEXT] = self.fight.teller.after if after is None else after.text
        self.values[self.BODY] = self.first_body() if after is None else after.target
        self.values[self.WHO] = self.first_doer() if after is None else after.who
        looked = chosen.autopsy if chosen.autopsy in self.states else None
        self.selected[self.AUTOPSY] = [] if looked is None else [self.AUTOPSY]
        self.values[self.WHOSE] = looked or next(iter(self.dead), next(iter(self.states), K.BLANK))
        if looked is None and self.values[self.BODY] in self.dead:
            self.values[self.WHOSE] = self.values[self.BODY]

    def load_finisher(self, n: int, kill: NR.Kill, chosen: tuple[NR.Finisher, ...] | None) -> None:
        """Kill `n`'s finisher: the one of `chosen` made for it, or none; the setting's chance with nothing chosen."""
        had = next(
            (f for f in chosen or () if (f.killer, f.victim, f.action) == (kill.killer, kill.victim, kill.action)), None
        )
        ideas = [text for _, text in self.ideas(kill)]
        value, own = CHANCE if chosen is None else NO_FINISHER, self.fight.teller.custom
        if had is not None and had.idea is None:
            value = INVENTED
        elif had is not None and had.idea in ideas:
            value = self.ideas(kill)[ideas.index(had.idea)][0]
        elif had is not None:
            value, own = CUSTOM, str(had.idea)
        self.values[f"{self.FINISHER}{n}"], self.values[f"{self.OWN}{n}"] = value, own

    @staticmethod
    def ideas(kill: NR.Kill) -> list[tuple[str, str]]:
        """The finisher ideas `kill` could take: (option, text)."""
        return [
            (f"{IDEA}{n}", str(i["text"])) for n, i in enumerate(kill.ideas) if isinstance(i, Mapping) and i.get("text")
        ]

    def first_body(self) -> str:
        """The body an aftermath starts on: the last kill's, else the one the last aftermath was on, else any."""
        last = next((k.victim_id for k in reversed(self.kills) if k.victim_id in self.dead), None)
        entries = self.fight.session.entries
        told = (a.target for e in reversed(entries) if e["op"] == TELL_OP and (a := NR.choices_of(e).aftermath))
        return last or next((t for t in told if t in self.dead), next(iter(self.dead), K.BLANK))

    def first_doer(self) -> str:
        """Who an aftermath on the body picked starts with: its killer when they can act, else the first who can."""
        body = self.values[self.BODY]
        killer = next((k.killer_id for k in self.kills if k.victim_id == body), None)
        if killer is None and body in self.dead:
            killer = NR.killer_of(self.fight.session, body)
        return killer if killer in self.able else next(iter(self.able), K.BLANK)

    def ticked(self, wid: str) -> bool:
        """Whether tick box `wid` is ticked."""
        return bool(self.selected.get(wid))

    @property
    def aftermath(self) -> bool:
        """Whether an aftermath is asked for (there must be a body, and someone to act on it)."""
        return self.ticked(self.AFTER) and bool(self.dead and self.able)

    # ------------------------------------------------------------------ what it gives
    def choices(self) -> NR.Choices:
        """What the form says (ValueError with what is missing)."""
        finishers: list[NR.Finisher] = []
        left: set[tuple[str, str, str]] = set()  # the kills left to the setting's chance
        for n, k in enumerate(self.kills):
            value = self.values[f"{self.FINISHER}{n}"]
            idea = dict(self.ideas(k)).get(value)
            if value == CUSTOM:
                if not (idea := self.values[f"{self.OWN}{n}"].strip()):
                    raise ValueError(NO_CUSTOM.format(k.victim))
                self.fight.teller.custom = idea
            if value == CHANCE:
                left.add((k.killer, k.victim, k.action))
            elif value != NO_FINISHER:
                finishers.append(NR.Finisher(k.killer, k.victim, k.action, idea))
        after = None
        if self.aftermath:
            if not (text := self.values[self.TEXT].strip()):
                raise ValueError(NO_TEXT)
            self.fight.teller.after = text
            after = NR.Aftermath(self.values[self.WHO], self.values[self.BODY], text)
        looked = None
        if self.ticked(self.AUTOPSY):
            looked = self.values[self.WHOSE] if after is None else after.target
        if self.offer.win.still and after is None and looked is None:
            raise ValueError(NOTHING)
        if len(left) == len({(k.killer, k.victim, k.action) for k in self.kills}):
            return NR.Choices(None, after, looked)  # rolled as the request is built (none, with no kill)
        return NR.Choices((*finishers, *self.rolled(left)), after, looked)

    def rolled(self, left: set[tuple[str, str, str]]) -> list[NR.Finisher]:
        """The kills `left` to the setting's chance that it makes finishers, beside those picked by hand."""
        if not left:
            return []
        session, picks = self.fight.session, self.offer.win.picks
        made, _ = NR.finishers(session, picks, NR.outcomes(session, picks), SET.finisher_chance(), random.random)
        return [f for f in made if (f.killer, f.victim, f.action) in left]

    def ask(self) -> None:
        """Closed with the offer and what was picked for it, or why it can't be asked."""
        if not self.shown:
            return
        try:
            picked = dataclasses.replace(self.offer, choices=self.choices())
        except ValueError as e:
            self.note = str(e)
            return
        self.fight.teller.use_model(self.values[self.MODEL])
        if self.ctx is not None:
            self.ctx.pop(picked)

    # ------------------------------------------------------------------ the view
    def view(self) -> K.Root:
        """What can be told beside the form, the message and the buttons under them."""
        offers = K.Column(
            K.Input(id=self.FILTER, value=self.values[self.FILTER], placeholder="filter: turn 12, a name"),
            K.OptionList(
                id=self.LIST,
                options=tuple(K.Option(o.id, Text(o.label)) for o in self.shown),
                highlighted=self.highlighted.get(self.LIST),
                style={"height": "1fr"},
                focus_style=LIST_FOCUS,
            ),
            style={"width": "1fr"},
        )
        return K.Root(
            K.Column(
                K.Static(HINT),
                K.Row(offers, self.form(), id="nrrow", style={"height": "1fr"}),
                K.Static(Text(self.note), id="nrmsg", style={"height": "auto", "color": "$warning"}),
                self.line("model", self.choice(self.MODEL, [(m.removeprefix("claude-"), m) for m in self.models])),
                K.Row(
                    K.Button(label="Narrate", variant="primary", id=self.GO),
                    K.Button(label="Close", id=self.CLOSE),
                    style=LINE,
                ),
                id="nrbox",
                style=box("90%", "80%", **{"max-width": "160"}),
            ),
            style=DIALOG,
        )

    def form(self) -> K.Pane:
        """The finishers (only with a kill), the aftermath (only with a body), the autopsy; it scrolls."""
        rows: list[K.Component] = []
        if self.offer.win.still and self.offer.win.earlier:
            rows.append(K.Static(LEFT_OUT.format(self.offer.win.earlier), id="nrleft", style=HEAD))
        for n, k in enumerate(self.kills):
            rows += self.finisher(n, k)
        if self.dead and self.able:
            rows.append(
                K.Checkbox(
                    id=self.AFTER, label="Aftermath: something done to a body", value=self.aftermath, compact=True
                )
            )
        if self.aftermath:
            rows += [
                self.line("who", self.choice(self.WHO, [(name, i) for i, name in self.able.items()])),
                self.line("does it to", self.choice(self.BODY, [(name, i) for i, name in self.dead.items()])),
                K.Input(id=self.TEXT, value=self.values[self.TEXT], placeholder=AFTERMATH_HINT),
            ]
        rows.append(
            K.Checkbox(
                id=self.AUTOPSY,
                label="Autopsy: how a body looks now, wound by wound",
                value=self.ticked(self.AUTOPSY),
                compact=True,
            )
        )
        if self.ticked(self.AUTOPSY):
            rows.append(self.line("of", self.looked_at()))
        return K.Pane(id="nrform", body=tuple(rows), scroll=True, classes="", style={"width": "1fr", "padding": "0 1"})

    def finisher(self, n: int, k: NR.Kill) -> list[K.Component]:
        """Kill `n`'s lines: who kills whom, its finisher and, for one of the player's own, its field."""
        options = [
            (f"By chance ({SET.finisher_chance():g}%)", CHANCE),
            ("No finisher", NO_FINISHER),
            ("One the narrator invents", INVENTED),
            ("Write your own", CUSTOM),
            *((text, option) for option, text in self.ideas(k)),
        ]
        out: list[K.Component] = [
            K.Static(Text(f"{k.killer} kills {k.victim} with {k.action}"), style=HEAD),
            self.line("finisher", self.choice(f"{self.FINISHER}{n}", options)),
        ]
        if self.values[f"{self.FINISHER}{n}"] == CUSTOM:
            own = f"{self.OWN}{n}"
            out.append(K.Input(id=own, value=self.values[own], placeholder=FINISHER_HINT))
        return out

    def looked_at(self) -> K.Component:
        """Whose autopsy: the aftermath's body when there is one, else anyone's, the dead first."""
        if self.aftermath:
            return K.Static(Text(f"{self.dead[self.values[self.BODY]]}, the aftermath's body"), id="nrsame")
        return self.choice(self.WHOSE, [(said, i) for i, said in self.states.items()])

    @staticmethod
    def line(label: str, control: K.Component) -> K.Row:
        """A labelled line of the form."""
        return K.Row(K.Static(label, style=LABEL), control, style=LINE)

    def choice(self, wid: str, options: list[tuple[str, str]]) -> K.Select:
        """A choice of the form."""
        return K.Select(
            id=wid,
            options=tuple(options),
            value=self.values[wid],
            allow_blank=False,
            expanded=self.opened.get(wid, False),
            compact=True,
            style=WIDE,
        )

    # ------------------------------------------------------------------ the events
    def on_highlighted(self, event: EV.Highlighted) -> None:
        """Another thing to tell: the form is its own."""
        if event.target == self.LIST and event.option and event.option != self.offer.id:
            self.load(next(o for o in self.offers if o.id == event.option))

    def on_changed(self, event: EV.Changed) -> None:
        """The filter: the list follows it. A finisher of one's own: on to its field. Another body: its killer acts."""
        if event.target == self.FILTER:
            text = event.value.lower()
            self.shown = [o for o in self.offers if text in o.label.lower()]
            at = next((n for n, o in enumerate(self.shown) if o.id == self.offer.id), 0 if self.shown else None)
            self.highlighted[self.LIST] = at
            if at is not None and self.shown[at].id != self.offer.id:
                self.load(self.shown[at])
        elif event.target.startswith(self.FINISHER) and event.value == CUSTOM:
            self.focused = self.OWN + event.target.removeprefix(self.FINISHER)
        elif event.target == self.BODY:
            self.values[self.WHO] = self.first_doer()

    def on_toggled(self, event: EV.Toggled) -> None:
        """The aftermath ticked: on to what happens."""
        if event.target == self.AFTER and event.on:
            self.focused = self.TEXT

    def on_selected(self, event: EV.Selected) -> None:
        """Enter or a click on something to tell: it is picked, not asked for; on to the button that asks."""
        if event.target == self.LIST:
            self.focused = self.GO

    def on_submitted(self, event: EV.Submitted) -> None:
        """Enter in a field: on to the button that asks."""
        del event
        self.focused = self.GO

    def on_pressed(self, event: EV.Pressed) -> None:
        """Narrate or Close."""
        if event.target == self.GO:
            self.ask()
        elif event.target == self.CLOSE:
            self.action_cancel()

    def action_pick(self, step: int) -> None:
        """`up` and `down` outside the list: the thing to tell before or after, the focus staying."""
        at = self.highlighted.get(self.LIST)
        if at is not None and self.shown:
            to = max(0, min(len(self.shown) - 1, at + step))
            self.highlighted[self.LIST] = to
            if self.shown[to].id != self.offer.id:
                self.load(self.shown[to])

    def action_cancel(self) -> None:
        """`escape`: closed, nothing asked."""
        if self.ctx is not None:
            self.ctx.pop(None)

    def leave_field(self) -> None:
        """Esc in a field: closed, as the dialog's Esc."""
        self.action_cancel()
