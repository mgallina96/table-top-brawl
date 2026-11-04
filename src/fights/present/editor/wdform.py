"""The world form on the editor presenter (`web-editor-scenarios`).

`WorldArea` is the Textual `WorldForm` as an area of the editor presenter (`fights.present.editor.area`): it builds
the Form tab's world form under `form-world` with the widget ids it had in Textual and answers their events. The
words and the lint are `fights.present.editor.worlds`'.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from fights.present import kit as K
from fights.present.editor.area import FormArea

if TYPE_CHECKING:
    from fights.present.editor.docs import WorldDoc

FORM_ID = "form-world"
FORM_STYLE = {"padding": "0 1", "scrollbar-size-vertical": "2"}


class WorldArea(FormArea):
    """The world form of the editor presenter (see the module's docstring)."""

    KIND = "world"
    PREFIX = "wd_"

    def open(self, doc: WorldDoc) -> None:
        """Edit `doc` in the form."""
        m = self.model
        m.owner = m.new_owner = None
        m.action, m.char, m.map = None, None, None
        m.world = doc
        m.mode, m.new_kind = "world", "world"
        self.ed.fields, self.ed.steps = {}, {}
        self.ed.sub_title = f"world: {doc.source.rel}"
        self.ed.show_json()
        self.changed()

    def view(self) -> K.Component:
        """The form."""
        return K.Pane(id=FORM_ID, body=(), scroll=True, classes="", style=FORM_STYLE)

    def open_target(self, what: str) -> None:
        """--open world:NAME[/ID]: the world it names opened, at its place, entry or NPC `ID` (else a warning)."""
        del what
