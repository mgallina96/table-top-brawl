"""The world form's model without Textual (`web-editor-scenarios`): its words, its lint.

The pure halves of `fights.ui.editor.worlds` (re-exported there).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from fights.present.editor.docs import WorldDoc
    from fights.present.editor.model import EditorModel


def world_problems(m: EditorModel, doc: WorldDoc) -> tuple[list, list]:
    """The world's errors and warnings on what the editor holds."""
    del m, doc
    return [], []
