"""The tournament form's model without Textual (`web-editor-scenarios`): its words, its lint.

The pure halves of `fights.ui.editor.tournaments` (re-exported there).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from fights.present.editor.docs import TournamentDoc
    from fights.present.editor.model import EditorModel


def tournament_problems(m: EditorModel, doc: TournamentDoc) -> tuple[list, list]:
    """The tournament's errors and warnings on what the editor holds."""
    del m, doc
    return [], []
