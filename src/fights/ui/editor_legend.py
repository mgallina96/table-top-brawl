"""The map form's legend dialog (editor.py): one legend entry's cell effects, spent name and light.

The map form's legend dialog (editor.py): one legend entry's cell effects (traps, hazards), its spent name and its
light, edited as rows instead of JSON. Apply returns the entry with only the touched keys changed; the schema's messages
for the entry show in the dialog and block Apply.
"""

from __future__ import annotations

import copy
from typing import ClassVar, TYPE_CHECKING

from rich.text import Text
from textual.binding import Binding, BindingType
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Checkbox, Input, Label, Select, Static

from fights.engine import schema as S
from fights.engine.vocab import CONDITIONS, EFFECT_WHEN, STATS
from fights.ui.editor_dialogs import CondList, Tick

if TYPE_CHECKING:
    from textual.app import ComposeResult

STAT_SPECS = list(STATS) + [f"{a}|{b}" for i, a in enumerate(STATS) for b in STATS[i + 1 :]]
DETAIL_KEYS = ("effects", "spent_name", "light", "light_color")  # what the dialog edits
EFFECT_ORDER = ("when", "check", "conditions", "damage", "text", "once", "avoid_text")


def effect_canon(x: object) -> dict | object:
    """An effect as the dialog reads it back (keys in EFFECT_ORDER, defaults left out): equal means untouched."""
    if not isinstance(x, dict):
        return x
    out = {}
    for k in EFFECT_ORDER:
        v = x.get(k)
        if k == "conditions":
            v = [c["cond"] if isinstance(c, dict) and set(c) == {"cond"} else c for c in v or []] or None
        if k == "once":
            v = True if v else None
        if v is not None and v != "":
            out[k] = v
    out.update({k: v for k, v in x.items() if k not in EFFECT_ORDER})  # unknown keys ride along (the schema says)
    return out


class EffectRow(Vertical):
    """One cell effect: when, an optional check, conditions, damage, text, once and avoid text, and a remove button.

    One cell effect: when, an optional check (stat and DC), conditions (no margin: no roll decides them), damage, text,
    once and avoid text, and a remove button.
    """

    def __init__(self, effect: dict | None = None) -> None:
        """Set up the row for `effect` (None: a new, empty one)."""
        super().__init__(classes="effectrow")
        e = effect if isinstance(effect, dict) else {}
        self.effect = e
        self.gone = False
        chk = e.get("check") if isinstance(e.get("check"), dict) else {}
        when = e.get("when")
        self.when = Select(
            [(w, w) for w in EFFECT_WHEN] + ([(str(when), when)] if when and when not in EFFECT_WHEN else []),
            value=when if when else EFFECT_WHEN[0],
            allow_blank=False,
            compact=True,
            classes="ewhen",
            tooltip="enter: they step onto it on their own turn; stay: they end their own turn on it; "
            "shoved: they are pushed or dragged onto it",
        )
        stat = chk.get("stat")
        self.stat = Select(
            [(s, s) for s in STAT_SPECS] + ([(str(stat), stat)] if stat and stat not in STAT_SPECS else []),
            value=stat if stat else Select.NULL,
            prompt="no check",
            compact=True,
            classes="estat",
            tooltip="a check: d10 + this stat meeting the DC avoids it (empty: no check)",
        )
        self.dc = Input(
            str(chk.get("dc", "")),
            placeholder="DC",
            type="integer",
            compact=True,
            classes="edc",
            tooltip="the check's difficulty",
        )
        self.conds = CondList(tuple(CONDITIONS), rolled=False)
        self.damage = Input(
            str(e.get("damage", "") or ""),
            placeholder="no damage (1d4)",
            compact=True,
            classes="edamage",
            tooltip="damage dice (NdS)",
        )
        self.text = Input(
            str(e.get("text", "") or ""),
            placeholder="what the narrator says (no digits)",
            compact=True,
            classes="etext",
            tooltip="what the narrator hears when it applies",
        )
        self.once = Tick(
            "once (a trap)",
            bool(e.get("once")),
            compact=True,
            tooltip="spent on a cell the first time it triggers there, check met or not",
        )
        self.avoid = Input(
            str(e.get("avoid_text", "") or ""),
            placeholder="when the check is met (jumps clear)",
            compact=True,
            classes="eavoid",
            tooltip="what the narrator hears when a trap's check is met",
        )

    def compose(self) -> ComposeResult:
        """The effect's lines: when, check and once; damage and text; conditions; avoid text."""
        with Horizontal(classes="eline"):
            yield Label("when", classes="elabel")
            yield self.when
            yield self.stat
            yield self.dc
            yield self.once
            yield Button("x", classes="edel", compact=True, tooltip="remove this effect")
        with Horizontal(classes="eline"):
            yield Label("does", classes="elabel")
            yield self.damage
            yield self.text
        with Horizontal(classes="eline elist"):
            yield Label("conditions", classes="elabel")
            yield self.conds
        with Horizontal(classes="eline"):
            yield Label("avoided", classes="elabel")
            yield self.avoid

    def on_mount(self) -> None:
        """The row is mounted: its conditions filled in."""
        self.conds.set_value(self.effect.get("conditions") if isinstance(self.effect.get("conditions"), list) else [])

    def read(self) -> dict:
        """The effect in file terms (keys in EFFECT_ORDER, defaults and empties left out).

        The effect in file terms (keys in EFFECT_ORDER, defaults and empties left out); a half-typed DC is no DC yet.
        """
        out = {"when": self.when.value}
        try:
            dc = int(self.dc.value) if self.dc.value.strip() else None
        except ValueError:
            dc = None
        if not self.stat.is_blank() or dc is not None:
            out["check"] = {"stat": None if self.stat.is_blank() else self.stat.value, "dc": dc}
        if conds := self.conds.value():
            out["conditions"] = conds
        for key, w in (("damage", self.damage), ("text", self.text)):
            if w.value.strip():
                out[key] = w.value.strip()
        if self.once.value:
            out["once"] = True
        if self.avoid.value.strip():
            out["avoid_text"] = self.avoid.value.strip()
        out.update({k: v for k, v in self.effect.items() if k not in EFFECT_ORDER})
        return out


