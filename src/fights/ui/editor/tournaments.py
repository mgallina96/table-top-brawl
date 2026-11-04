"""The editor's tournament form, as the tests and the recipes read it: a view over the presenter's tournament area.

The form is the editor presenter's (`fights.present.editor.tnform.TournamentArea`, drawn by the adapter in Textual
and by the web host in a browser); its model is `fights.present.editor.tournaments` (re-exported here). What is left
are the old calls (`app.tournament_form`: `TournamentFormView`) and the pickers' names (their presenters, so
`isinstance(app.screen, RoundPickScreen)` holds).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar

from fights.present.editor import tnform as TF
from fights.present.editor import tournaments as TN
from fights.present.editor.tournaments import (  # re-exported: the tournament form's model (fights.present.editor)
    BUTTON_ACTIONS,
    FORMAT_OPTIONS,
    MODE_OPTIONS,
    NUMBER_FIELDS,
    PARTICIPANT_PICK,
    PEOPLE_BUTTONS,
    PLAYOFF_OPTIONS,
    RISK,
    RISK_TIP,
    ROUND_KEYS,
    ROUND_PICK,
    SUMMARY_NOTE,
    TEAM_ONLY,
    TEXT_FIELDS,
    _left,
    _target,
    check_new,
    check_team_name,
    eligibility,
    entrant_rows,
    fmt_of,
    name_taken,
    need_text,
    numbered_high_risk,
    participant_rows,
    person_label,
    person_tip,
    playoff_line,
    playoff_of,
    round_name,
    round_options,
    row_label,
    row_tip,
    rounds_line,
    scenario_doc,
    sheet_owner,
    summary_text,
    taken_sheets,
    team_mode,
    team_size,
    tournament_problems,
)
from fights.ui.editor.dialogs import DimPickScreen  # re-exported: Textual's (FolderPickScreen is one)
from fights.ui.editor.views import AreaView

if TYPE_CHECKING:
    from fights.present.editor.docs import TournamentDoc

__all__ = [
    "BUTTON_ACTIONS",
    "FORMAT_OPTIONS",
    "MODE_OPTIONS",
    "NUMBER_FIELDS",
    "PARTICIPANT_PICK",
    "PEOPLE_BUTTONS",
    "PLAYOFF_OPTIONS",
    "RISK",
    "RISK_TIP",
    "ROUND_KEYS",
    "ROUND_PICK",
    "SUMMARY_NOTE",
    "TEAM_ONLY",
    "TEXT_FIELDS",
    "DimPickScreen",
    "ParticipantPickScreen",
    "RoundPickScreen",
    "TournamentFormView",
    "_left",
    "_target",
    "check_new",
    "check_team_name",
    "eligibility",
    "entrant_rows",
    "fmt_of",
    "name_taken",
    "need_text",
    "numbered_high_risk",
    "participant_rows",
    "person_label",
    "person_tip",
    "playoff_line",
    "playoff_of",
    "round_name",
    "round_options",
    "rounds_line",
    "row_label",
    "row_tip",
    "scenario_doc",
    "sheet_owner",
    "summary_text",
    "taken_sheets",
    "team_mode",
    "team_size",
    "tournament_problems",
]  # fmt: skip

ParticipantPickScreen = TF.ParticipantPickPresenter  # + participant: the presenter (what app.screen is)
RoundPickScreen = TF.RoundPickPresenter  # a round's scenario


class TournamentFormView(AreaView):
    """The tournament form's old calls (`app.tournament_form`) on the presenter's tournament area (tnform)."""

    KIND = "tournament"
    ALIASES: ClassVar[dict[str, str]] = {"apply_tournament_json": "apply_json", "tournament_changed": "changed"}

    def tournament_problems(self, doc: TournamentDoc) -> tuple[list, list]:
        """A tournament's lint (on the model)."""
        return TN.tournament_problems(self.app.model, doc)  # type: ignore[attr-defined]

    def rows(self) -> list[tuple[int | None, int | None]]:
        """The entrants list's rows."""
        doc = self.area.doc
        return TN.entrant_rows(doc) if doc is not None else []

    def need_text(self) -> str:
        """The rounds-needed line."""
        doc = self.area.doc
        return TN.need_text(doc) if doc is not None else ""
