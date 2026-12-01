"""The DM menu on the world screen as presenters (dm-tools): every DM command with a small form, and the DM's undo.

`M` in the world screen's DM view opens `DMMenu`: a list of the commands (Give, Take, HP, ...) and "Undo DM entry".
Picking a command opens its `DMForm`: its fields (fighters, objects, maps, scenarios, places, NPCs and arcs picked
from lists, a cell from the map cursor, a count, a text), "Hidden" and "Note". Enter in a field (or Do it) builds the
command and hands it to the world screen (`dm_command()`, which appends it by the DM): a refusal is shown on the
form, and anything appended closes the form and the menu. The engine side is src/fights/engine/dm.py.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

from fights.engine import arcs as AR
from fights.engine import dm as DM
from fights.engine import fightfiles as FF
from fights.engine import npcs as NP
from fights.engine import resolve as R
from fights.engine import schema as S
from fights.engine import world as W
from fights.present import keys as KY
from fights.present import kit as K
from fights.present.presenter import Presenter

if TYPE_CHECKING:
    from collections.abc import Callable

    from fights.present import events as EV

UNDO = "undo"  # the menu's "Undo DM entry"
DIALOG = {"align": "center middle"}
MENU_LIST = {"width": "40", "height": "auto", "max-height": "24", "border": "round $warning"}
FORM_BOX = {
    "width": "76",
    "height": "auto",
    "max-height": "90%",
    "border": "round $warning",
    "background": "$surface",
    "padding": "0 1",
}
LINE = {"height": "auto"}
LABEL = {"width": "14", "color": "$text-muted"}
WIDE = {"width": "1fr"}
NOTE_TOOLTIP = "The DM's own note on the entry"


class DMHost(Protocol):
    """What the DM's dialogs ask of the world screen."""

    chron: W.Chronicle
    cursor: tuple[int, int]

    def dm_command(self, command: dict) -> str | None:
        """Append `command` by the DM: None, or its refusal."""

    def dm_undo(self) -> None:
        """The DM's last entry taken back (or why not, on the message line)."""


@dataclass(frozen=True)
class Field:
    """A form field: the command's key, its label, its kind (what it picks or reads) and whether it may stay blank."""

    key: str
    label: str
    kind: str
    blank: bool = False


FIGHTER = Field("fighter", "fighter", "fighter")
OBJECT = Field("item", "object", "object")
COUNT = Field("count", "count", "count")
DELTA = Field("delta", "change (+/-)", "number")
CELL = Field("cell", "cell x,y", "cell")
# (label, op, fields): the menu's commands, in its order
MENU: tuple[tuple[str, str, tuple[Field, ...]], ...] = (
    ("Give", DM.DM_GIVE, (FIGHTER, OBJECT, COUNT)),
    ("Take", DM.DM_TAKE, (FIGHTER, OBJECT, COUNT)),
    ("HP", DM.DM_HP, (FIGHTER, DELTA)),
    ("Wounds", DM.DM_WOUNDS, (FIGHTER, DELTA)),
    ("Put the party", DM.DM_PUT, (Field("map", "map", "map"), CELL)),
    ("Flag", DM.DM_FLAG, (Field("flag", "flag", "text"), Field("set", "set or clear", "setclear"))),
    (
        "NPC",
        DM.DM_NPC,
        (
            Field("npc", "NPC", "npc"),
            Field("attitude", "attitude", "attitude", blank=True),
            Field("fate", "fate", "fate", blank=True),
            Field("home", "home place", "place", blank=True),
            Field("preset", "home preset", "text", blank=True),
        ),
    ),
    ("Reveal", DM.DM_REVEAL, (Field("entry", "entry", "entry", blank=True), Field("zone", "or zone", "zone"))),
    ("Hide", DM.DM_HIDE, (Field("entry", "entry", "entry", blank=True), Field("zone", "or zone", "zone"))),
    ("Spawn an encounter", DM.DM_SPAWN, (Field("scenario", "scenario", "scenario"),)),
    ("Change a result", DM.DM_RESULT, (Field("history", "fight", "history"), Field("result", "result", "result"))),
    ("Forget a place", DM.DM_FORGET, (Field("place", "place", "place"),)),
    ("Say", DM.DM_SAY, (Field("text", "line", "text"),)),
    (
        "Arc",
        DM.DM_ARC,
        (Field("arc", "arc", "arc"), Field("how", "how", "archow"), Field("go", "to", "node", blank=True)),
    ),
    ("Roaming group out", DM.DM_ROAM_SPAWN, (Field("group", "group", "group"), CELL)),
    ("Move a roaming group", DM.DM_ROAM_MOVE, (Field("token", "token", "token"), CELL)),
    ("Take a roaming group away", DM.DM_ROAM_REMOVE, (Field("token", "token", "token"),)),
)


