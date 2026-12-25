"""Fighters' portraits (fighter-portraits): `<setting>/portraits/<name>.json`, small pictures of palette-indexed pixels.

A sheet's `portrait` names one; the web client's 3D view draws it on the fighter's card (`cards.ts`), sent with the map
by `fights.present.map.layers.ground_layers()`. The file is made by `fights-portrait` (`fights.portraiter`): `width`,
`height`, `palette` (`#rrggbb` colours), `rows` (a string a row: a hex digit a pixel, EMPTY for nothing) and `source`
(the hints it was made with, which only the importer reads).

Display only, and read with the standard library alone: the importer's packages never load in a game.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from fights.engine import paths
from fights.engine import settings as SET

PORTRAITS_PATH = paths.PORTRAITS  # settings.activate() points it at the active setting's layers
SUFFIX = ".json"
MAX_SIDE = 128  # a portrait's longest side, in pixels
MAX_COLOURS = 16  # a hex digit a pixel
EMPTY = "."  # a pixel of nothing
COLOUR = re.compile(r"#[0-9a-fA-F]{6}")
KEYS = ("width", "height", "palette", "rows")  # what a file must have; `source` may follow
_CACHE: dict[tuple[str, int], Portrait] = {}  # (file, mtime) -> the portrait


class PortraitError(ValueError):
    """A portrait file that can't be read or isn't valid; the message names the file and what is wrong."""


@dataclass(frozen=True)
class Portrait:
    """A portrait: its size in pixels, its colours, its rows from the top, and the hints it was made with."""

    width: int
    height: int
    palette: tuple[str, ...]
    rows: tuple[str, ...]
    source: dict = field(default_factory=dict, compare=False)

    def wire(self) -> dict:
        """What a client draws it from (the file without its `source`)."""
        return {"width": self.width, "height": self.height, "palette": list(self.palette), "rows": list(self.rows)}


def find(name: str) -> Path | None:
    """The file of portrait `name`: that of the first setting along the chain that has it (None: none)."""
    return SET.find_named(PORTRAITS_PATH, name, SUFFIX)


def names() -> list[str]:
    """Every portrait along the active chain, sorted."""
    return SET.names_in(PORTRAITS_PATH, SUFFIX)


def load(name: str) -> Portrait:
    """Portrait `name`, cached while its file is unchanged. PortraitError: none, or an invalid file."""
    path = find(name)
    if path is None:
        msg = f"no portrait {name!r} (portraits/{name}{SUFFIX} along the setting's chain)"
        raise PortraitError(msg)
    return read(path)


def read(path: str | Path) -> Portrait:
    """The portrait of the file at `path`, cached while the file is unchanged. PortraitError: invalid."""
    path = Path(path)
    try:
        key = (str(path.resolve()), path.stat().st_mtime_ns)
        if key not in _CACHE:
            _CACHE[key] = parse(json.loads(path.read_text(encoding="utf-8")), str(path))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as e:
        msg = f"{path}: can't read the portrait ({e})"
        raise PortraitError(msg) from e
    return _CACHE[key]


def error(name: str) -> str | None:
    """Why portrait `name` can't be drawn (not found, or invalid), else None."""
    try:
        load(name)
    except PortraitError as e:
        return str(e)
    return None


def parse(data: object, where: str = "portrait") -> Portrait:
    """A portrait file's content, checked; `where` names it in the errors."""
    if problem := _problem(data):
        msg = f"{where}: {problem}"
        raise PortraitError(msg)
    d: dict = data  # type: ignore[assignment]  checked above
    return Portrait(d["width"], d["height"], tuple(d["palette"]), tuple(d["rows"]), d.get("source", {}))


def _problem(data: object) -> str | None:
    """What is wrong with a portrait file's content (None: nothing)."""
    if not isinstance(data, dict):
        return "not a JSON object"
    if missing := [k for k in KEYS if k not in data]:
        return f"no {', '.join(missing)}"
    if extra := sorted(set(data) - {*KEYS, "source"}):
        return f"unknown {', '.join(extra)}"
    for side in ("width", "height"):
        if type(data[side]) is not int or not 1 <= data[side] <= MAX_SIDE:
            return f"{side} must be a whole number from 1 to {MAX_SIDE}"
    if not isinstance(data.get("source", {}), dict):
        return "source must be an object"
    return _palette_problem(data["palette"]) or _rows_problem(
        data["rows"], data["width"], data["height"], len(data["palette"])
    )


def _palette_problem(palette: object) -> str | None:
    """What is wrong with a portrait's palette (None: nothing)."""
    if not isinstance(palette, list) or not 1 <= len(palette) <= MAX_COLOURS:
        return f"palette must be a list of 1 to {MAX_COLOURS} colours"
    if bad := [c for c in palette if not isinstance(c, str) or not COLOUR.fullmatch(c)]:
        return f"palette: {bad[0]!r} is not a #rrggbb colour"
    return None


def _rows_problem(rows: object, width: int, height: int, colours: int) -> str | None:
    """What is wrong with a portrait's rows (None: nothing), naming the row, counted from 1."""
    if not isinstance(rows, list) or len(rows) != height:
        return f"rows must be a list of {height} strings (the height)"
    known = {EMPTY, *(f"{i:x}" for i in range(colours)), *(f"{i:X}" for i in range(colours))}
    for n, row in enumerate(rows, 1):
        if not isinstance(row, str) or len(row) != width:
            return f"row {n} must be a string of {width} characters (the width)"
        if bad := sorted(set(row) - known):
            return f"row {n} holds {bad[0]!r}, which is neither {EMPTY!r} nor one of the palette's {colours} colours"
    return None
