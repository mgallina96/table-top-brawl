"""The campaign form on the editor presenter (`web-editor-scenarios`).

`CampaignArea` is the Textual `CampaignForm` as an area of the editor presenter (`fights.present.editor.area`): it builds
the Form tab's campaign form under `form-campaign` with the widget ids it had in Textual and answers their events. The
words and the lint are `fights.present.editor.campaigns`'.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from fights.present import kit as K
from fights.present.editor.area import FormArea

if TYPE_CHECKING:
    from fights.present.editor.docs import CampaignDoc

FORM_ID = "form-campaign"
FORM_STYLE = {"padding": "0 1", "scrollbar-size-vertical": "2"}


class CampaignArea(FormArea):
    """The campaign form of the editor presenter (see the module's docstring)."""

    KIND = "campaign"
    PREFIX = "cp_"

    def open(self, doc: CampaignDoc) -> None:
        """Edit `doc` in the form."""
        m = self.model
        m.owner = m.new_owner = None
        m.action, m.char, m.map = None, None, None
        m.campaign = doc
        m.mode, m.new_kind = "campaign", "campaign"
        self.ed.fields, self.ed.steps = {}, {}
        self.ed.sub_title = f"campaign: {doc.source.rel}"
        self.ed.show_json()
        self.changed()

    def view(self) -> K.Component:
        """The form."""
        return K.Pane(id=FORM_ID, body=(), scroll=True, classes="", style=FORM_STYLE)
