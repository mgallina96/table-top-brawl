"""The editor's folders without Textual: the one-file kinds, their folders' paths, a record's folder and label marks.

Fighters, maps, scenarios, tournaments, campaigns, worlds and tilesets are one record per file; their folders hold
subfolders. These are the pure parts the Textual editor's `Folders` (`fights.ui.editor.folders`, which re-exports
them) and the tree computed from the model (`fights.present.editor.tree`) share: folder paths as posix strings
relative to the kind's folder ("" its root), which folder a record is in, and a record's label with its marks.
"""

from __future__ import annotations

from pathlib import Path

from rich.markup import escape

KINDS = ("fighter", "map", "scenario", "tournament", "campaign", "world", "tileset")  # the one-file kinds, with folders
ROOT_ATTR = {
    "fighter": "fighters_root",
    "map": "maps_root",
    "scenario": "scenarios_root",
    "tournament": "tournaments_root",
    "campaign": "campaigns_root",
    "world": "worlds_root",
    "tileset": "tilesets_root",
}  # where the model keeps each kind's folder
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
RECORD_LISTS = {
    "map": "maps",
    "scenario": "scenarios",
    "tournament": "tournaments",
    "campaign": "campaigns",
    "world": "worlds",
    "tileset": "tilesets",
}  # a one-file kind (fighters aside) -> the model's list of its records
MARK = "● "  # before a marked record's label
UNSAVED = "* "  # before an unsaved (written or moved) record's label
ROOT_LABEL = "(root)"  # the kind's own folder in the move picker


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


def folder_order(rel: str) -> list[str]:
    """The sort key of a folder: its parts, any case (the tree lists folders so)."""
    return [p.casefold() for p in rel.split("/")]


def kind_of(rec: object) -> str | None:
    """A record's one-file kind (fighter, map, scenario, ...), None for any other."""
    src = getattr(rec, "source", None)
    return SOURCE_KIND.get(getattr(src, "kind", None))


def rel_dir(root: Path | None, rec: object) -> str:
    """The folder a record is in, relative to its kind's folder `root` ("" at its root, or outside it)."""
    try:
        rel = rec.source.path.parent.relative_to(Path(root)).as_posix()  # type: ignore[attr-defined]
    except ValueError, TypeError:
        return ""
    return "" if rel == "." else rel


def pending(rec: object) -> bool:
    """Whether ctrl+s writes or moves the record's file."""
    src = rec.source  # type: ignore[attr-defined]
    return bool(src.dirty or getattr(src, "moved_from", None) is not None)


def note(text: str, source: object, key: str | None = None) -> str:
    """A tree label (markup) marked by where its record comes from: dimmed "from base", or "overrides base"."""
    origin = getattr(source, "origin", None)
    if origin is not None:
        return f"[dim]{escape(text)} · from {origin}[/dim]"
    over = source.overrides if key is None else source.entry_overrides.get(key.lower())  # type: ignore[attr-defined]
    if over:
        return f"{escape(text)} [dim]· overrides {over}[/dim]"
    return text
