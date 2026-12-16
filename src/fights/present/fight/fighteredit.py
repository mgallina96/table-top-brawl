"""E: a fighter's state edited by hand in the middle of a fight (a set-up for a test, the narrator's above all).

`FighterEdit` lists the fighters beside a form: HP (with a button per state worth testing), stamina, knockdowns, cell,
what they hold, the grip they are in and the conditions ticked. Apply, or Enter in a field, makes the fighter stand so
(`Session.arrange()`: the rules of it are engine/arrange.py's) and keeps the dialog open for the next one; Esc closes
it with whether anything was changed, and the fight goes on from there (FightLogic.action_edit_fighter()).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from rich.text import Text

from fights.engine import arrange as AR
from fights.engine import resolve as R
from fights.present import events as EV
from fights.present import keys as KY
from fights.present import kit as K
from fights.present.fight.screens import DIALOG, KEYS, LIST_FOCUS, FightDialog, box

if TYPE_CHECKING:
    from fights.present.fight.logic import FightLogic

LABEL = {"width": "12", "color": "$text-muted"}
LINE = {"height": "auto"}
WIDE = {"width": "1fr"}
PRESET = {"width": "auto", "min-width": "6"}  # the seven of them fit on the form's line
HINT = "Edit a fighter: Enter or Apply changes them, Esc closes. The narrator starts afresh after an edit"
GRIPS = {AR.CLINCH: "in a clinch with {}", AR.PINNED: "pinned down by {}", AR.PINS: "pinning {} down"}
HURT, BADLY, BARELY = 0.6, 0.3, 0.1  # the presets' shares of the maximum, each inside its band (resolve.band())
FRESH = "edfresh"
PRESETS = (  # id, label, the HP it writes for a maximum
    (FRESH, "Fresh", lambda top: top),
    ("edhurt", "Hurt", lambda top: max(1, int(top * HURT))),
    ("edbadly", "Badly hurt", lambda top: max(1, int(top * BADLY))),
    ("edbarely", "Barely standing", lambda top: max(1, int(top * BARELY))),
    ("eddown", "Down", lambda _top: 0),
    ("edbrink", "One hit from death", AR.brink),
    ("eddead", "Dead", lambda top: AR.brink(top) - 1),
)


class FighterEdit(FightDialog):
    """E: how a fighter stands, changed by hand."""

    HELP_GROUP = "Edit a fighter"
    MODAL = True
    BINDINGS = (KY.Binding("escape", "close", "Close"), KEYS)
    WHO, HP, STAMINA, KNOCKDOWNS, CELL = "edwho", "edhp", "edstamina", "edknock", "edcell"
    HOLDING, GRIP, CONDS = "edholding", "edgrip", "edconds"
    APPLY, CLOSE = "edapply", "edclose"
    NUMBERS = ((HP, "HP"), (STAMINA, "stamina"), (KNOCKDOWNS, "knockdowns"))

    def __init__(self, fight: FightLogic, who: str) -> None:
        """The dialog over `fight`, on fighter `who` (an id)."""
        super().__init__()
        self.fight = fight
        self.ids = [R.fid(c) for c in fight.chars]
        self.who = who if who in self.ids else self.ids[0]
        self.highlighted[self.WHO] = self.ids.index(self.who)
        self.highlighted[self.CONDS] = 0
        self.changed = False  # something was applied
        self.note = ""
        self.load()
        self.focused = self.WHO

    # ------------------------------------------------------------------ the fighter shown
    @property
    def fighter(self) -> R.Fighter:
        """The fighter the form is on."""
        return self.fight.session.view_scene().by_id[self.who]

    def load(self) -> None:
        """The form's fields as the fighter stands now."""
        e = AR.read(self.fighter)
        self.values[self.HP] = str(e.hp)
        self.values[self.STAMINA] = str(e.stamina)
        self.values[self.KNOCKDOWNS] = str(e.knockdowns)
        self.values[self.CELL] = ",".join(map(str, R.from_cell(e.cell, self.fight.grid))) if e.cell else ""
        self.values[self.HOLDING] = e.holding or K.BLANK
        self.values[self.GRIP] = ":".join(e.grip) if e.grip else K.BLANK
        self.selected[self.CONDS] = [x for x in AR.SETTABLE if x in e.conditions]

    def edit(self) -> AR.Edit:
        """What the form says (ValueError with what can't be read)."""
        nums = {}
        for wid, label in self.NUMBERS:
            try:
                nums[wid] = int(self.values[wid])
            except ValueError:
                msg = f"{label}: a whole number"
                raise ValueError(msg) from None
        cell = None
        if text := self.values[self.CELL].strip():
            try:
                cell = R.parse_cell(text, self.fight.grid)
            except SystemExit as e:
                raise ValueError(str(e)) from None
        holding, grip = self.values[self.HOLDING], self.values[self.GRIP]
        return AR.Edit(
            hp=nums[self.HP],
            stamina=nums[self.STAMINA],
            knockdowns=nums[self.KNOCKDOWNS],
            conditions=frozenset(self.selected[self.CONDS]),
            holding=None if holding == K.BLANK else holding,
            cell=cell,
            grip=None if grip == K.BLANK else tuple(grip.split(":", 1)),
        )

    def apply(self) -> None:
        """The fighter made to stand as the form says, or why they can't."""
        try:
            done = self.fight.session.arrange(self.who, self.edit())
        except ValueError as e:
            self.note = str(e)
            return
        self.load()
        c = self.fighter
        self.note = f"{c['name']}: {self.words(c)}" if done else "Nothing to change"
        if done:
            self.changed = True
            self.fight.log_line(f"# Edited by hand: {self.note}", "dim")
            self.fight.refresh_status()

    @staticmethod
    def words(c: R.Fighter) -> str:
        """How `c` stands, on a line."""
        b = R.band(c)
        conds = [x.replace("_", " ") for x in b["conditions"] if x != b["hp_band"]]
        return ", ".join([f"{b['hp']}/{b['max_hp']} HP", b["hp_band"], *conds])

    # ------------------------------------------------------------------ the view
    def view(self) -> K.Root:
        """The fighters beside the form, the message and the buttons under them."""
        people = K.OptionList(
            id=self.WHO,
            options=tuple(K.Option(i, self.person(i)) for i in self.ids),
            highlighted=self.highlighted.get(self.WHO),
            style={"width": "34"},
            focus_style=LIST_FOCUS,
        )
        return K.Root(
            K.Column(
                K.Static(HINT),
                K.Row(people, self.form(), id="edrow", style={"height": "1fr"}),
                K.Static(Text(self.note), id="edmsg", style={"height": "1", "color": "$warning"}),
                K.Row(
                    K.Button(label="Apply", compact=True, id=self.APPLY),
                    K.Button(label="Close", compact=True, id=self.CLOSE),
                    style=LINE,
                ),
                id="edbox",
                style=box("90%", "90%", **{"max-width": "130"}),
            ),
            style=DIALOG,
        )

    def person(self, fid: str) -> Text:
        """A fighter's line in the list: the name, how they are."""
        c = self.fight.session.view_scene().by_id[fid]
        return Text.assemble(c["name"], (f"  {R.band(c)['hp_band']}", "dim"))

    def form(self) -> K.Column:
        """The fields of the fighter shown."""
        s = R.st(self.fighter)
        top = s["max_hp"]
        hints = {
            self.HP: f"of {top}; down at 0, dead below {AR.brink(top)}",
            self.STAMINA: f"of {s['max_stamina']}",
            self.KNOCKDOWNS: "any at all: badly wounded",
        }
        rows = [
            self.line(
                label,
                K.Input(id=wid, value=self.values[wid], type=K.INTEGER, compact=True, style={"width": "8"}),
                K.Static(hints[wid], style={"color": "$text-muted"}),
            )
            for wid, label in self.NUMBERS
        ]
        buttons = [K.Button(label=label, compact=True, id=pid, style=PRESET) for pid, label, _ in PRESETS]
        rows.insert(1, K.Row(*buttons, id="edpresets", style=LINE))
        rows += [
            self.line("cell", K.Input(id=self.CELL, value=self.values[self.CELL], compact=True, placeholder="X,Y")),
            self.line("holding", self.choice(self.HOLDING, self.objects(), "nothing")),
            self.line("grip", self.choice(self.GRIP, self.grips(), "nobody")),
        ]
        conds = K.SelectionList(
            id=self.CONDS,
            options=tuple(K.Option(x, Text(x.replace("_", " "))) for x in AR.SETTABLE),
            selected=tuple(self.selected[self.CONDS]),
            highlighted=self.highlighted.get(self.CONDS),
            style={"height": "1fr"},
            focus_style=LIST_FOCUS,
        )
        return K.Column(*rows, conds, id="edform", style={"width": "1fr", "padding": "0 1"})

    @staticmethod
    def line(label: str, *controls: K.Component) -> K.Row:
        """A labelled line of the form."""
        return K.Row(K.Static(label, style=LABEL), *controls, style=LINE)

    def choice(self, wid: str, options: list[tuple[str, str]], none: str) -> K.Select:
        """A choice of the form; blank is `none`."""
        return K.Select(
            id=wid,
            options=tuple(options),
            value=self.values[wid],
            prompt=none,
            expanded=self.opened.get(wid, False),
            compact=True,
            style=WIDE,
        )

    def objects(self) -> list[tuple[str, str]]:
        """What they can be given to hold: the common objects, and what they hold now when it isn't one."""
        names = [o["name"] for o in R.common_objects()]
        held = AR.read(self.fighter).holding
        return [(n, n) for n in ([held] if held and held not in names else []) + names]

    def grips(self) -> list[tuple[str, str]]:
        """The grips open to them: each one with each living fighter on a cell next to theirs."""
        me = self.fighter
        out = []
        for o in self.fight.session.view_scene().fighters:
            if o is me or R.fixed(o) or R.clinch_problem(me, o, self.fight.grid) is not None:
                continue
            out += [(words.format(o["name"]), f"{kind}:{R.fid(o)}") for kind, words in GRIPS.items()]
        return out

    # ------------------------------------------------------------------ the events
    def on_highlighted(self, event: EV.Highlighted) -> None:
        """Another fighter highlighted: the form is theirs (what wasn't applied is left behind)."""
        if event.target == self.WHO and event.option and event.option != self.who:
            self.who = event.option
            self.note = ""
            self.load()

    def on_selected(self, event: EV.Selected) -> None:
        """Enter on a fighter: on to their HP."""
        if event.target == self.WHO:
            self.focused = self.HP

    def on_pressed(self, event: EV.Pressed) -> None:
        """Apply, Close, or a preset: its HP written and applied, the rest of the form with it."""
        if event.target == self.CLOSE:
            self.action_close()
            return
        if (hp := next((fn for pid, _, fn in PRESETS if pid == event.target), None)) is not None:
            s = R.st(self.fighter)
            self.values[self.HP] = str(hp(s["max_hp"]))
            if event.target == FRESH:  # nothing left of what was tried before
                self.values[self.STAMINA], self.values[self.KNOCKDOWNS] = str(s["max_stamina"]), "0"
                self.selected[self.CONDS] = []
        self.apply()

    def on_submitted(self, event: EV.Submitted) -> None:
        """Enter in a field: applied."""
        del event
        self.apply()

    def action_close(self) -> None:
        """`escape`: closed, with whether anything was changed."""
        if self.ctx is not None:
            self.ctx.pop(self.changed)

    def leave_field(self) -> None:
        """Esc in a field: closed, as the dialog's Esc."""
        self.action_close()
