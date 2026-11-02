"""The editor's object area (editor.py, mode "object"): the common objects' form, lint and summary.

A common object (<setting>/common/objects/*.json, an entry of a file's `objects` list) is what a fighter can pick up,
swing or throw. The form edits its fields (FieldRow, editor/fields.py); the lint and the summary say what it does in
a fight and which scenarios and sheets use it. New, Copy and Delete of an object, and its JSON, are here too.
"""

from __future__ import annotations

import contextlib
import copy
from typing import TYPE_CHECKING

from rich.text import Text
from textual.containers import VerticalScroll
from textual.css.query import NoMatches
from textual.widgets import Collapsible, ContentSwitcher, Input, Static, Tree

from fights.engine import balance as B
from fights.engine import resolve as R
from fights.engine.steps import query as Q
from fights.ui.editor.dialogs import Ask, NewObjectScreen
from fights.ui.editor.docs import ObjectDoc, Source, _new_file_problem, get_path, numbered, set_path
from fights.ui.editor.fields import FORMS, FieldRow

if TYPE_CHECKING:
    from textual.app import ComposeResult

    from fights.editor import EditorApp


def object_words(o: dict) -> str:
    """An object in a fight, in a line: how it hits swung and thrown, what it needs, what else it does."""
    tags = [t for t in (o.get("tags") or []) if isinstance(t, str)]
    swung = o.get("damage") or "its weight's dice"
    out = [", ".join(tags) or "no tags"]
    if "ranged" in tags:
        out.append(f"shot {swung}")
    else:
        if "swingable" in tags:
            out.append(f"swung {swung}")
        if "throwable" in tags:
            out.append("thrown one die step lower")
    if o.get("damage_stat"):
        out.append(f"+ {o['damage_stat']}")
    if isinstance(o.get("requires"), dict) and o["requires"]:
        out.append("needs " + ", ".join(f"{k} {v}" for k, v in o["requires"].items()))
    if o.get("bleeds") or "sharp" in tags:
        out.append("makes them bleed")
    out += Q.inflict_words(o)
    if "breakable" in tags:
        out.append("breaks on a hit")
    out += stack_words(o, tags)
    if isinstance(o.get("use"), dict) and (words := Q.use_words(o)):
        n = Q.uses_left(o)
        out.append(f"used ({n} use{'s' if n != 1 else ''}): " + ", ".join(words))
    if isinstance(o.get("wear"), dict) and (words := Q.wear_words(o)):
        out.append(", ".join(words))
    if isinstance(o.get("range_mod"), dict) and o["range_mod"]:
        out.append(
            "to-hit "
            + ", ".join(f"{k} {v:+d}" if isinstance(v, int) else f"{k} {v}" for k, v in o["range_mod"].items())
        )
    return "; ".join(out)


