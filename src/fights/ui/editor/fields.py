"""The editor's record forms (editor.py): every field of an action, a sheet, a creature and an object, and FieldRow.

A Field is one form field: its dotted path in the record, its kind, label, help and choices. SECTIONS (actions),
SHEET_SECTIONS, CREATURE_SECTIONS and OBJECT_SECTIONS group them as the forms show them; FieldRow is one field's
widgets, read and written in the record's terms (None: the field is absent).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from textual.containers import Grid, Horizontal, Vertical
from textual.widgets import Checkbox, Input, Label, Select

from fights.engine import resolve as R
from fights.present.editor import codec as CD
from fights.ui.editor.dialogs import CondList, Tick

from fights.present.editor.fields import (
    ATTITUDE_HELP,
    BLOOD_HELP,
    GORE_HELP,
    ICON_HELP,
    SettingIcons,
    CONDS_HELP,
    CREATURE_SECTIONS,
    CUSTOM,
    FIELDS,
    FIXED_HELP,
    FORMS,
    Field,
    GEAR_CONDS,
    GEAR_MOD_KEYS,
    IMMUNE_HELP,
    IMMUNITIES,
    OBJECT_FIELDS,
    RESISTANT_HELP,
    OBJECT_SECTIONS,
    OBJECT_TAGS,
    RANGE_KEYS,
    ROLL_ROWS,
    SECTIONS,
    SHEET_SECTIONS,
    STAT_FIELDS,
    STAT_HELP,
    STAT_SPECS,
    SPLIT_HELP,
    FINISHERS_HELP,
    TRAITS_HELP,
    _roll_rows,
    common_object,
    holding_options,
)

if TYPE_CHECKING:
    from textual.app import ComposeResult


class FieldRow(Vertical):
    """One field of the form: a label and the widget(s) for its kind, with read/write in action terms."""

    def __init__(self, f: Field, form: str = "action") -> None:
        """Set up the row for field `f` of the `form` record (action, sheet, creature or object)."""
        super().__init__(classes=f"fieldrow kind-{f.kind}")
        self.f = f
        self.form = form  # action | sheet | creature: which record it edits
        self.custom = None  # holding: a personal object that isn't a common one, offered as is
        self.own: dict[str, dict] = {}  # pack: the personal objects in it, by name, kept as they are
        self.tooltip = f.help

    def compose(self) -> ComposeResult:
        """The label and the widget(s) for the field's kind."""
        f = self.f
        with Horizontal(classes="line"):
            yield Label(f.label, classes="flabel")
            if f.kind in ("bool", "toggle", "flag"):
                yield Tick("", compact=True, tooltip=f.help)
            elif f.kind == "holding":
                yield Select(holding_options(self.templates()), compact=True, tooltip=f.help, prompt="nothing")
            elif f.kind in ("text", "id", "dice", "csv", "anygroups", "pack", "parts", "json"):
                ph = {
                    "dice": "none (e.g. 1d6)",
                    "csv": "none (e.g. back_off, flee)",
                    "anygroups": "none (e.g. prone+dazed, unconscious)",
                    "pack": "nothing (e.g. bandage, pocket knife)",
                    "parts": "none (e.g. 1d4 fire)",
                    "json": "none (a JSON list of records)",
                }.get(f.kind, "none")
                yield Input(placeholder=ph, compact=True, tooltip=f.help)
            elif f.kind == "int":
                yield Input(placeholder="none", type="integer", compact=True, tooltip=f.help, classes="small")
            elif f.kind in ("enum", "stat"):
                yield Select(
                    [(c, c) for c in f.choices], allow_blank=f.blank, compact=True, tooltip=f.help, prompt="none"
                )
            elif f.kind == "size":
                yield Select([(c, c) for c in f.choices], allow_blank=False, compact=True, tooltip=f.help)
            elif f.kind == "span":
                for end in ("min", "max"):
                    yield Select(
                        [(c, c) for c in f.choices], compact=True, prompt=f"any {end}", name=end, tooltip=f"{end} size"
                    )
            elif f.kind in ("minstat", "rangemod", "hurt", "keyed"):
                yield from self._small_inputs(f)
            elif f.kind == "multi":
                with Grid(classes="ticks"):
                    for c in f.choices:
                        yield Tick(c, compact=True, name=c, tooltip=f.help)
            elif f.kind in ("conds", "gives"):  # a consumable's gives: a check (stat and dc) instead of a margin
                gives = f.kind == "gives"
                yield CondList(f.choices, rolled=f.rolled and not gives, stats=tuple(STAT_SPECS) if gives else ())

    @staticmethod
    def _small_inputs(f: Field) -> ComposeResult:
        """The widgets of a row of small boxes: a minimum per stat, a to-hit per distance, or HP with a check."""
        if f.kind == "hurt":
            yield Input(placeholder="HP", type="integer", compact=True, classes="small", name="hp", tooltip=f.help)
            yield Select([(c, c) for c in STAT_SPECS], compact=True, prompt="no check", tooltip="check: the stat")
            yield Input(placeholder="dc", type="integer", compact=True, classes="small", name="dc", tooltip="dc")
            return
        if f.kind == "keyed":
            for key in f.choices:
                yield Input(
                    placeholder=key, type="integer", compact=True, classes="small range", name=key, tooltip=f"{key}"
                )
            return
        stat = f.kind == "minstat"
        for key in R.STATS if stat else RANGE_KEYS:
            yield Input(
                placeholder=key,
                type="integer",
                compact=True,
                classes="small stat" if stat else "small range",
                name=key,
                tooltip=f"{key} needed (empty = any)" if stat else f"to-hit {key} (empty = no change)",
            )

    def templates(self) -> list:
        """The common objects a holding field offers: the editor's in memory (unsaved edits too)."""
        objects = getattr(self.app, "object_templates", None)
        return objects() if objects is not None else R.common_objects()

    # -- the value, in the record's terms (None = field absent): fights.present.editor.codec on the widgets
    def parts(self) -> CD.Parts:
        """The widgets' values as the codec's parts (a choice's BLANK: nothing picked)."""
        k = self.f.kind
        values: dict[str, object] = {}
        if k in CD.TICKS:
            values[CD.VALUE] = self.query_one(Checkbox).value
        elif k == "multi":
            values = {t.name: t.value for t in self.query(Tick)}
        elif k in CD.CONDS:
            values[CD.VALUE] = self.query_one(CondList).value()
        elif k == "span":
            values = {s.name: CD.BLANK if s.is_blank() else s.value for s in self.query(Select)}
        elif k in {"holding", "size", *CD.CHOICES}:
            s = self.query_one(Select)
            values[CD.VALUE] = CD.BLANK if s.is_blank() else s.value
        elif k == "hurt" or k in CD.SMALL:
            values = {i.name: i.value for i in self.query(Input)}
            if k == "hurt":
                s = self.query_one(Select)
                values[CD.HURT_STAT] = CD.BLANK if s.is_blank() else s.value
        else:
            values[CD.VALUE] = self.query_one(Input).value
        return CD.Parts(values, own=self.own, custom=self.custom)

    def read(self) -> object:
        """The field's value in the record's terms (None: the field is absent; ValueError: half typed)."""
        return CD.from_parts(self.f, self.parts(), self.templates())

    def write(self, v: object) -> None:  # noqa: PLR0912  one branch per kind
        """Show value `v` (None: the field is absent) in the field's widgets."""
        f, k = self.f, self.f.kind
        parts = CD.to_parts(f, v, self.templates())
        vals = parts.values
        if k in CD.TICKS:
            self.query_one(Checkbox).value = bool(vals[CD.VALUE])
        elif k == "multi":
            for t in self.query(Tick):
                t.value = bool(vals.get(t.name))
        elif k in CD.CONDS:
            self.query_one(CondList).set_value(vals[CD.VALUE])  # type: ignore[arg-type]
        elif k == "holding":
            self.custom = parts.custom
            s = self.query_one(Select)
            s.set_options(CD.holding_choices(parts, self.templates()))
            self._pick(s, vals[CD.VALUE], blank=True)
        elif k == "span":
            for s in self.query(Select):
                self._pick(s, vals[s.name], blank=True)
        elif k == "size":
            self.query_one(Select).value = vals[CD.VALUE]
        elif k in CD.CHOICES:
            self._write_choice(self.query_one(Select), f.choices, parts, blank=f.blank)
        elif k == "hurt" or k in CD.SMALL:
            for i in self.query(Input):
                i.value = str(vals.get(i.name, ""))
            if k == "hurt":
                self._write_choice(self.query_one(Select), STAT_SPECS, parts, key=CD.HURT_STAT)
        else:
            if k == "pack":
                self.own = parts.own
            self.query_one(Input).value = str(vals[CD.VALUE])

    @staticmethod
    def _pick(s: Select, value: object, *, blank: bool) -> None:
        """Pick `value` in `s` (BLANK: clear it when it may be blank)."""
        if value == CD.BLANK:
            if blank:
                s.clear()
            return
        s.value = value

    def _write_choice(
        self, s: Select, choices: tuple | list, parts: CD.Parts, *, blank: bool = True, key: str = CD.VALUE
    ) -> None:
        """An enum's or a stat's choice: an unusual value is offered too (kept instead of lost)."""
        extra = [e for e in parts.extra if e[1] == parts.values[key]]
        if extra:
            s.set_options([(c, c) for c in choices] + extra)
        self._pick(s, parts.values[key], blank=blank)

    def canon(self, v: object) -> object:
        """What the widget reads back after write(v): equal to read() means nothing changed."""
        return CD.canon(self.f, v)
