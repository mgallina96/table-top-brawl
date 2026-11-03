"""The editor's tree (editor.py): every record by kind, and the New, Copy and Delete buttons under it.

The tree holds the common action files, the creatures (by file), the fighters, the objects, the maps, the scenarios
and the tilesets; an owner's actions are grouped by category. Highlighting a node opens its record in the form and
tells New / Copy / Delete what they act on. Selection itself (select(), select_char()) is the app's.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar

from textual.binding import Binding, BindingType
from textual.containers import Grid, Horizontal, Vertical
from textual.widgets import Button, Tree

from fights.engine import resolve as R
from fights.ui.editor import export as EX
from fights.ui.editor.docs import sorted_actions

if TYPE_CHECKING:
    from textual.app import ComposeResult

    from fights.editor import EditorApp
    from fights.ui.editor.docs import Owner


# a record node's data key (its kind) -> the app's attribute holding the open record of that kind
DOC_NODES = {
    "scenario": "scenario",
    "tournament": "tournament",
    "campaign": "campaign",
    "world": "world",
    "map": "map",
    "object": "object",
    "tileset": "tileset_doc",
}
GROUP_NODES = {"scenarios": "scenario", "maps": "map"}  # group nodes marked by a data key -> what New makes there
GROUP_KIND = {
    "common": "action",
    "creature": "creature",
    "sheet": "fighter",
    "object": "object",
    "tileset": "tileset",
    "tournament": "tournament",
    "campaign": "campaign",
    "world": "world",
}  # a tree group node -> what New / Copy / Delete act on

KIND_OF_SCOPE = {"common": "action", "creature": "creature", "sheet": "fighter"}


class TreePane(Vertical):
    """The left column: the tree of records and the New, Copy and Delete buttons."""

    BINDINGS: ClassVar[list[BindingType]] = [
        Binding(
            "m",
            "mark",
            "Mark",
            tooltip="mark or unmark the highlighted fighter, map, scenario, tournament or "
            "tileset (Move moves the marked ones)",
        ),
        Binding("escape", "clear_marks", "Clear marks", tooltip="clear every mark"),
    ]

    def action_mark(self) -> None:
        """m: mark or unmark the highlighted record (editor/folders.py)."""
        self.editor.folders.toggle_mark()

    def action_clear_marks(self) -> None:
        """Escape: no record marked."""
        self.editor.folders.clear_marks()

    @property
    def editor(self) -> EditorApp:
        """The editor app: its records, the selection and the other areas."""
        return self.app

    def compose(self) -> ComposeResult:
        """The tree, then the buttons under it."""
        yield Tree("actions", id="tree")
        yield from self._compose_tools()

    def on_button_pressed(self, ev: Button.Pressed) -> None:
        """New, Copy or Delete: on the highlighted kind of record."""
        press = {
            "new": self.editor.action_new,
            "copy": self.editor.action_copy,
            "delete": self.editor.action_delete,
            "export": self.export,
            "folder": self.editor.folders.new_folder,
            "rename": self.editor.folders.rename_folder,
            "move": self.editor.folders.move,
        }.get(ev.button.id)
        if press is not None:
            ev.stop()
            press()

    def _compose_tools(self) -> ComposeResult:
        """The record and folder buttons under the tree, in a grid of equal columns."""
        with Grid(id="tools"):
            yield Button(
                "New",
                id="new",
                compact=True,
                tooltip="a new record of the highlighted kind: an "
                "action, fighter, creature, object, map, scenario, tileset or tile (ctrl+n)",
            )
            yield Button("Copy", id="copy", compact=True, tooltip="duplicate the highlighted record")
            yield Button(
                "Export",
                id="export",
                compact=True,
                tooltip="a readable copy of the fighter, map, scenario, tournament or tileset, named after it (ctrl+e)",
            )
            yield Button(
                "Delete",
                id="delete",
                compact=True,
                variant="error",
                tooltip="delete the highlighted record, or folder: its records move up (after a confirmation; "
                "on ctrl+s)",
            )
            yield Button(
                "Folder",
                id="folder",
                compact=True,
                tooltip="a new folder in the highlighted one (fighters, maps, scenarios, tournaments, tilesets; "
                "made on ctrl+s)",
            )
            yield Button("Rename", id="rename", compact=True, tooltip="rename the highlighted folder")
            yield Button(
                "Move",
                id="move",
                compact=True,
                tooltip="move the marked records (m marks, Esc clears), or the highlighted one, into another folder",
            )

    def export(self) -> None:
        """Export the open fighter, map, scenario, tournament or tileset (editor/export.py)."""
        EX.export(self.editor)

    def add_owner_node(self, o: Owner, after: Owner | None = None) -> None:
        """An owner's node in its group (a creature under its file's node, made on first use), and its actions.

        `after`: an owner whose node the new one goes right after (a copy next to its original).
        """
        parent = self.editor.groups[o.scope]
        if o.scope == "sheet":  # in its folder's node (editor/folders.py)
            parent = self.editor.folders.parent_node("fighter", o)
        if o.scope == "creature":
            key = o.source.path
            if key not in self.editor.creature_files:
                self.editor.creature_files[key] = parent.add(
                    o.source.rel, data={"group": "creature", "file": o.source}, expand=True
                )
            parent = self.editor.creature_files[key]
        ref = after.nodes.get("owner") if after is not None else None
        if ref is not None and ref.parent is parent:
            node = parent.add(self.editor.inherit.label(o), data={"owner": o}, after=ref, expand=False)
        else:
            node = parent.add(self.editor.inherit.label(o), data={"owner": o}, expand=o.scope == "common")
        o.nodes["owner"] = node
        self.fill_owner(o)

    @staticmethod
    def drop_owner_node(o: Owner) -> None:
        """An owner's node out of the tree (Inherit moves a creature to another file)."""
        if (node := o.nodes.get("owner")) is not None:
            node.remove()

    def fill_owner(self, o: Owner, show: dict | None = None) -> None:
        """(Re)build an owner's subtree: a node per category, its actions sorted by id.

        (Re)build an owner's subtree: a node per category, alphabetical, its actions sorted by id. Categories
        the user opened stay open; the one holding `show` is opened and the cursor put on it.
        """
        owner_node = o.nodes["owner"]
        opened = {n.data["category"] for n in owner_node.children if n.is_expanded}
        owner_node.remove_children()
        o.nodes = {"owner": owner_node}
        groups: dict[str, list] = {}
        for a in sorted_actions(o.actions):
            groups.setdefault(str(a.get("category") or "?"), []).append(a)
        if not groups and o.scope != "common":  # somewhere to stand for New: an action for this character
            owner_node.add_leaf("[dim](no own actions: New adds one)[/dim]", data={"owner": o, "category": None})
        for cat in sorted(groups):
            show_here = show is not None and any(a is show for a in groups[cat])
            cnode = owner_node.add(
                f"{cat} [dim]({len(groups[cat])})[/dim]",
                data={"owner": o, "category": cat},
                expand=cat in opened or show_here,
            )
            for a in groups[cat]:
                label = self.editor.inherit.action_label(o, a)  # marked "from base", "overrides base"
                o.nodes[id(a)] = cnode.add_leaf(label, data={"owner": o, "action": a})
        if show is not None:
            owner_node.expand()
            self.cursor_to(o, show)

    def cursor_to(self, o: Owner, a: dict) -> None:
        """Put the tree cursor on `a` once the tree has laid out its new lines.

        Put the tree cursor on `a` once the tree has laid out its new lines (a node's line isn't known
        before; by then the subtree may have been rebuilt again, so look the node up then).
        """
        tree = self.editor.main.query_one(Tree)

        def move() -> None:
            if (node := o.nodes.get(id(a))) is not None:
                tree.move_cursor(node)

        tree.call_after_refresh(move)

    def on_tree_node_highlighted(self, ev: Tree.NodeHighlighted) -> None:
        """The tree cursor moved (by the user): New acts on that kind, and a record opens in the form."""
        if not ev.control.has_focus:  # the cursor moved because the tree was rebuilt, not by the user
            return
        d = ev.node.data or {}
        if self.editor.folders.highlighted(ev.node):  # a folder node: New makes a record of its kind in it
            return
        if self._highlight_doc(d):
            return
        if (g := d.get("group")) is not None:  # Common actions, Creatures (or a creatures file), Fighters, ...
            self.editor.new_kind = GROUP_KIND[g]
            self.editor.new_file = d.get("file")
            return
        self._highlight_record(d)

    def _highlight_doc(self, d: dict) -> bool:
        """A scenario, tournament, map, object or tileset node (or the Scenarios or Maps group): True once handled.

        The record opens in its form (`<kind>_form.select_<kind>()`) unless it is open already; New then makes one
        of its kind (an object's form says where New puts one itself).
        """
        ed = self.editor
        for kind, attr in DOC_NODES.items():
            if d.get(kind) is not None:
                if d[kind] is not getattr(ed, attr) or ed.mode != kind:
                    getattr(getattr(ed, f"{kind}_form"), f"select_{kind}")(d[kind])
                if kind != "object":
                    ed.new_kind = kind
                return True
        for key, kind in GROUP_NODES.items():
            if d.get(key):
                ed.new_kind = kind
                return True
        return False

    def _highlight_record(self, d: dict) -> None:
        """An action, a sheet or creature, a category or a common file highlighted."""
        if d.get("action") is not None:
            if d["action"] is not self.editor.action:
                self.editor.select(d["owner"], d["action"])
        elif d.get("owner") and "category" not in d and d["owner"].scope != "common":
            if d["owner"].record() is not self.editor.char:
                self.editor.select_char(d["owner"])
            self.editor.new_kind = KIND_OF_SCOPE[d["owner"].scope]
        elif d.get("owner"):  # a category or a common file: only where New goes, the form stays as it is
            self.editor.new_kind = "action"
            self.editor.new_owner = d["owner"]
            self.editor.new_category = d.get("category") if d.get("category") in R.CATEGORIES else None

    def fill_objects(self) -> None:
        """(Re)build the Objects group: a node per object in file order.

        (Re)build the Objects group: a node per object in file order, under a node per file when there are
        several files.
        """
        group = self.editor.groups["object"]
        group.remove_children()
        many = len(self.editor.object_sources) > 1
        for s in self.editor.object_sources:
            label = f"{s.rel} [dim]· from {s.origin}[/dim]" if s.origin else s.rel
            parent = group.add(label, data={"group": "object", "file": s}, expand=True) if many else group
            for d in self.editor.objects:
                if d.source is s:
                    label = ("* " if s.dirty else "") + self.editor.inherit.label(d)
                    d.node = parent.add_leaf(label, data={"object": d})