def options(chron: W.Chronicle, kind: str) -> list[tuple[str, object]]:
    """The choices of a picked field, from the chronicle and its world ((label, value) pairs)."""
    s, world = chron.state, chron.world
    mid = s["at"]["map"]
    pickers: dict[str, Callable[[], list[tuple[str, object]]]] = {
        "fighter": lambda: [(chron.name_of(f), f) for f in chron.living()],
        "object": lambda: [(o["name"], o["name"]) for o in R.common_objects()],
        "map": lambda: [(f"{W.map_name(world, m)} ({m})", m) for m in world["maps"]],
        "npc": lambda: [(n["name"], nid) for nid, n in NP.by_id(world).items()],
        "attitude": lambda: [(a, a) for a in S.ATTITUDES],
        "fate": lambda: [("at home", "none"), *((f, f) for f in DM.FATES)],
        "place": lambda: [(p["name"], pid) for pid, p in world["places"].items()],
        "entry": lambda: [(f"{e['name']} ({m})", eid) for eid, (m, e) in world["entries"].items()],
        "setclear": lambda: [("set", "set"), ("clear", "clear")],
        "scenario": lambda: [
            (c["scenario"]["name"], c["path"])
            for c in sorted(R.scenario_catalog(R.SCENARIOS_PATH), key=FF.scenario_sort_key)
            if c["scenario"]
        ],
        "history": lambda: [
            (f"{k + 1}. {h['name']}: {'won' if h['result'] == W.WIN else 'lost'}", k)
            for k, h in enumerate(s["history"])
        ],
        "result": lambda: [("win", "win"), ("lose", "lose")],
        "arc": lambda: [(a["name"], a["id"]) for a in AR.arcs_of(world)],
        "archow": lambda: [("go to", "go"), ("stall", "stall"), ("resume", "resume")],
        "node": lambda: list(dict.fromkeys((n, n) for a in AR.arcs_of(world) for n in _nodes(a))),
        "group": lambda: [(g["name"], g["id"]) for g in W.groups_of(world, mid)],
        "token": lambda: [(f"{t} ({tok['group']})", t) for t, tok in W.tokens_of(s, mid).items()],
    }
    try:
        return pickers[kind]()
    except SystemExit, OSError, KeyError:
        return []


def _nodes(arc: dict) -> list[str]:
    """An arc's campaign's steps and endings, by id."""
    rec = arc.get("record") or {}
    return [x["id"] for x in [*rec.get("steps", []), *rec.get("endings", [])] if isinstance(x, dict) and x.get("id")]


class Bad(str):
    """A form value that can't be read: what is wrong with it."""

    __slots__ = ()


def _ints(text: str, n: int) -> list[int] | None:
    """`n` whole numbers written with commas ("3,4"), or None."""
    try:
        out = [int(v) for v in text.replace(" ", "").split(",")]
    except ValueError:
        return None
    return out if len(out) == n else None


TYPED = ("count", "number", "text", "cell", "zone")  # the kinds typed in a line (the others picked)


