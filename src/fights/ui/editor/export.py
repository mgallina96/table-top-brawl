"""The editor's Export (ctrl+e, the tree's `Export` button): a readable copy of a one-file record, in Textual.

What it writes and where is `fights.present.editor.export`'s (re-exported here); this asks for the folder.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from fights.present.editor import export as PX
from fights.present.editor.export import (  # re-exported
    DOC_OF_KIND,
    ONLY_FILES,
    export_path,
    export_source,
    write_export,
)
from fights.ui.editor.dialogs import AskScreen

if TYPE_CHECKING:
    from fights.editor import EditorApp

__all__ = ["DOC_OF_KIND", "ONLY_FILES", "export", "export_path", "export_source", "write_export"]


def export(editor: EditorApp) -> None:
    """Export: ask for the folder (prefilled with paths.EXPORTS), then write the open record there and say where."""
    found = export_source(editor)
    if found is None:
        editor.notify(ONLY_FILES, severity="warning")
        return
    name, src = found

    def done(v: dict | None) -> None:
        if v:
            text, ok = PX.do_export(src, v["folder"], name)
            editor.notify(text, severity="information" if ok else "error")

    editor.push_screen(
        AskScreen(PX.check_export, PX.export_asks(), heading=PX.export_heading(name), create="Export"), done
    )
