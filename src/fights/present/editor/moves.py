"""The editor's folders, marks and moves on the model, without Textual (what `Folders` did on the tree's nodes).

`FolderModel` keeps each one-file kind's folders as staged until ctrl+s (`dirs`) beside the folders on disk
(`disk`), the marked records, and where New puts a record (`here`, the folder of the node last highlighted). A
moved record's `Source.path` is its new place and `Source.moved_from` its file on disk until ctrl+s. On save the new
folders are made, the links the editor holds to a moved file are rewritten (`LinkRewriter`: a scenario's `map`, a
preset's and wave fighter's `sheet`, a tournament's, a campaign's and a world's people's `sheet`), each moved file is
copied to its new place, the records are written, then the old files go and the emptied folders are removed (never
recursively). The editor presenter asks and tells around it (its dialogs, its notices); the Textual editor's
`Folders` (`fights.ui.editor.folders`) is this with the tree's nodes.
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import TYPE_CHECKING

from fights.engine import filenames as FN
from fights.engine import resolve as R
from fights.engine import tilesets as T
from fights.present.editor.folders import (
    KINDS,
    RECORD_LISTS,
    ROOT_ATTR,
    ROOT_LABEL,
    WORDS,
    disk_dirs,
    folder_order,
    join_rel,
    kind_of,
    moved_rel,
    parent_rel,
    pending,
    rel_dir,
    under,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

MARKABLE = "Only fighters, maps, scenarios, tournaments and tilesets can be marked"
HIGHLIGHT_KIND = "Highlight the fighters, maps, scenarios, tournaments or tilesets first"
HIGHLIGHT_FOLDER = "Highlight a folder to rename it"
NOTHING_TO_MOVE = "Mark records (m) or highlight one to move it"
PICK_TITLE = "Move into which folder (Enter)? The dimmed one holds them already. Esc cancels"


def folder_rows(dirs: set[str], here: set[str]) -> list[tuple[str, str, bool]]:
    """Move's picker rows: (label, folder rel, whether it can be picked), the root first; `here` the records' folders.

    The folder every record is in already can't be picked (the picker dims it).
    """
    rows = [(ROOT_LABEL, "", here != {""})]
    rows += [(rel, rel, here != {rel}) for rel in sorted(dirs, key=folder_order)]
    return rows


def moved_note(n: int, rel: str) -> str:
    """The notice after a move."""
    return f"Moved {n} into {rel or ROOT_LABEL} (on ctrl+s)"


class FolderModel:
    """The one-file kinds' folders as the editor holds them, the marks and the moves (the module's docstring)."""

    def __init__(self, model: object) -> None:
        """The folders on disk of every kind's folder of `model`; no mark, nothing highlighted."""
        self.model = model
        self.disk = {k: disk_dirs(self.root(k)) for k in KINDS}
        self.dirs = {k: set(v) for k, v in self.disk.items()}
        self.marks: list = []
        self.here: tuple[str, str] | None = None
        self.folder_at: tuple[str, str] | None = None
        self.kept: list[str] = []  # after a save: the folders still holding files the editor doesn't know, kept
        self.forget_file: Callable[[object, Path], None] | None = None  # a moved file's caches (the maps')

    # ------------------------------------------------------------------ the kinds
    def root(self, kind: str) -> Path | None:
        """The kind's folder (None: the editor has none)."""
        r = getattr(self.model, ROOT_ATTR[kind], None)
        return None if r is None else Path(r)

    def records(self, kind: str) -> list:
        """The live records of `kind`."""
        if kind == "fighter":
            return self.model.sheet_owners()  # type: ignore[attr-defined]
        return getattr(self.model, RECORD_LISTS[kind])

    @staticmethod
    def kind_of(rec: object) -> str | None:
        """A record's kind (fighter, map, scenario, tournament, tileset), None for any other."""
        return kind_of(rec)

    def rel_dir(self, kind: str, rec: object) -> str:
        """The folder a record is in, relative to its kind's folder ("" at its root)."""
        return rel_dir(self.root(kind), rec)

    def count(self, kind: str, rel: str) -> int:
        """How many records folder `rel` holds, its subfolders included."""
        return sum(1 for r in self.records(kind) if under(self.rel_dir(kind, r), rel))

    def folder_label(self, kind: str, rel: str) -> str:
        """A folder node's label: its name and how many records it holds."""
        return f"{rel.rpartition('/')[2]} ({self.count(kind, rel)})"

    @staticmethod
    def pending(rec: object) -> bool:
        """Whether ctrl+s writes or moves the record's file."""
        return pending(rec)

    def marked(self, rec: object) -> bool:
        """Whether `rec` is marked."""
        return any(m is rec for m in self.marks)

    # ------------------------------------------------------------------ the highlight
    def highlight_folder(self, kind: str, rel: str) -> None:
        """A folder node highlighted: New goes into it."""
        self.here = self.folder_at = (kind, rel)

    def highlight_group(self, kind: str) -> None:
        """A one-file kind's group highlighted: New goes into its root."""
        self.folder_at = None
        self.here = (kind, "")

    def highlight_record(self, rec: object | None) -> None:
        """Another node highlighted (`rec`, its one-file record if it is one): New goes into the record's folder."""
        self.folder_at = None
        kind = self.kind_of(rec) if rec is not None else None
        if kind is not None:
            self.here = (kind, self.rel_dir(kind, rec))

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
        p = self.root(kind) / rel  # type: ignore[operator]
        if any(d.casefold() == rel.casefold() for d in self.dirs[kind]) or (p.exists() and not p.is_dir()):
            return f"Something is already named {name!r} there."
        return None

    def new_folder_place(self) -> tuple[str, str, str] | None:
        """Where New folder makes one: (kind, parent rel, the dialog's heading), None when nowhere."""
        if self.here is None or self.root(self.here[0]) is None:
            return None
        kind, parent = self.here
        where = f"{WORDS[kind]}/{parent}" if parent else WORDS[kind]
        return kind, parent, f"New folder in {where} (made on ctrl+s)"

    def add_folder(self, kind: str, parent: str, name: str) -> str:
        """Folder `name` made in `parent` (on ctrl+s); its rel."""
        rel = join_rel(parent, name)
        self.dirs[kind].add(rel)
        return rel

    def rename_check(self, kind: str, old: str, name: str) -> str | None:
        """Why folder `old` can't be renamed `name` (None: it can, or the name is the same)."""
        if name == old.rpartition("/")[2]:
            return None
        return self.name_problem(kind, parent_rel(old), name)

    def rename(self, kind: str, old: str, name: str) -> tuple[str | None, str | None]:
        """Folder `old` renamed `name`: (its new rel, why not); (None, None) when the name is the same."""
        if name == old.rpartition("/")[2]:
            return None, None
        new = join_rel(parent_rel(old), name)
        return new, self.regroup(kind, old, new)

    def delete_question(self, kind: str, rel: str) -> tuple[str, str | None]:
        """Delete on folder `rel`: (the question, why it can't be deleted or None)."""
        into = parent_rel(rel)
        n = self.count(kind, rel)
        if (clash := self.clash(kind, self.regroup_moves(kind, rel, into))) is not None:
            return "", f"Can't delete {rel!r}: {clash}"
        place = f"'{into}'" if into else f"the {WORDS[kind]} folder"
        return (
            f"Delete the folder {rel!r}? Its {n} record{'s' if n != 1 else ''} and its subfolders move up into "
            f"{place}; no record is deleted. (Nothing changes on disk until ctrl+s.)"
        ), None

    def regroup_moves(self, kind: str, old: str, new: str) -> list[tuple[object, Path]]:
        """(record, new path) for every record under folder `old` once it becomes `new` (a rename, a delete)."""
        root = self.root(kind)
        return [
            (r, root / moved_rel(self.rel_dir(kind, r), old, new) / r.source.path.name)  # type: ignore[operator]
            for r in self.records(kind)
            if under(self.rel_dir(kind, r), old)
        ]

    def regroup(self, kind: str, old: str, new: str) -> str | None:
        """Folder `old` becomes `new` (a rename, or a delete into its parent; same-name subfolders merge).

        Why it can't (a file in the way), else None.
        """
        moves = self.regroup_moves(kind, old, new)
        if (clash := self.clash(kind, moves)) is not None:
            return clash
        dirs = {moved_rel(d, old, new) if under(d, old) else d for d in self.dirs[kind]}
        self.dirs[kind] = {d for d in dirs if d}  # a set: a subfolder meeting one of its name in the parent merges
        for rec, path in moves:
            self.relocate(kind, rec, path)
        return None

    # ------------------------------------------------------------------ marks and moves
    def toggle_mark(self, rec: object) -> None:
        """Mark or unmark `rec` (marks of another kind cleared first)."""
        if self.marks and self.kind_of(self.marks[0]) != self.kind_of(rec):
            self.marks = []
        if self.marked(rec):
            self.marks = [m for m in self.marks if m is not rec]
        else:
            self.marks.append(rec)

    def moving(self, highlighted: object | None) -> list:
        """What Move moves: the marked records still live, else the highlighted record."""
        live = [m for m in self.marks if any(m is r for r in self.records(self.kind_of(m)))]  # type: ignore[arg-type]
        if live:
            return live
        return [highlighted] if highlighted is not None and self.kind_of(highlighted) is not None else []

    def move_rows(self, recs: list) -> list[tuple[str, str, bool]]:
        """The picker's rows for moving `recs` (folder_rows())."""
        kind = self.kind_of(recs[0]) or ""
        return folder_rows(self.dirs[kind], {self.rel_dir(kind, r) for r in recs})

    def move_into(self, kind: str, recs: list, rel: str) -> str | None:
        """Move `recs` into folder `rel` of their kind: why not (a file of the same name there), else None."""
        root = self.root(kind)
        moves = [(r, root / rel / r.source.path.name) for r in recs]  # type: ignore[operator]
        if (clash := self.clash(kind, moves)) is not None:
            return clash
        for rec, path in moves:
            self.relocate(kind, rec, path)
        self.marks = []
        return None

    def clash(self, kind: str, moves: Iterable[tuple[object, Path]]) -> str | None:
        """Why the moves can't be made (a file of the same name in the target), naming it; None when they can."""
        moves = [(r, p) for r, p in moves if p != r.source.path]  # type: ignore[attr-defined]
        movers = {id(r) for r, _ in moves}
        held = {r.source.path for r in self.records(kind) if id(r) not in movers}
        seen: set[Path] = set()
        for rec, path in moves:
            # any file on disk there is taken (another record's, one moving away until ctrl+s, a deleted one's, one
            # the editor doesn't know), but the mover's own: moving back where it is on disk
            on_disk = path.exists() and path != rec.source.moved_from  # type: ignore[attr-defined]
            if path in held or path in seen or on_disk:
                where = path.relative_to(self.root(kind)).as_posix()  # type: ignore[arg-type]
                return f"{rec.label} can't move: {where} is taken"  # type: ignore[attr-defined]
            seen.add(path)
        return None

    def relocate(self, kind: str, rec: object, path: Path) -> None:
        """The record's file is to be `path` (its file on disk stays `moved_from` until ctrl+s)."""
        src = rec.source  # type: ignore[attr-defined]
        if path == src.path:
            return
        if src.moved_from is None and not getattr(rec, "new", False):
            src.moved_from = src.path
        src.path = path
        src.rel = path.relative_to(self.root(kind)).as_posix()  # type: ignore[arg-type]
        if src.moved_from == path:  # back where it is on disk
            src.moved_from = None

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
                (self.root(kind) / d).mkdir(parents=True, exist_ok=True)  # type: ignore[operator]
                saved.append(f"{WORDS[kind]}/{d}/ (new folder)")
        moved = self.moved()
        if not moved:
            return
        LinkRewriter(self.model).rewrite()
        for rec in moved:
            old, new = rec.source.moved_from, rec.source.path
            new.parent.mkdir(parents=True, exist_ok=True)
            if old.is_file() and not rec.source.dirty:
                shutil.copyfile(old, new)  # the file as it is (its layout, its newline): only its place changes

    def after_save(self, saved: list) -> None:
        """ctrl+s, after the records are written: the old files of the moved ones go, then the emptied folders.

        A folder still holding files the editor doesn't know stays (`kept` says which).
        """
        self.kept = []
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

    def remove_dirs(self, kind: str, saved: list) -> list[str]:
        """The folders a rename or delete left: removed when empty, deepest first; one still holding files stays.

        The folders kept (also said in `kept`).
        """
        gone = self.disk[kind] - self.dirs[kind]
        kept = []
        for d in sorted(gone, key=lambda r: -r.count("/")):
            p = self.root(kind) / d  # type: ignore[operator]
            try:
                if p.is_dir():
                    p.rmdir()
                saved.append(f"{WORDS[kind]}/{d}/ (removed)")
            except OSError:
                kept.append(d)
        if kept:
            self.dirs[kind] |= set(kept)
            self.kept.append(
                f"{', '.join(f'{WORDS[kind]}/{d}' for d in kept)}: still holds files the editor doesn't know: kept"
            )
        return kept

    def forget(self, rec: object, old: Path) -> None:
        """The caches that knew a moved file by its old path drop it (maps through `forget_file`, tilesets)."""
        if self.forget_file is not None:
            self.forget_file(rec, old)
        if rec.source.kind == "tileset":  # type: ignore[attr-defined]
            T.forget(old)
            T.forget(rec.source.path)  # type: ignore[attr-defined]


