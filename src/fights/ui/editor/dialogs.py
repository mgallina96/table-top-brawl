"""The editor's small Textual pieces that don't need its app: the condition rows and the dialogs.

The editor's small Textual pieces that don't need its app: the condition rows (CondRow, CondList) and
the dialogs that ask for a few values before New makes a record (a fighter, a creature, an object, a tile, a tileset) or
a rename.

editor.py re-exports them (editor.NewFighterScreen, ...; editor.Tick is fights.ui.ticks's, re-exported
here). No engine rules here: every dialog takes a
`check(values)` that returns why the values are refused (None: fine), so the app keeps its own rules.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar, TYPE_CHECKING

from textual.binding import Binding, BindingType
from textual.containers import Horizontal, Vertical
from textual.content import Content
from textual.message import Message
from textual.screen import ModalScreen
from textual.widgets import Button, Checkbox, Input, Select, Static

from fights.ui.ticks import Tick

if TYPE_CHECKING:
    from collections.abc import Callable

    from textual.app import ComposeResult


class CondRow(Horizontal):
    """One condition row of a CondList: the condition, its min_margin, its turns and a remove button."""

    def __init__(self, entry: dict | str | None, choices: list[str], *, rolled: bool = True, stats: tuple = ()) -> None:
        """Set up the row for `entry` (a name, a {cond, min_margin, turns} dict or None), offering `choices`.

        With `stats` (a consumable's `gives`), the row has a check instead of a margin: a stat and a dc.
        """
        super().__init__(classes="condrow")
        cond = entry if isinstance(entry, str) else (entry or {}).get("cond")
        chk = (entry.get("check") if isinstance(entry, dict) else None) or {}
        self.stats = stats
        stat_opts = [(x, x) for x in stats] + (
            [(chk["stat"], chk["stat"])] if chk.get("stat") not in (None, *stats) else []
        )
        self.stat = Select(
            stat_opts,
            value=chk.get("stat") or Select.NULL,
            prompt="no check",
            compact=True,
            tooltip="check: the stat the person rolls (d10 + stat) to avoid it (empty = no check)",
        )
        self.dc = Input(
            str(chk.get("dc", "")),
            placeholder="dc",
            type="integer",
            compact=True,
            classes="small",
            tooltip="check: meeting this dc avoids it",
        )
        margin = "" if isinstance(entry, str) or entry is None else str(entry.get("min_margin", ""))
        turns = "" if isinstance(entry, str) or entry is None else str(entry.get("turns", ""))
        opts = [(c, c) for c in choices] + ([(cond, cond)] if cond and cond not in choices else [])
        self.sel = Select(opts, value=cond if cond else Select.NULL, prompt="condition", compact=True)
        self.margin = Input(
            margin,
            placeholder="any margin",
            type="integer",
            compact=True,
            classes="small",
            tooltip="min_margin: hit margin needed for this condition (empty = any hit)",
        )
        self.turns = Input(
            turns,
            placeholder="std turns",
            type="integer",
            compact=True,
            classes="small",
            tooltip="turns: how long it lasts (empty = the condition's default)",
        )
        self.gone = False
        self.show_margin(rolled=rolled and not stats)

    def show_margin(self, *, rolled: bool) -> None:
        """The margin box only where a roll decides; one already filled in stays, so it can be cleared.

        The margin box only where a roll decides; one already filled in stays, so it can be cleared (lint warns about
        it). A row with a check never shows it.
        """
        self.margin.display = not self.stats and (rolled or bool(self.margin.value.strip()))

    def compose(self) -> ComposeResult:
        """The row's widgets: the condition, the margin, the turns and the remove button."""
        yield self.sel
        yield self.margin
        yield self.turns
        if self.stats:
            yield self.stat
            yield self.dc
        yield Button("x", classes="del", compact=True, tooltip="remove this condition")

    def entry(self) -> dict | str | None:
        """The row as the file writes it: a name or a dict (min_margin, turns); None when removed or blank."""
        if self.gone or self.sel.is_blank():
            return None
        e = {"cond": self.sel.value}
        for key, inp in (("min_margin", self.margin), ("turns", self.turns)):
            if inp.value.strip() and not (key == "min_margin" and self.stats):
                e[key] = int(inp.value)
        if self.stats and not self.stat.is_blank() and self.dc.value.strip():
            e["check"] = {"stat": self.stat.value, "dc": int(self.dc.value)}
        return e["cond"] if len(e) == 1 else e


class CondList(Vertical):
    """Condition rows (CondRow) with + add and a remove button per row. A row removed posts CondList.Removed."""

    class Removed(Message):
        """Posted when a row is removed; `cond_list` is the CondList it was in."""

        def __init__(self, cond_list: CondList) -> None:
            """Set up the message for `cond_list`."""
            super().__init__()
            self.cond_list = cond_list

    def __init__(self, choices: list[str], *, rolled: bool = True, stats: tuple = ()) -> None:
        """Set up the list offering `choices`; `rolled`: a roll decides the conditions (margin boxes shown).

        `stats`: the rows carry a check (a stat of these and a dc) instead of a margin.
        """
        super().__init__(classes="condlist")
        self.choices = choices
        self.rolled = rolled  # see Field.rolled; self_conditions changes with the action (set_rolled)
        self.stats = stats

    def set_rolled(self, *, rolled: bool) -> None:
        """Show or hide every row's margin box (`rolled`: a roll decides)."""
        self.rolled = rolled
        for r in self.rows():
            r.show_margin(rolled=rolled)

    def compose(self) -> ComposeResult:
        """The + add condition button (the rows are mounted before it)."""
        yield Button("+ add condition", classes="add", compact=True)

    def rows(self) -> list[CondRow]:
        """The rows not removed."""
        return [r for r in self.query(CondRow) if not r.gone]

    def set_value(self, entries: list | None) -> None:
        """Replace the rows with one per entry of `entries`."""
        for r in self.query(CondRow):
            r.gone = True
            r.remove()
        add = self.query_one(".add")
        for e in entries or []:
            self.mount(CondRow(e, self.choices, rolled=self.rolled, stats=self.stats), before=add)

    def value(self) -> list | None:
        """The rows' entries as the file writes them (None: none)."""
        out = [e for e in (r.entry() for r in self.rows()) if e is not None]
        return out or None

    def on_button_pressed(self, ev: Button.Pressed) -> None:
        """+ add condition: a new row, focused; a row's x: the row removed, Removed posted."""
        ev.stop()
        if ev.button.has_class("add"):
            row = CondRow(None, self.choices, rolled=self.rolled, stats=self.stats)
            self.mount(row, before=self.query_one(".add"))
            row.call_after_refresh(row.sel.focus)
            return
        row = next(a for a in ev.button.ancestors if isinstance(a, CondRow))
        row.gone = True
        row.remove()
        self.post_message(self.Removed(self))
        app_row = getattr(self.app, "row_of", lambda _w: None)(self)
        if app_row is not None:  # a form field of the editor (a dialog listens to Removed instead)
            self.app.field_changed(app_row)


@dataclass
class Ask:
    """One value a dialog asks for: an Input ("input"), a Select ("select") or a Tick ("tick").

    One value a dialog asks for: an Input (`kind` "input"), a Select ("select", `options` [(label, value)]) or a Tick
    ("tick", `label`).
    """

    key: str
    kind: str = "input"
    label: str = ""
    default: object = None
    options: list | None = None
    placeholder: str = ""


class AskScreen(ModalScreen[dict | None]):
    """A dialog asking for `asks` (one row each, labelled), then Create (or Enter in a field) or Cancel (Esc).

    `check(values)` returns why the values are refused, shown in the dialog (None: dismissed with the values, a dict by
    key; an Input's value is stripped).
    """

    DEFAULT_CSS = """
    AskScreen { align: center middle; }
    AskScreen #askbox { width: 72; height: auto; border: thick $primary; background: $surface; padding: 1 2; }
    AskScreen .askline { height: auto; margin-top: 1; }
    AskScreen .askline Static { width: 16; color: $text-muted; padding-top: 1; }
    AskScreen .askline Input, AskScreen .askline Select { width: 1fr; }
    AskScreen #askbuttons { height: auto; margin-top: 1; }
    AskScreen #askbuttons Button { margin-right: 2; }
    AskScreen #ask-error { color: $error; height: auto; }
    """
    BINDINGS: ClassVar[list[BindingType]] = [Binding("escape", "cancel", "Cancel")]
    HEADING = "New"

    def __init__(
        self, check: Callable[[dict], str | None], asks: list[Ask], heading: str | None = None, create: str = "Create"
    ) -> None:
        """Set up the dialog: `check(values)` says why values are refused, `asks` its rows, then its texts."""
        super().__init__()
        self.check, self.asks, self.create_label = check, asks, create
        self.heading = heading or self.HEADING

    def compose(self) -> ComposeResult:
        """The heading, a labelled row per ask, the error line and the Create and Cancel buttons."""
        with Vertical(id="askbox"):
            yield Static(self.heading)
            for a in self.asks:
                with Horizontal(classes="askline"):
                    if a.kind == "tick":
                        yield Tick(a.label, bool(a.default), id=f"ask-{a.key}", compact=True)
                        continue
                    yield Static(a.label or a.key)
                    if a.kind == "select":
                        yield Select(
                            a.options or [],
                            value=Select.NULL if a.default is None else a.default,
                            allow_blank=a.default is None,
                            id=f"ask-{a.key}",
                            prompt=a.placeholder or "pick",
                        )
                    else:
                        yield Input(
                            "" if a.default is None else str(a.default), placeholder=a.placeholder, id=f"ask-{a.key}"
                        )
            yield Static("", id="ask-error")
            with Horizontal(id="askbuttons"):
                yield Button(self.create_label, id="ask-create", variant="primary")
                yield Button("Cancel", id="ask-cancel")

    def on_mount(self) -> None:
        """The dialog opens: the first field focused."""
        first = next((w for w in self.query("Input, Select")), None)
        if first is not None:
            first.focus()

    def values(self) -> dict:
        """The dialog's values by key: a tick's bool, a select's value (None: blank), an input's text stripped."""
        out = {}
        for a in self.asks:
            w = self.query_one(f"#ask-{a.key}")
            if a.kind == "tick":
                out[a.key] = w.value
            elif a.kind == "select":
                out[a.key] = None if w.is_blank() else w.value
            else:
                out[a.key] = w.value.strip()
        return out

    def create(self) -> None:
        """Create (or Enter): dismissed with the values, or why check() refuses them shown."""
        values = self.values()
        if why := self.check(values):
            self.query_one("#ask-error", Static).update(why)
            return
        self.dismiss(values)

    def on_button_pressed(self, ev: Button.Pressed) -> None:
        """Create or Cancel pressed."""
        ev.stop()
        self.create() if ev.button.id == "ask-create" else self.dismiss(None)

    def on_input_submitted(self, ev: Input.Submitted) -> None:
        """Enter in a field: Create."""
        ev.stop()
        self.create()

    def on_input_changed(self, ev: Input.Changed) -> None:
        """A field changed: kept in the dialog (the editor's form doesn't hear it)."""
        ev.stop()

    def on_select_changed(self, ev: Select.Changed) -> None:
        """A select changed: kept in the dialog (the editor's form doesn't hear it)."""
        ev.stop()

    def on_checkbox_changed(self, ev: Checkbox.Changed) -> None:
        """A tick changed: kept in the dialog (the editor's form doesn't hear it)."""
        ev.stop()

    def action_cancel(self) -> None:
        """Esc: dismissed with None."""
        self.dismiss(None)


class NewFighterScreen(AskScreen):
    """New fighter: a name, a tier and a style (the sheet is built from them, written on ctrl+s)."""

    HEADING = "New fighter (written on ctrl+s)"


class NewCreatureScreen(AskScreen):
    """New creature: an id, a name, a creature type and a file of the creatures folder (or a new one)."""

    HEADING = "New creature (written on ctrl+s)"


class NewObjectScreen(AskScreen):
    """New common object: a name and a file of the objects folder (or a new one)."""

    HEADING = "New object (written on ctrl+s)"


class NewTileScreen(AskScreen):
    """New tile: a snake_case name, and whether every tileset gets it."""

    HEADING = "New tile (written on ctrl+s)"


class NewTilesetScreen(AskScreen):
    """New tileset: a copy of the highlighted one under a new name."""

    HEADING = "New tileset (written on ctrl+s)"


class RenameScreen(AskScreen):
    """Rename (a tile): the new name."""

    HEADING = "Rename"
