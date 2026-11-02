"""The editor's folders (editor.py): subfolders of the one-file kinds, marking records and moving them.

Fighters, maps, scenarios, tournaments and tilesets are one record per file; their folders hold subfolders, which the
tree shows as folder nodes (`data={"folder": (kind, rel)}`) with the records inside. `Folders` (`app.folders`) keeps
the staged model of each kind's folders (as on disk at load, then created, renamed and deleted), the marks, and the
moves: a moved record's `Source.path` is its new place and `Source.moved_from` its file on disk until ctrl+s. On save
the new folders are made, the links the editor holds to a moved file are rewritten (a scenario's `map`, a preset's
and wave fighter's `sheet`, a tournament's participants' and members' `sheet`), each moved file is copied to its new
place, the records are written, then the old files go and the emptied folders are removed (never recursively).
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import TYPE_CHECKING

from textual.widgets import Tree

from fights.engine import filenames as FN
from fights.engine import resolve as R
from fights.engine import tilesets as T
from fights.ui.editor.dialogs import Ask, AskScreen
from fights.ui.editor.docs import ConfirmScreen
from fights.ui.editor.tournaments import DimPickScreen

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

    from textual.widgets.tree import TreeNode

    from fights.editor import EditorApp


KINDS = ("fighter", "map", "scenario", "tournament", "campaign", "world", "tileset")  # the one-file kinds, with folders
ROOT_ATTR = {
    "fighter": "fighters_root",
    "map": "maps_root",
    "scenario": "scenarios_root",
    "tournament": "tournaments_root",
    "campaign": "campaigns_root",
    "world": "worlds_root",
    "tileset": "tilesets_root",
}  # where the app keeps each kind's folder
NODE_KEY = {
    "fighter": "owner",
    "map": "map",
    "scenario": "scenario",
    "tournament": "tournament",
    "campaign": "campaign",
    "world": "world",
    "tileset": "tileset",
}
SOURCE_KIND = {
    "sheet": "fighter",
    "map": "map",
    "scenario": "scenario",
    "tournament": "tournament",
    "campaign": "campaign",
    "world": "world",
    "tileset": "tileset",
}
WORDS = {
    "fighter": "fighters",
    "map": "maps",
    "scenario": "scenarios",
    "tournament": "tournaments",
    "campaign": "campaigns",
    "world": "worlds",
    "tileset": "tilesets",
}
MARK = "● "  # before a marked record's label
ROOT_LABEL = "(root)"  # the kind's own folder in the move picker


class FolderPickScreen(DimPickScreen):
    """Move: the kind's folders by path, "(root)" first; the folder every record is in already dimmed."""

    TITLE_TEXT = "Move into which folder (Enter)? The dimmed one holds them already. Esc cancels"
    PREFIX = "dir:"

    @classmethod
    def option_id(cls, rel: str) -> str:
        """The option id of folder `rel` ("" the kind's root)."""
        return cls.PREFIX + rel


def parent_rel(rel: str) -> str:
    """The folder holding `rel` ("" for one at the root)."""
    return rel.rpartition("/")[0]


def join_rel(parent: str, name: str) -> str:
    """Folder `name` inside `parent`."""
    return f"{parent}/{name}" if parent else name


def under(rel: str, folder: str) -> bool:
    """Whether `rel` is `folder` or inside it."""
    return rel == folder or rel.startswith(folder + "/")


def moved_rel(rel: str, old: str, new: str) -> str:
    """`rel` with its leading folder `old` replaced by `new` (`rel` under `old`)."""
    return join_rel(new, rel[len(old) :].lstrip("/")) if rel != old else new


def disk_dirs(root: Path | None) -> set[str]:
    """Every folder under `root` (hidden ones and what they hold skipped), relative, posix."""
    if root is None or not Path(root).is_dir():
        return set()
    out = set()
    for d in Path(root).rglob("*"):
        rel = d.relative_to(root)
        if d.is_dir() and not any(p.startswith(".") for p in rel.parts):
            out.add(rel.as_posix())
    return out


