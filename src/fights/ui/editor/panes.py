"""Esc out of a text area in the Textual editor (editor.py): the focus to the panel that holds it.

Every panel and its key are the editor presenter's (`fights.present.editor.presenter.EDITOR_PANELS`, every form's
included); a TextArea (the JSON, a scenario's briefing) would move the focus on with Esc, so the app's own Esc
binding takes it out here.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from fights.present.editor.presenter import EDITOR_PANELS

if TYPE_CHECKING:
    from textual.widget import Widget

    from fights.editor import EditorApp


def leave_field(app: EditorApp) -> None:
    """Esc in a text area: the focus goes to the panel that holds it, else to the tree. Nothing is edited."""
    ids = {one for p in EDITOR_PANELS for one in p.id.split("|")}
    holder: Widget | None = next(
        (a for a in (app.focused.ancestors if app.focused else ()) if getattr(a, "can_focus", False) and a.id in ids),
        None,
    )
    (holder or app.main.query_one("#tree")).focus()
