"""The editor's object area (editor.py, mode "object"): the common objects' form, lint and summary, in Textual.

A common object (<setting>/common/objects/*.json, an entry of a file's `objects` list) is what a fighter can pick up,
swing or throw. What an edit, New, Copy and Delete do to it, its lint and its summary are
`fights.present.editor.objects`' (re-exported here); this draws them in the form's widgets (FieldRow).
"""

from __future__ import annotations

import contextlib
from typing import TYPE_CHECKING

from rich.text import Text
from textual.containers import VerticalScroll
from textual.css.query import NoMatches
from textual.widgets import Collapsible, ContentSwitcher, Input, Static, Tree

from fights.present.editor import objects as PO
from fights.present.editor.objects import object_words, stack_words  # re-exported
from fights.ui.editor.dialogs import NewObjectScreen
from fights.ui.editor.docs import ObjectDoc, Source, get_path
from fights.ui.editor.fields import FORMS, FieldRow

if TYPE_CHECKING:
    from textual.app import ComposeResult

    from fights.editor import EditorApp

__all__ = ["ObjectForm", "object_words", "stack_words"]


class ObjectForm(VerticalScroll):
    """The object form (the object area): what it does in a fight, then its fields.

    Its fields' changes reach it through the app's field_changed() (every record form's FieldRow goes there).
    """

    @property
    def editor(self) -> EditorApp:
        """The editor app: the open object, the mode, the unsaved state and the other areas."""
        return self.app

    def compose(self) -> ComposeResult:
        """The line of what it does, then a row per field, by section."""
        yield Static(id="info-object", classes="info")
        for title, fs in FORMS["object"]:
            with Collapsible(title=title, collapsed=title == "Reasons"):
                for f in fs:
                    row = FieldRow(f, "object")
                    self.editor.char_rows["object"][f.path] = row
                    yield row

    def select_object(self, doc: ObjectDoc) -> None:
        """Edit a common object in the middle panel."""
        self.editor.owner = self.editor.new_owner = None
        self.editor.action, self.editor.map, self.editor.object = None, None, doc
        self.editor.char = doc.obj
        self.editor.mode, self.editor.new_kind = "object", "object"
        self.editor.main.query_one("#forms", ContentSwitcher).current = "form-object"
        self.editor.records.show_matchup(on=False)
        for path, row in self.editor.char_rows["object"].items():
            row.write(get_path(doc.obj, path))
        self.editor.show_json()
        self.editor.sub_title = f"object: {doc.name} ({doc.source.rel})"
        self.object_changed()

    def object_field_changed(self, row: FieldRow) -> None:
        """An object field changed: write it into the object (unsaved), then lint."""
        doc = self.editor.object if self.editor.mode == "object" else None
        if doc is None:
            return
        try:
            new = row.read()
        except ValueError:
            return
        cleared = PO.apply_object_field(doc, row.f.path, new, row.canon(get_path(doc.obj, row.f.path)))
        if cleared is None:
            return
        for head in cleared:
            for p, r in self.editor.char_rows["object"].items():
                if p.startswith(f"{head}."):
                    r.write(None)
        self.editor.show_dirty()
        self.editor.show_json()
        self.object_changed()

    def object_problems(self, doc: ObjectDoc) -> tuple[list, list]:
        """balance.lint_object() against the other objects' names, and a rename that scenarios still name."""
        return PO.object_problems(self.editor.model, doc)

    def scenarios_naming_object(self, name: str) -> list[str]:
        """The scenarios the editor holds with an object or a `take` objective of that name (any case)."""
        return PO.scenarios_naming_object(self.editor.model, name)

    def object_changed(self) -> None:
        """The open object's lint into #problems, and its summary."""
        doc = self.editor.object
        if self.editor.mode != "object" or doc is None:
            return
        errors, warnings = self.object_problems(doc)
        t = Text()
        for e in errors:
            t.append(f"error: {e}\n", "bold red")
        for w in warnings:
            t.append(f"warning: {w}\n", "yellow")
        if not errors and not warnings:
            t.append("no problems\n", "green")
        self.editor.main.query_one("#problems", Static).update(t)
        self.editor.main.query_one("#info-object", Static).update(Text(object_words(doc.obj), "dim"))
        if (row := self.editor.char_rows["object"].get("weight")) is not None:  # the derived weight, as a hint
            with contextlib.suppress(TypeError, AttributeError, NoMatches):
                row.query_one(Input).placeholder = PO.weight_hint(doc.obj)
        if (box := self.editor.stats_box()) is not None:
            box.update(self.object_summary(doc))

    def object_summary(self, doc: ObjectDoc) -> Text:
        """The object's summary: what it does in a fight and who uses it."""
        return PO.object_summary(self.editor.model, doc)

    def apply_object_json(self) -> None:
        """Apply the JSON tab to the open object."""
        if (new := self.editor.json_object("an object")) is None:
            return
        doc = self.editor.object
        doc.obj.clear()
        doc.obj.update(new)
        doc.source.dirty = True
        self.editor.show_dirty()
        self.select_object(doc)
        self.editor.notify("JSON applied")

    def object_name_taken(self, name: str, doc: ObjectDoc | None = None) -> bool:
        """Whether another object than `doc` has `name` (case-insensitive)."""
        return PO.name_taken(self.editor.model, name, doc)

    def check_new_object(self, v: dict) -> str | None:
        """Why a new object's name or file won't do, or None."""
        return PO.check_new_object(self.editor.model, v)

    def new_object(self) -> None:
        """New object: ask its name and file, then add it."""
        if not self.editor.objects_root.is_dir():
            return self.editor.notify("No objects folder (--objects)", severity="error")
        here = (
            self.editor.new_file
            if isinstance(self.editor.new_file, Source) and self.editor.new_file.kind == "objects"
            else (self.editor.object.source if self.editor.object is not None else None)
        )

        def done(v: dict | None) -> None:
            if v:
                self.add_object({"name": v["name"], "tags": []}, PO.new_object_source(self.editor.model, v))

        self.editor.push_screen(
            NewObjectScreen(self.check_new_object, PO.new_object_asks(self.editor.model, here)),
            done,
        )
        return None

    def add_object(self, obj: dict, src: Source, after: ObjectDoc | None = None) -> None:
        """An object added to its file's list (after `after`'s, else at the end), unsaved, and open it."""
        doc = PO.add_object(self.editor.model, obj, src, after)
        self.editor.tree_pane.fill_objects()
        self.editor.groups["object"].expand()
        self.editor.show_dirty()
        self.select_object(doc)
        tree = self.editor.main.query_one(Tree)
        tree.call_after_refresh(lambda: tree.move_cursor(doc.node))

    def copy_object(self) -> None:
        """The open object as "<name> copy" (numbered when taken), right after it in its file."""
        src = self.editor.object if self.editor.mode == "object" else None
        if src is None:
            return self.editor.notify("Open an object to copy it", severity="warning")
        self.add_object(PO.object_copy(self.editor.model, src), src.source, after=src)
        return None

    def delete_object(self) -> None:
        """Delete the open object, once confirmed (the scenarios naming it are listed)."""
        doc = self.editor.object if self.editor.mode == "object" else None
        if doc is None:
            return self.editor.notify("Open an object to delete it", severity="warning")
        users = self.scenarios_naming_object(doc.name)
        self.editor.confirm_delete(
            f"Delete the object {doc.name!r} from {doc.source.rel}?" + self.editor.used_by(users, "it"),
            lambda: self.drop_object(doc),
        )
        return None

    def drop_object(self, doc: ObjectDoc) -> None:
        """Drop object `doc`: out of its file's list, the tree and every picker; its file is rewritten on ctrl+s."""
        if not PO.drop_object(self.editor.model, doc):
            return
        if doc.node is not None:
            doc.node.remove()
            doc.node = None
        if self.editor.object is doc:
            self.editor.object = None
            self.editor.clear_panel()
        self.editor.show_dirty()