class Folders:
    """The folders of the one-file kinds, the marks and the moves (`app.folders`, a controller made in __init__)."""

    def __init__(self, editor: EditorApp) -> None:
        """The folders on disk of every kind's folder; no mark, nothing highlighted."""
        self.editor = editor
        self.disk = {k: disk_dirs(self.root(k)) for k in KINDS}  # as on disk (at load, then after each save)
        self.dirs = {k: set(v) for k, v in self.disk.items()}  # as the editor holds them (staged until ctrl+s)
        self.nodes: dict[str, dict[str, TreeNode]] = {k: {} for k in KINDS}  # the folder nodes by kind and rel
        self.marks: list = []  # the marked records, one kind
        self.here: tuple[str, str] | None = None  # (kind, folder) of the node last highlighted: where New puts one
        self.folder_at: tuple[str, str] | None = None  # the folder node highlighted, if that is what is highlighted

    # ------------------------------------------------------------------ the kinds
    def root(self, kind: str) -> Path | None:
        """The kind's folder (None: the editor has none)."""
        r = getattr(self.editor, ROOT_ATTR[kind], None)
        return None if r is None else Path(r)

    def group(self, kind: str) -> TreeNode | None:
        """The kind's group node in the tree."""
        ed = self.editor
        if kind == "map":
            return ed.maps_node
        if kind == "scenario":
            return ed.scenarios_node
        return ed.groups.get("sheet" if kind == "fighter" else kind)

    def records(self, kind: str) -> list:
        """The live records of `kind`."""
        ed = self.editor
        if kind == "fighter":
            return ed.sheet_owners()
        records = {"map": ed.maps, "scenario": ed.scenarios, "tournament": ed.tournaments, "tileset": ed.tilesets}
        return (records | {"campaign": ed.campaigns, "world": ed.worlds})[kind]

    @staticmethod
    def kind_of(rec: object) -> str | None:
        """A record's kind (fighter, map, scenario, tournament, tileset), None for any other."""
        src = getattr(rec, "source", None)
        return SOURCE_KIND.get(getattr(src, "kind", None))

    @staticmethod
    def node_of(rec: object) -> TreeNode | None:
        """A record's tree node."""
        nodes = getattr(rec, "nodes", None)
        return nodes.get("owner") if nodes is not None else getattr(rec, "node", None)

    def rel_dir(self, kind: str, rec: object) -> str:
        """The folder a record is in, relative to its kind's folder ("" at its root)."""
        root = self.root(kind)
        try:
            rel = rec.source.path.parent.relative_to(root).as_posix()
        except ValueError, TypeError:
            return ""
        return "" if rel == "." else rel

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

    def count(self, kind: str, rel: str) -> int:
        """How many records folder `rel` holds, its subfolders included."""
        return sum(1 for r in self.records(kind) if under(self.rel_dir(kind, r), rel))

    def folder_label(self, kind: str, rel: str) -> str:
        """A folder node's label: its name and how many records it holds."""
        return f"{rel.rpartition('/')[2]} ({self.count(kind, rel)})"

    def label(self, rec: object) -> str:
        """A record node's label: marked, then unsaved (written, moved), then the record's own."""
        mark = MARK if any(m is rec for m in self.marks) else ""
        return mark + ("* " if self.pending(rec) else "") + self.editor.inherit.label(rec)  # from or overrides

    @staticmethod
    def pending(rec: object) -> bool:
        """Whether ctrl+s writes or moves the record's file."""
        return bool(rec.source.dirty or getattr(rec.source, "moved_from", None) is not None)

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
        self.folder_at = None
        if (f := d.get("folder")) is not None:
            self.here = self.folder_at = f
            self.editor.new_kind = f[0]
            return True
        for kind in KINDS:
            if node is self.group(kind):
                self.here = (kind, "")
                return False
        rec = self.record_of(node)
        if rec is not None:
            kind = self.kind_of(rec)
            self.here = (kind, self.rel_dir(kind, rec))
        return False

    def new_dir(self, kind: str) -> Path | None:
        """Where New puts a record of `kind`: the folder highlighted last (a folder, or a record's), else the root."""
        root = self.root(kind)
        if root is None:
            return None
        if self.here is not None and self.here[0] == kind and self.here[1] in self.dirs[kind]:
            return root / self.here[1]
        return root

    def new_path(self, kind: str) -> Path:
        """A fresh `<uuid4>.json` for a new record of `kind` (new_dir())."""
        return FN.new_path(self.new_dir(kind))

    # ------------------------------------------------------------------ new, rename, delete a folder
    def name_problem(self, kind: str, parent: str, name: str) -> str | None:
        """Why folder `name` can't be made in `parent` (None: it can)."""
        if not name:
            return "A folder needs a name."
        if "/" in name or "\\" in name:
            return "A folder name can't hold a path separator (/ or \\)."
        if name.startswith("."):
            return "A folder name can't start with a dot (it would be hidden)."
        rel = join_rel(parent, name)
        p = self.root(kind) / rel
        if any(d.casefold() == rel.casefold() for d in self.dirs[kind]) or (p.exists() and not p.is_dir()):
            return f"Something is already named {name!r} there."
        return None

    def new_folder(self) -> None:
        """New folder: ask its name; it goes in the folder highlighted (the kind's root on its group or a record)."""
        if self.here is None or self.root(self.here[0]) is None:
            self.editor.notify(
                "Highlight the fighters, maps, scenarios, tournaments or tilesets first", severity="warning"
            )
            return
        kind, parent = self.here
        where = f"{WORDS[kind]}/{parent}" if parent else WORDS[kind]

        def done(v: dict | None) -> None:
            if v:
                rel = join_rel(parent, v["name"])
                self.dirs[kind].add(rel)
                self.changed(kind, lambda: self.node(kind, rel))

        self.editor.push_screen(
            AskScreen(
                lambda v: self.name_problem(kind, parent, v["name"]),
                [Ask("name", placeholder="its name (act_one)")],
                heading=f"New folder in {where} (made on ctrl+s)",
            ),
            done,
        )

    def rename_folder(self) -> None:
        """Rename: ask a new name for the folder highlighted; its records move with it."""
        if self.folder_at is None:
            self.editor.notify("Highlight a folder to rename it", severity="warning")
            return
        kind, old = self.folder_at

        def check(v: dict) -> str | None:
            if v["name"] == old.rpartition("/")[2]:
                return None
            return self.name_problem(kind, parent_rel(old), v["name"])

        def done(v: dict | None) -> None:
            if v and v["name"] != old.rpartition("/")[2]:
                new = join_rel(parent_rel(old), v["name"])
                self.regroup(kind, old, new)

        self.editor.push_screen(
            AskScreen(check, [Ask("name", default=old.rpartition("/")[2])], heading=f"Rename the folder {old!r}"), done
        )

    def delete_folder(self) -> bool:
        """Delete on a folder node: once confirmed, its records and subfolders move up; True when it was one."""
        if self.folder_at is None:
            return False
        kind, rel = self.folder_at
        into = parent_rel(rel)
        n = self.count(kind, rel)
        if (clash := self.clash(kind, self.regroup_moves(kind, rel, into))) is not None:
            self.editor.notify(f"Can't delete {rel!r}: {clash}", severity="error")
            return True
        place = f"'{into}'" if into else f"the {WORDS[kind]} folder"
        self.editor.push_screen(
            ConfirmScreen(
                f"Delete the folder {rel!r}? Its {n} record{'s' if n != 1 else ''} and its subfolders move up into "
                f"{place}; no record is deleted. (Nothing changes on disk until ctrl+s.)",
                "Delete folder",
            ),
            lambda yes: self.regroup(kind, rel, into) if yes else None,
        )
        return True

    def regroup_moves(self, kind: str, old: str, new: str) -> list[tuple[object, Path]]:
        """(record, new path) for every record under folder `old` once it becomes `new` (a rename, a delete)."""
        root = self.root(kind)
        return [
            (r, root / moved_rel(self.rel_dir(kind, r), old, new) / r.source.path.name)
            for r in self.records(kind)
            if under(self.rel_dir(kind, r), old)
        ]

    def regroup(self, kind: str, old: str, new: str) -> None:
        """Folder `old` becomes `new`: a rename, or a delete into its parent (`new`; same-name subfolders merge)."""
        moves = self.regroup_moves(kind, old, new)
        if (clash := self.clash(kind, moves)) is not None:
            self.editor.notify(clash, severity="error")
            return
        dirs = {moved_rel(d, old, new) if under(d, old) else d for d in self.dirs[kind]}
        self.dirs[kind] = {d for d in dirs if d}  # a set: a subfolder meeting one of its name in the parent merges
        for rec, path in moves:
            self.relocate(kind, rec, path)
        self.changed(kind, lambda: self.node(kind, new) or self.group(kind))

    # ------------------------------------------------------------------ marks and moves
    def toggle_mark(self) -> None:
        """The m key: mark or unmark the highlighted record (marks of another kind cleared first)."""
        node = self.editor.main.query_one(Tree).cursor_node
        rec = self.record_of(node)
        if rec is None:
            self.editor.notify("Only fighters, maps, scenarios, tournaments and tilesets can be marked", timeout=4)
            return
        if self.marks and self.kind_of(self.marks[0]) != self.kind_of(rec):
            self.clear_marks()
        if any(m is rec for m in self.marks):
            self.marks = [m for m in self.marks if m is not rec]
        else:
            self.marks.append(rec)
        if (n := self.node_of(rec)) is not None:
            n.set_label(self.label(rec))

    def clear_marks(self) -> None:
        """Escape on the tree: no record marked."""
        marked, self.marks = self.marks, []
        for rec in marked:
            if (n := self.node_of(rec)) is not None:
                n.set_label(self.label(rec))

    def moving(self) -> list:
        """What Move moves: the marked records still live, else the highlighted record."""
        live = [m for m in self.marks if any(m is r for r in self.records(self.kind_of(m)))]
        if live:
            return live
        rec = self.record_of(self.editor.main.query_one(Tree).cursor_node)
        return [rec] if rec is not None else []

    def move(self) -> None:
        """Move: ask the target folder, then move the marked records (or the highlighted one) there."""
        recs = self.moving()
        if not recs:
            self.editor.notify("Mark records (m) or highlight one to move it", severity="warning")
            return
        kind = self.kind_of(recs[0])
        here = {self.rel_dir(kind, r) for r in recs}
        rows = [(ROOT_LABEL, FolderPickScreen.option_id(""), here != {""})]
        rows += [
            (rel, FolderPickScreen.option_id(rel), here != {rel})
            for rel in sorted(self.dirs[kind], key=lambda r: [p.casefold() for p in r.split("/")])
        ]

        def got(oid: str | None) -> None:
            if oid is not None:
                self.move_into(kind, recs, oid.removeprefix(FolderPickScreen.PREFIX))

        self.editor.push_screen(FolderPickScreen(rows), got)

    def move_into(self, kind: str, recs: list, rel: str) -> None:
        """Move `recs` into folder `rel` of their kind (refused, naming it, when a file of the same name is there)."""
        root = self.root(kind)
        moves = [(r, root / rel / r.source.path.name) for r in recs]
        if (clash := self.clash(kind, moves)) is not None:
            self.editor.notify(clash, severity="error")
            return
        for rec, path in moves:
            self.relocate(kind, rec, path)
        self.marks = []
        self.changed(kind, lambda: self.node_of(recs[0]))
        self.editor.notify(f"Moved {len(recs)} into {rel or ROOT_LABEL} (on ctrl+s)", timeout=4)

    def clash(self, kind: str, moves: Iterable[tuple[object, Path]]) -> str | None:
        """Why the moves can't be made (a file of the same name in the target), naming it; None when they can."""
        moves = [(r, p) for r, p in moves if p != r.source.path]
        movers = {id(r) for r, _ in moves}
        held = {r.source.path for r in self.records(kind) if id(r) not in movers}
        seen: set[Path] = set()
        for rec, path in moves:
            # any file on disk there is taken (another record's, one moving away until ctrl+s, a deleted one's, one
            # the editor doesn't know), but the mover's own: moving back where it is on disk
            on_disk = path.exists() and path != rec.source.moved_from
            taken = path in held or path in seen or on_disk
            if taken:
                return f"{rec.label} can't move: {path.relative_to(self.root(kind)).as_posix()} is taken"
            seen.add(path)
        return None

    def relocate(self, kind: str, rec: object, path: Path) -> None:
        """The record's file is to be `path` (its file on disk stays `moved_from` until ctrl+s)."""
        src = rec.source
        if path == src.path:
            return
        if src.moved_from is None and not getattr(rec, "new", False):
            src.moved_from = src.path
        src.path = path
        src.rel = path.relative_to(self.root(kind)).as_posix()
        if src.moved_from == path:  # back where it is on disk
            src.moved_from = None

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
    def unsaved(self) -> set[str]:
        """What ctrl+s would do to folders and moved files: the moved records' new places, the folders made or gone."""
        out = set()
        for kind in KINDS:
            out |= {r.source.rel for r in self.records(kind) if r.source.moved_from is not None}
            out |= {f"{WORDS[kind]}/{d}/" for d in self.dirs[kind] - self.disk[kind]}
            out |= {f"{WORDS[kind]}/{d}/ (removed)" for d in self.disk[kind] - self.dirs[kind]}
        return out

    def moved(self) -> list:
        """Every live record whose file moves on ctrl+s."""
        return [r for k in KINDS for r in self.records(k) if r.source.moved_from is not None]

    def before_save(self, saved: list) -> None:
        """ctrl+s, before the records are written: the new folders, the links rewritten, the moved files copied."""
        for kind in KINDS:
            for d in sorted(self.dirs[kind] - self.disk[kind]):
                (self.root(kind) / d).mkdir(parents=True, exist_ok=True)
                saved.append(f"{WORDS[kind]}/{d}/ (new folder)")
        moved = self.moved()
        if not moved:
            return
        LinkRewriter(self.editor).rewrite()
        for rec in moved:
            old, new = rec.source.moved_from, rec.source.path
            new.parent.mkdir(parents=True, exist_ok=True)
            if old.is_file() and not rec.source.dirty:
                shutil.copyfile(old, new)  # the file as it is (its layout, its newline): only its place changes

    def after_save(self, saved: list) -> None:
        """ctrl+s, after the records are written: the old files of the moved ones go, then the emptied folders."""
        for rec in self.moved():
            old = rec.source.moved_from
            old.unlink(missing_ok=True)
            self.forget(rec, old)
            kind = self.kind_of(rec)
            saved.append(f"{rec.source.rel} (moved from {old.relative_to(self.root(kind)).as_posix()})")
            rec.source.moved_from = None
        for kind in KINDS:
            self.remove_dirs(kind, saved)
            self.disk[kind] = set(self.dirs[kind])

    def remove_dirs(self, kind: str, saved: list) -> None:
        """The folders a rename or delete left: removed when empty, deepest first; one still holding files stays."""
        gone = self.disk[kind] - self.dirs[kind]
        kept = []
        for d in sorted(gone, key=lambda r: -r.count("/")):
            p = self.root(kind) / d
            try:
                if p.is_dir():
                    p.rmdir()
                saved.append(f"{WORDS[kind]}/{d}/ (removed)")
            except OSError:
                kept.append(d)
        if kept:
            self.dirs[kind] |= set(kept)
            self.fill(kind)
            self.editor.notify(
                f"{', '.join(f'{WORDS[kind]}/{d}' for d in kept)}: still holds files the editor doesn't know: kept",
                severity="warning",
                timeout=8,
            )

    def forget(self, rec: object, old: Path) -> None:
        """The caches that knew a moved file by its old path drop it (maps, tilesets)."""
        if rec.source.kind == "map":
            self.editor.map_form.forget_map_file(old)
            self.editor.map_form.forget_map_file(rec.source.path)
        if rec.source.kind == "tileset":
            T.forget(old)
            T.forget(rec.source.path)


