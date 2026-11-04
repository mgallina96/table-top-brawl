"""The editor's campaign form, as the tests and the recipes read it: a view over the presenter's campaign area.

The form itself is the editor presenter's (`fights.present.editor.cpform.CampaignArea`, drawn by the adapter in
Textual and by the web host in a browser); its model is `fights.present.editor.campaigns` (re-exported here). What
is left are the old calls (`app.campaign_form`: `CampaignFormView`) and the pickers' old names (their presenters,
so `isinstance(app.screen, StepScenarioPickScreen)` holds).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from fights.present.editor import campaigns as CM
from fights.present.editor import cpform as CPF
from fights.present.editor.campaigns import (  # re-exported: the campaign form's model (fights.present.editor)
    ANY,
    BUTTONS,
    ENDING_RESULTS,
    JOIN_TIP,
    KEEP_BLANK,
    NO_SCENARIO,
    PERSON_PICK,
    RESULT_OPTIONS,
    ROSTER_BUTTONS,
    ROW_TEXT,
    ROWS,
    STEP_BUTTONS,
    STEP_FIELDS,
    STEP_PICK,
    SUMMARY_NOTE,
    TEXT_FIELDS,
    WHEN_TIP,
    campaign_summary,
    check_new,
    entry_for,
    flags_text,
    free_id,
    go_options,
    ids,
    items,
    name_taken,
    parse_flags,
    parse_when,
    person_label,
    person_rows,
    scenario_doc,
    scenario_name,
    sheet_owner,
    step_of,
    step_scenario_rows,
    when_text,
)
from fights.ui.editor.views import AreaView

if TYPE_CHECKING:
    from fights.present.editor.docs import CampaignDoc

__all__ = [
    "ANY", "BUTTONS", "ENDING_RESULTS", "JOIN_TIP", "KEEP_BLANK", "NO_SCENARIO", "PERSON_PICK", "RESULT_OPTIONS",
    "ROSTER_BUTTONS", "ROWS", "ROW_TEXT", "STEP_BUTTONS", "STEP_FIELDS", "STEP_PICK", "SUMMARY_NOTE", "TEXT_FIELDS",
    "WHEN_TIP", "CampaignFormView", "ParticipantPickScreen", "StepScenarioPickScreen", "campaign_problems",
    "campaign_summary", "check_new", "entry_for", "flags_text", "free_id", "go_options", "ids", "items",
    "name_taken", "parse_flags", "parse_when", "person_label", "person_rows", "scenario_doc", "scenario_name",
    "sheet_owner", "step_of", "step_scenario_rows", "when_text",
]  # fmt: skip

campaign_problems = CM.campaign_problems  # re-exported (the view's own takes the record alone)
StepScenarioPickScreen = CPF.StepScenarioPickPresenter  # a step's scenario: the presenter (what app.screen is)
ParticipantPickScreen = CPF.PersonPickPresenter  # + fighter or creature, + join


class CampaignFormView(AreaView):
    """The campaign form's old calls (`app.campaign_form`) on the presenter's campaign area (cpform)."""

    KIND = "campaign"

    def campaign_problems(self, doc: CampaignDoc) -> tuple[list, list]:
        """A campaign's lint (on the model)."""
        return CM.campaign_problems(self.app.model, doc)  # type: ignore[attr-defined]

    def query_one(self, selector: object, kind: object = None) -> object:
        """A widget of the form (the editor's screen's)."""
        return self.app.main.query_one(selector, kind)  # type: ignore[attr-defined]

    def query(self, selector: object = None) -> object:
        """The form's widgets matching `selector` (the editor's screen's)."""
        return self.app.main.query(selector)  # type: ignore[attr-defined]
