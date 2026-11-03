"""The editor's Export without Textual: which record it writes, where, and the writing.

Fighters, maps, scenarios, tournaments and tilesets live in `<uuid4>.json` files (filenames.py); Export writes the
open one, as it stands in the editor (unsaved edits too), to `<slug of its name>.json` (`_2`, `_3`, ... when taken)
in a folder asked for, default `paths.EXPORTS`, in the record's own layout and newline, its links unchanged.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from fights.engine import paths
from fights.present.editor.dialogs import Ask
from fights.present.editor.docs import numbered, slug, write_atomic

if TYPE_CHECKING:
    from fights.present.editor.docs import Source

DOC_OF_KIND = {
    "map": "map",
    "scenario": "scenario",
    "tournament": "tournament",
    "campaign": "campaign",
    "world": "world",
    "tileset": "tileset_doc",
}  # what Export acts on -> the model's attribute holding the open record of that kind (a fighter is its owner)
ONLY_FILES = (
    "Only fighters, maps, scenarios, tournaments, campaigns, worlds and tilesets export (each is a file of its own)"
)


def export_source(editor: object) -> tuple[str, Source] | None:
    """The record Export acts on, as (its name, its Source), or None (not a one-file record, or none open).

    `editor`: the model, or anything with its `target_kind()`, `owner` and open records.
    """
    kind = editor.target_kind()  # type: ignore[attr-defined]
    if kind == "fighter":
        o = editor.owner  # type: ignore[attr-defined]
        if o is None or o.scope != "sheet":
            return None
        return str(o.source.data.get("name") or o.label), o.source
    doc = getattr(editor, DOC_OF_KIND[kind]) if kind in DOC_OF_KIND else None
    return None if doc is None else (doc.name, doc.source)


def export_path(folder: Path, name: str) -> Path:
    """`<slug of name>.json` in `folder`, numbered `_2`, `_3`, ... when that file exists."""
    stem = numbered(slug(name), lambda s: (folder / f"{s}.json").exists(), "_")
    return folder / f"{stem}.json"


def write_export(src: Source, folder: Path, name: str) -> Path:
    """Write the record of `src` (as held in memory) into `folder` under its name; the file written."""
    folder.mkdir(parents=True, exist_ok=True)
    out = export_path(folder, name)
    write_atomic(out, src.text())
    return out


def export_asks() -> list[Ask]:
    """The Export dialog's one row: the folder, prefilled with paths.EXPORTS."""
    return [Ask("folder", label="folder", default=str(paths.EXPORTS))]


def check_export(v: dict) -> str | None:
    """Why the Export dialog's answer won't do, or None."""
    return None if v["folder"] else "Name a folder."


def export_heading(name: str) -> str:
    """The Export dialog's heading."""
    return f"Export {name} (a readable copy)"


def do_export(src: Source, folder: str, name: str) -> tuple[str, bool]:
    """Write the export: (what to say, whether it went)."""
    try:
        out = write_export(src, Path(folder), name)
    except OSError as e:
        return f"Not exported: {e}", False
    return f"Exported {name} to {out}", True
