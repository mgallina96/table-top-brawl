"""Fighters' icons (creature-icons): `<setting>/icons/<name>.svg`, a restricted SVG read into shapes as data.

A sheet or creature template's `icon` names one; the web client draws it over the fighter's footprint in a `layers`
session (`fights.present.map.layers.ground_layers()`). Only the root `svg` (`viewBox="0 0 100 100"`), `g` without
attributes, and `path` / `circle` / `ellipse` / `rect` shapes with exactly one class of SHAPE_CLASSES, optionally
followed by DOTS (glyph-icons: the browser draws what the shape covers in braille dots), are read: the fill and stroke
come from the class, never from the file, and no markup ever reaches the client (only the shapes'
numbers and path data). The file is parsed by the standard library's XML parser after refusing a DOCTYPE (so no
entity is ever expanded and nothing external is fetched).

The root may carry BASELINE_ATTR (glyph-icons): the icon's own baseline in view box units, 0 to 100 (where its feet
are; DEFAULT_BASELINE when absent), which the browser puts on the bottom row's baseline (baseline()).

Display only, engine side (no Textual): `balance` lints a sheet's icon with it. While `lent()` is open, the icons it
lends stand for the setting's files of those names (icon-preview: the last good read of a file being edited).
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import TYPE_CHECKING

from fights.engine import paths

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping

ICONS_PATH = paths.ICONS  # settings.activate() points it at the active setting's layers
SUFFIX = ".svg"
VIEW_BOX = "0 0 100 100"
VIEW_SIZE = 100  # the view box's side
SHAPE_CLASSES = ("body", "shade", "line", "cut")  # silhouette, darker inside, panel lines, holes in the floor
DOTS = "dots"  # the optional second class token: the shape is drawn in braille dots (glyph-icons)
SHAPES = {  # a shape's tag -> its required and optional attributes (besides `class`)
    "path": (("d",), ()),
    "circle": (("cx", "cy", "r"), ()),
    "ellipse": (("cx", "cy", "rx", "ry"), ()),
    "rect": (("x", "y", "width", "height"), ("rx",)),
}
SVG_NS = "{http://www.w3.org/2000/svg}"
PATH_DATA = re.compile(r"[MmLlHhVvCcSsQqTtAaZz0-9eE.,+\-\s]*")  # what a path's `d` may hold: commands and numbers
NUMBER = re.compile(r"[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?")
BASELINE_ATTR = "data-baseline"  # the root's optional attribute: the icon's baseline (glyph-icons)
DEFAULT_BASELINE = 100.0  # an icon's baseline when its root names none: the view box's bottom
_CACHE: dict[tuple[str, int], tuple] = {}  # (file, mtime) -> (its shapes, its baseline)

Shape = tuple[str, str, dict, bool]  # (class, tag, attributes: `d` a string, the rest numbers; drawn in dots)
_LENT: ContextVar[Mapping[str, tuple] | None] = ContextVar(
    "icons_lent", default=None
)  # lent(): name -> (shapes, baseline)


class IconError(ValueError):
    """An icon file that can't be read or isn't a valid icon; the message names the file and the element."""


def _layers() -> list[tuple[Path, frozenset[str]]]:
    """The icon folders along the active chain, own first, each with the names the layers before it hide."""
    folders = getattr(ICONS_PATH, "folders", None)
    if folders is None:
        return [(Path(ICONS_PATH), frozenset())]
    return [(Path(f), ICONS_PATH.hidden_above(i)) for i, f in enumerate(folders)]


def find(name: str) -> Path | None:
    """The file of icon `name`: `icons/<name>.svg` of the first setting along the chain that has it (None: none)."""
    if not isinstance(name, str) or not name or "/" in name or "\\" in name or name.startswith("."):
        return None
    for folder, hidden in _layers():
        if name.lower() in hidden:
            return None
        path = folder / f"{name}{SUFFIX}"
        if path.is_file():
            return path
    return None


def names() -> list[str]:
    """Every icon along the active chain (the first setting that has a name wins; a hidden one is left out), sorted."""
    seen: set[str] = set()
    for folder, hidden in _layers():
        if folder.is_dir():
            seen |= {p.stem for p in folder.glob(f"*{SUFFIX}") if p.is_file() and p.stem.lower() not in hidden}
    return sorted(seen)


@contextmanager
def lent(icons: Mapping[str, tuple[tuple[Shape, ...], float]]) -> Iterator[None]:
    """While open, `icons` ({name: (shapes, baseline)}) stand for the setting's files of those names.

    load(), baseline() and error() answer from them (icon-preview: a file being edited, its last good read kept
    while a save is broken, or an SVG outside any setting).
    """
    token = _LENT.set({**(_LENT.get() or {}), **icons})
    try:
        yield
    finally:
        _LENT.reset(token)


def load(name: str) -> tuple[Shape, ...]:
    """Icon `name`'s shapes, in document order: `(class, tag, attrs, dots)` (the module). IconError: none or invalid."""
    if (got := (_LENT.get() or {}).get(name)) is not None:
        return got[0]
    path = find(name)
    if path is None:
        msg = f"no icon {name!r} (icons/{name}{SUFFIX} along the setting's chain)"
        raise IconError(msg)
    return read(path)


def baseline(name: str) -> float:
    """Icon `name`'s baseline in view box units (BASELINE_ATTR, DEFAULT_BASELINE without it). IconError: as load()."""
    if (got := (_LENT.get() or {}).get(name)) is not None:
        return got[1]
    path = find(name)
    if path is None:
        load(name)  # raises the not-found error
    return _read(path)[1]


def read(path: str | Path) -> tuple[Shape, ...]:
    """The shapes of the icon file at `path` (cached while the file is unchanged). IconError: invalid."""
    return _read(path)[0]


