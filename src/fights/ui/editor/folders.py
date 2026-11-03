"""The editor's folders (editor.py): subfolders of the one-file kinds, marking records and moving them, in the tree.

Fighters, maps, scenarios, tournaments and tilesets are one record per file; their folders hold subfolders, which the
tree shows as folder nodes (`data={"folder": (kind, rel)}`) with the records inside. The state and the operations
(the staged folders, the marks, the moves, saving them, the links rewritten) are `FolderModel`'s
(`fights.present.editor.moves`, on the editor's model); `Folders` (`app.folders`) is that with the tree's nodes and
the dialogs that ask for a folder's name and a move's target.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from textual.widgets import Tree

from fights.present.editor.folders import (  # re-exported
    KINDS,
    MARK,
    NODE_KEY,
    ROOT_ATTR,
    ROOT_LABEL,
    SOURCE_KIND,
    WORDS,
    disk_dirs,
    join_rel,
    moved_rel,
    parent_rel,
    under,
)
from fights.present.editor.folders import kind_of as _kind_of
from fights.present.editor.folders import pending as _pending
from fights.present.editor.folders import rel_dir as _rel_dir
from fights.present.editor import moves as MV
from fights.present.editor.moves import FolderModel, LinkRewriter  # re-exported
from fights.ui.editor.dialogs import Ask, AskScreen
from fights.ui.editor.docs import ConfirmScreen
from fights.ui.editor.tournaments import DimPickScreen

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from textual.widgets.tree import TreeNode

    from fights.editor import EditorApp

__all__ = [
    "KINDS",
    "MARK",
    "NODE_KEY",
    "ROOT_ATTR",
    "ROOT_LABEL",
    "SOURCE_KIND",
    "WORDS",
    "FolderModel",
    "FolderPickScreen",
    "Folders",
    "LinkRewriter",
    "_kind_of",
    "_pending",
    "_rel_dir",
    "disk_dirs",
    "join_rel",
    "moved_rel",
    "parent_rel",
    "under",
]


class FolderPickScreen(DimPickScreen):
    """Move: the kind's folders by path, "(root)" first; the folder every record is in already dimmed."""

    TITLE_TEXT = MV.PICK_TITLE
    PREFIX = "dir:"

    @classmethod
    def option_id(cls, rel: str) -> str:
        """The option id of folder `rel` ("" the kind's root)."""
        return cls.PREFIX + rel