def stack_words(o: dict, tags: list[str]) -> list[str]:
    """object_words() of a stack ("a stack of 40, 100 weigh as one") and a container (what it holds, its lock)."""
    out = []
    if "stackable" in tags:
        n, b = o.get("count") or 1, o.get("bundle") or 1
        out.append(f"a stack of {n}" + (f", {b} weigh as one" if b != 1 else ""))
    if "container" in tags:
        held = o.get("contents") if isinstance(o.get("contents"), list) else []
        out.append("holds " + (", ".join(str(x.get("name", "?")) for x in held if isinstance(x, dict)) or "nothing"))
        if isinstance(o.get("lock"), dict):
            out.append(f"locked ({o['lock'].get('stat')} vs {o['lock'].get('dc')})")
    return out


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
        path = row.f.path
        if new == row.canon(get_path(doc.obj, path)):
            return
        if path in ("wear.slot", "lock.stat") and new is None:  # no slot: no wear at all; no stat: no lock
            head = path.split(".")[0]
            doc.obj.pop(head, None)
            for p, r in self.editor.char_rows["object"].items():
                if p.startswith(f"{head}."):
                    r.write(None)
        else:
            set_path(doc.obj, path, new)
        tags = doc.obj.get("tags") or []
        if R.CONTAINER in tags and doc.obj.get("contents") is None:  # a container holds a list, maybe empty
            doc.obj["contents"] = []
        elif R.CONTAINER not in tags and doc.obj.get("contents") == []:
            doc.obj.pop("contents")
        doc.source.dirty = True
        self.editor.show_dirty()
        self.editor.show_json()
        self.object_changed()

    def object_problems(self, doc: ObjectDoc) -> tuple[list, list]:
        """balance.lint_object() against the other objects' names, and a rename that scenarios still name."""
        others = [d.obj.get("name") for d in self.editor.objects if d is not doc]
        errors, warnings = B.lint_object(doc.obj, others)
        if (
            not doc.new
            and doc.obj.get("name") != doc.orig_name
            and (users := self.scenarios_naming_object(doc.orig_name))
        ):
            warnings.append(
                f"renamed: {', '.join(users)} still {'names' if len(users) == 1 else 'name'} "
                f"{doc.orig_name!r} (their lint shows it)"
            )
        return errors, warnings

    def scenarios_naming_object(self, name: str) -> list[str]:
        """The scenarios the editor holds with an object or a `take` objective of that name (any case)."""
        key = str(name).lower()
        out = []
        for doc in self.editor.scenarios:
            objs = doc.data.get("objectives") if isinstance(doc.data.get("objectives"), list) else []
            if any(str(e.get("name", "")).lower() == key for e in doc.entries("objects")) or any(
                isinstance(o, dict) and str(o.get("object", "")).lower() == key for o in objs
            ):
                out.append(doc.name)
        return out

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
                row.query_one(Input).placeholder = str(R.unit_weight({**doc.obj, "weight": None}))
        if (box := self.editor.stats_box()) is not None:
            box.update(self.object_summary(doc))

    def object_summary(self, doc: ObjectDoc) -> Text:
        """The object's summary: what it does in a fight and who uses it."""
        o = doc.obj
        t = Text()
        t.append(doc.name, "bold").append(f"  {doc.source.rel}{'  (new)' if doc.new else ''}\n", "dim")
        t.append("\nIn a fight\n", "bold").append(object_words(o) + "\n")
        users = self.scenarios_naming_object(doc.name)
        t.append("\nScenarios ", "bold").append(", ".join(users) or "none", "" if users else "dim")
        holders = [
            x.label
            for x in self.editor.sheet_owners()
            if isinstance((x.source.data.get("starting_status") or {}).get("holding"), dict)
            and str(x.source.data["starting_status"]["holding"].get("name", "")).lower() == doc.name.lower()
        ]
        t.append("\nStarting with it ", "bold").append(", ".join(holders) or "nobody", "" if holders else "dim")
        t.append(
            "\n\nScenarios name objects by name: a rename or a delete shows in their lint. A sheet starting with "
            "it keeps its own copy.\n",
            "dim",
        )
        return t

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
        return any(d is not doc and str(d.obj.get("name", "")).lower() == name.lower() for d in self.editor.objects)

    def check_new_object(self, v: dict) -> str | None:
        """Why a new object's name or file won't do, or None."""
        if not v["name"]:
            return "An object needs a name."
        if self.object_name_taken(v["name"]):
            return f"Another object is named {v['name']!r}."
        return _new_file_problem(v, self.editor.objects_root, lambda: self.editor.object_sources, "weapons")

    def new_object(self) -> None:
        """New object: ask its name and file, then add it."""
        if not self.editor.objects_root.is_dir():
            return self.editor.notify("No objects folder (--objects)", severity="error")
        opts = [(s.rel, s.rel) for s in self.editor.object_sources]
        here = (
            self.editor.new_file
            if isinstance(self.editor.new_file, Source) and self.editor.new_file.kind == "objects"
            else (self.editor.object.source if self.editor.object is not None else None)
        )
        default = here.rel if here is not None else (opts[0][1] if opts else None)

        def done(v: dict | None) -> None:
            if not v:
                return
            if v.get("new_file"):
                rel = v["new_file"] if v["new_file"].endswith(".json") else f"{v['new_file']}.json"
                src = Source("objects", self.editor.objects_root / rel, {"objects": []}, trailing=True, rel=rel)
                self.editor.object_sources.append(src)
            else:
                src = next(s for s in self.editor.object_sources if s.rel == v["file"])
            self.add_object({"name": v["name"], "tags": []}, src)

        self.editor.push_screen(
            NewObjectScreen(
                self.check_new_object,
                [
                    Ask("name", placeholder="what it is called (glass ashtray)"),
                    Ask("file", "select", "file", default, opts),
                    Ask("new_file", label="or a new file", placeholder="a new file of the folder (weapons.json)"),
                ],
            ),
            done,
        )
        return None

    def add_object(self, obj: dict, src: Source, after: ObjectDoc | None = None) -> None:
        """An object added to its file's list (after `after`'s, else at the end), unsaved, and open it."""
        lst = src.data.setdefault("objects", [])
        if after is not None and any(o is after.obj for o in lst):
            lst.insert(next(i for i, o in enumerate(lst) if o is after.obj) + 1, obj)
        else:
            lst.append(obj)
        src.dirty = True
        doc = ObjectDoc(src, obj, new=True)
        at = (
            self.editor.objects.index(after) + 1
            if after is not None and after in self.editor.objects
            else len(self.editor.objects)
        )
        self.editor.objects.insert(at, doc)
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
        obj = copy.deepcopy(src.obj)
        obj["name"] = numbered(f"{src.name} copy", self.object_name_taken)
        self.add_object(obj, src.source, after=src)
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
        if doc not in self.editor.objects:
            return
        self.editor.objects.remove(doc)
        doc.deleted = True
        self.editor.trash.append(doc)
        lst = doc.source.data.get("objects")
        if isinstance(lst, list):
            lst[:] = [o for o in lst if o is not doc.obj]
        doc.source.dirty = True
        if doc.node is not None:
            doc.node.remove()
            doc.node = None
        if self.editor.object is doc:
            self.editor.object = None
            self.editor.clear_panel()
        self.editor.show_dirty()
