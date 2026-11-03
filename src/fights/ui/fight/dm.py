"""The DM menu on the world screen (dm-tools): every DM command with a small form, and the DM's undo.

`M` in the world screen's DM view opens `DMMenuScreen`: a list of the commands (Give, Take, HP, ...) and "Undo DM
entry". Picking a command opens its `DMFormScreen`: its fields (fighters, objects, maps, scenarios, places, NPCs and
arcs picked from lists, a cell from the map cursor, a count, a text), "Hidden" and "Note". Enter (or Do it) builds the
command and hands it to the app (`dm_command()`, which appends it by the DM): a refusal is shown on the form, and
anything appended closes the form and the menu. The engine side is src/fights/engine/dm.py.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, ClassVar

from textual.binding import Binding, BindingType
from textual.containers import Horizontal, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Label, OptionList, Select, Static
from textual.widgets.option_list import Option

from fights.engine import arcs as AR
from fights.engine import dm as DM
from fights.engine import npcs as NP
from fights.engine import resolve as R
from fights.engine import schema as S
from fights.engine import world as W
from fights.ui.ticks import Tick

if TYPE_CHECKING:
    from collections.abc import Callable

    from textual.app import ComposeResult

UNDO = "undo"  # the menu's "Undo DM entry"
DM_CSS = """
DMMenuScreen { align: center middle; }
#dmmenu { width: 40; height: auto; max-height: 24; border: round $warning; }
DMFormScreen { align: center middle; }
#dmform { width: 76; height: auto; max-height: 90%; border: round $warning; background: $surface; padding: 0 1; }
#dmform .dmline { height: auto; }
#dmform Label { width: 14; color: $text-muted; }
#dmform Input { width: 1fr; }
#dmform Select { width: 1fr; }
#dmmsg { height: auto; color: $warning; }
"""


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
            (c["scenario"]["name"], c["path"]) for c in R.scenario_catalog(R.SCENARIOS_PATH) if c["scenario"]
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


class DMMenuScreen(ModalScreen):
    """The DM menu: the DM commands and "Undo DM entry"; Enter picks one (its form), Escape closes."""

    BINDINGS: ClassVar[list[BindingType]] = [Binding("escape", "dismiss", "Close")]
    HELP_GROUP = "DM menu"
    CSS = DM_CSS

    def compose(self) -> ComposeResult:
        """One option per command, then the undo."""
        rows = [Option(label, id=op) for label, op, _ in MENU]
        yield OptionList(*rows, Option("Undo DM entry", id=UNDO), id="dmmenu")

    def on_mount(self) -> None:
        """The list titled and focused."""
        ol = self.query_one("#dmmenu", OptionList)
        ol.border_title = "DM"
        ol.focus()

    def on_option_list_option_selected(self, ev: OptionList.OptionSelected) -> None:
        """A command: its form (the menu closes once it is done); the undo: the DM's last entry taken back."""
        ev.stop()
        if ev.option.id == UNDO:
            self.app.dm_undo()  # type: ignore[attr-defined]
            self.dismiss(result=True)
            return
        label, op, fields = next(m for m in MENU if m[1] == ev.option.id)

        def closed(done: object) -> None:
            if done:
                self.dismiss(result=True)

        self.app.push_screen(DMFormScreen(label, op, fields), closed)


class DMFormScreen(ModalScreen):
    """One DM command's form: its fields, Hidden and Note; Enter or Do it appends it, Escape goes back to the menu."""

    BINDINGS: ClassVar[list[BindingType]] = [Binding("escape", "back", "Back")]
    HELP_GROUP = "DM command"
    CSS = DM_CSS

    def __init__(self, label: str, op: str, fields: tuple[Field, ...]) -> None:
        """The form of command `op` (the menu's `label`) with `fields`."""
        super().__init__()
        self.label, self.op, self.fields = label, op, fields

    def compose(self) -> ComposeResult:
        """A line per field, Hidden and Note, the message, the buttons."""
        chron: W.Chronicle = self.app.chron  # type: ignore[attr-defined]
        cursor = getattr(self.app, "cursor", (0, 0))
        with VerticalScroll(id="dmform"):
            for f in self.fields:
                with Horizontal(classes="dmline"):
                    yield Label(f.label)
                    yield self.widget(chron, f, cursor)
            yield Tick("Hidden (a DM note: never told to the players)", id="dm-hidden", compact=True)
            with Horizontal(classes="dmline"):
                yield Label("note")
                yield Input(id="dm-note", compact=True, tooltip="The DM's own note on the entry")
            yield Static("", id="dmmsg")
            with Horizontal(classes="dmline"):
                yield Button("Do it", id="dm-do", compact=True)
                yield Button("Back", id="dm-back", compact=True)

    @staticmethod
    def widget(chron: W.Chronicle, f: Field, cursor: tuple[int, int]) -> Input | Select:
        """The control of field `f`: a list for a picked kind, else a line of text (a cell starts at the cursor)."""
        wid = f"dm-{f.key}"
        if f.kind in ("count", "number", "text", "cell", "zone"):
            start = {"count": "1", "cell": f"{cursor[0]},{cursor[1]}", "zone": f"{cursor[0]},{cursor[1]}," * 2}
            return Input(start.get(f.kind, "").rstrip(","), id=wid, compact=True)
        opts = options(chron, f.kind)
        value: object = Select.BLANK
        if not f.blank and opts:
            value = opts[0][1]
            if f.kind == "map":
                value = chron.state["at"]["map"]
        return Select(opts, value=value, id=wid, compact=True, allow_blank=f.blank or not opts)

    def on_mount(self) -> None:
        """Titled with the command; the first field focused."""
        box = self.query_one("#dmform", VerticalScroll)
        box.border_title = f"DM: {self.label}"
        if self.fields:
            self.query_one(f"#dm-{self.fields[0].key}").focus()

    def value(self, f: Field) -> object:
        """The field's value as the command takes it, None when blank; a str is a problem to show."""
        w = self.query_one(f"#dm-{f.key}")
        if isinstance(w, Select):
            return None if w.value is Select.BLANK else w.value
        text = w.value.strip()
        if f.kind in ("count", "number"):
            try:
                return int(text)
            except ValueError:
                return Bad(f"{f.label}: a whole number")
        if f.kind in ("cell", "zone"):
            n = 2 if f.kind == "cell" else 2 * 2
            got = _ints(text, n)
            return got if got is not None else Bad(f"{f.label}: {'x,y' if f.kind == 'cell' else 'x1,y1,x2,y2'}")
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
            out["map"] = self.app.chron.state["at"]["map"]  # type: ignore[attr-defined]
        if self.query_one("#dm-hidden", Tick).value:
            out["hidden"] = True
        if note := self.query_one("#dm-note", Input).value.strip():
            out["note"] = note
        return out

    def confirm(self) -> None:
        """The command appended by the DM (the form and the menu close), or its refusal shown."""
        cmd = self.command()
        why = cmd if isinstance(cmd, str) else self.app.dm_command(cmd)  # type: ignore[attr-defined]
        if why:
            self.query_one("#dmmsg", Static).update(why)
            return
        self.dismiss(result=True)

    def on_input_submitted(self, ev: Input.Submitted) -> None:
        """Enter in a line: confirm."""
        ev.stop()
        self.confirm()

    def on_button_pressed(self, ev: Button.Pressed) -> None:
        """Do it, or Back."""
        ev.stop()
        if ev.button.id == "dm-do":
            self.confirm()
        else:
            self.dismiss(result=False)

    def action_back(self) -> None:
        """Escape: back to the menu, nothing done."""
        self.dismiss(result=False)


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
