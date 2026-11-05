"""Tilesets (<setting>/tiles/*.json, schema.Tileset): how the map's cells are drawn.

Display only, and no Textual here, so balance.lint_map() can check a map's named tiles; mapview draws with them
(mapview.load_tileset() is this one).
"""

from __future__ import annotations

import json
from pathlib import Path

from fights.engine import filenames as FN
from fights.engine import paths, schema

TILES_PATH = paths.TILES
TILESETS = ("dark", "light", "ascii")  # shipped in <setting>/tiles/, found by their `name`
_TILESETS: dict = {}  # name or path as given -> loaded tileset
_FROM: dict = {}  # name or path as given -> the file it was read from (forget())


def load_tileset(name_or_path: str | Path | dict | None = None) -> dict:
    """A tileset (schema.Tileset) by path, else by name (`dark`, `light`, `ascii`).

    A name is <setting>/tiles/<name>.json, else the file of <setting>/tiles/ whose `name` it is (FN.find_by_name()).

    None = `ascii`, the drawing before tiles. A loaded tileset (a dict) is returned as is. Cached; a broken file is a
    SystemExit.
    """
    if isinstance(name_or_path, dict):
        return name_or_path
    key = "ascii" if name_or_path is None else str(name_or_path)
    if key in _TILESETS:
        return _TILESETS[key]
    path = Path(key)
    if path.suffix != ".json" and not path.exists():
        path = TILES_PATH / f"{key}.json"
        if not path.is_file():
            path = FN.find_by_name(key, TILES_PATH) or path
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError) as e:
        msg = f"{path}: can't read the tileset ({e})"
        raise SystemExit(msg) from e
    if err := schema.tileset_error(data):
        msg = f"{path}: {err}"
        raise SystemExit(msg)
    ts = {k: v for k, v in data.items() if not k.startswith("_")}
    ts["_memo"] = {}  # (floor, tile, tags, blocks) -> tile name (tile_name())
    _TILESETS[key] = ts
    _FROM[key] = path.resolve()
    return ts


def tile_name(tileset: dict, entry: dict, *, floor: bool = False) -> str:
    """The tile a legend entry (a grid cell kind) is drawn with.

    Its own `tile` when the tileset has it, else the floor's tile for the floor, else the first default rule whose tags
    the entry all has (and whose `blocks`, if given, matches).
    """
    key = (floor, entry.get("tile"), tuple(entry.get("tags") or ()), bool(entry.get("blocks")))
    memo = tileset.setdefault("_memo", {})
    if key not in memo:
        own = entry.get("tile")
        if own and own in tileset["tiles"]:
            memo[key] = own
        elif floor:
            memo[key] = tileset["floor"]
        else:
            tags = set(key[2])
            memo[key] = next(
                r["tile"]
                for r in tileset["defaults"]
                if set(r.get("tags") or ()) <= tags and r.get("blocks") in (None, key[3])
            )
    return memo[key]


def forget(path: str | Path) -> None:
    """Drop a tileset file from the cache (it was saved or deleted).

    The next load_tileset() of it, by path or by name, reads the file again.
    """
    p = Path(path)
    key = p.resolve()
    names = {p.stem} if key.parent == TILES_PATH.resolve() else set()
    for k in list(_TILESETS):
        kp = Path(k)
        if k in names or _FROM.get(k) == key or (kp.suffix == ".json" and kp.resolve() == key):
            del _TILESETS[k]
            _FROM.pop(k, None)


MARKS_OPACITY = 0.65  # how strongly the ground marks are drawn (map-effects), unless a tileset's `marks` says otherwise
MARK_COLOURS = {"blood": "#6a0d0d", "scorch": "#060403"}  # what a mark's tint mixes toward
MARK_GLYPHS = {  # a mark's glyph on bare floor, picked by its seed (a scorch's first one at its area's origin)
    "drip": [", ", " ."],
    "spray": [", "],
    "blood": ["░ "],
    "pool": [],
    "scorch": ["∴ ", ": "],
    "singe": [". "],
}


def marks_of(tileset: dict) -> dict:
    """A tileset's look of the ground marks: `opacity`, `blood`, `scorch`, `glyphs` (a key left out: its default)."""
    own = tileset.get("marks") or {}
    opacity = own.get("opacity")
    return {
        "opacity": MARKS_OPACITY if opacity is None else float(opacity),
        "blood": own.get("blood") or MARK_COLOURS["blood"],
        "scorch": own.get("scorch") or MARK_COLOURS["scorch"],
        "glyphs": {**MARK_GLYPHS, **(own.get("glyphs") or {})},
    }