class LinkRewriter:
    """ctrl+s with moved files: every link the editor holds to one (or from a moved record) rewritten, on the model.

    A scenario's `map` (the model's map_ref()), its presets' and wave fighters' `sheet` and a tournament's,
    campaign's or world's people's `sheet` (sheet_ref()); a record whose links change is marked unsaved, so it is
    written with the others, in its own layout. Links are resolved as the record's file sat on disk (its old folder).
    """

    def __init__(self, model: object) -> None:
        """The editor model whose records are rewritten."""
        self.model = model

    def rewrite(self) -> None:
        """Rewrite every scenario's, tournament's, campaign's and world's links that a move changes."""
        m = self.model
        for doc in m.scenarios:  # type: ignore[attr-defined]
            changed = self.map_link(doc)
            for e in [*doc.entries("fighters"), *(f for w in doc.waves() for f in w.get("fighters", []))]:
                changed |= self.sheet_link(doc, e)
            doc.source.dirty |= changed
        for doc in m.tournaments:  # type: ignore[attr-defined]
            changed = False
            people = [*doc.participants(), *(x for t in doc.teams() or [] for x in t.get("members", []))]
            for e in people:
                changed |= self.sheet_link(doc, e)
            doc.source.dirty |= changed
        for doc in [*m.campaigns, *m.worlds]:  # type: ignore[attr-defined]
            changed = False
            for e in doc.people():
                changed |= self.sheet_link(doc, e)
            doc.source.dirty |= changed

    def map_link(self, doc: object) -> bool:
        """A scenario's `map`, written where its map moved; whether it changed."""
        m = self.model
        target = m.scenario_map(doc)  # type: ignore[attr-defined]
        if target is None or target.source.moved_from is None:
            return False
        new = m.map_ref(target)  # type: ignore[attr-defined]
        if new == doc.data.get("map"):  # type: ignore[attr-defined]
            return False
        doc.data["map"] = new  # type: ignore[attr-defined]
        return True

    def sheet_link(self, doc: object, e: object) -> bool:
        """An entry's `sheet`, written where its sheet (or the record naming it) moved; whether it changed."""
        raw = e.get("sheet") if isinstance(e, dict) else None
        if not isinstance(raw, str) or not raw:
            return False
        m = self.model
        src = doc.source  # type: ignore[attr-defined]
        old_folder = (src.moved_from or src.path).resolve().parent
        bases = m.scenario_sheet_bases()  # type: ignore[attr-defined]
        at = m.sheet_owner_at  # type: ignore[attr-defined]
        found = R.resolve_scenario_path(raw, old_folder, bases, exists=lambda q: at(q) is not None)
        target = None if found is None else at(found)
        if target is None or (target.source.moved_from is None and src.moved_from is None):
            return False
        key = target.source.path.resolve()
        still = R.resolve_scenario_path(raw, src.path.resolve().parent, bases, exists=lambda q: q.resolve() == key)
        if still is not None:
            return False
        e["sheet"] = m.sheet_ref(src.path.parent, target)  # type: ignore[attr-defined, index]
        return True