class LegendDetailScreen(ModalScreen[dict | None]):
    """A legend entry's effects, spent_name, light and light_color.

    Dismissed with the whole new entry (only the keys whose value changed are rewritten; the others are the entry's
    own), or None (Cancel, Esc). The schema's messages for the entry show live; Apply is refused while there is one.
    """

    DEFAULT_CSS = """
    LegendDetailScreen { align: center middle; }
    LegendDetailScreen #ldbox { width: 104; height: auto; max-height: 90%; border: thick $primary;
                                background: $surface; padding: 0 1; }
    LegendDetailScreen #ld-effects { height: auto; max-height: 32; }
    LegendDetailScreen .effectrow { height: auto; border: round $secondary; margin-bottom: 1; }
    LegendDetailScreen .eline { height: auto; }
    LegendDetailScreen .elabel { width: 11; color: $text-muted; }
    LegendDetailScreen .ewhen { width: 14; }
    LegendDetailScreen .estat { width: 16; margin-left: 1; }
    LegendDetailScreen .edc { width: 8; margin-left: 1; }
    LegendDetailScreen .eline Tick { width: 18; margin-left: 1; }
    LegendDetailScreen .edamage { width: 18; }
    LegendDetailScreen .etext { width: 1fr; margin-left: 1; }
    LegendDetailScreen .eavoid { width: 1fr; }
    LegendDetailScreen .condrow { height: 1; }
    LegendDetailScreen .condrow Select { width: 22; }
    LegendDetailScreen .condrow Input.small { width: 12; margin-left: 1; }
    LegendDetailScreen .condrow Button { margin-left: 1; min-width: 3; }
    LegendDetailScreen .condlist { width: 1fr; height: auto; }
    LegendDetailScreen .ldline { height: auto; margin-top: 1; }
    LegendDetailScreen .ldline Label { width: 13; color: $text-muted; }
    LegendDetailScreen .ldline Input { width: 1fr; }
    LegendDetailScreen #ld-light { width: 10; }
    LegendDetailScreen #ld-color { width: 14; margin-left: 2; }
    LegendDetailScreen #ld-swatch { width: 6; margin-left: 1; }
    LegendDetailScreen #ld-errors { color: $error; height: auto; }
    LegendDetailScreen #ld-buttons { height: auto; margin-top: 1; }
    LegendDetailScreen #ld-buttons Button { margin-right: 2; }
    """
    BINDINGS: ClassVar[list[BindingType]] = [Binding("escape", "cancel", "Cancel")]

    def __init__(self, glyph: str, entry: dict) -> None:
        """Set up the dialog for the legend entry `entry` of `glyph` (a copy is edited)."""
        super().__init__()
        self.glyph, self.entry = glyph, copy.deepcopy(entry)

    def compose(self) -> ComposeResult:
        """The heading, a row per effect, the spent name and light fields, the errors and the buttons."""
        e = self.entry
        with Vertical(id="ldbox"):
            yield Static(
                Text.assemble(
                    (f"`{self.glyph}` {e.get('name', '?')}", "bold"),
                    ": what the cell does, its name once spent, its light (Apply writes it, one "
                    "undo step; nothing is saved before ctrl+s)",
                )
            )
            with VerticalScroll(id="ld-effects"):
                for x in e.get("effects") if isinstance(e.get("effects"), list) else []:
                    yield EffectRow(x)
                yield Button("+ add effect", id="ld-add", compact=True, tooltip="a new effect (when they enter)")
            with Horizontal(classes="ldline"):
                yield Label("spent name")
                yield Input(
                    str(e.get("spent_name", "") or ""),
                    placeholder="the cell's name once every 'once' effect is spent (a sprung trap)",
                    id="ld-spent",
                    compact=True,
                )
            with Horizontal(classes="ldline"):
                yield Label("light")
                yield Input(
                    "" if e.get("light") is None else str(e["light"]),
                    placeholder="no light",
                    type="integer",
                    id="ld-light",
                    compact=True,
                    tooltip=f"it lights the cells it sees within this many cells (1-{S.LIGHT_MAX}); drawn "
                    "only, no rule",
                )
                yield Input(
                    str(e.get("light_color", "") or ""),
                    placeholder="#rrggbb",
                    id="ld-color",
                    compact=True,
                    tooltip="the light's colour (empty: the default warm light)",
                )
                yield Static(id="ld-swatch")
            yield Static("", id="ld-errors")
            with Horizontal(id="ld-buttons"):
                yield Button("Apply", id="ld-apply", variant="primary")
                yield Button("Cancel", id="ld-cancel")

    def on_mount(self) -> None:
        """The dialog opens: the entry checked."""
        self.check()

    def rows(self) -> list[EffectRow]:
        """The effect rows not removed."""
        return [r for r in self.query(EffectRow) if not r.gone]

    def result(self) -> dict:
        """The entry with the dialog's values: a key whose value reads back as loaded keeps its own form."""
        e = copy.deepcopy(self.entry)
        self._apply_effects(e)
        spent = self.query_one("#ld-spent", Input).value.strip() or None
        if spent != (e.get("spent_name") or None):
            if spent:
                e["spent_name"] = spent
            else:
                e.pop("spent_name", None)
        self._apply_light(e)
        color = self.query_one("#ld-color", Input).value.strip() or None
        if color != e.get("light_color"):
            if color is None:
                e.pop("light_color", None)
            else:
                e["light_color"] = color
        return e

    def _apply_effects(self, e: dict) -> None:
        """result()'s effects: the rows' into `e` when they differ from the loaded ones."""
        old = e.get("effects") if isinstance(e.get("effects"), list) else []
        new = []
        for r in self.rows():  # an untouched effect keeps its own key order
            x = r.read()
            new.append(copy.deepcopy(r.effect) if r.effect and effect_canon(r.effect) == x else x)
        if old != new:
            if new:
                e["effects"] = new
            else:
                e.pop("effects", None)

    def _apply_light(self, e: dict) -> None:
        """result()'s light: the field's into `e` when it differs (a bad number keeps the loaded one)."""
        try:
            light = (
                int(self.query_one("#ld-light", Input).value)
                if self.query_one("#ld-light", Input).value.strip()
                else None
            )
        except ValueError:
            light = e.get("light")
        if light != e.get("light"):
            if light is None:
                e.pop("light", None)
            else:
                e["light"] = light

    def problems(self) -> list[str]:
        """The schema's messages for the entry as the dialog has it now."""
        return S.errors(S.LegendEntry, self.result())

    def check(self) -> list[str]:
        """Show the schema's messages and the light colour's swatch; returns the messages."""
        found = self.problems()
        self.query_one("#ld-errors", Static).update("\n".join(found))
        color = self.query_one("#ld-color", Input).value.strip()
        swatch = self.query_one("#ld-swatch", Static)
        swatch.update(Text("    ", style=f"on {color}") if S.COLOUR.fullmatch(color) else Text(""))
        return found

    def on_input_changed(self, ev: Input.Changed) -> None:
        """A field changed: the entry checked again (kept in the dialog)."""
        ev.stop()
        self.check()

    def on_select_changed(self, ev: Select.Changed) -> None:
        """A select changed: the entry checked again (kept in the dialog)."""
        ev.stop()
        self.check()

    def on_checkbox_changed(self, ev: Checkbox.Changed) -> None:
        """A tick changed: the entry checked again (kept in the dialog)."""
        ev.stop()
        self.check()

    def on_cond_list_removed(self, ev: CondList.Removed) -> None:
        """A condition row removed: the entry checked again."""
        ev.stop()
        self.check()

    def on_button_pressed(self, ev: Button.Pressed) -> None:
        """A button: remove an effect, add one, Apply (refused while there is a message) or Cancel."""
        if ev.button.has_class("edel"):
            ev.stop()
            row = next(a for a in ev.button.ancestors if isinstance(a, EffectRow))
            row.gone = True
            row.remove()
            self.call_after_refresh(self.check)
            return
        if ev.button.has_class("add") or ev.button.has_class("del"):  # a CondList's own (it handles them)
            return
        ev.stop()
        if ev.button.id == "ld-add":
            row = EffectRow({"when": "enter"})
            self.query_one("#ld-effects").mount(row, before=self.query_one("#ld-add"))
            self.call_after_refresh(self.check)
        elif ev.button.id == "ld-apply":
            if self.check():
                self.notify("Fix the entry first: " + self.problems()[0], severity="error")
                return
            self.dismiss(self.result())
        elif ev.button.id == "ld-cancel":
            self.dismiss(None)

    def action_cancel(self) -> None:
        """Esc: dismissed with None."""
        self.dismiss(None)
