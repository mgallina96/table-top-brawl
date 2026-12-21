"""The API key prompt (llm-narration): the narrator found no key, or its key was refused, so it asks for one.

`KeyPanel` says what the key is for and where it is kept (llm.store_key(): the per-user data folder, outside the
checkout), with a masked field. Enter or Save closes it with the key; Esc, Close or an empty field with None. Nothing
here writes the file or changes the fight: narrate.py does.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from rich.text import Text

from fights.present import keys as KY
from fights.present import kit as K
from fights.present.fight.screens import DIALOG, KEYS, FightDialog, box

if TYPE_CHECKING:
    from pathlib import Path

    from fights.present import events as EV

TITLE = "Anthropic API key"
ABOUT = (
    "The narrator writes with Claude, through the Claude API: it needs an API key from the Claude Console "
    "(platform.claude.com), billed to that account.\n\n{why}\n\nThe key is saved to {path}, on this machine only, "
    "and used from then on. Enter or Save saves it and asks again; Esc closes."
)
EXAMPLE = "sk-ant-..."
NO_KEY_GIVEN = "Paste a key"


class KeyPanel(FightDialog):
    """A field for the API key the narrator lacks: `why` there is none, `path` where it is kept."""

    HELP_GROUP = "API key"
    MODAL = True
    BINDINGS = (KY.Binding("escape", "cancel", "Close"), KEYS)
    FIELD, GO, CLOSE = "keyfield", "keygo", "keyclose"

    def __init__(self, why: str, path: Path) -> None:
        """The panel, on its empty field."""
        super().__init__()
        self.why, self.path = why, path
        self.values[self.FIELD] = ""
        self.note = ""
        self.focused = self.FIELD

    def view(self) -> K.Root:
        """What the key is for and where it goes, the field, the buttons."""
        about = ABOUT.format(why=self.why[:1].upper() + self.why[1:], path=self.path)
        return K.Root(
            K.Column(
                K.Pane(
                    title=TITLE,
                    body=(K.Static(Text(about), id="keytext", style={"height": "auto"}),),
                    id="keyabout",
                    style={"height": "auto", "padding": "0 1"},
                ),
                K.Input(id=self.FIELD, value=self.values[self.FIELD], placeholder=EXAMPLE, password=True),
                K.Static(Text(self.note), id="keymsg", style={"height": "auto", "color": "$warning"}),
                K.Row(
                    K.Button(label="Save", compact=True, id=self.GO),
                    K.Button(label="Close", compact=True, id=self.CLOSE),
                    style={"height": "auto"},
                ),
                id="keybox",
                style=box("70%", "auto", **{"max-width": "90"}),
            ),
            style=DIALOG,
        )

    def save(self) -> None:
        """Closed with the key, or why it can't be saved."""
        if not (key := self.values[self.FIELD].strip()):
            self.note = NO_KEY_GIVEN
        elif self.ctx is not None:
            self.ctx.pop(key)

    def on_submitted(self, event: EV.Submitted) -> None:
        """Enter in the field: saved."""
        del event
        self.save()

    def on_pressed(self, event: EV.Pressed) -> None:
        """Save or Close."""
        if event.target == self.GO:
            self.save()
        elif event.target == self.CLOSE:
            self.action_cancel()

    def action_cancel(self) -> None:
        """`escape`: closed, no key."""
        if self.ctx is not None:
            self.ctx.pop(None)

    def leave_field(self) -> None:
        """Esc in the field: closed, as the dialog's Esc."""
        self.action_cancel()