class LinkRewriter:
    """ctrl+s with moved files: every link the editor holds to one (or from a moved scenario or tournament) rewritten.

    A scenario's `map` (written by map_ref()), its presets' and wave fighters' `sheet` and a tournament's
    participants' and members' `sheet` (sheet_ref()); a record whose links change is marked unsaved, so it is written
    with the others, in its own layout. Links are resolved as the record's file sat on disk (its old folder).
    """

    def __init__(self, editor: EditorApp) -> None:
        """The editor whose records are rewritten."""
        self.editor = editor
        self.form = editor.scenario_form

    def rewrite(self) -> None:
        """Rewrite every scenario's and tournament's links that a move changes."""
        for doc in self.editor.scenarios:
            changed = self.map_link(doc)
            for e in [*doc.entries("fighters"), *(f for w in doc.waves() for f in w.get("fighters", []))]:
                changed |= self.sheet_link(doc, e)
            doc.source.dirty |= changed
        for doc in self.editor.tournaments:
            changed = False
            people = [*doc.participants(), *(m for t in doc.teams() or [] for m in t.get("members", []))]
            for e in people:
                changed |= self.sheet_link(doc, e)
            doc.source.dirty |= changed
        for doc in [*self.editor.campaigns, *self.editor.worlds]:
            changed = False
            for e in doc.people():
                changed |= self.sheet_link(doc, e)
            doc.source.dirty |= changed

    def map_link(self, doc: object) -> bool:
        """A scenario's `map`, written where its map moved; whether it changed."""
        target = self.form.scenario_map(doc)
        if target is None or target.source.moved_from is None:
            return False
        new = self.form.map_ref(target)
        if new == doc.data.get("map"):
            return False
        doc.data["map"] = new
        return True

    def sheet_link(self, doc: object, e: object) -> bool:
        """An entry's `sheet`, written where its sheet (or the record naming it) moved; whether it changed."""
        raw = e.get("sheet") if isinstance(e, dict) else None
        if not isinstance(raw, str) or not raw:
            return False
        src = doc.source
        old_folder = (src.moved_from or src.path).resolve().parent
        bases = self.form.scenario_sheet_bases()
        found = R.resolve_scenario_path(
            raw, old_folder, bases, exists=lambda q: self.form.sheet_owner_at(q) is not None
        )
        target = None if found is None else self.form.sheet_owner_at(found)
        if target is None or (target.source.moved_from is None and src.moved_from is None):
            return False
        key = target.source.path.resolve()
        still = R.resolve_scenario_path(raw, src.path.resolve().parent, bases, exists=lambda q: q.resolve() == key)
        if still is not None:
            return False
        e["sheet"] = self.form.sheet_ref(src.path.parent, target)
        return True