class Folders(FolderModel):
    """The model's folders, marks and moves (FolderModel) with the tree's folder nodes (`app.folders`)."""

    def __init__(self, editor: EditorApp) -> None:
        """The folders on disk of every kind's folder; no mark, nothing highlighted, no node yet."""
        super().__init__(editor.model)
        self.editor = editor
        self.nodes: dict[str, dict[str, TreeNode]] = {k: {} for k in KINDS}  # the folder nodes by kind and rel
        self.forget_file = self.forget_map

    # ------------------------------------------------------------------ the kinds
    def group(self, kind: str) -> TreeNode | None:
        """The kind's group node in the tree."""
        ed = self.editor
        if kind == "map":
            return ed.maps_node
        if kind == "scenario":
            return ed.scenarios_node
        return ed.groups.get("sheet" if kind == "fighter" else kind)

    @staticmethod
    def node_of(rec: object) -> TreeNode | None:
        """A record's tree node."""
        nodes = getattr(rec, "nodes", None)
        return nodes.get("owner") if nodes is not None else getattr(rec, "node", None)

    def record_of(self, node: TreeNode | None) -> object | None:
        """The record a tree node stands for (a fighter, map, scenario, tournament or tileset), else None."""
        d = (node.data if node is not None else None) or {}
        if "action" in d or "category" in d:
            return None
        for key in ("owner", "map", "scenario", "tournament", "campaign", "world", "tileset"):
            rec = d.get(key)
            if rec is not None and self.kind_of(rec) is not None:
                return rec
        return None

    # ------------------------------------------------------------------ the tree
    def fill_all(self) -> None:
        """The folder nodes and records of every kind (on mount)."""
        for kind in KINDS:
            self.fill(kind)

    def fill(self, kind: str) -> None:
        """(Re)build a kind's group: its folders, nested, by name (any case), then its records in each.

        Folders the user opened stay open.
        """
        group = self.group(kind)
        if group is None:
            return
        opened = {rel for rel, n in self.nodes[kind].items() if rel and n.is_expanded}
        group.remove_children()
        nodes = self.nodes[kind] = {"": group}
        for rel in sorted(self.dirs[kind], key=lambda r: [p.casefold() for p in r.split("/")]):
            parent = nodes.get(parent_rel(rel), group)
            nodes[rel] = parent.add(self.folder_label(kind, rel), data={"folder": (kind, rel)}, expand=rel in opened)
        for rec in self.records(kind):
            if kind == "fighter":
                self.editor.tree_pane.add_owner_node(rec)
            else:
                rec.node = self.parent_node(kind, rec).add_leaf(self.label(rec), data={NODE_KEY[kind]: rec})

    def node(self, kind: str, rel: str) -> TreeNode | None:
        """The folder node of `rel` (the group for ""), None when there is none."""
        return self.nodes[kind].get(rel)

    def parent_node(self, kind: str, rec: object) -> TreeNode:
        """The node a record goes under: its folder's, else its group."""
        return self.nodes[kind].get(self.rel_dir(kind, rec)) or self.group(kind)

    def node_for_path(self, kind: str, path: Path) -> TreeNode:
        """The folder node a new file at `path` goes under (add_doc())."""
        try:
            rel = path.parent.relative_to(self.root(kind)).as_posix()
        except ValueError, TypeError:
            rel = ""
        return self.nodes[kind].get("" if rel == "." else rel) or self.group(kind)

    def label(self, rec: object) -> str:
        """A record node's label: marked, then unsaved (written, moved), then the record's own."""
        mark = MARK if self.marked(rec) else ""
        return mark + ("* " if self.pending(rec) else "") + self.editor.inherit.label(rec)  # from or overrides

    def relabel(self) -> None:
        """Every folder node's count again (after an add, a delete, a move)."""
        for kind in KINDS:
            for rel, n in self.nodes[kind].items():
                if rel:
                    n.set_label(self.folder_label(kind, rel))

    def cursor_to(self, find: Callable[[], TreeNode | None]) -> None:
        """Put the tree cursor on the node `find()` gives once the tree has laid out its new lines."""
        tree = self.editor.main.query_one(Tree)

        def move() -> None:
            if (n := find()) is not None:
                tree.move_cursor(n)

        tree.call_after_refresh(move)

    # ------------------------------------------------------------------ the highlight
    def highlighted(self, node: TreeNode) -> bool:
        """The tree cursor moved to `node`: remember its folder (where New goes); True when it is a folder node."""
        d = node.data or {}
        if (f := d.get("folder")) is not None:
            self.highlight_folder(*f)
            self.editor.new_kind = f[0]
            return True
        for kind in KINDS:
            if node is self.group(kind):
                self.highlight_group(kind)
                return False
        self.highlight_record(self.record_of(node))
        return False

    # ------------------------------------------------------------------ new, rename, delete a folder
    def new_folder(self) -> None:
        """New folder: ask its name; it goes in the folder highlighted (the kind's root on its group or a record)."""
        place = self.new_folder_place()
        if place is None:
            self.editor.notify(MV.HIGHLIGHT_KIND, severity="warning")
            return
        kind, parent, heading = place

        def done(v: dict | None) -> None:
            if v:
                rel = self.add_folder(kind, parent, v["name"])
                self.changed(kind, lambda: self.node(kind, rel))

        self.editor.push_screen(
            AskScreen(
                lambda v: self.name_problem(kind, parent, v["name"]),
                [Ask("name", placeholder="its name (act_one)")],
                heading=heading,
            ),
            done,
        )

    def rename_folder(self) -> None:
        """Rename: ask a new name for the folder highlighted; its records move with it."""
        if self.folder_at is None:
            self.editor.notify(MV.HIGHLIGHT_FOLDER, severity="warning")
            return
        kind, old = self.folder_at

        def done(v: dict | None) -> None:
            if v and v["name"] != old.rpartition("/")[2]:
                self.regroup_shown(kind, old, join_rel(parent_rel(old), v["name"]))

        self.editor.push_screen(
            AskScreen(
                lambda v: self.rename_check(kind, old, v["name"]),
                [Ask("name", default=old.rpartition("/")[2])],
                heading=f"Rename the folder {old!r}",
            ),
            done,
        )

    def delete_folder(self) -> bool:
        """Delete on a folder node: once confirmed, its records and subfolders move up; True when it was one."""
        if self.folder_at is None:
            return False
        kind, rel = self.folder_at
        question, why = self.delete_question(kind, rel)
        if why is not None:
            self.editor.notify(why, severity="error")
            return True
        self.editor.push_screen(
            ConfirmScreen(question, "Delete folder"),
            lambda yes: self.regroup_shown(kind, rel, parent_rel(rel)) if yes else None,
        )
        return True

    def regroup_shown(self, kind: str, old: str, new: str) -> None:
        """regroup(), then the tree again (or why it can't, said)."""
        if (clash := self.regroup(kind, old, new)) is not None:
            self.editor.notify(clash, severity="error")
            return
        self.changed(kind, lambda: self.node(kind, new) or self.group(kind))

    # ------------------------------------------------------------------ marks and moves
    def toggle_mark(self, rec: object = None) -> None:
        """The m key: mark or unmark the highlighted record (marks of another kind cleared first)."""
        if rec is None:
            rec = self.record_of(self.editor.main.query_one(Tree).cursor_node)
        if rec is None:
            self.editor.notify(MV.MARKABLE, timeout=4)
            return
        before = list(self.marks)
        super().toggle_mark(rec)
        for r in {id(x): x for x in [*before, rec]}.values():
            if (n := self.node_of(r)) is not None:
                n.set_label(self.label(r))

    def clear_marks(self) -> None:
        """Escape on the tree: no record marked."""
        marked, self.marks = self.marks, []
        for rec in marked:
            if (n := self.node_of(rec)) is not None:
                n.set_label(self.label(rec))

    def move(self) -> None:
        """Move: ask the target folder, then move the marked records (or the highlighted one) there."""
        recs = self.moving(self.record_of(self.editor.main.query_one(Tree).cursor_node))
        if not recs:
            self.editor.notify(MV.NOTHING_TO_MOVE, severity="warning")
            return
        kind = self.kind_of(recs[0])
        rows = [(label, FolderPickScreen.option_id(rel), ok) for label, rel, ok in self.move_rows(recs)]

        def got(oid: str | None) -> None:
            if oid is not None:
                self.move_shown(kind, recs, oid.removeprefix(FolderPickScreen.PREFIX))

        self.editor.push_screen(FolderPickScreen(rows), got)

    def move_shown(self, kind: str, recs: list, rel: str) -> None:
        """move_into(), then the tree again and a notice (or why it can't, said)."""
        if (clash := self.move_into(kind, recs, rel)) is not None:
            self.editor.notify(clash, severity="error")
            return
        self.changed(kind, lambda: self.node_of(recs[0]))
        self.editor.notify(MV.moved_note(len(recs), rel), timeout=4)

    def changed(self, kind: str, focus: Callable[[], TreeNode | None]) -> None:
        """After a folder op or a move: the kind's tree again, the counts, the unsaved marks, the matchups, the lint."""
        self.fill(kind)
        if kind == "fighter":
            self.editor.records.rebuild_matchups()
        self.editor.show_dirty()
        self.cursor_to(focus)
        if self.editor.mode in ("map", "scenario", "tournament", "campaign", "world", "tileset", "sheet"):
            self.editor.changed(recompute=False)

    # ------------------------------------------------------------------ save
    def remove_dirs(self, kind: str, saved: list) -> list[str]:
        """FolderModel's, then the kind's tree again and a warning when a folder still holding files was kept."""
        before = len(self.kept)
        kept = super().remove_dirs(kind, saved)
        if kept:
            self.fill(kind)
            for text in self.kept[before:]:
                self.editor.notify(text, severity="warning", timeout=8)
        return kept

    def forget_map(self, rec: object, old: Path) -> None:
        """The map caches that knew a moved map file by its old path drop it."""
        if rec.source.kind == "map":  # type: ignore[attr-defined]
            self.editor.map_form.forget_map_file(old)
            self.editor.map_form.forget_map_file(rec.source.path)  # type: ignore[attr-defined]