class DMMenu(Presenter):
    """The DM menu: the DM commands and "Undo DM entry"; Enter picks one (its form), Escape closes."""

    HELP_GROUP = "DM menu"
    MODAL = True
    BINDINGS = (KY.Binding("escape", "close", "Close"),)
    LIST = "dmmenu"

    def __init__(self, world: DMHost) -> None:
        """The menu of the world screen `world`."""
        super().__init__()
        self.world = world
        self.highlighted[self.LIST] = 0
        self.focused = self.LIST

    def view(self) -> K.Root:
        """One option per command, then the undo, in a list titled DM."""
        rows = (*(K.Option(op, label) for label, op, _ in MENU), K.Option(UNDO, "Undo DM entry"))
        ol = K.OptionList(id=self.LIST, options=rows, highlighted=self.highlighted.get(self.LIST), style=MENU_LIST)
        return K.Root(K.Pane(title="DM", body=(ol,), classes=""), style=DIALOG)

    def on_selected(self, event: EV.Selected) -> None:
        """A command: its form (the menu closes once it is done); the undo: the DM's last entry taken back."""
        if event.target != self.LIST or self.ctx is None:
            return
        if event.option == UNDO:
            self.world.dm_undo()
            self.ctx.pop(True)
            return
        label, op, fields = next(m for m in MENU if m[1] == event.option)

        def closed(done: object) -> None:
            if done and self.ctx is not None:
                self.ctx.pop(True)

        self.ctx.push(DMForm(self.world, label, op, fields), closed)

    def action_close(self) -> None:
        """Escape: closed, nothing done."""
        if self.ctx is not None:
            self.ctx.pop(None)