def _read(path: str | Path) -> tuple[tuple[Shape, ...], float]:
    """The shapes and the baseline of the icon file at `path`, cached while the file is unchanged."""
    path = Path(path)
    try:
        key = (str(path.resolve()), path.stat().st_mtime_ns)
    except OSError as e:
        msg = f"{path}: can't read the icon ({e})"
        raise IconError(msg) from e
    if key not in _CACHE:
        _CACHE[key] = parse_icon(path.read_bytes(), str(path))
    return _CACHE[key]


def error(name: str) -> str | None:
    """Why icon `name` can't be drawn (not found, or invalid), else None."""
    try:
        load(name)
    except IconError as e:
        return str(e)
    return None


def parse(data: bytes | str, where: str = "icon") -> tuple[Shape, ...]:
    """An icon file's content as shapes; `where` names it in the errors."""
    return parse_icon(data, where)[0]


def parse_icon(data: bytes | str, where: str = "icon") -> tuple[tuple[Shape, ...], float]:
    """An icon file's content as (shapes, baseline); `where` names it in the errors."""
    text = data.decode("utf-8", errors="replace") if isinstance(data, bytes) else data
    if re.search(r"<!(DOCTYPE|ENTITY)", text, re.IGNORECASE):
        msg = f"{where}: a DOCTYPE or an entity is not allowed"
        raise IconError(msg)
    try:
        root = ET.fromstring(text)  # noqa: S314  no DOCTYPE (refused above): no entity, nothing external
    except ET.ParseError as e:
        msg = f"{where}: not valid XML ({e})"
        raise IconError(msg) from e
    if _tag(root) != "svg":
        msg = f"{where}: the root is <{_tag(root)}>, not <svg>"
        raise IconError(msg)
    extra = set(root.attrib) - {"viewBox", BASELINE_ATTR}
    if extra:
        msg = f"{where}: <svg> has {_names(extra)} (only viewBox and {BASELINE_ATTR})"
        raise IconError(msg)
    if " ".join(root.attrib.get("viewBox", "").split()) != VIEW_BOX:
        msg = f'{where}: <svg> needs viewBox="{VIEW_BOX}"'
        raise IconError(msg)
    base = root.attrib.get(BASELINE_ATTR)
    if base is None:
        line = DEFAULT_BASELINE
    elif NUMBER.fullmatch(base.strip()) and 0 <= float(base) <= VIEW_SIZE:
        line = float(base)
    else:
        msg = f"{where}: <svg> {BASELINE_ATTR}={base!r} is not a number from 0 to {VIEW_SIZE}"
        raise IconError(msg)
    out: list[Shape] = []
    _children(root, where, out)
    return tuple(out), line


def _tag(el: ET.Element) -> str:
    """An element's tag without the SVG namespace (another namespace is kept, so it is refused)."""
    tag = el.tag if isinstance(el.tag, str) else "?"
    return tag.removeprefix(SVG_NS)


def _names(attrs: set) -> str:
    return ", ".join(sorted(str(a) for a in attrs))


def _children(parent: ET.Element, where: str, out: list[Shape]) -> None:
    """The shapes under `parent` (an `svg` or a `g`) into `out`, in document order."""
    if (parent.text or "").strip():
        msg = f"{where}: <{_tag(parent)}> holds text"
        raise IconError(msg)
    for el in parent:
        tag = _tag(el)
        if (el.tail or "").strip():
            msg = f"{where}: text after <{tag}>"
            raise IconError(msg)
        if tag == "g":
            if "transform" in el.attrib:
                msg = f"{where}: <g> has a transform"
                raise IconError(msg)
            if el.attrib:
                msg = f"{where}: <g> has {_names(set(el.attrib))} (none allowed)"
                raise IconError(msg)
            _children(el, where, out)
        elif tag in SHAPES:
            out.append(_shape(el, tag, where))
        else:
            msg = f"{where}: <{tag}> is not allowed (only g, {', '.join(SHAPES)})"
            raise IconError(msg)


def _shape(el: ET.Element, tag: str, where: str) -> Shape:
    """One shape element as (class, tag, attrs, dots), checked."""
    if len(el) or (el.text or "").strip():
        msg = f"{where}: <{tag}> holds something"
        raise IconError(msg)
    need, may = SHAPES[tag]
    attrs = dict(el.attrib)
    cls = attrs.pop("class", "").split()
    if not cls or cls[0] not in SHAPE_CLASSES or cls[1:] not in ([], [DOTS]):
        msg = f"{where}: <{tag}> needs exactly one class of {', '.join(SHAPE_CLASSES)}, optionally then {DOTS}"
        raise IconError(msg)
    if "transform" in attrs:
        msg = f"{where}: <{tag}> has a transform"
        raise IconError(msg)
    if extra := set(attrs) - set(need) - set(may):
        msg = f"{where}: <{tag}> has {_names(extra)} (only {', '.join((*need, *may))} and class)"
        raise IconError(msg)
    if missing := [a for a in need if a not in attrs]:
        msg = f"{where}: <{tag}> has no {', '.join(missing)}"
        raise IconError(msg)
    out: dict = {}
    for a, v in attrs.items():
        if a == "d":
            if not v.strip() or not PATH_DATA.fullmatch(v):
                msg = f"{where}: <path> has bad path data"
                raise IconError(msg)
            out[a] = " ".join(v.split())
        elif NUMBER.fullmatch(v.strip()):
            out[a] = float(v)
        else:
            msg = f"{where}: <{tag}> {a}={v!r} is not a number"
            raise IconError(msg)
    return (cls[0], tag, out, cls[1:] == [DOTS])
