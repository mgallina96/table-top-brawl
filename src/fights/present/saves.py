"""A chronicle's Load screen and the yes-or-no question, as presenters (the start menu's `l` opens them).

`LoadSaves` lists a chronicle's saves (SV.list_saves()): Enter asks and pops with the save's id (the caller loads
it), `d` asks and deletes a named save, Esc pops with None; `refusal` says why loading is refused now (the DM is at
the table). `Sure` asks a question: `y` pops with True, `n` or Esc with False. The world screen and a chronicle's
places still open the native screens of `fights.ui.fight.saves` (until `web-world`), built on the same `save_row()`
and engine calls, so the two lists can't differ.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from rich.text import Text

from fights.engine import saves as SV
from fights.present import events as EV
from fights.present import keys as KY
from fights.present import kit as K
from fights.present.presenter import Presenter

if TYPE_CHECKING:
    from collections.abc import Callable

DIALOG = {"align": "center middle"}  # a dialog's screen: its box in the middle
LOAD_BOX = {
    "width": "100",
    "height": "auto",
    "max-height": "90%",
    "border": "round $warning",
    "background": "$surface",
    "padding": "0 1",
}
SURE_BOX = {"width": "70", "height": "auto", "border": "round $warning", "background": "$surface", "padding": "0 1"}


def save_row(meta: dict) -> Text:
    """One save on the Load screen: its name, its day and half, where, the party, when it was made."""
    out = Text(SV.label(meta), style="bold")
    out.append(f"  ·  {SV.half_words(meta)}", "cyan")
    if where := SV.where_words(meta):
        out.append(f"  ·  {where}")
    out.append(f"\n   {SV.party_words(meta)}", "dim")
    if made := SV.made_words(meta):
        out.append(f"  ·  {made}", "dim")
    return out


class Sure(Presenter):
    """A yes-or-no question: `y` answers yes, `n` or Esc no."""

    HELP_GROUP = "Question"
    MODAL = True
    BINDINGS = (
        KY.Binding("y", "answer(True)", "Yes"),
        KY.Binding("n", "answer(False)", "No"),
        KY.Binding("escape", "answer(False)", "No"),
    )

    def __init__(self, question: str) -> None:
        """The question asked."""
        super().__init__()
        self.question = question

    def view(self) -> K.Root:
        """The question and its keys in a box."""
        box = K.Column(
            K.Static(Text(self.question, style="bold"), id="surequestion"),
            K.Static(Text("y: yes   n: no", style="dim"), id="surekeys"),
            id="surebox",
            style=SURE_BOX,
        )
        return K.Root(box, style=DIALOG)

    def action_answer(self, yes: bool) -> None:  # noqa: FBT001  a binding's argument
        """The answer."""
        if self.ctx is not None:
            self.ctx.pop(yes)


class LoadSaves(Presenter):
    """A chronicle's saves; see the module's docstring."""

    HELP_GROUP = "Load"
    MODAL = True
    BINDINGS = (
        KY.Binding("enter", "load", "Load it"),
        KY.Binding("d", "delete", "Delete a named save"),
        KY.Binding("escape", "back", "Back"),
    )
    LIST = "loadlist"

    def __init__(self, folder: str | Path, refusal: Callable[[], str | None] | None = None) -> None:
        """The Load screen of the chronicle in `folder`."""
        super().__init__()
        self.folder = Path(folder)
        self.refusal = refusal or (lambda: None)
        self.saves: list[dict] = []
        self.focused = self.LIST
        self.show()

    def show(self) -> None:
        """The list from the saves folder ("no saves yet" when there is none), the highlight kept where it can be."""
        self.saves = SV.list_saves(self.folder)
        keep = self.highlighted.get(self.LIST) or 0
        self.highlighted[self.LIST] = min(keep, len(self.saves) - 1) if self.saves else None
        if not self.saves:
            self.say(SV.NO_SAVES)

    def view(self) -> K.Root:
        """The list and the message line in a box titled Load."""
        options = tuple(K.Option(m["id"], save_row(m)) for m in self.saves)
        box = K.Pane(
            title="Load",
            body=(
                K.OptionList(
                    id=self.LIST,
                    options=options,
                    highlighted=self.highlighted.get(self.LIST),
                    style={"height": "auto", "max-height": "24"},
                ),
                K.Static(self.message, id="loadmsg", style={"height": "1", "color": "$warning"}),
            ),
            id="loadbox",
            classes="",
            style=LOAD_BOX,
        )
        return K.Root(box, style=DIALOG)

    def current(self) -> dict | None:
        """The highlighted save."""
        h = self.highlighted.get(self.LIST)
        return self.saves[h] if h is not None and 0 <= h < len(self.saves) else None

    def on_selected(self, event: EV.Selected) -> None:
        """A click (or Enter through the list): load it."""
        if event.target == self.LIST:
            self.action_load()

    def action_load(self) -> None:
        """Enter: "Load <row>?", then pop with the save's id."""
        meta = self.current()
        if meta is None or self.ctx is None:
            return
        if (why := self.refusal()) is not None:
            self.say(why)
            return
        question = f"Load {SV.label(meta)} ({SV.half_words(meta)})? Progress since will be in the backup."

        def answered(yes: object) -> None:
            if yes and self.ctx is not None:
                self.ctx.pop(meta["id"])

        self.ctx.push(Sure(question), answered)

    def action_delete(self) -> None:
        """`d`: a named save deleted, once asked (the others can't be: nothing happens)."""
        meta = self.current()
        if meta is None or meta.get("kind") != SV.NAMED or self.ctx is None:
            return

        def answered(yes: object) -> None:
            if yes and SV.delete(self.folder, meta["id"]):
                self.say(f"Deleted: {SV.label(meta)}.")
                self.show()

        self.ctx.push(Sure(f"Delete {SV.label(meta)}?"), answered)

    def action_back(self) -> None:
        """Esc: nothing loaded."""
        if self.ctx is not None:
            self.ctx.pop(None)
