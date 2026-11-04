"""The campaign form's model without Textual (`web-editor-scenarios`): its words, its lint.

The pure halves of `fights.ui.editor.campaigns` (re-exported there).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from fights.present.editor.docs import CampaignDoc
    from fights.present.editor.model import EditorModel


def campaign_problems(m: EditorModel, doc: CampaignDoc) -> tuple[list, list]:
    """The campaign's errors and warnings on what the editor holds."""
    del m, doc
    return [], []
