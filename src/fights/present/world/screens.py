"""The world screen's small dialogs as presenters: the journal (`j`) and the tend screen (`t`).

`Journal` shows the journal's text (`text.journal_text()`) in a scroll box; Escape or `j` closes it. `Tend` lists what
the highlighted fighter can do for the party (`text.tend_choices()`): Enter pops with the choice's `use` command,
Escape with None.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from fights.present import keys as KY
from fights.present import kit as K
from fights.present.presenter import Presenter

if TYPE_CHECKING:
    from rich.text import Text

    from fights.present import events as EV

DIALOG = {"align": "center middle"}  # a dialog's screen: its box in the middle
JOURNAL_BOX = {
    "width": "90",
    "height": "auto",
    "max-height": "90%",
    "border": "round $warning",
    "background": "$surface",
    "padding": "0 1",
}
TEND_LIST = {"width": "70", "height": "auto", "max-height": "20", "border": "round $warning"}


class Journal(Presenter):
    """The journal: the world's stories as the party knows them; Escape or `j` closes it."""

    HELP_GROUP = "Journal"
    MODAL = True
    BINDINGS = (KY.Binding("escape", "close", "Close"), KY.Binding("j", "close", "Close"))

    def __init__(self, text: Text) -> None:
        """The journal's `text` (journal_text())."""
        super().__init__()
        self.text = text
        self.focused = "journalbox"

    def view(self) -> K.Root:
        """One scroll box around the journal."""
        box = K.Pane(
            title="Journal",
            body=(K.Static(self.text, id="journaltext"),),
            id="journalbox",
            scroll=True,
            classes="",
            style=JOURNAL_BOX,
        )
        return K.Root(box, style=DIALOG)

    def action_close(self) -> None:
        """Close it."""
        if self.ctx is not None:
            self.ctx.pop(None)


class Tend(Presenter):
    """The tend screen: what the highlighted fighter can do for the party; Enter picks, Escape goes back."""

    HELP_GROUP = "Tend"
    MODAL = True
    BINDINGS = (KY.Binding("escape", "back", "Back"),)
    LIST = "tendlist"

    def __init__(self, choices: list[tuple[str, dict]]) -> None:
        """The screen of `choices` ((label, command) pairs)."""
        super().__init__()
        self.choices = choices
        self.highlighted[self.LIST] = 0 if choices else None
        self.focused = self.LIST

    def view(self) -> K.Root:
        """One option per choice, in a list titled "Tend the party"."""
        options = tuple(K.Option(str(k), label) for k, (label, _) in enumerate(self.choices))
        ol = K.OptionList(id=self.LIST, options=options, highlighted=self.highlighted.get(self.LIST), style=TEND_LIST)
        return K.Root(K.Pane(title="Tend the party", body=(ol,), classes=""), style=DIALOG)

    def on_selected(self, event: EV.Selected) -> None:
        """A choice: its command handed back."""
        if event.target == self.LIST and self.ctx is not None:
            self.ctx.pop(self.choices[int(event.option or 0)][1])

    def action_back(self) -> None:
        """Escape: nothing done."""
        if self.ctx is not None:
            self.ctx.pop(None)