class DMForm(Presenter):
    """One DM command's form: its fields, Hidden and Note; Enter or Do it appends it, Escape goes back to the menu."""

    HELP_GROUP = "DM command"
    MODAL = True
    BINDINGS = (KY.Binding("escape", "back", "Back"),)
    HIDDEN = "dm-hidden"
    NOTE = "dm-note"

    def __init__(self, world: DMHost, label: str, op: str, fields: tuple[Field, ...]) -> None:
        """The form of command `op` (the menu's `label`) with `fields`, over the world screen `world`."""
        super().__init__()
        self.world = world
        self.label, self.op, self.fields = label, op, fields
        self.picks: dict[str, dict[str, object]] = {}  # a picked field's values by their text (the choice's values)
        self.labels: dict[str, list[tuple[str, str]]] = {}  # a picked field's (label, value text) rows, by id
        chron, cursor = world.chron, world.cursor
        for f in fields:
            wid = f"dm-{f.key}"
            if f.kind in TYPED:
                start = {"count": "1", "cell": f"{cursor[0]},{cursor[1]}", "zone": f"{cursor[0]},{cursor[1]}," * 2}
                self.values[wid] = start.get(f.kind, "").rstrip(",")
                continue
            opts = options(chron, f.kind)
            self.picks[wid] = {str(v): v for _, v in opts}
            self.labels[wid] = [(lab, str(v)) for lab, v in opts]
            value = K.BLANK
            if not f.blank and opts:
                value = str(chron.state["at"]["map"] if f.kind == "map" else opts[0][1])
            self.values[wid] = value
        self.values[self.NOTE] = ""
        self.focused = f"dm-{fields[0].key}" if fields else None
        self.problem = ""

    def view(self) -> K.Root:
        """A line per field, Hidden and Note, the message, the buttons, in a scroll box."""
        lines: list[K.Component] = [self.line(f.key, f.label, self.control(f)) for f in self.fields]
        lines.append(
            K.Checkbox(
                label="Hidden (a DM note: never told to the players)",
                value=self.ticked(self.HIDDEN),
                compact=True,
                id=self.HIDDEN,
            )
        )
        note = K.Input(
            value=self.values.get(self.NOTE, ""), compact=True, id=self.NOTE, style=WIDE, tooltip=NOTE_TOOLTIP
        )
        lines.append(self.line("note", "note", note))
        lines.append(K.Static(self.problem, id="dmmsg", style={"height": "auto", "color": "$warning"}))
        buttons = (
            K.Button(label="Do it", compact=True, id="dm-do"),
            K.Button(label="Back", compact=True, id="dm-back"),
        )
        lines.append(K.Row(*buttons, id="dmline-buttons", classes="dmline", style=LINE))
        box = K.Pane(title=f"DM: {self.label}", body=tuple(lines), id="dmform", scroll=True, classes="", style=FORM_BOX)
        return K.Root(box, style=DIALOG)

    @staticmethod
    def line(key: str, label: str, control: K.Component) -> K.Row:
        """A labelled line of the form."""
        return K.Row(
            K.Static(label, id=f"dmlabel-{key}", style=LABEL), control, id=f"dmline-{key}", classes="dmline", style=LINE
        )

    def control(self, f: Field) -> K.Component:
        """The control of field `f`: a choice for a picked kind, else a line of text."""
        wid = f"dm-{f.key}"
        if f.kind in TYPED:
            return K.Input(value=self.values.get(wid, ""), compact=True, id=wid, style=WIDE)
        labels = self.labels.get(wid, [])
        return K.Select(
            options=tuple(labels),
            value=self.values.get(wid, K.BLANK),
            allow_blank=f.blank or not labels,
            expanded=self.opened.get(wid, False),
            compact=True,
            id=wid,
            style=WIDE,
        )

    def value(self, f: Field) -> object:
        """The field's value as the command takes it, None when blank; a Bad is a problem to show."""
        wid = f"dm-{f.key}"
        if wid in self.picks:
            got = self.values.get(wid, K.BLANK)
            return None if got == K.BLANK else self.picks[wid].get(got, got)
        text = self.values.get(wid, "").strip()
        if f.kind in ("count", "number"):
            try:
                return int(text)
            except ValueError:
                return Bad(f"{f.label}: a whole number")
        if f.kind in ("cell", "zone"):
            n = 2 if f.kind == "cell" else 2 * 2
            got_ints = _ints(text, n)
            return (
                got_ints if got_ints is not None else Bad(f"{f.label}: {'x,y' if f.kind == 'cell' else 'x1,y1,x2,y2'}")
            )
        return text or None

    def command(self) -> dict | str:
        """The command the form says, or what is wrong with it."""
        out: dict = {"op": self.op}
        for f in self.fields:
            v = self.value(f)
            if isinstance(v, Bad):
                return str(v)
            if v is not None:
                out[f.key] = v
        out = shaped(out)
        if self.op == DM.DM_ROAM_SPAWN or (self.op in (DM.DM_REVEAL, DM.DM_HIDE) and "entry" not in out):
            out["map"] = self.world.chron.state["at"]["map"]
        if self.ticked(self.HIDDEN):
            out["hidden"] = True
        if note := self.values.get(self.NOTE, "").strip():
            out["note"] = note
        return out

    def confirm(self) -> None:
        """The command appended by the DM (the form and the menu close), or its refusal shown."""
        cmd = self.command()
        why = cmd if isinstance(cmd, str) else self.world.dm_command(cmd)
        if why:
            self.problem = why
            return
        if self.ctx is not None:
            self.ctx.pop(True)

    def on_submitted(self, event: EV.Submitted) -> None:
        """Enter in a line: confirm."""
        del event
        self.confirm()

    def on_pressed(self, event: EV.Pressed) -> None:
        """Do it, or Back."""
        if event.target == "dm-do":
            self.confirm()
        elif self.ctx is not None:
            self.ctx.pop(False)

    def leave_field(self) -> None:
        """Esc in a field: back to the menu (Textual's field doesn't take Esc: the screen's binding does)."""
        self.action_back()

    def action_back(self) -> None:
        """Escape: back to the menu, nothing done."""
        if self.ctx is not None:
            self.ctx.pop(False)


def shaped(raw: dict) -> dict:
    """A form's values as the engine's command: a flag's set, an NPC's fate and home, an arc's way, a reveal's zone."""
    out = dict(raw)
    op = out["op"]
    if op == DM.DM_FLAG:
        out["set"] = out.get("set", "set") != "clear"
    elif op == DM.DM_NPC:
        if out.get("fate") == "none":
            out["fate"] = None
        place, preset = out.pop("home", None), out.pop("preset", None)
        if place:
            out["home"] = {"place": place, "preset": preset}
    elif op in (DM.DM_REVEAL, DM.DM_HIDE):
        if out.get("entry"):
            out.pop("zone", None)
    elif op == DM.DM_ARC:
        how = out.pop("how", "go")
        if how != "go":
            out.pop("go", None)
            out["stall"] = how == "stall"
    return out
