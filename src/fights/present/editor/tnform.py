"""The tournament form on the editor presenter (`web-editor-scenarios`).

`TournamentArea` is the Textual `TournamentForm` as an area of the editor presenter (`fights.present.editor.area`): it builds
the Form tab's tournament form under `form-tournament` with the widget ids it had in Textual and answers their events. The
words and the lint are `fights.present.editor.tournaments`'.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from fights.present import kit as K
from fights.present.editor.area import FormArea

if TYPE_CHECKING:
    from fights.present.editor.docs import TournamentDoc

FORM_ID = "form-tournament"
FORM_STYLE = {"padding": "0 1", "scrollbar-size-vertical": "2"}


class TournamentArea(FormArea):
    """The tournament form of the editor presenter (see the module's docstring)."""

    KIND = "tournament"
    PREFIX = "tn_"

    def open(self, doc: TournamentDoc) -> None:
        """Edit `doc` in the form."""
        m = self.model
        m.owner = m.new_owner = None
        m.action, m.char, m.map = None, None, None
        m.tournament = doc
        m.mode, m.new_kind = "tournament", "tournament"
        self.ed.fields, self.ed.steps = {}, {}
        self.ed.sub_title = f"tournament: {doc.source.rel}"
        self.ed.show_json()
        self.changed()

    def view(self) -> K.Component:
        """The form."""
        return K.Pane(id=FORM_ID, body=(), scroll=True, classes="", style=FORM_STYLE)
