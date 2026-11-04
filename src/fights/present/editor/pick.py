"""The editor's pick dialogs (PickScreen, DimPickScreen and their kinds) as one presenter and its kinds.

`PickPresenter` is a list to pick one thing from: its title, its options with ids, those that can't be picked dimmed.
Each kind is a subclass with its title (the scenario placer's fighters and objects, a tournament's participants and
rounds, a campaign's step scenario, a world's map file and far map, Move's folders), so a test can ask which one is
up. Re-exported by `fights.present.editor.presenter`.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from fights.present import keys as KY
from fights.present import kit as K
from fights.present.editor import moves as MV
from fights.present.presenter import Presenter

if TYPE_CHECKING:
    from rich.text import Text

    from fights.present import events as EV

PICKBOX = {"width": "64", "height": "24", "border": "thick $primary", "background": "$surface", "padding": "1 2"}


class PickPresenter(Presenter):
    """A list to pick one thing from (PickScreen, DimPickScreen and their kinds): its title, its options with ids,
    those that can't be picked dimmed. Enter or a click pops the option's id (less `PREFIX`); Esc pops None.
    """  # noqa: D205  two lines

    MODAL = True
    INLINE_STYLES = True
    BINDINGS = (KY.Binding("escape", "cancel", "Cancel"),)
    PREFIX = ""
    TITLE_TEXT = ""  # a kind's own title (else the one given)

    def __init__(self, title: str, rows: list[tuple[str | Text, str, bool]] | None = None) -> None:
        """The picker over `rows`: (label, id, pickable); a kind with its own title takes the rows alone."""
        super().__init__()
        if rows is None:
            title, rows = self.TITLE_TEXT, title  # type: ignore[assignment]
        self.title_text = title
        self.rows = rows
        self.highlighted["picklist"] = next((i for i, (_, _, ok) in enumerate(rows) if ok), None)  # type: ignore[union-attr]
        self.focused = "picklist"

    def view(self) -> K.Root:
        """The title and the list."""
        options = tuple(K.Option(self.PREFIX + oid, label, disabled=not ok) for label, oid, ok in self.rows)  # type: ignore[union-attr]
        lst = K.OptionList(
            id="picklist", options=options, highlighted=self.highlighted.get("picklist"), style={"height": "1fr"}
        )
        box = K.Column(K.Static(self.title_text), lst, id="pickbox", style=PICKBOX)
        return K.Root(box)  # top left, as Textual draws the PickScreen kinds (their align is never applied)

    def on_selected(self, event: EV.Selected) -> None:
        """Enter or a click: the option picked."""
        if self.ctx is not None and event.option.startswith(self.PREFIX):
            self.ctx.pop(event.option.removeprefix(self.PREFIX))

    def action_cancel(self) -> None:
        """Esc: popped with None."""
        if self.ctx is not None:
            self.ctx.pop(None)


class FolderPickPresenter(PickPresenter):
    """Move's folder picker (FolderPickScreen): the folders by path, the root first, the one they're in dimmed.

    Enter or a click pops the folder's rel ("" the root); Esc pops None.
    """

    PREFIX = "dir:"
    TITLE_TEXT = MV.PICK_TITLE
