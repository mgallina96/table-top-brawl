"""The Ask button of an autopsy in the narration panel: a question on it for the narrator (llm-narration).

`AskPanel` shows the autopsy, what was already asked about it and a field for the question. Enter or Ask closes it with
the question; Esc, Close or an empty field with None. Nothing here changes the fight.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from rich.text import Text

from fights.present import keys as KY
from fights.present import kit as K
from fights.present.fight.screens import DIALOG, KEYS, FightDialog, box
from fights.present.fight.text import TELL_STYLE

if TYPE_CHECKING:
    from collections.abc import Sequence

    from fights.engine import narrator as NR
    from fights.present import events as EV
    from fights.present.fight.logic import FightLogic

HINT = "What is vague, unclear or left out? Enter or Ask sends the question, Esc closes"
EXAMPLE = "what do the hands look like?"
NO_QUESTION = "Write a question"


def answers(asked: Sequence[NR.Asked], cid: str, style: str = "") -> list[K.Component]:
    """The questions `asked` about an autopsy, each over its answer; their ids start with `cid`."""
    out: list[K.Component] = []
    for n, a in enumerate(asked):
        said = Text(a.question, style=f"{TELL_STYLE} {style}".strip())
        said.append("\n" + a.answer, f"not italic {style or 'default'}")
        out.append(K.Static(said, id=f"{cid}{n}", style={"height": "auto", "margin": "1 0 0 0"}))
    return out


class AskPanel(FightDialog):
    """A question on the autopsy of `name`, whose text is `body`."""

    HELP_GROUP = "Ask about an autopsy"
    MODAL = True
    BINDINGS = (KY.Binding("escape", "cancel", "Close"), KEYS)
    FIELD, GO, CLOSE = "askfield", "askgo", "askclose"

    def __init__(self, fight: FightLogic, name: str, body: str, asked: Sequence[NR.Asked]) -> None:
        """The panel over `fight`, on the field (the last question that got no answer is still in it)."""
        super().__init__()
        self.fight = fight
        self.name, self.body, self.asked = name, body, tuple(asked)
        self.values[self.FIELD] = fight.teller.question
        self.note = ""
        self.focused = self.FIELD

    def view(self) -> K.Root:
        """The autopsy and its answers, the field, the buttons."""
        text = K.Static(Text(self.body), id="askbody", style={"height": "auto"})
        return K.Root(
            K.Column(
                K.Static(HINT),
                K.Pane(
                    title=f"Autopsy: {self.name}",
                    body=(text, *answers(self.asked, "askold")),
                    id="asktext",
                    scroll=True,
                    style={"height": "1fr", "padding": "0 1"},
                ),
                K.Input(id=self.FIELD, value=self.values[self.FIELD], placeholder=EXAMPLE),
                K.Static(Text(self.note), id="askmsg", style={"height": "auto", "color": "$warning"}),
                K.Row(
                    K.Button(label="Ask", compact=True, id=self.GO),
                    K.Button(label="Close", compact=True, id=self.CLOSE),
                    style={"height": "auto"},
                ),
                id="askbox",
                style=box("80%", "80%", **{"max-width": "100"}),
            ),
            style=DIALOG,
        )

    def ask(self) -> None:
        """Closed with the question, or why it can't be asked."""
        if not (question := self.values[self.FIELD].strip()):
            self.note = NO_QUESTION
        elif self.ctx is not None:
            self.ctx.pop(question)

    def on_submitted(self, event: EV.Submitted) -> None:
        """Enter in the field: asked."""
        del event
        self.ask()

    def on_pressed(self, event: EV.Pressed) -> None:
        """Ask or Close."""
        if event.target == self.GO:
            self.ask()
        elif event.target == self.CLOSE:
            self.action_cancel()

    def action_cancel(self) -> None:
        """`escape`: closed, nothing asked."""
        if self.ctx is not None:
            self.ctx.pop(None)

    def leave_field(self) -> None:
        """Esc in the field: closed, as the dialog's Esc."""
        self.action_cancel()
