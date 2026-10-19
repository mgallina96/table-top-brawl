"""The editor's small Textual pieces that don't need its app: the Tick checkbox and the dialogs that ask for a few
values before New makes a record (a fighter, a creature, an object, a tile, a tileset) or a rename.

editor.py re-exports them (editor.Tick, editor.NewFighterScreen, ...). No engine rules here: every dialog takes a
`check(values)` that returns why the values are refused (None: fine), so the app keeps its own rules.
"""

from __future__ import annotations

from dataclasses import dataclass

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.content import Content
from textual.screen import ModalScreen
from textual.widgets import Button, Checkbox, Input, Select, Static


class Tick(Checkbox):
    """A checkbox drawn as [x] / [ ], so off never looks ticked."""

    @property
    def _button(self) -> Content:
        return Content.assemble(("[x]" if self.value else "[ ]", self.get_visual_style("toggle--button")))


@dataclass
class Ask:
    """One value a dialog asks for: an Input (`kind` "input"), a Select ("select", `options` [(label, value)]) or a
    Tick ("tick", `label`)."""

    key: str
    kind: str = "input"
    label: str = ""
    default: object = None
    options: list | None = None
    placeholder: str = ""


class AskScreen(ModalScreen[dict | None]):
    """A dialog asking for `asks` (one row each, labelled), then Create (or Enter in a field) or Cancel (Esc).
    `check(values)` returns why the values are refused, shown in the dialog (None: dismissed with the values, a
    dict by key; an Input's value is stripped)."""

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
    BINDINGS = [Binding("escape", "cancel", "Cancel")]
    HEADING = "New"

    def __init__(self, check, asks: list[Ask], heading: str | None = None, create: str = "Create"):
        super().__init__()
        self.check, self.asks, self.create_label = check, asks, create
        self.heading = heading or self.HEADING

    def compose(self) -> ComposeResult:
        with Vertical(id="askbox"):
            yield Static(self.heading)
            for a in self.asks:
                with Horizontal(classes="askline"):
                    if a.kind == "tick":
                        yield Tick(a.label, bool(a.default), id=f"ask-{a.key}", compact=True)
                        continue
                    yield Static(a.label or a.key)
                    if a.kind == "select":
                        yield Select(a.options or [], value=Select.NULL if a.default is None else a.default,
                                     allow_blank=a.default is None, id=f"ask-{a.key}", prompt=a.placeholder or "pick")
                    else:
                        yield Input("" if a.default is None else str(a.default), placeholder=a.placeholder,
                                    id=f"ask-{a.key}")
            yield Static("", id="ask-error")
            with Horizontal(id="askbuttons"):
                yield Button(self.create_label, id="ask-create", variant="primary")
                yield Button("Cancel", id="ask-cancel")

    def on_mount(self) -> None:
        first = next((w for w in self.query("Input, Select")), None)
        if first is not None:
            first.focus()

    def values(self) -> dict:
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
        values = self.values()
        if why := self.check(values):
            self.query_one("#ask-error", Static).update(why)
            return
        self.dismiss(values)

    def on_button_pressed(self, ev: Button.Pressed) -> None:
        ev.stop()
        self.create() if ev.button.id == "ask-create" else self.dismiss(None)

    def on_input_submitted(self, ev: Input.Submitted) -> None:
        ev.stop()
        self.create()

    def on_input_changed(self, ev: Input.Changed) -> None:
        ev.stop()

    def on_select_changed(self, ev: Select.Changed) -> None:
        ev.stop()

    def on_checkbox_changed(self, ev: Checkbox.Changed) -> None:
        ev.stop()

    def action_cancel(self) -> None:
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
